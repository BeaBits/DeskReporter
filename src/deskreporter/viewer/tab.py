"""Log Viewer tab: the data file as a read-only table, newest first.

The tab never writes to the data file. Error reports are saved in a
separate file (see records.save_error_report).
"""

import logging
import tkinter as tk
import tkinter.font as tkfont
from datetime import datetime
from tkinter import ttk

from deskreporter import filters, records, settings, theme
from deskreporter.widgets import PeriodPicker, SearchEntry, autohide

log = logging.getLogger(__name__)

WAITING = "Waiting to be saved"
ERROR_REPORTED = "Error reported"
UNIDENTIFIABLE = ("This entry cannot be told apart from another one (same time or a copied Entry ID). "
                  "Correct the Excel file first.")


class LogViewerTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.shown: list[records.Record] = []
        self.keys: set[str] = set()  # keys of all records last shown, to count new ones
        self.unseen = 0  # new entries that arrived while the user looked further down
        self.note: tuple[str, str] | None = None  # short message after an error report
        self._columns: list[str] = []
        self._source = None  # the file the shown rows were read from
        self._build()

    # -- layout -------------------------------------------------------------

    def _build(self) -> None:
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 6))
        self.search = SearchEntry(bar, on_change=self.refill, width=26)
        self.search.pack(side="left")
        self.period = PeriodPicker(bar, filters.ALL_TIME, on_change=self.refill)
        self.period.pack(side="left", padx=(8, 0))
        self.report_button = ttk.Button(bar, text="Report an error", style="Report.TButton",
                                        command=self.report_error, state="disabled")
        self.report_button.pack(side="right")

        self.count = ttk.Label(self, style="Muted.TLabel")
        self.count.pack(fill="x", pady=(0, 8))

        table = ttk.Frame(self)
        table.pack(fill="both", expand=True)
        table.rowconfigure(0, weight=1)
        table.columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(table, show="headings", selectmode="browse")
        scroll_y = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview, style="Slim.Vertical.TScrollbar")
        scroll_x = ttk.Scrollbar(table, orient="horizontal", command=self.tree.xview,
                                 style="Slim.Horizontal.TScrollbar")
        show_y = autohide(scroll_y, row=0, column=1, sticky="ns", padx=(4, 0))
        self.tree.configure(yscrollcommand=lambda *a: (show_y(*a), self._scrolled()),
                            xscrollcommand=autohide(scroll_x, row=1, column=0, sticky="ew", pady=(4, 0)))
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.tree.tag_configure("stripe", background=theme.STRIPE_ROW)
        self.tree.tag_configure("latest", background=theme.LATEST_ROW)
        self.tree.tag_configure("pending", foreground=theme.MUTED, font=self.app.fonts.italic)
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._selection_changed())
        self.tree.bind("<Double-1>", self._double_click)
        self.tree.bind("<Return>", lambda _e: self.report_error())
        self.empty = tk.Label(self.tree, bg=theme.BG, fg=theme.MUTED, font=self.app.fonts.normal, justify="center")

    # -- tab interface --------------------------------------------------------

    def on_show(self) -> None:
        self._update_status()

    def on_data(self) -> None:
        new = [r for r in self.app.data.records if r.key not in self.keys] if self.keys else []
        if new and not self._at_top():
            self.unseen += len(new)
        self.keys = {r.key for r in self.app.data.records}
        self.refill(keep_view=True)

    # -- table --------------------------------------------------------------

    def refill(self, keep_view: bool = False) -> None:
        data = self.app.data
        try:
            start, end = self.period.date_range(datetime.now().date())
            error = ""
        except filters.FilterError as exc:
            error = str(exc)
            start = end = None
        if error:  # keep the last valid result, but never rows from another file
            if self._source != self.app.loaded_file:
                self._clear()
            self.count.configure(text=error, foreground=theme.ERROR)
            return
        self._source = self.app.loaded_file

        selected = self._selected_key()
        top_key = self._top_key() if keep_view and not self._at_top() else None

        text = self.search.get()
        self.shown = filters.apply(data.records, text, start, end, extra=lambda r: (self._status_text(r),))
        self._set_columns(data.columns)
        self.tree.delete(*self.tree.get_children())
        latest = data.records[0].key if data.records else None
        for index, record in enumerate(self.shown):
            tags = ["pending"] if record.pending else (["stripe"] if index % 2 else [])
            if record.key == latest:
                tags.append("latest")
            ts = record.timestamp
            values = [ts.strftime("%Y-%m-%d") if ts else "", ts.strftime("%H:%M:%S") if ts else "",
                      *(record.values.get(c, "") for c in self._columns), self._status_text(record)]
            self.tree.insert("", "end", iid=record.key, values=values, tags=tags)

        if selected and self.tree.exists(selected):
            self.tree.selection_set(selected)
        if top_key and self.tree.exists(top_key):
            # Keep the rows the user is looking at in place; new rows come in above.
            self.tree.yview_moveto(self.tree.index(top_key) / max(1, len(self.shown)))
        self._selection_changed()
        self._show_count(text, start, end)
        self._show_empty(text, start, end)
        self._update_status()

    def _clear(self) -> None:
        """Remove rows that came from a file that is no longer the loaded one."""
        self._source = self.app.loaded_file
        self.shown = []
        self.tree.delete(*self.tree.get_children())
        self._selection_changed()
        self._update_status()

    def _set_columns(self, columns: list[str]) -> None:
        if columns == self._columns and self.tree["columns"]:
            return
        self._columns = list(columns)
        names = ["Date", "Time", *columns, "Status"]
        ids = [f"c{i}" for i in range(len(names))]
        self.tree.configure(columns=ids, displaycolumns=ids)
        font = tkfont.Font(root=self, font=self.app.fonts.normal)
        for i, (cid, name) in enumerate(zip(ids, names)):
            longest = max([font.measure(name)] + [font.measure(r.values.get(name, "")) for r in self.app.data.records[:500]])
            width = {0: 110, 1: 90}.get(i, min(320, longest + 40))
            last = i == len(names) - 1
            self.tree.heading(cid, text=name, anchor="w")
            self.tree.column(cid, width=max(width, 160) if last else width, minwidth=60, anchor="w", stretch=last)

    def _status_text(self, record: records.Record) -> str:
        if record.pending:
            return WAITING
        return ERROR_REPORTED if record.key in self.app.data.error_keys else ""

    def _show_count(self, text: str, start, end) -> None:
        total = len(self.app.data.records)
        if text or start or end:
            self.count.configure(text=f"{len(self.shown)} of {total} entries match", foreground=theme.MUTED)
        else:
            self.count.configure(text=f"{total} entries" if total != 1 else "1 entry", foreground=theme.MUTED)

    def _show_empty(self, text: str, start, end) -> None:
        if self.shown:
            self.empty.place_forget()
            return
        if self.app.data_file is None:
            message = "No data file chosen yet.\nIt is chosen the first time a report is sent."
        elif self.app.read_error:
            message = self.app.read_error
        elif not self.app.data.records:
            message = "No entries yet.\nThe data file is created with the first report."
        elif text:
            message = f"No entries match \u201c{text}\u201d.\nClear the search or choose another period."
        else:
            message = "No entries in this period.\nChoose another period."
        self.empty.configure(text=message)
        self.empty.place(relx=0.5, rely=0.4, anchor="center")

    def _update_status(self) -> None:
        waiting = len(self.app.data.pending)
        left = "Read-only" + (f"   ·   {waiting} waiting" if waiting else "")
        if self.note:
            right, kind = self.note
        elif self.app.read_error:
            right, kind = self.app.read_error, "warning"
        elif self.unseen:
            right, kind = f"{self.unseen} new {'entry' if self.unseen == 1 else 'entries'} above", ""
        elif self.app.updated:
            right = f"Updated {self.app.updated:%H:%M:%S}   ·   refreshes every {self.app.config.viewer.refresh_seconds} s"
            kind = ""
        else:
            right, kind = "", ""
        self.app.set_status("Log Viewer", left, right, kind)

    # -- scrolling and selection ----------------------------------------------

    def _at_top(self) -> bool:
        return self.tree.yview()[0] <= 0.0

    def _top_key(self) -> str | None:
        children = self.tree.get_children()
        if not children:
            return None
        index = round(self.tree.yview()[0] * len(children))
        return children[min(index, len(children) - 1)]

    def _scrolled(self) -> None:
        if self.unseen and self._at_top():
            self.unseen = 0
            self._update_status()

    def _selected_key(self) -> str | None:
        selection = self.tree.selection()
        return selection[0] if selection else None

    def _selected_record(self) -> records.Record | None:
        key = self._selected_key()
        return next((r for r in self.shown if r.key == key), None)

    def _selection_changed(self) -> None:
        self.report_button.configure(state="normal" if self._selected_record() else "disabled")

    def _double_click(self, event) -> None:
        if self.tree.identify_region(event.x, event.y) == "cell":
            self.report_error()

    # -- error reports --------------------------------------------------------

    def show_note(self, text: str, kind: str) -> None:
        self.note = (text, kind)
        self._update_status()

        def clear():
            self.note = None
            self._update_status()
        self.after(8000, clear)

    def report_error(self) -> None:
        record = self._selected_record()
        source = self.app.loaded_file
        if record is None or source is None:
            return
        if source != self.app.data_file or source != self._source:
            self.show_note("The data file has changed. Wait until the new file is loaded.", "warning")
            return
        if not record.identifiable:
            self.show_note(UNIDENTIFIABLE, "warning")
            return
        ErrorDialog(self, record, source)


class ErrorDialog(tk.Toplevel):
    """Report an error in an entry. The entry itself is never changed."""

    def __init__(self, tab: LogViewerTab, record: records.Record, source):
        super().__init__(tab.app.root)
        self.tab, self.record, self.source = tab, record, source  # source: the file the entry was read from
        self.title("Report an error")
        self.configure(bg=theme.BG)
        self.transient(tab.app.root)
        self.resizable(False, False)
        fonts = tab.app.fonts

        # A header like the tabs' headers: red icon, name and gradient.
        header = tk.Canvas(self, height=theme.HEADER_HEIGHT, bg=theme.BG, highlightthickness=0)
        header.pack(fill="x")
        self._images = (theme.image(self, "header-error.png"), theme.image(self, "header-logo-error.png"))
        gradient, logo = self._images
        if gradient:
            header.create_image(0, 0, image=gradient, anchor="nw")
        text_x = 22
        if logo:
            header.create_image(22, theme.HEADER_HEIGHT // 2, image=logo, anchor="w")
            text_x += logo.width() + 12
        header.create_text(text_x, theme.HEADER_HEIGHT // 2, text="Report an error", anchor="w",
                           font=fonts.brand, fill=theme.TEXT)

        frame = ttk.Frame(self, padding=(22, 8, 22, 22))
        frame.pack(fill="both", expand=True)
        box = tk.Frame(frame, bg=theme.SURFACE, highlightthickness=1, highlightbackground=theme.BORDER)
        box.pack(fill="x", pady=(0, 14))
        summary = "   ·   ".join([records.format_timestamp(record.timestamp)] + [v for v in record.values.values() if v])
        tk.Label(box, text=summary, bg=theme.SURFACE, fg=theme.TEXT, font=fonts.normal, anchor="w",
                 padx=12, pady=9).pack(fill="x")

        ttk.Label(frame, text="Type of error", style="Group.TLabel").pack(anchor="w")
        self.error_type = ttk.Combobox(frame, values=list(tab.app.config.viewer.error_types), state="readonly", width=30)
        self.error_type.pack(anchor="w", pady=(6, 14))
        ttk.Label(frame, text="Comment", style="Group.TLabel").pack(anchor="w")
        self.comment = tk.Text(frame, height=3, width=58, font=fonts.normal, relief="flat", bd=0, wrap="word",
                               highlightthickness=1, highlightbackground=theme.BORDER_STRONG,
                               highlightcolor=theme.ACCENT, padx=8, pady=6)
        self.comment.pack(fill="x", pady=(6, 6))
        ttk.Label(frame, text="The log is not changed. The error report is saved separately with a reference "
                              "to this entry.", style="Muted.TLabel", wraplength=480).pack(anchor="w")
        self.message = ttk.Label(frame, style="Message.TLabel", foreground=theme.ERROR, wraplength=480)
        self.message.pack(anchor="w", pady=(6, 12))

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Save report", style="Primary.TButton", command=self.save).pack(side="right")
        ttk.Button(buttons, text="Cancel", style="Secondary.TButton", command=self.destroy).pack(side="right", padx=8)
        self.bind("<Escape>", lambda _e: self.destroy())

        self.update_idletasks()
        root = tab.app.root
        self.geometry(f"+{root.winfo_rootx() + 120}+{root.winfo_rooty() + 100}")
        self.error_type.focus_set()
        self.grab_set()

    def save(self) -> None:
        error_type = self.error_type.get()
        if not error_type:
            self.message.configure(text="Choose a type of error.")
            return
        app = self.tab.app
        if settings.load_data_file() != self.source or app.loaded_file != self.source:
            self.message.configure(text="The data file has changed since this entry was loaded. "
                                        "The error report was NOT saved.")
            return
        try:
            result = records.save_error_report(self.source, self.record, error_type, self.comment.get("1.0", "end"))
        except (OSError, ValueError) as exc:
            log.exception("Could not store error report")
            self.message.configure(text=f"The error report was NOT saved: {exc}")
            return
        self.destroy()
        if result.saved:
            self.tab.show_note("✓  Error report saved", "")
        else:
            self.tab.show_note(f"{result.error} The error report is kept and saved later.", "warning")
        app.reload(force=True)
