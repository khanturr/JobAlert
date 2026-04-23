from __future__ import annotations

import hashlib
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from job_monitor.models import JobPosting, LLMScore, StoredJob


SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company TEXT NOT NULL,
    external_id TEXT NOT NULL,
    title TEXT NOT NULL,
    location TEXT NOT NULL,
    team TEXT,
    url TEXT NOT NULL,
    description TEXT,
    date_posted TEXT,
    ats_type TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    notified INTEGER NOT NULL DEFAULT 0,
    relevance_score INTEGER,
    relevance_reason TEXT,
    role_type TEXT,
    llm_relevant INTEGER,
    UNIQUE(company, external_id),
    UNIQUE(content_hash)
);

CREATE INDEX IF NOT EXISTS idx_jobs_notified ON jobs(notified);
CREATE INDEX IF NOT EXISTS idx_jobs_company_external ON jobs(company, external_id);
CREATE INDEX IF NOT EXISTS idx_jobs_seen ON jobs(first_seen_at, last_seen_at);
"""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def content_hash_for(job: JobPosting) -> str:
    stable = "|".join(
        [
            job.company.strip().lower(),
            job.external_id.strip().lower(),
            job.title.strip().lower(),
            job.location.strip().lower(),
            job.url.strip(),
        ]
    )
    return hashlib.sha256(stable.encode("utf-8")).hexdigest()


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    def upsert_seen_job(self, job: JobPosting) -> tuple[StoredJob, bool]:
        now = utc_now_iso()
        job_hash = content_hash_for(job)
        date_posted = job.date_posted.isoformat() if job.date_posted else None
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT * FROM jobs WHERE company = ? AND external_id = ?",
                (job.company, job.external_id),
            ).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE jobs
                    SET title = ?, location = ?, team = ?, url = ?, description = ?,
                        date_posted = ?, ats_type = ?, content_hash = ?, last_seen_at = ?
                    WHERE id = ?
                    """,
                    (
                        job.title,
                        job.location,
                        job.team,
                        job.url,
                        job.description,
                        date_posted,
                        job.ats_type,
                        job_hash,
                        now,
                        existing["id"],
                    ),
                )
                row = conn.execute("SELECT * FROM jobs WHERE id = ?", (existing["id"],)).fetchone()
                return _row_to_stored_job(row), False

            try:
                cursor = conn.execute(
                    """
                    INSERT INTO jobs (
                        company, external_id, title, location, team, url, description,
                        date_posted, ats_type, content_hash, first_seen_at, last_seen_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        job.company,
                        job.external_id,
                        job.title,
                        job.location,
                        job.team,
                        job.url,
                        job.description,
                        date_posted,
                        job.ats_type,
                        job_hash,
                        now,
                        now,
                    ),
                )
            except sqlite3.IntegrityError:
                row = conn.execute("SELECT * FROM jobs WHERE content_hash = ?", (job_hash,)).fetchone()
                conn.execute("UPDATE jobs SET last_seen_at = ? WHERE id = ?", (now, row["id"]))
                updated = conn.execute("SELECT * FROM jobs WHERE id = ?", (row["id"],)).fetchone()
                return _row_to_stored_job(updated), False

            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (cursor.lastrowid,)).fetchone()
            return _row_to_stored_job(row), True

    def save_llm_score(self, job_id: int, score: LLMScore) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE jobs
                SET relevance_score = ?, relevance_reason = ?, role_type = ?, llm_relevant = ?
                WHERE id = ?
                """,
                (
                    score.score_1_to_5,
                    score.reason,
                    score.role_type,
                    int(score.relevant),
                    job_id,
                ),
            )

    def mark_notified(self, job_id: int) -> None:
        with self.connect() as conn:
            conn.execute("UPDATE jobs SET notified = 1 WHERE id = ?", (job_id,))


def _row_to_stored_job(row: sqlite3.Row) -> StoredJob:
    return StoredJob(
        id=row["id"],
        company=row["company"],
        external_id=row["external_id"],
        title=row["title"],
        location=row["location"],
        team=row["team"],
        url=row["url"],
        description=row["description"],
        date_posted=row["date_posted"],
        ats_type=row["ats_type"],
        content_hash=row["content_hash"],
        first_seen_at=row["first_seen_at"],
        last_seen_at=row["last_seen_at"],
        notified=bool(row["notified"]),
    )
