"""Shows a sidebar entry: its one page directly, or several pages as tabs built when opened."""

from __future__ import annotations

from ..gui_stub import ttk


class PageHost(ttk.Frame):
    def __init__(self, parent, view, build):
        """``build(parent, page)`` creates a page and returns it (``None`` when it failed)."""
        super().__init__(parent)
        self.view, self._build = view, build
        self._pages = {}
        self._visible = False
        self._shown = None
        self.notebook = None
        if len(view.pages) == 1:
            self._frames = [ttk.Frame(self)]
            self._frames[0].pack(fill="both", expand=True)
        else:
            self.notebook = ttk.Notebook(self)
            self.notebook.pack(fill="both", expand=True, padx=4, pady=4)
            self._frames = [ttk.Frame(self.notebook) for _ in view.pages]
            for frame, page in zip(self._frames, view.pages):
                self.notebook.add(frame, text=page.label)
            self.notebook.enable_traversal()
            self.notebook.bind("<<NotebookTabChanged>>", lambda _e: self._sync())

    def current(self) -> int:
        return self.notebook.index("current") if self.notebook is not None else 0

    def page(self, index: int):
        """The built page, or ``None`` when it failed or was not opened yet."""
        return self._pages.get(index)

    def select(self, index: int) -> None:
        if self.notebook is not None and self.current() != index:
            self.notebook.select(index)

    def set_visible(self, visible: bool) -> None:
        self._visible = visible
        self._sync()

    def _sync(self):
        """Build the shown page on first use; tell pages when they appear and disappear."""
        shown = self.current() if self._visible else None
        if shown is not None and shown not in self._pages:
            self._pages[shown] = self._build(self._frames[shown], self.view.pages[shown])
            self._notify(shown, True)
        elif shown != self._shown and shown is not None:
            self._notify(shown, True)
        if self._shown is not None and self._shown != shown:
            self._notify(self._shown, False)
        self._shown = shown

    def _notify(self, index, visible):
        page = self._pages.get(index)
        if page is not None and hasattr(page, "set_visible"):
            page.set_visible(visible)
