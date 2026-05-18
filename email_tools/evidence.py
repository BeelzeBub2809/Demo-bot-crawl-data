from __future__ import annotations

from urllib.parse import urlparse

from config.constants import ROLE_BASED_EMAIL_PREFIXES


SYSTEM_LOCAL_PARTS = {
    "noreply",
    "no-reply",
    "mailer-daemon",
    "postmaster",
    "webmaster",
    "admin",
    "administrator",
    "root",
    "security",
    "privacy",
    "billing",
}

FREE_EMAIL_DOMAINS = {
    "gmail.com",
    "yahoo.co.jp",
    "yahoo.com",
    "outlook.com",
    "hotmail.com",
    "icloud.com",
    "qq.com",
}

VENDOR_EMAIL_DOMAIN_KEYWORDS = (
    "messagelabs",
    "zendesk",
    "salesforce",
    "hubspot",
    "marketo",
)


def infer_page_type(url: str | None) -> str:
    if not url:
        return "unknown"
    lower = url.lower()
    if lower.endswith(".pdf"):
        return "pdf"
    keyword_map = {
        "contact": ("contact", "inquiry", "toiawase", "お問い合わせ", "問合"),
        "staff": ("staff", "member", "team", "employee", "interview", "社員", "メンバー"),
        "press": ("press", "release", "news", "seminar", "event", "ニュース"),
        "ir": ("ir", "investor", "株主", "投資家"),
        "recruit": ("recruit", "career", "採用", "saiyo"),
        "company": ("company", "corporate", "about", "profile", "overview", "会社", "企業", "会社概要"),
        "bod": ("board", "executive", "officer", "director", "役員", "取締役", "代表"),
    }
    for page_type, keywords in keyword_map.items():
        if any(keyword.lower() in lower for keyword in keywords):
            return page_type
    return "general"


def is_role_based_local_part(local_part: str) -> bool:
    return local_part.lower() in set(ROLE_BASED_EMAIL_PREFIXES)


def is_person_like_email(email: str) -> bool:
    local_part = email.split("@", 1)[0].lower().strip()
    if not local_part or is_role_based_local_part(local_part) or local_part in SYSTEM_LOCAL_PARTS:
        return False
    if local_part.isdigit() or local_part.startswith("noreply"):
        return False
    separators = sum(local_part.count(ch) for ch in ".-_")
    alpha_count = sum(1 for ch in local_part if ch.isalpha())
    if alpha_count < 4:
        return False
    return separators >= 1 or alpha_count >= 8


def _looks_vendor_or_free(domain: str) -> bool:
    lower = domain.lower()
    if lower in FREE_EMAIL_DOMAINS:
        return True
    return any(keyword in lower for keyword in VENDOR_EMAIL_DOMAIN_KEYWORDS)


def should_keep_public_email(email: str) -> bool:
    if "@" not in email:
        return False
    domain = email.rsplit("@", 1)[-1].lower()
    return not _looks_vendor_or_free(domain)


def infer_canonical_email_domain(emails: list[str], website_url: str | None) -> dict:
    website_domain = None
    if website_url:
        parsed = urlparse(website_url if "://" in website_url else f"https://{website_url}")
        website_domain = parsed.netloc.lower().replace("www.", "") or None

    scores: dict[str, dict[str, int]] = {}
    for email in emails:
        if "@" not in email:
            continue
        domain = email.rsplit("@", 1)[-1].lower()
        if _looks_vendor_or_free(domain):
            continue
        row = scores.setdefault(domain, {"count": 0, "person_like": 0, "website_match": 0})
        row["count"] += 1
        if is_person_like_email(email):
            row["person_like"] += 1
        if website_domain and domain == website_domain:
            row["website_match"] += 1

    if website_domain and website_domain not in scores:
        scores[website_domain] = {"count": 0, "person_like": 0, "website_match": 1}

    if not scores:
        return {"domain": website_domain, "source": "website_domain", "confidence": 0.0}

    ranked = sorted(
        scores.items(),
        key=lambda item: (
            item[1]["person_like"] * 4 + item[1]["count"] * 2 + item[1]["website_match"],
            item[1]["count"],
            item[0],
        ),
        reverse=True,
    )
    domain, stats = ranked[0]
    total = stats["person_like"] * 4 + stats["count"] * 2 + stats["website_match"]
    confidence = min(100.0, float(total * 10))
    source = "found_email" if stats["count"] > 0 else "website_domain"
    return {"domain": domain, "source": source, "confidence": confidence}


def compute_email_confidence(
    *,
    email_type: str,
    validation_status: str,
    pattern: str | None,
    is_person_like: bool,
    page_type: str | None,
    source_type: str | None,
    pattern_confidence: float = 0.0,
    canonical_domain_match: bool = True,
) -> float:
    score = 0.0
    if email_type == "found":
        score += 45.0
    elif email_type == "role_based":
        score += 28.0
    elif email_type == "predicted":
        score += 18.0

    status_scores = {
        "valid": 35.0,
        "risky": 18.0,
        "syntax_valid": 12.0,
        "unknown": 6.0,
        "invalid": -40.0,
    }
    score += status_scores.get(validation_status, 0.0)

    if is_person_like:
        score += 12.0
    if canonical_domain_match:
        score += 8.0
    if source_type == "pdf":
        score += 6.0
    if page_type in {"staff", "press", "bod"}:
        score += 8.0
    elif page_type in {"contact", "company", "ir"}:
        score += 4.0

    if pattern:
        strong_patterns = {"first.last", "flast", "firstlast", "last.first", "lastfirst"}
        medium_patterns = {"f.last", "last.f", "first_last", "first-last"}
        if pattern in strong_patterns:
            score += 10.0
        elif pattern in medium_patterns:
            score += 5.0
    score += min(pattern_confidence, 100.0) * 0.18
    return round(max(0.0, min(100.0, score)), 2)
