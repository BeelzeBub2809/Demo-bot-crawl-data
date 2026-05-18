# Coding Agent Prompt

You are implementing a local Python proof-of-concept called Japanese Lead Intelligence System.

Read `PROJECT_PLAN.md` and `TASKS.md` first. Implement the project in small, verifiable phases. Prefer minimal, robust code over broad abstractions. The first successful milestone is a working local CLI that can initialize the database, collect a small dataset, score records without LLM, and export CSV.

Important constraints:

- Do not modify `venv/`.
- Do not commit secrets.
- Use SQLite for POC.
- Commands must not crash when optional API keys are missing. Print clear guidance instead.
- Website crawling must be polite: limited pages, timeouts, delay, and failure-tolerant.
- Email validation must never send real email. Use syntax, DNS MX, SMTP handshake only.
- If SMTP validation is uncertain, return `unknown`, not `valid`.
- LLM integration is optional. Rule-based scoring must work without AI.

Implementation order:

1. Project setup files: `.gitignore`, `.env.example`, `requirements.txt`, `README.md`.
2. Config, logging, database models, connection, migrations.
3. `main.py init-db`, `stats`, basic CLI skeleton.
4. Company collection and enrichment modules.
5. Website crawling.
6. Email generation and validation.
7. Rule-based lead scoring.
8. Optional LLM scoring.
9. Full pipeline orchestration and CSV export.

After each phase, run the relevant command from `TASKS.md` and fix errors before continuing.
