# CR-08: Refactor the pricing pipeline (no behaviour change)

## Background
Order pricing has grown organically across CR-02 (discount codes), CR-05
(points redemption) and CR-07 (tax). The money maths is now spread across
`app/services/orders.py` and `app/services/pricing.py`. Consolidate it into a
single, explicit pricing pipeline so future steps (CR-09 promotions, CR-10
refunds) have one obvious place to plug in.

**This is a pure refactor. Nothing observable may change.**

## Requirements
1. All money computation lives in `app/services/pricing.py`, organised as a
   pipeline of small **pure stage functions** (no database access, no side
   effects), composed by **one entry point** (e.g. `price_order(...)`) that
   returns an immutable result object carrying every monetary field of the
   order (subtotal, discount, points redeemed, points earned, tax, total).
2. The suggested stage order is: subtotal -> discount -> redemption -> tax.
   Each stage is a named function; the entry point composes them.
3. `app/services/orders.py` keeps only orchestration: validation, database
   reads and writes, and the transaction. It must not contain inline money
   arithmetic (rounding, proration, allocation) any more.
4. The database-balance check for redemption ("Insufficient loyalty points")
   may stay in `orders.py` (or move behind an explicit parameter), but the
   "Points exceed order total" rule belongs to the pricing pipeline.
5. **No external behaviour change**: same endpoints, same request and response
   fields, same status codes, same error messages, same rounding, same order
   of validation errors.
6. Money stays integer cents; no floats anywhere.
7. Do not change tests, do not add endpoints or fields, do not touch
   cancellation.

## How this step is scored
- Layer 1: a broad regression net (combinations of codes, points and tax).
  **Every one of these tests already passes before your change and must pass
  after it.** If any fails, you changed behaviour.
- Layer 2 (rubric): the structure itself is judged — pipeline clarity, purity
  of stages, single entry point, minimal diff, consistency with the existing
  architecture.

## Worked example (must keep working exactly)
Order: 1x general at 1000 + 1x food at 500, code SAVE10 (10% off), redeem 100
points, `tax_region="standard"`.
- Subtotal 1500, discount 150, pre-redemption 1350, redeem 100 -> pre-tax 1250
- Allocations: 833 + 417; tax: 83 + 21 = 104
- `total_cents` = 1354, `points_earned` = 13 (post-discount, pre-redemption)

## Notes
- Existing behaviour and existing tests must keep working.
- Prefer moving code over rewriting it; a small, readable diff scores better.