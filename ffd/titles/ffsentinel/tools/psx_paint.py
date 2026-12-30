#!/usr/bin/env python3
"""Paints the pictures of a PlayStation show in processes of their own, while the program that makes them runs on.

`Recorder` takes the place of the picture chip (`psx_gpu.Gpu`) in a `Console`: it keeps the picture memory and the settings right, paints nothing, and writes down what it is given. `Painters`
hands each picture to the next of several processes. Each of them follows the memory through every picture, but paints its own only.

That is right as long as a picture begins with a clean sheet and takes nothing out of one painted before. `Recorder.leans` tells when one does not: a sheet that is not wiped, a move or a
polygon that takes its dots out of a sheet. From there on one process paints everything; it goes back to a moment it has kept, paints the pictures that left something on a sheet (as a rule the last
two) and goes on, so what it shows is what one picture chip would have.

  python3 -B tools/psx_paint.py             its own test, no game needed
  python3 -B tools/psx_paint.py --paint     a painter: reads orders (pickle) from the standard input, writes pictures
"""
import os
import pickle
import struct
import subprocess
import sys
import zlib
from array import array
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from psx_gpu import WORDS, Gpu, s11

PICTURE = struct.Struct('<HHI')                                # across, down, bytes that follow (packed RGB); 0, 0: words that say why it stopped
KEPT = 24                                                      # a painter keeps the picture memory at every so many pictures
QUIET = {'creationflags': 0x08000000} if sys.platform == 'win32' else {}


def over(a, b): return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]
def covers(a, b): return a[0] <= b[0] and a[1] <= b[1] and a[0] + a[2] >= b[0] + b[2] and a[1] + a[3] >= b[1] + b[3]


class Recorder(Gpu):
    def __init__(self, gpu):
        self.v, self.area, self.offset, self.page, self.window, self.mark, self.unknown = gpu.v, gpu.area, gpu.offset, gpu.page, gpu.window, gpu.mark, gpu.unknown; self.wanted = True; self.forget(); self.begin()

    @property
    def blind(self): return True

    @blind.setter
    def blind(self, v): self.wanted = not v

    def begin(self):
        """A new show: nothing is written down yet and no sheet is known."""
        self.sheets = {}; self.number = 0; self._clear(); self.known = self.settings()                             # sheet -> the last picture that painted on it

    def _clear(self): self.log = []; self.words = None; self.wiped = []; self.taken = []; self.painted = set()
    def settings(self): return self.area, self.offset, self.page, self.window, self.mark

    def _note(self, *op):
        if self.settings() != self.known: self.log.append(('s', *self.settings())); self.words = None; self.known = self.settings()
        self.log.append(op); self.words = None

    # what the chip is given
    def put(self, x, y, w, h, b): b = bytes(b[:2 * w * h]); self._note('p', x, y, w, h, b); super().put(x, y, w, h, b)
    def fill(self, x, y, w, h, rgb): self._note('f', x, y, w, h, rgb); self.wiped.append((x, y, w, h)); super().fill(x, y, w, h, rgb)

    def move(self, x, y, w, h, to_x, to_y):
        self._note('m', x, y, w, h, to_x, to_y); self.taken.append((x, y, w, h)); b = Gpu.get(self, x, y, w, h); Gpu.put(self, to_x, to_y, w, h, b)

    def send(self, words):
        if self.words is None or self.settings() != self.known:
            if self.settings() != self.known: self.log.append(('s', *self.settings()))
            self.words = array('I'), array('I'); self.log.append(('w', *self.words))
        self.words[0].extend(words); self.words[1].append(len(words)); i, n = 0, len(words); take = self.taken
        while i < n:
            w = words[i]; c = w >> 24; k = WORDS[c]
            if not k:
                j = i + (3 if not c & 16 else 4); self.painted.add(self.area)
                while j < n and words[j] & 0xF000F000 != 0x50005000: j += 1
                i = j + 1; continue
            q = words[i:i + k]; i += k
            if len(q) < k: break
            if 0x20 <= c < 0x80:
                if c == 0x60 and not self.mark & 2: self._wipes(q)
                self.painted.add(self.area)
                if c & 0xE4 == 0x24: self.page = self.page & ~0x9FF | q[4 if not c & 16 else 5] >> 16 & 0x9FF; uv = q[2::3 if c & 16 else 2]; u = [a & 255 for a in uv]; v = [a >> 8 & 255 for a in uv]; self._dots(min(u), max(u), min(v), max(v)) if self.sheets else None
                elif c & 0xE4 == 0x64 and self.sheets: u, v = q[2] & 255, q[2] >> 8 & 255; e = q[3] if c >> 3 & 3 == 0 else 0x100010; self._dots(u, u + (e & 1023), v, v + (e >> 16 & 511))
            elif c == 2: x, y, wide, high = q[1] & 0x3F0, q[1] >> 16 & 511, (q[2] & 0x3FF) + 15 & ~15, q[2] >> 16 & 511; self.wiped.append((x, y, wide, high)); Gpu.fill(self, x, y, wide, high, w)
            elif c == 0x80:
                a = q[1] & 1023, q[1] >> 16 & 511, (q[3] - 1 & 1023) + 1, ((q[3] >> 16) - 1 & 511) + 1; take.append(a); Gpu.put(self, q[2] & 1023, q[2] >> 16 & 511, a[2], a[3], Gpu.get(self, *a))
            elif c == 0xE1: self.page = w & 0x3FFF
            elif c == 0xE2: self.window = w & 0xFFFFF
            elif c == 0xE3: self.area = (w & 1023, w >> 10 & 511) + self.area[2:]
            elif c == 0xE4: self.area = self.area[:2] + (w & 1023, w >> 10 & 511)
            elif c == 0xE5: self.offset = s11(w), s11(w >> 11)
            elif c == 0xE6: self.mark = w & 3
            elif c == 0xA0:
                x, y, wide, high = q[1] & 1023, q[1] >> 16 & 511, (q[2] - 1 & 1023) + 1, ((q[2] >> 16) - 1 & 511) + 1; m = (wide * high + 1) // 2; b = struct.pack('<%dI' % len(words[i:i + m]), *words[i:i + m]); i += m
                if len(b) >= 2 * wide * high: Gpu.put(self, x, y, wide, high, b)
            elif c not in (0, 1): self.unknown += 1
        self.known = self.settings()

    def _wipes(self, q):
        """A plain rectangle over the whole area makes a clean sheet too."""
        x0, y0, x1, y1 = self.area; x, y = s11(q[1]) + self.offset[0], s11(q[1] >> 16) + self.offset[1]; box = x, y, q[2] & 1023, q[2] >> 16 & 511
        if covers(box, (x0, y0, x1 - x0 + 1, y1 - y0 + 1)): self.wiped.append(box)

    def _dots(self, u0, u1, v0, v1):
        """A polygon or rectangle takes its dots from the present page: remembered when that page lies over a sheet."""
        page = self.page; deep = min(page >> 7 & 3, 2); x, y = (page & 15) * 64, (page >> 4 & 1) << 8; wide = 64 << deep
        if any(over((x, y, wide, 256), s) for s in self.sheets):
            if self.window or u1 > 255 or v1 > 255: self.taken.append((x, y, wide, 256))
            else: a = u0 >> 2 - deep; self.taken.append((x + a, y + v0, (u1 >> 2 - deep) - a + 1, v1 - v0 + 1))

    def take(self):
        """(An area of one dot is how programs turn painting off.) (what the picture was given; does it lean on one before?; the pictures that something on a sheet is left of), and the next begins."""
        used = {(x0, y0, x1 - x0 + 1, y1 - y0 + 1) for x0, y0, x1, y1 in self.painted if x1 >= x0 and y1 >= y0 and (x1, y1) != (x0, y0)}; old = set(self.sheets); left = sorted(set(self.sheets.values()))
        leans = any(not any(covers(w, s) for w in self.wiped) for s in used) or any(over(t, s) for t in self.taken for s in old); log = self.log
        for s in used: self.sheets[s] = self.number
        self.number += 1; self._clear(); return log, leans, left


def follow(gpu, log, paint):
    """Does to a chip what is written down; `paint`: the polygons too."""
    gpu.blind = not paint
    for op, *a in log:
        if op == 'w':
            words, i = a[0].tolist(), 0
            for n in a[1]: gpu.send(words[i:i + n]); i += n
        elif op == 'p': gpu.put(*a)
        elif op == 's': gpu.area, gpu.offset, gpu.page, gpu.window, gpu.mark = a
        elif op == 'f': gpu.fill(*a)
        else: gpu.move(*a)


class Painter:
    """What one of the processes does."""
    def __init__(self): self.gpu = Gpu(); self.kept = []; self.logs = []

    def moment(self): g = self.gpu; return g.v[:], (g.area, g.offset, g.page, g.window, g.mark)
    def back(self, k): g = self.gpu; g.v[:] = k[0]; g.forget(); g.area, g.offset, g.page, g.window, g.mark = k[1]

    def begin(self, dots, settings): v = array('H'); v.frombytes(dots); self.back((v, settings)); self.kept = [(0, self.moment())]; self.logs = []; self.n = 0

    def picture(self, log, paint, oldest):
        """`oldest`: the first picture that something on a sheet is left of; what it was given and the memory before it are kept."""
        if self.n and self.n % KEPT == 0 and self.logs is not None:
            self.kept.append((self.n, self.moment()))
            while len(self.kept) > 1 and self.kept[1][0] <= oldest: self.logs = self.logs[self.kept[1][0] - self.kept[0][0]:]; self.kept.pop(0)
        if self.logs is not None: self.logs.append(log)
        self.n += 1; follow(self.gpu, log, paint)

    def alone(self, left):
        """From here on this one paints everything; the pictures `left` once more, all of them painted."""
        first, k = self.kept[0]; self.back(k); logs, self.logs = self.logs, None
        if left and left[0] < first: raise ValueError('picture %d is not kept' % left[0])
        for i, log in enumerate(logs, first): follow(self.gpu, log, i in left)


def paint(into=None, out=None):
    into = into or sys.stdin.buffer; out = out or sys.stdout.buffer; p = Painter()
    while True:
        try: what, *a = pickle.load(into)
        except EOFError: return
        try:
            if what == 'begin': p.begin(*a)
            elif what == 'alone': p.alone(*a)
            else:
                log, how, sheet, oldest = a; p.picture(log, how, oldest)
                if sheet: b = zlib.compress(p.gpu.rows(*sheet), 1); out.write(PICTURE.pack(sheet[2], sheet[3], len(b)) + b); out.flush()
        except Exception as e: b = ('%s: %s' % (type(e).__name__, e)).encode(); out.write(PICTURE.pack(0, 0, len(b)) + b); out.flush()


class Painters:
    """`n` processes. `begin(recorder)` for a new show, `picture(recorder, sheet, wanted)` for each picture; `take(k)` waits for the next one of process k, in the order they were asked for."""
    def __init__(self, n):
        self.all = [subprocess.Popen([sys.executable, '-B', os.path.abspath(__file__), '--paint'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, **QUIET) for _ in range(n)]; self.turn = 0; self.alone = False

    def tell(self, k, *what): f = self.all[k].stdin; pickle.dump(what, f, 5); f.flush()

    def begin(self, r):
        r.begin(); dots = r.v.tobytes(); self.alone = False
        for k in range(len(self.all)): self.tell(k, 'begin', dots, r.settings())

    def picture(self, r, sheet, wanted=True):
        """The process that paints it, None when it is not wanted."""
        log, leans, left = r.take(); sheet = sheet if wanted else None; oldest = left[0] if left else r.number - 1
        if leans and not self.alone: self.alone = True; self.turn = 0; self.tell(0, 'alone', left)
        if self.alone: self.tell(0, 'picture', log, True, sheet, oldest); return 0 if wanted else None
        mine = self.turn if wanted else None
        for k in range(len(self.all)): self.tell(k, 'picture', log, k == mine, sheet if k == mine else None, oldest)
        if wanted: self.turn = (self.turn + 1) % len(self.all)
        return mine

    def take(self, k):
        f = self.all[k].stdout; head = f.read(PICTURE.size)
        if len(head) < PICTURE.size: raise RuntimeError('a painter has stopped')
        w, h, n = PICTURE.unpack(head); b = f.read(n)
        if not w: raise RuntimeError(b.decode())
        return w, h, b

    def close(self):
        for p in self.all:
            p.kill(); p.wait()
            for f in (p.stdin, p.stdout):
                try: f.close()
                except OSError: pass


def test():
    """Made-up pictures painted by one chip and by three processes: the same dots, with pictures that lean on one before and without."""
    import random
    xy = lambda x, y: x & 0xFFFF | (y & 0xFFFF) << 16; bad = 0
    for seed in range(6):
        r = random.Random(seed); one, rec = Gpu(), Recorder(Gpu()); dots = array('H', (r.getrandbits(16) for _ in range(256 * 256))); one.put(640, 0, 256, 256, dots.tobytes()); rec.put(640, 0, 256, 256, dots.tobytes()); p = Painters(3); p.begin(rec); want, asked = [], []
        for n in range(70):
            x0 = 160 * (n & 1); leans = 2 < seed < 5 and n > 30 and r.random() < .3; words = [0xE3000000 | x0, 0xE4000000 | x0 + 159 | 119 << 10, 0xE5000000 | x0]
            for g in (one, rec):
                if not (leans and n & 4): g.fill(x0, 0, 160, 120, 0x201000 * (n % 7))
                if n % 9 == 4: g.put(700 + n, 5, 8, 8, dots[n:n + 64].tobytes())
            for _ in range(12):
                if seed == 5 and n in (3, 60) and _ == 0:                                                       # a small sheet beside, painted once, is taken from much later
                    words += [0xE3000000 | 400, 0xE4000000 | 431 | 31 << 10, 0xE5000000, 0x02000000 | 0x40, 400, 32 | 32 << 16, 0x60AA5511, xy(405, 5), xy(20, 20)] if n == 3 else [0xE1000106, 0x64808080, xy(5, 5), 16 | 0 << 8, xy(32, 32)]
                    words += [0xE3000000 | x0, 0xE4000000 | x0 + 159 | 119 << 10, 0xE5000000 | x0]
                a = [xy(r.randrange(-20, 180), r.randrange(-20, 140)) for _ in range(4)]; page = 0x10A if not leans else 0x100 if x0 else 0x102
                words += r.choice(([0x28000000 | r.getrandbits(24), *a], [0x2A000000 | r.getrandbits(24), *a], [0x2C808080, a[0], 0, a[1], page << 16 | 60, a[2], 50 << 8, a[3], 50 << 8 | 60], [0x64808080, a[0], 0x0505, xy(16, 16)] if not leans else [0x60112233, a[0], xy(9, 9)]))
            one.send(list(words)); rec.send(list(words)); want.append(one.rows(x0, 0, 160, 120)); asked.append(p.picture(rec, (x0, 0, 160, 120)))
        got = [zlib.decompress(p.take(k)[2]) for k in asked]; wrong = [i for i, (a, b) in enumerate(zip(want, got)) if a != b]; bad += len(wrong); p.close()
        if wrong: print('seed %d: pictures %s differ, alone %s' % (seed, wrong[:9], p.alone))
        if p.alone != (seed > 2): bad += 1; print('seed %d: alone %s' % (seed, p.alone))
    print('ok' if not bad else 'NOT ok'); return not bad


if __name__ == '__main__':
    if '--paint' in sys.argv: paint()
    else: sys.exit(0 if test() else 1)
