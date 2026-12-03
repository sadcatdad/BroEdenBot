from datetime import date

import pytest

from dashboard.formatting import friendly_datetime


@pytest.mark.parametrize(("value", "expected"), [
    ("2026-07-17T06:38:50.123Z", "July 17, 2026 at 6:38 AM UTC"),
    ("2026-07-17 08:38:50+02:00", "July 17, 2026 at 6:38 AM UTC"),
    (0, "January 1, 1970 at 12:00 AM UTC"),
    (date(2026, 7, 17), "July 17, 2026"),
    (None, "Built-in"),
    ("legacy garbage", "Unavailable"),
    (float("inf"), "Unavailable"),
])
def test_dashboard_dates(value, expected):
    assert friendly_datetime(value, "Built-in") == expected


def test_schedule_uses_named_timezone():
    assert friendly_datetime("2026-07-17T06:38:00Z", zone="America/Chicago").endswith("1:38 AM CDT")
