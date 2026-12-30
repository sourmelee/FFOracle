#!/usr/bin/env python3
"""A PlayStation small enough to run a whole part of a game, such as a battle, and look at its pictures: the processor (`r3000.py`) with the geometry unit (`gte.py`), the
picture chip (`psx_gpu.py`), and the console's own routines and the maker's libraries as far as a game's show needs them.

  from psx_console import Console, Pause
  c = Console({'LoadImage': 0x80044000, 'DrawOTag': 0x8004433C, ...}); c.m.load(...); c.m.call(address)

The addresses of the library routines differ in every program; give those that it calls (`NAMES`). A picture list handed to DrawOTag is painted at once; `c.blind` skips the
painting but keeps the picture memory right, to run quickly to a moment. `c.rows()` is what the television shows. Sound, controllers and discs are the game's own matter:
hooks of the user of this class. Left out: real time (a program waits for VSync, which only counts), interrupts, the sound chip.
"""
import base64
import hashlib
import json
import os
import queue
import struct
import sys
import threading
import zlib
from array import array
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from psx_gpu import Gpu
from r3000 import GO_ON, M, Machine, Pause, Refused

#: routines of the libraries that `Console` stands in for; 'nothing' takes a list of routines that need not do anything
NAMES = ('LoadImage', 'StoreImage', 'MoveImage', 'ClearImage', 'DrawOTag', 'DrawPrim', 'PutDrawEnv', 'PutDispEnv', 'ClearOTag', 'ClearOTagR', 'nothing')


def png(path, w, h, rgb):
    raw = b''.join(b'\0' + rgb[3 * w * i:3 * w * (i + 1)] for i in range(h)); part = lambda k, d: struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d))
    with open(path, 'wb') as f: f.write(b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>2I5B', w, h, 8, 2, 0, 0, 0)) + part(b'IDAT', zlib.compress(raw)) + part(b'IEND', b''))


class Console:
    def __init__(self, library, say=None):
        self.m = Machine(); self.gpu = Gpu(); self.say = say or (lambda *a: None); self.seed = 1; self.shown = self.drawn = (0, 0, 320, 240); self.pieces = 0; self.odd = set(); H = self.m.hooks
        for name, at in library.items():
            if name == 'nothing':
                for a in at: H[a] = lambda m: 0
            else: H[at] = getattr(self, '_' + name)
        for table in (0xA0, 0xB0, 0xC0): H[table] = self._bios(table)

    @property
    def blind(self): return self.gpu.blind

    @blind.setter
    def blind(self, v): self.gpu.blind = bool(v)

    def inside(self, address, *args):
        """A routine called from a hook, in the middle of another: everything is as before afterwards."""
        m = self.m; keep = list(m.r), m.hi, m.lo, m.stack; m.stack = m.r[29] - 0x100 & M
        try: return m.call(address, *args)
        finally: m.r[:] = keep[0]; m.hi, m.lo, m.stack = keep[1:]

    # -- the libraries ------------------------------------------------------------------------------------------------------------------------
    def _rect(self, a): return struct.unpack('<4h', self.m.bytes(a, 8))

    def _LoadImage(self, m): r = self._rect(m.r[4]); self.gpu.put(*r, m.bytes(m.r[5], 2 * r[2] * r[3])) if r[2] > 0 and r[3] > 0 else None; return 0
    def _StoreImage(self, m): m.write(m.r[5], self.gpu.get(*self._rect(m.r[4]))); return 0
    def _MoveImage(self, m): self.gpu.move(*self._rect(m.r[4]), m.r[5], m.r[6]); return 0
    def _ClearImage(self, m): self.gpu.fill(*self._rect(m.r[4]), m.r[5] & 255 | (m.r[6] & 255) << 8 | (m.r[7] & 255) << 16); return 0

    def _PutDrawEnv(self, m):
        a, g = m.r[4], self.gpu; x, y, w, h, ox, oy = struct.unpack('<6h', m.bytes(a, 12)); page = m._get(a + 20, 2); _dither, _on, back, r, green, b = m.bytes(a + 22, 6)
        g.area = (x, y, x + w - 1, y + h - 1); g.offset = (ox, oy); g.page = page; g.window = 0; self.drawn = (x, y, w, h)
        if back: g.fill(x, y, w, h, r | green << 8 | b << 16)
        return a

    def _PutDispEnv(self, m): self.shown = self._rect(m.r[4]); return m.r[4]

    def _ClearOTag(self, m, step=4):
        p, n = m.r[4], m.r[5]; v = [(p + 4 * i + step) & 0xFFFFFF for i in range(n)]; v[-1 if step > 0 else 0] = 0xFFFFFF; m.write(p, struct.pack('<%dI' % n, *v)); return p

    def _ClearOTagR(self, m): return self._ClearOTag(m, -4)

    def _DrawOTag(self, m):
        p = m.r[4] & 0xFFFFFF; n = self.pieces = 0; w = m.w; send = self.gpu.send
        while p != 0xFFFFFF and p:                                                                          # 0: a list that was never begun
            i = (p & 0x1FFFFF) >> 2; v = w[i]; k = v >> 24
            if k: send(w[i + 1:i + 1 + k].tolist()); self.pieces += 1
            p = v & 0xFFFFFF; n += 1
            if n > 1 << 18: raise Refused('a picture list without an end')
        return 0

    def _DrawPrim(self, m): a = m.r[4]; self.gpu.send(list(struct.unpack('<%dI' % (m._get(a, 4) >> 24), m.bytes(a + 4, 4 * (m._get(a, 4) >> 24))))); return 0

    # -- the console's own routines -------------------------------------------------------------------------------------------------------------
    def _bios(self, table):
        def f(m):
            n = m.r[9]; a, b, c = m.r[4:7]
            if table == 0xA0:
                if n == 0x2F: self.seed = self.seed * 0x41C64E6D + 0x3039 & M; return self.seed >> 16 & 0x7FFF
                if n == 0x30: self.seed = a; return 0
                if n in (0x27, 0x2A): m.write(*((b, m.bytes(a, c)) if n == 0x27 else (a, m.bytes(b, c)))); return b if n == 0x27 else a
                if n == 0x28: m.write(a, bytes(b)); return a
                if n == 0x2B: m.write(a, bytes([b & 255]) * c); return a
                if n == 0x1B: return m.bytes(a, 1024).index(0)
                if n in (0x19, 0x17): s, t = (m.bytes(q, 1024).split(b'\0')[0] for q in (a, b)); return m.write(a, t + b'\0') or a if n == 0x19 else (s > t) - (s < t)
                if n == 0x3F: self.say('printf', m.bytes(a, 80).split(b'\0')[0]); return 0
            if (table, n) not in self.odd: self.odd.add((table, n)); self.say('routine %X:%02X of the console' % (table, n), hex(a), hex(b))
            return 1 if table == 0xB0 and n in (8, 0xB) else 0                                          # an event is opened, and has come
        return f

    # -- to keep a moment -----------------------------------------------------------------------------------------------------------------------
    def state(self): g = self.gpu; return self.m.state(), g.v[:], g.area, g.offset, g.page, g.window, g.mark, self.seed, self.shown, self.drawn

    def restore(self, s): g = self.gpu; self.m.restore(s[0]); g.v[:] = s[1]; g.forget(); g.area, g.offset, g.page, g.window, g.mark, self.seed, self.shown, self.drawn = s[2:]

    def listen(self, routines):
        """Writes down in `calls` what a program asks of its sound routines, so that `psx_voice.py` can ask the same of them beside a sound chip: (blank, routine, arguments, [(address, bytes)]) with what
        the arguments point to. ``routines``: address -> how much stands there: a number of bytes, 'bank' (waves with a head: AKAO, length at 14h), 'set' (length at 10h), 'size' (the second argument says it), 0; or a function of the machine that
        gives the pieces. A routine that has a hook keeps it."""
        self.calls = []; H = self.m.hooks
        def ear(a, much, before):
            def f(m):
                args = m.r[4:8]; at = args[0]; n = much
                if callable(much): pieces = much(m)
                else:
                    if not 0x80010000 <= at < 0x80200000: n = 0
                    elif n == 'size': n = args[1]
                    elif n in ('bank', 'set'): n = 0x40 + 16 * m._get(at + 0x1C, 4) + m._get(at + (0x14 if n == 'bank' else 0x10), 4) if m.bytes(at, 4) == b'AKAO' else 0
                    pieces = [(at, m.bytes(at, min(n, 0x80200000 - at, 0x80000)))] if n else []
                self.calls.append((self.clock, a, args, pieces)); return before(m) if before else GO_ON
            return f
        for a, much in routines.items(): H[a] = ear(a, much, H.get(a))

    def rows(self): """(across, down, RGB) of the part that was painted last."""; x, y, w, h = self.drawn; return w, h, self.gpu.rows(x, y, w, h)


def packed(x):
    """Numbers, words, bytes, dots, and lists, tuples and dictionaries of them as something JSON can hold; `unpacked` makes them again."""
    if isinstance(x, (bytes, bytearray)): return {'b': base64.b64encode(x).decode()}
    if isinstance(x, array): return {'a': x.typecode, 'b': base64.b64encode(x.tobytes()).decode()}
    if isinstance(x, tuple): return {'t': [packed(v) for v in x]}
    if isinstance(x, list): return [packed(v) for v in x]
    if isinstance(x, dict): return {'d': [[packed(k), packed(v)] for k, v in x.items()]}
    if x is None or isinstance(x, (bool, int, float, str)): return x
    raise TypeError(type(x).__name__)


def unpacked(x):
    if isinstance(x, list): return [unpacked(v) for v in x]
    if not isinstance(x, dict): return x
    if 'a' in x: v = array(x['a']); v.frombytes(base64.b64decode(x['b'])); return v
    if 'b' in x: return base64.b64decode(x['b'])
    if 't' in x: return tuple(unpacked(v) for v in x['t'])
    return {unpacked(k): unpacked(v) for k, v in x['d']}


class Shelf:
    """A folder where the moment a battle has begun is kept, so that the next time it is only read: one file for each battle, party and disc, the oldest go when there are more than `most`. What it holds is
    memory of the player's own game: it is for the computer it was made on."""
    def __init__(self, folder, about, most=40):
        self.folder, self.most = folder, most; here = os.path.dirname(os.path.abspath(__file__)); own = b''.join(open(os.path.join(here, f), 'rb').read() for f in sorted(os.listdir(here)) if f in ('psx_console.py', 'psx_gpu.py', 'r3000.py', 'gte.py') or f == os.path.basename(sys.argv[0]))
        self.about = [about, hashlib.sha1(own).hexdigest()]                                                 # another disc or another bench: other files

    def path(self, wanted): return os.path.join(self.folder, hashlib.sha1(json.dumps([self.about, wanted]).encode()).hexdigest() + '.stage')

    def find(self, make, wanted):
        """The stage as it was kept, or None. Everything but the console's memory is made anew; the program itself does not run for it."""
        try:
            with open(self.path(wanted), 'rb') as f: k = json.loads(zlib.decompress(f.read()))
            facts, state = unpacked(k['facts']), unpacked(k['state'])
        except (OSError, ValueError, KeyError, zlib.error): return None
        run = Machine.call; Machine.call = lambda *a, **k: 0
        try: stage = make(ready=False)
        finally: Machine.call = run
        vars(stage).update(facts); stage.restore(state); os.utime(self.path(wanted)); return stage, state

    def keep(self, stage, state, wanted):
        facts = {}
        for k, v in vars(stage).items():
            try: facts[k] = packed(v)
            except TypeError: pass
        try:
            os.makedirs(self.folder, exist_ok=True); path = self.path(wanted); part = '%s.%d' % (path, os.getpid())
            with open(part, 'wb') as f: f.write(zlib.compress(json.dumps({'facts': {'d': [[k, v] for k, v in facts.items()]}, 'state': packed(state)}).encode(), 1))
            os.replace(part, path); old = sorted((os.path.join(self.folder, f) for f in os.listdir(self.folder) if f.endswith('.stage')), key=os.path.getmtime)
            for f in old[:-self.most]: os.remove(f)
        except OSError: pass                                                                                # no room, no right to write: it is only slower


RECORD = struct.Struct('<cIIHHI')                              # what `serve` writes before each piece: kind, number of the picture, blanks of the television since the order, across, down, bytes that follow


def serve(begin, run, lines=None, out=None, painters=None, shelf=None, voice=None):
    """Shows orders for another program, one after the other: reads a line of JSON for each from ``lines`` {"id", "battle", "party", "hardy", "kind", "number", "user", "at", "every", "limit", "windows" (names, HP and numbers, where a stage leaves them out by itself), "sound", "music" (the battle's song under the sounds)} and writes
    records: b'B' the battle has begun (with the id), b'S' something that happens, in words, b'P' a picture (RGB, packed with zlib), b'W' its sound (two channels of 16 bits, `across` a second, not packed; before the end), b'E' the end with what was read and which sounds were asked for
    (JSON), b'X' why it stopped. A new line ends the show before it. ``begin(battle, party, hardy)`` makes a stage, ``run(stage, state, kind, number, user, at, painted, limit)`` yields its pictures.
    ``painters``: how many processes paint (`psx_paint.py`); by itself all of the computer's cores but one, four at most. 0: this one paints too. ``shelf``: a `Shelf` for the moments when battles have begun; `begin` then takes ``ready=False`` too. ``voice``: the words that start `psx_voice.py` for these discs."""
    from psx_paint import Painters, Recorder
    from psx_voice import Speaker
    speaker = None
    cores = os.cpu_count() or 1; n = min(4, cores - 1) if painters is None else painters; pool = Painters(n) if n else None; room = threading.Semaphore(3 * n + 3); ready = queue.Queue(); gone = []
    lines = lines or sys.stdin; out = out or sys.stdout.buffer; stage = state = key = None; waiting = queue.Queue()

    def write():
        """What is ready goes out in the order it was asked for; a picture is waited for."""
        while True:
            k, show, head, b = ready.get()
            try:
                if k is not None: head[3:] = pool.take(k); b = head.pop(); room.release()
                if show is None: return
                if show == shows[0]: out.write(RECORD.pack(*head, len(b)) + b); out.flush()
            except Exception as e: gone.append(e); room.release()
    shows = [0]; writer = threading.Thread(target=write, daemon=True); writer.start()
    def send(kind, number=0, clock=0, w=0, h=0, b=b'', by=None): ready.put((by, shows[0], [kind, number, clock, w, h], b))
    def listen():
        for line in lines:
            if line.strip(): waiting.put(json.loads(line))
        waiting.put(None)
    threading.Thread(target=listen, daemon=True).start()
    try:
        while not gone:
            q = waiting.get()
            while q and not waiting.empty():                                                                # only the last order counts, if several wait
                later = waiting.get()
                if later is None: waiting.put(None); break
                q = later
            if q is None: return
            every = max(1, q.get('every', 1)); f = 0; shows[0] += 1
            try:
                wanted = q['battle'], tuple(q['party']), q.get('hardy', True)
                if wanted != key:
                    key = None; found = shelf.find(lambda **k: begin(*wanted, **k), wanted) if shelf else None
                    if found: stage, state = found
                    else:
                        stage = begin(*wanted); state = stage.state()
                        if shelf: shelf.keep(stage, state, wanted)
                    key = wanted
                    if speaker: speaker.close(); speaker = None
                    if pool: stage.gpu = Recorder(stage.gpu)
                send(b'B', q.get('id', 0)); start = None; heard = 0; sound = q.get('sound') and voice
                if sound and (speaker is None or speaker.dead): speaker = Speaker(voice, stage.begun, wanted[0])
                if sound: speaker.begin(bool(q.get('music')))
                if hasattr(stage, 'menu'): stage.menu = bool(q.get('windows'))
                if pool: stage.restore(state); pool.begin(stage.gpu)
                for f, s in run(stage, state, q['kind'], q['number'], q.get('user', 0), q.get('at'), lambda f: f % every == 0, q.get('limit', 3000)):
                    start = s.clock if start is None else start
                    if sound: speaker.calls([(c[0] - start, *c[1:]) for c in s.calls[heard:]], s.clock - start); heard = len(s.calls)
                    for words in s.tell(): send(b'S', f, s.clock - start, b=words.encode())
                    if pool:
                        if f % every == 0: room.acquire()
                        by = pool.picture(s.gpu, s.drawn, f % every == 0)
                        if by is not None: send(b'P', f, s.clock - start, by=by)
                    elif f % every == 0: w, h, rgb = s.rows(); send(b'P', f, s.clock - start, w, h, zlib.compress(rgb, 1))
                    if gone or not waiting.empty() and waiting.queue[0] is not None: break
                else:
                    if sound and start is not None:
                        b = speaker.end()
                        if b: send(b'W', 0, 0, speaker.RATE, 2, b)
                send(b'E', f, b=json.dumps({'reads': stage.reads, 'sounds': stage.sounds}).encode())
            except Exception as e: send(b'X', f, b=('%s: %s' % (type(e).__name__, e)).encode())
    finally:
        ready.put((None, None, [], b'')); writer.join(20)
        if pool: pool.close()
        if speaker: speaker.close()
