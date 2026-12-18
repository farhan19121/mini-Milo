# CR-05: Points redemption

## Background
Customers should be able to redeem loyalty points when placing an order. Points are applied **after** any discount code, reducing the final amount charged.

## Requirements
- The `POST /orders` endpoint accepts an optional `points_to_redeem` integer field (default 0, minimum 0).
- Points are redeemed **after** the discount code is applied (i.e., on the `total_cents` after discount).
- **1 point = 1 cent**. `points_to_redeem` cents are subtracted from the discounted total.
- The `points_to_redeem` value cannot exceed the customer's current `loyalty_points` balance. If it does, return `409 Conflict` with detail "Insufficient loyalty points".
- The `points_to_redeem` value cannot exceed the post-discount `total_cents` (i.e., cannot make the final total negative). If it does, return `409 Conflict` with detail "Points exceed order total".
- Points are deducted from the customer's `loyalty_points` **only on successful order creation**. Rejected orders (stock, invalid code, etc.) do not consume points.
- The order response gains a `points_redeemed` integer field holding the points redeemed for that order (0 when none).
- The order's `total_cents` reflects the amount **after** points redemption.
- Creating the order and deducting the points must succeed or fail together (single transaction).
- When no `points_to_redeem` is provided (or 0), behaviour is identical to CR-04.

## Examples
Customer has 50 loyalty points. Order subtotal 1000 cents, no discount code.
- `points_to_redeem: 30` → `total_cents = 970`, `points_redeemed = 30`, customer loyalty_points reduced by 30.

Customer has 50 loyalty points. Order subtotal 1000 cents, 10% discount code (total 900).
- `points_to_redeem: 50` → `total_cents = 850`, `points_redeemed = 50`.

Customer has 10 loyalty points. Order subtotal 500 cents, no discount.
- `points_to_redeem: 50` → **409** "Insufficient loyalty points".

Customer has 100 loyalty points. Order subtotal 50 cents.
- `points_to_redeem: 100` → **409** "Points exceed order total".

## Notes
- Money is always integer cents.
- Existing behaviour and existing tests must keep working.
- The `points_earned` is still calculated on the post-discount, **pre-redemption** total (as in CR-04).
- Points redemption does not affect `points_earned` calculation.