# CR-02: Percentage discount codes

## Background
Marketing wants shoppers to enter a code at checkout and get a percentage off
the order.

## Requirements

### 1. Create a code: `POST /discount-codes`
Body: `{"code": "<string>", "percent_off": <integer>}`

- Responds `201` with an object containing at least `id`, `code`, `percent_off`.
- Codes are matched **case-insensitively**. A code is normalised by trimming
  surrounding whitespace and converting to uppercase; the normalised form is
  what is stored and returned (`"  save10 "` becomes `"SAVE10"`).
- A code that is blank after trimming: `422`.
- `percent_off` must be an integer from 1 to 100 inclusive; anything else, or
  missing: `422`.
- A code that already exists (after normalisation): `409` with a `detail`.

### 2. Read a code: `GET /discount-codes/{code}`
- The `{code}` in the path is normalised the same way.
- `200` with the same shape as creation, or `404` with a `detail` if unknown.

### 3. Use a code on an order: `POST /orders`
The request body accepts an optional `code` string.

- The code is normalised as above. A `code` that is blank after trimming: `422`.
- An unknown code: `404` with a `detail`. **Nothing may change**: no order is
  created and no stock is deducted.
- With a valid code:
  - `discount_cents` = `subtotal_cents * percent_off / 100`, **rounded half
    up** to a whole cent. It is computed once on the whole-order subtotal, not
    line by line.
  - `total_cents` = `subtotal_cents - discount_cents`.
- The order response gains a `discount_code` field holding the normalised code,
  or `null` when no code was used.
- Without a code, orders behave exactly as before (`discount_cents` is `0`).
- For now a code can be used any number of times.

## Examples
| Subtotal | `percent_off` | Exact discount | `discount_cents` |
|----------|---------------|----------------|------------------|
| 1475     | 10            | 147.5          | 148              |
| 1005     | 10            | 100.5          | 101              |
| 1004     | 10            | 100.4          | 100              |
| 999      | 15            | 149.85         | 150              |
| 1        | 50            | 0.5            | 1                |
| 1        | 49            | 0.49           | 0                |
| 200      | 100           | 200            | 200 (total 0)    |

Whole-order rounding: two lines of 5 cents each at 50% off give a discount of
5 cents (10 x 50%), not 6.

## Notes
- Money is always integer cents.
- Existing behaviour and existing tests must keep working.
