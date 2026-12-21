![DeskReporter](docs/banner.png)

# DeskReporter

**Event reporting, logging & statistics.**

DeskReporter is a small Windows app for a simple event log kept in an Excel
file. Register an event with a few clicks, read the log without being able to
change it, report errors in entries, and see statistics.

![DeskReporter demo: registering an event, the Log Viewer, reporting an error and statistics](docs/demo.gif)

## Download

**[Download DeskReporter for Windows](../../releases/latest)** and choose
`DeskReporter.exe` under *Assets*.

No installation, no Python and no other software is needed. Save
`DeskReporter.exe` anywhere, for example on the desktop, and double-click it.

---

## For users

### Getting started

1. Double-click `DeskReporter.exe`.
2. Windows may show *Windows protected your PC* the first time, because the
   app is not code-signed. Click **More info** and then **Run anyway**.
3. The first time you send a report, DeskReporter asks where to save the
   Excel file. Choose an existing file or a new name. DeskReporter remembers
   the choice.

The app has three tabs:

- **Reporter**: choose one button in each group and click **Send report**
  (or press Enter). The entry is saved as a row in the Excel file with a
  clear timestamp. Each button has a letter shortcut, and Esc clears the
  selection.
- **Log Viewer**: the log, newest first. The latest entry is marked light
  blue. Search in all columns, filter by period, and select a row and click
  **Report an error** to report a mistake. The log itself is never changed:
  error reports are saved in a separate file, `<name>-errors.xlsx`.
- **Statistics**: registered events, reported errors and waiting reports for
  a period, and a bar chart grouped by any column.

| Reporter | Log Viewer |
| --- | --- |
| ![Reporter](docs/screenshots/reporter.png) | ![Log Viewer](docs/screenshots/log-viewer.png) |
| **Report an error** | **Statistics** |
| ![Report an error](docs/screenshots/report-an-error.png) | ![Statistics](docs/screenshots/statistics.png) |

### Good to know

- **The Excel file is open?** If the file is open in Excel or LibreOffice,
  the report is kept in a small waiting file and written automatically with
  the next report or the next time DeskReporter starts. Each entry has a
  unique ID, so a waiting entry is not written twice.
- **Read-only** means that the Log Viewer and Statistics never change the
  file. It is how the app behaves, not a file permission: people who correct
  entries can still edit the Excel file directly, and access to the file is
  controlled by the folder's permissions.
- One person writes to the file at a time. Writing to the same file from
  several computers or user accounts at once is not supported.
- **A shared computer with several Windows accounts** can use the same
  network file: set the same path in `settings.json` in each account (see
  *Settings* below). Close DeskReporter before switching account, so that
  only one DeskReporter writes to the file at a time.
- Only one DeskReporter can run at a time per user.
- No personal data is collected automatically.

### Settings

DeskReporter keeps its settings in `%APPDATA%\DeskReporter`. To open the
folder, press Windows + R, type `%APPDATA%\DeskReporter` and press Enter.

| File | What it is |
| --- | --- |
| `config.toml` | Your own buttons and groups (see below). Optional. |
| `settings.json` | The path to the Excel file, under `data_file`. |
| `deskreporter.log` | Warnings and errors, useful when something goes wrong. |

**Change the Excel file**: edit `data_file` in `settings.json`, or delete
`settings.json` and DeskReporter asks again with the next report.

**Change the buttons**: without a `config.toml`, DeskReporter uses a
built-in example, a small IT support log. To make your own, download
`config.example.toml` from the [release](../../releases/latest), save it as
`%APPDATA%\DeskReporter\config.toml`, edit it in Notepad and restart
DeskReporter.

A group is a row of buttons where exactly one must be selected. Each button
can set one or more columns and a light background colour: `blue`, `amber`,
`green`, `violet`, `teal`, `rose` or `slate` (grey, the default).

```toml
[reporter]
columns = 3

[[reporter.groups]]
name = "Issue"
options = [
    { label = "Password", color = "blue", values = { Category = "Account", Issue = "Password" } },
    { label = "Printer", color = "green", values = { Category = "Hardware", Issue = "Printer" } },
]

[[reporter.groups]]
name = "Location"
options = [{ label = "Floor 1" }, { label = "Floor 2" }, { label = "Remote" }]

[viewer]
refresh_seconds = 5
error_types = ["Wrong category", "Wrong location", "Wrong time", "Duplicate entry", "Other"]
```

### File formats

- **Data file**: row 1 holds the column names: `Timestamp`, the configured
  columns and `Entry ID`. Timestamps are real Excel date values.
- **Error reports** (`<name>-errors.xlsx`, next to the data file):
  `Timestamp` (when the error was reported), `Entry time`, `Error type`,
  `Comment`, `Log entry ID` (the entry it is about) and `Entry ID`.
- Entries waiting to be written are kept in `<name>.xlsx.pending.jsonl`.

The files work in Excel and in LibreOffice Calc. If LibreOffice crashed and
left its lock file (`.~lock.<name>#`) behind, delete that file.

---

## For developers

DeskReporter is written in Python 3.11+ with tkinter/ttk. The only
dependency is [openpyxl](https://pypi.org/project/openpyxl/). It also runs
on Linux from source (tested) and should run on macOS (not tested), where
the settings folder is `~/.config/deskreporter`.

### Run from source

```bash
python -m pip install -e ".[dev]"
deskreporter            # or: python -m deskreporter
python -m pytest
```

### Fixed data file

To give every user of a build the same Excel file, set `DATA_FILE` at the
top of [`src/deskreporter/settings.py`](src/deskreporter/settings.py) before
building. When it is set, users are never asked for the file.

```python
DATA_FILE = r"C:\Users\Public\Documents\DeskReporter\report.xlsx"
```

### Build the Windows app

`DeskReporter.exe` is built with [PyInstaller](https://pyinstaller.org) as a
single file without a console window. It contains Python, openpyxl, the
icons and the example configuration. Build on Windows:

```bash
python -m pip install . pyinstaller
pyinstaller packaging/DeskReporter.spec
```

The result is `dist/DeskReporter.exe`.

The GitHub Actions workflow
[`.github/workflows/windows.yml`](.github/workflows/windows.yml) does this on
every pull request: it runs the tests, builds the exe, and starts it on a
Windows machine where Python has been removed, to check that the window
opens without errors.

### Download a test build

Every push to `main` and every pull request builds `DeskReporter.exe`. To
test it without a release: open the run under **Actions → Windows build**,
download **DeskReporter-windows** under *Artifacts* (a zip with
`DeskReporter.exe` and `config.example.toml`), unzip it and start the exe.

### Make a release

1. Update the version in `pyproject.toml` and `packaging/version_info.txt`.
2. Push a tag, for example `git tag v1.0.0 && git push origin v1.0.0`.
3. The workflow builds and checks the exe and creates a **draft** release
   with `DeskReporter.exe` and `config.example.toml`, using
   [`packaging/release-notes.md`](packaging/release-notes.md).
4. Check the draft on the Releases page and click **Publish release**.

### Project structure

```text
src/deskreporter/
├── app.py                 # the window: header, tabs, status bar, data refresh
├── reporter/tab.py        # Reporter tab
├── viewer/tab.py          # Log Viewer tab and the Report an error dialog
├── statistics/tab.py      # Statistics tab
├── records.py             # reads the data file, pending and error reports
├── filters.py             # search and date filters (Log Viewer, Statistics)
├── stats.py               # counts and the bar chart
├── storage.py             # Excel writing, pending entries, file locks
├── config.py              # loads and validates config.toml
├── settings.py            # DATA_FILE, settings folder, logging
├── theme.py               # colours, fonts and ttk styles
├── widgets.py             # period picker, search field
├── icons/                 # app icons, header images
└── default_config.toml    # built-in example
packaging/                 # PyInstaller spec, version info, release notes
tests/
```

## License

[MIT](LICENSE)
