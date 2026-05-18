from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from config.settings import settings


logger = logging.getLogger(__name__)


class GbizInfoError(RuntimeError):
    pass


class GbizInfoClient:
    def __init__(self, api_token: str | None = None, base_url: str | None = None, timeout: int = 30) -> None:
        self.api_token = api_token or settings.gbizinfo_api_token
        self.base_url = (base_url or settings.gbizinfo_base_url).rstrip("/")
        self.timeout = timeout
        if not self.api_token:
            raise GbizInfoError("Missing GBIZINFO_API_TOKEN. Add it to .env or environment variables.")

    @property
    def headers(self) -> dict[str, str]:
        return {"Accept": "application/json", "X-hojinInfo-api-token": self.api_token or ""}

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.get(url, headers=self.headers, params=params)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:500]
            raise GbizInfoError(f"gBizINFO HTTP {exc.response.status_code}: {detail}") from exc
        except Exception as exc:
            raise GbizInfoError(f"gBizINFO request failed: {exc}") from exc

    def search_companies(
        self,
        *,
        name: str | None = None,
        prefecture: str | None = None,
        corporate_type: str = "301,305",
        page: int = 1,
        limit: int = 100,
        exist_flg: str | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "page": str(page),
            "limit": str(min(limit, 5000)),
            "metadata_flg": "false",
        }
        if name:
            params["name"] = name
        if prefecture:
            params["prefecture"] = prefecture
        if corporate_type:
            params["corporate_type"] = corporate_type
        if exist_flg:
            params["exist_flg"] = exist_flg
        data = self._get("/v2/hojin", params=params)
        return _extract_hojin_infos(data)

    def get_company(self, corporate_number: str) -> dict[str, Any] | None:
        data = self._get(f"/v2/hojin/{corporate_number}", params={"metadata_flg": "false"})
        infos = _extract_hojin_infos(data)
        return infos[0] if infos else None

    def enrich_batch(self, corporate_numbers: list[str], delay: float = 0.15) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for number in corporate_numbers:
            try:
                item = self.get_company(number)
                if item:
                    results.append(item)
            except GbizInfoError as exc:
                logger.warning("Failed to enrich %s: %s", number, exc)
            time.sleep(delay)
        return results


def _extract_hojin_infos(data: dict[str, Any]) -> list[dict[str, Any]]:
    infos = data.get("hojin-infos") or data.get("hojin_infos") or []
    if isinstance(infos, dict):
        return [infos]
    if isinstance(infos, list):
        return [item for item in infos if isinstance(item, dict)]
    return []


def normalize_company_info(item: dict[str, Any]) -> dict[str, Any]:
    industry = item.get("industry")
    if isinstance(industry, list):
        industry_name = ", ".join(str(value) for value in industry if value)
    else:
        industry_name = str(industry) if industry else None

    return {
        "corporate_number": item.get("corporate_number"),
        "name": item.get("name"),
        "name_en": item.get("name_en"),
        "address": item.get("location"),
        "industry_name": industry_name,
        "capital_amount": item.get("capital_stock"),
        "employee_count": item.get("employee_number"),
        "employee_count_male": item.get("company_size_male"),
        "employee_count_female": item.get("company_size_female"),
        "business_description": item.get("business_summary"),
        "established_date": item.get("date_of_establishment") or item.get("founding_year"),
        "website_url": item.get("company_url"),
        "representative_name": item.get("representative_name"),
        "last_updated": item.get("update_date"),
    }


def search_companies(**kwargs: Any) -> list[dict[str, Any]]:
    return GbizInfoClient().search_companies(**kwargs)


def enrich_company(corporate_number: str) -> dict[str, Any] | None:
    return GbizInfoClient().get_company(corporate_number)
