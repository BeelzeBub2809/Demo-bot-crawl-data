from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from sqlalchemy import select

from analysis.rules_engine import compute_rule_score
from database.connection import get_session
from database.models import Company, LeadScore


logger = logging.getLogger(__name__)


def score_company(company_id: int, use_llm: bool = False) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    with get_session() as session:
        company = session.get(Company, company_id)
        if not company:
            raise ValueError(f"Company not found: {company_id}")
        data = {
            "name": company.name,
            "name_en": company.name_en,
            "address": company.address,
            "prefecture": company.prefecture,
            "industry_code": company.industry_code,
            "industry_name": company.industry_name,
            "employee_count": company.employee_count,
            "capital_amount": company.capital_amount,
            "business_description": company.business_description,
            "website_url": company.website_url,
            "representative_name": company.representative_name,
            "tech_stack": [],
            "has_english_page": False,
        }
        score = compute_rule_score(data)
        recommended = ["legacy modernization", "business process digitization"]
        llm_analysis = None
        llm_model = None
        final_score = score["total_score"]
        sales_angle = "Emphasize practical DX support and offshore development cost efficiency."

        if use_llm:
            try:
                from analysis.llm_analyzer import analyze_company
                from config.settings import settings

                llm_analysis = analyze_company(data)
                llm_score = float(llm_analysis.get("outsourcing_score", 0))
                final_score = round(score["total_score"] * 0.6 + llm_score * 0.4, 2)
                llm_recommended = llm_analysis.get("recommended_services")
                if isinstance(llm_recommended, list) and llm_recommended:
                    recommended = [str(item) for item in llm_recommended]
                if llm_analysis.get("sales_angle"):
                    sales_angle = str(llm_analysis["sales_angle"])
                llm_model = settings.openai_compatible_model
            except Exception as exc:
                logger.warning("LLM analysis failed for company %s: %s", company_id, exc)

        if score["outsourcing_likelihood"] == "high":
            recommended.append("custom software development")
        likelihood = "high" if final_score >= 65 else "medium" if final_score >= 40 else "low"

        existing = session.execute(select(LeadScore).where(LeadScore.company_id == company_id)).scalar_one_or_none()
        if not existing:
            existing = LeadScore(company_id=company_id)
            session.add(existing)
        existing.total_score = final_score
        existing.industry_score = score["industry_score"]
        existing.size_score = score["size_score"]
        existing.activity_score = score["activity_score"]
        existing.tech_score = score["tech_score"]
        existing.digital_maturity_score = score["digital_maturity_score"]
        existing.outsourcing_likelihood = likelihood
        existing.recommended_services = json.dumps(recommended, ensure_ascii=False)
        existing.sales_angle = sales_angle
        existing.llm_analysis = json.dumps(llm_analysis, ensure_ascii=False) if llm_analysis else None
        existing.llm_model = llm_model
        existing.scored_at = now
        return {"company_id": company_id, **score, "total_score": final_score, "outsourcing_likelihood": likelihood}


def score_batch(limit: int = 100, use_llm: bool = False) -> list[dict]:
    with get_session() as session:
        company_ids = [row[0] for row in session.execute(select(Company.id).limit(limit)).all()]
    return [score_company(company_id, use_llm=use_llm) for company_id in company_ids]
