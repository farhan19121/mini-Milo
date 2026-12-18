# CR-04: Loyalty points earned

## Background
Customers should earn loyalty points when they buy.

## Requirements
- When an order is created, the customer earns **1 point for every full 100
  cents of the order's final `total_cents`** (integer division:
  `total_cents // 100`). The final total is the amount **after** any discount,
  not the subtotal.
- The points are added to the customer's `loyalty_points`, visible via
  `GET /customers/{id}`, and accumulate across orders.
- The order response gains a `points_earned` integer field holding the points
  that order earned (`0` when none).
- Only successfully created orders earn points. Rejected orders (insufficient
  stock, unknown product or code, expired or used-up code and so on) award
  nothing.
- Points belong only to the customer who placed the order.
- Creating the order and crediting the points must succeed or fail together.

## Examples
| `total_cents` | `points_earned` |
|---------------|-----------------|
| 0             | 0               |
| 99            | 0               |
| 100           | 1               |
| 199           | 1               |
| 200           | 2               |
| 1475          | 14              |
| 12345         | 123             |

A 2500-cent product with a 10% code: subtotal 2500, total 2250, so **22**
points (not 25).

## Notes
- Money is always integer cents.
- Existing behaviour and existing tests must keep working.
