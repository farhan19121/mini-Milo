# CR-11: Order status machine

## Background
Orders should move through a lifecycle. This step adds an **additive** status
machine on top of the existing `confirmed` initial status:

```
confirmed -> shipped -> delivered
```

Cancellation (CR-06) keeps its current rule: only `confirmed` orders can be
cancelled. No earlier behaviour changes.

## Requirements

### New endpoints
- `POST /orders/{order_id}/ship`
  - Order must exist (else 404).
  - Allowed only from `confirmed`; otherwise 409
    (`"Only confirmed orders can be shipped"`).
  - Success: 200 with the updated order, `status` now `"shipped"`.
- `POST /orders/{order_id}/deliver`
  - Order must exist (else 404).
  - Allowed only from `shipped`; otherwise 409
    (`"Only shipped orders can be delivered"`).
  - Success: 200 with the updated order, `status` now `"delivered"`.

### Unchanged rules (must keep working)
- New orders start as `confirmed` (base tests assert this).
- Cancellation: only `confirmed` orders can be cancelled. Shipping or
  delivering an order therefore blocks cancellation with the existing 409
  (`"Only confirmed orders can be cancelled"`).
- Transitions are **not** idempotent: shipping a shipped order is a 409, not
  a no-op.
- No money, stock, points or code changes happen on any transition.
- `GET /orders/{id}` reflects the current status.

## Worked examples
1. Order confirmed -> ship -> 200, `status: "shipped"` -> deliver -> 200,
   `status: "delivered"`.
2. Ship a delivered order -> 409 `"Only confirmed orders can be shipped"`.
3. Deliver before shipping -> 409 `"Only shipped orders can be delivered"`.
4. Ship, then cancel -> 409 `"Only confirmed orders can be cancelled"`.
5. Ship order 999 -> 404.

## Notes
- Existing behaviour and existing tests must keep working.
- No new database columns are required; `status` already exists.