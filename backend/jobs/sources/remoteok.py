"""Week 2: Remote OK public API (free, no key).

Read their API terms first. They ask you to link back to the original job,
which we do through the job url.
"""
from datetime import datetime, timezone
import requests

from jobs.skills import extract_skills


API_URL = "https://remoteok.com/api"
SOURCE = "remoteok"
HEADERS = {"User-Agent": "JobRadar learning project"}


def fetch_raw() -> list[dict]:
    """GET API_URL with HEADERS and timeout=10. Return the list of jobs.

    Careful: the FIRST item of the list is a legal notice, not a job. Skip it.
    """
    resp = requests.get(API_URL, headers=HEADERS, timeout=10)
    resp.raise_for_status()
    data = resp.json()

    # Element 0 is Remote OK's legal notice dict; actual jobs start at index 1
    return data[1:] if isinstance(data, list) else []


def normalize(raw: dict) -> dict:
    """Map: position -> title, company, location, url, tags -> skills,
    date (ISO string) -> posted_at. source = SOURCE.
    """
    tags = raw.get("tags") or []
    text = f"{raw.get('position', '')} {' '.join(tags)} {raw.get('description', '')}"

    # Parse ISO string (e.g., "2026-12-12T08:00:00+00:00" or "...Z") into UTC-aware datetime
    raw_date = raw.get("date")
    if raw_date:
        posted_at = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
        if posted_at.tzinfo is None:
            posted_at = posted_at.replace(tzinfo=timezone.utc)
    else:
        posted_at = None

    return {
        "title": raw["position"],
        "company": raw.get("company", ""),
        "location": raw.get("location") or "Remote",
        "url": raw["url"],
        "skills": extract_skills(text),
        "posted_at": posted_at,
        "source": SOURCE,
    }


def fetch() -> list[dict]:
    """fetch_raw -> normalize each item -> return the list."""
    raw_items = fetch_raw()
    return [normalize(item) for item in raw_items]
