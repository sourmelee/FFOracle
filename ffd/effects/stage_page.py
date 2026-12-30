"""Effect Player of the disc games: a spell, summon, limit or attack as the game's own battle program shows it, figures, camera and all.

The program runs on FFSentinel's bench in a process of its own (``<stage>.py DISC --serve``), so the window stays quick. A game fills in ``StagedShows``:
who can act, which battles there are, what each can do and at whom it is aimed. Pictures come one after the other and play while the rest is still being made."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import zlib
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from PIL import Image

from ..gui_stub import filedialog, tk, ttk
from ..services.sound_out import SoundOut, write_wav
from .show_tab import ShowPage
from .shows import Entry, Reel

BLANKS = 59.94                             # pictures of an American television a second
USUAL = "as usual"
HIDDEN = {"creationflags": 0x08000000} if sys.platform == "win32" else {}      # no console window


@dataclass(frozen=True)
class Order:
    """What an entry orders."""
    kind: str                              # as the bench calls it
    number: int
    by: Optional[int] = None               # the figure that alone can do it (a limit's owner, an opponent)
    opponents: bool = True                 # aimed at the other side
    several: bool = False


def shelf() -> Path:
    """Where the moments are kept when battles have begun (memory of your own game: a folder that Git leaves out)."""
    own = os.environ.get("FFORACLE_GUI_CACHE")
    return Path(own) / "stages" if own else Path(__file__).resolve().parents[2] / "data" / "cache" / "stages"


class Bench:
    """The process that runs a game's battle program; one show at a time, a new one ends the one before. It has others paint, and keeps every battle that has begun on the ``shelf``."""

    def __init__(self, stage: str, discs: Sequence[str]):
        self.stage, self.discs, self.process, self.number = stage, list(discs), None, 0
        self.lock = threading.Lock()

    def ask(self, query: dict) -> int:
        with self.lock:
            if self.process is None or self.process.poll() is not None:
                from ..titles.ffsentinel import ROOT
                self.process = subprocess.Popen([sys.executable, "-B", str(ROOT / "tools" / f"{self.stage}.py"), *self.discs, "--serve", "--shelf", str(shelf())],
                                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **HIDDEN)
            self.number += 1
            self.process.stdin.write((json.dumps({"id": self.number, **query}) + "\n").encode())
            self.process.stdin.flush()
            return self.number

    def records(self):
        """Yields (kind, picture, blanks, across, down, bytes) as the process writes them."""
        from ..titles.ffsentinel import tool
        record, out = tool("psx_console").RECORD, self.process.stdout
        while True:
            head = out.read(record.size)
            if len(head) < record.size:
                raise RuntimeError("the bench has stopped")
            *what, size = record.unpack(head)
            yield (*what, out.read(size))

    def close(self) -> None:
        with self.lock:
            if self.process is not None:
                self.process.kill()
                self.process.wait()
                for pipe in (self.process.stdin, self.process.stdout):
                    try:
                        pipe.close()
                    except OSError:
                        pass
                self.process = None


class StagedShows:
    """What a disc can show. A game's own class names the bench and fills in the lists."""
    STAGE = ""                             # the reader, such as ``ff7_stage``
    PROGRAM = "the battle program of the disc"
    EMPTY = {}                             # (group, number) -> why the game may show nothing for it
    WINDOWS = False                        # the bench leaves names, HP and numbers out unless it is asked for them

    def __init__(self, game):
        self.game = game
        self.bench = Bench(self.STAGE, self.discs)
        self.busy = threading.Lock()

    @property
    def discs(self) -> Sequence[str]:
        """The files that the bench needs."""
        return [self.game.path]

    @cached_property
    def members(self) -> List[str]:
        """Who can act for the player."""
        raise NotImplementedError

    @cached_property
    def battles(self) -> List[str]:
        """Every battle, "number  opponents"."""
        raise NotImplementedError

    first_battle = 0

    def party(self, member: int) -> Sequence[int]:
        """The party with a member who acts; he stands first."""
        raise NotImplementedError

    def opponents(self, battle: int) -> List[int]:
        """Figures of the other side."""
        raise NotImplementedError

    def groups(self, battle: int) -> Dict[str, List[Entry]]:
        """group -> entries whose ``show`` is an ``Order``."""
        raise NotImplementedError

    def lacks(self, query: dict) -> str:
        """What the loaded disc has not got for an order, in words, or nothing."""
        return ""

    def close(self) -> None:
        self.bench.close()


class StagedReel(Reel):
    """A show whose pictures come from the bench."""
    def __init__(self, shows: StagedShows, entry: Entry, query: dict):
        super().__init__(shows, entry, "", 0, 0)
        self.query, self.blanks, self.sound = query, [], None              # sound: (16 bits a sample, how many a second, channels)

    @property
    def rate(self) -> float:
        """Pictures a second: the program says how many blanks of the television each one stands."""
        return BLANKS * (len(self.blanks) - 1) / self.blanks[-1] if len(self.blanks) > 1 and self.blanks[-1] else 15.0

    def _run(self) -> None:
        bench, lacks = self.shows.bench, self.shows.lacks(self.query)
        if lacks:
            raise ValueError(lacks)
        if self._stop:
            return
        number, mine = bench.ask(self.query), False
        for kind, n, clock, w, h, data in bench.records():
            if kind == b"B":
                mine = n == number
            if not mine:
                continue
            if kind == b"P":
                self.blanks.append(clock)
                self.frames.append((w, h, data))
            elif kind == b"S":
                self.steps.append((max(0, n - 1), None, data.decode()))
            elif kind == b"W":
                self.sound = data, w, h
            elif kind == b"X":
                raise ValueError(data.decode().partition(": ")[2] or data.decode())
            elif kind == b"E":
                return
            if self._stop:                                 # the next order ends it; what it still writes is passed over there
                return

    def frame(self, index: int, without=()) -> Image.Image:
        w, h, data = self.frames[index]
        return Image.frombytes("RGB", (w, h), zlib.decompress(data))

    def save(self, path, scale: int = 1, without=(), every: int = 1, log=lambda done, all_: None) -> int:
        return super().save(path, scale, without, every, log)


AIMS = USUAL, "one opponent", "all opponents", "himself", "the whole party"


class StagePage(ShowPage):
    """``shows_of(game)`` gives the game's ``StagedShows``."""
    SIZE = 320, 224
    LAYERS = ()
    SAVED = "every one"

    def shows_of(self, game) -> StagedShows:
        raise NotImplementedError

    def _choices(self, top):
        ttk.Label(top, text="Done by").pack(side="left")
        self.by = tk.StringVar()
        self.by_box = self._choice(top, self.by, [], 13)
        ttk.Label(top, text="Aimed at").pack(side="left", padx=(8, 0))
        self.aim = tk.StringVar(value=USUAL)
        self._choice(top, self.aim, list(AIMS), 14)
        ttk.Label(top, text="Battle").pack(side="left", padx=(8, 0))
        self.formation = tk.StringVar()
        self.formation_box = self._choice(top, self.formation, [], 34)
        self.formation_box.bind("<<ComboboxSelected>>", lambda _e: self._other_battle())
        self._battle = None

    def _extras(self, row):
        ticks = ttk.Frame(row.master)                      # a row of their own: with the buttons they are too wide for a small window
        ticks.pack(fill="x", pady=(4, 0), before=row)
        self.windows = tk.BooleanVar(value=False)
        self.sound = tk.BooleanVar(value=True)
        self.sound_box = ttk.Checkbutton(ticks, text="Sound", variable=self.sound, command=self._sound_changed)
        self.sound_box.pack(side="left", padx=(0, 8))
        self.music = tk.BooleanVar(value=False)            # the battle's own song under the sounds
        self.music_box = ttk.Checkbutton(ticks, text="Music", variable=self.music, command=self._music_changed)
        self.music_box.pack(side="left", padx=(0, 8))
        self.windows_box = ttk.Checkbutton(ticks, text="Names, HP and numbers", variable=self.windows, command=lambda: self._open(self.entry))
        ttk.Button(row, text="Save sound...", command=self.save_sound).pack(side="right", padx=(4, 0))
        self.out = SoundOut()

    # ------------------------------------------------------------- the sounds: the page's clock leads, they are begun where it stands
    def _sound_changed(self):
        reel = self.reel
        if self.sound.get() and reel is not None and self.entry is not None and (reel.sound is None or bool(reel.query.get("music")) != self.music.get()):
            self._open(self.entry)                         # it was made without, or with other music
        else:
            self._set_clock()

    def _music_changed(self):
        if self.music.get():
            self.sound.set(True)                           # music is a part of the sound
        if self.reel is not None and self.entry is not None and self.sound.get():
            self._open(self.entry)

    def _set_clock(self):
        super()._set_clock()
        reel = self.reel
        if self.playing and reel is not None and reel.done and reel.sound and self.sound.get() and self.speed.get() == "100 %":
            self.out.play(*reel.sound, self.index / reel.rate)
        elif self.out.playing:
            self.out.stop()

    def _tick(self):
        super()._tick()
        if self.playing and not self.out.playing and self.out.words is not None and self.reel.done and self.reel.sound and self.sound.get() and self.speed.get() == "100 %":
            self._set_clock()                              # the show was still being made when it began to play

    def _pause(self):
        super()._pause()
        self.out.stop()

    def _close(self):
        self.out.stop()
        super()._close()

    def save_sound(self):
        reel = self.reel
        if reel is None or not reel.sound:
            self.note.config(text="There is no sound yet: tick Sound and wait until the show is complete." if reel is None or not reel.done or not self.sound.get() else "This show asks for no sound.")
            return
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".wav", initialfile=self._file(".wav"), filetypes=[("Sound", "*.wav")])
        if path:
            data, rate, channels = reel.sound
            write_wav(path, data, rate, channels)
            self.note.config(text=f"Saved {path}")

    def _build(self):
        super()._build()
        self.steps.configure(displaycolumns=("what",))

    def on_data_change(self):
        game = self._find(self.EDITION)
        if game is self._loaded[0] and game is not None:
            return
        self._loaded = game, game
        self._close()
        if self.shows is not None:
            self.shows.close()
        self.shows = self.entry = None
        words = ""
        if game is None:
            words = self._missing()
        elif not game.path.lower().endswith(".chd"):
            words = "The battle program asks for places of the disc: load the disc itself (.chd), not a folder with its files."
        else:
            self.shows = self.shows_of(game)
        self.note.config(text=words)
        if self.shows is not None and self.shows.WINDOWS:
            self.windows_box.pack(side="left")
        else:
            self.windows_box.pack_forget()
        members, battles = (self.shows.members, self.shows.battles) if self.shows else ([], [])
        self.by_box.configure(values=members)
        self.by.set(members[0] if members else "")
        self.formation_box.configure(values=battles)
        self.formation.set(next((b for b in battles if int(b.split()[0]) == self.shows.first_battle), battles[0]) if battles else "")
        self._battle = None
        self._other_battle()

    def _other_battle(self):
        """The attacks of the opponents are those of the battle."""
        battle = int(self.formation.get().split()[0]) if self.shows else None
        if battle != self._battle or not self.shows:
            self._battle = battle
            groups = self._groups = self.shows.groups(battle) if self.shows else {}
            kept = (self.entry.group, self.entry.label) if self.entry else None
            self.group_box.configure(values=["Everything", *groups])
            if self.group.get() not in groups:
                self.group.set("Everything")
            self._fill()
            if kept:
                self._open(next((e for e in groups.get(kept[0], ()) if e.label == kept[1]), None))

    def _all_groups(self):
        return self._groups

    def _reel(self, entry):
        shows, order, battle = self.shows, entry.show, self._battle
        member = shows.members.index(self.by.get())
        side = order.by is not None and order.by >= len(shows.party(member)) and entry.group == shows.THEIRS
        user = order.by if side else 0
        if not side and order.by is not None:
            member = order.by
        party = list(shows.party(member))
        mine, theirs = list(range(len(party))), shows.opponents(battle)
        if side:
            mine, theirs = theirs, mine
        aim = self.aim.get()
        if aim == USUAL:
            aim = ("all opponents" if order.several else "one opponent") if order.opponents else "the whole party" if order.several else "himself"
        at = {"one opponent": theirs[:1], "all opponents": theirs, "himself": [user], "the whole party": mine}[aim]
        query = {"battle": battle, "party": party, "kind": order.kind, "number": order.number, "user": user, "at": at}
        if shows.WINDOWS and self.windows.get():
            query["windows"] = True
        if self.sound.get():
            query["sound"] = True
            if self.music.get():
                query["music"] = True
        return StagedReel(shows, entry, query)

    def _describe(self, done) -> str:
        reel = self.reel
        name = reel.entry.name or reel.entry.label
        if reel.error:
            return f"{name}: cannot be shown ({reel.error})."
        if not reel.count:
            return f"{name}: the battle is set up; the first time that takes some seconds, later it is kept ..."
        if done and not reel.steps:                        # no file, no sound, nobody's HP
            return f"{name}: the game has no show for this. " + self.shows.EMPTY.get((reel.entry.group, reel.entry.number), "")
        what = "its figures, camera and light" if self.shows.WINDOWS and not reel.query.get("windows") else "its figures, camera, light and numbers"
        return (f"{name}: {reel.count} pictures, {reel.seconds:.1f} s" + ("" if done else " so far")
                + f". Shown by {self.shows.PROGRAM}: {what}, painted as the console paints them.")

    def destroy(self):
        if self.shows is not None:
            self.shows.close()
        self.out.close()
        super().destroy()
