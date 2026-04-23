from __future__ import annotations

import re

from bs4 import BeautifulSoup

from job_monitor.adapters.base import BaseAdapter, require_slug
from job_monitor.models import Company, JobPosting


class TeamtailorAdapter(BaseAdapter):
    ats_type = "teamtailor"

    def fetch_jobs(self, company: Company) -> list[JobPosting]:
        slug = require_slug(company)
        url = f"https://{slug}.teamtailor.com/jobs"
        response = self.client.get(url)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        jobs: list[JobPosting] = []
        for link in soup.select("a[href*='/jobs/']"):
            title = link.get_text(" ", strip=True)
            href = link.get("href")
            if not title or not href:
                continue
            job_url = href if str(href).startswith("http") else f"https://{slug}.teamtailor.com{href}"
            if not re.search(r"/jobs/\d+", job_url):
                continue
            jobs.append(
                JobPosting(
                    company=company.name,
                    external_id=job_url,
                    title=title,
                    location="Unknown",
                    team=None,
                    url=job_url,
                    description=None,
                    date_posted=None,
                    ats_type=self.ats_type,
                )
            )
        return _dedupe(jobs)


def _dedupe(jobs: list[JobPosting]) -> list[JobPosting]:
    seen: set[str] = set()
    unique: list[JobPosting] = []
    for job in jobs:
        if job.url in seen:
            continue
        seen.add(job.url)
        unique.append(job)
    return unique
