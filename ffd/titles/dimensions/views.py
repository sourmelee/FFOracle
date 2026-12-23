"""Pages of Final Fantasy Dimensions / Legends that are its own."""
from __future__ import annotations

import re

from ...services.names import LANGUAGES, android_names
from ..pages import TitleExportTab, TitleTextTab
from .texts import sources


class DimensionsTextTab(TitleTextTab):
    """Dialogue, system texts, names and help of both versions, with the old texts that are still in the files."""
    LANGS = LANGUAGES
    MISSING = "No text is loaded. Add an .obb or a chapter in Project > Sources."
    FILE = "dimensions_text.csv"
    platform = "Android"

    def set_platform(self, platform):
        if platform != self.platform:
            self.platform = platform
            self.source.set("")
            self.lang.set("en" if platform == "Android" else "ja")
            self.request_refresh()

    def _sources(self):
        self._who = {}
        if getattr(self.data, "obb_files", None):
            rows = android_names(self.data).tables.sysmsg().get("Character") or []
            self._who = {i: row["en"] for i, row in enumerate(rows)}
        return sources(self.data, self.platform)

    def _line(self, strings):
        """The list shows who ``<cha0>`` is; the text below keeps the tag."""
        return re.sub(r"<cha(\d+)>", lambda m: self._who.get(int(m[1])) or m[0], super()._line(strings))


class DimensionsExportTab(TitleExportTab):
    """Everything that is loaded, with names. The older page beside it writes raw files, collision and rendered maps."""
    MISSING = "Nothing is loaded. Add an .obb or a chapter in Project > Sources."

    def _module(self):
        from . import export
        return export

    def _game(self):
        data = self.data
        return data if getattr(data, "obb_files", None) or any((getattr(data, "sp_slots", None) or {}).values()) else None
