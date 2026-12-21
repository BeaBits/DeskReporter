"""Counts for the Statistics tab and the bar chart that shows them."""

import tkinter as tk
import tkinter.font as tkfont
from collections import Counter
from dataclasses import dataclass

from deskreporter import theme
from deskreporter.records import Dataset, Record

EMPTY_VALUE = "(empty)"


@dataclass(frozen=True)
class Summary:
    registered: int  # saved entries in the period
    reported_errors: int  # saved entries in the period with at least one error report
    waiting: int  # entries still waiting to be saved (not included in the counts)
    counts: list[tuple[str, int]]  # value of the group-by column -> count, largest first


def summarize(data: Dataset, records: list[Record], group_by: str) -> Summary:
    """Count saved records by the value in the group-by column.

    Waiting reports are only counted separately. A record with several error
    reports counts once.
    """
    saved = [r for r in records if not r.pending]
    counter = Counter(r.values.get(group_by, "") or EMPTY_VALUE for r in saved)
    counts = sorted(counter.items(), key=lambda item: (-item[1], item[0].casefold()))
    return Summary(
        registered=len(saved),
        reported_errors=sum(1 for r in saved if r.key in data.error_keys),
        waiting=sum(1 for r in records if r.pending),
        counts=counts,
    )


class BarChart(tk.Canvas):
    """Horizontal bars: label on the left, value on the right. No axes or grid."""

    ROW = 40
    BAR = 22

    def __init__(self, master, fonts: theme.Fonts, **kwargs):
        super().__init__(master, bg=theme.BG, highlightthickness=0, **kwargs)
        self.fonts = fonts
        self.counts: list[tuple[str, int]] = []
        self.bind("<Configure>", lambda _e: self.draw())

    def show(self, counts: list[tuple[str, int]]) -> None:
        self.counts = counts
        self.draw()

    def draw(self) -> None:
        self.delete("all")
        width = self.winfo_width()
        if not self.counts:
            self.create_text(0, 12, text="No saved entries in this period.", anchor="w",
                             font=self.fonts.normal, fill=theme.MUTED)
            self.configure(scrollregion=(0, 0, width, 40))
            return
        measure = tkfont.Font(root=self, font=self.fonts.normal)
        label_width = min(260, max(measure.measure(label) for label, _ in self.counts) + 24)
        span = max(40, width - label_width - 60)
        largest = max(count for _, count in self.counts)
        for index, (label, count) in enumerate(self.counts):
            y = index * self.ROW + 6
            middle = y + self.BAR / 2
            self.create_text(0, middle, text=label, anchor="w", font=self.fonts.normal, fill=theme.TEXT)
            bar = max(2, span * count / largest)
            self.create_rectangle(label_width, y, label_width + bar, y + self.BAR, fill=theme.BAR, width=0)
            self.create_text(label_width + bar + 8, middle, text=str(count), anchor="w",
                             font=self.fonts.normal, fill=theme.MUTED)
        self.configure(scrollregion=(0, 0, width, len(self.counts) * self.ROW + 6))
