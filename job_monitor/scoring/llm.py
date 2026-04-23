from __future__ import annotations

import json
import logging

from openai import OpenAI, OpenAIError

from job_monitor.config import Settings
from job_monitor.models import JobPosting, LLMScore

logger = logging.getLogger(__name__)


class LLMScorer:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = OpenAI(api_key=settings.openai_api_key) if settings.openai_api_key else None

    def score(self, job: JobPosting) -> LLMScore:
        if not self.settings.llm_enabled:
            return LLMScore(True, self.settings.llm_score_threshold, "unknown", "LLM disabled")
        if self.client is None:
            return LLMScore(False, 0, "unknown", "OPENAI_API_KEY is not configured")

        prompt = {
            "title": job.title,
            "company": job.company,
            "location": job.location,
            "description": (job.description or "")[: self.settings.max_description_chars],
        }

        try:
            response = self.client.responses.create(
                model=self.settings.openai_model,
                input=[
                    {
                        "role": "system",
                        "content": (
                            "Score job relevance for a new grad / early career candidate seeking "
                            "software, ML, AI, data, or research engineering roles. Exclude senior, "
                            "staff, principal, manager, director, sales, recruiting, and unrelated roles. "
                            "Return only JSON with keys: relevant, score_1_to_5, role_type, reason."
                        ),
                    },
                    {"role": "user", "content": json.dumps(prompt)},
                ],
                text={"format": {"type": "json_object"}},
            )
            raw = response.output_text
        except OpenAIError as exc:
            logger.exception("OpenAI scoring failed for %s at %s", job.title, job.company)
            return LLMScore(False, 0, "unknown", f"OpenAI error: {exc}")
        except Exception as exc:  # Defensive: notification pipeline should keep polling.
            logger.exception("Unexpected LLM scoring failure")
            return LLMScore(False, 0, "unknown", f"Unexpected LLM error: {exc}")

        return parse_llm_score(raw)


def parse_llm_score(raw: str) -> LLMScore:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("Could not parse LLM JSON: %r", raw[:500])
        return LLMScore(False, 0, "unknown", "LLM returned invalid JSON")

    score = _coerce_score(data.get("score_1_to_5"))
    return LLMScore(
        relevant=bool(data.get("relevant")) and score > 0,
        score_1_to_5=score,
        role_type=str(data.get("role_type") or "unknown")[:80],
        reason=str(data.get("reason") or "No reason provided")[:500],
    )


def _coerce_score(value: object) -> int:
    try:
        score = int(value)
    except (TypeError, ValueError):
        return 0
    return max(0, min(5, score))
