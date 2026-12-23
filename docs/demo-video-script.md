# Demo Video Script (45-60 seconds)

**Target audience:** Ethara.AI engineers, AI researchers, technical recruiters  
**Goal:** Show the benchmark, the key finding, and the rigor in under a minute

---

## [0:00-0:05] Hook

**Visual:** Failure curve chart (DeepSeek 5/5 flat line at top, Nemotron dropping to 3/5)

**Voiceover:**  
"I built a benchmark that measures where AI coding agents fail on long chains of dependent tasks."

---

## [0:05-0:15] The Problem

**Visual:** Quick cuts of the 14 CR specs scrolling (CR-01 through CR-14)

**Voiceover:**  
"Ask an AI to do twenty *dependent* tasks in a row — where task 9 assumes task 3 was done correctly — and success rates fall off a cliff. That's the long-horizon gap."

---

## [0:15-0:25] The Setup

**Visual:** Terminal showing `verify_chain.py` output: "RESULT: chain is solvable and tests are meaningful (233 tests)"

**Voiceover:**  
"I built TinyShop — a 14-step change-request chain with 233 hidden tests. Each step builds on the last. Scoring is cumulative: to pass step 7, you can't have broken steps 1-6."

---

## [0:25-0:35] The Finding

**Visual:** Side-by-side comparison table:
```
DeepSeek V4.1 Flash:  5/5 (100%)  ✅
Nemotron Ultra 550B:  3/5 (60%)   ❌ (CR-02, CR-03 failed by 1 test)
```

**Voiceover:**  
"The result: DeepSeek solved all 5 steps flawlessly. Nemotron failed 2 by single tests. The chain is solvable — the failures were model-specific, not chain-inherent."

---

## [0:35-0:45] The Rigor

**Visual:** Quick cuts:
- Failure taxonomy doc (showing "harness-caused" section)
- Terminal showing the batched-actions bug fix commit
- CI badge: "CI passing"

**Voiceover:**  
"Along the way, I found a harness bug that manufactured fake model failures. After the fix, Nemotron went from 0/2 to 3/5. A benchmark that can't tell 'model failed' from 'harness lied' measures nothing."

---

## [0:45-0:55] The Close

**Visual:** GitHub repo page (https://github.com/farhan19121/mini-Milo) with README visible

**Voiceover:**  
"Everything is open source: the chain, the sandbox, the agent, the data. Inspired by Ethara's long-horizon research."

**Text overlay:**  
"github.com/farhan19121/mini-Milo"

---

## [0:55-1:00] Call to Action (optional)

**Visual:** Same GitHub page, zoom in on the README results table

**Voiceover:**  
"If you're building RL environments for AI agents, I'd love to hear what you think."

---

## Production Notes

**Tools needed:**
- Screen recording (OBS, Loom, or QuickTime)
- Terminal (PowerShell on Windows)
- Text editor for the comparison table
- GitHub repo page

**Music:** Subtle, non-distracting (lo-fi or ambient electronic)

**Pacing:** Aim for 55-58 seconds. If it runs long, cut the "Call to Action" section.

**Alternative ending:** If you want to emphasize the career angle, end with:
"I built this to understand Ethara's problem space. The repo is public, the data is honest, and the code is readable."

---

## Key Messages (in priority order)

1. **The benchmark works** — it's verified solvable, 233 tests, cumulative scoring
2. **It distinguishes models** — DeepSeek 100% vs Nemotron 60% on the same steps
3. **The rigor is real** — found and fixed a harness bug, documented the failure taxonomy
4. **It's open source** — public repo, CI, honest documentation

---

## What NOT to Include

- ❌ Strategy C's catastrophic failure (distracts from the main finding)
- ❌ The budget cap issues (technical detail, not the point)
- ❌ Docker instability (infrastructure problem, not the benchmark's fault)
- ❌ Too much code detail (keep it high-level; the repo is for deep dives)

---

## Follow-up Content Ideas (if the video performs well)

1. **Deep dive:** "How I found the batched-actions bug" (5-min technical explainer)
2. **Strategy comparison:** "Why rollback and compression failed" (academic angle)
3. **Future work:** "What I'd test next with more API credits" (shows ambition)
