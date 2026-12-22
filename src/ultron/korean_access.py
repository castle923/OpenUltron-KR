"""Theme, focus cue and screen-reader names for every window, dialogs included.

The dialogs are plain Tk and ttk written in the navy colours. Rather than edit each
one, the HUD calls `paint` when a widget appears and `speak` when it takes the focus.
"""

import ctypes
import tkinter as tk
from tkinter import ttk

import win32gui

# The colours the dialogs were written with, as palette roles.
ROLES = {
    "#0b1320": "bg",
    "#142336": "panel",
    "#edf4ff": "text",
    "white": "text",
    "#64e5ce": "accent",
    "#236457": "accent",  # list selection
}
FIELD = {
    "bg": "panel",
    "fg": "text",
    "selectbackground": "accent",
    "selectforeground": "bg",
    "highlightbackground": "dim",
    "highlightcolor": "focus",
}
# An option still at its Windows default takes the role of the widget's class.
PLAIN = {
    "Toplevel": {"bg": "bg"},
    "Frame": {"bg": "bg"},
    "Canvas": {"bg": "bg"},
    "Label": {"bg": "bg", "fg": "text"},
    "Button": {
        "bg": "button",
        "fg": "btnfg",
        "activebackground": "mine",
        "activeforeground": "text",
    },
    "Checkbutton": {"bg": "bg", "fg": "text", "selectcolor": "panel"},
    "Entry": {**FIELD, "insertbackground": "accent"},
    "Text": {**FIELD, "insertbackground": "accent"},
    "Listbox": FIELD,
}
KIND = {
    "Button": "버튼",
    "TButton": "버튼",
    "Checkbutton": "확인란",
    "TCheckbutton": "확인란",
    "Entry": "입력란",
    "TEntry": "입력란",
    "TSpinbox": "숫자 입력란",
    "TCombobox": "선택 상자",
    "Listbox": "목록",
    "Text": "글상자",
    "TNotebook": "탭",
}


def ring(widget, app, normal):
    """Tk buttons on Windows draw no focus ring: swap the colours while focused."""
    widget.bind(
        "<FocusIn>",
        lambda _: widget.configure(bg=app.colors["focus"], fg=app.colors["bg"]),
    )
    widget.bind("<FocusOut>", lambda _: widget.configure(**normal()))


def scroll(parent, **frame):
    """A frame that scrolls when the screen is too small to show all of it.

    Returns the widget to place in `parent` and the frame to fill.
    """
    outer = ttk.Frame(parent)
    view = tk.Canvas(outer, highlightthickness=0, yscrollincrement=30)
    bar = ttk.Scrollbar(outer, command=view.yview)
    inner = ttk.Frame(view, **frame)
    view.create_window(0, 0, window=inner, anchor="nw")
    view.configure(yscrollcommand=bar.set)
    view.pack(side="left", fill="both", expand=True)

    def fit(_):
        w, h = inner.winfo_reqwidth(), inner.winfo_reqheight()
        view.configure(scrollregion=(0, 0, w, h), width=w, height=h)
        if 1 < view.winfo_height() < h:
            bar.pack(side="right", fill="y")
        else:
            bar.pack_forget()

    def wheel(e):
        if bar.winfo_ismapped():
            view.yview_scroll(-e.delta // 120, "units")

    def show(e):  # Tab must bring a control below the edge into view
        w = e.widget
        if bar.winfo_ismapped() and str(w).startswith(str(inner) + "."):
            y, top = w.winfo_rooty() - inner.winfo_rooty(), view.canvasy(0)
            if y < top or y + w.winfo_height() > top + view.winfo_height():
                view.yview_moveto(max(0, y - 20) / inner.winfo_reqheight())

    inner.bind("<Configure>", fit)
    view.bind("<Configure>", fit)
    top = parent.winfo_toplevel()
    top.bind("<MouseWheel>", wheel, add="+")
    top.bind("<FocusIn>", show, add="+")
    return outer, inner


def fit(win):
    """Keep a dialog on the screen: its lists and text boxes give up lines, not its buttons."""
    for _ in range(60):
        if win.winfo_reqheight() <= win.room:
            return
        boxes, queue = [], [win]
        for w in queue:
            queue += [c for c in w.winfo_children() if c.winfo_manager()]
            if w.winfo_class() in ("Listbox", "Text") and int(w.cget("height")) > 2:
                boxes.append(w)
        if not boxes:
            return
        box = max(boxes, key=lambda b: int(b.cget("height")))
        box.configure(height=int(box.cget("height")) - 1)
        win.update_idletasks()


def paint(w, app):
    """Give one newly shown widget the current theme, a focus cue and DPI-sized wrapping."""
    if not isinstance(w, tk.Misc):  # e.g. a combobox's drop-down, known to Tcl only
        return
    p, kind = app.colors, w.winfo_class()
    if kind == "Toplevel" and not w.overrideredirect() and not hasattr(w, "room"):
        w.room = w.winfo_screenheight() - round(90 * app.scale)  # title and taskbar
        w.maxsize(w.winfo_screenwidth(), w.room)
        if w.room < 640 * app.scale:
            w.geometry("+40+0")
        # Children report here too: an approval panel that appears is fitted as well.
        w.bind("<Configure>", lambda _: fit(w), add="+")
        fit(w)
    if app.scale != 1 and not getattr(w, "scaled", False) and "wraplength" in w.keys():
        w.scaled = True
        n = int(float(str(w.cget("wraplength")) or 0))
        if n > 0:
            w.configure(wraplength=round(n * app.scale))
    for option, role in PLAIN.get(kind, {}).items():
        now = str(w.cget(option))
        if now.startswith("System") or now in ROLES:
            w.configure(**{option: p[ROLES.get(now, role)]})
    if kind in ("Entry", "Text", "Listbox") and int(str(w.cget("highlightthickness"))) < 2:
        w.configure(highlightthickness=2)
    elif kind == "Button" and not w.bind("<FocusIn>"):
        ring(w, app, lambda: {"bg": app.colors["button"], "fg": app.colors["btnfg"]})


def style(root, p):
    """ttk in the palette. Only the clam theme lets every part be coloured."""
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(
        ".",
        background=p["bg"],
        foreground=p["text"],
        fieldbackground=p["panel"],
        troughcolor=p["panel"],
        bordercolor=p["dim"],
        lightcolor=p["bg"],
        darkcolor=p["bg"],
        insertcolor=p["accent"],
        selectbackground=p["accent"],
        selectforeground=p["bg"],
        arrowcolor=p["text"],
        focuscolor=p["focus"],
    )
    focus = [("focus", p["focus"])]
    on_focus = [("focus", p["bg"])]
    s.configure("TButton", background=p["button"], foreground=p["btnfg"], padding=(10, 4))
    s.map(
        "TButton",
        background=[("disabled", p["button"]), *focus, ("active", p["mine"])],
        foreground=[("disabled", "#808080"), *on_focus, ("active", p["text"])],
    )
    s.configure("TCheckbutton", indicatorcolor=p["panel"])
    s.map(
        "TCheckbutton",
        background=focus,
        foreground=on_focus,
        indicatorcolor=[("selected", p["accent"])],
    )
    s.configure(
        "TNotebook.Tab", background=p["button"], foreground=p["btnfg"], padding=(10, 4)
    )
    s.map(
        "TNotebook.Tab",
        background=[*focus, ("selected", p["accent"])],
        foreground=[*on_focus, ("selected", p["bg"])],
    )
    for name in ("TEntry", "TSpinbox", "TCombobox"):
        s.map(name, bordercolor=focus, lightcolor=focus, darkcolor=focus)
    s.map(
        "TCombobox",
        fieldbackground=[("readonly", p["panel"])],
        foreground=[("readonly", p["text"])],
        selectbackground=[("readonly", p["panel"])],
        selectforeground=[("readonly", p["text"])],
    )
    s.configure("TProgressbar", background=p["accent"])
    for option, role in (
        ("background", "panel"),
        ("foreground", "text"),
        ("selectBackground", "accent"),
        ("selectForeground", "bg"),
    ):  # the drop-down list of a combobox is a plain Tk listbox
        root.option_add(f"*TCombobox*Listbox.{option}", p[role])


def describe(w):
    """What a screen reader should say for the focused widget: label, kind, value."""
    if not isinstance(w, tk.Misc):
        return ""
    if hasattr(w, "speak"):
        return w.speak()
    kind = w.winfo_class()
    if kind not in KIND:
        return ""
    name = str(w.cget("text")) if "text" in w.keys() else ""
    value = ""
    try:
        if kind == "TNotebook":
            name = w.tab(w.select(), "text")
        elif kind == "Listbox":
            value = w.get("active") if w.size() else "비어 있음"
        elif kind == "Text":
            value = w.get("1.0", "1.0 lineend")
        elif kind == "TCheckbutton":
            value = "선택됨" if w.instate(["selected"]) else "선택 안 됨"
        elif kind == "Checkbutton":
            on = w.getvar(str(w.cget("variable"))) in (1, "1", True)
            value = "선택됨" if on else "선택 안 됨"
        elif "입력" in KIND[kind] or kind == "TCombobox":
            value = w.get()
    except tk.TclError:
        pass
    # The label just before it in the same row names a field or a bare checkbox.
    row = w.master.winfo_children()
    label = next(
        (
            str(x.cget("text"))
            for x in reversed(row[: row.index(w)])
            if x.winfo_class() in ("Label", "TLabel") and x.cget("text")
        ),
        "",
    )
    if not name:
        name = label or w.winfo_toplevel().title()
    elif label and "확인란" in KIND[kind]:
        name = label
    return " ".join(str(x) for x in (name, KIND[kind], value) if x)


def speak(w, text=None):
    """Report a focus change to Windows with a name.

    Tk keeps the Windows keyboard focus on one window per toplevel whatever widget
    is focused, so a screen reader sees neither the move nor a name. Naming that
    window and raising a focus event is what it listens for.
    """
    text = text or describe(w)
    if not text:
        return
    try:
        hwnd = w.winfo_toplevel().winfo_id()
        win32gui.SetWindowText(hwnd, text[:200])
        ctypes.windll.user32.NotifyWinEvent(0x8005, hwnd, -4, 0)  # focus, client
    except (tk.TclError, win32gui.error):
        pass


def ime(w, on):
    """Letter shortcuts in a read-only widget must not start a Hangul composition."""
    ctypes.windll.imm32.ImmAssociateContextEx(
        w.winfo_toplevel().winfo_id(), None, 0x10 if on else 0  # IACE_DEFAULT
    )
