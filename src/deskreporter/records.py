"""The data file as a list of records, for the Log Viewer and Statistics.

Everything here only reads files. Rows in the Excel file, reports still
waiting in the pending file and error reports are combined into one list,
newest first.
"""

from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from pathlib import Path

from deskreporter import storage

# Columns in the error report file, next to Timestamp (when it was reported)
# and Entry ID (the error report's own id).
LOG_ENTRY_ID = "Log entry ID"
ENTRY_TIME = "Entry time"
ERROR_TYPE = "Error type"
COMMENT = "Comment"
ERROR_COLUMNS = [ENTRY_TIME, ERROR_TYPE, COMMENT, LOG_ENTRY_ID]


@dataclass(frozen=True)
class Record:
    key: str  # stable id for selection: the Entry ID, or the row's position
    timestamp: datetime | None
    values: dict[str, str]  # column name -> text, without Timestamp and Entry ID
    entry_id: str = ""
    pending: bool = False
    # False if the entry cannot be told apart from another one: a copied
    # Entry ID, or no Entry ID and the same time as another entry. Such an
    # entry cannot get an error report until the Excel file is corrected.
    identifiable: bool = True


@dataclass
class Dataset:
    columns: list[str] = field(default_factory=list)  # data columns, in file order
    records: list[Record] = field(default_factory=list)  # newest first
    error_keys: set[str] = field(default_factory=set)  # records with an error report

    @property
    def saved(self) -> list[Record]:
        return [r for r in self.records if not r.pending]

    @property
    def pending(self) -> list[Record]:
        return [r for r in self.records if r.pending]


def error_file(data_file: Path) -> Path:
    """Error reports are kept in their own file; the data file is never changed."""
    return data_file.with_name(f"{data_file.stem}-errors.xlsx")


def parse_timestamp(value) -> datetime | None:
    if isinstance(value, datetime):
        return value.replace(microsecond=0)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    if isinstance(value, str) and value.strip():
        try:
            return datetime.fromisoformat(value.strip()).replace(microsecond=0)
        except ValueError:
            return None
    return None


def format_timestamp(value: datetime | None) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S") if value else ""


def load(data_file: Path) -> Dataset:
    """Read the data file, its pending reports and the error reports.

    Raises PermissionError if a file is locked, or another exception if a
    file cannot be read. A missing data file gives an empty table.
    """
    try:
        header, rows = storage.read_table(data_file)
    except FileNotFoundError:
        header, rows = [], []
    pending = storage.pending_not_in_table(header, rows, storage.read_pending(data_file))

    hidden = {storage.TIMESTAMP, storage.ENTRY_ID}
    columns = [name for name in header if name and name not in hidden]
    for entry in pending:
        columns += [key for key in entry if key not in hidden and key not in columns]

    def cell(row, name):
        index = header.index(name) if name in header else -1
        return row[index] if 0 <= index < len(row) else None

    ordered: list[tuple[datetime | None, int, Record]] = []
    for position, row in enumerate(rows):
        entry_id = storage.display_value(cell(row, storage.ENTRY_ID))
        timestamp = parse_timestamp(cell(row, storage.TIMESTAMP))
        values = {name: storage.display_value(cell(row, name)) for name in columns}
        record = Record(entry_id or f"row-{position}", timestamp, values, entry_id)
        ordered.append((timestamp, position, record))
    for position, entry in enumerate(pending, start=len(rows)):
        timestamp = parse_timestamp(entry.get(storage.TIMESTAMP))
        values = {name: str(entry.get(name, "")) for name in columns}
        record = Record(entry[storage.ENTRY_ID], timestamp, values, entry[storage.ENTRY_ID], pending=True)
        ordered.append((timestamp, position, record))
    # Newest first; rows without a readable timestamp go last. Equal times
    # keep the file order, so the last written row comes first.
    ordered.sort(key=lambda item: (item[0] is not None, item[0] or datetime.min, item[1]), reverse=True)
    records = _mark_identifiable(_unique_keys([record for _, _, record in ordered]))

    return Dataset(columns, records, _error_keys(data_file, records))


def _unique_keys(items: list[Record]) -> list[Record]:
    """Make keys unique, e.g. if a row was copied in Excel together with its Entry ID."""
    seen: set[str] = set()
    result = []
    for record in items:
        key, n = record.key, 1
        while key in seen:
            n += 1
            key = f"{record.key}-{n}"
        seen.add(key)
        result.append(record if key == record.key else replace(record, key=key))
    return result


def _mark_identifiable(items: list[Record]) -> list[Record]:
    ids = Counter(r.entry_id for r in items if r.entry_id)
    times = Counter(format_timestamp(r.timestamp) for r in items if not r.entry_id)
    result = []
    for r in items:
        if r.entry_id:
            ok = ids[r.entry_id] == 1
        else:
            ok = r.timestamp is not None and times[format_timestamp(r.timestamp)] == 1
        result.append(r if ok else replace(r, identifiable=False))
    return result


def _error_keys(data_file: Path, records: list[Record]) -> set[str]:
    """Keys of the entries that have an error report. Only unambiguous
    matches count: by Entry ID, or by time for entries without one."""
    reports = read_error_reports(data_file)
    by_id = {r.entry_id: r.key for r in records if r.entry_id and r.identifiable}
    by_time = {format_timestamp(r.timestamp): r.key for r in records if not r.entry_id and r.identifiable}
    keys = set()
    for report in reports:
        entry_id = report.get(LOG_ENTRY_ID, "")
        key = by_id.get(entry_id) if entry_id else by_time.get(report.get(ENTRY_TIME, ""))
        if key:
            keys.add(key)
    return keys


def read_error_reports(data_file: Path) -> list[dict[str, str]]:
    """All error reports for the data file, saved or still waiting."""
    path = error_file(data_file)
    try:
        header, rows = storage.read_table(path)
    except FileNotFoundError:
        header, rows = [], []
    reports = [{name: storage.display_value(row[i] if i < len(row) else None) for i, name in enumerate(header)}
               for row in rows]
    reports += storage.pending_not_in_table(header, rows, storage.read_pending(path))
    return reports


def save_error_report(data_file: Path, record: Record, error_type: str, comment: str) -> storage.SaveResult:
    """Store an error report about a record in the separate error file.

    Uses the same safe saving as reports: if the error file is locked, the
    error report waits and is written later. Raises OSError if it could not
    be stored at all, or ValueError if the entry is ambiguous.
    """
    if not record.identifiable:
        raise ValueError("This entry cannot be told apart from another one. Correct the Excel file first.")
    entry = storage.new_entry({
        ENTRY_TIME: format_timestamp(record.timestamp),
        ERROR_TYPE: error_type,
        COMMENT: comment.strip(),
        LOG_ENTRY_ID: record.entry_id,
    })
    return storage.save_entry(error_file(data_file), entry, ERROR_COLUMNS)


def flush_error_reports(data_file: Path) -> storage.SaveResult:
    return storage.flush_pending(error_file(data_file), ERROR_COLUMNS)
