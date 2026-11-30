"""Parse structured values out of the German free-text roadwork description."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime

from roadworks_lifecycle.config import LOCAL_TZ

_DATE_TIME = r"(\d{2}\.\d{2}\.\d{2})(?: um (\d{2}:\d{2}) Uhr)?"
_BEGIN = re.compile(rf"Beginn:\s*{_DATE_TIME}")
_END = re.compile(rf"(?<!\w)Ende:\s*{_DATE_TIME}")
_PROJECT_END = re.compile(r"Ende der Gesamtmaßnahme:\s*(\d{2}\.\d{2}\.\d{2})")
_LENGTH = re.compile(r"Länge:\s*([\d.]+)\s*km")
_SPEED = re.compile(r"Max\.\s*(\d+)\s*km/h")
_WIDTH = re.compile(r"Maximale Durchfahrtsbreite:\s*([\d.]+)\s*m")


@dataclass(frozen=True)
class ParsedDescription:
    """Values extracted from a description; None means 'not present or unparsable'."""

    phase_start: datetime | None = None
    phase_end: datetime | None = None
    project_end: date | None = None
    length_km: float | None = None
    max_speed_kmh: int | None = None
    max_width_m: float | None = None


def _local_datetime(day: str, clock: str | None) -> datetime | None:
    try:
        naive = datetime.strptime(f"{day} {clock or '00:00'}", "%d.%m.%y %H:%M")
    except ValueError:
        return None
    return naive.replace(tzinfo=LOCAL_TZ)


def _number(pattern: re.Pattern[str], text: str, cast: type) -> float | int | None:
    match = pattern.search(text)
    if not match:
        return None
    try:
        return cast(match.group(1))
    except ValueError:
        return None


def parse_description(text: str | None) -> ParsedDescription:
    """Extract dates and measurements from a roadwork description text."""
    if not text:
        return ParsedDescription()
    begin, end = _BEGIN.search(text), _END.search(text)
    project_end = _PROJECT_END.search(text)
    project_end_dt = _local_datetime(project_end.group(1), None) if project_end else None
    return ParsedDescription(
        phase_start=_local_datetime(*begin.groups()) if begin else None,
        phase_end=_local_datetime(*end.groups()) if end else None,
        project_end=project_end_dt.date() if project_end_dt else None,
        length_km=_number(_LENGTH, text, float),
        max_speed_kmh=_number(_SPEED, text, int),
        max_width_m=_number(_WIDTH, text, float),
    )
