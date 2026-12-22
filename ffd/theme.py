"""Light and dark themes for ttk and classic Tk widgets.

Views are written with light-theme colours. The widget classes below (``gui_stub`` hands them
to every view as ``ttk.Label``, ``tk.Text`` and so on) remember those colours and translate them
for the active theme, also when a view changes a colour later. Canvases that set their own
background, such as the dark picture areas, keep it: pixels are judged against a fixed colour.
"""

from __future__ import annotations

import colorsys
import tkinter as _tk
from tkinter import font as _font
from tkinter import scrolledtext as _scrolled
from tkinter import ttk as _ttk
from types import ModuleType

LIGHT = dict(bg="#f3f4f6", panel="#ffffff", field="#ffffff", text="#1c2430", muted="#5b6675",
             border="#c5cbd3", button="#e4e7ec", hover="#d6dbe3", select="#2563a8", select_text="#ffffff",
             disabled="#9aa3af", sidebar="#e6e9ee", good="#1f7a3d", bad="#a02020")
DARK = dict(bg="#1f2329", panel="#262b33", field="#191c21", text="#e2e6ec", muted="#a3adba",
            border="#414955", button="#343b46", hover="#424b59", select="#3b78c4", select_text="#ffffff",
            disabled="#6f7a88", sidebar="#191c21", good="#76cf92", bad="#f0908c")
THEMES = {"light": LIGHT, "dark": DARK}
_name = "light"


def name() -> str:
    return _name


def colors() -> dict:
    return THEMES[_name]


def _rgb(widget, colour):
    try:
        return tuple(v / 65535 for v in widget.winfo_rgb(colour))
    except _tk.TclError:
        return None


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(round(max(0, min(1, v)) * 255) for v in rgb)


def translate(widget, colour, role: str = "fg"):
    """``colour`` (written for the light theme) for the active theme: dark text becomes light,
    light backgrounds become dark, hue is kept."""
    if _name == "light" or not colour:
        return colour
    rgb = _rgb(widget, str(colour))
    if rgb is None:
        return colour
    h, l, s = colorsys.rgb_to_hls(*rgb)
    if role == "fg" and l < 0.62:
        l = 0.90 - 0.36 * l
        s = min(s, 0.85)
    elif role == "bg" and l > 0.5:
        l, s = 0.16 + (1 - l) * 0.5, min(s, 0.45)
    return _hex(colorsys.hls_to_rgb(h, l, s))


_FG = ("foreground", "fg")
_BG = ("background", "bg")


class _Themed:
    """Remembers the light colours a widget was given; ``_defaults`` are theme colours for
    options the view did not set."""

    _defaults: dict = {}

    def __init__(self, master=None, **kw):
        self._light, self._light_tags = {}, {}
        self._any = master or _tk._get_default_root()        # answers colour questions during __init__
        merged = dict(kw.pop("cnf", None) or {}, **kw)
        super().__init__(master, **self._themed(merged))
        self._paint_defaults()

    def _themed(self, kw: dict) -> dict:
        out = dict(kw)
        for names, role in ((_FG, "fg"), (_BG, "bg")):
            for n in names:
                if n in out:
                    self._light[names[0]] = out[n]
                    if out[n]:
                        keep = role == "bg" and isinstance(self, _tk.Canvas)
                        out[n] = out[n] if keep else translate(self._any, out[n], role)
        return out

    def configure(self, cnf=None, **kw):
        if isinstance(cnf, str) or (cnf is None and not kw):
            return super().configure(cnf)
        return super().configure(**self._themed(dict(cnf or {}, **kw)))

    config = configure

    def __setitem__(self, key, value):
        self.configure(**{key: value})

    def _paint_defaults(self):
        c = colors()
        opts = {opt: c[key] for opt, key in self._defaults.items() if opt not in self._light}
        if opts:
            super().configure(**opts)

    def tag_configure(self, tag, cnf=None, option=None, **kw):
        base = super().tag_configure
        if isinstance(self, _ttk.Treeview):
            if not kw:
                return base(tag, option or cnf)
        elif not kw and not isinstance(cnf, dict):
            return base(tag, cnf)
        given = dict(cnf or {}, **kw)
        self._light_tags.setdefault(tag, {}).update(given)
        return base(tag, **self._tag_colours(given))

    tag_config = tag_configure

    def _tag_colours(self, given):
        return {k: translate(self, v, "fg" if k == "foreground" else "bg")
                if k in ("foreground", "background") else v for k, v in given.items()}

    def retheme(self):
        """Apply the active theme to colours set earlier."""
        if self._light:
            super().configure(**{k: v if not v or (k == "background" and isinstance(self, _tk.Canvas))
                                 else translate(self, v, "fg" if k == "foreground" else "bg")
                                 for k, v in self._light.items()})
        self._paint_defaults()
        for tag, given in self._light_tags.items():
            coloured = {k: v for k, v in self._tag_colours(given).items() if k in ("foreground", "background")}
            if coloured:
                super().tag_configure(tag, **coloured)


class Label(_Themed, _ttk.Label):
    pass


class Treeview(_Themed, _ttk.Treeview):
    pass


_TEXT = dict(background="field", foreground="text", insertbackground="text", selectbackground="select",
             selectforeground="select_text", highlightbackground="border", highlightcolor="select")


class Text(_Themed, _tk.Text):
    _defaults = _TEXT


class ScrolledText(_Themed, _scrolled.ScrolledText):
    _defaults = _TEXT

    def _paint_defaults(self):
        super()._paint_defaults()
        c = colors()
        self.frame.configure(background=c["bg"])
        self.vbar.configure(background=c["button"], troughcolor=c["bg"], activebackground=c["hover"],
                            highlightthickness=0, borderwidth=0)


class Listbox(_Themed, _tk.Listbox):
    _defaults = {k: v for k, v in _TEXT.items() if k != "insertbackground"}


class Canvas(_Themed, _tk.Canvas):
    _defaults = dict(background="bg", highlightbackground="border")


class TkLabel(_Themed, _tk.Label):
    _defaults = dict(background="bg", foreground="text")


class TkFrame(_Themed, _tk.Frame):
    _defaults = dict(background="bg")


class Toplevel(_Themed, _tk.Toplevel):
    _defaults = dict(background="bg")


class Menu(_Themed, _tk.Menu):
    _defaults = dict(background="panel", foreground="text", activebackground="select",
                     activeforeground="select_text", disabledforeground="disabled")


def _module(name_, base, **replace):
    mod = ModuleType(name_)
    mod.__dict__.update({k: v for k, v in vars(base).items() if not k.startswith("__")})
    mod.__dict__.update(replace)
    return mod


#: what ``gui_stub`` exports in place of the plain modules
ttk = _module("ffd.theme.ttk", _ttk, Label=Label, Treeview=Treeview)
tk = _module("ffd.theme.tk", _tk, Text=Text, Listbox=Listbox, Canvas=Canvas, Label=TkLabel,
             Frame=TkFrame, Toplevel=Toplevel, Menu=Menu)


def _style(root):
    c, s = colors(), _ttk.Style(root)
    if "clam" in s.theme_names():
        s.theme_use("clam")
    s.configure(".", background=c["bg"], foreground=c["text"], fieldbackground=c["field"],
                bordercolor=c["border"], darkcolor=c["bg"], lightcolor=c["bg"], troughcolor=c["field"],
                selectbackground=c["select"], selectforeground=c["select_text"], insertcolor=c["text"],
                arrowcolor=c["text"], focuscolor=c["select"])
    s.map(".", foreground=[("disabled", c["disabled"])])
    for w in ("TButton", "TMenubutton"):
        s.configure(w, background=c["button"], padding=(8, 3))
        s.map(w, background=[("disabled", c["bg"]), ("pressed", c["select"]), ("active", c["hover"])],
              foreground=[("disabled", c["disabled"]), ("pressed", c["select_text"])])
    for w in ("TCheckbutton", "TRadiobutton"):
        s.configure(w, indicatorbackground=c["field"], indicatorforeground=c["text"])
        s.map(w, background=[("active", c["hover"])], indicatorbackground=[("selected", c["select"])],
              indicatorforeground=[("selected", c["select_text"])])
    for w in ("TCombobox", "TSpinbox", "TEntry"):
        s.map(w, fieldbackground=[("disabled", c["bg"]), ("readonly", c["button"])],
              foreground=[("disabled", c["disabled"])],
              selectbackground=[("readonly", c["button"])], selectforeground=[("readonly", c["text"])])
        s.configure(w, background=c["button"])
    s.configure("TNotebook", background=c["bg"], bordercolor=c["border"])
    s.configure("TNotebook.Tab", background=c["button"], foreground=c["muted"], padding=(10, 4))
    s.map("TNotebook.Tab", background=[("selected", c["panel"]), ("active", c["hover"])],
          foreground=[("selected", c["text"])])
    s.configure("Treeview", background=c["field"], fieldbackground=c["field"], foreground=c["text"])
    s.map("Treeview", background=[("selected", c["select"])], foreground=[("selected", c["select_text"])])
    s.configure("Treeview.Heading", background=c["button"], foreground=c["text"])
    s.map("Treeview.Heading", background=[("active", c["hover"])])
    s.configure("TScrollbar", background=c["button"], troughcolor=c["bg"])
    s.map("TScrollbar", background=[("disabled", c["bg"]), ("active", c["hover"])])
    s.configure("TLabelframe", background=c["bg"], bordercolor=c["border"])
    s.configure("TLabelframe.Label", background=c["bg"], foreground=c["text"])
    s.configure("TProgressbar", background=c["select"], troughcolor=c["field"])
    s.configure("Sidebar.Treeview", background=c["sidebar"], fieldbackground=c["sidebar"], borderwidth=0, rowheight=24)
    s.configure("Flat.Treeview", rowheight=26)                 # a plain list: no room for the arrows of a tree
    s.layout("Flat.Treeview.Item", [("Treeitem.padding", {"sticky": "nswe", "children": [
        ("Treeitem.text", {"side": "left", "sticky": ""})]})])
    s.configure("Muted.TLabel", foreground=c["muted"])
    s.configure("Good.TLabel", foreground=c["good"])
    s.configure("Bad.TLabel", foreground=c["bad"])
    s.configure("Small.TButton", padding=(8, 2), width=-7)
    # a card: a bordered area on the panel colour, with its own labels
    s.configure("Card.TFrame", background=c["panel"], bordercolor=c["border"], relief="solid", borderwidth=1)
    s.configure("CardRow.TFrame", background=c["panel"])
    for style, key in (("Card.TLabel", "text"), ("CardMuted.TLabel", "muted"), ("CardGood.TLabel", "good")):
        s.configure(style, background=c["panel"], foreground=c[key])


def bold_font(root, scale: float = 1.0) -> _font.Font:
    """The default font in bold (keep a reference: Tk drops the font with the object)."""
    font = _font.nametofont("TkDefaultFont", root).copy()
    font.configure(weight="bold", size=round(font.cget("size") * scale))
    return font


def _popdowns(root, widget):
    """The drop-down list of a combobox is a classic listbox Tk creates by itself."""
    c = colors()
    try:
        path = root.tk.call("ttk::combobox::PopdownWindow", widget)
        root.tk.call(f"{path}.f.l", "configure", "-background", c["field"], "-foreground", c["text"],
                     "-selectbackground", c["select"], "-selectforeground", c["select_text"])
    except _tk.TclError:
        pass


def apply(root, theme: str) -> None:
    """Switch the whole window to ``theme``; new widgets follow it by themselves."""
    global _name
    _name = theme if theme in THEMES else "light"
    c = colors()
    _style(root)
    root.configure(background=c["bg"])
    for opt, key in (("background", "field"), ("foreground", "text"),
                     ("selectBackground", "select"), ("selectForeground", "select_text")):
        root.option_add(f"*TCombobox*Listbox.{opt}", c[key])
    todo = list(root.winfo_children())
    while todo:
        w = todo.pop()
        todo.extend(w.winfo_children())
        if hasattr(w, "retheme"):
            w.retheme()
        elif isinstance(w, _ttk.Combobox):
            _popdowns(root, w)
