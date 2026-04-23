from __future__ import annotations

from datetime import datetime
from typing import Any

from bs4 import BeautifulSoup

from job_monitor.adapters.base import BaseAdapter, require_slug, text_or_empty
from job_monitor.models import Company, JobPosting


class SmartRecruitersAdapter(BaseAdapter):
    ats_type = "smartrecruiters"

    def fetch_jobs(self, company: Company) -> list[JobPosting]:
        slug = require_slug(company)
        limit = int((company.metadata or {}).get("limit", 100))
        fetch_details = bool((company.metadata or {}).get("fetch_details", False))
        url = f"https://api.smartrecruiters.com/v1/companies/{slug}/postings"
        response = self.client.get(url, params={"limit": limit, "offset": 0})
        response.raise_for_status()
        postings = response.json().get("content") or []

        jobs: list[JobPosting] = []
        for item in postings:
            detail = self._fetch_detail(slug, item) if fetch_details else {}
            jobs.append(_normalize(company, item, detail))
        return jobs

    def _fetch_detail(self, slug: str, item: dict[str, Any]) -> dict[str, Any]:
        ref = item.get("ref") or item.get("id")
        if not ref:
            return {}
        url = str(ref) if str(ref).startswith("http") else f"https://api.smartrecruiters.com/v1/companies/{slug}/postings/{ref}"
        try:
            response = self.client.get(url)
            response.raise_for_status()
            return response.json()
        except Exception:
            return {}


def _normalize(company: Company, item: dict[str, Any], detail: dict[str, Any]) -> JobPosting:
    data = detail or item
    location = data.get("location") or {}
    department = data.get("department") or {}
    title = text_or_empty(data.get("name") or item.get("name"))
    external_id = text_or_empty(data.get("id") or data.get("ref") or item.get("id") or title)
    description = data.get("jobAd") or {}
    return JobPosting(
        company=company.name,
        external_id=external_id,
        title=title,
        location=text_or_empty(location.get("city") or location.get("fullLocation")) or "Unknown",
        team=text_or_empty(department.get("label") or department.get("name")) or None,
        url=text_or_empty(data.get("postingUrl") or item.get("postingUrl") or company.careers_url),
        description=_html_to_text(text_or_empty(description.get("sections", {}).get("jobDescription") or data.get("description"))),
        date_posted=_parse_datetime(data.get("releasedDate") or item.get("releasedDate")),
        ats_type=SmartRecruitersAdapter.ats_type,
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
