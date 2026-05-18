from __future__ import annotations

from sqlalchemy import Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    corporate_number: Mapped[str] = mapped_column(String(13), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    name_en: Mapped[str | None] = mapped_column(String(255))
    address: Mapped[str | None] = mapped_column(Text)
    prefecture: Mapped[str | None] = mapped_column(String(32), index=True)
    industry_code: Mapped[str | None] = mapped_column(String(64), index=True)
    industry_name: Mapped[str | None] = mapped_column(String(255))
    capital_amount: Mapped[int | None] = mapped_column(Integer)
    employee_count: Mapped[int | None] = mapped_column(Integer)
    employee_count_male: Mapped[int | None] = mapped_column(Integer)
    employee_count_female: Mapped[int | None] = mapped_column(Integer)
    business_description: Mapped[str | None] = mapped_column(Text)
    established_date: Mapped[str | None] = mapped_column(String(32))
    website_url: Mapped[str | None] = mapped_column(String(512))
    phone: Mapped[str | None] = mapped_column(String(64))
    representative_title: Mapped[str | None] = mapped_column(String(128))
    representative_name: Mapped[str | None] = mapped_column(String(255))
    email_domain: Mapped[str | None] = mapped_column(String(255), index=True)
    email_domain_source: Mapped[str | None] = mapped_column(String(64))
    last_updated: Mapped[str | None] = mapped_column(String(64))
    source: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[str | None] = mapped_column(String(64), default="CURRENT_TIMESTAMP")

    bod_members: Mapped[list["BodMember"]] = relationship(back_populates="company")
    emails: Mapped[list["Email"]] = relationship(back_populates="company")
    email_evidences: Mapped[list["EmailEvidence"]] = relationship(back_populates="company")
    lead_score: Mapped["LeadScore | None"] = relationship(back_populates="company")


class BodMember(Base):
    __tablename__ = "bod_members"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[str | None] = mapped_column(String(128))
    title_en: Mapped[str | None] = mapped_column(String(128))
    name_romaji: Mapped[str | None] = mapped_column(String(255))
    source: Mapped[str | None] = mapped_column(String(64))
    last_updated: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[str | None] = mapped_column(String(64), default="CURRENT_TIMESTAMP")

    company: Mapped[Company] = relationship(back_populates="bod_members")


class CompanyWebsite(Base):
    __tablename__ = "company_websites"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    url: Mapped[str] = mapped_column(String(512), nullable=False)
    crawl_status: Mapped[str] = mapped_column(String(32), default="pending")
    raw_html: Mapped[str | None] = mapped_column(Text)
    extracted_text: Mapped[str | None] = mapped_column(Text)
    tech_stack: Mapped[str | None] = mapped_column(Text)
    has_english_page: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    crawled_at: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[str | None] = mapped_column(String(64), default="CURRENT_TIMESTAMP")


class Email(Base):
    __tablename__ = "emails"
    __table_args__ = (UniqueConstraint("company_id", "email", name="uq_company_email"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    bod_member_id: Mapped[int | None] = mapped_column(ForeignKey("bod_members.id"))
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    email_type: Mapped[str] = mapped_column(String(32), default="predicted")
    pattern: Mapped[str | None] = mapped_column(String(64))
    confidence_score: Mapped[float | None] = mapped_column(Float)
    source_url: Mapped[str | None] = mapped_column(String(512))
    source_type: Mapped[str | None] = mapped_column(String(64))
    page_type: Mapped[str | None] = mapped_column(String(64))
    is_person_like: Mapped[int] = mapped_column(Integer, default=0)
    validation_status: Mapped[str] = mapped_column(String(32), default="unchecked")
    validation_detail: Mapped[str | None] = mapped_column(Text)
    is_catch_all: Mapped[int] = mapped_column(Integer, default=0)
    validated_at: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[str | None] = mapped_column(String(64), default="CURRENT_TIMESTAMP")

    company: Mapped[Company] = relationship(back_populates="emails")


class EmailEvidence(Base):
    __tablename__ = "email_evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    source_url: Mapped[str | None] = mapped_column(String(512))
    source_type: Mapped[str | None] = mapped_column(String(64))
    page_type: Mapped[str | None] = mapped_column(String(64))
    is_person_like: Mapped[int] = mapped_column(Integer, default=0)
    is_role_based: Mapped[int] = mapped_column(Integer, default=0)
    nearby_name: Mapped[str | None] = mapped_column(String(255))
    detected_pattern: Mapped[str | None] = mapped_column(String(64))
    confidence_score: Mapped[float | None] = mapped_column(Float)
    raw_excerpt: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str | None] = mapped_column(String(64), default="CURRENT_TIMESTAMP")

    company: Mapped[Company] = relationship(back_populates="email_evidences")


class LeadScore(Base):
    __tablename__ = "lead_scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), unique=True, index=True)
    total_score: Mapped[float] = mapped_column(Float, default=0)
    industry_score: Mapped[float] = mapped_column(Float, default=0)
    size_score: Mapped[float] = mapped_column(Float, default=0)
    activity_score: Mapped[float] = mapped_column(Float, default=0)
    tech_score: Mapped[float] = mapped_column(Float, default=0)
    digital_maturity_score: Mapped[float] = mapped_column(Float, default=0)
    outsourcing_likelihood: Mapped[str | None] = mapped_column(String(32))
    recommended_services: Mapped[str | None] = mapped_column(Text)
    sales_angle: Mapped[str | None] = mapped_column(Text)
    llm_analysis: Mapped[str | None] = mapped_column(Text)
    llm_model: Mapped[str | None] = mapped_column(String(128))
    scored_at: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[str | None] = mapped_column(String(64), default="CURRENT_TIMESTAMP")

    company: Mapped[Company] = relationship(back_populates="lead_score")


class PipelineLog(Base):
    __tablename__ = "pipeline_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(64), nullable=False)
    step: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    records_processed: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[str | None] = mapped_column(String(64))
    completed_at: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[str | None] = mapped_column(String(64), default="CURRENT_TIMESTAMP")
