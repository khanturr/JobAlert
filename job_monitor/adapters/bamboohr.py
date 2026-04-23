from __future__ import annotations

from datetime import datetime
from typing import Any

from bs4 import BeautifulSoup

from job_monitor.adapters.base import BaseAdapter, require_slug, text_or_empty
from job_monitor.models import Company, JobPosting


class BambooHRAdapter(BaseAdapter):
    ats_type = "bamboohr"

    def fetch_jobs(self, company: Company) -> list[JobPosting]:
        subdomain = require_slug(company)
        url = f"https://{subdomain}.bamboohr.com/careers/list"
        response = self.client.get(url)
        response.raise_for_status()
        jobs = response.json().get("result") or []
        return [_normalize(company, subdomain, item) for item in jobs]


def _normalize(company: Company, subdomain: str, item: dict[str, Any]) -> JobPosting:
    job_id = text_or_empty(item.get("id"))
    return JobPosting(
        company=company.name,
        external_id=job_id or text_or_empty(item.get("jobOpeningName")),
        title=text_or_empty(item.get("jobOpeningName")),
        location=text_or_empty(item.get("location", {}).get("name") if isinstance(item.get("location"), dict) else item.get("location")) or "Unknown",
        team=text_or_empty(item.get("departmentLabel")) or None,
        url=f"https://{subdomain}.bamboohr.com/careers/{job_id}",
        description=_html_to_text(text_or_empty(item.get("description"))),
        date_posted=_parse_datetime(item.get("postedDate")),
        ats_type=BambooHRAdapter.ats_type,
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
