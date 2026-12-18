# CR-01: Product filters and lookup

## Background
`GET /products` currently returns every product, and there is no way to fetch a
single product. Shoppers need to narrow the catalogue, and clients need to look
up one product by id.

## Requirements

### 1. Filters on `GET /products`
Add these optional query parameters. They can be combined, and a product must
match **all** the filters supplied.

| Parameter   | Type              | Meaning                                         |
|-------------|-------------------|-------------------------------------------------|
| `active`    | boolean           | only products whose `active` flag equals it     |
| `category`  | string            | exact, case-sensitive match on `category`       |
| `min_price` | integer, `>= 0`   | `price_cents >= min_price` (inclusive)          |
| `max_price` | integer, `>= 0`   | `price_cents <= max_price` (inclusive)          |

- With no parameters the endpoint behaves exactly as it does today.
- Results are always ordered by `id`, ascending.
- When nothing matches, respond `200` with `[]`.
- A malformed value (negative price, non-integer price, `active` that is not a
  boolean) responds `422`.
- `min_price` greater than `max_price` responds `422` with a `detail` message.
  `min_price == max_price` is allowed.

### 2. `GET /products/{product_id}`
- `200` with the product, in the same shape as the list items. Inactive
  products are returned too.
- Unknown id: `404` with `{"detail": "..."}`.
- A non-integer id: `422`.

## Examples
Catalogue: `1` Mug 1299 kitchen (active), `2` Lamp 4500 home (inactive),
`3` Pen 125 office, `4` Notebook 550 office, `5` Kettle 4500 kitchen.

| Request                                       | Result (ids) |
|-----------------------------------------------|--------------|
| `GET /products?category=office`               | 3, 4         |
| `GET /products?category=Office`               | none         |
| `GET /products?active=false`                  | 2            |
| `GET /products?min_price=550&max_price=1299`  | 1, 4         |
| `GET /products?category=kitchen&max_price=2000` | 1          |
| `GET /products?min_price=1000&max_price=100`  | `422`        |

## Notes
- Money is always integer cents.
- Existing behaviour and existing tests must keep working.
