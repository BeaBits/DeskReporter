"""Search and date filters shared by the Log Viewer and Statistics.

Filtering happens in memory on records that are already loaded. The data
file is never touched.
"""

from datetime import date, datetime, timedelta

from deskreporter.records import Record, format_timestamp

ALL_TIME = "All time"
TODAY = "Today"
LAST_7_DAYS = "Last 7 days"
LAST_30_DAYS = "Last 30 days"
CUSTOM = "Custom period"
PERIODS = [ALL_TIME, TODAY, LAST_7_DAYS, LAST_30_DAYS, CUSTOM]

DATE_FORMAT_HINT = "Use YYYY-MM-DD, for example 2026-12-21."


class FilterError(ValueError):
    """An invalid custom period. The message is shown to the user."""

    def __init__(self, message: str, field: str = ""):
        super().__init__(message)
        self.field = field  # "from" or "to", to mark the field


def date_range(period: str, today: date, start_text: str = "", end_text: str = "") -> tuple[date | None, date | None]:
    """Return the first and last day included, or None for no limit."""
    if period == TODAY:
        return today, today
    if period == LAST_7_DAYS:
        return today - timedelta(days=6), today
    if period == LAST_30_DAYS:
        return today - timedelta(days=29), today
    if period == CUSTOM:
        start = _parse_date(start_text, "From")
        end = _parse_date(end_text, "To")
        if start and end and start > end:
            raise FilterError("From is after To. Choose an earlier From date.", "from")
        return start, end
    return None, None


def _parse_date(text: str, name: str) -> date | None:
    text = text.strip()
    if not text:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise FilterError(f"Invalid date in {name}. {DATE_FORMAT_HINT}", name.lower()) from None


def in_range(record: Record, start: date | None, end: date | None) -> bool:
    if start is None and end is None:
        return True
    if record.timestamp is None:
        return False  # cannot be placed in a period
    day = record.timestamp.date()
    return (start is None or day >= start) and (end is None or day <= end)


def matches(record: Record, text: str, extra: tuple[str, ...] = ()) -> bool:
    """Case-insensitive search in all visible columns, including date and time."""
    needle = text.strip().casefold()
    if not needle:
        return True
    haystack = [format_timestamp(record.timestamp), *record.values.values(), *extra]
    return any(needle in value.casefold() for value in haystack)


def apply(records: list[Record], text: str = "", start: date | None = None, end: date | None = None,
          extra=lambda record: ()) -> list[Record]:
    """Records that match the search text and the period, in the same order."""
    return [r for r in records if in_range(r, start, end) and matches(r, text, extra(r))]
