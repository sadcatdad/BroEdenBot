"""Calculate the contribution rubric from cited archived messages."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Optional

from utils.message_context import parse_timestamp


BASELINE = 70
CATEGORIES = (
    ("connection", "Connection and conversation", 10),
    ("inclusion", "Welcoming and inclusion", 7),
    ("support", "Support and helpfulness", 6),
    ("initiative", "Shared experiences and initiative", 4),
    ("conduct", "Constructive conduct", 3),
)
CATEGORY_DESCRIPTIONS = {
    "connection": "Reciprocal conversation and shared interests",
    "inclusion": "Welcoming members and making room for others",
    "support": "Helpful guidance and encouragement",
    "initiative": "Shared activities and constructive suggestions",
    "conduct": "Patience and constructive responses to disagreement",
}
RATING_DESCRIPTIONS = (
    "No clear example observed.",
    "One clear example.",
    "Examples in separate exchanges.",
    "Examples recurring across dates.",
    "Examples sustained across weeks.",
)


@dataclass(frozen=True)
class CategoryResult:
    key: str
    name: str
    maximum: int
    rating: int
    bonus: float
    explanation: str


@dataclass(frozen=True)
class Scorecard:
    score: Optional[int]
    categories: tuple[CategoryResult, ...]
    bonus: float
    ceiling: Optional[int]
    confidence: str
    explanation: str
    exchanges: int


def scorecard_label(scorecard: Scorecard) -> str:
    score = scorecard.score
    if score is None:
        return "Insufficient evidence"
    if score >= 90:
        return "Sustained contribution"
    if score >= 80:
        return "Positive contribution"
    return "Observed participation"


def _sessions(rows: list[dict]) -> dict[str, tuple]:
    """Group the target's messages in each channel using a 30-minute gap."""
    sessions = {}
    previous = {}
    for row in sorted(rows, key=lambda row: parse_timestamp(row["timestamp"])):
        stamp = parse_timestamp(row["timestamp"])
        message_id = str(row["message_id"])
        channel = str(row["channel_id"])
        last, session = previous.get(channel, (None, None))
        if last is None or (stamp - last).total_seconds() > 1800:
            session = (channel, message_id)
        previous[channel] = (stamp, session)
        sessions[message_id] = session
    return sessions


def _supported_rating(rows: list[dict], sessions: dict) -> int:
    stamps = sorted(parse_timestamp(row["timestamp"]) for row in rows)
    if not stamps:
        return 0
    dates = {stamp.date() for stamp in stamps}
    exchanges = len({sessions[str(row["message_id"])] for row in rows})
    if exchanges >= 4 and len(dates) >= 4 and (stamps[-1] - stamps[0]).days >= 21:
        return 4
    if exchanges >= 3 and len(dates) >= 3:
        return 3
    if exchanges >= 2:
        return 2
    return 1


def calculate_scorecard(
    evidence: dict[str, set[str]], rows: list, *, total_matching: int,
    failed_chunks: int = 0,
) -> Scorecard:
    """Award category credit only for cited, interpretable target messages."""
    by_id = {
        str(row["message_id"]): row for row in map(dict, rows)
        if row.get("message_id") and parse_timestamp(row.get("timestamp"))
        and not any(row.get(flag) for flag in ("is_bot", "is_webhook", "is_deleted"))
        and re.sub(r"https?://\S+", "", str(row.get("content") or "")).strip()
    }
    sessions = _sessions(list(by_id.values()))
    exchanges = len(set(sessions.values()))
    categories = []
    positive_ids = set()
    for key, name, maximum in CATEGORIES:
        ids = evidence.get(key, set()) & by_id.keys()
        positive_ids.update(ids)
        rating = _supported_rating([by_id[mid] for mid in ids], sessions)
        categories.append(CategoryResult(
            key, name, maximum, rating, maximum * rating / 4, RATING_DESCRIPTIONS[rating],
        ))
    bonus = sum(category.bonus for category in categories)
    if exchanges < 5:
        return Scorecard(None, tuple(categories), bonus, None, "Low",
                         "A score needs at least five interpretable conversation sessions.", exchanges)
    ceiling = None
    if _supported_rating([by_id[mid] for mid in positive_ids], sessions) < 4:
        ceiling = 89
    score = min(ceiling or 100, math.floor(BASELINE + bonus + 0.5))
    stamps = sorted(parse_timestamp(row["timestamp"]) for row in by_id.values())
    span = (stamps[-1] - stamps[0]).days
    if failed_chunks or span < 7:
        confidence = "Low"
    elif span >= 21 and exchanges >= 10 and len(rows) >= total_matching:
        confidence = "High"
    else:
        confidence = "Medium"
    return Scorecard(score, tuple(categories), bonus, ceiling, confidence,
                     "Coverage includes archived community text from the selected period.", exchanges)
