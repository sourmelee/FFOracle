"""The pages of Record Keeper that are the shared ones of ``titles.rom_pages``. Animation, the calculator and the conversion are its own."""
from __future__ import annotations

from ..rom_pages import Game, MapTab, SoundTab, make_pages
from . import export
from .data import KEY, LABELS, game_of
from .scripts import FfrkAiService, FfrkEventService
from .tables import FfrkTables

SOUND_NOTE = "Songs and sounds of the Japanese app, as OGG: 13 songs and 60 sounds. The other songs were streamed; the Data Browser lists the loops of all 537. Load the app in Project > Sources."
GAME = Game("Final Fantasy Record Keeper", LABELS, {KEY: "the data folder of Final Fantasy Record Keeper for Android (com.dena.west.FFRK)"}, game_of, FfrkTables, FfrkEventService, FfrkAiService, export,
            sound_notes={KEY: SOUND_NOTE}, usage_hint="Finds scenes of the theatre: a figure by its number, a sound by its name.",
            ai_note="states, the ways between them, and pieces of the program as they are")
make_pages(globals(), GAME, {"Rk": KEY})


class RkMapTab(RkMapTab):                  # noqa: F821 - made by make_pages
    """Dungeon maps: pictures in layers with things that move. There are no ways, people or chests in the files."""

    def _build(self):
        super()._build()
        tabs = self.info.master
        for kind in ("exits", "people", "chests"):
            tabs.forget(self.lists[kind].master)
        tabs.tab(self.lists["triggers"].master, text="What moves")
        for label in self.lists["triggers"].master.winfo_children():
            if "text" in label.keys() and "Double-click" in str(label.cget("text")):
                label.config(text="Double-click to play the map on the Animation page")
        for box in list(self.note.master.pack_slaves()):
            words = str(box.cget("text")) if "text" in box.keys() else ""
            if words in ("Exits", "People", "Chests"):
                box.pack_forget()
            elif words == "Triggers":
                box.config(text="What moves")

    def _open_scripts(self, item):
        """Play the map: nothing in it leads to a script."""
        if item is None or self.app is None or self.current is None:
            return
        from .player import PlayerTab
        view = self.app.open_view(PlayerTab)
        if view is not None:
            view.goto("Dungeon maps", self.current)


class RkSoundTab(RkSoundTab):              # noqa: F821
    def _load_android(self):
        songs, note = super()._load_android()
        game = self._game()
        if game is not None and game.app is None:
            return [], "The data folder holds no songs. Load the Japanese app (.apk) in Project > Sources: it has 13 songs and 60 sounds."
        return songs, note


__all__ = ["GAME", "MapTab", "SoundTab"]
