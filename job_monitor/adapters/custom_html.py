from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

from job_monitor.adapters.base import BaseAdapter, text_or_empty
from job_monitor.models import Company, JobPosting

logger = logging.getLogger(__name__)


class CustomHtmlAdapter(BaseAdapter):
    ats_type = "custom_html"

    def fetch_jobs(self, company: Company) -> list[JobPosting]:
        metadata = company.metadata or {}
        html = self._fetch_html(company, metadata)
        soup = BeautifulSoup(html, "html.parser")

        jobs = _jobs_from_json_ld(company, soup)
        if jobs:
            return jobs

        if "job_selector" in metadata:
            return _jobs_from_selectors(company, soup, metadata)

        logger.warning(
            "Custom HTML company %s has no parseable JSON-LD and no job_selector metadata",
            company.name,
        )
        return []

    def _fetch_html(self, company: Company, metadata: dict[str, Any]) -> str:
        if metadata.get("playwright"):
            return _fetch_with_playwright(company.careers_url, metadata)
        response = self.client.get(company.careers_url)
        response.raise_for_status()
        return response.text


def _jobs_from_selectors(
    company: Company,
    soup: BeautifulSoup,
    metadata: dict[str, Any],
) -> list[JobPosting]:
    jobs: list[JobPosting] = []
    job_selector = str(metadata["job_selector"])
    title_selector = str(metadata.get("title_selector") or "")
    location_selector = str(metadata.get("location_selector") or "")
    url_selector = str(metadata.get("url_selector") or "a")
    description_selector = str(metadata.get("description_selector") or "")
    team_selector = str(metadata.get("team_selector") or "")
    date_selector = str(metadata.get("date_selector") or "")

    for node in soup.select(job_selector):
        if not isinstance(node, Tag):
            continue
        title = _select_text(node, title_selector) if title_selector else node.get_text(" ", strip=True)
        url = _select_url(node, url_selector, company.careers_url)
        if not title or not url:
            continue
        location = _select_text(node, location_selector) if location_selector else "Unknown"
        description = _select_text(node, description_selector) if description_selector else None
        team = _select_text(node, team_selector) if team_selector else None
        date_posted = _parse_datetime(_select_text(node, date_selector)) if date_selector else None
        jobs.append(
            JobPosting(
                company=company.name,
                external_id=_stable_external_id(company.name, title, url),
                title=title,
                location=location or "Unknown",
                team=team or None,
                url=url,
                description=description,
                date_posted=date_posted,
                ats_type=CustomHtmlAdapter.ats_type,
            )
        )
    return _dedupe(jobs)


def _jobs_from_json_ld(company: Company, soup: BeautifulSoup) -> list[JobPosting]:
    jobs: list[JobPosting] = []
    for script in soup.select('script[type="application/ld+json"]'):
        raw = script.string or script.get_text()
        if not raw:
            continue
        for item in _iter_json_objects(raw):
            for posting in _iter_job_postings(item):
                job = _job_from_json_ld(company, posting)
                if job:
                    jobs.append(job)
    return _dedupe(jobs)


def _iter_json_objects(raw: str) -> list[Any]:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else [data]


def _iter_job_postings(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, list):
        postings: list[dict[str, Any]] = []
        for item in value:
            postings.extend(_iter_job_postings(item))
        return postings
    if not isinstance(value, dict):
        return []

    type_value = value.get("@type")
    if type_value == "JobPosting" or (isinstance(type_value, list) and "JobPosting" in type_value):
        return [value]

    postings = []
    for key in ("@graph", "itemListElement", "mainEntity"):
        if key in value:
            postings.extend(_iter_job_postings(value[key]))
    return postings


def _job_from_json_ld(company: Company, item: dict[str, Any]) -> JobPosting | None:
    title = text_or_empty(item.get("title"))
    url = text_or_empty(item.get("url") or item.get("sameAs")) or company.careers_url
    if not title:
        return None
    return JobPosting(
        company=company.name,
        external_id=text_or_empty(item.get("identifier")) or _stable_external_id(company.name, title, url),
        title=title,
        location=_json_ld_location(item.get("jobLocation")),
        team=text_or_empty(item.get("occupationalCategory")) or None,
        url=url,
        description=BeautifulSoup(text_or_empty(item.get("description")), "html.parser").get_text("\n", strip=True),
        date_posted=_parse_datetime(item.get("datePosted")),
        ats_type=CustomHtmlAdapter.ats_type,
    )


def _json_ld_location(value: Any) -> str:
    if isinstance(value, list):
        locations = [_json_ld_location(item) for item in value]
        return "; ".join(location for location in locations if location) or "Unknown"
    if not isinstance(value, dict):
        return "Unknown"
    address = value.get("address") or {}
    if isinstance(address, dict):
        parts = [
            text_or_empty(address.get("addressLocality")),
            text_or_empty(address.get("addressRegion")),
            text_or_empty(address.get("addressCountry")),
        ]
        return ", ".join(part for part in parts if part) or "Unknown"
    return text_or_empty(address) or "Unknown"


def _select_text(node: Tag, selector: str) -> str:
    if not selector:
        return ""
    selected = node.select_one(selector)
    return selected.get_text(" ", strip=True) if selected else ""


def _select_url(node: Tag, selector: str, base_url: str) -> str:
    selected = node.select_one(selector) if selector else None
    if not selected:
        return ""
    href = selected.get("href")
    return urljoin(base_url, str(href)) if href else ""


def _stable_external_id(company: str, title: str, url: str) -> str:
    raw = f"{company}|{title}|{url}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _parse_datetime(value: object) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def _dedupe(jobs: list[JobPosting]) -> list[JobPosting]:
    seen: set[str] = set()
    unique: list[JobPosting] = []
    for job in jobs:
        key = job.external_id or job.url
        if key in seen:
            continue
        seen.add(key)
        unique.append(job)
    return unique


def _fetch_with_playwright(url: str, metadata: dict[str, Any]) -> str:
    from playwright.sync_api import sync_playwright

    wait_for_selector = metadata.get("wait_for_selector")
    timeout_ms = int(metadata.get("playwright_timeout_ms", 15000))
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(url, wait_until="networkidle", timeout=timeout_ms)
        if wait_for_selector:
            page.wait_for_selector(str(wait_for_selector), timeout=timeout_ms)
        html = page.content()
        browser.close()
        return html
