from __future__ import annotations

from bs4 import BeautifulSoup

from job_monitor.adapters.base import BaseAdapter, require_slug
from job_monitor.models import Company, JobPosting


class JobviteAdapter(BaseAdapter):
    ats_type = "jobvite"

    def fetch_jobs(self, company: Company) -> list[JobPosting]:
        """Fetch public Jobvite pages with HTML fallback.

        Use `slug` as the Jobvite company slug from URLs like:
        https://jobs.jobvite.com/{slug}

        TODO: Add Jobvite JSON endpoint variants for tenants that expose them.
        """
        slug = require_slug(company)
        base_url = f"https://jobs.jobvite.com/{slug}"
        response = self.client.get(base_url)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        jobs: list[JobPosting] = []
        for link in soup.select("a[href*='/job/'], a[href*='/jobs/']"):
            title = link.get_text(" ", strip=True)
            href = link.get("href")
            if not title or not href:
                continue
            url = href if str(href).startswith("http") else f"https://jobs.jobvite.com{href}"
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
