from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(slots=True)
class Company:
    name: str
    ats_type: str
    careers_url: str
    slug: str | None = None
    metadata: dict[str, Any] | None = None


@dataclass(slots=True)
class JobPosting:
    company: str
    external_id: str
    title: str
    location: str
    team: str | None
    url: str
    description: str | None
    date_posted: datetime | None
    ats_type: str


@dataclass(slots=True)
class RuleResult:
    candidate: bool
    reason: str


@dataclass(slots=True)
class LLMScore:
    relevant: bool
    score_1_to_5: int
    role_type: str
    reason: str


@dataclass(slots=True)
class StoredJob:
    id: int
    company: str
    external_id: str
    title: str
    location: str
    team: str | None
    url: str
    description: str | None
    date_posted: str | None
    ats_type: str
    content_hash: str
    first_seen_at: str
    last_seen_at: str
    notified: bool
