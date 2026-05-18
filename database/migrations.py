from __future__ import annotations

from sqlalchemy import inspect, text

from database.connection import get_engine
from database.connection import init_db


def _ensure_column(table_name: str, column_name: str, ddl: str) -> None:
    engine = get_engine()
    inspector = inspect(engine)
    columns = {column["name"] for column in inspector.get_columns(table_name)}
    if column_name in columns:
        return
    with engine.begin() as connection:
        connection.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {ddl}"))


def run_migrations() -> None:
    init_db()
    engine = get_engine()
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    if "companies" in tables:
        _ensure_column("companies", "email_domain", "email_domain VARCHAR(255)")
        _ensure_column("companies", "email_domain_source", "email_domain_source VARCHAR(64)")

    if "emails" in tables:
        _ensure_column("emails", "confidence_score", "confidence_score FLOAT")
        _ensure_column("emails", "source_url", "source_url VARCHAR(512)")
        _ensure_column("emails", "source_type", "source_type VARCHAR(64)")
        _ensure_column("emails", "page_type", "page_type VARCHAR(64)")
        _ensure_column("emails", "is_person_like", "is_person_like INTEGER DEFAULT 0")
