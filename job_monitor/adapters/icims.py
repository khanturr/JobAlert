from __future__ import annotations

from bs4 import BeautifulSoup

from job_monitor.adapters.base import BaseAdapter, require_slug, text_or_empty
from job_monitor.models import Company, JobPosting


class ICIMSAdapter(BaseAdapter):
    ats_type = "icims"

    def fetch_jobs(self, company: Company) -> list[JobPosting]:
        """Fetch public iCIMS search pages.

        iCIMS tenants vary a lot. Use `slug` as the tenant host prefix, for example
        `company` for `https://company.icims.com/jobs/search`.

        TODO: Add tenant-specific JSON endpoint support where available.
        """
        tenant = require_slug(company)
        base_url = f"https://{tenant}.icims.com/jobs/search"
        response = self.client.get(base_url, params={"ss": "1"})
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        jobs: list[JobPosting] = []
        for link in soup.select("a[href*='/jobs/']"):
            title = link.get_text(" ", strip=True)
            href = link.get("href")
            if not title or not href or "/jobs/search" in href:
                continue
            url = href if str(href).startswith("http") else f"https://{tenant}.icims.com{href}"
            jobs.append(
                JobPosting(
                    company=company.name,
                    external_id=url,
                    title=title,
                    location="Unknown",
                    team=None,
                    url=url,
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
