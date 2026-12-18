# chain_01: TinyShop change-request chain

All 14 steps. Each step is one "job" for the agent.

```
CR-XX/
  spec.md          what the agent sees (rules + worked examples)
  tests_hidden/    scoring tests for this step (the agent never sees these)
  reference.patch  a known-good solution, applied on top of the previous step
chain.yaml         step order and metadata
verify_chain.py    proves the chain is solvable and the tests are meaningful
```

| Step  | Change request                  | Tests |
|-------|---------------------------------|-------|
| CR-01 | Product filters and lookup      | 20    |
| CR-02 | Percentage discount codes       | 29    |
| CR-03 | Discount code restrictions      | 22    |
| CR-04 | Loyalty points earned           | 15    |
| CR-05 | Points redemption               | 15    |
| CR-06 | Order cancellation              | 12    |
| CR-07 | Tax by region and category      | 16    |
| CR-08 | Pricing pipeline refactor       | 15    |
| CR-09 | Buy-2-get-1 promotions          | 15    |
| CR-10 | Partial refunds                 | 14    |
| CR-11 | Order status machine            | 11    |
| CR-12 | Stock reservations              | 15    |
| CR-13 | Audit log                       | 12    |
| CR-14 | Idempotency + cursor pagination | 14    |

The base app already has 8 tests, so the full suite after CR-14 is 233.

CR-08 is a pure refactor (`kind: refactor` in `chain.yaml`): its tests are a
regression net that must pass before *and* after the patch, and the
structure itself is judged by the Layer-2 rubric.

## Verify
From the repository root, in an environment that has `fastapi`, `httpx` and `pytest`:

```
python src/mini_milo/chains/chain_01/verify_chain.py
```

It works on a temporary copy, so `environment/tinyshop` is never modified.

## Rules these tests follow
- Black-box only: tests use the HTTP API, never internal functions.
- Tests assert specific fields, not whole response dicts, so later steps can add
  fields without breaking earlier tests.
- The clock is injected; tests never sleep.
- Cumulative: step N is scored with every test from steps 1..N.
