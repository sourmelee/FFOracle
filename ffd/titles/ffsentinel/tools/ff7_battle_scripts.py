#!/usr/bin/env python3
"""Scripts that move the fighters and the camera in battles of Final Fantasy VII for PlayStation.

  python3 -B tools/ff7_battle_scripts.py DISC --check              # every script of every figure and of the three camera files
  python3 -B tools/ff7_battle_scripts.py DISC --body CLOUD [--script 20]     # what a figure does, in words
  python3 -B tools/ff7_battle_scripts.py DISC --camera 0 12        # script 12 of camera file 0: three cameras, where each stands and looks

Every figure has 32 scripts (characters 74); the number is the motion of a command (ff7_rules.py --commands) or of an attack.
CAMDAT0, 1 and 2 are for one, two and three characters. Commands: data/ff7_battle_commands.json. Evidence: docs/games/ff7-psx-models.md.
"""
import argparse, collections, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff7_battle_models as M
import ff7_psx as F
from ff7_psx import u16, s16, u32
LANGUAGE = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'ff7_battle_commands.json'), encoding='utf-8'))
KINDS = {k: {int(c, 16): v for c, v in LANGUAGE[k]['commands'].items()} for k in ('motion', 'camera', 'look')}
ENDS = {'motion': (0xEE, 0xFF, 0xF1), 'camera': (0xFF,), 'look': (0xFF,)}
CAMERA_AT = 0x801A0000


def steps(kind, b, p, end=None):
    """[(place, code, operands)] of a script; it stops at its end, at ``end`` or at a code nobody knows (operands None)."""
    out = []; know = KINDS[kind]; end = len(b) if end is None else end
    while p < end:
        c = b[p]; at = p; p += 1
        if kind == 'motion' and c < 0x8E: out.append((at, c, [])); continue
        if c not in know: out.append((at, c, None)); break
        v = []
        for o in know[c]['operands']: v.append(b[p] if o == 'b' and p < len(b) else s16(b, p) if p + 1 < len(b) else 0); p += 1 if o == 'b' else 2
        out.append((at, c, v))
        if c in ENDS[kind] or c == 0xFE and v == [0xC0]: break
    return out, p


def words(kind, s): return ['%04X  %02X  %s' % (at, c, '?' if v is None else 'motion %d' % c if kind == 'motion' and c < 0x8E else KINDS[kind][c]['words'].format(*v)) for at, c, v in s]


def figure_scripts(body):
    """(scripts, scripts of its pictures): places in the settings; 0 none."""
    c = body.settings_bytes; small = [u32(c, 0x24 + 4 * i) for i in range(8)]; n = 0; low = min([x for x in small if x] or [len(c)]); out = []
    while 0x68 + 4 * n < low and 0x6C + 4 * n <= len(c): v = u32(c, 0x68 + 4 * n); out.append(v); low = min(low, v) if v else low; n += 1
    return out, small


class Cameras:
    def __init__(self, g, i):
        self.b = F.lzs(g.read('STAGE1/CAMDAT%d.LZS' % i)); b = self.b; self.at = [u32(b, 4 * k) - CAMERA_AT for k in range(4)]; self.count = (self.at[1] - self.at[0]) // 12

    def script(self, n, camera, look=False): return u32(self.b, self.at[look] + 12 * n + 4 * camera) - CAMERA_AT

    def first(self, camera, look=False): return u32(self.b, self.at[2 + look] + 4 * camera) - CAMERA_AT

    def all(self):
        out = {}
        for n in range(self.count):
            for k in range(3): out[self.script(n, k)] = 'camera'; out[self.script(n, k, True)] = 'look'
        for k in range(3): out[self.first(k)] = 'camera'; out[self.first(k, True)] = 'look'
        return out


def check(g):
    ok = True; total = commands = 0; bad = []; use = collections.Counter()
    for n in g.body_files():
        x = M.Body(F.lzs(g.read(n)), n[7:-4]); c = x.settings_bytes; a, small = figure_scripts(x); S = sorted({p for p in a if 0 < p < len(c)}); stop = min([p for p in small if p] or [len(c)])
        for p, e in zip(S, S[1:] + [stop if stop > S[-1] else len(c)]):
            q = p
            while q < e:                                  # behind a script's end up to 3 bytes, or a script that is reached by a jump only
                s, q = steps('motion', c, q, e); commands += len(s); use.update(k for _a, k, _v in s)
                if s[-1][2] is None or q > e: bad.append('%s %X' % (x.name, p)); break
                if e - q < 4: break
            total += 1
    print('%s %d scripts of figures, %d commands of %d kinds%s' % ('ok  ' if not bad else 'BAD ', total, commands, len(use), '' if not bad else ' (%d: %s)' % (len(bad), bad[:8]))); ok &= not bad
    for i in range(3):
        c = Cameras(g, i); a = c.all(); S = sorted(a); bad = []; n = 0; rest = 0
        for p, e in zip(S, S[1:] + [c.at[3]]):
            e = c.at[0] if p < c.at[0] < e else e; s, q = steps(a[p], c.b, p, e); n += len(s)
            if s[-1][2] is None or q > e: bad.append('%X' % p)
            elif e - q > 3: rest += 1
        print('%s camera file %d: %d scripts for %d orders, %d commands%s; %d followed by something nobody points at' % ('ok  ' if len(bad) < 2 else 'BAD ', i, len(S), c.count, n, '' if not bad else ' (without an end: %s)' % ', '.join(bad), rest)); ok &= len(bad) < 2
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('disc'); ap.add_argument('--check', action='store_true'); ap.add_argument('--body'); ap.add_argument('--script', type=int); ap.add_argument('--camera', nargs=2, type=int); a = ap.parse_args(); g = M.Game(a.disc)
    if a.check: sys.exit(0 if check(g) else 1)
    if a.body:
        x = g.body(a.body); s, _small = figure_scripts(x)
        for i, p in enumerate(s):
            if p and a.script in (None, i): print('script %d' % i); print('\n'.join('  ' + w for w in words('motion', steps('motion', x.settings_bytes, p)[0])))
    if a.camera:
        c = Cameras(g, a.camera[0])
        for k in range(3):
            for look in (False, True): kind = 'look' if look else 'camera'; print('camera %d %s' % (k, 'looks' if look else 'stands')); print('\n'.join('  ' + w for w in words(kind, steps(kind, c.b, c.script(a.camera[1], k, look))[0])))


if __name__ == '__main__': main()
