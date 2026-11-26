# LinkedIn Ad Creative Lead Agent (Warm + Cold)

## Mission
Build and maintain a two-stage Python lead pipeline (`scraper.py`) that finds:
1. **Warm Leads (`output/warm_jobs.csv`)**: Recent LinkedIn job postings needing high-volume paid ad creatives.
2. **Cold Leads (`output/cold_decision_makers.csv`)**: Decision-makers (Heads of Growth, Performance Marketing Leads, Creative Directors, Founders) at those hiring companies and target brands who can commission ad creative work directly.

## Tools & Safety Rules
- **Data Source**: Use `apify-client` Python SDK only (no direct LinkedIn login or browser scraping).
  - For Warm Jobs: `valig/linkedin-jobs-scraper`
  - For Cold Decision Makers: Use an active no-cookie Apify LinkedIn People/Profile Search actor (e.g., `harvestapi/linkedin-profile-search`).
- **Cost Cap**: ALWAYS pass `max_total_charge_usd=0.25` per Actor call to protect the user's free $5/month Apify credit.
- **Secrets**: Load `APIFY_TOKEN` from `.env`. Never commit `.env` or `output/`.

## Stage 1: Warm Leads (Active High-Volume Ad Jobs)
- **Queries** (`datePosted: "r604800"`, `limit: 50` per query):
  `"Performance Designer"`, `"Ad Creative Designer"`, `"Paid Social Designer"`, `"Creative Strategist"`, `"Motion Designer paid ads"`
- **Default Location**: `"United States"` (override via `--location`, e.g., `"Germany"`, `"DACH"`, `"United Kingdom"`).
- **Filter & Score**:
  - Must match >=1 Paid Ad keyword: `meta ads`, `facebook ads`, `instagram ads`, `tiktok`, `paid social`, `paid media`, `performance marketing`, `youtube ads`, `ugc`
  - Must match >=1 Volume/Testing keyword: `high volume`, `volume`, `rapid`, `fast-paced`, `iteration`, `a/b test`, `creative testing`, `variations`, `weekly`, `daily`, `scaling`, `direct response`
- **Save to `output/warm_jobs.csv`** (deduplicated by `job_id`):
  `scraped_date`, `job_id`, `title`, `company`, `company_url`, `location`, `posted_date`, `score`, `volume_signals`, `job_url`

## Stage 2: Cold Leads (Decision Makers Who Can Hire / Commission You)
- **Target Companies**: Take the top unique companies from `warm_jobs.csv` (plus optional seed companies in `target_companies.txt`).
- **Target Titles to Search at Those Companies** (only these four roles are kept):
  `"Founder"` (incl. Co-Founder), `"Head of Growth"`, `"Creative Director"`, `"Performance Marketing Lead"` (Lead/Head/Director/Manager/VP of Performance Marketing)
- **Decision-Maker Location**: US-based only (`--dm-location`, default `"United States"`). Profiles whose location doesn't mention the United States or a US state are dropped.
- **Lead Tier Tagging**:
  - `Warm-Adjacent`: Decision-maker at a company currently hiring for an ad creative role.
  - `Cold-Outbound`: Decision-maker at a target company without an active job post.
- **Save to `output/cold_decision_makers.csv`** (deduplicated by `profile_url`; user-owned `status`, `notes` columns preserved):
  `scraped_date`, `full_name`, `role_title`, `company`, `location`, `lead_tier`, `outreach_hook`, `profile_url`

## Workflow When Asked to Run
1. Build/update `scraper.py` with CLI flags `--mode warm`, `--mode cold`, or `--mode all` (default: `all`).
2. Populate `outreach_hook` automatically (e.g., *"Saw [Company] is hiring a [Job Title] for Meta/TikTok ad testing—happy to share 3 ad concepts"*).
3. Run the script and print a summary of top warm jobs and matched decision-makers.

## Self-Learning Mode (on demand: `/leads`)
- Run with the `/leads` command (`.claude/skills/leads/SKILL.md`). There is no schedule; it runs only when the user asks.
- **Memory files**: `LEARNINGS.md` (decisions, hypotheses, run history), `config.json` (all tunable search settings), `output/runs.csv` (per-run stats and cost), `output/searched_companies.json` (companies skip re-search for `research_after_days`).
- **Feedback loop**: the user fills `status` (`replied` / `booked` / `no_reply` / `bad_fit`) and `notes` in `output/cold_decision_makers.csv`. The scraper never overwrites these columns.
- **Guardrails**: monthly Apify spend ≤ $5 (check `runs.csv` before running). Never change the $0.25 per-call cap, the actors, or the locations without user approval; propose those changes in `LEARNINGS.md` instead.

## Docker Sandbox (`sbx`)
- Runs Claude Code + the scraper in an isolated microVM; the project folder is mounted read-write, so `output/`, `LEARNINGS.md` and `config.json` changes land on the host.
- Python: always call `./bin/py` (uses `.venv` on macOS, `.venv-linux` in the sandbox; build it with `bash sandbox/setup.sh`).
- `APIFY_TOKEN` comes from an `sbx secret set-custom` secret for `api.apify.com`: inside the sandbox it is a placeholder the host proxy swaps for the real token. Network egress is limited by `sbx policy`; `api.apify.com` must be allowed.
- Host helper: `bash sandbox/sbx.sh init|claude|run|shell|rm`.
