from datetime import datetime

import pytest

from deskreporter import records, stats, storage

COLUMNS = ["Category", "Issue", "Location"]


def entry(day, hour, issue, location="Floor 1", category="Hardware"):
    return storage.new_entry({"Category": category, "Issue": issue, "Location": location},
                             now=datetime(2026, 12, day, hour))


def make_file(tmp_path, entries):
    data = tmp_path / "report.xlsx"
    storage._write_entries(data, entries, COLUMNS)
    return data


def test_records_are_newest_first_with_pending_marked(tmp_path):
    data = make_file(tmp_path, [entry(20, 9, "Printer"), entry(21, 8, "Network"), entry(19, 7, "Computer")])
    storage.append_pending(data, entry(21, 10, "Software"))
    loaded = records.load(data)
    assert [r.values["Issue"] for r in loaded.records] == ["Software", "Network", "Printer", "Computer"]
    assert [r.pending for r in loaded.records] == [True, False, False, False]
    assert loaded.columns == COLUMNS


def test_error_report_is_saved_separately_and_data_file_is_untouched(tmp_path):
    data = make_file(tmp_path, [entry(20, 9, "Printer"), entry(21, 8, "Network")])
    before = data.read_bytes()
    record = records.load(data).records[1]

    result = records.save_error_report(data, record, "Wrong location", "Should be Floor 2.")

    assert result.saved
    assert data.read_bytes() == before
    header, rows = storage.read_table(records.error_file(data))
    report = dict(zip(header, rows[0]))
    assert report[records.LOG_ENTRY_ID] == record.entry_id
    assert report[records.ENTRY_TIME] == "2026-12-20 09:00:00"
    assert report[records.ERROR_TYPE] == "Wrong location"
    assert report[records.COMMENT] == "Should be Floor 2."
    assert records.load(data).error_keys == {record.key}


def test_error_report_waits_while_error_file_is_open_in_libreoffice(tmp_path):
    data = make_file(tmp_path, [entry(20, 9, "Printer")])
    lock = tmp_path / ".~lock.report-errors.xlsx#"
    lock.write_text("x")
    record = records.load(data).records[0]
    assert not records.save_error_report(data, record, "Other", "").saved
    assert records.load(data).error_keys == {record.key}  # shown as reported while waiting
    lock.unlink()
    assert records.flush_error_reports(data).saved


def _add_rows(data, *rows):
    from openpyxl import load_workbook

    wb = load_workbook(data)
    for row in rows:
        wb.active.append(row)
    wb.save(data)


def test_row_added_by_hand_without_entry_id_can_be_reported(tmp_path):
    data = make_file(tmp_path, [entry(20, 9, "Printer")])
    _add_rows(data, [datetime(2026, 12, 21, 11), "Hardware", "Computer", "Floor 2", None])
    record = records.load(data).records[0]
    assert record.identifiable and not record.entry_id
    records.save_error_report(data, record, "Wrong time", "")
    assert records.load(data).error_keys == {record.key}


def test_b0602_rows_with_same_time_and_no_id_cannot_be_reported(tmp_path):
    """Review B-06-02: reporting "Manual A" marked "Manual B" instead."""
    data = make_file(tmp_path, [entry(20, 9, "Printer")])
    same = datetime(2026, 12, 21, 11)
    _add_rows(data, [same, "Hardware", "Manual A", "Floor 2", None], [same, "Hardware", "Manual B", "Floor 2", None])
    loaded = records.load(data)
    manual = [r for r in loaded.records if r.values["Issue"].startswith("Manual")]
    assert len({r.key for r in loaded.records}) == 3
    assert not any(r.identifiable for r in manual)
    for record in manual:  # the first and the second row
        with pytest.raises(ValueError):
            records.save_error_report(data, record, "Other", "")
    assert not records.error_file(data).exists()
    # An older error report that only names the time matches neither row.
    storage.save_entry(records.error_file(data), storage.new_entry(
        {records.ENTRY_TIME: "2026-12-21 11:00:00", records.ERROR_TYPE: "Other", records.LOG_ENTRY_ID: ""}),
        records.ERROR_COLUMNS)
    assert records.load(data).error_keys == set()


def test_b0602_copied_entry_id_cannot_be_reported(tmp_path):
    original = entry(20, 9, "Printer")
    data = make_file(tmp_path, [original])
    _add_rows(data, [datetime(2026, 12, 20, 10), "Hardware", "Copy", "Floor 1", original[storage.ENTRY_ID]])
    loaded = records.load(data)
    assert [r.identifiable for r in loaded.records] == [False, False]
    with pytest.raises(ValueError):
        records.save_error_report(data, loaded.records[1], "Duplicate entry", "")


def test_statistics_count_saved_entries_and_errors_once(tmp_path):
    data = make_file(tmp_path, [entry(20, 9, "Printer"), entry(20, 10, "Printer"),
                                entry(21, 8, "Network", category="Network")])
    storage.append_pending(data, entry(21, 12, "Printer"))
    loaded = records.load(data)
    printer = next(r for r in loaded.records if r.values["Issue"] == "Printer" and not r.pending)
    records.save_error_report(data, printer, "Wrong time", "")
    records.save_error_report(data, printer, "Other", "")
    loaded = records.load(data)

    summary = stats.summarize(loaded, loaded.records, "Category")
    assert summary.registered == 3
    assert summary.reported_errors == 1
    assert summary.waiting == 1
    assert summary.counts == [("Hardware", 2), ("Network", 1)]
