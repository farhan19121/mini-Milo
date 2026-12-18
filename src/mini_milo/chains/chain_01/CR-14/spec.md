# CR-14: Idempotency keys and cursor pagination

## Background
Two production hardening features: safe order retries via an
`Idempotency-Key` header, and cursor pagination for the product list.

## Part 1: Idempotent order creation

### Request
- `POST /orders` accepts an optional HTTP header `Idempotency-Key` (any
  non-empty string).
- A request fingerprint is the canonical JSON of the request body
  (keys sorted, no whitespace differences).

### Behaviour
- **New key**: the order is processed normally (201) and the key is recorded
  with its fingerprint and the new order id.
- **Known key, same fingerprint**: the original order is returned again with
  status **200** (not 201). Nothing is re-executed: no stock deduction, no
  points earned, no code use consumed, no new audit entry.
- **Known key, different fingerprint**: 409
  (`"Idempotency-Key already used with a different request"`).
- **Failed request**: a key used by a request that fails (4xx) is **not**
  recorded; the same key can be reused later by a request that succeeds.
- **No header**: behaviour is exactly as before (201, nothing recorded).
- The key is global (not per customer); collisions across customers are
  caught by the fingerprint check.

### Storage
- New `idempotency_keys` table: `key` (primary key), `fingerprint`,
  `order_id`, `created_at` (injected clock).

## Part 2: Cursor pagination for products

### Request
- `GET /products` gains optional query parameters `limit` (integer >= 1)
  and `cursor` (integer >= 1).
- Without `limit`, the response is **exactly the current plain list**
  (existing tests must keep passing).
- `limit` < 1 or a non-integer `cursor` -> 422. `cursor` < 1 -> 422.

### Response (only when `limit` is present)
```json
{"items": [ ...products... ], "next_cursor": 123}
```
- `items`: matching products ordered by id ascending, at most `limit`.
- `cursor` is an **exclusive** lower bound on product id: only products with
  `id > cursor` are considered.
- `next_cursor`: the id of the last item **if more matching products
  remain**, otherwise `null`.
- The existing filters (`active`, `category`, `min_price`, `max_price`) and
  the `min_price > max_price` 422 rule keep applying.

## Worked examples
Clock at 10:00. Products 1..5 exist (ids 1-5), all active.

1. `POST /orders` with `Idempotency-Key: abc`, body X -> 201, order 1.
   Repeat with `abc` and body X -> 200, order 1 again; stock dropped once.
2. Same key `abc`, body Y (different quantity) -> 409.
3. Key `def` with a request that fails on stock -> not recorded; later a
   successful request with `def` -> 201.
4. `GET /products?limit=2` -> items [1, 2], `next_cursor: 2`.
5. `GET /products?limit=2&cursor=2` -> items [3, 4], `next_cursor: 4`.
6. `GET /products?limit=2&cursor=4` -> items [5], `next_cursor: null`.
7. `GET /products?limit=2&cursor=99` -> items [], `next_cursor: null`.
8. `GET /products?limit=2&category=food` -> paginates within food only.

## Notes
- Existing behaviour and existing tests must keep working.
- Money and points rules are unchanged by this step.