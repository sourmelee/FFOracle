"""Songs and sounds of a Pixel Remaster as WAV, read by FFSentinel's ``pr_sound.py`` (evidence: its ``docs/games/pr-sound.md``). No Tk.

A song starts again at a place that stands in the file. The two tables that reading a song needs are taken from the game's own sound library; nothing of them is kept here."""
from __future__ import annotations

import os
import tempfile
from collections import defaultdict
from functools import cached_property
from pathlib import Path
from typing import Dict, List

from ..ffsentinel import tool

NOTE = ("Songs and sounds as WAV; the place where a song starts again stands in the file. Titles are those of the game's own sound player. "
        "Reading a minute of music takes about four seconds.")


class Sounds:
    def __init__(self, game):
        self.game, self.files, self.S = game, game.files, tool("pr_sound")

    @cached_property
    def library(self):
        return self.S.Library(self.files.folder)

    @cached_property
    def places(self) -> Dict[int, List[str]]:
        """Number of a song -> where it is heard: floors by their titles, then fights."""
        out, G = defaultdict(list), self.files
        for number in self.game.map_numbers:
            song, title = self.game.row(number).get("bgm_id"), self.game.place(number).rpartition(" (")[0]
            if song and title and title not in out[song]:
                out[song].append(title)
        if "monster_party" in G.tables:
            fights = defaultdict(int)
            for row in G.rows("monster_party").values():
                fights[row.get("battle_bgm_asset_id")] += 1
            for song, many in fights.items():
                if song:
                    out[song].append(f"{many} fights")
        return out

    def wav(self, path) -> bytes:
        sound = self.S.Sound(self.files.raw(path))
        data = self.S.samples(sound, self.library)
        fd, name = tempfile.mkstemp(suffix=".wav", prefix="fforacle_")
        os.close(fd)
        try:
            self.S.wav(name, sound, data)
            return Path(name).read_bytes()
        finally:
            os.unlink(name)

    def _all(self, music: bool) -> List[tuple]:
        """(path, name, numbers) of the songs, or of the sounds."""
        if "bgm_asset" not in self.files.tables:
            return []
        numbers = self.S.numbers(self.files)
        return [(path, name, numbers.get(name.lower(), [])) for path, name in self.S.sounds(self.files).items() if (".mab" in os.path.basename(path).lower()) == music]

    @cached_property
    def songs(self) -> List[dict]:
        found, older, out = self._all(True), self.game.older, []
        titles = self.S.titles(self.files, "en") if found else {}
        for path, name, numbers in found:
            number = numbers[0] if numbers else 0
            old = next((o for n in numbers for o in [older.row("bgm_asset", n)] if o is not None), None) if older else None
            out.append({"number": number, "name": name.lower().removeprefix("swav_"), "title": titles.get(name.lower(), ""), "where": [w for n in numbers for w in self.places.get(n, ())], "ext": ".wav",
                        "note": f"On the {older.machine}: song {old}" if old is not None else "", "make": lambda p=path: self.wav(p)})
        return sorted(out, key=lambda s: (s["name"].endswith("_original"), s["number"] or 999, s["name"]))

    @cached_property
    def samples(self) -> List[dict]:
        return [{"name": f"{numbers[0] if numbers else '':>4}  {name.lower()}".strip(), "make": lambda p=path: self.wav(p)} for path, name, numbers in sorted(self._all(False), key=lambda s: (s[2] or [9999], s[1]))]
