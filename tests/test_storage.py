import os
from datetime import datetime

import pytest
from openpyxl import Workbook, load_workbook

from deskreporter import storage

COLUMNS = ["Category", "Issue", "Location"]


def entry(n: int) -> dict:
    return storage.new_entry(
        {"Category": "Hardware", "Issue": f"I{n}", "Location": "Floor 1"},
        now=datetime(2026, 1, 1, 12, 0, n),
    )


def rows(path):
    sheet = load_workbook(path).active
    return [list(r) for r in sheet.iter_rows(values_only=True)]


def test_creates_file_with_header_and_row(tmp_path):
    data = tmp_path / "sub" / "report.xlsx"
    result = storage.save_entry(data, entry(1), COLUMNS)

    assert result.saved and result.pending == 0
    header, first = rows(data)
    assert header == ["Timestamp", "Category", "Issue", "Location", "Entry ID"]
    assert first[0] == datetime(2026, 1, 1, 12, 0, 1)
    assert first[2] == "I1"
    assert not storage.pending_file(data).exists()


def test_appends_to_existing_file(tmp_path):
    data = tmp_path / "report.xlsx"
    storage.save_entry(data, entry(1), COLUMNS)
    storage.save_entry(data, entry(2), COLUMNS)

    assert [r[2] for r in rows(data)[1:]] == ["I1", "I2"]


def test_locked_file_keeps_entries_and_writes_them_later(tmp_path, monkeypatch):
    data = tmp_path / "report.xlsx"
    storage.save_entry(data, entry(1), COLUMNS)

    real_replace = os.replace

    def locked(src, dst):
        raise PermissionError("locked")

    monkeypatch.setattr(storage.os, "replace", locked)
    first = storage.save_entry(data, entry(2), COLUMNS)
    second = storage.save_entry(data, entry(3), COLUMNS)
    assert not first.saved and first.pending == 1
    assert not second.saved and second.pending == 2
    assert len(rows(data)) == 2  # unchanged while locked
    assert not list(tmp_path.glob("~*.tmp"))  # no temporary files left

    monkeypatch.setattr(storage.os, "replace", real_replace)
    result = storage.save_entry(data, entry(4), COLUMNS)
    assert result.saved and result.pending == 0
    assert [r[2] for r in rows(data)[1:]] == ["I1", "I2", "I3", "I4"]


def test_locked_file_when_reading(tmp_path, monkeypatch):
    data = tmp_path / "report.xlsx"
    storage.save_entry(data, entry(1), COLUMNS)

    def locked(*args, **kwargs):
        raise PermissionError("locked")

    monkeypatch.setattr(storage, "load_workbook", locked)
    result = storage.save_entry(data, entry(2), COLUMNS)
    assert not result.saved and result.pending == 1
    with pytest.raises(PermissionError):
        storage.read_table(data)


def test_no_duplicates_if_pending_file_cannot_be_cleared(tmp_path, monkeypatch):
    data = tmp_path / "report.xlsx"

    def fail(*args):
        raise OSError("cannot clear")

    monkeypatch.setattr(storage, "_remove_pending", fail)
    storage.save_entry(data, entry(1), COLUMNS)
    monkeypatch.undo()
    storage.save_entry(data, entry(2), COLUMNS)

    assert [r[2] for r in rows(data)[1:]] == ["I1", "I2"]
    assert not storage.pending_file(data).exists()


def test_unreadable_pending_lines_are_kept(tmp_path):
    data = tmp_path / "report.xlsx"
    storage.pending_file(data).write_text("{broken\n", encoding="utf-8")
    storage.save_entry(data, entry(1), COLUMNS)

    assert storage.pending_file(data).read_text(encoding="utf-8") == "{broken\n"
    assert len(rows(data)) == 2


def test_existing_file_without_entry_id_gets_new_columns(tmp_path):
    data = tmp_path / "old.xlsx"
    wb = Workbook()
    wb.active.append(["Timestamp", "Category"])
    wb.active.append(["2025-01-01 10:00:00", "Old"])
    wb.save(data)

    storage.save_entry(data, entry(1), COLUMNS)
    header, old, new = rows(data)
    assert header == ["Timestamp", "Category", "Issue", "Location", "Entry ID"]
    assert old[:2] == ["2025-01-01 10:00:00", "Old"]
    assert new[1:4] == ["Hardware", "I1", "Floor 1"]


def test_read_table_skips_empty_rows(tmp_path):
    data = tmp_path / "report.xlsx"
    storage.save_entry(data, entry(1), COLUMNS)
    header, body = storage.read_table(data)
    assert header[0] == "Timestamp" and len(body) == 1


# --- Regression tests for the review of PR #1 -----------------------------

def test_b02_incomplete_last_pending_line_does_not_swallow_new_entry(tmp_path):
    data = tmp_path / "report.xlsx"
    storage.pending_file(data).write_text('{"Entry ID": "abc", "Stat', encoding="utf-8")

    result = storage.save_entry(data, entry(1), COLUMNS)

    assert result.saved and result.pending == 0
    assert [r[2] for r in rows(data)[1:]] == ["I1"]
    # the damaged line is kept, on its own line
    assert storage.pending_file(data).read_text(encoding="utf-8") == '{"Entry ID": "abc", "Stat\n'


def test_b02_entries_after_damaged_line_stay_pending_while_locked(tmp_path, monkeypatch):
    data = tmp_path / "report.xlsx"
    storage.pending_file(data).write_text("{broken", encoding="utf-8")

    def locked(src, dst):
        raise PermissionError("locked")

    monkeypatch.setattr(storage.os, "replace", locked)
    result = storage.save_entry(data, entry(1), COLUMNS)

    assert not result.saved and result.pending == 1
    assert [e["Issue"] for e in storage.read_pending(data)] == ["I1"]


def test_i01_entry_in_both_excel_and_pending_is_shown_once(tmp_path, monkeypatch):
    data = tmp_path / "report.xlsx"

    def fail(*args):
        raise OSError("cannot clear")

    monkeypatch.setattr(storage, "_remove_pending", fail)
    storage.save_entry(data, entry(1), COLUMNS)

    header, body = storage.read_table(data)
    pending = storage.read_pending(data)
    assert len(body) == 1 and len(pending) == 1  # same entry in both places
    assert storage.pending_not_in_table(header, body, pending) == []


def test_i01_real_pending_entries_are_still_shown(tmp_path, monkeypatch):
    data = tmp_path / "report.xlsx"
    storage.save_entry(data, entry(1), COLUMNS)
    monkeypatch.setattr(storage.os, "replace", lambda a, b: (_ for _ in ()).throw(PermissionError()))
    storage.save_entry(data, entry(2), COLUMNS)

    header, body = storage.read_table(data)
    shown = storage.pending_not_in_table(header, body, storage.read_pending(data))
    assert [e["Issue"] for e in shown] == ["I2"]


def test_b02_truncated_utf8_line_is_kept_and_new_entry_saved(tmp_path):
    data = tmp_path / "report.xlsx"
    damaged = b'{"Entry ID":"abc","Issue":"\xc3'  # cut in the middle of a UTF-8 character
    storage.pending_file(data).write_bytes(damaged)

    result = storage.save_entry(data, entry(1), COLUMNS)

    assert result.saved and result.pending == 0
    assert [r[2] for r in rows(data)[1:]] == ["I1"]
    assert storage.pending_file(data).read_bytes() == damaged + b"\n"


def test_file_open_in_libreoffice_keeps_entries_pending(tmp_path):
    """LibreOffice does not lock the file itself, only creates .~lock.<name>#."""
    data = tmp_path / "report.xlsx"
    storage.save_entry(data, storage.new_entry({"Issue": "Printer"}), ["Issue"])
    before = data.read_bytes()
    lock = tmp_path / ".~lock.report.xlsx#"
    lock.write_text(",user,host,21.12.2026 11:35,;")

    result = storage.save_entry(data, storage.new_entry({"Issue": "Network"}), ["Issue"])
    assert not result.saved and result.pending == 1
    assert "LibreOffice" in result.error
    assert data.read_bytes() == before

    lock.unlink()
    assert storage.flush_pending(data, ["Issue"]).saved
    assert len(storage.read_table(data)[1]) == 2


def test_i0601_text_starting_with_equals_is_saved_as_text(tmp_path):
    """Review I-06-01: a comment "=2+2" was saved as a formula and read back empty."""
    data = tmp_path / "report.xlsx"
    storage.save_entry(data, storage.new_entry({"Comment": "=2+2", "Issue": "=HYPERLINK(\"x\")"}), ["Comment", "Issue"])
    sheet = load_workbook(data).active
    assert [c.data_type for c in sheet[2][1:3]] == ["s", "s"]
    assert storage.read_table(data)[1][0][1:3] == ["=2+2", "=HYPERLINK(\"x\")"]
    assert isinstance(storage.read_table(data)[1][0][0], datetime)  # timestamps stay dates
