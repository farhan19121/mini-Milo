# CR-13: Audit log

## Background
Every mutation this shop makes should leave a trace. This step adds an
append-only audit log written by the system (never by clients) on the code
paths added in earlier steps.

## Requirements

### Storage
- New `audit_logs` table: `id`, `action` (text), `entity_type` (text),
  `entity_id` (integer), `detail` (JSON text), `created_at` (UTC ISO text
  from the injected clock).

### Events (exact action names)
| When | action | entity_type | entity_id | detail |
|---|---|---|---|---|
| An order is created successfully | `order_created` | `order` | order id | `{"order_id": n, "total_cents": m}` |
| A confirmed order is cancelled (an actual state change) | `order_cancelled` | `order` | order id | `{"order_id": n}` |
| A refund is recorded | `order_refunded` | `order` | order id | `{"order_id": n, "refund_cents": m}` |
| A reservation is created | `reservation_created` | `reservation` | reservation id | `{"reservation_id": n, "product_id": p, "quantity": q}` |
| A held reservation is released | `reservation_released` | `reservation` | reservation id | `{"reservation_id": n}` |
| A held reservation expires (lazy expiry) | `reservation_expired` | `reservation` | reservation id | `{"reservation_id": n}` |

### Rules
- Entries are written **in the same transaction** as the mutation: a rejected
  or rolled-back operation leaves **no** entry (e.g. insufficient stock,
  expired code, insufficient points).
- An idempotent re-cancel of an already-cancelled order changes nothing and
  writes **no** entry (CR-06 returns the order unchanged).
- A rejected transition (e.g. cancelling a shipped order) writes nothing.
- Lazy expiry writes one `reservation_expired` entry per expired reservation,
  in reservation-id order.
- No endpoint may create, update or delete audit entries.

### Reading
- `GET /audit-log` returns all entries ordered by `id` ascending:
  `[{"id", "action", "entity_type", "entity_id", "detail", "created_at"}, ...]`
  where `detail` is the parsed JSON object and `created_at` an ISO datetime.
- Optional query filters (combinable): `entity_type`, `entity_id`.

## Worked examples
Clock at 10:00.
1. Create an order for 2x1000 -> log: one entry,
   `{"action": "order_created", "entity_type": "order", "entity_id": 1,
   "detail": {"order_id": 1, "total_cents": 2000}, "created_at": "2026-01-15T10:00:00Z"}`.
2. Order fails on stock -> log unchanged (still one entry).
3. Cancel that order -> second entry `order_cancelled`.
4. Cancel again (idempotent) -> still two entries.
5. Reserve, release -> `reservation_created`, then `reservation_released`.

## Notes
- Existing behaviour and existing tests must keep working.
- The audit log never changes order, reservation or stock semantics.