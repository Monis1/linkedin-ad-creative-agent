# LinkedIn Ad Creative Lead Agent

A self-learning lead agent for freelance ad creative designers. It finds:

- **Warm leads**: recent LinkedIn job posts from companies that need *high-volume* paid ad creatives (Meta, TikTok, YouTube, UGC, creative testing).
- **Cold leads**: the decision-makers at those companies (Founders, Heads of Growth, Creative Directors, Performance Marketing Leads) who can hire you directly, each with a ready-made outreach hook.

It runs as a [Claude Code](https://claude.com/claude-code) agent inside a [Docker Sandbox](https://www.docker.com/products/docker-sandboxes/), so the AI works in an isolated microVM and never sees your real API token.

## How it works

```
/leads  ──►  Claude Code (in a Docker Sandbox)
              1. reads past results + your feedback (replied / booked / bad_fit)
              2. tunes config.json within safe limits, logs why in LEARNINGS.md
              3. runs scraper.py
                   Stage 1: Apify job search → keyword filter + score → warm_jobs.csv
                   Stage 2: Apify people search at those companies → cold_decision_makers.csv
              4. reports new leads and monthly spend
```

`scraper.py` itself is plain Python with no AI. It uses the [Apify](https://apify.com) actors `valig/linkedin-jobs-scraper` and `harvestapi/linkedin-profile-search`. It never logs in to LinkedIn and never drives a browser.

## Cost guardrails

- Every Apify call is capped at **$0.25** (hard-coded, not configurable).
- A full run costs about **$0.30–0.45**, so it fits in Apify's free $5/month credit.
- Each run is logged to `output/runs.csv`, and `/leads` refuses to run if the month would go over $5.

## Quick start (Docker Sandbox, recommended)

Needs macOS 14+ on Apple silicon, Windows 11, or Ubuntu 24.04+, plus a Claude account.

```bash
brew install docker/tap/sbx      # see Docker's docs for Windows/Linux
sbx login
cp .env.example .env             # then paste your Apify token into .env
bash sandbox/sbx.sh init         # allow api.apify.com + store the token as a sandbox secret
bash sandbox/sbx.sh claude       # opens Claude Code in the sandbox; type /login once, then /leads
```

Run only the scraper, without Claude:

```bash
bash sandbox/sbx.sh run --mode all        # or --mode warm / --mode cold, --location "United Kingdom"
```

### Why a sandbox?

| | What the sandbox does |
|---|---|
| Files | The agent only sees this project folder, nothing else on your machine. |
| Network | Default-deny. Only allow-listed hosts like `api.apify.com` are reachable. |
| Secrets | Inside the sandbox, `APIFY_TOKEN` is a placeholder. Docker's host-side proxy swaps in the real token only on requests to `api.apify.com`. |

For full isolation, delete `.env` after `init`: the sandbox can still read files in the project folder.

## Quick start (no sandbox)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env             # paste your Apify token
./bin/py scraper.py --mode all
```

## The feedback loop

Open `output/cold_decision_makers.csv` and fill in `status` (`replied`, `booked`, `no_reply`, `bad_fit`) and `notes` for the people you contact. The scraper never overwrites those columns. The next `/leads` run learns from them: it keeps roles that reply, excludes bad-fit companies and swaps weak search queries, recording every change in `LEARNINGS.md`.

## Files

| File | Purpose |
|---|---|
| `scraper.py` | Two-stage pipeline (`--mode warm|cold|all`) |
| `config.json` | Tunable queries, keywords, titles, limits |
| `target_companies.txt` | Optional seed brands for cold outreach |
| `LEARNINGS.md` | The agent's memory: decisions, hypotheses, run history |
| `.claude/skills/leads/SKILL.md` | The `/leads` self-learning cycle |
| `sandbox/` | Docker Sandbox helper (`sbx.sh`) and in-sandbox setup |
| `bin/py` | Picks the right Python venv on host vs sandbox |

## Responsible use

Use this for personal, low-volume, relevant outreach. You're responsible for following LinkedIn's terms, Apify's terms, and anti-spam and privacy laws (CAN-SPAM, GDPR). Don't publish or resell the scraped personal data. `output/` is git-ignored for that reason.

## License

MIT
