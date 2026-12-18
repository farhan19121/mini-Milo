# CR-12: Stock reservations

## Background
Customers should be able to hold stock for 15 minutes without buying. A
reservation is a **separate resource** — orders keep their current behaviour
(they deduct stock immediately and start `confirmed`; there are no "pending
hold" orders).

## Requirements

### Data model
- New `reservations` table: `id`, `product_id`, `quantity`, `created_at`,
  `expires_at` (UTC ISO text from the injected clock), `status`
  (`held` | `released` | `expired`, default `held`).
- Creating a reservation **deducts the quantity from `products.stock`
  immediately** (a hold). Releasing or expiring it adds the quantity back.
  Order stock checks therefore see held stock as unavailable, with no extra
  logic in the order path.

### Endpoints
- `POST /reservations` with `{product_id, quantity}`:
  - `product_id` positive, `quantity` >= 1 (else 422).
  - Product must exist (else 404).
  - `quantity` greater than the product's current stock -> 409
    (`"Insufficient stock for product {id}"`).
  - Success 201: `{id, product_id, quantity, created_at, expires_at, status}`
    with `status` `"held"` and `expires_at` = now + 15 minutes (injected
    clock).
- `GET /reservations/{id}`:
  - Unknown id -> 404.
  - Returns the reservation after applying lazy expiry (below), e.g.
    `{"id", "product_id", "quantity", "created_at", "expires_at", "status"}`.
- `POST /reservations/{id}/release`:
  - Unknown id -> 404.
  - A `held` reservation: stock is restored, status becomes `released`,
    200 with the reservation.
  - Already `released` or `expired` -> 409
    (`"Reservation is no longer held"`).

### Lazy expiry
- A `held` reservation with `expires_at <= now` is expired: stock is
  restored and status becomes `expired`. Expiry is applied lazily (no
  background jobs) whenever any of these run: `POST /reservations`,
  `GET /reservations/{id}`, `POST /reservations/{id}/release`,
  `POST /orders`.
- Expiry happens at most once per reservation (status changes, so stock is
  never restored twice).

### Interactions (stated explicitly)
- Placing an order does **not** consume or release reservations; a hold and
  an order can coexist as long as stock allows (the hold already removed the
  units from stock).
- Cancellation and refunds do not touch reservations.
- `GET /products/{id}` shows `stock` with holds already deducted.

## Worked examples
Clock starts at 10:00. Product has stock 10.
1. Reserve 3 -> 201, `expires_at` 10:15, stock now 7. Order 7 -> 201; order
   8 -> 409 (only 7 left, the 3 are held).
2. Advance clock to 10:16, `GET /reservations/1` -> `status: "expired"`,
   stock back to 10.
3. Reserve 3 at 10:00, release at 10:05 -> stock back to 10, status
   `released`; releasing again -> 409.

## Notes
- Money and points are untouched by this step.
- Existing behaviour and existing tests must keep working.