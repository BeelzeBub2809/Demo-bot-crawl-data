# Japanese Lead Intelligence System

Local proof-of-concept for collecting Japanese company data, crawling company websites, discovering contact emails, and scoring outsourcing sales potential.

## Setup

```powershell
.\venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
copy .env.example .env
```

Edit `.env` and add `GBIZINFO_API_TOKEN` if available. The local POC can still run with demo seed data when no token is provided.

For gBizINFO API, set:

```text
GBIZINFO_API_TOKEN=your_token_here
GBIZINFO_BASE_URL=https://api.info.gbiz.go.jp/hojin
```

For the OpenAI-compatible LLM provider:

```text
LLM_PROVIDER=openai_compatible
OPENAI_COMPATIBLE_API_KEY=your_llm_api_key
OPENAI_COMPATIBLE_BASE_URL=https://llm.chiasegpu.vn/v1
OPENAI_COMPATIBLE_MODEL=csu/pro/minimax-m2.7
```

## Demo Commands

```powershell
python main.py init-db
python main.py collect --limit 10 --name トヨタ
python main.py enrich --limit 10
python main.py crawl --limit 5
python main.py emails --limit 10
python main.py score --limit 10 --no-llm
# or, after configuring OPENAI_COMPATIBLE_API_KEY:
python main.py score --limit 10 --use-llm
python main.py export
python main.py stats
```

If `GBIZINFO_API_TOKEN` is missing or the API call fails, `collect` falls back to demo seed data. `enrich` requires `GBIZINFO_API_TOKEN`.

Outputs are written to `data/output/leads.csv`, `data/output/emails.csv`, and `data/output/email_evidence.csv`.

## Notes

- SQLite is used for local POC.
- SMTP validation never sends emails: it stops after SMTP `RCPT TO`, never sends `DATA` or email content; catch-all detection uses random multi-probe recipients.
- Rule-based scoring works without AI keys.
- Website crawling should be run politely with low limits and delays.
