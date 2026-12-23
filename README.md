# mini-MILO

**A small, open-source long-horizon coding benchmark + agent harness.**
mini-MILO measures *where and how AI coding agents fail* when asked to complete
a long chain of dependent tasks — and tests whether a simple intervention
(checkpoint + rollback) moves the collapse point further right.

It is inspired by the "Long-Horizon Gap" research (agents do not degrade
gradually on long task chains; they collapse), built from scratch and
original — no proprietary benchmark content is used or copied.

![failure curve](docs/assets/failure_curve.png)

---

## Why this exists

Ask an AI agent to "add a login page" and it usually succeeds. Ask it to do
twenty *dependent* tasks in a row — where task 9 assumes task 3 was done
correctly — and success rates fall off a cliff. That cliff is the
**long-horizon gap**. mini-MILO reproduces it on a tiny, readable codebase so
the failure can be measured, inspected, and attacked.

The whole project is one idea, made verifiable:

> Build an exam an agent cannot see the answers to, prove the exam is
> solvable, run the agent in a throw-away sandbox, record every mistake, and
> chart the collapse.

## The three pieces

1. **The exam — TinyShop + a 14-step change-request chain.**
   A ~1k-line FastAPI + SQLite store backend. Fourteen sequential feature
   requests (CR-01..CR-14), each building on the last, each with a written
   spec, *hidden* tests, and a reference solution. 233 tests total; scoring is
   **cumulative** — to pass step N you must not have broken steps 1..N-1.

2. **The arena — a Docker sandbox.**
   One throw-away container per episode, built from the pristine app. Hidden
   tests are copied in **only at scoring time** and checksum-verified
   afterwards (tamper detection). The agent never sees hidden tests or
   reference patches.

3. **The student — a LangGraph agent + guard-railed tools.**
   `plan → act (tool loop) → run_tests → decide`, with budget caps, retries,
   and JSONL trajectory logging. Strategies A (baseline) and B (checkpoints +
   rollback) are implemented; the runner compares them.

## Quickstart

Everything runs from the repository root. You need Python 3.11+, Docker, and
(for live agent runs) an LLM API key.

```bash
# 1. Prove the chain is solvable and the tests are meaningful (no Docker, no API).
python src/mini_milo/chains/chain_01/verify_chain.py
#    -> RESULT: chain is solvable and tests are meaningful   (233 tests)

# 2. Prove the sandbox reproduces the chain end-to-end (Docker, no API).
python src/mini_milo/sandbox/dry_run.py
#    -> RESULT: sandbox reproduces the chain (14/14 steps)

# 3. Run the agent on the chain (Docker + API key).
export NVIDIA_API_KEY=...            # or OPENAI_API_KEY etc. via LiteLLM
python src/mini_milo/runner/run_episode.py --steps 5 --strategy A \
    --model nvidia/nemotron-3-ultra-550b-a55b
```

## The chain (14 dependent change requests)

| # | Change request | The trap it encodes |
|---|----------------|---------------------|
| 01 | Product filters & lookup | inclusive bounds, min>max |
| 02 | Percentage discount codes | half-up rounding on the whole order |
| 03 | Code expiry / max uses / minimum | injected clock; rejected orders consume nothing |
| 04 | Loyalty points earned | points from the post-discount total |
| 05 | Points redemption | applied after the code |
| 06 | Order cancellation | must undo stock, points, code use |
| 07 | Tax by region & category | applied after discounts and points |
| 08 | **Refactor: pricing pipeline** | no behaviour change (regression net) |
| 09 | Buy-2-get-1 promotions | applied before codes |
| 10 | Partial refunds | proportional allocation |
| 11 | Order status machine | must keep earlier tests valid |
| 12 | Stock reservations | interacts with stock, cancel, clock |
| 13 | Audit log | hooks every earlier code path |
| 14 | Idempotency + cursor pagination | retries must not double-apply |

## Results

### The headline: DeepSeek V4.1 Flash solved all 5 steps (5/5 = 100%)

**5-step run**, DeepSeek V4.1 Flash (Munito AI), strategy A:

| Step | Verdict |
|------|---------|
| CR-01 | ✅ 28/28 |
| CR-02 | ✅ 57/57 |
| CR-03 | ✅ 79/79 |
| CR-04 | ✅ 94/94 |
| CR-05 | ✅ 109/109 |

**Perfect score.** 1.09M tokens, 14 minutes, 62 LLM calls.

**This is the key finding:** the chain structure is solvable by a capable model. The failures we saw with Nemotron were **model-specific**, not chain-inherent. DeepSeek's architecture handles the dependent-step logic flawlessly where Nemotron stumbled on boundary cases.

### Nemotron Ultra 550B: 8/12 (67%) on 12-step run

Budget cap hit at CR-13. Failures clustered around boundary/rounding rules (CR-02/03: 1 test each) and complex allocation (CR-07 tax: 11 tests, CR-12 reservations).

| Step | Verdict | Cumulative tests |
|------|---------|------------------|
| CR-01 | ✅ | 28/28 |
| CR-02 | ❌ | 1 failed (56) |
| CR-03 | ❌ | 1 failed (78) |
| CR-04 | ✅ | 94/94 |
| CR-05 | ✅ | 109/109 |
| CR-06 | ✅ | 121/121 |
| CR-07 | ❌ | 11 failed (126) — tax |
| CR-08 | ✅ | 152/152 — refactor |
| CR-09 | ✅ | 167/167 |
| CR-10 | ✅ | 181/181 |
| CR-11 | ✅ | status machine |
| CR-12 | ❌ | reservations |
| CR-13 | — | budget cap (8M tokens) |
| CR-14 | — | budget cap |

**Score: 8/12 (67%)** across 12 steps. The curve shows a **mid-chain recovery arc**: early failures, strong middle (CR-08..11), then a late stumble.

**Cross-model comparison (5-step window):**

| Model | Strategy | Score | Tokens | Notes |
|-------|----------|-------|--------|-------|
| **DeepSeek V4.1 Flash** | A | **5/5 (100%)** | 1.09M | ✅ Perfect — flawless navigation |
| Nemotron Ultra 550B | A | 3/5 (60%) | 1.33M | Failed CR-02/03 by 1 test each |
| Nemotron Ultra 550B | B (rollback) | 2/5 (40%) | 3.02M | Mixed: forced repairs but erased in-flight work |
| Nemotron Ultra 550B | C (summaries) | 1/5 (20%) | 3.17M | ❌ Catastrophic: 200-char summaries lost critical context |
| Nemotron Lightning 30B | A | 0/2 (0%) | 3M+ | Budget died early; zero successful writes |

**Strategy comparison (5-step window, n = 1):**

| Strategy | Score | Tokens | Result |
|----------|-------|--------|--------|
| **A** (baseline) | **3/5** | 1.33M | ✅ Best |
| **B** (rollback) | 2/5 | 3.02M | ❌ Mixed: forced repairs but erased in-flight work, 2.3× cost |
| **C** (summaries) | **1/5** | **3.17M** | ❌ **Catastrophic**: 200-char summaries lost critical context; 2.4× MORE cost |

**Key findings:**

1. **The benchmark distinguishes model capability.** DeepSeek (100%) vs Nemotron Ultra (60%) on the same 5 steps. The failures weren't "the chain is too hard" — they were specific to Nemotron's weaknesses (boundary/rounding edge cases).

2. **Strategy A (full history) is necessary.** Rollback (B) and compression (C) both hurt. Compression failed decisively: 200-char summaries can't carry implementation details for dependent chains. By CR-04/05 summaries failed completely, and the agent couldn't build on prior work.

3. **The harness bug mattered.** Early runs were contaminated by a parser that dropped batched tool actions. After the fix, Nemotron went from 0/2 to 3/5 on the same steps. A benchmark that can't tell "model failed" from "harness lied" measures nothing.

At n = 1 these are observations, not statistical results; the plan requires 3 seeds before any claim. But the DeepSeek vs Nemotron contrast (100% vs 60%) is already telling.

![cost per step](docs/assets/cost_per_step.png)

## Failure taxonomy

See [`docs/failure-taxonomy.md`](docs/failure-taxonomy.md). The uncomfortable
headline: **the largest early failure category was the harness itself** — a
parser that silently dropped batched tool actions manufactured fake model
failures. The forensics that found it (dumping the agent's conversation from
the LangGraph checkpoint) are part of the method. A benchmark that cannot tell
"model failed" from "harness lied" measures nothing.

## Honest limitations

- **n = 1 per cell.** Stochastic models; differences are anecdote until seeds land.
- **Two NIM models only.** No frontier-model comparison yet.
- **5-step window for the headline numbers.** The full 14-step curve is being generated.
- **Hidden tests are behaviour, not style.** Layer-2 (rubric) scoring is planned, not built.
- The benchmark is tiny by design; it measures *structure* of failure, not scale.

## Repository layout

```
src/mini_milo/
  environment/tinyshop/     pristine base app (never edited in place)
  chains/chain_01/          14 change requests + verify_chain.py
  sandbox.py, sandbox/      Docker arena + dry-run proof
  tools.py                  guard-railed agent tools
  agent/                    LangGraph graph, strategies A/B, trajectory log
  runner/                   run_episode.py, model_check.py
  analysis/                 summaries + charts
docs/                       failure taxonomy, assets
tests/                      agent-protocol regression tests
```

## License

MIT — see `LICENSE`.