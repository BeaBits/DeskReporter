"""GUI tests for the DeskReporter window (skipped when there is no display)."""

import json

import pytest

tk = pytest.importorskip("tkinter")

from deskreporter import records, settings, storage  # noqa: E402
from deskreporter.config import load_config  # noqa: E402


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "cfg"))
    return tmp_path


@pytest.fixture
def root():
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available")
    yield window
    window.destroy()


def make_app(root, env):
    from deskreporter.app import DeskReporterApp

    return DeskReporterApp(root, load_config(env / "none.toml"))


def select(app, issue="Printer", location="Floor 1"):
    reporter = app.tabs["Reporter"]
    reporter.selection["Issue"].set(issue)
    reporter.selection["Location"].set(location)
    return reporter


def test_report_is_saved_and_shown_in_log_viewer_and_statistics(env, root):
    data = env / "report.xlsx"
    settings.save_data_file(data)
    app = make_app(root, env)
    select(app).send()

    assert "Report saved" in app.tabs["Reporter"].message.cget("text")
    assert len(storage.read_table(data)[1]) == 1
    app.show("Log Viewer")
    viewer = app.tabs["Log Viewer"]
    assert len(viewer.tree.get_children()) == 1
    first = viewer.tree.get_children()[0]
    assert "latest" in viewer.tree.item(first, "tags")
    app.show("Statistics")
    assert app.tabs["Statistics"].figures["registered"].cget("text") == "1"


def test_b01_reporter_writes_to_file_changed_elsewhere(env, root):
    first, second = env / "first.xlsx", env / "second.xlsx"
    settings.save_data_file(first)
    app = make_app(root, env)
    settings.save_data_file(second)  # e.g. changed by an administrator
    select(app).send()
    assert not first.exists()
    assert len(storage.read_table(second)[1]) == 1
    assert json.loads(settings.settings_file().read_text())["data_file"] == str(second)


def _failing_save(path):
    raise PermissionError("settings folder is read-only")


def test_b01_failed_setting_save_with_no_previous_file(env, root, monkeypatch):
    from deskreporter.reporter import tab

    chosen = env / "new.xlsx"
    monkeypatch.setattr(tab.filedialog, "asksaveasfilename", lambda **kw: str(chosen))
    monkeypatch.setattr(tab.settings, "save_data_file", _failing_save)
    app = make_app(root, env)
    select(app).send()  # must not raise
    assert app.data_file is None
    assert not chosen.exists()
    assert "Could not save the file selection" in app.tabs["Reporter"].message.cget("text")


def test_b01_failed_setting_save_keeps_previous_file(env, root, monkeypatch):
    from deskreporter.reporter import tab

    previous = env / "previous.xlsx"
    settings.save_data_file(previous)
    monkeypatch.setattr(tab.filedialog, "asksaveasfilename", lambda **kw: str(env / "other.xlsx"))
    monkeypatch.setattr(tab.settings, "save_data_file", _failing_save)
    app = make_app(root, env)
    assert app.tabs["Reporter"].choose_file() is False
    assert app.data_file == previous


def test_selected_button_gets_check_mark_and_shortcuts_are_unique(env, root):
    app = make_app(root, env)
    reporter = select(app, "Printer", "Floor 2")
    root.update()
    labels = {label: button for button, label, _, _ in reporter.buttons}
    assert str(labels["Printer"].cget("image"))  # the check mark image
    assert not str(labels["Network"].cget("image"))
    assert len(reporter.shortcuts) == sum(len(g.options) for g in app.config.reporter.groups)
    reporter.clear()
    assert all(not v.get() for v in reporter.selection.values())


def test_search_and_invalid_date_keep_last_valid_result(env, root):
    data = env / "report.xlsx"
    settings.save_data_file(data)
    app = make_app(root, env)
    for issue in ("Printer", "Network", "Printer"):
        select(app, issue).send()
    app.show("Log Viewer")
    viewer = app.tabs["Log Viewer"]
    viewer.search._hide_hint()
    viewer.search.insert(0, "PRINTER")
    viewer.refill()
    assert len(viewer.tree.get_children()) == 2
    assert viewer.count.cget("text") == "2 of 3 entries match"

    viewer.period.period.set("Custom period")
    viewer.period._period_changed()
    viewer.period.end.insert(0, "2026-13-01")
    viewer.refill()
    assert "Invalid date in To" in viewer.count.cget("text")
    assert len(viewer.tree.get_children()) == 2


def test_error_dialog_saves_report_without_changing_data_file(env, root):
    data = env / "report.xlsx"
    settings.save_data_file(data)
    app = make_app(root, env)
    select(app).send()
    before = data.read_bytes()
    app.show("Log Viewer")
    viewer = app.tabs["Log Viewer"]
    viewer.tree.selection_set(viewer.tree.get_children()[0])
    viewer._selection_changed()
    viewer.report_error()
    dialog = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
    dialog.error_type.set("Wrong location")
    dialog.comment.insert("1.0", "Should be Floor 2.")
    dialog.save()

    assert data.read_bytes() == before
    assert len(records.read_error_reports(data)) == 1
    item = viewer.tree.get_children()[0]
    assert viewer.tree.item(item, "values")[-1] == "Error reported"


def test_only_one_deskreporter_can_run(env):
    from deskreporter.single_instance import AlreadyRunning, InstanceLock

    with InstanceLock("deskreporter"):
        with pytest.raises(AlreadyRunning):
            InstanceLock("deskreporter").acquire()


def _report_one(app):
    select(app).send()
    app.reload(force=True)


def test_b0601_switching_to_unreadable_file_hides_old_rows(env, root):
    """Review B-06-01: the old file's rows were shown as just updated."""
    first, broken = env / "first.xlsx", env / "broken.xlsx"
    settings.save_data_file(first)
    app = make_app(root, env)
    _report_one(app)
    assert app.data.records and app.loaded_file == first
    broken.write_bytes(b"not an Excel file")
    settings.save_data_file(broken)
    app.reload()

    assert app.data.records == [] and app.loaded_file is None and app.updated is None
    assert "Could not read the data file" in app.read_error
    app.show("Log Viewer")
    assert app.tabs["Log Viewer"].tree.get_children() == ()
    assert "Could not read" in app.status_right.cget("text")


def test_b0601_unreadable_same_file_keeps_data_with_warning_and_old_time(env, root):
    data = env / "report.xlsx"
    settings.save_data_file(data)
    app = make_app(root, env)
    _report_one(app)
    updated = app.updated
    data.write_bytes(b"damaged")
    app.reload(force=True)
    assert len(app.data.records) == 1 and app.updated == updated
    assert "Showing the last loaded data" in app.read_error
    app.show("Statistics")
    assert "Could not read" in app.status_right.cget("text")


def test_b0601_error_report_is_not_saved_to_another_file(env, root):
    first, second = env / "first.xlsx", env / "second.xlsx"
    settings.save_data_file(first)
    app = make_app(root, env)
    _report_one(app)
    app.show("Log Viewer")
    viewer = app.tabs["Log Viewer"]
    viewer.tree.selection_set(viewer.tree.get_children()[0])
    viewer._selection_changed()
    viewer.report_error()
    dialog = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
    dialog.error_type.set("Other")
    settings.save_data_file(second)  # the file is changed while the dialog is open
    dialog.save()

    assert "NOT saved" in dialog.message.cget("text")
    assert not records.error_file(first).exists() and not records.error_file(second).exists()


def test_b0601_source_change_with_invalid_date_drops_old_rows_and_figures(env, root):
    """Re-review of B-06-01: an invalid date kept rows from the old file selectable."""
    first, second = env / "first.xlsx", env / "second.xlsx"
    settings.save_data_file(second)
    app = make_app(root, env)
    _report_one(app)  # one entry in the second file
    settings.save_data_file(first)
    app.reload()
    for _ in range(2):
        _report_one(app)  # two entries in the first file
    assert app.loaded_file == first and len(app.data.records) == 2

    app.show("Statistics")
    statistics = app.tabs["Statistics"]
    statistics.period.period.set("Custom period")
    statistics.period._period_changed()
    statistics.period.end.insert(0, "2026-13-01")
    statistics.refresh()
    app.show("Log Viewer")
    viewer = app.tabs["Log Viewer"]
    viewer.tree.selection_set(viewer.tree.get_children()[0])
    viewer._selection_changed()
    viewer.period.period.set("Custom period")
    viewer.period._period_changed()
    viewer.period.end.insert(0, "2026-13-01")
    viewer.refill()
    assert len(viewer.tree.get_children()) == 2  # the last valid result is kept for the same file

    settings.save_data_file(second)
    app.reload()
    assert app.loaded_file == second
    assert viewer.tree.get_children() == () and viewer.shown == []
    assert str(viewer.report_button.cget("state")) == "disabled"
    assert "Invalid date in To" in viewer.count.cget("text")
    viewer.report_error()
    assert not any(isinstance(w, tk.Toplevel) for w in root.winfo_children())
    assert not records.error_file(second).exists() and not records.error_file(first).exists()

    app.show("Statistics")
    assert statistics.figures["registered"].cget("text") != "2"
    assert "Invalid date in To" in statistics.message.cget("text")
