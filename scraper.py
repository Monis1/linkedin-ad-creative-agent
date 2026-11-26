"""LinkedIn Ad Creative lead pipeline (Warm jobs + Cold decision-makers) via Apify.

Tunable search settings live in config.json; each run is logged to output/runs.csv.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from apify_client import ApifyClient
from dotenv import load_dotenv

ROOT = Path(__file__).parent
CONFIG_FILE = ROOT / "config.json"
SEED_FILE = ROOT / "target_companies.txt"
OUTPUT_DIR = ROOT / "output"
WARM_CSV = OUTPUT_DIR / "warm_jobs.csv"
COLD_CSV = OUTPUT_DIR / "cold_decision_makers.csv"
RUNS_CSV = OUTPUT_DIR / "runs.csv"
SEARCHED_FILE = OUTPUT_DIR / "searched_companies.json"

JOBS_ACTOR = "valig/linkedin-jobs-scraper"
PEOPLE_ACTOR = "harvestapi/linkedin-profile-search"
MAX_CHARGE_USD = Decimal("0.25")  # hard guardrail per Actor call — not configurable
DATE_POSTED = "r604800"
JOBS_PER_QUERY = 50
COMPANIES_PER_CALL = 10
DM_MAX_ITEMS = 25

DEFAULT_CONFIG = {
    "location": "United States",
    "dm_location": "United States",
    "warm_queries": ["Performance Designer", "Ad Creative Designer", "Paid Social Designer",
                     "Creative Strategist", "Motion Designer paid ads"],
    "paid_ad_keywords": ["meta ads", "facebook ads", "instagram ads", "tiktok", "paid social",
                         "paid media", "performance marketing", "youtube ads", "ugc"],
    "volume_keywords": ["high volume", "volume", "rapid", "fast-paced", "iteration", "a/b test",
                        "creative testing", "variations", "weekly", "daily", "scaling",
                        "direct response"],
    "dm_search_titles": ["Founder", "Head of Growth", "Creative Director",
                         "Performance Marketing Lead"],
    "dm_title_patterns": [
        r"\b(co-?)?founder\b",
        r"\bhead of (global )?growth\b",
        r"\bcreative director\b",
        r"\bperformance marketing\b.*\b(lead|head|director|manager|vp)\b"
        r"|\b(lead|head|director|vp|vice president)\b.*\bperformance marketing\b",
    ],
    "exclude_companies": [],
    "max_target_companies": 20,
    "research_after_days": 30,
}

US_STATE_NAMES = (
    "Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado", "Connecticut",
    "Delaware", "Florida", "Georgia", "Hawaii", "Idaho", "Illinois", "Indiana", "Iowa",
    "Kansas", "Kentucky", "Louisiana", "Maine", "Maryland", "Massachusetts", "Michigan",
    "Minnesota", "Mississippi", "Missouri", "Montana", "Nebraska", "Nevada", "New Hampshire",
    "New Jersey", "New Mexico", "New York", "North Carolina", "North Dakota", "Ohio",
    "Oklahoma", "Oregon", "Pennsylvania", "Rhode Island", "South Carolina", "South Dakota",
    "Tennessee", "Texas", "Utah", "Vermont", "Virginia", "Washington", "West Virginia",
    "Wisconsin", "Wyoming", "District of Columbia",
)
US_LOCATION_RE = re.compile(
    r"united states|\busa\b|\bu\.s\.|" + "|".join(rf"\b{re.escape(st)}\b" for st in US_STATE_NAMES),
    re.I,
)

WARM_FIELDS = ["scraped_date", "job_id", "title", "company", "company_url", "location",
               "posted_date", "score", "volume_signals", "source_query", "job_url"]
COLD_FIELDS = ["scraped_date", "full_name", "role_title", "company", "location",
               "lead_tier", "outreach_hook", "profile_url", "status", "notes"]
USER_FIELDS = ("status", "notes")  # filled in by the user; never overwritten
RUN_FIELDS = ["run_date", "mode", "location", "warm_raw", "warm_qualified", "warm_new",
              "query_stats", "companies_searched", "cold_raw", "cold_matched", "cold_new",
              "cost_usd"]


# ---------- config, IO, Apify ----------

def load_config() -> dict:
    user = json.loads(CONFIG_FILE.read_text()) if CONFIG_FILE.exists() else {}
    unknown = set(user) - set(DEFAULT_CONFIG)
    if unknown:
        sys.exit(f"config.json has unknown keys: {sorted(unknown)}")
    return {**DEFAULT_CONFIG, **user}


def load_token() -> str:
    load_dotenv(ROOT / ".env")
    token = os.getenv("APIFY_TOKEN", "").strip()
    if not token:  # tolerate a .env holding only the bare token
        raw = (ROOT / ".env").read_text().strip() if (ROOT / ".env").exists() else ""
        token = raw if raw.startswith("apify_api_") and "\n" not in raw else ""
    if not token:
        sys.exit("APIFY_TOKEN missing: add `APIFY_TOKEN=...` to .env")
    return token


def pick(item: dict, *keys, default=""):
    for key in keys:
        val = item.get(key)
        if val not in (None, "", [], {}):
            return val
    return default


def run_actor(client: ApifyClient, actor: str, run_input: dict) -> tuple[list[dict], float]:
    try:
        run = client.actor(actor).call(run_input=run_input, max_total_charge_usd=MAX_CHARGE_USD)
    except Exception as exc:  # network / quota / actor errors
        print(f"  ! {actor} failed: {exc}", file=sys.stderr)
        return [], 0.0
    if not run:
        print(f"  ! {actor} returned no run", file=sys.stderr)
        return [], 0.0
    items = list(client.dataset(run["defaultDatasetId"]).iterate_items())
    cost = float(run.get("usageTotalUsd") or 0)
    print(f"  {actor}: {len(items)} items, ${cost:.3f} (status {run.get('status')})")
    return items, cost


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def append_csv(path: Path, fields: list[str], row: dict) -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)
    is_new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        if is_new:
            writer.writeheader()
        writer.writerow(row)


def merge(existing: list[dict], new: list[dict], key: str) -> tuple[list[dict], int]:
    """Upsert new rows by key, keeping user-entered fields. Returns (rows, count_of_new_keys)."""
    merged = {row[key]: row for row in existing if row.get(key)}
    added = 0
    for row in new:
        if not row.get(key):
            continue
        old = merged.get(row[key])
        added += old is None
        kept = {f: old[f] for f in USER_FIELDS if old and old.get(f)}
        merged[row[key]] = {**row, **kept}
    return list(merged.values()), added


def save_raw(name: str, items: list[dict]) -> None:
    raw_dir = OUTPUT_DIR / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / f"{name}.json").write_text(json.dumps(items, indent=2, default=str))


# ---------- Stage 1: warm jobs ----------

def score_job(text: str, cfg: dict) -> tuple[int, list[str]] | None:
    text = text.lower()
    paid = [k for k in cfg["paid_ad_keywords"] if k in text]
    volume = [k for k in cfg["volume_keywords"] if k in text]
    if not paid or not volume:
        return None
    return len(paid) + len(volume), volume


def to_warm_row(item: dict, query: str, cfg: dict, today: str) -> dict | None:
    text = " ".join(str(pick(item, k)) for k in ("title", "description", "descriptionText"))
    scored = score_job(text, cfg)
    if not scored:
        return None
    company = pick(item, "companyName", "company")
    if isinstance(company, dict):
        company = pick(company, "name")
    job_id = str(pick(item, "id", "jobId"))
    return {
        "scraped_date": today, "job_id": job_id,
        "title": pick(item, "title", "jobTitle"), "company": company,
        "company_url": pick(item, "companyUrl", "companyLinkedinUrl"),
        "location": pick(item, "location", "jobLocation"),
        "posted_date": pick(item, "postedDate", "postedTime", "publishedAt"),
        "score": scored[0], "volume_signals": "; ".join(scored[1]), "source_query": query,
        "job_url": pick(item, "url", "jobUrl") or f"https://www.linkedin.com/jobs/view/{job_id}",
    }


def run_warm(client: ApifyClient, cfg: dict, stats: dict) -> list[dict]:
    print(f"\n[Warm] Searching jobs in {cfg['location']!r}")
    today = date.today().isoformat()
    raw_all, rows, query_stats = [], [], []
    for query in cfg["warm_queries"]:
        items, cost = run_actor(client, JOBS_ACTOR, {
            "keywords": query, "location": cfg["location"],
            "datePosted": DATE_POSTED, "limit": JOBS_PER_QUERY,
        })
        stats["cost_usd"] += cost
        qualified = [r for r in (to_warm_row(i, query, cfg, today) for i in items) if r and r["job_id"]]
        query_stats.append(f"{query}={len(qualified)}/{len(items)}")
        raw_all += items
        rows += qualified
    save_raw("warm_jobs_raw", raw_all)
    all_rows, added = merge(read_csv(WARM_CSV), rows, "job_id")
    all_rows.sort(key=lambda r: int(r.get("score") or 0), reverse=True)
    write_csv(WARM_CSV, WARM_FIELDS, all_rows)
    stats.update(warm_raw=len(raw_all), warm_qualified=len(rows), warm_new=added,
                 query_stats="; ".join(query_stats))
    print(f"[Warm] {len(raw_all)} raw -> {len(rows)} qualified -> {added} new ({len(all_rows)} total)")
    return rows


# ---------- Stage 2: cold decision-makers ----------

def load_searched() -> dict[str, str]:
    return json.loads(SEARCHED_FILE.read_text()) if SEARCHED_FILE.exists() else {}


def target_companies(warm_rows: list[dict], cfg: dict) -> tuple[dict[str, dict], list[str]]:
    """Top hiring companies + seeds, skipping excluded and recently searched companies."""
    excluded = {c.lower() for c in cfg["exclude_companies"]}
    cutoff = (date.today() - timedelta(days=cfg["research_after_days"])).isoformat()
    recent = {c for c, d in load_searched().items() if d >= cutoff}
    skip = excluded | recent
    hiring: dict[str, dict] = {}
    for row in sorted(warm_rows, key=lambda r: int(r.get("score") or 0), reverse=True):
        key = (row.get("company") or "").strip().lower()
        if key and key not in hiring and key not in skip and len(hiring) < cfg["max_target_companies"]:
            hiring[key] = row
    seeds = []
    if SEED_FILE.exists():
        seeds = [ln.strip() for ln in SEED_FILE.read_text().splitlines()
                 if ln.strip() and not ln.startswith("#")
                 and ln.strip().lower() not in hiring and ln.strip().lower() not in skip]
    return hiring, seeds


def is_target_title(title: str, cfg: dict) -> bool:
    return any(re.search(p, title or "", re.I) for p in cfg["dm_title_patterns"])


def is_us_location(loc: str) -> bool:
    """US if it names the US/a state, or is a bare metro name ("Greater Boston") from a US-scoped search."""
    loc = loc or ""
    return bool(US_LOCATION_RE.search(loc)) or "," not in loc


def match_company(found: str, hiring: dict[str, dict]) -> dict | None:
    f = (found or "").lower()
    if not f:
        return None
    return next((job for key, job in hiring.items() if key in f or f in key), None)


def best_position(item: dict, hiring: dict[str, dict], cfg: dict) -> dict:
    """Pick the current position with a target title, preferring one at a hiring company."""
    positions = [p for p in (item.get("currentPositions") or []) if isinstance(p, dict)]
    titled = [p for p in positions if is_target_title(p.get("title", ""), cfg)]
    at_hiring = [p for p in titled if match_company(p.get("companyName", ""), hiring)]
    return (at_hiring or titled or positions or [{}])[0]


def profile_fields(item: dict, hiring: dict[str, dict], cfg: dict) -> dict:
    loc = item.get("location")
    if isinstance(loc, dict):
        loc = pick(loc, "linkedinText", "default")
    pos = best_position(item, hiring, cfg)
    name = pick(item, "fullName") or f"{item.get('firstName', '')} {item.get('lastName', '')}".strip()
    return {
        "full_name": name,
        "role_title": pick(pos, "title") or pick(item, "headline"),
        "company": pick(pos, "companyName"),
        "location": loc or "",
        "profile_url": pick(item, "linkedinUrl", "profileUrl"),
    }


def outreach_hook(company: str, job: dict | None) -> str:
    if job:
        return (f"Saw {company} is hiring a {job['title']} for Meta/TikTok ad testing"
                f"—happy to share 3 ad concepts")
    return f"Noticed {company} is scaling paid social—happy to share 3 ad concepts built for creative testing"


def build_cold_rows(raw: list[dict], hiring: dict[str, dict], cfg: dict, today: str) -> list[dict]:
    rows = []
    for item in raw:
        p = profile_fields(item, hiring, cfg)
        if not p["profile_url"] or not is_target_title(p["role_title"], cfg):
            continue
        if cfg["dm_location"] == "United States" and not is_us_location(p["location"]):
            continue
        job = match_company(p["company"], hiring)
        company = job["company"] if job else p["company"]
        rows.append({
            "scraped_date": today, "full_name": p["full_name"], "role_title": p["role_title"],
            "company": company, "location": p["location"], "profile_url": p["profile_url"],
            "lead_tier": "Warm-Adjacent" if job else "Cold-Outbound",
            "outreach_hook": outreach_hook(company, job),
        })
    return rows


def run_cold(client: ApifyClient, warm_rows: list[dict], cfg: dict, stats: dict) -> list[dict]:
    hiring, seeds = target_companies(warm_rows, cfg)
    companies = [j["company"] for j in hiring.values()] + seeds
    print(f"\n[Cold] {len(hiring)} hiring + {len(seeds)} seed companies (new or not searched in "
          f"{cfg['research_after_days']}d); DMs in {cfg['dm_location']!r}")
    stats["companies_searched"] = len(companies)
    if not companies:
        print("[Cold] No new target companies — nothing to search.")
        return []
    raw: list[dict] = []
    for i in range(0, len(companies), COMPANIES_PER_CALL):
        items, cost = run_actor(client, PEOPLE_ACTOR, {
            "profileScraperMode": "Short",
            "currentCompanies": companies[i:i + COMPANIES_PER_CALL],
            "currentJobTitles": cfg["dm_search_titles"],
            "locations": [cfg["dm_location"]],
            "maxItems": DM_MAX_ITEMS,
        })
        stats["cost_usd"] += cost
        raw += items
    save_raw("cold_profiles_raw", raw)
    today = date.today().isoformat()
    SEARCHED_FILE.write_text(json.dumps(
        {**load_searched(), **{c.lower(): today for c in companies}}, indent=2))
    rows = build_cold_rows(raw, hiring, cfg, today)
    all_rows, added = merge(read_csv(COLD_CSV), rows, "profile_url")
    write_csv(COLD_CSV, COLD_FIELDS, all_rows)
    stats.update(cold_raw=len(raw), cold_matched=len(rows), cold_new=added)
    print(f"[Cold] {len(raw)} raw -> {len(rows)} matched -> {added} new ({len(all_rows)} total)")
    return rows


def print_summary(warm: list[dict], cold: list[dict], stats: dict) -> None:
    print("\n=== Top warm jobs ===")
    for r in sorted(warm, key=lambda r: int(r["score"]), reverse=True)[:10]:
        print(f"  [{r['score']}] {r['title']} @ {r['company']} ({r['location']}) — {r['volume_signals']}")
    print("\n=== Matched decision-makers ===")
    for r in cold[:20]:
        print(f"  {r['lead_tier']:<13} {r['full_name']} — {r['role_title']} @ {r['company']} ({r['location']})")
    print(f"\nRun cost: ${stats['cost_usd']:.3f}  |  query stats: {stats.get('query_stats', '-')}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["warm", "cold", "all"], default="all")
    parser.add_argument("--location", help="Job search location (overrides config.json)")
    parser.add_argument("--dm-location", help="Decision-maker location (overrides config.json)")
    args = parser.parse_args()

    cfg = load_config()
    cfg = {**cfg, "location": args.location or cfg["location"],
           "dm_location": args.dm_location or cfg["dm_location"]}
    stats = {"run_date": date.today().isoformat(), "mode": args.mode,
             "location": cfg["location"], "cost_usd": 0.0}
    client = ApifyClient(load_token())
    warm = run_warm(client, cfg, stats) if args.mode in ("warm", "all") else read_csv(WARM_CSV)
    cold = run_cold(client, warm, cfg, stats) if args.mode in ("cold", "all") else []
    append_csv(RUNS_CSV, RUN_FIELDS, {**stats, "cost_usd": f"{stats['cost_usd']:.3f}"})
    print_summary(warm, cold, stats)


if __name__ == "__main__":
    main()
