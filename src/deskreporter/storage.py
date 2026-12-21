"""Reading and writing the Excel data file.

Every new entry is first appended to a small pending file next to the data
file, and only then written to the Excel file. If the Excel file cannot be
written (typically because it is open in Excel), the entry stays in the
pending file and is written the next time a save succeeds. Each entry has a
unique Entry ID, so an entry is never written twice, even if clearing the
pending file fails.
"""

import json
import logging
import os
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook

log = logging.getLogger(__name__)

TIMESTAMP = "Timestamp"
ENTRY_ID = "Entry ID"
EXCEL_DATE_FORMAT = "yyyy-mm-dd hh:mm:ss"


@dataclass(frozen=True)
class SaveResult:
    saved: bool  # True if all entries are in the Excel file
    pending: int  # entries still waiting in the pending file
    error: str = ""


def pending_file(data_file: Path) -> Path:
    return data_file.with_name(data_file.name + ".pending.jsonl")


def office_lock_file(data_file: Path) -> Path | None:
    """Return LibreOffice's lock file if the data file is open in LibreOffice.

    Excel locks the file itself, so writing fails with PermissionError.
    LibreOffice only creates a ".~lock.<name>#" file next to it and does not
    stop other programs from replacing the file. Writing then would make the
    user's next save in LibreOffice either fail or overwrite the new rows, so
    the file is treated as locked while this lock file exists.
    """
    lock = data_file.with_name(f".~lock.{data_file.name}#")
    return lock if lock.exists() else None


def new_entry(values: dict[str, str], now: datetime | None = None) -> dict[str, str]:
    """Create an entry with a timestamp and a unique id."""
    now = (now or datetime.now()).replace(microsecond=0)
    return {TIMESTAMP: now.isoformat(sep=" "), **values, ENTRY_ID: uuid.uuid4().hex}


# ---------------------------------------------------------------------------
# Pending file
# ---------------------------------------------------------------------------

def append_pending(data_file: Path, entry: dict[str, str]) -> None:
    """Append one entry to the pending file. Raises OSError if that fails.

    If the file ends with an incomplete line (for example after a crash), a
    line break is added first, so the new entry never merges with it.
    """
    data_file.parent.mkdir(parents=True, exist_ok=True)
    path = pending_file(data_file)
    with open(path, "a+b") as fh:
        fh.seek(0, os.SEEK_END)
        prefix = b""
        if fh.tell() > 0:
            fh.seek(-1, os.SEEK_END)
            if fh.read(1) != b"\n":
                prefix = b"\n"
        fh.seek(0, os.SEEK_END)
        fh.write(prefix + (json.dumps(entry, ensure_ascii=False) + "\n").encode("utf-8"))
        fh.flush()
        os.fsync(fh.fileno())


def read_pending(data_file: Path) -> list[dict[str, str]]:
    """Return the entries waiting to be written to the Excel file."""
    try:
        lines = pending_file(data_file).read_bytes().splitlines()
    except FileNotFoundError:
        return []
    entries = []
    for line in lines:
        entry = _parse_line(line)
        if entry is not None:
            entries.append(entry)
    return entries


def _parse_line(line: bytes) -> dict[str, str] | None:
    """Parse one raw line. Lines are handled as bytes, so a line with broken
    UTF-8 (for example cut off by a crash) only affects that line."""
    if not line.strip():
        return None
    try:
        entry = json.loads(line)  # bytes; invalid UTF-8 raises ValueError
    except ValueError:
        log.warning("Skipping unreadable line in pending file: %r", line[:80])
        return None
    return entry if isinstance(entry, dict) and entry.get(ENTRY_ID) else None


def _remove_pending(data_file: Path, written_ids: set[str]) -> None:
    """Remove written entries from the pending file and keep everything else."""
    path = pending_file(data_file)
    try:
        lines = path.read_bytes().splitlines()
    except FileNotFoundError:
        return
    keep = []
    for line in lines:
        entry = _parse_line(line)
        if entry is not None and entry[ENTRY_ID] in written_ids:
            continue
        if line.strip():
            keep.append(line)  # includes unreadable lines, which are never deleted
    if keep:
        _atomic_write_bytes(path, b"\n".join(keep) + b"\n")
    else:
        path.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Excel file
# ---------------------------------------------------------------------------

def save_entry(data_file: Path, entry: dict[str, str], columns: list[str]) -> SaveResult:
    """Store an entry safely, then try to write all pending entries to Excel.

    Raises OSError if the entry could not be stored at all.
    """
    append_pending(data_file, entry)
    if entry[ENTRY_ID] not in {e[ENTRY_ID] for e in read_pending(data_file)}:
        raise OSError("The report could not be stored in the pending file.")
    return flush_pending(data_file, columns)


def flush_pending(data_file: Path, columns: list[str]) -> SaveResult:
    """Write pending entries to the Excel file, if there are any."""
    entries = read_pending(data_file)
    if not entries:
        return SaveResult(saved=True, pending=0)
    lock = office_lock_file(data_file)
    if lock is not None:
        log.info("Data file is open in LibreOffice (%s)", lock)
        return SaveResult(False, len(entries),
                          f"The data file is open in LibreOffice. If it is not open, delete {lock.name}.")
    try:
        _write_entries(data_file, entries, columns)
    except PermissionError:
        log.info("Data file is locked: %s", data_file)
        return SaveResult(False, len(entries), "The data file is locked, probably open in Excel.")
    except Exception as exc:  # keep the entries pending whatever went wrong
        log.exception("Could not write %s", data_file)
        return SaveResult(False, len(entries), f"Could not write the data file: {exc}")

    try:
        _remove_pending(data_file, {entry[ENTRY_ID] for entry in entries})
    except OSError:
        # Harmless: the entries are already in Excel and will be skipped next time.
        log.exception("Could not clear the pending file for %s", data_file)
    return SaveResult(saved=True, pending=len(read_pending(data_file)))


def _write_entries(data_file: Path, entries: list[dict[str, str]], columns: list[str]) -> None:
    if data_file.exists():
        workbook = load_workbook(data_file)
        sheet = workbook.active
        header = [cell.value for cell in sheet[1]]
        if all(value is None for value in header):
            header = []
    else:
        data_file.parent.mkdir(parents=True, exist_ok=True)
        workbook = Workbook()
        sheet = workbook.active
        header = []

    wanted = [TIMESTAMP, *columns, ENTRY_ID]
    for entry in entries:
        wanted += [key for key in entry if key not in wanted]
    for name in wanted:
        if name not in header:
            header.append(name)
            sheet.cell(row=1, column=len(header), value=name)

    id_col = header.index(ENTRY_ID) + 1
    existing_ids = {
        str(value)
        for (value,) in sheet.iter_rows(min_row=2, min_col=id_col, max_col=id_col, values_only=True)
        if value
    }

    ts_col = header.index(TIMESTAMP) + 1
    for entry in entries:
        if entry[ENTRY_ID] in existing_ids:
            continue
        row = [None] * len(header)
        for key, value in entry.items():
            row[header.index(key)] = _to_timestamp(value) if key == TIMESTAMP else value
        sheet.append(row)
        for cell in sheet[sheet.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = "s"  # literal text, never a formula (e.g. a comment "=2+2")
        sheet.cell(row=sheet.max_row, column=ts_col).number_format = EXCEL_DATE_FORMAT
        existing_ids.add(entry[ENTRY_ID])

    _fit_columns(sheet, header)
    _atomic_save(workbook, data_file)


def _to_timestamp(value: str):
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return value


def _fit_columns(sheet, header: list) -> None:
    """Widen columns to fit their content (columns are never narrowed)."""
    from openpyxl.utils import get_column_letter

    for index in range(1, len(header) + 1):
        letter = get_column_letter(index)
        longest = max(
            (len(display_value(value)) for (value,) in
             sheet.iter_rows(min_col=index, max_col=index, values_only=True) if value is not None),
            default=0,
        )
        current = sheet.column_dimensions[letter].width or 0
        sheet.column_dimensions[letter].width = max(current, min(longest + 2, 60))


def _atomic_save(workbook, data_file: Path) -> None:
    """Save to a temporary file and replace the data file in one step.

    The data file is never left half written. On Windows, replacing a file
    that is open in Excel raises PermissionError.
    """
    tmp = data_file.with_name(f"~{data_file.name}.tmp")
    try:
        workbook.save(tmp)
        os.replace(tmp, data_file)
    finally:
        tmp.unlink(missing_ok=True)


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Reading for display
# ---------------------------------------------------------------------------

def read_table(data_file: Path) -> tuple[list[str], list[list]]:
    """Read the header and rows of the data file without changing it.

    Raises FileNotFoundError, PermissionError (file locked) or another
    exception if the file cannot be read.
    """
    with open(data_file, "rb") as fh:
        workbook = load_workbook(fh, read_only=True, data_only=True)
        try:
            rows = list(workbook.active.iter_rows(values_only=True))
        finally:
            workbook.close()
    if not rows:
        return [], []
    header = ["" if value is None else str(value) for value in rows[0]]
    body = [list(row) for row in rows[1:] if any(value is not None for value in row)]
    return header, body


def pending_not_in_table(header: list[str], rows: list[list], pending: list[dict]) -> list[dict]:
    """Return pending entries whose Entry ID is not already in the table.

    An entry can be in both places if clearing the pending file failed after
    a successful write; it must then be shown only once.
    """
    if ENTRY_ID not in header:
        return pending
    index = header.index(ENTRY_ID)
    written = {str(row[index]) for row in rows if index < len(row) and row[index]}
    return [entry for entry in pending if entry.get(ENTRY_ID) not in written]


def display_value(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return str(value)


