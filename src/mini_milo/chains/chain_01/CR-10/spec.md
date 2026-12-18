# CR-10: Partial refunds

## Background
Customers can return part of an order. This step adds a refund endpoint that
refunds a proportional share of what was actually charged, with every
discount, promotion, points redemption and tax stage already baked into the
charged total.

## Requirements

### Endpoint
- `POST /orders/{order_id}/refund` with body `{product_id, quantity}`:
  - `product_id`: positive integer (else 422).
  - `quantity`: integer >= 1 (else 422).
- Errors, in this order:
  1. Order does not exist -> 404.
  2. Order status is not `confirmed` -> 409
     (`"Only confirmed orders can be refunded"`). Cancelled orders can never
     be refunded.
  3. The product is not part of the order -> 409
     (`"Product {id} is not part of this order"`).
  4. `quantity` exceeds the not-yet-refunded quantity of that product
     (ordered minus previously refunded) -> 409
     (`"Refund quantity exceeds ordered quantity"`).
  5. The computed refund would push cumulative refunds past the charged
     total -> 409 (`"Refund exceeds order total"`).

### Refund amount (proportional allocation)
- `line_cents = quantity * unit_price_cents` taken from the order's own
  stored line item.
- `refund_cents = floor(total_cents * line_cents / subtotal_cents)`
  (integer floor division; if `subtotal_cents` is 0 the refund is 0).
- Multiple partial refunds on the same order are allowed until the product's
  ordered quantity is exhausted; refunds are recorded per line in a new
  `order_refunds` table (order_id, product_id, quantity, refund_cents,
  created_at from the injected clock).

### What a refund does NOT change (stated explicitly)
- No stock is restored.
- Loyalty points (earned or redeemed) are untouched.
- Discount codes, promotions and tax are not recalculated or refunded.
- The order's `status` stays `confirmed`.

### Response
- The order response (POST refund, and every later GET/POST of the order)
  gains `refunded_cents`: the **cumulative** refunded cents on the order
  (default 0). The refund endpoint returns the updated order.

## Worked examples

**1. One partial refund**
Order: 1x general at 1000 + 1x food at 500, code SAVE10 (10%),
`tax_region="standard"`.
- subtotal 1500, discount 150, pre-tax 1350, tax 113, `total_cents` 1463.
- Refund the food line (quantity 1, line_cents 500):
  refund = floor(1463 * 500 / 1500) = floor(487.67) = **487**.
- Order now has `refunded_cents` = 487; everything else unchanged.

**2. Second refund accumulates**
Continuing example 1: refund the general line (line_cents 1000):
floor(1463 * 1000 / 1500) = floor(975.33) = **975**. Cumulative 1462.

**3. Single-line order refunds exactly**
Order: 1x general at 1000, `tax_region="standard"` -> total 1100.
Refund quantity 1: line_cents = subtotal -> refund = **1100** exactly.

**4. Promoted order**
Order: 3x promoted product at 1000 (buy-2-get-1): subtotal 3000,
promotion 1000, total 2000. Refund quantity 1:
floor(2000 * 1000 / 3000) = **666**.

**5. Zero subtotal**
Order of free items (subtotal 0, total 0): any refund is **0**.

## Notes
- Money is always integer cents. No floats.
- Rejected refunds must not write anything (no `order_refunds` row, no
  `refunded_cents` change).
- Existing behaviour and existing tests must keep working.