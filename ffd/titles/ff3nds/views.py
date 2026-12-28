"""The pages of Final Fantasy III for Nintendo DS. Data Browser and Text are the shared ones of ``titles.rom_pages``; the Battle
Calculator is in ``calculator.py``. Maps, scripts, pictures and sound are not read yet, and the edition offers no pages for them."""
from __future__ import annotations

from types import SimpleNamespace

from ..rom_pages import Game, make_pages
from .data import KEY, LABELS, game_of
from .tables import Ff3NdsTables


class _NoScripts:
    """Stands where the event and battle scripts will be read from."""
    USAGE = ("item",)

    def __init__(self, *_args, **_kwargs):
        pass


GAME = Game("Final Fantasy III", LABELS, {KEY: "the cartridge of Final Fantasy III for Nintendo DS (.nds, USA)"}, game_of, Ff3NdsTables,
            _NoScripts, _NoScripts, SimpleNamespace(PARTS={}, export=lambda *_a, **_k: []))
make_pages(globals(), GAME, {"Nds": KEY})


class NdsBrowserTab(NdsBrowserTab):                        # noqa: F821 (made by make_pages)
    __doc__ = NdsBrowserTab.__doc__                        # noqa: F821
    UNREAD_NOTE = "red = bytes that no field names yet, or a field still called unknown"


class NdsTextTab(NdsTextTab):                              # noqa: F821
    """Text of Final Fantasy III, Nintendo DS: every message under the number the game knows it by."""

    def __init__(self, parent, data):
        super().__init__(parent, data)
        self.tree.column("#0", width=110, stretch=False)       # the numbers run to eight digits

    def _sources(self):
        game = self._game()
        return game.texts() if game else {}

    def _write(self, path, records) -> None:
        import csv
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["number", "text"])
            writer.writerows([record.number, record[0][0]] for record in records)

    def _fill(self):
        self.tree.delete(*self.tree.get_children())
        self.detail.delete("1.0", "end")
        make = self.sources.get(self.source.get())
        if make is None:
            self.note.config(text=self.MISSING)
            return
        self._rows = make() or []
        query, shown = self.query.get().strip().lower(), 0
        for i, record in enumerate(self._rows):
            if query and query not in record[0][0].lower() and query != str(record.number):
                continue
            self.tree.insert("", "end", iid=str(i), text=str(record.number), values=(self._line(record[0]),))
            shown += 1
        self.note.config(text=f"{shown} of {len(self._rows)} messages. The number is the one the game's scripts and tables name; search takes a number too.")
