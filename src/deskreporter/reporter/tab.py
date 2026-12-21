"""Reporter tab: register an entry by selecting one button per group."""

import logging
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, ttk

from deskreporter import settings, storage, theme, widgets

log = logging.getLogger(__name__)

CONFIRM_SECONDS = 5


class ReporterTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.config = app.config.reporter
        # One variable per group; the value is the selected option label or "".
        self.selection = {group.name: tk.StringVar(value="") for group in self.config.groups}
        self._previous = {group.name: "" for group in self.config.groups}
        self.buttons: list[tuple[ttk.Radiobutton, str, int, str]] = []  # button, label, shortcut index, group
        # Keyboard shortcuts (not shown, to keep the window clean): a letter
        # selects a button, Enter sends and Esc clears.
        self.shortcuts: dict[str, tuple[str, str]] = {}  # letter -> (group, label)
        self._check = theme.image(self, "check.png")
        self._confirm_job: str | None = None
        self._build()
        app.root.bind("<Key>", self._on_key, add="+")

    # -- layout -------------------------------------------------------------

    def _build(self) -> None:
        used: set[str] = set()
        for group in self.config.groups:
            ttk.Label(self, text=group.name, style="Group.TLabel").pack(anchor="w", pady=(0, 6))
            grid = ttk.Frame(self)
            grid.pack(fill="x", pady=(0, 18))
            for col in range(self.config.columns):
                grid.columnconfigure(col, weight=1, uniform="option")
            for index, option in enumerate(group.options):
                letter = _shortcut(option.label, used)
                button = ttk.Radiobutton(
                    grid, text=option.label, value=option.label, variable=self.selection[group.name],
                    style=f"{option.color}.Option.Toolbutton",
                    command=lambda name=group.name: self._on_select(name),
                )
                col = index % self.config.columns
                button.grid(row=index // self.config.columns, column=col, sticky="ew",
                            padx=(0 if col == 0 else theme.GAP, 0), pady=(0, theme.GAP))
                self.buttons.append((button, option.label, letter, group.name))
                if letter >= 0:
                    self.shortcuts[option.label[letter].lower()] = (group.name, option.label)
        for var in self.selection.values():
            var.trace_add("write", lambda *_: self._mark_selected())

        widgets.separator(self, pady=(0, 14))
        foot = ttk.Frame(self)
        foot.pack(fill="x")
        self.send_button = ttk.Button(foot, text="Send report", style="Primary.TButton", command=self.send)
        self.send_button.pack(side="right")
        self.message = ttk.Label(foot, style="Message.TLabel", justify="right", wraplength=380)
        self.message.pack(side="right", padx=14)

    def _mark_selected(self) -> None:
        """A selected button gets a check mark in front of its label."""
        for button, label, letter, group in self.buttons:
            on = self.selection[group].get() == label
            if on and self._check:
                button.configure(image=self._check, compound="left", text=" " + label)
            elif on:
                button.configure(image="", text="✓  " + label)
            else:
                button.configure(image="", text=label)

    # -- tab interface --------------------------------------------------------

    def on_show(self) -> None:
        self._update_status()

    def on_data(self) -> None:
        self._update_status()

    def _update_status(self) -> None:
        data = self.app.data
        left = ""
        if data.records:
            latest = data.records[0]
            when = latest.timestamp.strftime("%H:%M") if latest.timestamp else ""
            values = "  ·  ".join(v for v in latest.values.values() if v)
            left = f"Last report  {when}   {values}".rstrip()
        today = datetime.now().date()
        saved = sum(1 for r in data.saved if r.timestamp and r.timestamp.date() == today)
        waiting = len(data.pending)
        right = f"Today  {saved} saved  ·  {waiting} waiting" if self.app.data_file else "No data file chosen yet"
        self.app.set_status("Reporter", left, right, "warning" if waiting else "")

    # -- keyboard -----------------------------------------------------------

    def _on_key(self, event) -> None:
        if self.app.active != "Reporter" or event.widget.winfo_toplevel() is not self.app.root:
            return
        if isinstance(event.widget, (tk.Entry, ttk.Entry, tk.Text)):
            return
        if event.state & 0x4 or event.state & 0x20000 or event.state & 0x8:  # Control, Alt (Windows), Alt/Mod1
            return
        if event.keysym in ("Return", "KP_Enter"):
            self.send()
        elif event.keysym == "Escape":
            self.clear()
        elif event.char and event.char.lower() in self.shortcuts:
            group, label = self.shortcuts[event.char.lower()]
            self.selection[group].set(label)
            self._previous[group] = label
            self._show_message("")

    def clear(self) -> None:
        for name, var in self.selection.items():
            var.set("")
            self._previous[name] = ""
        self._show_message("")

    # -- behaviour ----------------------------------------------------------

    def _on_select(self, group_name: str) -> None:
        """Clicking the selected button again clears the selection."""
        var = self.selection[group_name]
        if var.get() == self._previous[group_name]:
            var.set("")
        self._previous[group_name] = var.get()
        self._show_message("")

    def _show_message(self, text: str, kind: str = "") -> None:
        if self._confirm_job:
            self.after_cancel(self._confirm_job)
            self._confirm_job = None
        colors = {"ok": theme.OK, "warning": theme.WARNING, "error": theme.ERROR}
        self.message.configure(text=text, foreground=colors.get(kind, theme.TEXT))
        if kind == "ok":
            self._confirm_job = self.after(CONFIRM_SECONDS * 1000, lambda: self._show_message(""))

    def choose_file(self) -> bool:
        """Ask for the data file. Only needed the first time, when none is set."""
        initial = self.app.data_file or Path.home() / "Documents" / "deskreporter-report.xlsx"
        chosen = filedialog.asksaveasfilename(
            parent=self.app.root,
            title="Choose the data file",
            initialdir=str(initial.parent),
            initialfile=initial.name,
            defaultextension=".xlsx",
            filetypes=[("Excel workbook", "*.xlsx")],
            confirmoverwrite=False,  # an existing file is appended to, not replaced
        )
        if not chosen:
            return False
        try:
            settings.save_data_file(Path(chosen))
        except OSError as exc:
            # Keep the previous file: all tabs must use the same saved setting.
            log.exception("Could not save settings")
            self.app.data_file = settings.load_data_file()
            self._show_message(f"Could not save the file selection, nothing was changed: {exc}", "error")
            return False
        self.app.data_file = settings.load_data_file()
        if self.app.data_file:
            storage.flush_pending(self.app.data_file, self.config.data_columns())
        return True

    def send(self) -> None:
        values: dict[str, str] = {}
        for group in self.config.groups:
            label = self.selection[group.name].get()
            if not label:
                self._show_message(f"Please select: {group.name}", "error")
                return
            option = next(o for o in group.options if o.label == label)
            values.update(option.values)

        self.app.data_file = settings.load_data_file()  # always write to the current file
        self._show_message("")
        if self.app.data_file is None and not self.choose_file():
            if not self.message.cget("text"):
                self._show_message("Choose a data file to save the report.", "error")
            return
        if self.app.data_file is None:
            self._show_message("Choose a data file to save the report.", "error")
            return

        entry = storage.new_entry(values)
        try:
            result = storage.save_entry(self.app.data_file, entry, self.config.data_columns())
        except OSError as exc:
            log.exception("Could not store entry")
            self._show_message(f"Report NOT saved: {exc}", "error")
            return
        if result.saved:
            self._show_message("✓  Report saved", "ok")
        else:
            self._show_message(f"{result.error} {result.pending} report(s) kept and will be saved "
                               "automatically with the next report.", "warning")
        self.app.reload(force=True)


def _shortcut(label: str, used: set[str]) -> int:
    """Index of the first letter or digit not used by another button, or -1."""
    for index, char in enumerate(label):
        if char.isalnum() and char.lower() not in used:
            used.add(char.lower())
            return index
    return -1
