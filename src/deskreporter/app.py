"""DeskReporter: one window with the tabs Reporter, Log Viewer and Statistics."""

import logging
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

from deskreporter import records, settings, storage, theme, widgets
from deskreporter.config import Config, ConfigError, load_config
from deskreporter.single_instance import AlreadyRunning, InstanceLock

log = logging.getLogger(__name__)

TABS = ("Reporter", "Log Viewer", "Statistics")
HEADER_IMAGES = {"Reporter": "reporter", "Log Viewer": "viewer", "Statistics": "statistics"}


class DeskReporterApp:
    def __init__(self, root: tk.Tk, config: Config):
        self.root = root
        self.config = config
        root.title("DeskReporter")
        root.geometry("960x640")
        root.minsize(720, 480)
        self.fonts = theme.apply(root)
        theme.set_window_icon(root)

        # Shared data for all tabs, reloaded when the files change.
        # data_file is the file chosen in the settings; loaded_file is the file
        # that self.data was read from. Rows from one file are never shown as
        # if they came from another.
        self.data_file: Path | None = settings.load_data_file()
        self.loaded_file: Path | None = None
        self.data = records.Dataset()
        self.read_error = ""  # why the last read failed, shown as a warning
        self.updated: datetime | None = None  # time of the last successful read
        self._seen: tuple | None = None
        self._job: str | None = None
        self._status: dict[str, tuple[str, str, str]] = {}

        self._build_shell()
        from deskreporter.reporter.tab import ReporterTab
        from deskreporter.statistics.tab import StatisticsTab
        from deskreporter.viewer.tab import LogViewerTab

        self.tabs = {
            "Reporter": ReporterTab(self.body, self),
            "Log Viewer": LogViewerTab(self.body, self),
            "Statistics": StatisticsTab(self.body, self),
        }
        self.active = ""
        for index, name in enumerate(TABS, start=1):
            root.bind(f"<Control-Key-{index}>", lambda _e, n=name: self.show(n))
        root.protocol("WM_DELETE_WINDOW", self.close)

        self._flush_on_start()
        self.show("Reporter")
        self.poll()

    # -- layout -------------------------------------------------------------

    def _build_shell(self) -> None:
        # The header shows the active tab: its icon, name and colour.
        self.header = tk.Canvas(self.root, height=theme.HEADER_HEIGHT, bg=theme.BG, highlightthickness=0)
        self.header.pack(fill="x")
        self._header_images = {
            name: (theme.image(self.root, f"header-{key}.png"), theme.image(self.root, f"header-logo-{key}.png"))
            for name, key in HEADER_IMAGES.items()
        }

        bar = tk.Frame(self.root, bg=theme.BG)
        bar.pack(fill="x", padx=theme.PAD - 8)
        self.tab_buttons: dict[str, tuple[ttk.Button, tk.Frame]] = {}
        for name in TABS:
            cell = tk.Frame(bar, bg=theme.BG)
            cell.pack(side="left", padx=(8, 22))
            button = ttk.Button(cell, text=name, style="Tab.TButton", takefocus=False,
                                command=lambda n=name: self.show(n))
            button.pack()
            line = tk.Frame(cell, height=2, bg=theme.BG)
            line.pack(fill="x")
            self.tab_buttons[name] = (button, line)
        widgets.separator(self.root)

        strip = ttk.Frame(self.root, style="Surface.TFrame", padding=(theme.PAD, 7))
        strip.pack(side="bottom", fill="x")
        tk.Frame(self.root, bg=theme.BORDER, height=1).pack(side="bottom", fill="x")
        self.status_left = ttk.Label(strip, style="Status.TLabel")
        self.status_left.pack(side="left")
        self.status_right = ttk.Label(strip, style="Status.TLabel")
        self.status_right.pack(side="right")

        self.body = tk.Frame(self.root, bg=theme.BG)
        self.body.pack(fill="both", expand=True)

    def show(self, name: str) -> None:
        if name == self.active:
            return
        for tab_name, (button, line) in self.tab_buttons.items():
            on = tab_name == name
            button.configure(style="TabActive.TButton" if on else "Tab.TButton")
            line.configure(bg=theme.ACCENT if on else theme.BG)
        for tab in self.tabs.values():
            tab.pack_forget()
        self.active = name
        self._draw_header(name)
        self.tabs[name].pack(fill="both", expand=True, padx=theme.PAD, pady=(18, 14))
        self.tabs[name].on_show()
        self._show_status()

    def _draw_header(self, name: str) -> None:
        self.header.delete("all")
        gradient, logo = self._header_images[name]
        if gradient:
            self.header.create_image(0, 0, image=gradient, anchor="nw")
        text_x = theme.PAD
        if logo:
            self.header.create_image(theme.PAD, theme.HEADER_HEIGHT // 2, image=logo, anchor="w")
            text_x += logo.width() + 12
        self.header.create_text(text_x, theme.HEADER_HEIGHT // 2, text=name, anchor="w",
                                font=self.fonts.brand, fill=theme.TEXT)

    # -- status bar ---------------------------------------------------------

    def set_status(self, tab: str, left: str, right: str = "", kind: str = "") -> None:
        """Set the status bar text of a tab. kind "warning" colours the right side."""
        self._status[tab] = (left, right, kind)
        if tab == self.active:
            self._show_status()

    def _show_status(self) -> None:
        left, right, kind = self._status.get(self.active, ("", "", ""))
        self.status_left.configure(text=left)
        self.status_right.configure(text=right, foreground=theme.WARNING if kind == "warning" else theme.MUTED)

    # -- data ---------------------------------------------------------------

    def _flush_on_start(self) -> None:
        """Write reports and error reports left waiting from an earlier session."""
        if self.data_file is None:
            return
        storage.flush_pending(self.data_file, self.config.reporter.data_columns())
        records.flush_error_reports(self.data_file)

    def poll(self) -> None:
        if self._job:
            self.root.after_cancel(self._job)
        try:
            self.reload()
        finally:
            self._job = self.root.after(self.config.viewer.refresh_seconds * 1000, self.poll)

    def reload(self, force: bool = False) -> None:
        """Read the files again if any of them changed, and update the tabs."""
        data_file = settings.load_data_file()  # set in settings.py or chosen in the Reporter
        if data_file != self.data_file:
            self.data_file, self._seen = data_file, None
        if data_file != self.loaded_file and (self.loaded_file is not None or self.data.records):
            # Another file was chosen: drop the old rows until the new file is read.
            self.data, self.loaded_file, self.updated, self.read_error = records.Dataset(), None, None, ""
            self._notify()
        if data_file is None:
            if self.read_error:
                self.read_error = ""
                self._notify()
            return
        errors = records.error_file(data_file)
        state = tuple(_mtime(p) for p in (data_file, storage.pending_file(data_file),
                                          errors, storage.pending_file(errors)))
        if state == self._seen and not force:
            return
        same_source = self.loaded_file == data_file
        try:
            data = records.load(data_file)
        except PermissionError:
            # Not marked as seen, so the next check retries.
            self.read_error = "The data file is locked. " + (
                "Showing the last loaded data, retrying…" if same_source else "Retrying…")
            self._notify()
            return
        except Exception as exc:
            log.exception("Could not read %s", data_file)
            self._seen = state  # retry when the file changes
            self.read_error = f"Could not read the data file: {exc}" + (
                " Showing the last loaded data." if same_source else "")
            self._notify()
            return
        self._seen = state
        self.data, self.loaded_file, self.read_error = data, data_file, ""
        self.updated = datetime.now()
        self._notify()

    def _notify(self) -> None:
        for tab in self.tabs.values():
            tab.on_data()

    def close(self) -> None:
        if self._job:
            self.root.after_cancel(self._job)
        self.root.destroy()


def _mtime(path: Path) -> int | None:
    try:
        return path.stat().st_mtime_ns
    except FileNotFoundError:
        return None


def main() -> None:
    settings.setup_logging("deskreporter")
    root = tk.Tk()
    # Only one DeskReporter may run per user, so two windows never write at once.
    lock = InstanceLock("deskreporter")
    try:
        lock.acquire()
    except AlreadyRunning:
        root.withdraw()
        messagebox.showinfo("DeskReporter", "DeskReporter is already running.")
        root.destroy()
        return
    try:
        try:
            config = load_config()
        except ConfigError as exc:
            root.withdraw()
            messagebox.showerror("DeskReporter", f"Configuration error:\n{exc}")
            return
        DeskReporterApp(root, config)
        root.mainloop()
    finally:
        lock.release()


if __name__ == "__main__":
    main()
