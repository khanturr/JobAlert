from __future__ import annotations

from datetime import datetime
from typing import Any

from bs4 import BeautifulSoup

from job_monitor.adapters.base import AdapterError, BaseAdapter, require_slug, text_or_empty
from job_monitor.models import Company, JobPosting


class WorkableAdapter(BaseAdapter):
    ats_type = "workable"

    def fetch_jobs(self, company: Company) -> list[JobPosting]:
        slug = require_slug(company)
        payload = {"query": "", "location": [], "department": [], "worktype": []}
        endpoints = [
            f"https://apply.workable.com/api/v3/accounts/{slug}/jobs",
            f"https://apply.workable.com/api/v1/accounts/{slug}/jobs",
        ]
        last_error: Exception | None = None
        for url in endpoints:
            try:
                response = self.client.post(url, json=payload)
                response.raise_for_status()
                return [_normalize(company, item) for item in _extract_jobs(response.json())]
            except Exception as exc:
                last_error = exc
        raise AdapterError(f"Could not fetch Workable jobs for {company.name}: {last_error}")


def _extract_jobs(payload: dict[str, Any]) -> list[dict[str, Any]]:
    for key in ("results", "jobs", "items"):
        value = payload.get(key)
        if isinstance(value, list):
            return value
    return []


def _normalize(company: Company, item: dict[str, Any]) -> JobPosting:
    shortcode = text_or_empty(item.get("shortcode") or item.get("id"))
    title = text_or_empty(item.get("title"))
    location = item.get("location") or {}
    if isinstance(location, dict):
        location_text = text_or_empty(location.get("city") or location.get("location_str") or location.get("country"))
    else:
        location_text = text_or_empty(location)
    return JobPosting(
        company=company.name,
        external_id=shortcode or title,
        title=title,
        location=location_text or "Unknown",
        team=text_or_empty(item.get("department")) or None,
        url=text_or_empty(item.get("url") or item.get("application_url")) or f"{company.careers_url}/{shortcode}",
        description=_html_to_text(text_or_empty(item.get("description") or item.get("full_description"))),
        date_posted=_parse_datetime(item.get("published") or item.get("published_on") or item.get("created_at")),
        ats_type=WorkableAdapter.ats_type,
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
