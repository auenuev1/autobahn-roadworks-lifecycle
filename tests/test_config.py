from datetime import datetime, timezone

from roadworks_lifecycle.config import LOCAL_TZ


def test_utc_to_local_conversion():
    # 20:00 UTC in December is 21:00 in Germany (CET, UTC+1).
    utc_time = datetime(2026, 12, 1, 20, 0, tzinfo=timezone.utc)
    assert utc_time.astimezone(LOCAL_TZ).hour == 21
