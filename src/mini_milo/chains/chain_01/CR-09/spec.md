# CR-09: Buy-2-get-1 promotion

## Background
TinyShop needs product promotions. This step adds a promotions resource and a
buy-2-get-1-free promotion type that slots into the pricing pipeline
**before** the discount code (CR-08 pipeline: subtotal -> **promotion** ->
discount -> redemption -> tax).

Promotions are opt-in: an order without any matching promotion behaves
exactly as before, with `promotion_discount_cents` equal to 0.

## Requirements

### Creating promotions
- New endpoint `POST /promotions` with body:
  - `kind`: must be exactly `"buy_2_get_1_free"` (anything else -> 422).
  - `product_id`: positive integer, optional.
  - `category`: non-empty string, optional.
  - **Exactly one** of `product_id` / `category` must be given (both or
    neither -> 422).
  - If `product_id` is given, the product must exist (else 404).
- Success: 201 with `{id, kind, product_id, category}` (the unused target is
  null).
- A promotion covers a product when its `product_id` equals the product's id,
  or its `category` equals the product's category.

### Promotion rule at order time
- Quantities are **aggregated per product** across the request's item lines
  (two lines of the same product count together).
- For each covered product with aggregated quantity `q >= 3`:
  `free_units = q // 3`, and each free unit is worth that product's unit
  price. Units beyond a multiple of 3 never become free on their own
  (e.g. q=4 -> 1 free, q=5 -> 1 free, q=6 -> 2 free).
- `promotion_discount_cents` = sum over covered products of
  `free_units * unit_price_cents`.
- A product covered by more than one promotion still gets exactly one free
  unit per group of 3 (the free value is the same regardless of which
  promotion matched).

### Pipeline integration
- `subtotal_cents` keeps its meaning: sum of quantity * unit_price (the
  promotion does **not** change it).
- The discount code percentage applies to the **post-promotion** subtotal:
  `discount_cents = ((subtotal_cents - promotion_discount_cents) * percent_off + 50) // 100`.
- `points_earned` = one point per full 100 cents of the post-promotion,
  post-discount, pre-redemption total (unchanged rule, new base).
- Redemption and tax rules are unchanged; the tax base is the pre-tax total
  after promotion, code and redemption.
- `total_cents = subtotal_cents - promotion_discount_cents - discount_cents
  - points_redeemed + tax_cents`.

### Response and storage
- The order response (POST and GET) gains `promotion_discount_cents`
  (int, default 0).
- A new `promotions` table stores them; rejected orders must not change
  anything (including stock, points, code uses), as before.
- Cancellation (CR-06) is unchanged and does not recalculate promotions.

## Worked examples

**1. Plain promotion**
Promotion on product P (1000 cents). Order: 3x P.
- subtotal 3000, `promotion_discount_cents` = 1 * 1000 = 1000
- no code, no points, no tax -> `total_cents` = 2000, `points_earned` = 20
  (post-promotion, pre-discount total 2000 // 100).

**2. Promotion + code**
Promotion on product P (1000). Order: 3x P, code SAVE10 (10%).
- subtotal 3000, promotion 1000, base 2000
- discount = (2000 * 10 + 50) // 100 = 200
- `total_cents` = 1800, `points_earned` = 18.

**3. Category promotion, floor division**
Promotion on category "food". Order: 5x food at 500.
- q=5 -> 1 free unit -> promotion 500, subtotal 2500, `total_cents` = 2000.

**4. Not covered**
No promotion, or promotion on another product. Order: 3x at 1000.
- `promotion_discount_cents` = 0, `total_cents` = 3000 (unchanged behaviour).

**5. Aggregation across lines**
Promotion on product P (1000). Order lines: 1x P + 2x P.
- aggregated q=3 -> 1 free unit -> `promotion_discount_cents` = 1000.

## Notes
- Money is always integer cents. No floats.
- Existing behaviour and existing tests must keep working.