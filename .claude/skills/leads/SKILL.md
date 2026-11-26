---
name: leads
description: Run one self-learning lead cycle — review past outcomes, tune config.json, run scraper.py, log learnings, and report new leads. Use when the user says /leads, "run the lead cycle", or asks for fresh leads.
---

# Lead cycle (on demand)

Run these steps in order. Optional args: a location (e.g. `/leads United Kingdom`) or `dry` (review and propose changes, but don't run the scraper).

## 1. Load memory
- Read `LEARNINGS.md`, `config.json`, and `output/runs.csv`.
- Read `output/cold_decision_makers.csv`. Count leads per `status` (`replied`, `booked`, `no_reply`, `bad_fit`, or blank), split by company, role title and lead tier.
- Read `output/warm_jobs.csv`, mainly `source_query` and `score`.

## 2. Check the budget
- Add up `cost_usd` in `runs.csv` for the current calendar month. A full run costs about $0.30–0.45.
- If this month's spend plus $0.50 would go over **$5.00**, stop and tell the user. Don't run.

## 3. Learn and tune `config.json` (safe limits)
Only make changes backed by evidence from runs.csv or statuses. Record each one in LEARNINGS.md with the evidence and how to undo it.
- **Warm queries:** after 2+ runs, if a query keeps qualifying under 10% of its jobs (see `query_stats`), swap it for a related query. Keep 4–6 queries.
- **Keywords:** add a paid-ad or volume keyword that keeps showing up in descriptions of high-scoring jobs. Remove one that never matches.
- **Titles:** if a role keeps getting `replied`/`booked`, keep it and add close variants (in both `dm_search_titles` and `dm_title_patterns`). If a role gets 3+ `bad_fit` and no replies, propose dropping it rather than dropping it yourself.
- **Companies:** add companies marked `bad_fit` to `exclude_companies`. Add look-alikes of companies that replied (same industry and size) to `target_companies.txt`, at most 5 per run.
- **Off-limits (propose under "Proposed changes" instead):** `location`/`dm_location`, `max_target_companies` above 20, the $0.25 per-call cap, the Apify actors, or anything in `scraper.py`'s guardrails.
- Validate the result with `./bin/py -c "import scraper; scraper.load_config()"`.

## 4. Run
```bash
./bin/py scraper.py --mode all            # or add --location "<arg>" if the user gave one
```
The script skips companies searched in the last `research_after_days` days, so repeat runs find new people.

## 5. Record and report
- Add a dated entry at the top of LEARNINGS.md "Run history": the numbers from the new `runs.csv` row, what changed and why, anything odd (empty results, failed actor calls, loose company matches), and new hypotheses.
- Report to the user in a few lines:
  - new warm jobs and new decision-makers, with the top 5 of each
  - config changes made, and changes waiting for their approval
  - spend this month vs the $5 budget
  - a reminder to fill in `status` (and optional `notes`) for contacted leads in `output/cold_decision_makers.csv`, since that is what the next cycle learns from
