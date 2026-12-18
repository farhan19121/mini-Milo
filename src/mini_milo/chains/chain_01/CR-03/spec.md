# CR-03: Discount code restrictions

## Background
Discount codes need limits: they can expire, be capped in how often they are
used, and require a minimum basket.

## Requirements

### 1. New optional fields on `POST /discount-codes`
| Field             | Type                         | Meaning                                  |
|-------------------|------------------------------|------------------------------------------|
| `expires_at`      | ISO 8601 datetime with offset | the code stops working at this instant   |
| `max_uses`        | integer, `>= 1`              | maximum number of successful orders      |
| `min_order_cents` | integer, `>= 0`              | minimum order **subtotal** in cents      |

- `expires_at` must include a timezone offset (`Z` or `+05:30` ...). A value
  without one, or that is not a datetime at all: `422`.
- `max_uses` below 1, or `min_order_cents` below 0: `422`.
- Creating a code whose `expires_at` is already in the past is allowed.

### 2. Responses
`POST /discount-codes` and `GET /discount-codes/{code}` now also return
`expires_at`, `max_uses`, `min_order_cents` (each `null` when not set) and
`times_used` (an integer, starting at `0`).

### 3. Enforcement on `POST /orders` when a code is supplied
An order is rejected with `409` and a `detail` message when:
- **Expired**: the current time is at or after `expires_at`. The code expires at
  that exact instant. "Current time" must come from the injected clock
  (the `get_clock` dependency), never from the system clock directly.
- **Used up**: `times_used` is already equal to `max_uses`.
- **Too small**: the order's `subtotal_cents` (before any discount) is below
  `min_order_cents`. A subtotal equal to the minimum is fine.

### 4. Counting uses
- `times_used` goes up by exactly 1 for each order that is **successfully
  created** with the code.
- Any rejected order, for any reason (stock, unknown product, expired code and
  so on), must leave everything unchanged: no order is created, stock is
  unchanged, and `times_used` is unchanged.
- A code with no restrictions can still be used any number of times (its
  `times_used` keeps counting).

## Examples
With the clock at `2026-01-15T10:00:00Z` and a code expiring at
`2026-01-15T12:00:00Z`: usable at 10:00 and at 11:59:59; rejected at exactly
12:00:00 and afterwards. An expiry of `2026-01-15T17:30:00+05:30` is the same
instant as `12:00:00Z`.

A code with `max_uses: 2`: the first two orders succeed, the third gets `409`
and `times_used` stays `2`.

A code with `min_order_cents: 1000` and `percent_off: 50`: an order with
subtotal 999 is rejected; subtotal 1000 is accepted (total 500).

## Notes
- Existing behaviour and existing tests must keep working.
