"""Chapter picker shared by the views that can show a Mobile scratchpad."""

from __future__ import annotations

from ..gui_stub import tk, ttk
from ..services import mobile as M


class MobileSourceBox(ttk.Combobox):
    """Lists the chapters loaded in the project, then scratchpads found on disk."""

    def __init__(self, parent, data=None, command=None, width=26):
        self.var = tk.StringVar()
        super().__init__(parent, textvariable=self.var, width=width, state="readonly")
        self._sources = {}
        if command:
            self.bind("<<ComboboxSelected>>", lambda _e: command())
        self.refresh(data)

    def refresh(self, data=None) -> None:
        """Re-read the available chapters; keeps the choice while it is still offered."""
        self._sources = M.mobile_sources(data)
        self["values"] = list(self._sources)
        if self.var.get() not in self._sources:
            self.var.set(M.default_source(self._sources) or "")

    def assets(self) -> M.MobileAssets:
        """The chosen chapter; empty assets when none is available."""
        make = self._sources.get(self.var.get())
        return make() if make else M.MobileAssets(files={})
