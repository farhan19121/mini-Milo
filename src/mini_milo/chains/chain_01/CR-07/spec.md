# CR-07: Tax by region and category

## Background
Orders should carry sales tax. The tax depends on the customer's chosen
`tax_region` and each product's `category`. Tax is the last stage of the
pricing pipeline: subtotal -> discount code -> points redemption -> tax.

## Requirements

### Input and storage
- `POST /orders` accepts an optional `tax_region` string field. **When it is
  absent or null, no tax is calculated at all** (`tax_cents` is 0,
  `tax_region` in the response is null, and `total_cents` is unchanged). This
  keeps every existing order behaviour identical.
- A new `tax_rates` table stores rates: `region`, `category`,
  `rate_basis_points` (integer; 1 basis point = 0.01%).
- Default rates, seeded when the database is initialised:
  - `standard`: `general` = 1000 bp (10%), `food` = 500 bp (5%), `books` = 0 bp (0%)
  - `luxury`: every category = 2000 bp (20%)

### Tax calculation (only when `tax_region` is provided)
1. Let `R` be the **pre-tax total**: subtotal minus discount minus redeemed
   points (exactly today's `total_cents` before this change).
2. Allocate `R` across the order lines proportionally to each line's amount
   (`quantity * unit_price`), in payload order:
   - each line except the last: `alloc_i = (R * line_i) // subtotal`
   - the last line: `alloc_last = R - sum(other allocations)`
   - if the subtotal is 0, every allocation is 0 and the tax is 0.
3. Tax per line, rounded half up: `tax_i = (alloc_i * rate_bp + 5000) // 10000`,
   where `rate_bp` is the rate for (`tax_region`, the product's category).
4. `tax_cents` = sum of the per-line taxes.
5. The order's `total_cents` now **includes** tax:
   `total_cents = R + tax_cents`.
6. An unknown `tax_region` or an unknown category for a known region means a
   rate of 0 (no tax on that line), but the order still succeeds.

### Response and side effects
- The order response (POST and GET) gains `tax_cents` (int) and `tax_region`
  (string or null) fields.
- `points_earned` is **not** affected by tax: it stays one point per full 100
  cents of the post-discount, pre-redemption total (CR-05 behaviour).
- Rejected orders (409/404) must not persist anything, same as before.
- Cancellation (CR-06) is unchanged: it restores stock, points and code uses;
  it does not refund or recalculate tax.

## Worked examples

**1. Simple, standard region**
Order: 1x general product at 1000, `tax_region="standard"`.
- R = 1000, allocation = [1000], tax = (1000 * 1000 + 5000) // 10000 = 100
- `tax_cents` = 100, `total_cents` = 1100, `points_earned` = 1000 // 100 = 10
  (pre-redemption, pre-tax total).

**2. Discount first, then tax (multi-line allocation)**
Order: 1x general at 1000 + 1x food at 500, code SAVE10 (10% off),
`tax_region="standard"`.
- Subtotal = 1500, discount = 150, R = 1350
- Allocations: line 1 = (1350 * 1000) // 1500 = 900; last line = 1350 - 900 = 450
- Tax: line 1 = (900 * 1000 + 5000) // 10000 = 90; line 2 = (450 * 500 + 5000) // 10000 = 23
- `tax_cents` = 113, `total_cents` = 1463

**3. Points redemption, then tax**
Order: 1x general at 2000, redeem 500 points (customer has enough),
`tax_region="standard"`.
- R = 2000 - 0 - 500 = 1500, tax = 150, `total_cents` = 1650
- `points_earned` = 2000 // 100 = 20 (pre-redemption total, unaffected by tax)

**4. Rounding half up**
Order: 1x general at 1111, `tax_region="standard"`.
- tax = (1111 * 1000 + 5000) // 10000 = 1116000 // 10000 = 111

**5. No tax_region**
Order: 1x general at 1000, no `tax_region`.
- `tax_cents` = 0, `tax_region` = null, `total_cents` = 1000 (unchanged from CR-06).

## Notes
- Money is always integer cents; rates are integer basis points. No floats.
- Existing behaviour and existing tests must keep working.