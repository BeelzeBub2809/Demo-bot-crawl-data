from __future__ import annotations

from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from config.constants import ROLE_BASED_EMAIL_PREFIXES
from database.connection import get_session
from database.models import BodMember, Company, CompanyWebsite, Email, EmailEvidence
from email_tools.evidence import (
    compute_email_confidence,
    infer_canonical_email_domain,
    infer_page_type,
    is_person_like_email,
    should_keep_public_email,
)
from email_tools.pattern_generator import (
    detect_company_pattern_from_emails,
    generate_priority_variants,
    generate_variants,
)
from email_tools.validator import validate_email_address
import logging

_logger = logging.getLogger(__name__)


def _domain_from_url(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url if "://" in url else f"https://{url}")
    domain = parsed.netloc.lower()
    if domain.startswith("www."):
        domain = domain[4:]
    return domain or None


def save_found_emails(session, company_id: int, website_url: str, emails: list[str]) -> None:
    source_type = "website_html"
    page_type = infer_page_type(website_url)
    for raw_email in emails:
        email_lower = raw_email.lower().strip()
        if not email_lower or "@" not in email_lower or not should_keep_public_email(email_lower):
            continue
        local = email_lower.split("@")[0]
        is_role = local in ROLE_BASED_EMAIL_PREFIXES
        existing = session.execute(
            select(Email).where(Email.company_id == company_id, Email.email == email_lower)
        ).scalar_one_or_none()
        validation = validate_email_address(email_lower)
        confidence = compute_email_confidence(
            email_type="found" if not is_role else "role_based",
            validation_status=validation["status"],
            pattern="found_on_website",
            is_person_like=is_person_like_email(email_lower),
            page_type=page_type,
            source_type=source_type,
        )
        _save_email_evidence(
            session,
            company_id=company_id,
            email=email_lower,
            source_url=website_url,
            source_type=source_type,
            page_type=page_type,
            raw_excerpt="Found on company website",
        )
        if existing:
            continue
        record = Email(
            company_id=company_id,
            email=email_lower,
            email_type="found" if not is_role else "role_based",
            pattern="found_on_website",
            confidence_score=confidence,
            source_url=website_url,
            source_type=source_type,
            page_type=page_type,
            is_person_like=1 if is_person_like_email(email_lower) else 0,
            validation_status=validation["status"],
            validation_detail=f"Found on company website; {validation['detail']}",
            validated_at=validation["validated_at"],
        )
        session.add(record)
        try:
            session.flush()
        except IntegrityError:
            session.rollback()


def _save_email_evidence(
    session,
    *,
    company_id: int,
    email: str,
    source_url: str | None,
    source_type: str,
    page_type: str,
    raw_excerpt: str | None = None,
    nearby_name: str | None = None,
    detected_pattern: str | None = None,
    confidence_score: float | None = None,
) -> None:
    existing = session.execute(
        select(EmailEvidence).where(
            EmailEvidence.company_id == company_id,
            EmailEvidence.email == email,
            EmailEvidence.source_url == source_url,
        )
    ).scalar_one_or_none()
    if existing:
        return
    local = email.split("@", 1)[0]
    session.add(
        EmailEvidence(
            company_id=company_id,
            email=email,
            source_url=source_url,
            source_type=source_type,
            page_type=page_type,
            is_person_like=1 if is_person_like_email(email) else 0,
            is_role_based=1 if local in ROLE_BASED_EMAIL_PREFIXES else 0,
            nearby_name=nearby_name,
            detected_pattern=detected_pattern,
            confidence_score=confidence_score,
            raw_excerpt=raw_excerpt,
        )
    )


def find_emails_for_company(company_id: int) -> list[dict]:
    results: list[dict] = []
    with get_session() as session:
        company = session.get(Company, company_id)
        if not company:
            raise ValueError(f"Company not found: {company_id}")
        domain = _domain_from_url(company.website_url)
        if not domain:
            _logger.info("No website/domain for company %s (%s), skipping emails", company_id, company.name)
            return []

        found_emails: list[str] = []
        found_email_sources: dict[str, dict] = {}
        website_rows = session.execute(
            select(CompanyWebsite).where(CompanyWebsite.company_id == company_id)
        ).scalars().all()
        if website_rows:
            from sources.company_website import extract_public_emails
            for ws in website_rows:
                if ws.extracted_text:
                    ws_emails = [email for email in extract_public_emails(ws.extracted_text, None) if should_keep_public_email(email)]
                    found_emails.extend(ws_emails)
                    for found in ws_emails:
                        found_email_sources.setdefault(
                            found,
                            {"source_url": ws.url, "source_type": "website_html", "page_type": infer_page_type(ws.url)},
                        )
            found_emails = list(dict.fromkeys(found_emails))

        canonical = infer_canonical_email_domain(found_emails, company.website_url)
        if canonical.get("domain"):
            domain = str(canonical["domain"])
            company.email_domain = domain
            company.email_domain_source = str(canonical.get("source") or "unknown")

        bod_members = session.execute(
            select(BodMember).where(BodMember.company_id == company_id)
        ).scalars().all()
        bod_names = [m.full_name for m in bod_members]

        company_pattern: str | None = None
        pattern_confidence = 0.0
        if found_emails:
            pattern_result = detect_company_pattern_from_emails(
                [email for email in found_emails if is_person_like_email(email)],
                bod_names,
                domain,
            )
            company_pattern = pattern_result.get("pattern")
            pattern_confidence = float(pattern_result.get("confidence") or 0.0)
            if company_pattern:
                _logger.info("Detected email pattern for %s: %s (confidence %.2f)", company.name, company_pattern, pattern_confidence)

        for raw_email in found_emails:
            email_lower = raw_email.lower().strip()
            if not should_keep_public_email(email_lower):
                continue
            local = email_lower.split("@")[0]
            is_role = local in ROLE_BASED_EMAIL_PREFIXES
            existing = session.execute(
                select(Email).where(Email.company_id == company_id, Email.email == email_lower)
            ).scalar_one_or_none()
            if existing:
                source = found_email_sources.get(email_lower, {})
                _save_email_evidence(
                    session,
                    company_id=company_id,
                    email=email_lower,
                    source_url=source.get("source_url") or company.website_url,
                    source_type=source.get("source_type") or "website_html",
                    page_type=source.get("page_type") or infer_page_type(company.website_url),
                    raw_excerpt="Found in crawled website text",
                )
                continue
            validation = validate_email_address(email_lower)
            source = found_email_sources.get(email_lower, {})
            page_type = source.get("page_type") or infer_page_type(company.website_url)
            source_type = source.get("source_type") or "website_html"
            source_url = source.get("source_url") or company.website_url
            confidence = compute_email_confidence(
                email_type="found" if not is_role else "role_based",
                validation_status=validation["status"],
                pattern="found_on_website",
                is_person_like=is_person_like_email(email_lower),
                page_type=page_type,
                source_type=source_type,
                pattern_confidence=pattern_confidence,
                canonical_domain_match=email_lower.endswith(f"@{domain}"),
            )
            _save_email_evidence(
                session,
                company_id=company_id,
                email=email_lower,
                source_url=source_url,
                source_type=source_type,
                page_type=page_type,
                raw_excerpt="Found in crawled website text",
                detected_pattern="found_on_website",
                confidence_score=confidence,
            )
            record = Email(
                company_id=company_id,
                email=email_lower,
                email_type="found" if not is_role else "role_based",
                pattern="found_on_website",
                confidence_score=confidence,
                source_url=source_url,
                source_type=source_type,
                page_type=page_type,
                is_person_like=1 if is_person_like_email(email_lower) else 0,
                validation_status=validation["status"],
                validation_detail=f"Found on {company.website_url}; {validation['detail']}",
                validated_at=validation["validated_at"],
            )
            session.add(record)
            try:
                session.flush()
                results.append({"email": email_lower, "status": "found", "type": record.email_type})
            except IntegrityError:
                session.rollback()

        for prefix in ROLE_BASED_EMAIL_PREFIXES:
            role_email = f"{prefix}@{domain}"
            existing = session.execute(
                select(Email).where(Email.company_id == company_id, Email.email == role_email)
            ).scalar_one_or_none()
            if existing:
                continue
            validation = validate_email_address(role_email)
            confidence = compute_email_confidence(
                email_type="role_based",
                validation_status=validation["status"],
                pattern=prefix,
                is_person_like=False,
                page_type="generated",
                source_type="generated",
                pattern_confidence=pattern_confidence,
            )
            record = Email(
                company_id=company_id,
                email=role_email,
                email_type="role_based",
                pattern=prefix,
                confidence_score=confidence,
                source_type="generated",
                page_type="generated",
                is_person_like=0,
                validation_status=validation["status"],
                validation_detail=validation["detail"],
                validated_at=validation["validated_at"],
            )
            session.add(record)
            try:
                session.flush()
                results.append({"email": role_email, "status": validation["status"], "type": "role_based"})
            except IntegrityError:
                session.rollback()

        for member in bod_members:
            active_pattern = company_pattern if pattern_confidence >= 60 else None
            variants = generate_priority_variants(member.full_name, domain, active_pattern)
            if active_pattern:
                variants = variants[:3]
            else:
                variants = variants[:6]
            for item in variants:
                email_lower = item["email"].lower()
                existing = session.execute(
                    select(Email).where(Email.company_id == company_id, Email.email == email_lower)
                ).scalar_one_or_none()
                if existing:
                    continue
                validation = validate_email_address(email_lower)
                confidence = compute_email_confidence(
                    email_type="predicted",
                    validation_status=validation["status"],
                    pattern=item["pattern"],
                    is_person_like=True,
                    page_type="generated",
                    source_type="generated",
                    pattern_confidence=pattern_confidence if item["pattern"] == company_pattern else 0.0,
                )
                record = Email(
                    company_id=company_id,
                    bod_member_id=member.id,
                    email=email_lower,
                    email_type="predicted",
                    pattern=item["pattern"],
                    confidence_score=confidence,
                    source_type="generated",
                    page_type="generated",
                    is_person_like=1,
                    validation_status=validation["status"],
                    validation_detail=validation["detail"],
                    validated_at=validation["validated_at"],
                )
                session.add(record)
                try:
                    session.flush()
                    results.append({"email": email_lower, "status": validation["status"], "type": "predicted"})
                except IntegrityError:
                    session.rollback()

    return results


def find_emails_batch(limit: int = 100) -> list[dict]:
    with get_session() as session:
        company_ids = [row[0] for row in session.execute(select(Company.id).limit(limit)).all()]
    all_results: list[dict] = []
    for i, company_id in enumerate(company_ids):
        print(f"  Processing emails {i+1}/{len(company_ids)} (company_id={company_id})")
        all_results.extend(find_emails_for_company(company_id))
    return all_results
