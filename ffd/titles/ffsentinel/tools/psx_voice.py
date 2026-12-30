#!/usr/bin/env python3
"""The sounds of a show: what a battle on the bench (`ff7_stage.py`, `ff8_stage.py`, `ff9_stage.py`) asks of its sound program is asked of the same program a second time, in a process of its own, where it
plays into the sound chip (`spu.py`). So the show does not wait for its sounds.

  python3 -B tools/psx_voice.py ff7 DISC [DISC...] --speak         # reads what is asked from its input: `Speaker` runs it
  python3 -B tools/ff7_stage.py DISC --order magic 27 --wav fire.wav [--music]

The battle's song can play under the sounds: its waves go in before the battle's own, as in the game (the two take separate places of the chip's memory), and it begins with the show. `data/battle_songs.json` says which song a battle has.

A call is (blank, address of the routine, arguments, [(address, bytes)]): `Console.listen` writes them down, with the memory the arguments point to. The driver of each game (`ff7_sound.Driver`,
`ff8_sound.Driver`, `ff9_sound.Driver`) holds the program, the waves that are always there and the pace of its steps. WAV files and what this process writes are sounds of your game: never into a repository.
"""
import argparse, copy, os, pickle, struct, subprocess, sys, threading
from array import array
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
RATE, BLANKS = 44100, 59.94
QUIET = {'creationflags': 0x08004000} if sys.platform == 'win32' else {}                                    # no console window, and the pictures come first


def driver(game, discs, song=None):
    """The game's own sound program beside a chip, as its battle finds it. ``song``: the battle's (its number, the file that holds it); None: the one of most battles."""
    if game == 'ff7': import ff7_psx as F, ff7_sound as S; return S.Driver(F.Game(discs[0]), battle=True, song=song)
    if game == 'ff8': import ff8_psx as X, ff8_sound as S; return S.Driver(X.Disc(discs[0]), battle=True, song=song)
    if game == 'ff9': import ff9_psx as X, ff9_sound as S; return S.Driver(X.Disc(discs[0]), battle=True, song=song)
    raise ValueError(game)


def song_of(game, battle):
    """The song of a battle as `battle_songs.py` has gathered it, or None without its table."""
    try: from battle_songs import song; return song(game, battle)
    except (ImportError, OSError, KeyError): return None


class Voice:
    def __init__(self, driver, begun=()):
        """``begun``: what was asked while the battle began (waves are loaded there). Its sounds are over when a show begins."""
        self.d = d = driver; last = None; self.gone = []
        for blank, *what in begun:
            for _ in range(0 if last is None else min(40, int((blank - last) * RATE / BLANKS / d.STEP))): d.step()
            last = blank; self.ask(*what)
        for _ in range(40): d.step()
        for v in d.chip.voices: v.env.phase = 'off'; v.env.level = 0
        self.kept = d.m.state(), self._chip(d.chip); self.begin()

    def ask(self, address, args, pieces):
        """The same request again. What the program cannot do here is left out and named in `gone`."""
        from r3000 import Refused
        m = self.d.m
        for at, b in pieces: m.load(at, b)
        try: m.call(address, *args)
        except Refused as e: self.gone.append('%X: %s' % (address, e))

    @staticmethod
    def _chip(chip): return copy.deepcopy(vars(chip), {id(x): x for x in (getattr(chip, 'np', None),)})        # numpy itself is not copied

    def begin(self, music=False):
        """Back to the moment the battle has begun. ``music``: its song begins."""
        d = self.d; d.m.restore(self.kept[0]); kept = type(d.chip).__new__(type(d.chip)); vars(kept).update(self.kept[1]); vars(d.chip).clear(); vars(d.chip).update(self._chip(kept)); self.left, self.right = array('h'), array('h'); self.due = 0.0; self.waiting = []; self.music = music
        if music: d.music()

    def calls(self, calls): self.waiting += calls

    def until(self, blank):
        """Plays up to a blank of the television."""
        d = self.d; end = int(blank * RATE / BLANKS)
        while len(self.left) < end:
            while self.waiting and self.waiting[0][0] * RATE / BLANKS <= len(self.left): self.ask(*self.waiting.pop(0)[1:])
            d.step(); self.due += d.STEP; n = int(self.due); self.due -= n; a, b = d.chip.mix(n); self.left.extend(a); self.right.extend(b)

    def end(self, longest=2.0):
        """Two channels of 16 bits, one after the other in turn; what still sounds may do so for some moments and then fades. A song has no end: with music the fade is longer."""
        d = self.d; last = len(self.left) + int(longest * RATE)
        while len(self.left) < last and any(v.env.phase != 'off' for v in d.chip.voices): self.until((len(self.left) + 400) * BLANKS / RATE)
        fade = min(len(self.left), 44100 if self.music else 4410) if any(v.env.phase != 'off' for v in d.chip.voices) else 0; n = len(self.left)
        for k in range(fade): i = n - 1 - k; self.left[i] = self.left[i] * k // fade; self.right[i] = self.right[i] * k // fade
        both = array('h', bytes(4 * n)); both[0::2], both[1::2] = self.left, self.right
        if sys.byteorder == 'big': both.byteswap()
        return both.tobytes()


def wav(b):
    """A WAV file of what `Voice.end` gives."""
    return b'RIFF' + struct.pack('<I', 36 + len(b)) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, 2, RATE, 4 * RATE, 4, 16) + b'data' + struct.pack('<I', len(b)) + b


def save(path, words, stage, first, music=False):
    """The sounds of the show a stage has just run, as a WAV file; ``first``: the blank of its first picture. ``music``: with the battle's song."""
    v = Voice(driver(words[0], words[1:], song_of(words[0], stage.battle)), stage.begun); v.begin(music); v.calls([(c[0] - first, *c[1:]) for c in stage.calls]); v.until(stage.clock - first); b = v.end()
    with open(path, 'wb') as f: f.write(wav(b))
    print('%.1f seconds of sound%s' % (len(b) / 4 / RATE, ', left out: ' + ', '.join(v.gone) if v.gone else ''))


def speak(game, discs):
    into, out = sys.stdin.buffer, sys.stdout.buffer; voice = None
    if hasattr(os, 'nice'): os.nice(5)                                                                      # the pictures come first
    while True:
        try: what, *more = pickle.load(into)
        except EOFError: return
        if what == 'battle': voice = Voice(driver(game, discs, more[1]), more[0])
        elif what == 'begin': voice.begin(*more)
        elif what == 'calls': voice.calls(more[0]); voice.until(more[1])
        elif what == 'end': b = voice.end(); out.write(struct.pack('<I', len(b)) + b); out.flush()


class Speaker:
    """`Voice` in a process of its own. Only the same tools write to it and read from it. When it fails (`dead`) a show goes on without sounds."""
    RATE = RATE; dead = False

    def __init__(self, words, begun, battle=None):
        """``words``: the game and its discs. ``battle``: its number, for its song."""
        self.p = subprocess.Popen([sys.executable, '-B', os.path.abspath(__file__), *words, '--speak'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, **QUIET); self.tell('battle', begun, song_of(words[0], battle))

    def tell(self, *what):
        try: pickle.dump(what, self.p.stdin, 5); self.p.stdin.flush()
        except OSError: self.dead = True

    def begin(self, music=False): self.tell('begin', music)
    def calls(self, calls, blank): self.tell('calls', calls, blank)

    def end(self):
        self.tell('end'); head = b'' if self.dead else self.p.stdout.read(4)
        if len(head) < 4: self.dead = True; return b''
        return self.p.stdout.read(struct.unpack('<I', head)[0])

    def close(self):
        self.p.kill(); self.p.wait()
        for f in (self.p.stdin, self.p.stdout):
            try: f.close()
            except OSError: pass


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('game', choices=('ff7', 'ff8', 'ff9')); ap.add_argument('disc', nargs='+')
    ap.add_argument('--speak', action='store_true'); a = ap.parse_args(); speak(a.game, a.disc) if a.speak else ap.print_help()
