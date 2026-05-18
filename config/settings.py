from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


load_dotenv()


def _int_env(name: str, default: int) -> int:
    value = os.getenv(name)
    if not value:
        return default
    try:
        return int(value)
    except ValueError:
        return default


def _bool_env(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    gbizinfo_api_token: str | None = os.getenv("GBIZINFO_API_TOKEN") or None
    gbizinfo_base_url: str = os.getenv("GBIZINFO_BASE_URL", "https://api.info.gbiz.go.jp/hojin")
    houjin_bangou_app_id: str | None = os.getenv("HOJIN_BANGOU_APP_ID") or None
    llm_provider: str = os.getenv("LLM_PROVIDER", "ollama")
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "gemma2:2b")
    gemini_api_key: str | None = os.getenv("GEMINI_API_KEY") or None
    openai_compatible_api_key: str | None = os.getenv("OPENAI_COMPATIBLE_API_KEY") or os.getenv("LLM_API_KEY") or None
    openai_compatible_base_url: str = os.getenv("OPENAI_COMPATIBLE_BASE_URL", "https://llm.chiasegpu.vn/v1")
    openai_compatible_model: str = os.getenv("OPENAI_COMPATIBLE_MODEL", "csu/pro/minimax-m2.7")
    company_limit: int = _int_env("COMPANY_LIMIT", 100)
    database_path: str = os.getenv("DATABASE_PATH", "data/jp_leads.db")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    crawl_timeout: int = _int_env("CRAWL_TIMEOUT", 30)
    crawl_delay: int = _int_env("CRAWL_DELAY", 2)
    max_pages_per_site: int = _int_env("MAX_PAGES_PER_SITE", 8)
    max_sitemap_urls: int = _int_env("MAX_SITEMAP_URLS", 30)
    max_pdfs_per_site: int = _int_env("MAX_PDFS_PER_SITE", 3)
    max_pdf_bytes: int = _int_env("MAX_PDF_BYTES", 3000000)
    smtp_timeout: int = _int_env("SMTP_TIMEOUT", 10)
    smtp_enable: bool = _bool_env("SMTP_ENABLE", True)
    smtp_from_email: str = os.getenv("SMTP_FROM_EMAIL", "verify@example.com")
    smtp_helo_domain: str = os.getenv("SMTP_HELO_DOMAIN", "example.com")
    smtp_delay: int = _int_env("SMTP_DELAY", 2)
    smtp_max_mx: int = _int_env("SMTP_MAX_MX", 2)
    smtp_catch_all_probes: int = _int_env("SMTP_CATCH_ALL_PROBES", 2)
    smtp_catch_all_min_accepts: int = _int_env("SMTP_CATCH_ALL_MIN_ACCEPTS", 2)
    smtp_catch_all_min_rejects: int = _int_env("SMTP_CATCH_ALL_MIN_REJECTS", 2)
    smtp_catch_all_track_latency: bool = _bool_env("SMTP_CATCH_ALL_TRACK_LATENCY", True)
    output_dir: str = os.getenv("OUTPUT_DIR", "data/output")

    @property
    def database_file(self) -> Path:
        return Path(self.database_path)

    @property
    def output_path(self) -> Path:
        return Path(self.output_dir)


settings = Settings()
