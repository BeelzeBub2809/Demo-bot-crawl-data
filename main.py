from __future__ import annotations

import argparse
import sys

from sqlalchemy import func, select

from analysis.lead_scorer import score_batch
from config.settings import settings
from database.connection import get_session
from database.migrations import run_migrations
from database.models import BodMember, Company, CompanyWebsite, Email, EmailEvidence, LeadScore
from email_tools.finder import find_emails_batch
from pipeline.collector import collect_initial_dataset, enrich_existing_companies
from pipeline.exporter import export_all
from sources.company_website import crawl_batch
from utils.logging_setup import setup_logging


def cmd_init_db(_: argparse.Namespace) -> None:
    run_migrations()
    print(f"Database initialized: {settings.database_path}")


def cmd_collect(args: argparse.Namespace) -> None:
    run_migrations()
    ids = collect_initial_dataset(args.limit, name=args.name, prefecture=args.prefecture)
    print(f"Collected/loaded {len(ids)} companies")


def cmd_enrich(args: argparse.Namespace) -> None:
    run_migrations()
    ids = enrich_existing_companies(args.limit)
    print(f"Enriched {len(ids)} companies")


def cmd_crawl(args: argparse.Namespace) -> None:
    run_migrations()
    results = crawl_batch(args.limit)
    crawled = sum(1 for r in results if r.get("crawl_status") == "crawled")
    failed = sum(1 for r in results if r.get("crawl_status") == "failed")
    print(f"Crawled {crawled} websites, {failed} failed")


def cmd_score(args: argparse.Namespace) -> None:
    run_migrations()
    results = score_batch(args.limit, use_llm=args.use_llm)
    print(f"Scored {len(results)} companies")


def cmd_emails(args: argparse.Namespace) -> None:
    run_migrations()
    results = find_emails_batch(args.limit)
    print(f"Generated/validated {len(results)} emails")


def cmd_export(_: argparse.Namespace) -> None:
    run_migrations()
    paths = export_all()
    for path in paths:
        print(f"Exported: {path}")


def cmd_single(args: argparse.Namespace) -> None:
    run_migrations()
    url = args.url
    name = args.name or url
    use_llm = args.use_llm

    from datetime import datetime, timezone
    from utils.japanese import extract_prefecture_from_address
    from sources.company_website import crawl_and_save
    from email_tools.finder import find_emails_for_company
    from analysis.lead_scorer import score_company

    print(f"=== Single-company pipeline for: {url} ===")

    # Step 1: Insert company with URL
    print("\n[1/5] Creating company record...")
    with get_session() as session:
        existing = session.execute(
            select(Company).where(Company.website_url == url)
        ).scalar_one_or_none()
        if existing:
            company_id = existing.id
            print(f"  Company already exists: id={company_id} name={existing.name}")
        else:
            company = Company(
                corporate_number=f"SINGLE{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
                name=name,
                website_url=url,
                source="single_command",
                last_updated=datetime.now(timezone.utc).isoformat(),
            )
            session.add(company)
            session.flush()
            company_id = company.id
            print(f"  Created company: id={company_id}")

    # Step 2: Crawl website
    print("\n[2/5] Crawling website...")
    result = crawl_and_save(company_id)
    if result:
        print(f"  Status: {result.get('crawl_status')}")
        print(f"  BOD members found: {len(result.get('bod_members', []))}")
        for bod in result.get('bod_members', []):
            print(f"    - {bod['title']}: {bod['full_name']}")
        print(f"  Emails found on site: {len(result.get('emails', []))}")
        for em in result.get('emails', []):
            print(f"    - {em}")
        print(f"  Tech stack: {', '.join(result.get('tech_stack', [])) or 'none'}")
        print(f"  English page: {'Yes' if result.get('has_english_page') else 'No'}")
        if result.get('phones'):
            print(f"  Phones: {', '.join(result.get('phones', []))}")
    else:
        print("  Crawl failed or no URL")

    # Step 3: Generate & validate emails
    print("\n[3/5] Generating & validating emails...")
    email_results = find_emails_for_company(company_id)
    found_emails = [e for e in email_results if e["type"] == "found"]
    predicted_emails = [e for e in email_results if e["type"] == "predicted"]
    role_emails = [e for e in email_results if e["type"] == "role_based"]
    print(f"  Found on website: {len(found_emails)}")
    for e in found_emails:
        print(f"    - {e['email']} ({e['status']})")
    print(f"  Predicted (BOD): {len(predicted_emails)}")
    for e in predicted_emails[:20]:
        print(f"    - {e['email']} [{e['status']}]")
    if len(predicted_emails) > 20:
        print(f"    ... and {len(predicted_emails) - 20} more")
    print(f"  Role-based: {len(role_emails)}")
    for e in role_emails:
        print(f"    - {e['email']} ({e['status']})")

    # Step 4: Score
    print("\n[4/5] Scoring lead...")
    try:
        score_result = score_company(company_id, use_llm=use_llm)
        print(f"  Total score: {score_result['total_score']}")
        print(f"  Likelihood: {score_result['outsourcing_likelihood']}")
        print(f"  Industry score: {score_result['industry_score']}")
        print(f"  Size score: {score_result['size_score']}")
        print(f"  Activity score: {score_result['activity_score']}")
        print(f"  Tech score: {score_result['tech_score']}")
        print(f"  Digital maturity: {score_result['digital_maturity_score']}")
    except Exception as exc:
        print(f"  Scoring error: {exc}")

    # Step 5: Export
    print("\n[5/5] Exporting...")
    paths = export_all()
    for path in paths:
        print(f"  Exported: {path}")

    print(f"\n=== Done. Company id={company_id} ===")


def cmd_stats(_: argparse.Namespace) -> None:
    run_migrations()
    with get_session() as session:
        companies = session.scalar(select(func.count()).select_from(Company))
        scores = session.scalar(select(func.count()).select_from(LeadScore))
        emails = session.scalar(select(func.count()).select_from(Email))
        evidence = session.scalar(select(func.count()).select_from(EmailEvidence))
        bod = session.scalar(select(func.count()).select_from(BodMember))
        websites = session.scalar(select(func.count()).select_from(CompanyWebsite))
    print(f"Companies: {companies}")
    print(f"Lead scores: {scores}")
    print(f"Emails: {emails}")
    print(f"Email evidence: {evidence}")
    print(f"BOD members: {bod}")
    print(f"Websites crawled: {websites}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Japanese Lead Intelligence local POC")
    sub = parser.add_subparsers(dest="command", required=True)

    init_db = sub.add_parser("init-db")
    init_db.set_defaults(func=cmd_init_db)

    collect = sub.add_parser("collect")
    collect.add_argument("--limit", type=int, default=settings.company_limit)
    collect.add_argument("--name")
    collect.add_argument("--prefecture", help="Japanese prefecture code, e.g. 13 for Tokyo")
    collect.set_defaults(func=cmd_collect)

    enrich = sub.add_parser("enrich")
    enrich.add_argument("--limit", type=int, default=settings.company_limit)
    enrich.set_defaults(func=cmd_enrich)

    crawl = sub.add_parser("crawl")
    crawl.add_argument("--limit", type=int, default=settings.company_limit)
    crawl.set_defaults(func=cmd_crawl)

    score = sub.add_parser("score")
    score.add_argument("--limit", type=int, default=settings.company_limit)
    llm_group = score.add_mutually_exclusive_group()
    llm_group.add_argument("--use-llm", action="store_true")
    llm_group.add_argument("--no-llm", action="store_true")
    score.set_defaults(func=cmd_score)

    emails = sub.add_parser("emails")
    emails.add_argument("--limit", type=int, default=settings.company_limit)
    emails.set_defaults(func=cmd_emails)

    export = sub.add_parser("export")
    export.set_defaults(func=cmd_export)

    stats = sub.add_parser("stats")
    stats.set_defaults(func=cmd_stats)

    single = sub.add_parser("single", help="Run full pipeline for a single company by URL")
    single.add_argument("--url", required=True, help="Company website URL to crawl")
    single.add_argument("--name", default="Single Test Company", help="Company name for DB record")
    llm_single = single.add_mutually_exclusive_group()
    llm_single.add_argument("--use-llm", action="store_true", help="Use LLM for scoring")
    llm_single.add_argument("--no-llm", action="store_true", default=True, help="Rule-based scoring only")
    single.set_defaults(func=cmd_single)

    return parser


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    setup_logging(settings.log_level)
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
