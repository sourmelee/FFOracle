#!/usr/bin/env python3
"""The picture programs (shaders) of an Android Pixel Remaster, which come as text, and a small machine that runs them. Page: docs/games/pr-effects.md.

  python3 -B tools/pr_shader.py ANDROID_FOLDER                          every program with its words and variants
  python3 -B tools/pr_shader.py ANDROID_FOLDER Last/LastEffectMaster 7  the text of one variant (the user's own file, printed only: keep it local)
  python3 -B tools/pr_shader.py ANDROID_FOLDER --check                  the picture program of the effects as written out in tools/pr_effect_play.py beside every variant of the text, on made-up inputs

Standard library only, read-only."""
import argparse, glob, math, os, random, re, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pr_bundle  # noqa: E402

GLES3 = 9


def shaders(folder):
    """{name: shader} of the bundle that holds the game's own picture programs."""
    path = next(iter(glob.glob(os.path.join(glob.escape(folder), 'assets', 'assetpack', 'shaders_assets_all*')) + glob.glob(os.path.join(glob.escape(folder), '*', 'StreamingAssets', 'aa', 'StandaloneWindows64', 'shaders_assets_all*'))), None)
    if path is None: raise FileNotFoundError('no shaders_assets_all in ' + str(folder))
    b = pr_bundle.Bundle(path); out = {}
    for i, kind in b.objects.items():
        if kind == 48: v = b.read(i); out[v['m_ParsedForm']['m_Name']] = v
    return out


def variants(v, platform=GLES3):
    """[(words that are switched on, text)] of a shader; the empty halves of the pairs are left out."""
    k = list(v['platforms']).index(platform); first = lambda x: x[0] if isinstance(x, (list, tuple)) else x; at, packed, size = (first(v[n][k]) for n in ('offsets', 'compressedLengths', 'decompressedLengths')); raw = pr_bundle.lz4(bytes(v['compressedBlob'])[at:at + packed], size); out = []
    def words(p):
        n, = struct.unpack_from('<i', raw, p); p += 4; w = []
        for _ in range(n): l, = struct.unpack_from('<i', raw, p); w.append(raw[p + 4:p + 4 + l].decode()); p = p + 4 + l + 3 & ~3
        return w, p
    for j in range(struct.unpack_from('<i', raw)[0]):
        p = struct.unpack_from('<3i', raw, 4 + 12 * j)[0]; a, p = words(p + 24); b, p = words(p); n, = struct.unpack_from('<i', raw, p); text = raw[p + 4:p + 4 + n].decode()
        if text: out.append((frozenset(a + b), text))
    return out


# ------------------------------------------------------------------ a small machine for such a text
class V(tuple):
    """A row of numbers that reckons number by number."""
    def _with(self, o, f): return V(f(a, b) for a, b in zip(self, o)) if isinstance(o, tuple) else V(f(a, o) for a in self)
    def __add__(self, o): return self._with(o, lambda a, b: a + b)
    def __sub__(self, o): return self._with(o, lambda a, b: a - b)
    def __mul__(self, o): return self._with(o, lambda a, b: a * b)
    def __truediv__(self, o): return self._with(o, lambda a, b: a / b if b else math.copysign(math.inf, a) if a else math.nan)
    __radd__, __rmul__ = __add__, __mul__
    def __rsub__(self, o): return V(o - a for a in self)
    def __neg__(self): return V(-a for a in self)


class Num(float):
    """A number that may be divided by nothing, as a picture chip does."""
    def __add__(self, o): return o + self if isinstance(o, tuple) else Num(float(self) + float(o))
    def __mul__(self, o): return o * self if isinstance(o, tuple) else Num(float(self) * float(o))
    def __sub__(self, o): return V(float(self) - a for a in o) if isinstance(o, tuple) else Num(float(self) - float(o))
    def __truediv__(self, o): a, b = float(self), float(o); return Num(a / b if b else math.copysign(math.inf, a) if a else math.nan)
    __radd__, __rmul__ = __add__, __mul__
    def __rsub__(self, o): return Num(float(o) - float(self))
    def __rtruediv__(self, o): return Num(float(o)).__truediv__(self)
    def __neg__(self): return Num(-float(self))


def pick(v, bits): i = ['xyzw'.index(b) for b in bits]; return Num(v[i[0]]) if len(i) == 1 else V(v[k] for k in i)


def store(e, name, bits, value):
    v = list(e.get(name, (0.0,) * 4)); value = value if isinstance(value, tuple) else (value,) * len(bits)
    for b, x in zip(bits, value): v['xyzw'.index(b)] = float(x)
    e[name] = V(v)


def row(*a):
    out = []
    for x in a: out += list(x) if isinstance(x, tuple) else [x]
    return out


def each(f): return lambda *a: V(f(*(x[k] if isinstance(x, tuple) else x for x in a)) for k in range(next(len(x) for x in a if isinstance(x, tuple)))) if any(isinstance(x, tuple) for x in a) else Num(f(*a))
def least(a, b): return b if a != a else a if b != b else min(a, b)
def most(a, b): return b if a != a else a if b != b else max(a, b)


def vec(n): return lambda *a: (lambda q: V(q * n if len(q) == 1 else q[:n]))(row(*a))


TOOLS = {'V': V, 'Num': Num, 'pick': pick, 'vec2': vec(2), 'vec3': vec(3), 'vec4': vec(4), 'ivec2': lambda *a: V(int(x) for x in vec(2)(*a)), 'float': lambda x: Num(float(x)), 'int': int, 'fract': each(lambda x: x - math.floor(x)), 'floor': each(lambda x: float(math.floor(x))), 'ceil': each(lambda x: float(math.ceil(x))), 'trunc': each(lambda x: float(math.trunc(x))), 'abs': each(abs),
         'min': each(least), 'max': each(most), 'clamp': each(lambda x, a, b: least(most(x, a), b)), 'sqrt': each(math.sqrt), 'sin': each(math.sin), 'cos': each(math.cos), 'dot': lambda a, b: Num(sum(x * y for x, y in zip(a, b))), 'exp2': each(lambda x: 2 ** x), 'log2': each(math.log2)}


def machine(text):
    """``run(numbers, look, uv, tint, clock)`` of the part of a text that colours a dot: (r, g, b, alpha), or None for a dot that is thrown away."""
    part = text[text.index('#ifdef FRAGMENT'):]; body = part[part.index('void main()'):]; kinds = {n: k for k, n in re.findall(r'uniform\s+(?:mediump |highp |lowp )?(\w+)\s+(\w+);', part)}; wide = {n: {'vec4': 4, 'vec3': 3, 'vec2': 2}.get(k, 1) for k, n in re.findall(r'^\s*(?:mediump |highp )?(vec4|vec3|vec2|float|int|bool)\s+(u_\w+);', part, re.M)}
    lines, skip = [], None
    for x in body.splitlines()[2:]:
        x = x.strip()
        if x.startswith('#ifdef'): skip = True
        elif x.startswith('#else'): skip = False
        elif x.startswith('#endif'): skip = None
        elif skip is not True and x and x not in '{}' and x != 'return;': lines.append(x)
    def spoken(x):
        x = x.replace('&&', ' and ').replace('||', ' or '); x = re.sub(r'!!\((.*)\)', r'bool(\1)', x); x = re.sub(r'texture\((\w+), ', r'look("\1", ', x)
        while '?' in x:
            m = re.search(r'([^=?(]+|\([^()]*\))\s*\?\s*([^:]+)\s*:\s*(.+)$', x); x = x[:m.start()] + '((%s) if (%s) else (%s))' % (m.group(2), m.group(1), m.group(3))
        x = re.sub(r'\b((?:u_xlat|vs_|_|SV_|g_|phase)\w*)\.([xyzw]{1,4})\b', r'pick(e["\1"],"\2")', x); x = re.sub(r'(look\("\w+", (?:[^()]|\([^()]*\))*\))\.([xyzw]{1,4})\b', r'pick(\1,"\2")', x); return re.sub(r'(?<!["\w])((?:u_xlat|vs_|_|SV_|g_|phase)\w*)\b(?!")', r'e["\1"]', x)
    code = ['def run(e, look):']
    for x in lines:
        m = re.match(r'if\((\w+)\)\{discard;\}', x)
        if m: code.append(' if e["%s"]: return None' % m.group(1)); continue
        m = re.match(r'(\w+)(?:\.([xyzw]+))? = (.*);$', x)
        if not m: raise ValueError('not understood: ' + x)
        name, bits, right = m.groups(); wide.setdefault(name, 4); code.append(' store(e, "%s", "%s", %s)' % (name, bits, spoken(right)) if bits else ' e["%s"] = %s' % (name, spoken(right)))
    code.append(' return e["SV_Target0"]'); space = {**TOOLS, 'store': store}; exec('\n'.join(code), space)
    def go(n, c, look, uv, tint, clock, more=None):
        e = {k: V((0.0,) * w) if w > 1 else Num(0) for k, w in wide.items()}; e['vs_TEXCOORD0'], e['vs_COLOR0'], e['SV_Target0'] = V(uv), V(tint), V((0.0,) * 4); e['_Time'] = e['g_Time'] = V((clock / 20, clock, 2 * clock, 3 * clock)); e.update({k: V(v) for k, v in (more or {}).items()})
        for k, kind in kinds.items():
            if kind != 'sampler2D' and k not in e: e[k] = V(c[k]) if kind == 'vec4' else int(n[k]) if kind == 'int' else Num(n[k])
        return space['run'](e, lambda name, at: V(look(name, *at)))
    return go


NUMBERS = ('_TileX _TileY _BaseOffsetX _BaseOffsetY _BaseScrollX _BaseScrollY _MTileX _MTileY _MOffsetX _MOffsetY _MaskScrollX _MaskScrollY _NTileX _NTileY _NOffsetX _NOffsetY _NoiseScale _NoiseScrollX _NoiseScrollY _Emission _AEmission _AlphaEdgeMin _AlphaEdgeMax '
           '_CutOffThreshold _Edge _DissolveOffset _ElapsedSec _Rspeed _GradientTexSpeed _GradientTexBlend').split()


def check(folder, tries=200, seed=1):
    """(variants, dots, dots that differ by more than a thousandth, words never met) of the effects' picture program beside ``pr_effect_play.dot``."""
    import pr_effect_play as P
    r = random.Random(seed); count = dots = bad = 0; seen = set(); worst = 0.0
    def look(name, u, v): a = math.sin(12.9898 * u + 78.233 * v + len(name)); return tuple(abs(math.sin(a * k)) for k in (1.3, 2.1, 3.7, 4.9))
    for keys, text in variants(shaders(folder)['Last/LastEffectMaster']):
        run = machine(text); count += 1; seen |= keys; flips = '_FlipX' in text
        for _ in range(tries):
            n = {k: r.uniform(-1, 1.5) for k in NUMBERS}; n['_Edge'], n['_CutOffThreshold'] = r.uniform(.1, 1), r.uniform(0, .5); n['_AlphaEdgeMax'] = n['_AlphaEdgeMin'] + r.uniform(.1, 1); n['_AEmission'], n['_Emission'] = r.uniform(0, 1), r.uniform(0, 1)
            n.update(_BuiltInTime=r.randint(0, 1), _PixelScale=r.choice((8, 16, 32)), _ColorReductionLevel=r.randint(2, 9), _AlphaReductionLevel=r.randint(2, 9), _FlipX=float(r.randint(0, 1) if flips else 0)); c = {k: tuple(r.random() for _ in range(4)) for k in ('_GradientWhiteColor', '_GradientBlackColor', '_AlphaEdgeColor', '_GradientTexBase')}
            uv, tint, clock = (r.random(), r.random()), tuple(r.uniform(.02, 1) for _ in range(4)), r.uniform(0, 5); a, b = run(n, c, look, uv, tint, clock), P.dot(keys, n, c, look, uv, tint, clock); dots += 1
            if a is not None and any(x != x for x in a): continue                              # nothing divided by nothing, in the very middle of a ring
            if (a is None) != (b is None): bad += 1; continue
            if a is None: continue
            d = max(abs(x - y) for x, y in zip(a, b)); worst = max(worst, d); bad += not d < 1e-3
    return count, dots, bad, worst, sorted(seen)


def check_figures(folder, tries=200, seed=1):
    """The same for ``pr_effect_play.figure`` beside the two plain variants of Last/LastSpriteMaster: (variants, dots, dots that differ, largest difference)."""
    import pr_effect_play as P
    r = random.Random(seed); count = dots = bad = 0; worst = 0.0
    def look(name, u, v): a = math.sin(3.9 * u + 7.2 * v); return tuple(abs(math.sin(a * k)) for k in (1.3, 2.1, 3.7, 4.9))
    for keys, text in variants(shaders(folder)['Last/LastSpriteMaster']):
        if keys not in (frozenset(), frozenset({'IS_ADDITION'})): continue
        run = machine(text); count += 1
        for _ in range(tries):
            n = {k: r.uniform(0, 1.5) for k in P.PLAIN}; n['_MosaicWidth'], n['_MosaicHeight'], n['_MosaicBlock'], n['_ColorStepVertical'], n['_HollowOut'] = r.uniform(8, 128), r.uniform(8, 128), float(r.randint(4, 64)), r.uniform(.3, 1.2), r.choice((0, 0, .1)); c = {k: tuple(r.random() for _ in range(4)) for k in ('_Color1', '_Color2', '_FadeColor1', '_FadeColor2', '_TintColor')}
            uv, clock = (r.random(), r.random()), r.uniform(0, 5); a, b = run(n, c, look, uv, (1, 1, 1, 1), clock), P.figure(bool(keys), n, c, look, uv, clock); dots += 1
            if (a is None) != (b is None): bad += 1; continue
            if a is None: continue
            d = max(abs(x - y) for x, y in zip(a, b)); worst = max(worst, d); bad += not d < 1e-3
    return count, dots, bad, worst


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('folder'); a.add_argument('name', nargs='?'); a.add_argument('number', nargs='?', type=int); a.add_argument('--check', action='store_true'); a.add_argument('--tries', type=int, default=200); a = a.parse_args()
    if a.check: n, d, bad, worst, words = check(a.folder, a.tries); print('%d variants, %d dots, %d differ (the largest difference %.2g)' % (n, d, bad, worst)); print('words met: ' + ' '.join(words)); m, d, off, worst = check_figures(a.folder, a.tries * 10); print('the figures: %d variants, %d dots, %d differ (the largest difference %.2g)' % (m, d, off, worst)); return 1 if bad or off else 0
    S = shaders(a.folder)
    if a.name is None:
        for n, v in sorted(S.items()): w = variants(v); print('%-48s %4d variants  %s' % (n, len(w), ' '.join(sorted(set().union(*(k for k, _ in w))))))
        return 0
    w = variants(S[a.name])
    if a.number is None:
        for i, (k, t) in enumerate(w): print('%4d  %6d letters  %s' % (i, len(t), ' '.join(sorted(k))))
    else: print(w[a.number][1])


if __name__ == '__main__': sys.exit(main())
