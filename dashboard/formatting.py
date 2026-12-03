"""User-facing dates for Garden templates."""
from __future__ import annotations
from datetime import date, datetime, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def friendly_datetime(value: object, empty: str = "Never", zone: tzinfo | str = timezone.utc, *, date_only: bool = False) -> str:
    if value is None or not str(value).strip():
        return empty
    try:
        if isinstance(zone, str):
            zone = ZoneInfo(zone)
        if isinstance(value, datetime):
            parsed = value
        elif isinstance(value, date):
            return f"{value:%B} {value.day}, {value.year}"
        else:
            text = str(value).strip()
            if len(text) == 10 and text[4:5] == "-" and text[7:8] == "-":
                return friendly_datetime(date.fromisoformat(text))
            try:
                parsed = datetime.fromtimestamp(float(text), timezone.utc)
            except ValueError:
                parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        local = parsed.astimezone(zone)
        if date_only:
            return f"{local:%b} {local.day}, {local.year}"
        clock = local.strftime("%I:%M %p %Z").lstrip("0")
        return f"{local:%B} {local.day}, {local.year} at {clock}"
    except (ValueError, OSError, OverflowError, ZoneInfoNotFoundError):
        return "Unavailable"
