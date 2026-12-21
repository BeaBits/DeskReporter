"""Small widgets shared by the tabs."""

import tkinter as tk
from datetime import date
from tkinter import ttk

from deskreporter import filters, theme


class PeriodPicker(ttk.Frame):
    """Period list with From and To fields for a custom period."""

    def __init__(self, master, default: str, on_change):
        super().__init__(master)
        self.on_change = on_change
        self.period = ttk.Combobox(self, values=filters.PERIODS, width=14, state="readonly")
        self.period.set(default)
        self.period.pack(side="left")
        self.period.bind("<<ComboboxSelected>>", self._period_changed)

        self.custom = ttk.Frame(self)
        ttk.Label(self.custom, text="From", style="Muted.TLabel").pack(side="left", padx=(12, 4))
        self.start = ttk.Entry(self.custom, width=11)
        self.start.pack(side="left")
        ttk.Label(self.custom, text="To", style="Muted.TLabel").pack(side="left", padx=(10, 4))
        self.end = ttk.Entry(self.custom, width=11)
        self.end.pack(side="left")
        for entry in (self.start, self.end):
            entry.bind("<KeyRelease>", lambda _e: self.on_change())

    def _period_changed(self, _event=None) -> None:
        if self.period.get() == filters.CUSTOM:
            self.custom.pack(side="left")
            self.start.focus_set()
        else:
            self.custom.pack_forget()
        self.period.selection_clear()
        self.on_change()

    def date_range(self, today: date) -> tuple[date | None, date | None]:
        """Return the chosen range. Raises FilterError and marks the bad field."""
        self.start.configure(style="TEntry")
        self.end.configure(style="TEntry")
        try:
            return filters.date_range(self.period.get(), today, self.start.get(), self.end.get())
        except filters.FilterError as exc:
            (self.end if exc.field == "to" else self.start).configure(style="Invalid.TEntry")
            raise

    def describe(self, start: date | None, end: date | None) -> str:
        """Text for the status bar, for example "1 Dec – 21 Dec 2026"."""
        if start is None and end is None:
            return "All time"
        if start and end:
            first = f"{start.day} {start:%b}" + (f" {start.year}" if start.year != end.year else "")
            return f"{first} – {end.day} {end:%b %Y}"
        return f"From {start:%Y-%m-%d}" if start else f"Until {end:%Y-%m-%d}"


class SearchEntry(ttk.Entry):
    """An entry with a grey "Search" hint while it is empty."""

    HINT = "Search"

    def __init__(self, master, on_change, **kwargs):
        super().__init__(master, **kwargs)
        self.on_change = on_change
        self._hint = False
        self._show_hint()
        self.bind("<FocusIn>", lambda _e: self._hide_hint())
        self.bind("<FocusOut>", lambda _e: self._show_hint())
        self.bind("<KeyRelease>", lambda _e: self.on_change())
        self.bind("<Escape>", lambda _e: self.clear())

    def _show_hint(self) -> None:
        if not super().get():
            self._hint = True
            self.insert(0, self.HINT)
            self.configure(foreground=theme.FAINT)

    def _hide_hint(self) -> None:
        if self._hint:
            self._hint = False
            self.delete(0, tk.END)
            self.configure(foreground=theme.TEXT)

    def get(self) -> str:
        return "" if self._hint else super().get()

    def clear(self) -> None:
        self._hide_hint()
        self.delete(0, tk.END)
        if self.focus_get() is not self:
            self._show_hint()
        self.on_change()


def separator(master, **pack) -> tk.Frame:
    line = tk.Frame(master, bg=theme.BORDER, height=1)
    line.pack(fill="x", **pack)
    return line


def autohide(scrollbar: ttk.Scrollbar, **grid):
    """A scroll command that shows the scrollbar only when it is needed."""

    def command(first, last):
        if float(first) <= 0.0 and float(last) >= 1.0:
            scrollbar.grid_remove()
        else:
            scrollbar.grid(**grid)
        scrollbar.set(first, last)

    return command
