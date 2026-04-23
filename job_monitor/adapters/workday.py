from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from bs4 import BeautifulSoup

from job_monitor.adapters.base import AdapterError, BaseAdapter
from job_monitor.models import Company, JobPosting

logger = logging.getLogger(__name__)


class WorkdayAdapter(BaseAdapter):
    ats_type = "workday"

    def fetch_jobs(self, company: Company) -> list[JobPosting]:
        """Fetch Workday CXS job listings for tenants configured in CSV metadata.

        TODO:
        - Add tenant fixtures for companies whose Workday sites customize payloads.
        - Add Playwright-based endpoint discovery for career URLs that hide tenant/site names.
        """
        metadata = company.metadata or {}
        host = _required_metadata(company, metadata, "host")
        tenant = _required_metadata(company, metadata, "tenant")
        site = _required_metadata(company, metadata, "site")
        limit = int(metadata.get("limit", 20))
        max_pages = int(metadata.get("max_pages", 3))
        fetch_details = bool(metadata.get("fetch_details", True))

        jobs: list[JobPosting] = []
        for page in range(max_pages):
            offset = page * limit
            payload = {"appliedFacets": {}, "limit": limit, "offset": offset, "searchText": ""}
            url = f"https://{host}/wday/cxs/{tenant}/{site}/jobs"
            response = self.client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
            postings = data.get("jobPostings") or []
            if not postings:
                break

            for item in postings:
                detail = _fetch_detail(self.client, host, tenant, site, item) if fetch_details else {}
                jobs.append(_normalize(company, host, site, item, detail))

            total = int(data.get("total") or 0)
            if offset + limit >= total:
                break

        return jobs


def _required_metadata(company: Company, metadata: dict[str, Any], key: str) -> str:
    value = metadata.get(key)
    if not value:
        raise AdapterError(f"{company.name} Workday metadata is missing {key!r}")
    return str(value)


def _fetch_detail(client, host: str, tenant: str, site: str, item: dict[str, Any]) -> dict[str, Any]:
    external_path = str(item.get("externalPath") or "")
    if not external_path:
        return {}
    url = f"https://{host}/wday/cxs/{tenant}/{site}{external_path}"
    try:
        response = client.get(url)
        response.raise_for_status()
        data = response.json()
    except Exception as exc:
        logger.debug("Could not fetch Workday detail for %s: %s", external_path, exc)
        return {}
    return data.get("jobPostingInfo") or {}


def _normalize(
    company: Company,
    host: str,
    site: str,
    item: dict[str, Any],
    detail: dict[str, Any],
) -> JobPosting:
    external_path = str(item.get("externalPath") or detail.get("externalPath") or "")
    bullet_fields = item.get("bulletFields") or []
    external_id = str(detail.get("id") or (bullet_fields[0] if bullet_fields else external_path))
    description_html = str(detail.get("jobDescription") or "")
    return JobPosting(
        company=company.name,
        external_id=external_id,
        title=str(detail.get("title") or item.get("title") or "").strip(),
        location=str(detail.get("location") or item.get("locationsText") or "Unknown").strip(),
        team=None,
        url=f"https://{host}/{site}{external_path}",
        description=_html_to_text(description_html),
        date_posted=_parse_posted_on(item.get("postedOn") or detail.get("postedOn")),
        ats_type=WorkdayAdapter.ats_type,
    )


def _html_to_text(value: str) -> str:
    if not value:
        return ""
    return BeautifulSoup(value, "html.parser").get_text("\n", strip=True)


def _parse_posted_on(value: object) -> datetime | None:
    if not value:
        return None
    text = str(value).strip().lower()
    now = datetime.now(timezone.utc).replace(microsecond=0)
    if "today" in text:
        return now
    if "yesterday" in text:
        return now - timedelta(days=1)
    parts = text.replace("posted", "").strip().split()
    if len(parts) >= 2 and parts[0].isdigit():
        amount = int(parts[0])
        unit = parts[1]
        if unit.startswith("day"):
            return now - timedelta(days=amount)
        if unit.startswith("week"):
            return now - timedelta(weeks=amount)
    return None
