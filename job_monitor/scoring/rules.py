from __future__ import annotations

import re

from job_monitor.models import JobPosting, RuleResult


US_LOCATION_TERMS = [
    "united states",
    "usa",
    "u.s.",
    "remote - us",
    "remote us",
    "remote, us",
    "remote (us)",
    "north america",
    "san francisco",
    "new york",
    "seattle",
    "austin",
    "boston",
    "chicago",
    "los angeles",
    "mountain view",
    "palo alto",
    "sunnyvale",
    "santa clara",
    "redwood city",
    "menlo park",
    "san mateo",
]

US_STATE_ABBREVIATIONS = {
    "al", "ak", "az", "ar", "ca", "co", "ct", "dc", "de", "fl", "ga", "hi",
    "ia", "id", "il", "in", "ks", "ky", "la", "ma", "md", "me", "mi", "mn",
    "mo", "ms", "mt", "nc", "nd", "ne", "nh", "nj", "nm", "nv", "ny", "oh",
    "ok", "or", "pa", "ri", "sc", "sd", "tn", "tx", "ut", "va", "vt", "wa",
    "wi", "wv", "wy",
}

NON_US_LOCATION_TERMS = [
    "canada",
    "toronto",
    "vancouver",
    "london",
    "uk",
    "united kingdom",
    "europe",
    "emea",
    "india",
    "bangalore",
    "bengaluru",
    "delhi",
    "mumbai",
    "singapore",
    "australia",
    "sydney",
    "germany",
    "berlin",
    "munich",
    "france",
    "paris",
    "netherlands",
    "amsterdam",
    "japan",
    "tokyo",
    "china",
    "beijing",
    "shanghai",
]


INCLUDE_TERMS = [
    "machine learning",
    "ml",
    "artificial intelligence",
    " ai ",
    "data scientist",
    "data engineer",
    "developer",
    "systems",
    "software engineer",
    "backend engineer",
    "full stack engineer",
    "research engineer",
    "applied scientist",
    "new grad",
    "university grad",
    "early career",
    "backend"
]

EXCLUDE_TERMS = [
    "senior",
    "sr.",
    "staff",
    "principal",
    "director",
    "manager",
    "lead",
    "head of",
    "executive",
    "vp",
    "sr",
    "Sr",
    "legal",
    "finance",
    "marketing",
    "sales",
    "recruiter",
    "phd",
    "recruiting",
    "counsel",
    "lead",
    "founding",
    "manager",
    "president",
    "lab",
    "vp",
    "assistant",
    "talent"
]


EXPERIENCE_PATTERNS = [
    re.compile(
        r"(?P<years>\d+)\s*\+?\s*(?:years?|yrs?)"
        r"(?:\s+of)?\s+(?:professional\s+)?(?:work\s+)?experience",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?P<years>\d+)\s*\+?\s*(?:years?|yrs?)"
        r"\s+(?:in|with|building|developing|working)",
        re.IGNORECASE,
    ),
    re.compile(
        r"minimum\s+of\s+(?P<years>\d+)\s*(?:years?|yrs?)",
        re.IGNORECASE,
    ),
    re.compile(
        r"at\s+least\s+(?P<years>\d+)\s*(?:years?|yrs?)",
        re.IGNORECASE,
    ),
]


def passes_rules(
    job: JobPosting,
    max_required_years_experience: int | None = None,
    us_only_locations: bool = False,
) -> RuleResult:
    haystack = f" {job.title} {job.team or ''} {job.location} {job.description or ''} ".lower()
    title = job.title.lower()

    if us_only_locations and not is_us_location(job.location):
        return RuleResult(False, f"Excluded by location: {job.location}")

    excluded = [term for term in EXCLUDE_TERMS if _contains_term(title, term)]
    if excluded:
        return RuleResult(False, f"Excluded by title seniority/management terms: {', '.join(excluded)}")

    if max_required_years_experience is not None:
        required_years = highest_required_years_experience(haystack)
        if required_years is not None and required_years >= max_required_years_experience:
            return RuleResult(
                False,
                (
                    "Excluded by experience requirement: "
                    f"{required_years}+ years found, max allowed is under "
                    f"{max_required_years_experience} years"
                ),
            )

    included = [term for term in INCLUDE_TERMS if _contains_term(haystack, term)]
    if not included:
        return RuleResult(False, "No include terms matched")

    return RuleResult(True, f"Matched include terms: {', '.join(included[:5])}")


def _contains_term(text: str, term: str) -> bool:
    escaped = re.escape(term.strip())
    if len(term.strip()) <= 3:
        return re.search(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", text) is not None
    return term in text


def highest_required_years_experience(text: str) -> int | None:
    years: list[int] = []
    for pattern in EXPERIENCE_PATTERNS:
        for match in pattern.finditer(text):
            try:
                years.append(int(match.group("years")))
            except (TypeError, ValueError):
                continue
    return max(years) if years else None


def is_us_location(location: str) -> bool:
    if not location or location.strip().lower() in {"unknown", "multiple locations", "various"}:
        return True

    normalized = f" {location.lower().replace(',', ' ')} "
    if any(term in normalized for term in NON_US_LOCATION_TERMS):
        return False
    if any(term in normalized for term in US_LOCATION_TERMS):
        return True
    tokens = set(re.findall(r"[a-z]{2}", normalized))
    return bool(tokens & US_STATE_ABBREVIATIONS)
