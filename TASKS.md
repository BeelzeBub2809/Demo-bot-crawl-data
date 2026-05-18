# Implementation Tasks

## Phase 0 - Project Setup

- [x] Create project folders from `PROJECT_PLAN.md`.
- [x] Add `.gitignore` excluding `venv/`, `.env`, `data/*.db`, `data/raw/*`, `data/output/*`, `__pycache__/`.
- [x] Add `.env.example`.
- [x] Add `requirements.txt`.
- [x] Add minimal `README.md` with setup and demo commands.

## Phase 1 - Core Configuration And Database

- [x] Implement `config/settings.py`.
- [x] Implement `config/constants.py`.
- [x] Implement `utils/logging_setup.py`.
- [ ] Implement `utils/retry.py`.
- [x] Implement `database/models.py`.
- [x] Implement `database/connection.py`.
- [x] Implement `database/migrations.py`.
- [x] Add `main.py init-db` command.
- [x] Verify `python main.py init-db` creates `data/jp_leads.db`.

## Phase 2 - Data Collection

- [x] Implement `utils/japanese.py`.
- [ ] Implement `sources/houjin_bangou.py` CSV parser.
- [x] Implement `sources/gbizinfo_client.py` with token-based API access.
- [x] Implement `pipeline/collector.py`.
- [x] Add `main.py collect --limit N` command.
- [x] Add `main.py enrich --limit N` command.
- [ ] Verify collect/enrich does not crash if API token is missing.

## Phase 3 - Website Crawling

- [x] Implement `sources/company_website.py`.
- [ ] Add website URL search/guess fallback (stub only).
- [x] Add limited Playwright crawl.
- [x] Add BOD extraction regexes.
- [x] Add public email extraction regex.
- [x] Add phone extraction regex.
- [x] Add tech stack detection.
- [x] Add `main.py crawl --limit N` command.
- [ ] Verify crawl failures are stored, not fatal.

## Phase 4 - Email Discovery And Validation

- [x] Implement `email_tools/pattern_generator.py`.
- [x] Implement `email_tools/validator.py`.
- [x] Implement `email_tools/finder.py`.
- [x] Add `main.py emails --limit N` command.
- [x] Verify role-based emails and BOD-based predicted emails are stored.
- [ ] Verify validation statuses include `valid`, `invalid`, `unknown`, or `catch_all`.

## Phase 5 - Lead Scoring

- [x] Implement `analysis/rules_engine.py`.
- [x] Implement `analysis/llm_analyzer.py`.
- [x] Implement `analysis/lead_scorer.py`.
- [x] Add `main.py score --limit N --no-llm` command.
- [x] Add `main.py score --limit N --use-llm` command.
- [ ] Verify no-LLM scoring works without any AI key.
- [ ] Verify LLM failures fall back to rule-based scoring.

## Phase 6 - Pipeline And Export

- [ ] Implement `pipeline/orchestrator.py`.
- [x] Implement `pipeline/exporter.py`.
- [ ] Add `main.py run-all --limit N` command.
- [x] Add `main.py export` command.
- [x] Add `main.py stats` command.
- [ ] Add `main.py company --id ID` command.
- [ ] Verify CSV exports are created in `data/output`.

## Phase 7 - Documentation And Demo

- [ ] Update `README.md` with installation steps.
- [ ] Document required API keys and optional keys.
- [ ] Document demo workflow.
- [ ] Document known limitations of SMTP validation.
- [ ] Document compliance warning.
- [ ] Run full demo with `--limit 5`.

## Validation Commands

```powershell
python main.py init-db
python main.py collect --limit 10
python main.py enrich --limit 10
python main.py crawl --limit 5
python main.py emails --limit 5
python main.py score --limit 5 --no-llm
python main.py export
python main.py stats
```
