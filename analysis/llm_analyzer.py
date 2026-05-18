from __future__ import annotations

import json
import logging
import re
from typing import Any

from openai import OpenAI

from config.settings import settings


logger = logging.getLogger(__name__)


class LlmAnalysisError(RuntimeError):
    pass


def build_prompt(company_data: dict[str, Any], website_text: str | None = None) -> str:
    website_excerpt = (website_text or "")[:2000]
    return f"""
You are a B2B sales analyst for a Vietnamese software outsourcing company selling to Japanese businesses.
Analyze whether the company below likely needs IT outsourcing, software development, legacy modernization, AI, or DX support.

Return ONLY valid JSON. Do not wrap in markdown.

Required JSON schema:
{{
  "outsourcing_score": 0,
  "digital_maturity": "low|medium|high",
  "recommended_services": ["service 1", "service 2"],
  "sales_angle": "short practical sales angle",
  "target_roles": ["CEO", "CTO", "DX manager"],
  "reasoning": "short explanation"
}}

Scoring guidance:
- 0-39: low likelihood
- 40-64: medium likelihood
- 65-100: high likelihood

Company data:
- Name: {company_data.get("name")}
- English name: {company_data.get("name_en")}
- Address: {company_data.get("address")}
- Prefecture: {company_data.get("prefecture")}
- Industry: {company_data.get("industry_name")}
- Employees: {company_data.get("employee_count")}
- Capital: {company_data.get("capital_amount")}
- Business description: {company_data.get("business_description")}
- Website: {company_data.get("website_url")}
- Representative: {company_data.get("representative_name")}

Website excerpt:
{website_excerpt}
""".strip()


def call_openai_compatible(prompt: str) -> str:
    if not settings.openai_compatible_api_key:
        raise LlmAnalysisError("Missing OPENAI_COMPATIBLE_API_KEY or LLM_API_KEY.")
    client = OpenAI(
        api_key=settings.openai_compatible_api_key,
        base_url=settings.openai_compatible_base_url,
    )
    response = client.chat.completions.create(
        model=settings.openai_compatible_model,
        messages=[
            {"role": "system", "content": "You return strict JSON only."},
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
    )
    content = response.choices[0].message.content
    if not content:
        raise LlmAnalysisError("LLM returned empty response.")
    return content


def parse_llm_json(response: str) -> dict[str, Any]:
    text = response.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text).strip()
        text = re.sub(r"```$", "", text).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            raise LlmAnalysisError("LLM response did not contain JSON.")
        data = json.loads(match.group(0))
    if not isinstance(data, dict):
        raise LlmAnalysisError("LLM JSON response is not an object.")
    return data


def analyze_company(company_data: dict[str, Any], website_text: str | None = None) -> dict[str, Any]:
    provider = settings.llm_provider.lower()
    prompt = build_prompt(company_data, website_text)
    if provider in {"openai_compatible", "openai-compatible", "chiasegpu"}:
        raw = call_openai_compatible(prompt)
    else:
        raise LlmAnalysisError(f"Unsupported LLM_PROVIDER for current implementation: {settings.llm_provider}")
    parsed = parse_llm_json(raw)
    score = parsed.get("outsourcing_score", 0)
    try:
        parsed["outsourcing_score"] = max(0, min(100, float(score)))
    except (TypeError, ValueError):
        parsed["outsourcing_score"] = 0.0
    return parsed


def build_link_classification_prompt(base_url: str, links: list[dict[str, str]]) -> str:
    serialized_links = json.dumps(links[:50], ensure_ascii=False, indent=2)
    return f"""
You are analyzing a Japanese company website to decide which internal pages should be crawled for business lead intelligence.

Base website:
{base_url}

Choose the most useful internal URLs for these categories:
- contact_pages: pages likely to contain contact email, inquiry form, phone, office address
- bod_pages: pages likely to contain executive, board, representative, management, company officers
- profile_pages: pages likely to contain company overview, business summary, corporate information, IR, about pages

Return ONLY valid JSON with this schema:
{{
  "contact_pages": ["url1", "url2"],
  "bod_pages": ["url1", "url2"],
  "profile_pages": ["url1", "url2"],
  "reasoning": "short explanation"
}}

Rules:
- Choose only URLs from the provided list.
- Prefer Japanese pages if they look more informative.
- Prefer pages with paths or titles suggesting contact, company, corporate, profile, about, ir, officer, director, 会社概要, 役員, お問い合わせ, 企業情報.
- Keep each list short, maximum 5 URLs.

Candidate links:
{serialized_links}
""".strip()


def classify_links_with_llm(base_url: str, links: list[dict[str, str]]) -> dict[str, Any]:
    provider = settings.llm_provider.lower()
    prompt = build_link_classification_prompt(base_url, links)
    if provider in {"openai_compatible", "openai-compatible", "chiasegpu"}:
        raw = call_openai_compatible(prompt)
    else:
        raise LlmAnalysisError(f"Unsupported LLM_PROVIDER for link classification: {settings.llm_provider}")
    parsed = parse_llm_json(raw)
    return {
        "contact_pages": parsed.get("contact_pages") or [],
        "bod_pages": parsed.get("bod_pages") or [],
        "profile_pages": parsed.get("profile_pages") or [],
        "reasoning": parsed.get("reasoning") or "",
    }
