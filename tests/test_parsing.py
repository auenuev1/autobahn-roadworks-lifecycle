from datetime import date, datetime

from roadworks_lifecycle.config import LOCAL_TZ
from roadworks_lifecycle.parsing import ParsedDescription, parse_description

LONG_TERM = "\n".join(
    [
        "Zeitraum dieser Bauphase:",
        "Beginn: 08.09.26 um 00:00 Uhr",
        "Ende: 19.12.26 um 00:00 Uhr",
        "(Ende der Gesamtmaßnahme: 19.12.26)",
        "",
        "Länge: konnte nicht ermittelt werden | Maximale Durchfahrtsbreite: 3.75 m",
    ]
)
SHORT_TERM = "\n".join(
    [
        "Die Baustelle ist zu folgenden Zeiträumen gültig:",
        "02.12.26 von 08:00 bis 15:00 Uhr",
        "",
        "Länge: 1.21 km | Max. 80 km/h | Maximale Durchfahrtsbreite: 3.75 m",
    ]
)


def test_long_term_description():
    parsed = parse_description(LONG_TERM)
    assert parsed.phase_start == datetime(2026, 9, 8, 0, 0, tzinfo=LOCAL_TZ)
    assert parsed.phase_end == datetime(2026, 12, 19, 0, 0, tzinfo=LOCAL_TZ)
    assert parsed.project_end == date(2026, 12, 19)
    assert parsed.length_km is None  # "konnte nicht ermittelt werden"
    assert parsed.max_width_m == 3.75


def test_short_term_description():
    parsed = parse_description(SHORT_TERM)
    assert parsed.phase_start is None and parsed.phase_end is None
    assert parsed.length_km == 1.21
    assert parsed.max_speed_kmh == 80


def test_empty_description():
    assert parse_description(None) == ParsedDescription()
