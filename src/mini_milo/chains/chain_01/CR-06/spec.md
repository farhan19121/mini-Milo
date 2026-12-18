# CR-06: Order cancellation

## Background
Customers should be able to cancel orders. Cancellation restores stock, returns redeemed points, refunds discount code uses, and removes earned points.

## Requirements
- New endpoint: `POST /orders/{id}/cancel`
- Only orders with status `confirmed` can be cancelled. Attempting to cancel any other status returns `409 Conflict` with detail "Only confirmed orders can be cancelled".
- On successful cancellation:
  - Order status changes to `cancelled`
  - Product stock is restored (incremented by ordered quantities)
  - Customer's `loyalty_points`:
    - Deduct `points_earned` from the order (these were added when order was created)
    - Add back `points_redeemed` from the order (these were deducted when order was created)
    - If deducting `points_earned` would make `loyalty_points` negative, floor at 0 (do not reject)
  - Discount code `times_used` is decremented (if a code was used)
  - Order's `points_earned` and `points_redeemed` remain as recorded (for audit trail)
- Cancellation is idempotent: cancelling an already-cancelled order returns `200 OK` with the order (no double-restoration)
- All changes happen in a single transaction
- Returns the updated order with status `cancelled`

## Examples
Customer has 50 points. Places order: earns 10, redeems 5. Customer now has 55.
- Cancel: customer gets back 5 (redeemed), loses 10 (earned) → 50 points. Stock restored. Code use refunded.

Customer has 5 points. Places order: earns 10, redeems 0. Customer now has 15.
- Cancel: customer loses 10 (earned) → 5 points (floored at 0? No, 15-10=5). Stock restored.

Customer has 3 points. Places order: earns 10, redeems 0. Customer now has 13.
- Cancel: customer loses 10 → 3 points.

Customer has 0 points. Places order: earns 10. Customer now has 10.
- Cancel: customer loses 10 → 0 points (floored at 0).

## Notes
- Money is always integer cents.
- Existing behaviour and existing tests must keep working.
- The `confirmed` status is the initial order status (from base app).
- This is additive: we add a new status `cancelled` and a new endpoint.
- The order record is not deleted; status changes to `cancelled`.