from __future__ import annotations

from abc import ABC, abstractmethod

import httpx

from job_monitor.models import Company, JobPosting


class AdapterError(RuntimeError):
    pass


class BaseAdapter(ABC):
    ats_type: str

    def __init__(self, client: httpx.Client) -> None:
        self.client = client

    @abstractmethod
    def fetch_jobs(self, company: Company) -> list[JobPosting]:
        """Return normalized postings for one company."""


def require_slug(company: Company) -> str:
    if company.slug:
        return company.slug
    raise AdapterError(f"{company.name} requires a slug for {company.ats_type}")


def text_or_empty(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()
