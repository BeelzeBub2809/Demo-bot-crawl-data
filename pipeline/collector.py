from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select

from config.settings import settings
from database.connection import get_session
from database.models import BodMember, Company
from sources.gbizinfo_client import GbizInfoClient, GbizInfoError, normalize_company_info
from utils.japanese import extract_prefecture_from_address


DEMO_COMPANIES = [
    {
        "corporate_number": "1180301018771",
        "name": "トヨタ自動車株式会社",
        "address": "愛知県豊田市トヨタ町1番地",
        "industry_name": "製造業",
        "capital_amount": 635401000,
        "employee_count": 70056,
        "business_description": "自動車および関連部品の製造、販売、モビリティサービス。",
        "website_url": "https://global.toyota/jp/",
        "representative_title": "代表取締役社長",
        "representative_name": "佐藤 恒治",
    },
    {
        "corporate_number": "5010401067252",
        "name": "ソニーグループ株式会社",
        "address": "東京都港区港南1丁目7番1号",
        "industry_name": "電気機器、エンタテインメント、金融",
        "capital_amount": 88021400,
        "employee_count": 113000,
        "business_description": "ゲーム、音楽、映画、エレクトロニクス、金融等の事業。",
        "website_url": "https://www.sony.com/ja/",
        "representative_title": "代表執行役",
        "representative_name": "十時 裕樹",
    },
    {
        "corporate_number": "1130001011420",
        "name": "任天堂株式会社",
        "address": "京都府京都市南区上鳥羽鉾立町11番地1",
        "industry_name": "ゲーム、娯楽用品製造業",
        "capital_amount": 10065400,
        "employee_count": 7790,
        "business_description": "家庭用レジャー機器の製造、販売。",
        "website_url": "https://www.nintendo.co.jp/",
        "representative_title": "代表取締役社長",
        "representative_name": "古川 俊太郎",
    },
    {
        "corporate_number": "9010401044419",
        "name": "中堅物流サンプル株式会社",
        "address": "東京都江東区青海1丁目1番1号",
        "industry_name": "物流、運輸業",
        "capital_amount": 80000,
        "employee_count": 250,
        "business_description": "国内物流、倉庫管理、配送ネットワーク運営。",
        "website_url": None,
        "representative_title": "代表取締役",
        "representative_name": "山田 太郎",
    },
    {
        "corporate_number": "9010401044420",
        "name": "地方製造サンプル株式会社",
        "address": "大阪府大阪市北区梅田1丁目1番1号",
        "industry_name": "製造業",
        "capital_amount": 50000,
        "employee_count": 120,
        "business_description": "産業機械部品の製造、品質管理、受託加工。",
        "website_url": None,
        "representative_title": "代表取締役",
        "representative_name": "鈴木 花子",
    },
]


def _upsert_company(data: dict, source: str) -> int:
    now = datetime.now(timezone.utc).isoformat()
    with get_session() as session:
        corporate_number = data.get("corporate_number")
        name = data.get("name")
        if not corporate_number or not name:
            raise ValueError("corporate_number and name are required")
        company = session.execute(select(Company).where(Company.corporate_number == corporate_number)).scalar_one_or_none()
        if not company:
            company = Company(corporate_number=corporate_number, name=name)
            session.add(company)
            session.flush()

        company.name = name
        company.name_en = data.get("name_en") or company.name_en
        company.address = data.get("address") or company.address
        company.prefecture = extract_prefecture_from_address(company.address)
        company.industry_name = data.get("industry_name") or company.industry_name
        company.capital_amount = data.get("capital_amount") or company.capital_amount
        company.employee_count = data.get("employee_count") or company.employee_count
        company.employee_count_male = data.get("employee_count_male") or company.employee_count_male
        company.employee_count_female = data.get("employee_count_female") or company.employee_count_female
        company.business_description = data.get("business_description") or company.business_description
        company.established_date = str(data.get("established_date")) if data.get("established_date") else company.established_date
        company.website_url = data.get("website_url") or company.website_url
        company.representative_title = data.get("representative_title") or company.representative_title
        company.representative_name = data.get("representative_name") or company.representative_name
        company.last_updated = data.get("last_updated") or now
        company.source = source

        if company.representative_name:
            existing_bod = session.execute(
                select(BodMember).where(
                    BodMember.company_id == company.id,
                    BodMember.full_name == company.representative_name,
                )
            ).scalar_one_or_none()
            if not existing_bod:
                session.add(
                    BodMember(
                        company_id=company.id,
                        full_name=company.representative_name,
                        title=company.representative_title,
                        source=source,
                        last_updated=now,
                    )
                )
        return company.id


def collect_initial_dataset(
    limit: int = 100,
    *,
    name: str | None = None,
    prefecture: str | None = None,
    use_demo_fallback: bool = True,
) -> list[int]:
    inserted_ids: list[int] = []
    if settings.gbizinfo_api_token:
        client = GbizInfoClient()
        try:
            items = client.search_companies(name=name, prefecture=prefecture, limit=limit)
            for item in items[:limit]:
                normalized = normalize_company_info(item)
                if normalized.get("corporate_number") and normalized.get("name"):
                    inserted_ids.append(_upsert_company(normalized, "gbizinfo"))
            return inserted_ids
        except GbizInfoError as exc:
            if not use_demo_fallback:
                raise
            print(f"gBizINFO failed, falling back to demo seed: {exc}")

    for data in DEMO_COMPANIES[:limit]:
        inserted_ids.append(_upsert_company(data, "demo_seed"))
    return inserted_ids


def enrich_existing_companies(limit: int = 100) -> list[int]:
    if not settings.gbizinfo_api_token:
        raise GbizInfoError("Missing GBIZINFO_API_TOKEN. Add it to .env before running enrich.")
    with get_session() as session:
        corporate_numbers = [
            row[0]
            for row in session.execute(select(Company.corporate_number).limit(limit)).all()
        ]
    client = GbizInfoClient()
    enriched_ids: list[int] = []
    for item in client.enrich_batch(corporate_numbers):
        normalized = normalize_company_info(item)
        if normalized.get("corporate_number") and normalized.get("name"):
            enriched_ids.append(_upsert_company(normalized, "gbizinfo"))
    return enriched_ids
