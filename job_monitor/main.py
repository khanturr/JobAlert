from __future__ import annotations

import csv
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from job_monitor.adapters.ashby import AshbyAdapter
from job_monitor.adapters.base import AdapterError, BaseAdapter
from job_monitor.adapters.bamboohr import BambooHRAdapter
from job_monitor.adapters.custom_html import CustomHtmlAdapter
from job_monitor.adapters.greenhouse import GreenhouseAdapter
from job_monitor.adapters.icims import ICIMSAdapter
from job_monitor.adapters.jobvite import JobviteAdapter
from job_monitor.adapters.lever import LeverAdapter
from job_monitor.adapters.personio import PersonioAdapter
from job_monitor.adapters.recruitee import RecruiteeAdapter
from job_monitor.adapters.smartrecruiters import SmartRecruitersAdapter
from job_monitor.adapters.teamtailor import TeamtailorAdapter
from job_monitor.adapters.workable import WorkableAdapter
from job_monitor.adapters.workday import WorkdayAdapter
from job_monitor.config import Settings, load_settings
from job_monitor.db import Database
from job_monitor.models import Company, JobPosting
from job_monitor.notify.telegram import TelegramNotifier
from job_monitor.scoring.llm import LLMScorer
from job_monitor.scoring.rules import passes_rules


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)


ADAPTERS: dict[str, type[BaseAdapter]] = {
    "greenhouse": GreenhouseAdapter,
    "lever": LeverAdapter,
    "ashby": AshbyAdapter,
    "workday": WorkdayAdapter,
    "smartrecruiters": SmartRecruitersAdapter,
    "workable": WorkableAdapter,
    "bamboohr": BambooHRAdapter,
    "recruitee": RecruiteeAdapter,
    "personio": PersonioAdapter,
    "teamtailor": TeamtailorAdapter,
    "icims": ICIMSAdapter,
    "jobvite": JobviteAdapter,
    "custom_html": CustomHtmlAdapter,
}


def load_companies(path: Path) -> list[Company]:
    companies: list[Company] = []
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        for row in reader:
            if not _enabled(row.get("enabled")):
                continue
            metadata = _parse_metadata(row.get("metadata"))
            companies.append(
                Company(
                    name=(row.get("name") or "").strip(),
                    ats_type=(row.get("ats_type") or "").strip().lower(),
                    careers_url=(row.get("careers_url") or "").strip(),
                    slug=(row.get("slug") or "").strip() or None,
                    metadata=metadata,
                )
            )
    return [company for company in companies if company.name and company.ats_type]


def run_once(settings: Settings) -> None:
    db = Database(settings.database_path)
    db.init_schema()

    headers = {"User-Agent": settings.user_agent}
    with httpx.Client(timeout=settings.request_timeout_seconds, headers=headers, follow_redirects=True) as client:
        llm = LLMScorer(settings)
        notifier = TelegramNotifier(settings, client)
        companies = load_companies(settings.seed_companies_path)
        logger.info("Loaded %s companies", len(companies))

        for company in companies:
            adapter_cls = ADAPTERS.get(company.ats_type)
            if adapter_cls is None:
                logger.error("No adapter registered for ats_type=%s company=%s", company.ats_type, company.name)
                continue

            adapter = adapter_cls(client)
            try:
                jobs = adapter.fetch_jobs(company)
            except (httpx.HTTPError, AdapterError, ValueError) as exc:
                logger.warning("Failed to fetch jobs for %s: %s", company.name, exc)
                logger.debug("Fetch traceback for %s", company.name, exc_info=True)
                continue

            logger.info("Fetched %s jobs for %s", len(jobs), company.name)
            for job in jobs:
                process_job(db, llm, notifier, job, settings)


def process_job(
    db: Database,
    llm: LLMScorer,
    notifier: TelegramNotifier,
    job: JobPosting,
    settings: Settings,
) -> None:
    stored, is_new = db.upsert_seen_job(job)
    if not is_new:
        return

    if not _posted_recently_enough(job, settings):
        logger.info(
            "Date filtered: %s at %s - posted_at=%s is older than %s hours",
            job.title,
            job.company,
            job.date_posted.isoformat() if job.date_posted else None,
            settings.only_notify_if_posted_within_hours,
        )
        return

    rule_result = passes_rules(
        job,
        settings.max_required_years_experience,
        settings.us_only_locations,
    )
    if not rule_result.candidate:
        logger.info("Rule filtered: %s at %s - %s", job.title, job.company, rule_result.reason)
        return

    score = llm.score(job)
    db.save_llm_score(stored.id, score)
    if score.relevant and score.score_1_to_5 >= settings.llm_score_threshold:
        if notifier.send_job_alert(job, score):
            db.mark_notified(stored.id)
            logger.info("Notified: %s at %s", job.title, job.company)
        return

    logger.info(
        "LLM filtered: %s at %s - score=%s relevant=%s reason=%s",
        job.title,
        job.company,
        score.score_1_to_5,
        score.relevant,
        score.reason,
    )


def main() -> None:
    settings = load_settings()
    run_forever = "--loop" in set(__import__("sys").argv[1:])
    if not run_forever:
        run_once(settings)
        return

    while True:
        run_once(settings)
        logger.info("Sleeping for %s seconds", settings.poll_interval_seconds)
        time.sleep(settings.poll_interval_seconds)


def _parse_metadata(value: str | None) -> dict[str, Any] | None:
    if not value:
        return None
    try:
        data = json.loads(value)
    except json.JSONDecodeError:
        logger.warning("Ignoring invalid metadata JSON: %s", value)
        return None
    return data if isinstance(data, dict) else None


def _enabled(value: str | None) -> bool:
    if value is None or value.strip() == "":
        return True
    return value.strip().lower() in {"1", "true", "yes", "y"}


def _posted_recently_enough(job: JobPosting, settings: Settings) -> bool:
    max_age_hours = settings.only_notify_if_posted_within_hours
    if max_age_hours is None or job.date_posted is None:
        return True

    posted_at = job.date_posted
    if posted_at.tzinfo is None:
        posted_at = posted_at.replace(tzinfo=timezone.utc)

    age_seconds = (datetime.now(timezone.utc) - posted_at).total_seconds()
    return age_seconds <= max_age_hours * 3600


if __name__ == "__main__":
    main()
