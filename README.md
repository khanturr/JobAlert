# New Grad Role Tracker

A production-minded MVP for monitoring company career sites and notifying you when a new relevant role appears. It does not auto-apply.

## File Tree

```text
job_monitor/
  adapters/
    __init__.py
    base.py
    greenhouse.py
    lever.py
    ashby.py
    workday.py
    custom_html.py
  scoring/
    __init__.py
    rules.py
    llm.py
  notify/
    __init__.py
    telegram.py
  __init__.py
  models.py
  db.py
  config.py
  main.py
  seed_companies.csv
requirements.txt
README.md
```

## What It Does

- Fetches jobs from Greenhouse, Lever, Ashby, Workday, SmartRecruiters, Workable, BambooHR, Recruitee, Personio, Teamtailor, iCIMS, and Jobvite where public job data is available.
- Normalizes postings into one `JobPosting` dataclass.
- Stores jobs in SQLite with first/last seen timestamps, content hashes, notification state, and relevance fields.
- Deduplicates by `(company, external_id)` and by stable content hash.
- Applies editable rule filters before calling the OpenAI API.
- Uses an LLM JSON scoring layer for final relevance decisions.
- Sends Telegram notifications only for new high-confidence matches.
- Includes clear extension points for custom HTML sites and ATS-specific variants.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a local `.env` file for keys and tokens:

```bash
cp .env.example .env
```

Then edit `.env`:

```dotenv
OPENAI_API_KEY=sk-...
TELEGRAM_BOT_TOKEN=...
TELEGRAM_CHAT_ID=...
```

`.env` is ignored by git. Real environment variables still override values from the file.

Optional configuration:

```dotenv
JOB_MONITOR_DB=job_monitor/jobs.sqlite3
JOB_MONITOR_SEED_CSV=job_monitor/seed_companies.csv
OPENAI_MODEL=gpt-4.1-mini
LLM_SCORE_THRESHOLD=4
POLL_INTERVAL_SECONDS=3600
NOTIFY_ENABLED=true
LLM_ENABLED=true
ONLY_NOTIFY_IF_POSTED_WITHIN_HOURS=24
MAX_REQUIRED_YEARS_EXPERIENCE=2
US_ONLY_LOCATIONS=true
```

`ONLY_NOTIFY_IF_POSTED_WITHIN_HOURS` is optional. When set, jobs with an ATS posting date older than that many hours are skipped. If a site does not provide a posting date, the app still allows the job through and relies on first-seen deduplication.

`MAX_REQUIRED_YEARS_EXPERIENCE=2` means postings that explicitly ask for 2+ years or more are skipped. Postings with no detected years requirement are allowed through.

`US_ONLY_LOCATIONS=true` means postings with explicitly non-US locations are skipped. Unknown or missing locations are allowed through.

Run once:

```bash
python -m job_monitor.main
```

Run continuously:

```bash
python -m job_monitor.main --loop
```

## Adding Companies

Edit `job_monitor/seed_companies.csv`.

Columns:

- `name`: Display company name.
- `enabled`: `true` or `false`; disabled rows are skipped.
- `ats_type`: One of `greenhouse`, `lever`, `ashby`, `workday`, `smartrecruiters`, `workable`, `bamboohr`, `recruitee`, `personio`, `teamtailor`, `icims`, `jobvite`, `custom_html`.
- `slug`: ATS board slug or tenant identifier. Required for most adapters except metadata-driven Workday rows.
- `careers_url`: Human-readable career page URL or fallback source URL.
- `metadata`: Optional JSON for adapter-specific settings.

Examples:

```csv
enabled,name,ats_type,slug,careers_url,metadata
true,Anthropic,greenhouse,anthropic,https://www.anthropic.com/jobs,
true,Harvey,ashby,harvey,https://jobs.ashbyhq.com/harvey,
false,Example Lever,lever,TODO,https://jobs.lever.co/TODO,"{""note"": ""Replace TODO with a verified Lever slug before enabling.""}"
false,Example SmartRecruiters,smartrecruiters,TODO,https://jobs.smartrecruiters.com/TODO,
false,Example Workable,workable,TODO,https://apply.workable.com/TODO,
false,Example BambooHR,bamboohr,TODO,https://TODO.bamboohr.com/careers,
false,Example Recruitee,recruitee,TODO,https://TODO.recruitee.com,
false,Example iCIMS,icims,TODO,https://TODO.icims.com/jobs/search,
false,Example Jobvite,jobvite,TODO,https://jobs.jobvite.com/TODO,
false,Example Personio,personio,TODO,https://TODO.jobs.personio.de,
false,Example Teamtailor,teamtailor,TODO,https://TODO.teamtailor.com/jobs,
```

## Editing Relevance Rules

Update `INCLUDE_TERMS` and `EXCLUDE_TERMS` in `job_monitor/scoring/rules.py`.

The default includes ML, AI, data, software, research engineer, new grad, university grad, and early career style roles. It excludes senior, staff, principal, director, manager, lead, executive, and similar terms in the title.

## LLM Scoring

`job_monitor/scoring/llm.py` sends title, company, location, and a truncated description to OpenAI. It expects JSON:

```json
{
  "relevant": true,
  "score_1_to_5": 4,
  "role_type": "software_engineering",
  "reason": "Early-career backend role with relevant engineering scope."
}
```

If OpenAI is unavailable or returns invalid JSON, the job is stored but not notified.

## Telegram

Create a Telegram bot with BotFather, get the bot token, and set `TELEGRAM_BOT_TOKEN`.

To get `TELEGRAM_CHAT_ID`, send a message to your bot and inspect:

```text
https://api.telegram.org/bot<token>/getUpdates
```

## Workday

`job_monitor/adapters/workday.py` supports Workday CXS sites when the tenant metadata is known. Workday tenants vary, but many expose a JSON endpoint similar to:

```text
/wday/cxs/{tenant}/{site}/jobs
```

CSV rows should use `ats_type=workday` and metadata like:

```json
{
  "host": "adobe.wd5.myworkdayjobs.com",
  "tenant": "adobe",
  "site": "external_experienced",
  "max_pages": 3,
  "limit": 20,
  "fetch_details": true
}
```

TODO: add tenant fixtures for companies whose Workday sites customize payloads, and add endpoint discovery for career URLs that hide tenant/site names.

## Custom HTML

`job_monitor/adapters/custom_html.py` supports custom career pages that either expose JSON-LD `JobPosting` data or can be parsed with CSS selectors.

Recommended approach:

- Prefer embedded JSON-LD or public API calls found in browser dev tools.
- Add per-company selectors in `metadata`.
- Use BeautifulSoup for static HTML.
- Use Playwright only for pages that require client-side rendering.

Selector example:

```csv
true,ExampleCo,custom_html,,https://example.com/careers,"{""job_selector"": "".job-card"", ""title_selector"": "".job-title"", ""location_selector"": "".location"", ""url_selector"": ""a"", ""description_selector"": "".description""}"
```

JavaScript-rendered page example:

```csv
true,ExampleJS,custom_html,,https://example.com/careers,"{""playwright"": true, ""wait_for_selector"": "".job-card"", ""job_selector"": "".job-card"", ""title_selector"": "".job-title"", ""location_selector"": "".location"", ""url_selector"": ""a""}"
```

## SQLite Schema

The schema is created automatically on startup in `job_monitor/db.py`. It stores:

- normalized job fields
- `first_seen_at`
- `last_seen_at`
- `notified`
- `content_hash`
- `relevance_score`
- `relevance_reason`
- `role_type`
- `llm_relevant`

## Scaling Notes

For ~500 companies, run this on a schedule with reasonable intervals, keep the user agent honest, and prefer ATS APIs over scraping. A later production version should add per-domain rate limits, retries with backoff, adapter fixtures, structured metrics, and a queue for LLM scoring/notifications.
