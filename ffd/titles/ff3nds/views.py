"""The pages of Final Fantasy III for Nintendo DS: the shared ones of ``titles.rom_pages``; the Battle Calculator is in ``calculator.py``.
Models are not read yet: there are no pages for figures, monsters or tiles."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import KEY, LABELS, game_of
from .scripts import Ff3NdsAiService, Ff3NdsEventService
from .tables import Ff3NdsTables

GAME = Game("Final Fantasy III", LABELS, {KEY: "the cartridge of Final Fantasy III for Nintendo DS (.nds, USA)"}, game_of, Ff3NdsTables,
            Ff3NdsEventService, Ff3NdsAiService, export,
            usage_hint="(a number or a name; a flag of bank b: b x 10000 + its number, boxes are bank 1; op: hexadecimal)",
            ai_note=Ff3NdsAiService.note,
            sound_notes={KEY: "Songs as MIDI, their loop twice; recordings as WAV; sounds, which are short sequences, as MIDI. Instrument numbers are the cartridge's own, so a MIDI player picks other instruments. The names are the makers'; the places come from the maps and scripts."})
make_pages(globals(), GAME, {"Nds": KEY})


class OpensThings:
    """The Maps page: a chest leads to its thing."""

    def _open_chest(self, item):
        """A thing is in one of five tables; gil in none."""
        found = self.game.tables.thing(item["number"]) if item and "number" in item else None
        view = self.app.open_view(self._page("BrowserTab")) if found and self.app is not None else None
        if view is not None:
            view.goto(found[0], item["number"])


class Numbered:
    """The Text page: every message under the number the game knows it by."""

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


UNREAD = "red = bytes that no field names yet, or a field still called unknown"


class NdsMapTab(OpensThings, NdsMapTab):                   # noqa: F821 (made by make_pages)
    __doc__ = NdsMapTab.__doc__                            # noqa: F821


class NdsBrowserTab(NdsBrowserTab):                        # noqa: F821
    __doc__ = NdsBrowserTab.__doc__                        # noqa: F821
    UNREAD_NOTE = UNREAD


class NdsTextTab(Numbered, NdsTextTab):                    # noqa: F821
    __doc__ = NdsTextTab.__doc__                           # noqa: F821
