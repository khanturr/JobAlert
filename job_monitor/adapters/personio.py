from __future__ import annotations

from datetime import datetime
from typing import Any

from bs4 import BeautifulSoup

from job_monitor.adapters.base import BaseAdapter, require_slug, text_or_empty
from job_monitor.models import Company, JobPosting


class PersonioAdapter(BaseAdapter):
    ats_type = "personio"

    def fetch_jobs(self, company: Company) -> list[JobPosting]:
        slug = require_slug(company)
        url = f"https://{slug}.jobs.personio.de/search.json"
        response = self.client.get(url)
        response.raise_for_status()
        data = response.json()
        jobs = data.get("jobs") if isinstance(data, dict) else data
        return [_normalize(company, slug, item) for item in jobs or []]


def _normalize(company: Company, slug: str, item: dict[str, Any]) -> JobPosting:
    title = text_or_empty(item.get("name") or item.get("title"))
    job_id = text_or_empty(item.get("id") or item.get("slug") or title)
    location = item.get("office") or item.get("location") or {}
    department = item.get("department") or {}
    return JobPosting(
        company=company.name,
        external_id=job_id,
        title=title,
        location=_object_name(location) or "Unknown",
        team=_object_name(department) or None,
        url=text_or_empty(item.get("url")) or f"https://{slug}.jobs.personio.de/job/{job_id}",
        description=_html_to_text(text_or_empty(item.get("description") or item.get("jobDescription"))),
        date_posted=_parse_datetime(item.get("created_at") or item.get("published_at")),
        ats_type=PersonioAdapter.ats_type,
    )


def _object_name(value: object) -> str:
    if isinstance(value, dict):
        return text_or_empty(value.get("name") or value.get("title"))
    return text_or_empty(value)


def _html_to_text(value: str) -> str:
    return BeautifulSoup(value, "html.parser").get_text("\n", strip=True) if value else ""


def _parse_datetime(value: object) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
