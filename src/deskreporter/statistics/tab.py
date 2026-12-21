"""Statistics tab: key figures and a bar chart for a period."""

from datetime import datetime
from tkinter import ttk

from deskreporter import filters, stats, theme, widgets
from deskreporter.widgets import PeriodPicker


class StatisticsTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self._range_text = ""
        self._source = None  # the file the figures were computed from
        self._build()

    def _build(self) -> None:
        controls = ttk.Frame(self)
        controls.pack(fill="x", pady=(0, 6))
        ttk.Label(controls, text="Period", style="Muted.TLabel").pack(side="left", padx=(0, 6))
        self.period = PeriodPicker(controls, filters.LAST_30_DAYS, on_change=self.refresh)
        self.period.pack(side="left")
        ttk.Label(controls, text="Group by", style="Muted.TLabel").pack(side="left", padx=(20, 6))
        self.group_by = ttk.Combobox(controls, width=14, state="readonly")
        self.group_by.pack(side="left")
        self.group_by.bind("<<ComboboxSelected>>", lambda _e: (self.group_by.selection_clear(), self.refresh()))
        self.message = ttk.Label(self, style="Muted.TLabel", foreground=theme.ERROR)
        self.message.pack(fill="x", pady=(0, 6))

        figures = ttk.Frame(self)
        figures.pack(fill="x", pady=(0, 18))
        self.figures = {}
        for key, label, style in (("registered", "Registered events", "Number.TLabel"),
                                  ("errors", "Reported errors", "Number.TLabel"),
                                  ("waiting", "Waiting, not included", "NumberWarning.TLabel")):
            box = ttk.Frame(figures)
            box.pack(side="left", padx=(0, 56))
            number = ttk.Label(box, text="0", style=style)
            number.pack(anchor="w")
            ttk.Label(box, text=label, style="Muted.TLabel").pack(anchor="w")
            self.figures[key] = number

        widgets.separator(self, pady=(0, 14))
        self.chart_title = ttk.Label(self, style="Group.TLabel")
        self.chart_title.pack(anchor="w", pady=(0, 8))
        ttk.Label(self, text="Based on saved entries in the Excel file. Waiting reports are counted separately.",
                  style="Muted.TLabel").pack(side="bottom", anchor="w", pady=(8, 0))
        area = ttk.Frame(self)
        area.pack(fill="both", expand=True)
        area.rowconfigure(0, weight=1)
        area.columnconfigure(0, weight=1)
        self.chart = stats.BarChart(area, self.app.fonts)
        scroll = ttk.Scrollbar(area, orient="vertical", command=self.chart.yview, style="Slim.Vertical.TScrollbar")
        self.chart.configure(yscrollcommand=widgets.autohide(scroll, row=0, column=1, sticky="ns"))
        self.chart.grid(row=0, column=0, sticky="nsew")

    def on_show(self) -> None:
        self.refresh()

    def on_data(self) -> None:
        columns = self.app.data.columns
        self.group_by.configure(values=columns)
        if self.group_by.get() not in columns:
            self.group_by.set(columns[0] if columns else "")
        if self.app.active == "Statistics":
            self.refresh()

    def refresh(self) -> None:
        try:
            start, end = self.period.date_range(datetime.now().date())
        except filters.FilterError as exc:
            self.message.configure(text=str(exc))
            if self._source != self.app.loaded_file:  # never keep figures from another file
                self._source = self.app.loaded_file
                for figure in self.figures.values():
                    figure.configure(text="–")
                self.chart.show([])
            return  # keep the last valid result
        self._source = self.app.loaded_file
        self.message.configure(text="")
        group_by = self.group_by.get()
        records = filters.apply(self.app.data.records, start=start, end=end)
        summary = stats.summarize(self.app.data, records, group_by)
        self.figures["registered"].configure(text=str(summary.registered))
        self.figures["errors"].configure(text=str(summary.reported_errors))
        self.figures["waiting"].configure(text=str(summary.waiting))
        self.chart_title.configure(text=f"Events by {group_by}" if group_by else "Events")
        self.chart.show(summary.counts if group_by else [])

        right = self.app.read_error or (f"Updated {self.app.updated:%H:%M:%S}" if self.app.updated else "")
        self.app.set_status("Statistics", f"Read-only   ·   {self.period.describe(start, end)}", right,
                            "warning" if self.app.read_error else "")
