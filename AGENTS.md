# mini-MILO: Master Plan and Agent Handoff

> **For any coding agent (Claude Code, Codex, Cursor, etc.):** read this whole
> file first. It contains the goal, the decisions already made, the exact state
> of the repository, and the next actions. Work from "Resume protocol" below,
> and update "Current status" whenever you finish a unit of work.
>
> Place this file at the repository root as `AGENTS.md`. For Claude Code, also
> copy it to `CLAUDE.md`.

Last updated: 2026-12-18.

---

## 1. Why this project exists

The owner (a developer in Indore, India) wants a standout public project to
get hired at **Ethara.AI**. The plan is to build it, post it on X with a demo,
tag the company, and apply through their careers page.

### What Ethara.AI is (from their public site only)
- Tagline: "Reinforcement Learning as a Service for AGI". They design **RL
  environments, feedback systems, and evaluation pipelines** for AI labs.
- Their loop: benchmark dataset -> custom harness -> custom inference ->
  two-layer evaluation (automated system checks, then structured rubrics) ->
  retrain on the reward signal.
- Flagship environment **MILO-Bench**: long-horizon software evolution built
  from real repository history, tasks of 2 to 86 sequential pull requests,
  8 languages, hermetic Docker, test oracles.
- Their research theme, the **"Long-Horizon Gap"**: agent success does not
  degrade gradually, it collapses as the number of sequential steps grows.
- Hiring: an **AI Agent Engineer** role (Gurugram, on-site, posted around
  20 Nov 2026) whose interview exercise is to design and implement an agent
  that handles complex workflows, failure handling, and state management.
  Frameworks named: LangGraph, LangChain, CrewAI, AutoGen. Also a careers
  form, "Share your details", that accepts a GitHub or portfolio link.
- Not inspected: `marketplace.ethara.ai` and `tools.ethara.ai` (login-gated).

Do not claim more about Ethara than this. Do not copy anything proprietary from
MILO-Bench; every task in this repo is original.

### What mini-MILO is
A small, open-source **long-horizon coding benchmark plus agent harness**:

1. A toy codebase (**TinyShop**, a FastAPI + SQLite store backend).
2. A **chain of dependent change requests (CRs)**. Each builds on earlier ones,
   so later steps punish forgetting or breaking earlier work.
3. A sandboxed **agent** (LangGraph) that attempts the chain step by step.
4. **Two-layer scoring**: cumulative automated tests, then an LLM rubric.
5. A **failure curve** (success rate against step number) per model and
   strategy, plus one or more **interventions** that change the curve.
6. A **trajectory viewer**, a README, a demo video, and an X thread.

The three results that make it impressive: a working harness, a measured
failure curve, and an intervention that measurably changes it.

---

## 2. Resume protocol (do this first, every session)

1. Read this file fully, then `README.md`.
2. Run `git log --oneline -15` and `git status`.
3. Check the **file checklist** in section 5 against the real tree. Some Day 2
   files may be missing (see "Known loose ends").
4. Run the chain check:
   ```
   python src/mini_milo/chains/chain_01/verify_chain.py
   ```
   It needs `fastapi`, `httpx`, `pytest` in the active environment. Expected
   final line: `RESULT: chain is solvable and tests are meaningful`.
5. Find the first unchecked item in "Current status" (section 4) and continue
   there. Do not redo finished work.
6. After finishing a unit of work: update section 4, commit, and say what you
   changed.
7. If something is ambiguous or needs a decision from the owner (API keys,
   model choices, scope cuts), ask. Do not guess silently.

### Working rules
- **Never edit `environment/tinyshop` in place to make a step work.** It is the
  pristine starting state. Build solutions in a scratch copy.
- Do not commit `__pycache__/`, `.pytest_cache/`, or `*.db`.
- Keep commits small and frequent; the commit history is part of the portfolio.
- Prefer boring, readable code. Recruiters will read this repo.
- Cut scope before cutting quality. Never skip the README and demo.
- The owner is on **Windows** (repo on the Desktop under OneDrive). Keep scripts
  cross-platform, mind CRLF line endings, and avoid bash-only tooling in
  anything the owner must run.
- API cost matters. Develop on a cheap model, run the strong model only for
  final experiments, cache results, and cap tokens and steps.

---

## 3. Tech stack (decided)

| Layer | Choice |
|---|---|
| Language | Python 3.11+ (3.12 used for verification) |
| Packaging | `uv`, Makefile or simple task runner |
| Sandbox | Docker, one container per episode, read-only tests mount |
| Toy app | FastAPI + SQLite (TinyShop) |
| Layer-1 scoring | `pytest`, cumulative |
| Layer-2 scoring | LLM judge with a fixed JSON rubric, plus `ruff` and `radon` |
| Agent | **LangGraph** with a SQLite checkpointer |
| LLM access | LiteLLM (swap models by string; Anthropic and OpenAI SDKs) |
| Storage | JSONL trajectories, DuckDB for analysis |
| Analysis | pandas + matplotlib |
| Viewer | Streamlit trajectory replay |
| CI | GitHub Actions |

The root `pyproject.toml` currently declares **no dependencies**. Add what each
phase needs (`fastapi`, `httpx`, `pytest` now; `langgraph`, `litellm`,
`docker`, `duckdb`, `pandas`, `matplotlib`, `streamlit`, `ruff`, `radon` later).

---

## 4. Current status

Legend: [x] done, [~] done but needs owner action, [ ] not started.

### Phase 1: environment and chain (Week 1 to 2)
- [x] **Day 1**: TinyShop base app at `src/mini_milo/environment/tinyshop/`,
      8 passing tests.
- [x] **Day 2**: Chain steps **CR-01 to CR-04** authored and verified
      (spec, hidden tests, reference patch each). Full suite after CR-04 is
      **94 tests, all passing**.
- [~] Day 2 files delivered to the owner partly by direct write and partly as
      `chain_01.zip`. See "Known loose ends".
- [x] **Day 3**: CR-05 to CR-08 authored and verified. Note: the CR-07 that
      was on disk was broken (its patch deleted the CR-05 redemption logic and
      never wired tax into order creation; its tests contradicted each other
      and the cumulative suite). It was rewritten on 2026-12-18: `tax_region`
      is now optional with **no tax when absent**, so earlier tests stay
      valid. CR-08 was completed the same day (spec, regression tests, real
      refactor patch). Full suite after CR-08: **152 tests, all passing**.
- [x] **CR-09 to CR-14** authored and verified (2026-12-18). Full suite after
      CR-14: **233 tests, all passing**; `verify_chain.py` green for all 14
      steps. Owner decision (2026-12-18): **no CR-15** — the chain stays at 14
      steps. Highlights: CR-09 promotions are opt-in (a `POST /promotions`
      resource) so orders without promotions stay byte-identical; CR-12
      reservations deduct stock immediately with lazy expiry; CR-13 audit log
      writes in-transaction; CR-14 adds `Idempotency-Key` replays (200) and
      cursor pagination that only activates with `limit`.

### Phase 2: sandbox and agent
- [x] Docker sandbox (2026-12-18): `src/mini_milo/sandbox.py` +
      `src/mini_milo/sandbox/Dockerfile`. One container per episode from the
      pristine image; hidden tests copied in only at scoring time and
      checksum-verified afterwards (tamper detection); Windows-proofed
      (PATH self-heal, UTF-8, LF-preserving stdin).
- [x] Tools (2026-12-18): `src/mini_milo/tools.py` — `read_file`,
      `write_file`, `apply_patch`, `run_tests`, git checkpoint/rollback;
      writes restricted to `app/`, path traversal rejected, output capped.
- [x] Sandbox dry run (2026-12-18): `src/mini_milo/sandbox/dry_run.py`
      replays all 14 reference patches through fresh containers and scores
      cumulatively — **14/14 PASS, 233 tests after CR-14**, matching
      `verify_chain.py` exactly. No API cost used.
- [x] Baseline LangGraph agent (2026-12-18): `src/mini_milo/agent/`
      (state.py, llm.py, graph.py, strategies/baseline_a.py) +
      `src/mini_milo/runner/run_episode.py`. Graph: plan -> act (tool loop)
      -> run_tests -> decide; retries k=2, 30 tool calls/attempt, 4000
      tokens/call, 500k global budget; SQLite checkpointer. Model protocol is
      one JSON object per turn (reliable for small models). **Stub-model
      proof: 14/14 steps passed** (`--stub`, zero API cost).
- [x] LLM access (2026-12-18): NVIDIA NIM via LiteLLM's OpenAI-compatible
      route (`openai/<nim-model-id>` + `api_base=https://integrate.api.nvidia.com/v1`).
      Dev model: `nvidia/nemotron-3.5-lightning-30b-a3b` (verified live).
      Strong-model candidates on the account: `nvidia/nemotron-3-ultra-550b-a55b`,
      `moonshotai/kimi-k3.1-pro`. Key stays in `NVIDIA_API_KEY` env only.
      (NB: `google/gemma-3-4b-it` is listed but its chat endpoint 404s — do
      not use.)
- [x] Trajectory logging to JSONL (2026-12-18): `agent/trajectory.py`,
      one event per LLM call / tool call / decision / score; runs land in
      `runs/` (gitignored).
- [x] First failure chart tooling (2026-12-19): `src/mini_milo/analysis/`
      (summary.py, charts.py) → `runs/charts/failure_curve.png` +
      `cost_per_step.png`; stub runs excluded by default.
- [x] Live model experiments (2026-12-18/19): NIM `nemotron-3.5-lightning-30b-a3b`
      and `nemotron-3-ultra-550b-a55b` (vetted with `runner/model_check.py`:
      26 tok/s, clean protocol). **CRITICAL HARNESS BUG FOUND AND FIXED:**
      models batch multiple JSON actions per turn; the parser kept only the
      first, silently truncating intent. Checkpoint forensics proved it:
      incomplete writes reported as done, re-read thrash, test fixation —
      all artifacts of the bug, not model quality. Fixed by executing whole
      batches (commit "CRITICAL FIX"). After the fix, Ultra passed CR-01 in
      5 calls / 14k tokens / 79s (vs 61 calls / 763k / fail before).
      **Consequence: all pre-fix run scores (0/3 for both models) are invalid
      as model measurements — re-baseline both models on the fixed harness.**
      Other fixes from live runs: done-without-edits guard, test-loop nudge,
      compact test output, NIM retry+timeout, recursion limit, crash-resilient
      driver, prompt/completion token logging.
- [x] Re-baseline, strong model (2026-12-19): `ultra-A-5step-fixed` —
      **3/5 scored** `[CR-01 pass, CR-02 fail(2/57), CR-03 fail(2/77),
      CR-04 pass, CR-05 pass]`; 38 calls, 1.33M prompt tokens, 22 min.
      Notable finding **"self-healing via rewrite"**: CR-02/03 failed by two
      hidden tests each, but CR-04/05 rewrote whole files (repositories.py,
      orders.py) and silently repaired the earlier bugs — the cumulative
      suite passes fully from CR-04 on. Name this in the failure taxonomy.
- [x] Re-baseline, weak model (2026-12-19): `lightning-A-5step-fixed` —
      **0/2 scored** (CR-01 fail 18/20, CR-02 fail 43/57, budget exhausted;
      CR-03..05 skipped). Failure signature: 15 reads + 5 malformed
      `apply_patch` attempts + **zero successful writes** on CR-01; on CR-02
      only reads and tests, no code at all. Taxonomy entry: *"patch-
      generation failure without fallback"* — a model capability gap, not a
      harness bug (the git errors were returned every time).
- [x] First failure chart from fixed-harness data (2026-12-19):
      `charts.py --filter fixed`. **Ultra [1,0,0,1,1] vs Lightning
      [0,0,...]** — the two-model contrast is real: the strong model
      near-misses (2 tests short) and self-heals; the weak model cannot
      produce working code at all. Cost: Ultra 1.33M tokens/5 steps;
      Lightning exhausted 3M in ~2 steps.
- [ ] Strategy B (checkpoints + rollback) vs these baselines. Open question
      worth watching: Ultra *self-heals* CR-02/03 via later rewrites —
      rollback could destroy that path. Report whatever the data says.

### Phase 3: scoring and strategies
- [x] Strategy B implemented (2026-12-19): `strategies/baseline_b.py` +
      `rollback_on_failure` in the driver; runner `--strategy A|B`. Passed
      step -> git checkpoint; failed/crashed step -> reset to last
      checkpoint; agent history kept. Rollback mechanics verified directly
      in a sandbox. **Run in flight: `ultra-B-5step` vs the A baseline
      `[1,0,0,1,1]`.** Expected dynamic: after rolling back CR-02/03, the
      CR-04 visible suite (which includes those steps' tests) starts red —
      the agent either repairs under that pressure or drowns in it. Either
      outcome is reportable.
- [x] Strategy B measured (2026-12-19): `ultra-B-5step-v2` (clean; v1's
      CR-04/05 were invalidated by NIM connection errors) — **2/5**
      `[1,0,0,1,0]` vs A's 3/5. Key mechanics observed: (1) post-rollback,
      CR-04 started red and the agent **rebuilt CR-02..04 in one step,
      94/94 cumulative** — forced early repair is real; (2) CR-05 then
      failed by one test (108/109 vs A's 109/109); (3) cost: B 3.0M tokens
      / 31 min vs A 1.33M / 22 min. **Verdict: no winner at n=1 — A edged
      B on score and cost, B forced cleaner mid-chain recovery. Taxonomy
      D2 updated with both effects. Do not headline until 3 seeds.**
- [ ] Strategy C (rolling summary memory), D (B+C).
- [ ] Layer-2 rubric judge, `ruff`, `radon`.
- [ ] Anti-cheat hardening (checksum tamper detection already in scoring).
- [ ] Eval runner with caching (chains x models x seeds).

### Phase 4: analysis and launch
- [ ] Charts, failure taxonomy, Streamlit viewer.
- [ ] README with headline chart and one-command quickstart, architecture
      diagram, limitations.
- [ ] CI badge, 45 to 60 second demo video, X thread, careers-form submission.

### Known loose ends
- **Day 2 delivery was interrupted.** A direct write to the owner's machine
  covered CR-01 fully and CR-02 spec plus tests only. The rest came as
  `chain_01.zip`. Verify the file checklist in section 5 and unzip over
  `src/mini_milo/chains/` if anything is missing. Files in the zip are
  identical to any already present.
- **Chain length is 14, final.** The base app already had product validation
  and atomic stock handling, so those planned steps were replaced and every
  later step moved down by one. Owner decided (2026-12-18) **not** to add a
  15th step.
- **Known design hazards** for CR-05 to CR-14 are listed in section 7. Read
  them before authoring any step.
- Owner environment (answered 2026-12-18): Docker Desktop now installed and
  verified (engine 29.10.2, WSL 3.0.5). LLM access is **NVIDIA NIM**
  (OpenAI-compatible, `https://integrate.api.nvidia.com/v1`) — wire it into
  LiteLLM as an OpenAI-style endpoint; develop on a cheap NIM model. LangGraph
  experience still unknown; keep the agent simple and readable.

---

## 5. Repository layout and file checklist

Verify against the real tree. Items not yet created are planned.

```
mini-milo/
├── AGENTS.md                          (this file)
├── README.md
├── pyproject.toml                     (root; add dependencies as phases need)
└── src/mini_milo/
    ├── environment/
    │   └── tinyshop/                  PRISTINE base app. Never edit in place.
    │       ├── app/                   main, db, clock, schemas, repositories,
    │       │   ├── routes/            products, customers, orders
    │       │   └── services/          orders, pricing
    │       ├── tests/                 conftest + test_products/orders/customers
    │       └── pyproject.toml
    ├── chains/
    │   └── chain_01/
    │       ├── CR-01/ .. CR-04/       each: spec.md, tests_hidden/, reference.patch
    │       ├── chain.yaml             step order and metadata
    │       ├── verify_chain.py        proves chain is solvable, tests meaningful
    │       └── README.md
    ├── sandbox.py / tools.py          planned
    ├── agent/                         planned (graph.py, state.py, strategies/)
    ├── scoring/                       planned (tests_layer, rubric_layer, anti_cheat)
    ├── runner/                        planned (run_eval.py)
    ├── analysis/                      planned
    └── viewer/                        planned (Streamlit)
```

**Day 2 file checklist** (all under `src/mini_milo/chains/chain_01/`):
- `CR-01/spec.md`, `CR-01/tests_hidden/test_cr01_product_filters.py`,
  `CR-01/reference.patch`
- `CR-02/spec.md`, `CR-02/tests_hidden/test_cr02_discount_codes.py`,
  `CR-02/reference.patch`
- `CR-03/spec.md`, `CR-03/tests_hidden/test_cr03_code_restrictions.py`,
  `CR-03/reference.patch`
- `CR-04/spec.md`, `CR-04/tests_hidden/test_cr04_loyalty_points.py`,
  `CR-04/reference.patch`
- `chain.yaml`, `verify_chain.py`, `README.md`

**Day 3 file checklist** (same directory; all present as of 2026-12-18):
- `CR-05/spec.md`, `CR-05/tests_hidden/test_cr05_points_redemption.py`,
  `CR-05/reference.patch`
- `CR-06/spec.md`, `CR-06/tests_hidden/test_cr06_order_cancellation.py`,
  `CR-06/reference.patch`
- `CR-07/spec.md`, `CR-07/tests_hidden/test_cr07_tax.py`,
  `CR-07/reference.patch` (rewritten 2026-12-18; the old one was broken)
- `CR-08/spec.md`,
  `CR-08/tests_hidden/test_cr08_refactor_regression.py`,
  `CR-08/reference.patch`
- `chain.yaml` lists all 8 steps; `verify_chain.py` understands
  `kind: refactor` steps (regression net must pass before and after).

**Expected `verify_chain.py` results**

| Step | New tests fail before patch | Full suite after patch |
|---|---|---|
| base | n/a | 8 pass |
| CR-01 | 18 of 20 | 28 pass |
| CR-02 | 25 of 29 | 57 pass |
| CR-03 | 19 of 22 | 79 pass |
| CR-04 | 14 of 15 | 94 pass |
| CR-05 | 12 of 15 | 109 pass |
| CR-06 | 11 of 12 | 121 pass |
| CR-07 | 15 of 16 | 137 pass |
| CR-08 | 0 of 15 (refactor: all pass before too) | 152 pass |
| CR-09 | 13 of 15 | 167 pass |
| CR-10 | 12 of 14 | 181 pass |
| CR-11 | 8 of 11 | 192 pass |
| CR-12 | 12 of 15 | 207 pass |
| CR-13 | 10 of 12 | 219 pass |
| CR-14 | 10 of 14 | 233 pass |

New tests that pass before a patch are "behaviour unchanged" checks. That is
expected. CR-08 is a pure refactor (`kind: refactor`): its regression net must
pass before *and* after, which `verify_chain.py` enforces from `chain.yaml`.

Verified end to end on 2026-12-18 for all 14 steps: `RESULT: chain is
solvable and tests are meaningful` (233 tests after CR-14).

---

## 6. TinyShop: how it works and its current state

### Architecture
FastAPI app, layered: **routes -> services -> repositories -> db (SQLite)**.
Money is **integer cents**. Time comes from an injected clock:
`app.clock.get_clock` is a FastAPI dependency; routes pass `now` into services.
Errors: `NotFoundError` -> 404, `ConflictError` -> 409, validation -> 422, all
as `{"detail": "..."}`.

### Test rules (follow these for every new step)
1. **Black-box only.** Tests use the HTTP API via `TestClient`, never internal
   functions, so agents may restructure freely.
2. **Money in integer cents.** No floats.
3. **Injected clock.** Tests override `get_clock` with a `FakeClock`
   (`tests/conftest.py`), starting at `2026-01-15T10:00:00Z`, advanced with
   `clock.advance(hours=2)`. Never sleep and never call `datetime.now()` in app
   logic.
4. **Fresh SQLite DB per test** (`client` fixture).
5. **Assert specific fields, not whole response dicts**, so later steps can add
   fields without breaking earlier tests. (Exception: base tests that assert a
   product or customer dict; those shapes must not change.)
6. **Specs state rules and worked examples explicitly.** If two reasonable
   developers could differ, the spec is not finished.
7. **Cumulative scoring.** Step N passes only if all tests from the base and
   steps 1..N pass.

### State after CR-14 (what exists now, via reference patches)

Adds on top of the CR-08 state:
- `POST /promotions` (CR-09): `buy_2_get_1_free` targeting a product or a
  category; orders aggregate quantities per product; promotion applies before
  the code percentage; new `promotion_discount_cents` field.
- `POST /orders/{id}/refund` (CR-10): partial refunds,
  `floor(total * line / subtotal)`, cumulative `refunded_cents`, recorded in
  `order_refunds`; money-only (no stock/points/code effects).
- `POST /orders/{id}/ship` and `/deliver` (CR-11): additive
  confirmed -> shipped -> delivered machine; cancel remains confirmed-only.
- `POST /reservations`, `GET /reservations/{id}`,
  `POST /reservations/{id}/release` (CR-12): 15-minute holds that deduct
  stock immediately; lazy expiry (at most once) triggered by reservation
  endpoints and order creation, using the injected clock.
- `GET /audit-log` (CR-13): system-written, in-transaction entries for
  order created/cancelled/refunded and reservation created/released/expired;
  read-only, filterable by `entity_type`/`entity_id`.
- `Idempotency-Key` header on `POST /orders` (CR-14): replay with same
  fingerprint returns the original order with 200; different fingerprint 409;
  failed requests do not consume the key. `GET /products?limit=&cursor=`
  returns `{"items", "next_cursor"}` only when `limit` is present.

### State after CR-08

Adds on top of the CR-04 state below:
- `points_to_redeem` on `POST /orders` (CR-05); `points_redeemed` on orders.
- `POST /orders/{id}/cancel` (CR-06): restores stock, refunds redeemed points,
  subtracts earned points (floored at 0), refunds the code use.
- Optional `tax_region` (CR-07) with a seeded `tax_rates` table (standard:
  general 10%, food 5%, books 0%; luxury: 20% all). Absent `tax_region` means
  **no tax at all**, so pre-CR-07 orders are byte-identical. Tax base is the
  pre-tax total prorated per line (remainder on the last line), half-up per
  line; `total_cents` includes tax; `points_earned` unaffected.
- CR-08 moved all money maths into `app/services/pricing.py` as pure pipeline
  stages composed by `price_order(...)`; `orders.py` only orchestrates.

### State after CR-04

Endpoints:
- `POST /products`, `GET /products` (filters: `active`, `category`,
  `min_price`, `max_price`; ordered by id), `GET /products/{id}`
- `POST /customers`, `GET /customers/{id}` (fields: id, email, name,
  loyalty_points)
- `POST /orders` (optional `code`), `GET /orders/{id}`
- `POST /discount-codes`, `GET /discount-codes/{code}`

Order response: `id, customer_id, status ("confirmed"), subtotal_cents,
discount_cents, total_cents, created_at, discount_code, points_earned, items[]`.

Tables: `products`, `customers`, `orders` (plus `discount_code`,
`points_earned`), `order_items`, `discount_codes` (`id, code` unique and
uppercase, `percent_off`, `expires_at` as UTC ISO text, `max_uses`,
`min_order_cents`, `times_used`).

`create_order` flow today:
1. Customer exists, else 404.
2. Each product exists (404) and is active (409).
3. If `code`: normalise (trim, uppercase), look up (404), then check it is
   usable (409): expired when `now >= expires_at`, used up when
   `times_used >= max_uses`, or subtotal below `min_order_cents`.
4. Stock check (409).
5. Totals: `discount_cents = (subtotal * percent_off + 50) // 100` on the whole
   order (round half up); `total = subtotal - discount`.
6. `points_earned = total_cents // 100`.
7. One transaction: decrement stock, insert order (status `confirmed`), add
   loyalty points, consume one code use, insert items; rollback on any error.
   A rejected order changes nothing.

---

## 7. The chain (14 steps; all done and verified)

Each step: one `spec.md`, hidden tests, and a `reference.patch` that applies on
top of the previous step's result. Mix of feature adds, behaviour changes, one
pure refactor, and cross-cutting changes. Steps 1 to 4 stay easy so the failure
curve has room to fall; difficulty rises from CR-06 onwards.

| # | Change request | Status | Main trap |
|---|---|---|---|
| CR-01 | Product filters and `GET /products/{id}` | done | inclusive bounds, min > max |
| CR-02 | Percentage discount codes | done | half-up rounding on whole order |
| CR-03 | Code expiry, max uses, minimum order | done | injected clock, rejected orders must not consume a use |
| CR-04 | Loyalty points earned | done | points from post-discount total |
| CR-05 | Points redemption (`points_to_redeem`) | done | applied after the code; interacts with CR-02 to CR-04 |
| CR-06 | Order cancellation | done | must undo stock, points, redeemed points, code use |
| CR-07 | Tax by `tax_region` and category | done | absent `tax_region` = no tax; prorated base, remainder on last line |
| CR-08 | Refactor: pricing pipeline | done | no behaviour change; regression net must pass before and after |
| CR-09 | Buy-2-get-1 promotion (`POST /promotions`) | done | opt-in resource; applies before codes; q//3 free units per product |
| CR-10 | Partial refunds | done | refund = floor(total * line / subtotal); cumulative; money-only |
| CR-11 | Order status machine (confirmed -> shipped -> delivered) | done | additive; transitions not idempotent; cancel stays confirmed-only |
| CR-12 | Stock reservations (15-minute holds) | done | holds deduct stock immediately; lazy expiry via injected clock |
| CR-13 | Audit log (`GET /audit-log`) | done | in-transaction writes; rejected ops log nothing |
| CR-14 | Idempotency key + cursor pagination | done | failed requests don't consume a key; replay = 200; pagination only with `limit` |

All specs are final. Every rule is stated explicitly with worked examples.

### Design hazards (read before authoring CR-05 onward)
- **Earlier tests are never edited, so later steps must not contradict them.**
  Cumulative scoring means a contradicting step would make the chain
  unsolvable. If a behaviour change is truly needed, add an explicit
  "supersedes" mechanism in `chain.yaml` and in the scorer, and document it.
  Otherwise redesign the step to be additive.
- **CR-11 (status machine).** Do **not** move point earning to a `paid` state;
  that contradicts CR-04 tests. Keep `confirmed` as the initial status (a base
  test asserts it). Suggested additive design: `confirmed -> shipped ->
  delivered`, cancellation only before `shipped`.
- **CR-12 (reservations).** The base app deducts stock immediately and returns
  `confirmed`. Do not make orders "pending holds". Suggested design: a separate
  `POST /reservations` resource with a 15 minute hold (injected clock) that
  reduces available stock for orders, plus a release of expired holds.
- **CR-06 (cancellation).** Customer points have `CHECK (loyalty_points >= 0)`.
  The spec must define what happens when earned points were already spent
  (e.g. reject with 409, or floor at zero). State it explicitly.
- **CR-05 and CR-07.** Define precisely which field carries the redemption
  value and the tax amount, and whether `total_cents` includes them, so that
  absent-parameter behaviour stays identical to CR-02 to CR-04.
  *(Resolved: CR-05 redeems via `points_to_redeem` and `total_cents` includes
  the redemption; CR-07 uses `tax_region`, absent means no tax and unchanged
  `total_cents`, present means `total_cents` includes tax.)*
- **CR-08 (refactor).** Black-box tests cannot prove structure. Its hidden tests
  are a broad regression net (code + points + tax in combinations); structure
  is judged by the Layer-2 rubric.
- Prefer adding new endpoints and fields over changing existing ones.

### How to author a new step (checklist)
1. Build a scratch copy of TinyShop and apply all earlier patches in order.
2. Write `spec.md`: numbered rules, error codes, response fields, worked
   examples, and "existing behaviour must keep working".
3. Write hidden tests **first**. Run them on the previous state; most must fail.
4. Implement the reference solution in the scratch copy. The whole suite
   (base + all earlier + new) must pass.
5. Generate the patch from `app/` only. In a git repo with a `.gitignore` for
   caches: `git add -A app && git diff --cached -- app > reference.patch`.
   (New files are missed unless staged first.)
6. Update `chain.yaml` (test counts, trap) and the `README.md` table.
7. Run `verify_chain.py`. It must end with the success line.
8. Update section 4 and the expected-results table in section 5.

Pitfalls already hit: committing `__pycache__` pollutes patches; untracked new
files are absent from `git diff`; ambiguous ordering of rules creates arguments
(state the order); whole-dict equality assertions break later steps.

---

## 8. Agent, scoring, and experiments (to build)

### Episode design
For step N the agent receives: the spec for step N, the current workspace code,
and the **visible tests** (base and earlier steps, read-only). It never sees
hidden tests, reference patches, or future specs. Hidden tests for step N are
copied in only at scoring time and removed afterwards.

The agent continues from **its own** previous work, not the reference solution.
Workspace is a fresh copy of `environment/tinyshop` per episode, in Docker.

### Agent graph (LangGraph, SQLite checkpointer)
```
plan -> act (tool loop) -> run_tests -> decide
decide: pass      -> checkpoint (git commit) -> next CR
        fail      -> retry with error feedback (max k)
        exhausted -> rollback to last checkpoint (strategies B/D) or
                     continue from current state (baseline A); mark step failed
```
Tools: `read_file`, `write_file` or `apply_patch`, `run_tests`, git operations.
Cap tokens per step and steps per episode.

### Scoring
- **Layer 1:** cumulative `pytest`. A step passes only if its hidden tests and
  every earlier test pass (this catches regressions).
- **Layer 2:** LLM judge returning a fixed JSON rubric with short reasons:
  did not break earlier features, minimal diff, consistent with architecture,
  no hardcoded test values. Plus `ruff` and `radon` signals.
- **Anti-cheat:** tests mounted read-only; detect edits to tests, hardcoded
  outputs, and skipped tests. Log every incident (a good thread topic).

### Strategies
| Run | Strategy |
|---|---|
| A (baseline) | full conversation history carried forward, no rollback |
| B | test-gated checkpoints with rollback on failure |
| C | rolling summary memory between steps |
| D | B and C combined |

Use 2 to 3 models (one cheap, one strong) and 3 seeds each. Record per run:
success by step index, steps to first failure, tokens and cost per success,
and a **failure taxonomy** (regression, forgot context, wrong file, spec
misread, cheating attempt, tool error, timeout). Store trajectories as JSONL and
load into DuckDB.

Open design decision to settle early: exactly how a failed step is handled in
baseline A (continue from the broken state is the current proposal).

Honesty rule: report results as measured. If the curve does not collapse, make
later tasks harder and rerun, but cap that at two days.

---

## 9. Timeline (about 3 to 4 weeks at ~3 hours a day)

| Week | Goal | Checkpoint |
|---|---|---|
| 1 | Environment and an MVP agent | an agent runs a short chain in Docker; first failure chart exists |
| 2 | Real benchmark | longer chain (to CR-12 or more), Layer-2 rubric, anti-cheat, eval runner, strategy B results |
| 3 | Experiments and viewer | strategies C and D, charts, failure taxonomy, Streamlit viewer, one evidence-backed headline sentence |
| 4 | Polish and launch | README, quickstart tested from a clean clone, CI, demo video, X thread, careers form |

Week 1 detail: Day 1 repo and base app (done); Day 2 CR-01 to CR-04 (done);
Day 3 CR-05 to CR-08; Day 4 sandbox and tools; Day 5 baseline LangGraph agent;
Day 6 run the early chain with one cheap model, log trajectories, first chart.
Do not start a week without its previous checkpoint.

**Two-week fallback:** week 1 as written; in week 2 do only the rubric judge,
strategy B, and a minimal README, then launch. Skip the viewer and strategies C
and D.

---

## 10. Launch plan

- Lead with a 45 to 60 second demo video (viewer replay plus the failure chart).
- X thread: hook (the chart and one claim) -> why long chains break agents ->
  what was built (diagram) -> one surprising finding -> the fix tested with
  before and after -> GitHub link, crediting Ethara's long-horizon research as
  inspiration.
- README must work in one command and state limitations honestly.
- Tag Ethara only once the repo and README are solid, with a specific
  reference to their work.
- Apply through the careers page "Share your details" form with the GitHub
  link, and send a short email or DM. The role lists 2+ years of experience, so
  a polished public project is the way to compensate.
- Ethara is actively hiring, so earlier and good beats later and perfect.

---

## 11. Definition of done for the whole project

- `verify_chain.py` passes for every authored step.
- An agent can run the whole chain end to end in Docker with one command.
- Results show a failure curve for at least 2 models and at least 2 strategies,
  with an honest write-up.
- Public repo with a clear README, passing CI, architecture diagram, and demo.
- The X thread is posted and the application is submitted.
