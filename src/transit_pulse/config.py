"""Project-wide configuration constants."""

from pathlib import Path
from zoneinfo import ZoneInfo

AGENCY_NAME = "LA Metro"
# All schedule times are local; we store timestamps in UTC and convert explicitly.
LOCAL_TZ = ZoneInfo("America/Los_Angeles")
DATA_DIR = Path("data")
