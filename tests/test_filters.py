from datetime import date, datetime

import pytest

from deskreporter import filters
from deskreporter.records import Record

TODAY = date(2026, 12, 21)


def rec(ts, **values):
    return Record(key=str(ts), timestamp=ts, values=values)


@pytest.mark.parametrize("period, expected", [
    (filters.ALL_TIME, (None, None)),
    (filters.TODAY, (TODAY, TODAY)),
    (filters.LAST_7_DAYS, (date(2026, 12, 15), TODAY)),
    (filters.LAST_30_DAYS, (date(2026, 11, 22), TODAY)),
])
def test_fixed_periods(period, expected):
    assert filters.date_range(period, TODAY) == expected


def test_custom_period_and_open_ends():
    assert filters.date_range(filters.CUSTOM, TODAY, "2026-12-01", "2026-12-10") == (date(2026, 12, 1), date(2026, 12, 10))
    assert filters.date_range(filters.CUSTOM, TODAY, "", "2026-12-10") == (None, date(2026, 12, 10))


@pytest.mark.parametrize("start, end, field", [("2026-12-35", "", "from"), ("", "21/12/2026", "to"),
                                               ("2026-12-10", "2026-12-01", "from")])
def test_invalid_custom_period(start, end, field):
    with pytest.raises(filters.FilterError) as exc:
        filters.date_range(filters.CUSTOM, TODAY, start, end)
    assert exc.value.field == field


def test_search_is_case_insensitive_in_all_columns_and_keeps_order():
    rows = [rec(datetime(2026, 12, 21, 10), Issue="Printer", Location="Floor 2"),
            rec(datetime(2026, 12, 20, 9), Issue="Network", Location="Floor 1"),
            rec(datetime(2026, 12, 19, 8), Issue="printer", Location="Remote")]
    assert filters.apply(rows, "PRINTER") == [rows[0], rows[2]]
    assert filters.apply(rows, "floor") == rows[:2]
    assert filters.apply(rows, "2026-12-20") == [rows[1]]
    assert filters.apply(rows, "error", extra=lambda r: ("Error reported",) if r is rows[2] else ()) == [rows[2]]


def test_date_filter_includes_whole_days_and_skips_rows_without_time():
    rows = [rec(datetime(2026, 12, 21, 23, 59)), rec(datetime(2026, 12, 14, 0, 0)), rec(None)]
    assert filters.apply(rows, start=date(2026, 12, 15), end=TODAY) == [rows[0]]
    assert filters.apply(rows) == rows
