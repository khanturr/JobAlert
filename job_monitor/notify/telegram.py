from __future__ import annotations

import logging

import httpx

from job_monitor.config import Settings
from job_monitor.models import JobPosting, LLMScore

logger = logging.getLogger(__name__)


class TelegramNotifier:
    def __init__(self, settings: Settings, client: httpx.Client) -> None:
        self.settings = settings
        self.client = client

    def send_job_alert(self, job: JobPosting, score: LLMScore) -> bool:
        if not self.settings.notify_enabled:
            logger.info("Notifications disabled. Would notify for %s at %s", job.title, job.company)
            return True
        if not self.settings.telegram_bot_token or not self.settings.telegram_chat_id:
            logger.warning("Telegram is not configured; skipping notification")
            return False

        message = f"New role posted: {job.title} at {job.company}\n{job.url}"
        url = f"https://api.telegram.org/bot{self.settings.telegram_bot_token}/sendMessage"
        response = self.client.post(
            url,
            json={
                "chat_id": self.settings.telegram_chat_id,
                "text": message,
                "disable_web_page_preview": False,
            },
        )
        if response.is_success:
            return True
        logger.error("Telegram notification failed: %s %s", response.status_code, response.text[:500])
        return False
