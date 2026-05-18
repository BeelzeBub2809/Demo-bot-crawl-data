# Japanese Lead Intelligence System - Local POC Plan

## Goal

Build a local proof-of-concept system that collects Japanese company data, enriches it from official sources, crawls company websites, finds or predicts contact emails, validates those emails where possible, and scores each company for IT outsourcing / digital transformation sales potential.

This plan is intended for a coding agent to implement the project end-to-end.

## Scope For POC

- Run locally on Windows.
- Use SQLite, not PostgreSQL.
- Process 10-100 companies first, then support `--limit 1000`.
- Use official or reputable public data sources first.
- Use free email validation via syntax, DNS MX, and SMTP checks.
- Use free or low-cost AI options first: Ollama local or Gemini free tier.
- Export results to CSV for demo.

## Non-Goals For POC

- No cloud deployment.
- No distributed crawling.
- No paid email validation integration.
- No CRM integration.
- No full 5M-company crawl.
- No aggressive scraping or ToS bypass.

## Compliance Notes

- Respect robots.txt and site terms where applicable.
- Add delays between website crawls.
- Store source URL and timestamp for extracted data.
- Treat personal names and emails as personal data.
- For actual sales outreach, confirm compliance with Japanese privacy and anti-spam regulations before use.

## High-Level Flow

1. Initialize local SQLite database.
2. Collect seed companies from gBizINFO API or Houjin-Bangou CSV.
3. Enrich company records with gBizINFO data.
4. Find website URLs for companies where missing.
5. Crawl limited pages per website.
6. Extract BOD names, public emails, phone numbers, tech indicators, and useful website text.
7. Generate possible emails from BOD names and company domain.
8. Validate emails with syntax, DNS MX, and SMTP checks.
9. Score companies using rule-based logic plus optional LLM analysis.
10. Export high-priority leads to CSV.

## Recommended Project Structure

```text
jp_lead_scraper/
├── .env
├── .env.example
├── .gitignore
├── README.md
├── PROJECT_PLAN.md
├── TASKS.md
├── requirements.txt
├── main.py
├── config/
│   ├── __init__.py
│   ├── settings.py
│   └── constants.py
├── database/
│   ├── __init__.py
│   ├── connection.py
│   ├── models.py
│   └── migrations.py
├── sources/
│   ├── __init__.py
│   ├── gbizinfo_client.py
│   ├── houjin_bangou.py
│   └── company_website.py
├── email_tools/
│   ├── __init__.py
│   ├── finder.py
│   ├── pattern_generator.py
│   └── validator.py
├── analysis/
│   ├── __init__.py
│   ├── lead_scorer.py
│   ├── llm_analyzer.py
│   └── rules_engine.py
├── pipeline/
│   ├── __init__.py
│   ├── collector.py
│   ├── exporter.py
│   └── orchestrator.py
├── utils/
│   ├── __init__.py
│   ├── japanese.py
│   ├── logging_setup.py
│   └── retry.py
└── data/
    ├── raw/
    ├── processed/
    └── output/
```

## Dependencies

Use Python 3.11 or 3.12.

```text
python-dotenv>=1.0.0
requests>=2.31.0
httpx>=0.27.0
sqlalchemy>=2.0.0
playwright>=1.40.0
beautifulsoup4>=4.12.0
lxml>=5.1.0
pandas>=2.0.0
pykakasi>=2.2.0
email-validator>=2.1.0
dnspython>=2.6.0
google-generativeai>=0.3.0
openai>=1.0.0
tqdm>=4.66.0
tabulate>=0.9.0
pytest>=8.0.0
black>=24.0.0
```

After installing dependencies, install Playwright browser:

```powershell
playwright install chromium
```

## Environment Variables

Create `.env` from `.env.example`.

```text
GBIZINFO_API_TOKEN=
HOJIN_BANGOU_APP_ID=

LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=gemma2:2b
GEMINI_API_KEY=

COMPANY_LIMIT=100
DATABASE_PATH=data/jp_leads.db
LOG_LEVEL=INFO

CRAWL_TIMEOUT=30
CRAWL_DELAY=2
MAX_PAGES_PER_SITE=8

SMTP_TIMEOUT=10
OUTPUT_DIR=data/output
```

## Database Schema

Use SQLite for POC. Implement with SQLAlchemy ORM.

### `companies`

Fields:

- `id`: integer primary key
- `corporate_number`: text unique, 13-digit Japanese corporate number
- `name`: Japanese company name
- `name_en`: optional English name
- `address`: office address
- `prefecture`: extracted prefecture
- `industry_code`: industry code if available
- `industry_name`: industry name if available
- `capital_amount`: capital amount if available
- `employee_count`: employee count if available
- `employee_count_male`: optional
- `employee_count_female`: optional
- `business_description`: business summary
- `established_date`: string date
- `website_url`: company website URL
- `phone`: phone number if found
- `representative_title`: representative title
- `representative_name`: representative name
- `last_updated`: ISO timestamp
- `source`: source label
- `created_at`: timestamp

### `bod_members`

Fields:

- `id`
- `company_id`
- `full_name`
- `title`
- `title_en`
- `name_romaji`
- `source`
- `last_updated`
- `created_at`

### `company_websites`

Fields:

- `id`
- `company_id`
- `url`
- `crawl_status`: `pending`, `crawled`, `failed`
- `raw_html`: truncated HTML or nullable
- `extracted_text`: clean text
- `tech_stack`: JSON string or comma-separated string
- `has_english_page`: boolean integer
- `error_message`
- `crawled_at`
- `created_at`

### `emails`

Fields:

- `id`
- `company_id`
- `bod_member_id`: nullable
- `email`
- `email_type`: `found`, `predicted`, `role_based`
- `pattern`: email pattern name
- `validation_status`: `unchecked`, `syntax_valid`, `valid`, `invalid`, `catch_all`, `unknown`
- `validation_detail`: SMTP/DNS detail
- `is_catch_all`: boolean integer
- `validated_at`
- `created_at`

### `lead_scores`

Fields:

- `id`
- `company_id`
- `total_score`: 0-100
- `industry_score`
- `size_score`
- `activity_score`
- `tech_score`
- `digital_maturity_score`
- `outsourcing_likelihood`: `high`, `medium`, `low`
- `recommended_services`: JSON/text list
- `sales_angle`: text
- `llm_analysis`: text
- `llm_model`: text
- `scored_at`
- `created_at`

### `pipeline_log`

Fields:

- `id`
- `run_id`
- `step`
- `status`: `running`, `completed`, `failed`
- `records_processed`
- `error_message`
- `started_at`
- `completed_at`
- `created_at`

## Module Contracts

### `config/settings.py`

Implement a `Settings` object that loads `.env` and exposes typed configuration values.

Required behavior:

- Default safe local values.
- Do not fail if optional API keys are missing.
- Fail with clear error only when a command requires a missing key.

### `database/connection.py`

Functions:

- `get_engine()`
- `get_session()` context manager
- `init_db()`

### `database/models.py`

Implement SQLAlchemy models for all tables.

### `database/migrations.py`

Function:

- `run_migrations()` creates tables idempotently.

### `utils/logging_setup.py`

Function:

- `setup_logging(level: str) -> None`

### `utils/retry.py`

Function:

- `retry_with_backoff(max_attempts: int = 3, base_delay: float = 1.0)` decorator.

### `utils/japanese.py`

Functions:

- `kanji_to_romaji(text: str) -> str`
- `split_japanese_name(full_name: str) -> tuple[str, str]`
- `normalize_name_for_email(name: str) -> str`
- `extract_prefecture_from_address(address: str) -> str | None`
- `clean_japanese_text(text: str) -> str`

### `sources/gbizinfo_client.py`

Functions:

- `enrich_company(corporate_number: str) -> dict`
- `enrich_batch(corporate_numbers: list[str], batch_size: int = 50) -> list[dict]`
- `search_companies(name: str | None = None, prefecture: str | None = None, limit: int = 100) -> list[dict]`

Implementation notes:

- Use the `gbizinfo` package if it works with current API.
- If package API differs, use raw `httpx` requests to gBizINFO REST API v2.
- Add rate limiting.
- Map response fields defensively because official API fields may differ.

### `sources/houjin_bangou.py`

Functions:

- `parse_csv(filepath: str, limit: int | None = None) -> list[dict]`
- `load_companies_from_csv(filepath: str, limit: int = 1000) -> int`

Implementation notes:

- NTA CSV may use Shift-JIS/CP932.
- Keep download optional for POC. Do not block implementation on NTA API approval.

### `sources/company_website.py`

Functions:

- `guess_domain_from_website_url(url: str) -> str | None`
- `find_company_website(company_name: str) -> str | None`
- `crawl_website(url: str, max_pages: int = 8) -> dict`
- `extract_bod_from_text(text: str) -> list[dict]`
- `extract_phone_numbers(text: str) -> list[str]`
- `extract_public_emails(text: str) -> list[str]`
- `detect_tech_stack(html: str, urls: list[str]) -> list[str]`
- `has_english_page(links: list[str]) -> bool`

Implementation notes:

- Prefer Playwright.
- Limit pages per company.
- Candidate paths: `/`, `/company`, `/company/profile`, `/about`, `/corporate`, `/ir`, `/contact`, `/recruit`, `/en`, `/english`.
- Extract text using BeautifulSoup.
- Store failures in DB rather than raising fatal errors.

### `email_tools/pattern_generator.py`

Functions:

- `get_common_patterns(first_name: str, last_name: str) -> list[dict]`
- `generate_variants(full_name: str, domain: str, known_pattern: str | None = None) -> list[dict]`
- `detect_pattern_from_known_email(known_email: str, full_name: str, domain: str) -> str | None`

Generate patterns:

- `{first}.{last}`
- `{f}{last}`
- `{first}{last}`
- `{first}`
- `{last}.{first}`
- `{f}.{last}`
- `{first}_{last}`
- `{last}{first}`

### `email_tools/validator.py`

Functions:

- `syntax_check(email: str) -> bool`
- `get_mx_records(domain: str) -> list[str]`
- `smtp_check(email: str, timeout: int = 10) -> dict`
- `detect_catch_all(domain: str) -> bool`
- `validate_email_address(email: str) -> dict`
- `bulk_validate(emails: list[str]) -> list[dict]`

Implementation notes:

- SMTP validation can return `unknown` often. This is acceptable.
- Never send actual email.
- Use polite timeouts and rate limits.

### `email_tools/finder.py`

Functions:

- `find_emails_for_company(company_id: int) -> list[dict]`

Behavior:

1. Load company website domain.
2. Insert public emails found during crawl as `found`.
3. Generate role-based emails: `info@`, `contact@`, `sales@`, `support@`, `recruit@`.
4. Generate BOD-personal emails for available BOD names.
5. Validate candidates.
6. Store results.

### `analysis/rules_engine.py`

Functions:

- `score_industry(industry_code: str | None, industry_name: str | None) -> float`
- `score_company_size(employee_count: int | None, capital_amount: int | None) -> float`
- `score_activity(company_data: dict) -> float`
- `score_tech_maturity(tech_stack: list[str]) -> float`
- `score_english_presence(has_english_page: bool) -> float`
- `compute_rule_score(company_data: dict) -> dict`

Scoring idea:

- Manufacturing, logistics, retail, finance, healthcare are strong targets.
- Medium-sized companies are best POC targets.
- Old tech stack means higher potential need.
- English page or global-facing content improves sales fit.

### `analysis/llm_analyzer.py`

Functions:

- `analyze_company(company_data: dict, website_text: str | None = None) -> dict`
- `build_prompt(company_data: dict, website_text: str | None = None) -> str`
- `call_ollama(prompt: str) -> str`
- `call_gemini(prompt: str) -> str`
- `parse_llm_json(response: str) -> dict`

Expected JSON output from LLM:

```json
{
  "outsourcing_score": 0,
  "digital_maturity": "low|medium|high",
  "recommended_services": ["web modernization", "legacy migration"],
  "sales_angle": "short explanation",
  "target_roles": ["CEO", "CTO", "DX manager"],
  "reasoning": "short reasoning"
}
```

### `analysis/lead_scorer.py`

Functions:

- `score_company(company_id: int, use_llm: bool = True) -> dict`
- `score_batch(company_ids: list[int], use_llm: bool = True) -> list[dict]`

Combine score:

- If LLM enabled and returns valid score: `final = rule_score * 0.6 + llm_score * 0.4`
- If no LLM: `final = rule_score`
- Likelihood: `high >= 65`, `medium >= 40`, else `low`.

### `pipeline/collector.py`

Functions:

- `collect_initial_dataset(limit: int = 100) -> list[int]`
- `enrich_existing_companies(limit: int = 100) -> list[int]`

Behavior:

- Prefer gBizINFO if token exists.
- If no token and a CSV path is provided, parse Houjin-Bangou CSV.
- For demo without APIs, allow a small manually seeded list in code only as a fallback.

### `pipeline/orchestrator.py`

Functions:

- `run_full_pipeline(limit: int = 100, use_llm: bool = True) -> dict`
- `run_step(step_name: str, limit: int) -> dict`

Steps:

1. collect
2. enrich
3. crawl
4. emails
5. score
6. export

### `pipeline/exporter.py`

Functions:

- `export_companies_csv(output_dir: str) -> str`
- `export_high_leads_csv(output_dir: str) -> str`
- `export_emails_csv(output_dir: str) -> str`
- `export_all(output_dir: str) -> list[str]`

## CLI Requirements

Implement with `argparse` in `main.py`.

Commands:

```powershell
python main.py init-db
python main.py collect --limit 100
python main.py enrich --limit 100
python main.py crawl --limit 20
python main.py emails --limit 20
python main.py score --limit 20 --no-llm
python main.py score --limit 20 --use-llm
python main.py run-all --limit 10 --no-llm
python main.py export
python main.py stats
python main.py company --id 1
```

## Acceptance Criteria

The POC is complete when:

- `python main.py init-db` creates SQLite database.
- `python main.py collect --limit 10` inserts at least some companies using configured source.
- `python main.py crawl --limit 5` crawls websites where URLs exist and does not crash on failure.
- `python main.py emails --limit 5` generates and stores email candidates.
- `python main.py score --limit 5 --no-llm` stores lead scores.
- `python main.py export` produces CSV files in `data/output`.
- All commands handle missing optional API keys with clear messages.
- README documents setup and demo workflow.

## Suggested Demo Workflow

```powershell
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
copy .env.example .env
python main.py init-db
python main.py collect --limit 10
python main.py enrich --limit 10
python main.py crawl --limit 5
python main.py emails --limit 5
python main.py score --limit 5 --no-llm
python main.py export
python main.py stats
```

## Implementation Priorities

1. Make DB + CLI work first.
2. Make rule-based scoring work without any external AI.
3. Make gBizINFO integration optional but supported.
4. Make website crawling failure-tolerant.
5. Make email validation conservative: `unknown` is better than false `valid`.
6. Add LLM only after the core pipeline works.
