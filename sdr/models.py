"""Pydantic data models for the AI SDR pipeline."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from pydantic import BaseModel, Field


class CrawledPage(BaseModel):
    url: str
    title: str = ""
    meta_description: str = ""
    headings: List[str] = Field(default_factory=list)
    text_excerpt: str = ""
    status_code: int = 200


class SiteProfile(BaseModel):
    input_url: str
    domain: str
    company_name: str
    tagline: str = ""
    summary: str = ""
    key_pages: List[CrawledPage] = Field(default_factory=list)
    detected_customers: List[str] = Field(default_factory=list)
    detected_integrations: List[str] = Field(default_factory=list)
    detected_features: List[str] = Field(default_factory=list)
    combined_text: str = ""


class IdealCustomerProfile(BaseModel):
    company_name: str
    product_summary: str
    value_proposition: str
    target_industries: List[str] = Field(default_factory=list)
    company_size: str = ""
    geographies: List[str] = Field(default_factory=list)
    buyer_personas: List[str] = Field(default_factory=list)
    pain_points: List[str] = Field(default_factory=list)
    buying_triggers: List[str] = Field(default_factory=list)
    disqualifiers: List[str] = Field(default_factory=list)
    existing_customers_to_exclude: List[str] = Field(default_factory=list)
    search_queries: List[str] = Field(default_factory=list)
    generation_method: str = "heuristic"


class Lead(BaseModel):
    lead_id: int
    company: str
    industry: str = ""
    person_name: str
    role: str
    location: str = ""
    source_url: str
    source_type: str = ""
    evidence_snippet: str = ""
    icp_fit_reason: str = ""
    fit_score: int = Field(default=80, ge=0, le=100)
    verified: bool = False
    verification_note: str = ""


class OutreachSequence(BaseModel):
    lead_id: int
    company: str
    person_name: str
    role: str
    email_1_subject: str
    email_1_body: str
    followup_subject: str
    followup_body: str
    personalization_hook: str = ""
    generation_method: str = "template-grounded"


class SDRReport(BaseModel):
    generated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    target_url: str
    domain: str
    company_name: str
    icp: IdealCustomerProfile
    leads: List[Lead] = Field(default_factory=list)
    outreach: List[OutreachSequence] = Field(default_factory=list)
    pages_crawled: int = 0
    notes: List[str] = Field(default_factory=list)
