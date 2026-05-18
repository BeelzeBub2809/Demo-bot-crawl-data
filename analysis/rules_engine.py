from __future__ import annotations

from config.constants import HIGH_VALUE_INDUSTRY_KEYWORDS, LOW_VALUE_INDUSTRY_KEYWORDS


def score_industry(industry_code: str | None, industry_name: str | None) -> float:
    text = f"{industry_code or ''} {industry_name or ''}"
    if any(keyword in text for keyword in LOW_VALUE_INDUSTRY_KEYWORDS):
        return 35.0
    if any(keyword in text for keyword in HIGH_VALUE_INDUSTRY_KEYWORDS):
        return 80.0
    return 50.0


def score_company_size(employee_count: int | None, capital_amount: int | None) -> float:
    if employee_count is None:
        return 45.0
    if 50 <= employee_count <= 500:
        return 80.0
    if 501 <= employee_count <= 3000:
        return 65.0
    if employee_count < 50:
        return 35.0
    return 50.0


def score_activity(company_data: dict) -> float:
    description = (company_data.get("business_description") or "").lower()
    if any(token in description for token in ("dx", "デジタル", "モビリティ", "品質管理", "倉庫管理")):
        return 70.0
    return 45.0


def score_tech_maturity(tech_stack: list[str] | None) -> float:
    if not tech_stack:
        return 45.0
    joined = " ".join(tech_stack).lower()
    if "jquery" in joined or "wordpress" in joined:
        return 70.0
    if "react" in joined or "vue" in joined:
        return 45.0
    return 55.0


def score_english_presence(has_english_page: bool) -> float:
    return 70.0 if has_english_page else 45.0


def compute_rule_score(company_data: dict) -> dict:
    industry_score = score_industry(company_data.get("industry_code"), company_data.get("industry_name"))
    size_score = score_company_size(company_data.get("employee_count"), company_data.get("capital_amount"))
    activity_score = score_activity(company_data)
    tech_score = score_tech_maturity(company_data.get("tech_stack") or [])
    english_score = score_english_presence(bool(company_data.get("has_english_page")))
    total = (
        industry_score * 0.25
        + size_score * 0.20
        + activity_score * 0.20
        + tech_score * 0.20
        + english_score * 0.15
    )
    likelihood = "high" if total >= 65 else "medium" if total >= 40 else "low"
    return {
        "total_score": round(total, 2),
        "industry_score": industry_score,
        "size_score": size_score,
        "activity_score": activity_score,
        "tech_score": tech_score,
        "digital_maturity_score": english_score,
        "outsourcing_likelihood": likelihood,
    }
