# X Thread Posting Guide

## Pre-Flight Checklist

Before posting, make sure:
- [ ] Repo is public: https://github.com/farhan19121/mini-Milo
- [ ] CI is passing (check the Actions tab)
- [ ] README shows the DeepSeek 5/5 result prominently
- [ ] You have the failure curve chart ready (runs/charts/failure_curve.png or docs/assets/failure_curve.png)
- [ ] (Optional) Demo video is recorded and ready to upload

---

## The Thread (6 tweets)

### Tweet 1/6 — The Hook

**Text:**
```
I built a benchmark that measures where AI coding agents fail on long chains of dependent tasks.

The result: DeepSeek solved all 5 steps flawlessly. Nemotron failed 2 by single tests.

Here's what I learned →
```

**Media:** Attach the failure curve chart (`docs/assets/failure_curve.png`)

**Why this works:**
- Leads with the surprising result (100% vs 60%)
- "Here's what I learned" promises value
- The chart is the visual hook

---

### Tweet 2/6 — The Problem

**Text:**
```
The problem: AI agents don't degrade gradually on long task chains. They collapse.

Ask an agent to do 20 *dependent* tasks (task 9 assumes task 3 was done right) and success rates fall off a cliff.

Ethara calls this the "Long-Horizon Gap." I built a tiny replica to measure it.
```

**Media:** None (or a quick screenshot of the 14 CR specs if you want visual variety)

**Why this works:**
- Names the phenomenon (Long-Horizon Gap)
- Credits Ethara's research (shows you understand their work)
- "Tiny replica" sets expectations (it's not trying to replace MILO-Bench)

---

### Tweet 3/6 — The Setup

**Text:**
```
The setup:

• 14 dependent change requests (each builds on the last)
• 233 hidden tests (agent never sees them)
• Docker sandbox (one container per episode)
• LangGraph agent + guard-railed tools

Scoring is cumulative: to pass step 7, you can't have broken steps 1-6.
```

**Media:** Screenshot of the terminal showing `verify_chain.py` output: "RESULT: chain is solvable and tests are meaningful (233 tests)"

**Why this works:**
- Bullet points are scannable
- Shows the rigor (233 tests, hidden, cumulative)
- The verification proof builds credibility

---

### Tweet 4/6 — The Finding

**Text:**
```
The finding:

DeepSeek V4.1 Flash:  5/5 (100%)  ✅
Nemotron Ultra 550B:  3/5 (60%)   ❌

The chain is solvable. The failures were model-specific, not chain-inherent.

DeepSeek's architecture handles dependent-step logic flawlessly where Nemotron stumbled on boundary cases.
```

**Media:** Screenshot of the comparison table from the README (or recreate it as an image)

**Why this works:**
- The core result, clearly stated
- "Model-specific, not chain-inherent" is the key insight
- Names the models (shows you tested real ones)

---

### Tweet 5/6 — The Rigor (Bonus Insight)

**Text:**
```
Bonus: I found a harness bug that manufactured fake model failures.

The parser dropped batched tool actions. After the fix: Nemotron went from 0/2 → 3/5.

A benchmark that can't tell "model failed" from "harness lied" measures nothing.
```

**Media:** Screenshot of the commit message or the regression test file

**Why this works:**
- Shows self-awareness (you found your own bug)
- "Harness lied" is memorable
- Demonstrates scientific rigor (forensics, regression tests)

---

### Tweet 6/6 — The Close

**Text:**
```
Everything is open source:

• 14-step chain, 233 tests, verified solvable
• Failure taxonomy, strategy comparisons (A/B/C)
• Docker sandbox, LangGraph agent, CI

Repo → https://github.com/farhan19121/mini-Milo

Inspired by @ethara_ai's long-horizon research.
```

**Media:** Screenshot of the GitHub repo page (README visible)

**Why this works:**
- Clear call-to-action (the repo link)
- Tags Ethara (they'll see it)
- "Inspired by" shows respect for their work without claiming affiliation

---

## Posting Strategy

### Timing
- **Best days:** Tuesday-Thursday (weekday mornings EST)
- **Best time:** 9-11 AM EST or 12-2 PM EST
- **Avoid:** Friday afternoon, weekends, major news events

### Engagement Tactics
1. **Reply to your own thread** with additional details (e.g., "Here's the failure taxonomy doc" or "The harness bug forensics are in docs/failure-taxonomy.md")
2. **Pin the first tweet** to your profile
3. **Share in relevant communities:**
   - AI/ML Discord servers
   - Reddit (r/MachineLearning, r/LocalLLaMA)
   - LinkedIn (if you have a professional network)
4. **Tag intelligently:**
   - @ethara_ai (they'll see it)
   - @LangChainAI (if you want LangGraph visibility)
   - Don't spam-tag; 1-2 relevant mentions is enough

### What to Expect
- **Low engagement is normal** — technical threads don't go viral like hot takes
- **The goal is quality over quantity** — you want 5-10 thoughtful replies, not 100 "cool project!" comments
- **Ethara's team may or may not see it** — but the repo is the real deliverable; the thread is the wrapper

---

## Follow-Up Posts (Optional)

If the thread performs well, consider:

### Post 2: Deep Dive
```
Someone asked about the harness bug. Here's how I found it:

1. Nemotron was "thrashing" (re-reading files, running tests repeatedly)
2. Dumped the LangGraph checkpoint database
3. Found the assistant messages had 4-6 batched actions, but only 1 executed
4. Fixed the parser, added regression tests

Full forensics in docs/failure-taxonomy.md
```

### Post 3: Strategy Comparison
```
I tested 3 agent strategies:

A (baseline): 3/5 — full history, no rollback
B (rollback): 2/5 — forced repairs but erased in-flight work
C (summaries): 1/5 — catastrophic failure, 200-char summaries lost context

Conclusion: unbounded history is expensive but necessary for dependent chains.
```

---

## Alternative: Single-Post Version (if thread feels too long)

```
I built a benchmark that measures where AI coding agents fail on long chains of dependent tasks.

The result: DeepSeek solved all 5 steps flawlessly (100%). Nemotron failed 2 by single tests (60%).

The chain is solvable — the failures were model-specific, not chain-inherent.

Everything is open source: 14-step chain, 233 tests, verified solvable, failure taxonomy, strategy comparisons.

Repo → https://github.com/farhan19121/mini-Milo

Inspired by @ethara_ai's long-horizon research.
```

**Media:** Failure curve chart + GitHub repo screenshot (as a 2-image post)

---

## Post-Posting Checklist

After posting:
- [ ] Pin the first tweet
- [ ] Reply to your own thread with additional resources
- [ ] Share in 2-3 relevant communities
- [ ] Monitor replies for the first 24 hours
- [ ] Respond to thoughtful comments (ignore trolls)
- [ ] Update your profile bio to link the repo (if relevant)

---

## What Success Looks Like

**Minimum:** Ethara's team sees it and remembers your name when reviewing applications.

**Ideal:** 2-3 thoughtful replies from people in the AI/ML community, 10-20 stars on the repo, 1-2 job inquiries.

**Dream:** Ethara's team reaches out directly, or you get referenced in a future discussion about long-horizon benchmarks.

All of these are achievable with a single well-crafted thread + a solid repo. The work is done; now it's about visibility.
