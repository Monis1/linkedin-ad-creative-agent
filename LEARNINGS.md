# Lead Agent Learnings

Memory for the `/leads` cycle. Read this before every run and add to it after every run.
Newest entries at the top. Every config change records **what**, **why** (with evidence), and **how to undo it**.

## Proposed changes (need user approval)
_Changes outside the safe tuning limits: new countries, new actors, budget changes, more companies per run._

- (none yet)

## Open hypotheses to test
- The warm query "Motion Designer paid ads" may return few qualified jobs. Check `query_stats` in `output/runs.csv` once the next run records per-query numbers.
- Agencies (e.g., Rise and Shine and Partners, 829 Studios, Click Here Digital) may convert differently from in-house brands (Fanatics, Bloom Nutrition, HexClad). Compare once leads have a `status`.

## Run history

### 2026-11-20: first US run (baseline)
- 250 raw jobs → 64 qualified → 54 unique. 20 companies searched → 50 profiles → 30 US decision-makers (28 Warm-Adjacent, 2 Cold-Outbound). Cost $0.305.
- Fixes: profile roles are under `currentPositions`. Bare metro names ("Greater Boston") count as US, because the people search is already US-only.
- Loose company matches to verify: "Ramsey Financial Solutions" (searched as Ramsey Solutions) and "Golden Bridge Pet Brands" (searched as Golden Pet Brands).
- No config changes yet: there is no outcome data to learn from.
