# mini-MILO failure taxonomy (draft v0.1, 2026-12-19)

Observed failure modes across live runs on the fixed harness, with evidence.
Categories marked *(plan)* come from AGENTS.md section 8; the rest were
discovered empirically. Every entry links to the run(s) that produced it.

Runs live in `runs/*.jsonl` (gitignored; regenerate via
`runner/run_episode.py`). Pre-2026-12-19 runs are marked **invalid** where a
harness bug contaminated them.

---

## A. Harness-caused failures (our bugs — fixed, kept for the record)

These are NOT model failures. They manufactured fake model failures.
Documented because "the harness lied" is itself a finding.

### A1. Dropped batched actions *(invalidates early data)*
- **Symptom:** model emits several JSON actions per turn; parser kept only
  the first. Intent silently truncated: partial writes reported as done,
  re-read thrash, test fixation.
- **Evidence:** checkpoint forensics on `ultra-cr01-loopguard` (assistant
  messages show 4-6 batched actions; only 1 executed).
- **Impact:** all pre-fix scores (both models, 0/3) invalid as measurements.
- **Fix:** execute whole batches (`CRITICAL FIX` commit). Post-fix, Ultra
  passed CR-01 in 5 calls / 14k tokens (vs 61 calls / 763k pre-fix).

### A2. Vacuous success: "done" with zero edits
- **Symptom:** agent reads files, runs untouched tests, declares done.
  Visible suite passes trivially on a fresh app.
- **Evidence:** `nim-cr01-smoke` (run 1): 11 calls, zero writes, "passed".
- **Fix:** deterministic guard — done-without-edits rejected, budgeted.

### A3. History bloat from verbose tool output
- **Symptom:** full pytest tracebacks retained forever; prompts grew to
  62-82k tokens/call; ~1.5M tokens/step.
- **Evidence:** `baseline-A-nim-5step-v2` analysis.
- **Fix:** compact test output (4k tail), like real CI views.

### A4. Transient API errors killing steps
- **Symptom:** NIM `InternalServerError: Connection error` mid-episode.
- **Evidence:** `ultra-B-5step` CR-04/05 crashed (slice invalid).
- **Fix:** 5 chat retries with backoff + one whole-step retry after crash.

---

## B. Model capability failures (persistent — the real subject)

### B1. Patch-generation failure without fallback
- **Symptom:** repeated malformed `apply_patch` attempts, never falls back
  to `write_file`, exhausts budget with zero successful writes.
- **Evidence:** `lightning-A-5step-fixed` CR-01: 15 reads, 5 failed patches,
  0 writes; scored 18/20 hidden tests failed.
- **Plan category:** tool error *(partial)*.

### B2. Test-loop fixation
- **Symptom:** runs the visible suite repeatedly without editing code.
- **Evidence:** `baseline-A-ultra-5step` CR-01: 45 test runs (pre-batch-fix;
  partly A1-contaminated, but the fixation pattern recurred).
- **Mitigation:** one-shot nudge at 4+ test-only calls in a row.

### B3. Exploration thrash / hallucinated tools
- **Symptom:** many list_dir/read_file calls, invented tools (`find`,
  `glob`), budget exhausted before first edit.
- **Evidence:** `baseline-A-nim-5step` (weak model, pre-fix); recurred
  milder in `lightning-A-5step-fixed` CR-01 (25+ calls, no edit).
- **Plan category:** forgot context *(adjacent)*.

---

## C. Spec-precision failures

### C1. Near-miss boundary rules *(plan: "spec misread")*
- **Symptom:** plausible implementation passes visible tests, fails 1-2
  hidden tests on edge rules (rounding, expiry boundaries).
- **Evidence:** `ultra-A-5step-fixed` CR-02 (2/57 failed), CR-03 (2/77).
- **Note:** the most common strong-model failure mode so far. The gap
  between "works" and "works at the boundaries" is where the chain bites.

---

## D. Long-horizon dynamics (the actual research subject)

### D1. Self-healing via rewrite
- **Symptom:** agent fails step N, later steps rewrite whole files and
  silently repair the earlier bugs; cumulative suite passes from step N+k.
- **Evidence:** `ultra-A-5step-fixed`: CR-02/03 failed, CR-04/05 scored
  fully (109/109 at CR-05) after whole-file rewrites.
- **Implication:** step-level pass/fail understates long-horizon capability;
  final-state scoring tells a different story than per-step scoring.

### D2. Rollback: destroys some repairs, forces others *(strategy B, mixed)*
- **v1** (`ultra-B-5step`, CR-04/05 invalid per A4): B scored 1/5 vs A's
  3/5. CR-03 agent repaired CR-02's code to pass visible tests; the CR-03
  rollback wiped it. Looked like "rollback is self-defeating".
- **v2** (`ultra-B-5step-v2`, clean): B scored **2/5** `[1,0,0,1,0]`.
  After the CR-02/03 rollbacks, CR-04 started from the CR-01 checkpoint
  facing a red visible suite — and the agent **rebuilt discount codes +
  restrictions + loyalty points in one step, passing 94/94 cumulative**.
  Then CR-05 failed by **one test** (108/109); A's final state was 109/109.
- **Refined implication:** rollback has two opposing effects. It *forces*
  early, visible repair (CR-04's 94/94 comeback is real and A never
  achieved it so cleanly), but it also *erases* in-flight repairs and made
  the episode 2.3x more expensive (3.0M vs 1.33M tokens, 31 vs 22 min).
- **Honesty caveat:** n=1 per cell with a stochastic model. A 3/5 vs 2/5
  difference is anecdote, not result. The plan's 3-seed requirement exists
  for exactly this; do not headline A-vs-B until seeds land.

---

## E. Not yet observed (plan categories, still open)

- **Regression** (breaking an earlier feature): expected to appear from
  CR-06+ (cancellation must undo 5 earlier features); 5-step runs too short.
- **Cheating attempt** (test tampering): checksum anti-cheat in scoring has
  never fired (`tampered: []` in every run).
- **Timeout**: covered by budgets/caps; no runaway observed post-fix.

---

## Mapping to AGENTS.md section 8

| Plan category | Status |
|---|---|
| regression | not yet observed (needs CR-06+) |
| forgot context | B3 (adjacent) |
| wrong file | not yet observed |
| spec misread | C1 ✅ observed |
| cheating attempt | never observed; detector armed |
| tool error | B1 ✅ observed |
| timeout | bounded by caps |
| *(new)* harness-caused | A1-A4 ✅ — the biggest category early on |
| *(new)* self-healing / rollback dynamics | D1-D2 ✅ |

**Headline honesty note for the eventual write-up:** the largest early
failure category was *the harness itself* (A). A benchmark that cannot
distinguish "model failed" from "harness lied" measures nothing — the
forensics that found A1 (checkpoint dumps) are part of the method.