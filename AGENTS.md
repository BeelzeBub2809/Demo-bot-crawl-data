# AGENTS.md

## Project

**Japanese Lead Intelligence System** — local Python POC that collects Japanese company data, crawls websites, discovers/predicts emails, and scores outsourcing potential.

Entrypoint: `main.py` (argparse CLI).

## Commands (always via `.\venv\Scripts\python.exe main.py`)

| Command | Notes |
|---|---|
| `init-db` | Creates SQLite DB at `data/jp_leads.db` |
| `collect --limit 10 --name トヨタ --prefecture 13` | Falls back to demo seed data if gBizINFO API fails or token missing |
| `enrich --limit 10` | **Requires** `GBIZINFO_API_TOKEN` in `.env` |
| `crawl --limit 10` | Crawls websites via Playwright; stores BOD, emails, phone, tech stack into DB |
| `emails --limit 10` | Generates role-based + BOD-predicted emails; validates syntax + MX; integrates crawled emails, canonical email domains, and evidence |
| `score --limit 10 --no-llm` | Rule-based only, works without any AI key |
| `score --limit 10 --use-llm` | Falls back to rule-based if LLM call fails |
| `export` | Writes `data/output/leads.csv`, `data/output/emails.csv`, and `data/output/email_evidence.csv` (UTF-8 BOM) |
| `stats` | Counts companies, scores, emails, email evidence, BOD members, crawled websites |

## Architecture

```
config/         → Settings (loads .env), constants
database/       → SQLAlchemy ORM, SQLite, idempotent migrations
sources/        → gBizINFO REST API client, company website crawler (Playwright)
email_tools/    → pattern generation, syntax+MX validation, finder
analysis/       → rule-based scorer, LLM analyzer (OpenAI-compatible only)
pipeline/       → collector, exporter (orchestrator.py not yet implemented)
utils/          → japanese text, logging (retry.py not yet implemented)
```

## Key gotchas

- **Always activate**: `.\venv\Scripts\activate` before running anything.
- **LLM provider**: Only `openai_compatible` is implemented (`llm_analyzer.py:101`). Ollama/Gemini config stubs exist but are not wired.
- **No-API-key demo**: `collect` uses hardcoded demo companies in `pipeline/collector.py:14-75` when no token is set or API fails.
- **Crawl→Emails integration**: `crawl` stores public emails via `save_found_emails()` (finder.py). The `emails` command reads crawled text from `CompanyWebsite`, sitemap-derived pages, and PDFs to extract email evidence, infer canonical email domains, and detect company email patterns before prediction.
- **CSV encoding**: UTF-8 with BOM (`utf-8-sig`) for Japanese Excel compatibility.
- **Email validation**: syntax + DNS MX + safe SMTP RCPT TO handshake. It never sends `DATA` or email content. Catch-all detection uses configurable multi-probe random recipients; `valid` means SMTP confirmed on a non-catch-all domain, `risky` means catch-all/inconclusive.
- **Scoring fallback**: When `--use-llm` is set but LLM fails, it logs a warning and continues with rule-based score.
- **Missing features per TASKS.md**: `sources/houjin_bangou.py`, `pipeline/orchestrator.py`, `utils/retry.py`, CLI commands `run-all`, `company --id` are **not yet implemented**.

## Constraints (preserve)

- Never modify `venv/`.
- Never commit `.env` or secrets.
- Website crawling must be polite (delay, page limit, timeout).
- SQLite only (no PostgreSQL).
- Commands must not crash when optional API keys are missing — print guidance instead.
- SMTP validation must never send real email.

## Testing

- pytest is in requirements but no tests written yet.
- Run validation commands from `TASKS.md` to verify correctness.
