from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from job_monitor.adapters.base import BaseAdapter, require_slug, text_or_empty
from job_monitor.models import Company, JobPosting


class LeverAdapter(BaseAdapter):
    ats_type = "lever"

    def fetch_jobs(self, company: Company) -> list[JobPosting]:
        slug = require_slug(company)
        url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
        response = self.client.get(url)
        response.raise_for_status()
        payload = response.json()
        jobs: list[JobPosting] = []

        for item in payload:
            categories = item.get("categories") or {}
            jobs.append(
                JobPosting(
                    company=company.name,
                    external_id=text_or_empty(item.get("id")),
                    title=text_or_empty(item.get("text")),
                    location=text_or_empty(categories.get("location")) or "Unknown",
                    team=text_or_empty(categories.get("team")) or None,
                    url=text_or_empty(item.get("hostedUrl")) or text_or_empty(item.get("applyUrl")),
                    description=_description(item),
                    date_posted=_parse_created_at(item.get("createdAt")),
                    ats_type=self.ats_type,
                )
            )
        return jobs


def _description(item: dict[str, Any]) -> str:
    parts = [text_or_empty(item.get("descriptionPlain"))]
    for section in item.get("lists") or []:
        heading = text_or_empty(section.get("text"))
        content = "\n".join(text_or_empty(x) for x in section.get("content") or [])
        if heading or content:
            parts.append(f"{heading}\n{content}".strip())
    return "\n\n".join(part for part in parts if part)


def _parse_created_at(value: object) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc)
    except (TypeError, ValueError, OSError):
        return None
