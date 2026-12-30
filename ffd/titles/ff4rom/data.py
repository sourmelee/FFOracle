"""Final Fantasy IV for SNES (Japanese, Easy Type or American cartridge) and for PlayStation (Final Fantasy Chronicles).

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff4-snes*.md`` and
``ff4-psx.md``: the disc holds the Japanese cartridge with another text and sound. The cartridge counts
384 maps from 0 and keeps its three worlds apart, so they get numbers of their own from ``WORLD`` on.
Nothing here needs Tk.
"""
from __future__ import annotations

import hashlib
import re
from collections import defaultdict, deque
from functools import cached_property
from typing import Dict, List, Optional

from PIL import Image

from ..ffsentinel import picture_names, tool
from ..named_story import NamedStory

LABELS = {"ff4-snes": "SNES", "ff4-psx": "PlayStation"}
WORLDS = ("Overworld", "Underworld", "Moon")
WORLD, MAPS = 1000, 384
MOON = (*range(346, 349), *range(359, 383))     # maps with a second bank of monster scripts (00/898B)
VERSIONS = {"japan": "SNES, Japan", "easy": "SNES, Japan, Easy Type", "usa": "SNES, USA (Final Fantasy II)"}
SONG_COMMANDS = (0xEA, 0xFA)            # events: a song begins at once or grows louder
#: tables of song numbers -> what plays them
SONG_TABLES = {"world_songs": WORLDS, "vehicle_songs": ("", "chocobo", "black chocobo", "hovercraft", "Enterprise", "Falcon", "Lunar Whale"),
               "battle_songs": ("battles", "battles with bosses", "battles with the four fiends")}
NO_NAME = "D"                          # what the American version calls rooms that lost their name


def flags_text(on, off) -> str:
    """The condition of an event in words."""
    parts = ([f"flags {', '.join(map(str, on))} on"] if on else []) + ([f"flags {', '.join(map(str, off))} off"] if off else [])
    return " and ".join(parts) or "always"


class RomGame(NamedStory):
    """Reads one cartridge. Parsed parts are kept."""
    STORY = "ff4"
    worlds = 0
    world_numbers = range(WORLD, WORLD + len(WORLDS))
    kept = 24                              # map pictures in memory

    def __init__(self, key: str, path):
        self.key, self.path = key, str(path)
        self.rom = self._open()
        self._objects: Dict[int, dict] = {}
        self._images: Dict[int, tuple] = {}

    def _open(self):
        return tool("ff4_snes_media").Media(self.path)

    @property
    def version(self) -> str:
        first = self.rom.usa and bytes(self.rom.b[0x7FC0:0x7FD0]) == b"FINAL FANTASY II"
        return VERSIONS[self.rom.edition] + (" 1.0" if first else ", revision 1" if self.rom.usa else "") + getattr(self, "patched", "")

    @cached_property
    def fingerprint(self) -> str:
        return hashlib.sha256(self.rom.b).hexdigest()

    @cached_property
    def tables(self):
        from .tables import RomTables
        return RomTables(self)

    # ------------------------------------------------------------- maps
    map_numbers = (*world_numbers, *range(MAPS))

    @cached_property
    def regions(self) -> Dict[int, int]:
        """Map -> the map that one enters from a world and that doors lead on from; the nearest where there are several."""
        found, waiting = {}, deque()
        for start in self.world_numbers:
            waiting += [(door["map"], door["map"]) for door in self.objects(start)["exits"]]
        while waiting:
            number, region = waiting.popleft()
            if number < WORLD and number not in found:
                found[number] = region
                waiting += [(door["map"], region) for door in self.objects(number)["exits"]]
        return found

    def place(self, number: int) -> str:
        """The name the game shows, and the town, castle or cave a room or floor belongs to: "Inn (Kaipo)"."""
        if number in self.world_numbers:
            return WORLDS[number - WORLD]
        own, around = ("" if name == NO_NAME else name for name in (self.rom.place(number), self.rom.place(self.regions.get(number, number))))
        return own if around in (own, "") else f"{own} ({around})".strip()

    def story_look(self, number: int, marks):
        now = self._at(number, marks)
        return [(p["x"], p["y"], p["now"]) for kind in ("people", "triggers") for p in now[kind]]

    def _at(self, number: int, marks) -> dict:
        """The objects of a map with the marks of a point of the story: who is there, and the script each person and point leads to then (``now``)."""
        found = self.objects(number)
        there = self.story.stands(marks, number) if number < WORLD else []
        people = [p for p, here in zip(found["people"], there) if here]
        return {**found, "people": [{**p, "now": self.story.row(marks, self.rows_of("people", p)[0])} for p in people],
                "triggers": [{**p, "now": self.story.row(marks, self.rows_of("triggers", p)[0])} for p in found["triggers"]]}

    def objects(self, number: int, state=None) -> dict:
        """Exits, triggers, people and chests of a map or world. ``state``: a point of the story (``map_states``), for who is there then."""
        if state is not None:
            return self._at(number, self.story_marks(state))
        if number not in self._objects:
            rom, world, found = self.rom, number in self.world_numbers, {"exits": [], "triggers": [], "people": [], "chests": []}
            for p in rom.world_points(number - WORLD) if world else rom.points(number):
                if p["kind"] == "treasure":
                    found["chests"].append(p)
                elif p["kind"] == "event":
                    found["triggers"].append(p)
                else:
                    found["exits"].append({**p, "map": p["map"] if "map" in p else WORLD + p["world"]})
            for p in [] if world else rom.people(number):
                found["people"].append({**p, "picture": rom.row("npc_pictures", p["person"])[0]})
            self._objects[number] = found
        return self._objects[number]

    def header(self, number: int) -> dict:
        return self.rom.map_info(number)

    #: what the Maps page can draw into a map's picture, beside its marks
    map_layers = {"figures": "People as figures"}

    def map_image(self, number: int, layers=(), state=None):
        """(image, pixels per tile). The worlds are drawn at half size, 8 pixels a tile. ``layers``: "figures" for the people where they stand on
        entering, behind what the map has before them; ``state``: the point of the story, for who is there."""
        if "figures" in layers and number not in self.world_numbers:
            there = True if state is None else self.story.stands(self.story_marks(state), number)
            rows = self.rom.map_image(number, there)
            return Image.frombytes("RGB", (512, len(rows)), b"".join(bytes(r) for r in rows)), 16
        if number not in self._images:
            if number in self.world_numbers:
                w, h, rows = self.rom.world_image(number - WORLD)
                result = Image.frombytes("RGB", (w, h), b"".join(rows)).resize((w // 2, h // 2), Image.Resampling.BOX), 8
            else:
                rows = self.rom.map_image(number)
                result = Image.frombytes("RGB", (512, len(rows)), b"".join(bytes(r) for r in rows)), 16
            if len(self._images) >= self.kept:
                self._images.pop(next(iter(self._images)))
            self._images[number] = result
        return self._images[number]

    def encounters(self, number: int) -> Optional[tuple]:
        """(encounter group, rate of 256) of a map with random battles; the worlds choose by place."""
        rate = 0 if number in self.world_numbers else self.rom.row("encounter_rate_maps", number)[0]
        return (self.rom.row("encounter_group_maps", number)[0], rate) if rate else None

    def notes(self, number: int) -> List[str]:
        """What the Maps page writes beside a map."""
        if number in self.world_numbers:
            return ["", "Encounters depend on the place:", "Data Browser, Encounters of the worlds."]
        h, half = self.header(number), 256 if number > 255 else 0
        lines = [f"tileset {h['tileset']}, palettes {h['palette']} and {h['palette'] + 1}",
                 f"layouts {h['layout'] + half} and {h['layout_2'] + (half or 256 * h['other_half'])}",
                 f"battle background {h['battle_background']}: {picture_names('ff4')['backgrounds'][h['battle_background']]}" + (", other colours" if h["other_colours"] else ""), f"music {h['song']}"]
        lines += ["metal weighs its bearers down here"] if h["magnetic"] else []
        lines += [] if self.objects(number)["exits"] or not self.regions.get(number) else ["", "no exit of its own: one leaves the way one came"]
        found = self.encounters(number)
        if found:
            row = self.tables.row("encounter_groups", found[0])
            lines += ["", f"encounter group {found[0]}, a battle at a step in {found[1]} of 256 cases",
                      *(f"  {self.tables.name('formations', f)}" for _l, _t, f in row.links)]
        return lines

    # ----------------------------------------------------------- events
    SCRIPTS = 256

    def script(self, number: int) -> List[bytes]:
        """The commands of an event script, those of a repeated block after the command that repeats them."""
        rom, out = self.rom, []
        for _at, raw in rom.script_bytes(rom.script_at(number))[0]:
            out.append(raw)
            at = 3 if raw[0] == 0xEB else len(raw)
            while at < len(raw):
                size = rom.command_length(raw, at)
                out.append(raw[at:at + size])
                at += size
        return out

    @cached_property
    def callers(self) -> Dict[int, List[int]]:
        """Event script -> maps and worlds whose people or points start it."""
        out = defaultdict(list)
        for number in self.map_numbers:
            found = self.objects(number)
            for kind in ("people", "triggers"):
                for item in found[kind]:
                    for _on, _off, script in self.rows_of(kind, item)[0]:
                        if number not in out[script]:
                            out[script].append(number)
        return dict(out)

    def rows_of(self, kind: str, item: dict) -> tuple:
        """([(flags on, flags off, script)], numbers of the messages a person says)."""
        return self.rom.talk(item["person"]) if kind == "people" else (self.rom.point(item["event"]), [])

    def line(self, kind: str, item: dict) -> str:
        """One line about a person, trigger, exit or chest."""
        if kind == "exits":
            return f"to {'' if item['map'] >= WORLD else str(item['map']) + ' '}{self.place(item['map'])} at {item['to_x']},{item['to_y']}"
        if kind == "chests":
            return self.tables.chest_text(item)
        rows, _messages = self.rows_of(kind, item)
        scripts = ", ".join(str(s) for _on, _off, s in rows) or "none"
        look = f"person {item['person']}, picture {item['picture']}, " if kind == "people" else f"point {item['event']}, "
        return look + f"script{'s' if len(rows) > 1 else ''} {scripts}" + (f", now {item['now']}" if "now" in item and len(rows) > 1 else "")

    @staticmethod
    def starts(item: dict, summary: str) -> bool:
        """Does the event with this summary belong to the person or trigger?"""
        return f" at {item['x']},{item['y']}:" in summary

    # ------------------------------------------------------------- text
    @cached_property
    def messages(self) -> List[str]:
        """The 512 messages of the first two banks and the 256 of the third."""
        return [self.rom.message(i) for i in range(512)] + [self.rom.message(i, 3) for i in range(256)]

    @cached_property
    def map_messages(self) -> Dict[int, List[str]]:
        return {m: self.rom.map_messages(m) for m in range(MAPS)}

    def texts(self) -> Dict[str, object]:
        """Label -> function that returns the lines."""
        out = {"Messages": lambda: self.messages, "Messages of the maps": lambda: [text for m in range(MAPS) for text in self.map_messages[m]]}
        for label, table in (("Battle: monsters", "battle_messages"), ("Battle: messages", "battle_lines"), ("Names: statuses", "status_names")):
            out[label] = lambda t=table: [self.rom.battle_text(i, t) for i in range(self.rom.table(t)[2])]
        for kind in ("monsters", "items", "spells", "jobs", "commands"):
            out[f"Names: {kind}"] = lambda k=kind: self.rom.names(k, plain=True)
        out["Names: places"] = self.rom.places
        out["Names: members"] = lambda: [self.rom.small(self.rom.row("names", i)).strip() for i in range(14)]
        return out

    # --------------------------------------------------------- pictures
    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    @staticmethod
    def picture_of(table: str, row) -> Optional[tuple]:
        """(gallery page, key) of the picture of a record, for the Data Browser."""
        if table == "monsters":
            return "monsters", f"monster{row.id:03d}"
        if table == "characters":
            return "characters", f"party{int(row.fields['job']):02d}"
        if table == "items" and 0 < row.id < 96:
            return "effects", f"weapon{row.id:03d}"
        return None

    # ------------------------------------------------------------ music
    @cached_property
    def song_uses(self) -> Dict[int, List[str]]:
        """Song -> what plays it: maps, worlds, vehicles, battles, then events, texts and monsters."""
        rom, where = self.rom, defaultdict(list)

        def heard(song, place):
            if place and place not in where[song]:
                where[song].append(place)
        for number in range(MAPS):
            heard(self.header(number)["song"], self.place(number))
        for table, names in SONG_TABLES.items():
            for i, name in enumerate(names):
                heard(rom.row(table, i)[0], name)
        for number, maps in self.callers.items():
            for raw in self.script(number):
                if raw[0] in SONG_COMMANDS:
                    heard(raw[1], f"event: {next(filter(None, map(self.place, maps)), f'script {number}')}")
        for text in self.messages:
            for song in re.findall(r"<song (\d+)>", text):
                heard(int(song), "messages")
        for i, name in enumerate(rom.names("monsters")):
            m = rom.monster(i)
            for index in filter(lambda x: x is not None, (m["scripts"], m["reactions"])):
                for _when, script in rom.pairs(index):
                    for raw, _words in rom.battle_steps(script):
                        if raw[0] == 0xF3:
                            heard(raw[1], f"battle: {name}")
        return where

    @cached_property
    def songs(self) -> List[dict]:
        """``{number, name, where, make}``; ``make()`` returns a MIDI file. Seven numbers hold no notes."""
        return [{"number": i, "name": f"song{i:02d}", "where": self.song_uses.get(i, []), "make": lambda n=i: self.rom.song_midi(n)}
                for i in range(self.rom.SONGS) if self.rom.song_voices(i, 1)]

    @cached_property
    def samples(self) -> List[dict]:
        """``{name, make}``; ``make()`` returns a WAV file."""
        return [{"name": f"sample{i:02d}", "make": lambda n=i: self.rom.sample_wav(n)} for i in range(1, self.rom.SAMPLES + 1)]


class DiscGame(RomGame):
    """The PlayStation disc: tables, maps, scripts and pictures of the Japanese cartridge, with its own text and sound."""
    version = "PlayStation, Chronicles, USA"
    #: songs that stand in for a sound effect of the cartridge
    EFFECT_SONGS = {0x45: 0x12, 0x46: 0x2F, 0x47: 0x4B, 0x48: 0x5C, 0x49: 0x5D, 0x4A: 0x60, 0x4B: 0x7F, 0x4D: 0x7D}

    def _open(self):
        return tool("ff4_psx").Media(self.path)

    @cached_property
    def songs(self) -> List[dict]:
        """Recordings under the numbers of the cartridge's songs. An event that asks for 69 gets nothing here: the program catches it (80186120)."""
        where = lambda i: [f"sound effect {self.EFFECT_SONGS[i]}"] if i in self.EFFECT_SONGS else self.song_uses.get(i, [])
        return [{"number": i, "name": f"song{i:02d}", "where": where(i), "ext": ".wav", "make": lambda n=i: self.rom.song_wav(n)}
                for i in range(tool("ff4_psx").SONG_ROWS) if self.rom.stream_song(i)]

    @cached_property
    def samples(self) -> List[dict]:
        """The tones of the sound effects, with the effects that play them."""
        uses = defaultdict(list)
        for i in range(tool("ff4_psx").EFFECT_ROWS):
            for tone in (self.rom.sound_effect(i) or {"tones": ()})["tones"]:
                uses[tone].append(i)
        return [{"name": f"tone{i:03d}" + "".join(f"_effect{n:03d}" for n in uses[i]), "make": lambda n=i: self.rom.tone_wav(n)} for i in range(len(self.rom.tones()))]


GAMES = {"ff4-snes": RomGame, "ff4-psx": DiscGame}


def game_of(data, key: str) -> Optional[RomGame]:
    """The loaded game of an edition, shared by every view, or ``None``."""
    files = data.titles.get(key)
    if files is None:
        return None
    if getattr(files, "game", None) is None:
        files.game = GAMES[key](key, files.path)
    return files.game
