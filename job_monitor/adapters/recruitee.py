from __future__ import annotations

from datetime import datetime
from typing import Any

from bs4 import BeautifulSoup

from job_monitor.adapters.base import BaseAdapter, require_slug, text_or_empty
from job_monitor.models import Company, JobPosting


class RecruiteeAdapter(BaseAdapter):
    ats_type = "recruitee"

    def fetch_jobs(self, company: Company) -> list[JobPosting]:
        slug = require_slug(company)
        url = f"https://{slug}.recruitee.com/api/offers/"
        response = self.client.get(url)
        response.raise_for_status()
        jobs = response.json().get("offers") or []
        return [_normalize(company, slug, item) for item in jobs]


def _normalize(company: Company, slug: str, item: dict[str, Any]) -> JobPosting:
    title = text_or_empty(item.get("title"))
    location = item.get("location") or {}
    if isinstance(location, dict):
        location_text = text_or_empty(location.get("name") or location.get("city"))
    else:
        location_text = text_or_empty(location)
    return JobPosting(
        company=company.name,
        external_id=text_or_empty(item.get("id") or item.get("slug") or title),
        title=title,
        location=location_text or "Unknown",
        team=text_or_empty(item.get("department")) or None,
        url=text_or_empty(item.get("careers_url")) or f"https://{slug}.recruitee.com/o/{item.get('slug')}",
        description=_html_to_text(text_or_empty(item.get("description"))),
        date_posted=_parse_datetime(item.get("published_at") or item.get("created_at")),
        ats_type=RecruiteeAdapter.ats_type,
    )


def _html_to_text(value: str) -> str:
    return BeautifulSoup(value, "html.parser").get_text("\n", strip=True) if value else ""


def _parse_datetime(value: object) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
