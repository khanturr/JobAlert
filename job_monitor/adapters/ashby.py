from __future__ import annotations

from datetime import datetime
from typing import Any

from job_monitor.adapters.base import BaseAdapter, require_slug, text_or_empty
from job_monitor.models import Company, JobPosting


class AshbyAdapter(BaseAdapter):
    ats_type = "ashby"

    def fetch_jobs(self, company: Company) -> list[JobPosting]:
        slug = require_slug(company)
        url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}"
        response = self.client.get(url)
        response.raise_for_status()
        payload = response.json()
        jobs: list[JobPosting] = []

        for item in payload.get("jobs", []):
            jobs.append(
                JobPosting(
                    company=company.name,
                    external_id=text_or_empty(item.get("id")),
                    title=text_or_empty(item.get("title")),
                    location=_location(item),
                    team=text_or_empty(item.get("department")) or None,
                    url=text_or_empty(item.get("jobUrl")),
                    description=text_or_empty(item.get("descriptionHtml")) or text_or_empty(item.get("descriptionPlain")),
                    date_posted=_parse_datetime(item.get("publishedAt")),
                    ats_type=self.ats_type,
                )
            )
        return jobs


def _location(item: dict[str, Any]) -> str:
    location = item.get("location")
    if isinstance(location, dict):
        return text_or_empty(location.get("name")) or "Unknown"
    return text_or_empty(location) or "Unknown"


def _parse_datetime(value: object) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
