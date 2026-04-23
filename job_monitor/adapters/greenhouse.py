from __future__ import annotations

from datetime import datetime
from typing import Any

from job_monitor.adapters.base import BaseAdapter, require_slug, text_or_empty
from job_monitor.models import Company, JobPosting


class GreenhouseAdapter(BaseAdapter):
    ats_type = "greenhouse"

    def fetch_jobs(self, company: Company) -> list[JobPosting]:
        slug = require_slug(company)
        url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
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
                    team=_team(item),
                    url=text_or_empty(item.get("absolute_url")),
                    description=text_or_empty(item.get("content")),
                    date_posted=_parse_datetime(item.get("updated_at")),
                    ats_type=self.ats_type,
                )
            )
        return jobs


def _location(item: dict[str, Any]) -> str:
    location = item.get("location") or {}
    return text_or_empty(location.get("name")) or "Unknown"


def _team(item: dict[str, Any]) -> str | None:
    departments = item.get("departments") or []
    names = [text_or_empty(dept.get("name")) for dept in departments if dept.get("name")]
    return ", ".join(names) if names else None


def _parse_datetime(value: object) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
