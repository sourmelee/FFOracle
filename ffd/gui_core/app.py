"""The FFOracle window: menu, game / edition header, sidebar, views and status bar."""

from __future__ import annotations

import sys
import time
import traceback
from pathlib import Path

from .. import __version__
from ..gui_stub import tk, ttk, filedialog, messagebox
from ..data.ffdata import FFData
from ..project import (
    PROJECT_EXT,
    apply_project,
    cleanup_bundle_temp_dir,
    forget_project,
    get_last_project,
    get_recent_projects,
    load_project,
    save_project,
)
from ..project.serialize import load_config, save_config

from ..files_io.files_tab import FilesTab
from .. import theme
from . import editions, registry
from .page_host import PageHost


class FFDApp(tk.Tk):
    """FFOracle window: game and edition on top, a grouped sidebar, one view at a time. Views
    are built the first time they are opened and then kept."""

    SETTINGS = "window"                    # section of the user config

    def __init__(self):
        super().__init__()
        self.title(f"FFOracle v{__version__}")
        self.geometry("1500x880")
        self.minsize(900, 600)
        saved = load_config().get(self.SETTINGS)
        self._saved = saved if isinstance(saved, dict) else {}
        theme.apply(self, self._saved.get("theme", "light"))
        self.edition = editions.BY_KEY.get(self._saved.get("edition"), editions.EDITIONS[0])
        self._preferred = self.edition     # last one chosen by hand
        self.data = FFData()
        self.data.add_listener(self._on_data_change)
        # Current project file (set by Load Project / Save Project so
        # subsequent saves can default to it). None means "unsaved".
        self._current_project_path: Path | None = None
        # Holds the dynamic Recent Projects submenu so the open-handler
        # can rebuild it after a save/load mutates the recent list.
        self._recent_menu: tk.Menu | None = None
        # Temp dir where bundle bytes are extracted when a .ffdproj bundle
        # is loaded. Tracked so we can wipe it on shutdown / next load.
        self._bundle_temp_dir: Path | None = None
        self.advanced_var = tk.BooleanVar(value=bool(self._saved.get("advanced")))
        self.theme_var = tk.StringVar(value=theme.name())
        self._build_menu()
        self._build_header()
        self._build_status()
        self._build_workspace()
        # Intercept the window-close (X button) so we can clean up the
        # bundle temp dir before tearing the app down. The Quit menu
        # also goes through this code path via _on_close.
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        # Schedule auto-load *after* the mainloop is up so any error
        # dialogs render properly (filedialog/messagebox need an event
        # loop). `after_idle` runs as soon as the GUI is interactive.
        self.after_idle(self._maybe_auto_load_last_project)

    def _build_menu(self):
        bar = tk.Menu(self)
        m_file = tk.Menu(bar, tearoff=False)
        # ---- Project (save/load whole workspace) ------------------------
        m_file.add_command(label="Save Project...",
                           accelerator="Ctrl+S",
                           command=lambda: self._menu_save_project(bundle=False))
        m_file.add_command(label="Save Project Bundle (embed files)...",
                           command=lambda: self._menu_save_project(bundle=True))
        m_file.add_command(label="Load Project...",
                           accelerator="Ctrl+O",
                           command=self._menu_load_project)
        self._recent_menu = tk.Menu(m_file, tearoff=False)
        m_file.add_cascade(label="Recent Projects", menu=self._recent_menu)
        self._rebuild_recent_menu()
        # Keyboard accelerators for the two most-used actions.
        self.bind_all("<Control-s>",
                      lambda _e: self._menu_save_project(bundle=False))
        self.bind_all("<Control-o>", lambda _e: self._menu_load_project())
        m_file.add_separator()
        # ---- Per-file loading (unchanged) -------------------------------
        m_file.add_command(label="Load .sp into slot...", command=self._menu_load_sp)
        m_file.add_separator()
        m_file.add_command(label="Load .obb...",  command=lambda: self._menu_load_archive("obb"))
        m_file.add_command(label="Load .apk...",  command=lambda: self._menu_load_archive("apk"))
        m_file.add_command(label="Load .jar...",  command=lambda: self._menu_load_archive("jar"))
        m_file.add_command(label="Load .jam (manifest)...",
                           command=lambda: self._menu_load_archive("jam"))
        m_file.add_separator()
        m_file.add_command(label="Load folder as Android assets (.obb-equivalent)...",
                           command=lambda: self._menu_load_folder("obb"))
        m_file.add_command(label="Load folder as APK contents...",
                           command=lambda: self._menu_load_folder("apk"))
        m_file.add_command(label="Load folder as JAR contents...",
                           command=lambda: self._menu_load_folder("jar"))
        m_file.add_separator()
        m_file.add_command(label="Clear all", command=self._menu_clear_all)
        m_file.add_separator()
        m_file.add_command(label="Quit", command=self._on_close)
        bar.add_cascade(label="File", menu=m_file)
        m_view = tk.Menu(bar, tearoff=False)
        for value, label in (("light", "Light theme"), ("dark", "Dark theme")):
            m_view.add_radiobutton(label=label, value=value, variable=self.theme_var, command=self._theme_changed)
        m_view.add_separator()
        m_view.add_checkbutton(label="Advanced views", variable=self.advanced_var, command=self._advanced_changed)
        bar.add_cascade(label="View", menu=m_view)
        m_help = tk.Menu(bar, tearoff=False)
        m_help.add_command(label="About", command=self._show_about)
        bar.add_cascade(label="Help", menu=m_help)
        self.config(menu=bar)

    # ---- game, edition, theme ------------------------------------------
    def _build_header(self):
        bar = ttk.Frame(self, padding=(10, 6))
        bar.pack(fill="x")
        ttk.Label(bar, text="Game").pack(side="left")
        self.game_var = tk.StringVar(value=self.edition.game)
        game = ttk.Combobox(bar, textvariable=self.game_var, values=editions.games(), state="readonly", width=34)
        game.pack(side="left", padx=(4, 12))
        game.bind("<<ComboboxSelected>>", lambda _e: self.choose_edition(
            editions.editions_of(self.game_var.get())[0]))
        ttk.Label(bar, text="Edition").pack(side="left")
        self.edition_var = tk.StringVar()
        self.edition_box = ttk.Combobox(bar, textvariable=self.edition_var, state="readonly", width=24)
        self.edition_box.pack(side="left", padx=4)
        self.edition_box.bind("<<ComboboxSelected>>", lambda _e: self.choose_edition(
            editions.editions_of(self.game_var.get())[self.edition_box.current()]))
        self.edition_note = ttk.Label(bar, style="Muted.TLabel")
        self.edition_note.pack(side="left", padx=8)
        self.theme_button = ttk.Button(bar, command=self._toggle_theme)
        self.theme_button.pack(side="right")
        ttk.Checkbutton(bar, text="Advanced", variable=self.advanced_var,
                        command=self._advanced_changed).pack(side="right", padx=10)
        self._show_edition()

    def _show_edition(self):
        """Header text for the current edition and theme."""
        offered = editions.editions_of(self.edition.game)
        self.game_var.set(self.edition.game)
        self.edition_box.configure(values=[e.label for e in offered])
        self.edition_var.set(self.edition.label)
        self.edition_note.configure(text="" if self.edition.loaded(self.data) else
                                    f"No files loaded. Load {self.edition.how_to_load} in Sources.")
        self.theme_button.configure(text="Dark theme" if theme.name() == "light" else "Light theme")

    def choose_edition(self, edition, by_hand=True):
        """Show another edition: the sidebar and every open view follow."""
        if by_hand:
            self._preferred = edition
        changed, old, self.edition = edition is not self.edition, self.edition, edition
        self._show_edition()
        if not changed:
            return
        self._fill_nav()
        if edition.family != old.family:
            self.show(self._current)                       # the same entry with this game's pages
        for page in self.tabs:
            self._follow_edition(page)
        if by_hand:
            self._remember(edition=edition.key)

    def _follow_edition(self, page):
        fn = getattr(page, "set_platform", None)
        # a page of another game keeps its choice: this edition says nothing about it
        if fn is not None and page.edition_family in (None, self.edition.family):
            try:
                fn(self.edition.platform)
            except Exception:
                traceback.print_exc(file=sys.stderr)

    def _remember(self, **values):
        self._saved.update(values)
        try:
            save_config({**load_config(), self.SETTINGS: self._saved})
        except OSError as exc:
            print(f"[FFOracle] could not save window settings: {exc}", file=sys.stderr)

    def _toggle_theme(self):
        self.theme_var.set("dark" if theme.name() == "light" else "light")
        self._theme_changed()

    def _theme_changed(self):
        theme.apply(self, self.theme_var.get())
        self._show_edition()
        self._style_nav()
        self._remember(theme=theme.name())

    def _advanced_changed(self):
        self._fill_nav()
        self._remember(advanced=self.advanced_var.get())

    # ---- navigation ----------------------------------------------------
    @property
    def TAB_ORDER(self):
        """Every view class, in sidebar order (used by checks that open them all)."""
        return registry.page_classes()

    @staticmethod
    def _label(cls):
        return getattr(cls, "LABEL", None) or getattr(cls, "TAB_LABEL", None) or cls.__name__

    def _build_workspace(self):
        pw = ttk.Panedwindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True)
        side = ttk.Frame(pw)
        self._group_font = theme.bold_font(self)
        self.nav = ttk.Treeview(side, show="tree", selectmode="browse", style="Sidebar.Treeview")
        self.nav.column("#0", width=190)
        self.nav.pack(fill="both", expand=True)
        self.nav.bind("<<TreeviewSelect>>", self._on_nav)
        pw.add(side, weight=0)
        self.view_host = ttk.Frame(pw)
        pw.add(self.view_host, weight=1)
        self.tabs = []            # built pages, in build order (menu refresh loops use this)
        self._hosts = {}          # (view key, edition family) -> PageHost
        self._current = None      # view key
        self._shown = None        # its host
        self._fill_nav()
        self.show("sources")

    def _style_nav(self):
        self.nav.tag_configure("group", font=self._group_font, foreground="#5b6675")

    def _fill_nav(self):
        """Show the entries of the current edition; stay on the open view when it remains."""
        shown = registry.visible(self.edition, self.advanced_var.get())
        self.nav.delete(*self.nav.get_children())
        self._style_nav()
        for group in registry.groups():
            entries = [v for v in shown if v.group == group]
            if entries:
                self.nav.insert("", "end", iid="g:" + group, text=group, open=True, tags=("group",))
            for view in entries:
                self.nav.insert("g:" + group, "end", iid="v:" + view.key, text=view.label)
        if self._current is not None:
            if self.nav.exists("v:" + self._current):
                self.nav.selection_set("v:" + self._current)
            else:
                self.show("sources")

    def _on_nav(self, _e=None):
        sel = self.nav.selection()
        if sel and sel[0].startswith("v:"):
            self.show(sel[0][2:])

    def show(self, key, page=None):
        """Open a sidebar entry, on ``page`` when given."""
        view = registry.BY_KEY[key]
        family = self.edition.family if self.edition.family in view.other else "ffd"
        host = self._hosts.get((key, family))
        if host is None:
            host = self._hosts[key, family] = PageHost(self.view_host, view.pages_for(family), self._build_page)
        if self._shown is not host:
            if self._shown is not None:
                self._shown.set_visible(False)
                self._shown.pack_forget()
            self._current, self._shown = key, host
            host.pack(fill="both", expand=True)
            if view.advanced and not self.advanced_var.get():
                self.advanced_var.set(True)
                self._fill_nav()
            iid = "v:" + key
            if self.nav.exists(iid) and self.nav.selection() != (iid,):
                self.nav.selection_set(iid)
                self.nav.see(iid)
        if page is not None:
            host.select(page)
        host.set_visible(True)
        return host

    def open_view(self, cls):
        """Open the entry and page that show ``cls`` and return the page (``None`` if it could
        not be built), for jumps between views."""
        found = registry.find(cls)
        if found is None:
            return None
        view, page, family = found
        if family is not None and family != self.edition.family:
            offered = [e for e in editions.EDITIONS if e.family == family]
            self.choose_edition(next((e for e in offered if e.loaded(self.data)), offered[0]), by_hand=False)
        return self.show(view.key, page).page(page)

    show_view = open_view

    def _build_page(self, parent, page):
        """Build one view inside ``parent``; a failure is shown there instead."""
        t0 = time.perf_counter()
        try:
            cls = page.cls
            view = cls(parent, self if getattr(cls, "WANTS_APP", False) else self.data)
            view.pack(fill="both", expand=True)
            view.edition_family = registry.find(cls)[2]
            self.tabs.append(view)
            self._follow_edition(view)
        except Exception as exc:
            print(f"\n[FFOracle] FAILED to build {page.target}: {type(exc).__name__}: {exc}", file=sys.stderr)
            traceback.print_exc(file=sys.stderr)
            ttk.Label(parent, text=(f"{page.label} failed to load.\n\n{type(exc).__name__}: {exc}\n\n"
                                    "See the terminal for the full traceback."),
                      foreground="#a00", justify="left", padding=12).pack(anchor="nw")
            return None
        self.status_var.set(f"{page.label} opened in {(time.perf_counter() - t0) * 1000:.0f} ms")
        return view

    def _build_status(self):
        bar = ttk.Frame(self, relief="sunken")
        bar.pack(fill="x", side="bottom")
        self.status_var = tk.StringVar(
            value="Ready. Load your game files in Project > Sources.")
        ttk.Label(bar, textvariable=self.status_var).pack(side="left", padx=4)

    def _on_data_change(self):
        loaded = self.data.loaded_sp_slots()
        archs = self.data.archives_loaded()
        parts = []
        if loaded:
            parts.append("%d .sp slots" % len(loaded))
        else:
            parts.append("no .sp loaded")
        if archs:
            parts.append("archives: " + ", ".join(archs))
        self.status_var.set("  |  ".join(parts))
        self.choose_edition(editions.best_edition(self.data, self._preferred), by_hand=False)

    def _menu_load_sp(self):
        path = filedialog.askopenfilename(
            title="Choose a .sp scratchpad",
            filetypes=[("Scratchpad", "*.sp"), ("All", "*.*")])
        if not path:
            return
        from ..constants import SP_SLOTS
        from ..ports.session import slot_label
        slot = slot_label(Path(path).stem)
        if slot not in SP_SLOTS:
            self.open_view(FilesTab)
            messagebox.showinfo(
                "Choose a slot",
                "The file name does not say which chapter this is. "
                "Use Load… beside the right slot in Project > Sources.")
            return
        try:
            self.data.set_sp(slot, path)
        except Exception as exc:
            messagebox.showerror("Load .sp failed", str(exc))

    def _menu_load_archive(self, kind):
        exts = {
            "obb": [("OBB", "*.obb")],
            "apk": [("APK", "*.apk")],
            "jar": [("JAR", "*.jar")],
            "jam": [("JAM manifest", "*.jam")],
        }
        path = filedialog.askopenfilename(
            title="Choose a ." + kind + " file",
            filetypes=exts.get(kind, []) + [("All", "*.*")])
        if not path:
            return
        try:
            self.data.set_archive(kind, path)
            self._on_data_change()
        except Exception as exc:
            messagebox.showerror("Load ." + kind + " failed", str(exc))

    def _menu_load_folder(self, kind):
        path = filedialog.askdirectory(
            title="Choose a folder to treat as ." + kind + " contents")
        if not path:
            return
        try:
            self.data.set_archive(kind, path)
            self._on_data_change()
        except Exception as exc:
            messagebox.showerror("Load folder failed", str(exc))

    def _menu_clear_all(self):
        try:
            for kind in ("obb", "apk", "jar", "jam", "sp", "titles"):
                try:
                    self.data.clear(kind)
                except Exception:
                    pass
            self._on_data_change()
            for t in getattr(self, "tabs", []):
                fn = getattr(t, "request_refresh", None) or getattr(t, "on_data_change", None)
                if callable(fn):
                    try:
                        fn()
                    except Exception:
                        pass
        except Exception as exc:
            messagebox.showerror("Clear failed", str(exc))

    # ---- Project save / load ------------------------------------------
    def _menu_save_project(self, *, bundle: bool = False):
        """Prompt for a destination and write a .ffdproj snapshot."""
        if not self.data.has_anything():
            messagebox.showinfo(
                "Nothing to save",
                "No files are currently loaded — load some assets first, "
                "then save the project.")
            return
        title = "Save Project Bundle" if bundle else "Save Project"
        initialdir = None
        initialfile = None
        if self._current_project_path is not None:
            initialdir = str(self._current_project_path.parent)
            initialfile = self._current_project_path.name
        path = filedialog.asksaveasfilename(
            title=title,
            defaultextension=PROJECT_EXT,
            filetypes=[("FFD Toolkit project", "*" + PROJECT_EXT), ("All", "*.*")],
            initialdir=initialdir,
            initialfile=initialfile,
        )
        if not path:
            return
        try:
            written = save_project(self.data, path, bundle=bundle)
        except Exception as exc:
            messagebox.showerror("Save project failed",
                                 f"{type(exc).__name__}: {exc}")
            return
        self._current_project_path = Path(written)
        self._rebuild_recent_menu()
        self.status_var.set(
            f"Saved {'bundle ' if bundle else ''}project to {written}")

    def _menu_load_project(self, path: str | None = None):
        """Open a .ffdproj file (prompting if `path` is None) and apply it."""
        if path is None:
            path = filedialog.askopenfilename(
                title="Load Project",
                filetypes=[("FFD Toolkit project", "*" + PROJECT_EXT),
                           ("All", "*.*")],
            )
        if not path:
            return
        try:
            manifest = load_project(path)
        except FileNotFoundError:
            messagebox.showerror("Load project failed",
                                 f"File not found: {path}")
            forget_project(path)
            self._rebuild_recent_menu()
            return
        except Exception as exc:
            messagebox.showerror("Load project failed",
                                 f"{type(exc).__name__}: {exc}")
            return
        # Wipe any bundle temp dir from a previous load before applying
        # — otherwise long-running sessions that keep switching projects
        # would leak one mkdtemp per Load Project.
        cleanup_bundle_temp_dir(self._bundle_temp_dir)
        self._bundle_temp_dir = None
        try:
            result = apply_project(self.data, manifest, path)
        except Exception as exc:
            messagebox.showerror("Load project failed",
                                 f"{type(exc).__name__}: {exc}")
            return
        self._current_project_path = result.project_path
        self._bundle_temp_dir = result.temp_dir
        self._rebuild_recent_menu()
        # Refresh every tab so views populated from the now-loaded data
        # render their content (the FFData listener notification fires
        # per set_archive call, but some tabs only rebuild lazily).
        for t in getattr(self, "tabs", []):
            fn = getattr(t, "request_refresh", None) or getattr(t, "on_data_change", None)
            if callable(fn):
                try:
                    fn()
                except Exception:
                    pass
        if result.warnings:
            # Surface non-fatal load problems but keep the toolkit usable
            # — the user can still work with whatever did load.
            messagebox.showwarning(
                "Loaded with warnings",
                "Project loaded, but some entries could not be applied:\n\n"
                + "\n".join(f"• {w}" for w in result.warnings))
        n_sp = len(result.loaded_sp)
        n_ar = len(result.loaded_archives)
        suffix = " (bundled)" if result.bundle else ""
        self.status_var.set(
            f"Loaded project{suffix}: {n_sp} SP slot(s), {n_ar} archive(s)"
            + (f", {len(result.warnings)} warning(s)" if result.warnings else "")
        )

    def _rebuild_recent_menu(self):
        """Repopulate the Recent Projects submenu from the user config."""
        if self._recent_menu is None:
            return
        self._recent_menu.delete(0, "end")
        recents = get_recent_projects()
        if not recents:
            self._recent_menu.add_command(label="(no recent projects)",
                                          state="disabled")
            return
        for path in recents:
            label = self._abbreviate_path(path)
            self._recent_menu.add_command(
                label=label,
                command=lambda p=path: self._menu_load_project(p))
        self._recent_menu.add_separator()
        self._recent_menu.add_command(label="Clear list",
                                      command=self._menu_clear_recent)

    def _menu_clear_recent(self):
        for p in get_recent_projects():
            forget_project(p)
        self._rebuild_recent_menu()

    @staticmethod
    def _abbreviate_path(path: str, width: int = 60) -> str:
        """Shorten a long path for display in the Recent menu."""
        if len(path) <= width:
            return path
        # Keep the drive/root and the filename, ellipsize the middle.
        p = Path(path)
        head = str(p.anchor or p.parents[-1] if p.parents else "")
        tail = "/".join(p.parts[-2:])
        return f"{head}...{tail}" if head else "..." + tail

    def _maybe_auto_load_last_project(self):
        """On startup, try to reopen whatever project was open last time."""
        last = get_last_project()
        if not last:
            return
        if not Path(last).exists():
            # File moved or deleted — drop it from the recent list silently
            # so we don't nag the user every time they start the toolkit.
            forget_project(last)
            self._rebuild_recent_menu()
            return
        try:
            manifest = load_project(last)
            result = apply_project(self.data, manifest, last)
        except Exception as exc:
            # Auto-load should never block startup. Surface the failure
            # in the status bar and the terminal but let the user keep going.
            print(f"[ffd_toolkit] auto-load of {last} failed: "
                  f"{type(exc).__name__}: {exc}", file=sys.stderr)
            self.status_var.set(
                f"Auto-load of last project failed: {type(exc).__name__}: {exc}")
            return
        self._current_project_path = result.project_path
        # Track the bundle temp dir (if any) so _on_close can wipe it.
        self._bundle_temp_dir = result.temp_dir
        for t in getattr(self, "tabs", []):
            fn = getattr(t, "request_refresh", None) or getattr(t, "on_data_change", None)
            if callable(fn):
                try:
                    fn()
                except Exception:
                    pass
        n_sp = len(result.loaded_sp)
        n_ar = len(result.loaded_archives)
        suffix = " (bundled)" if result.bundle else ""
        self.status_var.set(
            f"Auto-loaded last project{suffix}: {n_sp} SP slot(s), "
            f"{n_ar} archive(s)"
            + (f", {len(result.warnings)} warning(s)" if result.warnings else "")
        )

    def _on_close(self):
        """Shutdown handler: clean up bundle temp dirs, then destroy the window.

        Invoked from both the File > Quit menu and the window-manager
        close button (WM_DELETE_WINDOW protocol). Cleanup must be
        best-effort — if `rmtree` fails for any reason we still need
        the window to close.
        """
        try:
            cleanup_bundle_temp_dir(self._bundle_temp_dir)
        finally:
            self._bundle_temp_dir = None
            self.destroy()

    def _show_about(self):
        messagebox.showinfo(
            "About",
            f"FFOracle v{__version__}\n"
            "Final Fantasy Dimensions / Legends -- reverse-engineering workbench.\n"
            "Python 3.11 or 3.12 with Pillow and NumPy.\n\n"
            "Use Project > Sources (or the File menu) to load .sp scratchpads "
            "and an .obb / .apk / .jar / .jam archive, then explore via the "
            "sidebar. Views are built the first time you open them.")
