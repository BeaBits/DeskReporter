"""Colours, fonts, widget styles and images for DeskReporter.

tkinter has no CSS, so the whole look is defined here, on top of the
built-in "clam" theme. Nothing outside this module sets colours or fonts.
"""

import logging
import sys
import tkinter as tk
import tkinter.font as tkfont
from importlib import resources
from tkinter import ttk

log = logging.getLogger(__name__)

# ---- colours -----------------------------------------------------------------
BG = "#FFFFFF"
SURFACE = "#F6F7F9"
BORDER = "#D9DDE3"
BORDER_STRONG = "#B8BFC9"
TEXT = "#1F2328"
MUTED = "#5B636E"
FAINT = "#8A929C"
ACCENT = "#2D5BA8"
ACCENT_HOVER = "#244A8A"
SELECTED_ROW = "#CFDDF3"
LATEST_ROW = "#EDF3FC"
STRIPE_ROW = "#FAFBFC"
OK = "#2E7D4F"
WARNING = "#8A5A00"
ERROR = "#B42318"
BAR = "#5B7DB8"

# Option buttons: (background, border) when not selected. A selected button
# is always light blue with a thicker blue border and a check mark.
TINTS = {
    "blue": ("#E3EEFD", "#B9D2F5"),
    "amber": ("#FDF0D9", "#F1D39A"),
    "green": ("#E5F4E1", "#B8DDB0"),
    "violet": ("#EEE8FB", "#D3C6F1"),
    "teal": ("#E0F3F3", "#AEDCDD"),
    "rose": ("#FCE9EF", "#F0C3D1"),
    "slate": ("#F1F2F4", "#D3D7DD"),
}
DEFAULT_TINT = "slate"
OPTION_SELECTED = "#D6E6FD"
OPTION_SELECTED_BORDER = "#1F63D1"

PAD = 24  # distance to the window edge
GAP = 8  # between buttons

HEADER_HEIGHT = 68


class Fonts:
    """Fonts are created after the Tk root exists."""

    def __init__(self, root: tk.Misc):
        families = set(tkfont.families(root))
        family = next((f for f in ("Segoe UI", "Inter", "Helvetica Neue", "DejaVu Sans") if f in families),
                      tkfont.nametofont("TkDefaultFont").actual("family"))
        self.family = family
        self.small = (family, 9)
        self.normal = (family, 10)
        self.medium = (family, 10, "bold")
        self.italic = (family, 10, "italic")
        self.tab = (family, 11)
        self.tab_active = (family, 11, "bold")
        self.number = (family, 22)
        self.brand = (family, 17, "bold")


def apply(root: tk.Tk) -> Fonts:
    """Apply the DeskReporter styles to all ttk widgets and return the fonts."""
    fonts = Fonts(root)
    s = ttk.Style(root)
    s.theme_use("clam")
    root.configure(bg=BG)
    s.configure(".", background=BG, foreground=TEXT, font=fonts.normal, bordercolor=BORDER, focuscolor=ACCENT)
    s.configure("TFrame", background=BG)
    s.configure("Surface.TFrame", background=SURFACE)
    s.configure("TLabel", background=BG, foreground=TEXT, font=fonts.normal)
    s.configure("Muted.TLabel", foreground=MUTED, font=fonts.small)
    s.configure("Hint.TLabel", foreground=FAINT, font=fonts.small)
    s.configure("Group.TLabel", foreground=MUTED, font=fonts.medium)
    s.configure("Number.TLabel", font=fonts.number)
    s.configure("NumberWarning.TLabel", foreground=WARNING, font=fonts.number)
    s.configure("Status.TLabel", background=SURFACE, foreground=MUTED, font=fonts.small)
    s.configure("Message.TLabel", font=fonts.normal)

    for name, (bg, border) in TINTS.items():
        style = f"{name}.Option.Toolbutton"
        s.configure(style, background=bg, foreground=TEXT, bordercolor=border, lightcolor=bg, darkcolor=bg,
                    relief="solid", borderwidth=1, padding=(12, 11), font=fonts.normal, anchor="center")
        s.map(style,
              background=[("selected", OPTION_SELECTED), ("active", border)],
              bordercolor=[("selected", OPTION_SELECTED_BORDER), ("focus", ACCENT)],
              lightcolor=[("selected", OPTION_SELECTED_BORDER), ("active", border)],
              darkcolor=[("selected", OPTION_SELECTED_BORDER), ("active", border)],
              borderwidth=[("selected", 2)],
              padding=[("selected", (11, 10))])

    for style, bg, fg, border, hover, font in (
        ("Primary.TButton", ACCENT, "#FFFFFF", ACCENT, ACCENT_HOVER, fonts.medium),
        ("Secondary.TButton", BG, TEXT, BORDER_STRONG, SURFACE, fonts.normal),
        ("Report.TButton", "#FCE5E3", "#8F2A20", "#EDB3AC", "#F8D4D0", fonts.normal),
    ):
        s.configure(style, background=bg, foreground=fg, bordercolor=border, lightcolor=bg, darkcolor=bg,
                    padding=(16, 8), font=font)
        s.map(style, background=[("disabled", SURFACE), ("active", hover)],
              foreground=[("disabled", FAINT)],
              lightcolor=[("active", hover)], darkcolor=[("active", hover)])

    for style, font, fg in (("Tab.TButton", fonts.tab, MUTED), ("TabActive.TButton", fonts.tab_active, TEXT)):
        s.configure(style, background=BG, foreground=fg, borderwidth=0, lightcolor=BG, darkcolor=BG,
                    padding=(4, 10), font=font)
        s.map(style, background=[("active", BG)], foreground=[("active", TEXT)])

    s.configure("TEntry", fieldbackground=BG, bordercolor=BORDER_STRONG, lightcolor=BG, darkcolor=BG, padding=(8, 6))
    s.map("TEntry", bordercolor=[("focus", ACCENT)])
    s.configure("Invalid.TEntry", fieldbackground=BG, bordercolor=ERROR, lightcolor=BG, darkcolor=BG, padding=(8, 6))
    s.configure("TCombobox", fieldbackground=BG, background=BG, bordercolor=BORDER_STRONG, lightcolor=BG,
                darkcolor=BG, arrowcolor=MUTED, padding=(8, 5))
    s.map("TCombobox", fieldbackground=[("readonly", BG)], background=[("readonly", BG), ("active", SURFACE)],
          foreground=[("readonly", "focus", TEXT)],
          selectbackground=[("readonly", BG)], selectforeground=[("readonly", TEXT)],
          bordercolor=[("focus", ACCENT)])
    root.option_add("*TCombobox*Listbox.font", fonts.normal)

    s.configure("Treeview", background=BG, fieldbackground=BG, foreground=TEXT, rowheight=30, font=fonts.normal,
                bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER)
    s.map("Treeview", background=[("selected", SELECTED_ROW)], foreground=[("selected", TEXT)])
    s.configure("Treeview.Heading", background=SURFACE, foreground=MUTED, font=fonts.medium, relief="flat",
                bordercolor=BORDER, lightcolor=SURFACE, darkcolor=SURFACE, padding=(8, 6))
    s.map("Treeview.Heading", background=[("active", SURFACE)])

    for orient, side in (("Vertical", "ns"), ("Horizontal", "ew")):
        name = f"Slim.{orient}.TScrollbar"
        s.layout(name, [(f"{orient}.Scrollbar.trough", {"children": [
            (f"{orient}.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})], "sticky": side})])
        s.configure(name, troughcolor=BG, background="#D5D9DF", bordercolor=BG, lightcolor="#D5D9DF",
                    darkcolor="#D5D9DF", width=10, arrowsize=10, gripcount=0)
        s.map(name, background=[("active", BORDER_STRONG)])
    return fonts


def image(root: tk.Misc, name: str) -> tk.PhotoImage | None:
    """Load icons/<name> as a PhotoImage (Tk reads PNG itself)."""
    try:
        with resources.as_file(resources.files("deskreporter") / "icons" / name) as path:
            return tk.PhotoImage(master=root, file=str(path))
    except (tk.TclError, OSError) as exc:
        log.warning("Could not load image %s: %s", name, exc)
        return None


def set_window_icon(root: tk.Tk) -> None:
    """Use the DeskReporter icon for the window and the taskbar."""
    try:
        if sys.platform == "win32":
            with resources.as_file(resources.files("deskreporter") / "icons" / "deskreporter.ico") as path:
                root.iconbitmap(default=str(path))
            return
    except (tk.TclError, OSError) as exc:
        log.warning("Could not set window icon: %s", exc)
    images = [img for img in (image(root, f"deskreporter-{size}.png") for size in (48, 32, 16)) if img]
    if images:
        root.iconphoto(True, *images)
        root._deskreporter_icons = images  # keep references so Tk does not drop them
