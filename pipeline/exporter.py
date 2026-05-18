from __future__ import annotations

import csv
from pathlib import Path

from sqlalchemy import select

from config.settings import settings
from database.connection import get_session
from database.models import Company, Email, EmailEvidence, LeadScore


def export_high_leads_csv(output_dir: str | None = None) -> str:
    out_dir = Path(output_dir or settings.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "leads.csv"
    with get_session() as session, path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow([
            "company_id", "corporate_number", "name", "prefecture", "industry", "employees",
            "website", "representative", "score", "likelihood", "recommended_services", "sales_angle"
        ])
        rows = session.execute(select(Company, LeadScore).join(LeadScore, Company.id == LeadScore.company_id)).all()
        for company, score in rows:
            writer.writerow([
                company.id,
                company.corporate_number,
                company.name,
                company.prefecture,
                company.industry_name,
                company.employee_count,
                company.website_url,
                company.representative_name,
                score.total_score,
                score.outsourcing_likelihood,
                score.recommended_services,
                score.sales_angle,
            ])
    return str(path)


def export_emails_csv(output_dir: str | None = None) -> str:
    out_dir = Path(output_dir or settings.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "emails.csv"
    with get_session() as session, path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow([
            "company_id", "email", "type", "pattern", "status", "confidence_score",
            "source_url", "source_type", "page_type", "is_person_like", "detail",
        ])
        for email in session.execute(select(Email)).scalars():
            writer.writerow([
                email.company_id,
                email.email,
                email.email_type,
                email.pattern,
                email.validation_status,
                email.confidence_score,
                email.source_url,
                email.source_type,
                email.page_type,
                email.is_person_like,
                email.validation_detail,
            ])
    return str(path)


def export_email_evidence_csv(output_dir: str | None = None) -> str:
    out_dir = Path(output_dir or settings.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "email_evidence.csv"
    with get_session() as session, path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow([
            "company_id", "email", "source_url", "source_type", "page_type",
            "is_person_like", "is_role_based", "nearby_name", "detected_pattern",
            "confidence_score", "raw_excerpt",
        ])
        for evidence in session.execute(select(EmailEvidence)).scalars():
            writer.writerow([
                evidence.company_id,
                evidence.email,
                evidence.source_url,
                evidence.source_type,
                evidence.page_type,
                evidence.is_person_like,
                evidence.is_role_based,
                evidence.nearby_name,
                evidence.detected_pattern,
                evidence.confidence_score,
                evidence.raw_excerpt,
            ])
    return str(path)


def export_all(output_dir: str | None = None) -> list[str]:
    return [export_high_leads_csv(output_dir), export_emails_csv(output_dir), export_email_evidence_csv(output_dir)]
