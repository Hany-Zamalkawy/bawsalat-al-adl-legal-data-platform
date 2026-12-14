"""Pydantic v2 request and response contracts for Mizan / Bawsalat Al-Adl API."""

from __future__ import annotations

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class AssistantRequest(BaseModel):
    query: str = Field(min_length=3, max_length=2000)
    as_of: date | None = None


class SubscriptionRequest(BaseModel):
    subscriber_id: UUID
    law_id: UUID | None = None
    topic: str | None = Field(default=None, max_length=120)


class VerificationRequest(BaseModel):
    effective_from: date
    effective_to: date | None = None
    published_on: date | None = None
    source_tier: Literal["official_gazette", "government", "official_agency"]


class ProcedureRequest(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    topic: str = Field(min_length=2, max_length=120)
    jurisdiction: str | None = None
    steps: list[str] = Field(min_length=1)
    required_documents: list[str] = Field(default_factory=list)
    responsible_authority: str | None = None
    source_url: str = Field(min_length=8, max_length=2000)
    source_tier: str = Field(min_length=2, max_length=100)
    currentness_note: str | None = None


class ProcedureVerifyRequest(BaseModel):
    verified_on: date


class AmendmentVerifyRequest(BaseModel):
    source_tier: Literal["official_gazette", "government", "official_agency"]
    published_on: date | None = None
    effective_date: date | None = None
