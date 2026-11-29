from datetime import UTC, datetime

from roadworks_lifecycle.config import LOCAL_TZ


def test_utc_to_local_conversion():
    # Convert in local time
    # 20:00 UTC in December is 12:00 in Los Angeles (PST, UTC-8).
    utc_time = datetime(2026, 12, 1, 20, 0, tzinfo=UTC)
    assert utc_time.astimezone(LOCAL_TZ).hour == 12
