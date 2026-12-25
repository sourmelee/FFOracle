"""A stage for the battle shows of the SNES games: the game's own program sets up a battle and plays one attack after another
on tools/snes_bench.py. The subclasses know where each cartridge keeps its entrances (ff6_snes_stage.py ...).

    stage = Stage(reader); stage.open(); show = stage.shows()[0]
    for frame in stage.play(show): frame.lines, frame.vram, frame.oam        # what the picture chip draws from
"""
import os
import re
import sys
from collections import namedtuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import snes_bench as B

#: one thing that can be shown: list it stands in, its number there, its name, and what the stage needs to play it
Show = namedtuple('Show', 'group number name how')
#: lines (registers of every line of the picture), video memory, objects, steps of the animation scripts that ran: [(object, address)],
#: numbers of the sound effects that began
Frame = namedtuple('Frame', 'lines vram oam course sounds')
MEMBER, MONSTER = 'member', 'monster'


class Ready(Exception):
    pass


class Stage:
    PARTY = 4
    LONGEST = 1800                                        # frames after which a show counts as endless

    def __init__(self, reader):
        """``reader``: the cartridge as tools/ff?_rom.py opens it."""
        self.r, self.rom = reader, bytes(reader.b)
        self.m = B.Machine(self.rom)
        self.kept = self.scene = None
        self.course, self.sounds = [], []

    def find(self, pattern, start=0, end=None):
        """Place of the one spot where the program has these bytes ('..' = any byte)."""
        exp = b''.join(b'.' if q == '..' else re.escape(bytes.fromhex(q)) for q in pattern.split())
        found = [q.start() for q in re.finditer(exp, self.rom[start:end], re.S)]
        if len(found) != 1:
            raise B.Trap('%d places have %s' % (len(found), pattern))
        return start + found[0]

    def word(self, at):
        return self.rom[at] | self.rom[at + 1] << 8

    def open(self, *scene):
        """Set up a battle; the same scene again costs nothing."""
        if self.kept is None or scene != self.scene:
            self.m = B.Machine(self.rom)
            self.prepare(*scene)
            self.scene, self.kept = scene, self.m.keep()
        return self

    def until(self, places, frames=1500, when=lambda m: True):
        """Run until the program comes to one of the places."""
        m = self.m

        def look(q):
            if when(q):
                raise Ready
        m.watch.update((p, look) for p in places)
        try:
            for _ in range(frames):
                m.frame(False)
            raise B.Trap('the battle does not begin; at %06X' % (m.pc & 0xFFFFFF))
        except Ready:
            pass
        for p in places:
            del m.watch[p]
        m.sets.clear()                                    # the blocks made while watching hold the watchers
        m.switch(m.db, m.d)

    def play(self, show, by=MEMBER, picture=True, **k):
        """The frames of a show, one after the other, until the program is done with it."""
        m = self.m
        m.back(self.kept)
        self.course, self.sounds = [], []
        self.begin(show, by, **k)
        vram = oam = None
        for _ in range(self.LONGEST):
            try:
                m.frame(picture)
            except B.Stop:
                return
            if vram is None or vram != m.vram:
                vram = bytes(m.vram)
            if oam is None or oam != m.oam:
                oam = bytes(m.oam)
            yield Frame(m.lines, vram, oam, self.course, self.sounds)
            self.course, self.sounds = [], []
        raise B.Trap('%s has no end' % (show.name or show.number))

    def measure(self, group='', by=MEMBER):
        """[(show, frames, or why it does not play)] of all shows of a group."""
        self.open()
        for s in self.shows():
            if s.group.startswith(group):
                try:
                    n = sum(1 for _ in self.play(s, by, picture=False))
                except B.Trap as e:
                    n = str(e)
                yield s, n

    def report(self, group=''):
        for s, n in self.measure(group):
            print('%-28s %3d  %-16s %s' % (s.group, s.number, s.name, n), flush=True)

    def print_course(self, group, number):
        """The steps of a show as they run, frame by frame."""
        self.open()
        s = next(s for s in self.shows() if s.group.startswith(group) and s.number == int(number))
        for n, f in enumerate(self.play(s, picture=False)):
            for sound in f.sounds:
                print('%4d  sound effect %d' % (n, sound))
            for x, p in f.course:
                print('%4d  object %04X  %02X/%04X  %s' % (n, x, p >> 16, p & 0xFFFF, self.words(p)))

    # what a game has to say
    def words(self, address):
        """What the step of an animation script at this address does."""
        return ''

    def prepare(self, *scene):
        raise NotImplementedError

    def begin(self, show, by):
        raise NotImplementedError

    def shows(self):
        raise NotImplementedError


def silence(m, *entrances):
    """The sound driver's entrances return at once."""
    for at in entrances:
        m.hooks[at] = B.ret_far
