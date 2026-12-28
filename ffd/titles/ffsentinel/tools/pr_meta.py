#!/usr/bin/env python3
"""Names that the program of a Pixel Remaster keeps: classes, methods, fields and the values of its enumerations (IL2CPP ``global-metadata.dat``, version 24). Page: docs/games/pr-engine.md.

  python3 -B tools/pr_meta.py GAME_FOLDER | global-metadata.dat                     how much there is
  python3 -B tools/pr_meta.py ... --enum MapConstants/ObjectType                    the values of an enumeration (part of a name lists what fits)
  python3 -B tools/pr_meta.py ... --class Last.Battle.BattleDamageCalculation       fields and methods of a class

Standard library only, read-only. The file has every name in the clear on Steam and Android; the code itself is in GameAssembly.dll or libil2cpp.so."""
import argparse, glob, os, struct, sys

HEAD = 'strlit strlitdata str events props methods pdef fdef defdata marsh params fields gparams gpc gcont nested ifaces vtm ifoff types'.split()


def find(path):
    """The metadata file of a game folder, or the file itself."""
    if os.path.isfile(path): return path
    m = glob.glob(os.path.join(glob.escape(path), '*_Data', 'il2cpp_data', 'Metadata', 'global-metadata.dat')) + glob.glob(os.path.join(glob.escape(path), 'assets', 'bin', 'Data', 'Managed', 'Metadata', 'global-metadata.dat'))
    if not m: raise FileNotFoundError('no global-metadata.dat in ' + path)
    return m[0]


class Names:
    def __init__(self, path):
        with open(find(path), 'rb') as f: b = self.b = f.read()
        magic, version = struct.unpack_from('<Ii', b)
        if magic != 0xFAB11BAF or version != 24: raise ValueError('no IL2CPP metadata of version 24')
        w = struct.unpack_from('<44i', b, 8); self.at = {n: (w[2 * i], w[2 * i + 1]) for i, n in enumerate(HEAD)}; images = w[2 * len(HEAD)], w[2 * len(HEAD) + 1]
        for n, size in (('types', 92), ('methods', 32), ('fields', 12), ('fdef', 12)):
            if self.at[n][1] % size: raise ValueError('%s: %d bytes are no rows of %d' % (n, self.at[n][1], size))
        o, n = self.at['types']; self.types = [struct.unpack_from('<17i8H2I', b, o + i) for i in range(0, n, 92)]
        o, n = self.at['nested']; nested = struct.unpack_from('<%di' % (n // 4), b, o); self.outer = {nested[t[13] + k]: i for i, t in enumerate(self.types) for k in range(t[21])}
        o, n = self.at['fdef']; self.defaults = {f: d for f, _t, d in struct.iter_unpack('<3i', b[o:o + n])}; self.images = []
        for i in range(images[0], images[0] + images[1], 40): nm, _a, first, count = struct.unpack_from('<4i', b, i); self.images.append((self.word(nm), first, count))
        self.full = {}; self.index = {}
        for i in range(len(self.types)): self.index.setdefault(self.name(i), i)

    def word(self, i): o = self.at['str'][0] + i; return self.b[o:self.b.index(0, o)].decode('utf8', 'replace')

    def name(self, i):
        if i not in self.full:
            t = self.types[i]; space = self.word(t[1]); self.full[i] = self.name(self.outer[i]) + '/' + self.word(t[0]) if i in self.outer else (space + '.' if space else '') + self.word(t[0])
        return self.full[i]

    def fields(self, i): o = self.at['fields'][0]; t = self.types[i]; return [self.word(struct.unpack_from('<i', self.b, o + 12 * (t[9] + k))[0]) for k in range(t[19])]

    def methods(self, i): o = self.at['methods'][0]; t = self.types[i]; return [self.word(struct.unpack_from('<i', self.b, o + 32 * (t[10] + k))[0]) for k in range(t[17])]

    def is_enum(self, i): t = self.types[i]; return t[19] > 0 and self.word(struct.unpack_from('<i', self.b, self.at['fields'][0] + 12 * t[9])[0]) == 'value__'

    def enum(self, name):
        """{value: name} of an enumeration, for example ``MapConstants/ObjectType``. Of two names with one value the first counts."""
        i = self.index[name]
        if not self.is_enum(i): raise KeyError(name + ' is no enumeration')
        first = self.types[i][9]; out = {}
        for k, n in enumerate(self.fields(i)[1:], 1):
            d = self.defaults.get(first + k)
            if d is not None: out.setdefault(struct.unpack_from('<i', self.b, self.at['defdata'][0] + d)[0], n)
        return out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('game'); a.add_argument('--enum'); a.add_argument('--class', dest='kind'); q = a.parse_args(); N = Names(q.game)
    if q.enum:
        for n in [q.enum] if q.enum in N.index else sorted(n for n, i in N.index.items() if q.enum.lower() in n.lower() and N.is_enum(i)): print(n, ', '.join('%d %s' % x for x in N.enum(n).items()))
    elif q.kind:
        i = N.index[q.kind]; print('fields ', ', '.join(N.fields(i))); print('methods', ', '.join(N.methods(i)))
    else: print('%d classes, %d enumerations, %d methods; the game itself: %s' % (len(N.types), sum(map(N.is_enum, range(len(N.types)))), N.at['methods'][1] // 32, next('%d classes' % c for n, _f, c in N.images if n == 'Assembly-CSharp.dll')))
    return 0


if __name__ == '__main__':
    try: sys.exit(main())
    except BrokenPipeError: pass
