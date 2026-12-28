#!/usr/bin/env python3
"""Where the program of a Steam Pixel Remaster keeps what its names promise: the address of each method, the place of each field, the table of
replaceable methods of each class, and the slots through which code reaches classes, methods and texts (``GameAssembly.dll`` beside
``global-metadata.dat``, IL2CPP version 24, x64). Page: docs/games/pr-rules.md.

  python3 -B tools/pr_program.py GAME_FOLDER                                        how much there is
  python3 -B tools/pr_program.py GAME_FOLDER --method Last.Battle.CalcExecuteFF1::PhysicalExecution     address, size, parameters
  python3 -B tools/pr_program.py GAME_FOLDER --class Last.Systems.CalcResult        fields with their places, methods with their addresses

Nothing is assumed about where the tables lie: both are searched and then tested (the record of the metadata by the count of classes that
it names twice, a module by the count of methods of its image). Standard library only, read-only."""
import argparse, bisect, glob, os, struct, sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pr_meta  # noqa: E402

KINDS = {1: 'class', 2: 'type', 3: 'method', 4: 'field', 5: 'text', 6: 'instance'}
PLAIN = {1: 'void', 2: 'bool', 3: 'char', 4: 'sbyte', 5: 'byte', 6: 'short', 7: 'ushort', 8: 'int', 9: 'uint', 10: 'long', 11: 'ulong', 12: 'float', 13: 'double', 14: 'string', 0x16: 'typedref', 0x18: 'IntPtr', 0x19: 'UIntPtr', 0x1c: 'object'}
RECORD = 'genericClasses genericInsts genericMethodTable types methodSpecs fieldOffsets typeSizes usages'.split()


class Program:
    def __init__(self, folder):
        self.folder = folder; self.names = N = pr_meta.Names(folder); path = os.path.join(folder, 'GameAssembly.dll')
        if not os.path.isfile(path): raise FileNotFoundError('no GameAssembly.dll in ' + folder)
        with open(path, 'rb') as f: b = self.b = f.read()
        pe = struct.unpack_from('<I', b, 0x3c)[0]
        if b[:2] != b'MZ' or b[pe:pe + 4] != b'PE\0\0' or struct.unpack_from('<H', b, pe + 24)[0] != 0x20b: raise ValueError('no program for 64 bits')
        count, optional = struct.unpack_from('<H', b, pe + 6)[0], struct.unpack_from('<H', b, pe + 20)[0]; self.base = struct.unpack_from('<Q', b, pe + 48)[0]; self.sections = []
        for o in range(pe + 24 + optional, pe + 24 + optional + 40 * count, 40):
            name, vsize, va, rsize, raw = struct.unpack_from('<8sIIII', b, o); self.sections.append((name.rstrip(b'\0').decode(), self.base + va, max(vsize, rsize), raw, rsize))
        self.records = {}; self.record = self._record(); self.modules = self._modules(); m = N.b
        w = struct.unpack_from('<52i', m, 0); self.lists, self.pairs, self.frefs = (w[46], w[47]), (w[48], w[49]), (w[50], w[51])
        n = self.record['types'][0]; self.tptr = struct.unpack_from('<%dQ' % n, b, self.off(self.record['types'][1])); self.tindex = {p: i for i, p in enumerate(self.tptr)}
        o, n = N.at['vtm']; self.vtm = struct.unpack_from('<%dI' % (n // 4), m, o)
        o, n = N.at['strlit']; self.lit = [struct.unpack_from('<Ii', m, o + i) for i in range(0, n, 8)]
        self.image = {}
        for name, first, cnt in N.images:
            for t in range(first, first + cnt): self.image[t] = name
        self.at, self.where, self.owner = {}, {}, {}                 # address -> [method numbers]; 'Class::Method' -> [method numbers]; method number -> class number
        for t, row in enumerate(N.types):
            for k in range(row[17]): self.owner[row[10] + k] = t
        for i, t in self.owner.items():
            self.where.setdefault(self.method_name(i), []).append(i); va = self.address(i)
            if va: self.at.setdefault(va, []).append(i)
        s = self.section('.pdata'); q = struct.unpack_from('<%dI' % (s[4] // 12 * 3), b, s[3]); self.bounds = []
        for lo, hi, info in sorted((q[i], q[i + 1], q[i + 2]) for i in range(0, len(q), 3) if q[i]):                 # a long function is listed in pieces: a piece that says "see the one before" belongs to it
            o = self.off(self.base + info); chained = o is not None and b[o] >> 3 & 4
            if chained and self.bounds and self.bounds[-1][1] == self.base + lo: self.bounds[-1] = (self.bounds[-1][0], self.base + hi)
            else: self.bounds.append((self.base + lo, self.base + hi))
        self.starts = [x[0] for x in self.bounds]
        self._slots = None; self.shared = None

    # -- addresses
    def off(self, va):
        for _n, start, size, raw, rsize in self.sections:
            if start <= va < start + size: return raw + va - start if va - start < rsize else None

    def section(self, name): return next(s for s in self.sections if s[0] == name)
    def u64(self, va): o = self.off(va); return None if o is None else struct.unpack_from('<Q', self.b, o)[0]

    def _record(self):
        """The record of the metadata: sixteen numbers, of which the eleventh and the thirteenth are the count of classes."""
        n = len(self.names.types); needle = struct.pack('<Q', n)
        for name in ('.data', '.rdata'):
            _n, _va, _size, raw, rsize = self.section(name); pos = raw
            while (pos := self.b.find(needle, pos, raw + rsize)) >= 0:
                if pos % 8 == 0 and struct.unpack_from('<Q', self.b, pos + 16)[0] == n:
                    f = struct.unpack_from('<16Q', self.b, pos - 80)
                    if all(self.off(f[k]) is not None for k in (7, 11, 13)) and 0 < f[6] < 10_000_000: return {k: (f[2 * i], f[2 * i + 1]) for i, k in enumerate(RECORD)}
                pos += 8
        raise ValueError('the record of the metadata was not found')

    def _modules(self):
        """{image: (methods, address of their addresses)}: found by the name of the image, accepted when the count is the image's."""
        N = self.names; out = {}; _n, rva, _s, rraw, rsize = self.section('.rdata'); o = N.at['methods'][0]
        for name, first, cnt in N.images:
            want = sum(N.types[t][17] for t in range(first, first + cnt)); pos = rraw; enc = name.encode() + b'\0'
            while name not in out and (pos := self.b.find(enc, pos, rraw + rsize)) >= 0:
                if self.b[pos - 1] == 0:
                    ptr = struct.pack('<Q', rva + pos - rraw)
                    for sec in ('.data', '.rdata'):
                        _n, _va, _s, raw, size = self.section(sec); q = raw
                        while name not in out and (q := self.b.find(ptr, q, raw + size)) >= 0:
                            if q % 8 == 0:
                                c, p = struct.unpack_from('<I', self.b, q + 8)[0], struct.unpack_from('<Q', self.b, q + 16)[0]
                                if c == want and (not c or self.off(p) is not None): out[name] = (c, p); self.records[name] = _va + q - raw
                            q += 8
                pos += 1
        return out

    def _generics(self):
        """{address: [method numbers]} of the code that generic methods share. The list of the modules leads to the record of the code,
        which holds the addresses; the record of the metadata says which instance uses which."""
        want = set(self.records.values()); n = len(self.names.images); found = None
        for sec in ('.data', '.rdata'):
            _n, va, _s, raw, size = self.section(sec)
            for o in range(raw, raw + size - 8 * n, 8):
                if struct.unpack_from('<Q', self.b, o)[0] in want and set(struct.unpack_from('<%dQ' % n, self.b, o)) == want: found = va + o - raw; break
            if found: break
        if not found: return {}
        ptr = struct.pack('<QQ', n, found); out = {}
        for sec in ('.data', '.rdata'):
            _n, va, _s, raw, size = self.section(sec); q = self.b.find(ptr, raw, raw + size)
            if q < 0 or q % 8: continue
            specs, tcount, taddr = self.record['methodSpecs'][0], *self.record['genericMethodTable']; o = self.off(taddr); base = self.off(self.record['methodSpecs'][1])
            for back, width in ((104, 16), (104, 12), (80, 12), (80, 16)):      # the record of the code grew with the versions: the layout that fits is taken
                count, table = struct.unpack_from('<QQ', self.b, q - back); t = self.off(table) if 0 < count < 10_000_000 else None
                if t is None: continue
                rows = [struct.unpack_from('<2i', self.b, o + width * k) for k in range(tcount)]
                if any(not (0 <= g < specs and 0 <= m < count) for g, m in rows): continue
                for g, m in rows:
                    va = struct.unpack_from('<Q', self.b, t + 8 * m)[0]; d = struct.unpack_from('<i', self.b, base + 12 * g)[0]
                    if va and d not in out.setdefault(va, []): out[va].append(d)
                return out
        raise ValueError('the table of generic methods does not fit the record of the code')

    # -- methods
    def method(self, i):
        """(name, class, return type, first parameter, token, flags, slot, parameters) of method number i."""
        name, owner, ret, first, _g, token, flags, _i, slot, count = struct.unpack_from('<5iI4H', self.names.b, self.names.at['methods'][0] + 32 * i); return self.names.word(name), owner, ret, first, token, flags, slot, count

    def method_name(self, i): return self.names.name(self.owner[i]) + '::' + self.method(i)[0]

    def address(self, i):
        mod = self.modules.get(self.image.get(self.owner[i])); rid = self.method(i)[4] & 0xFFFFFF
        if mod and 1 <= rid <= mod[0]: return struct.unpack_from('<Q', self.b, self.off(mod[1]) + 8 * (rid - 1))[0] or None

    def parameters(self, i):
        _n, _o, _r, first, _t, _f, _s, count = self.method(i); o = self.names.at['params'][0]; return [(self.names.word(a), self.type_name(t)) for a, _tok, t in (struct.unpack_from('<iIi', self.names.b, o + 12 * (first + k)) for k in range(count))]

    def returns(self, i): return self.type_name(self.method(i)[2])
    def is_static(self, i): return bool(self.method(i)[5] & 0x10)

    def find(self, name, parameters=None):
        """Method numbers of 'Class::Method' that have code; with a count of parameters only those."""
        return [i for i in self.where.get(name, []) if self.address(i) and (parameters is None or self.method(i)[7] == parameters)]

    def extent(self, va):
        """(start, end) of the function that holds an address, from the table of the program itself."""
        k = bisect.bisect_right(self.starts, va) - 1
        if k >= 0 and self.bounds[k][0] <= va < self.bounds[k][1]: return self.bounds[k]

    def who(self, va):
        """The names that share the code at an address: methods of their own, or generic ones (their definition's name)."""
        if self.shared is None: self.shared = self._generics()
        return [self.method_name(i) for i in self.at.get(va, [])] or [self.method_name(i) for i in self.shared.get(va, [])]

    def numbers(self, va): self.who(va); return self.at.get(va) or self.shared.get(va, [])

    # -- types
    def kind(self, ti):
        """(code, data) of type number ti: 0x12 class, 0x11 value, 0x15 generic, 0x1d array, plain codes as in PLAIN."""
        data, bits = struct.unpack_from('<QI', self.b, self.off(self.tptr[ti])); return bits >> 16 & 0xFF, data

    def class_of(self, ti):
        code, data = self.kind(ti)
        if code in (0x11, 0x12): return data
        if code == 0x15: return struct.unpack_from('<i', self.b, self.off(data))[0]

    def type_name(self, ti, depth=0):
        if ti is None or not 0 <= ti < len(self.tptr) or depth > 6: return '?'
        code, data = self.kind(ti)
        if code in PLAIN: return PLAIN[code]
        if code in (0x11, 0x12): return self.names.name(data)
        if code == 0x15:
            o = self.off(data); base = self.names.name(struct.unpack_from('<i', self.b, o)[0]).split('`')[0]; inst = self.off(struct.unpack_from('<Q', self.b, o + 8)[0]); args = []
            if inst is not None:
                n, v = struct.unpack_from('<QQ', self.b, inst)
                if n < 16: args = [self.type_name(self.tindex.get(p, -1), depth + 1) for p in struct.unpack_from('<%dQ' % n, self.b, self.off(v))]
            return base + '<' + ', '.join(args) + '>'
        if code == 0x1d: return self.type_name(self.tindex.get(data, -1), depth + 1) + '[]'
        return 'T' if code in (0x13, 0x1e) else 'kind%02x' % code

    def is_value(self, ti):
        code, _d = self.kind(ti); c = self.class_of(ti)
        return code in (0x11,) or 2 <= code <= 13 or code in (0x18, 0x19) or (code == 0x15 and c is not None and bool(self.names.types[c][25] & 1))

    def fields(self, t):
        """[(name, type, place, static)] of class number t; the place of a field of an object counts from the start of the object."""
        row = self.names.types[t]; p = self.u64(self.record['fieldOffsets'][1] + 8 * t); o = self.off(p) if p else None; out = []
        for k in range(row[19]):
            name, ti, _tok = struct.unpack_from('<3i', self.names.b, self.names.at['fields'][0] + 12 * (row[9] + k)); bits = struct.unpack_from('<I', self.b, self.off(self.tptr[ti]) + 8)[0]
            out.append((self.names.word(name), self.type_name(ti), None if o is None else struct.unpack_from('<i', self.b, o + 4 * k)[0], bool(bits & 0x10)))
        return out

    def parent(self, t): p = self.names.types[t][5]; return self.class_of(p) if p >= 0 else None

    def place(self, t, name):
        """Place and type of a field by name, looked for in the class and then in its parents; a property finds its hidden field."""
        while t is not None:
            for n, ty, at, static in self.fields(t):
                if not static and n in (name, '<%s>k__BackingField' % name): return at, ty
            t = self.parent(t)

    def table(self, t):
        """The replaceable methods of class number t in the order of the program: [method number or None]."""
        row = self.names.types[t]; return [e & 0x1FFFFFFF if e >> 29 == 3 else None for e in self.vtm[row[15]:row[15] + row[22]]]

    # -- slots
    @property
    def slots(self):
        """{address of a slot: (kind, number)}: where code picks up a class, a method or a text."""
        if self._slots is None:
            o = self.off(self.record['usages'][1]); m = self.names.b; self._slots = {}
            for i in range(self.pairs[0], self.pairs[0] + self.pairs[1], 8):
                dest, enc = struct.unpack_from('<II', m, i); self._slots[struct.unpack_from('<Q', self.b, o + 8 * dest)[0]] = (KINDS.get(enc >> 29, '?'), enc & 0x1FFFFFFF)
        return self._slots

    def text(self, i): n, at = self.lit[i]; o = self.names.at['strlitdata'][0] + at; return self.names.b[o:o + n].decode('utf8', 'replace')

    def instance(self, i):
        """(method number, class arguments, method arguments) of generic instance number i."""
        d, c, m = struct.unpack_from('<iii', self.b, self.off(self.record['methodSpecs'][1]) + 12 * i)
        def args(k):
            if k < 0: return []
            a = self.u64(self.record['genericInsts'][1] + 8 * k); n, v = struct.unpack_from('<QQ', self.b, self.off(a)); return [self.type_name(self.tindex.get(p, -1)) for p in struct.unpack_from('<%dQ' % n, self.b, self.off(v))]
        return d, args(c), args(m)

    def block(self, i, size):
        """The bytes that field reference number i holds from the start: the content of an array that is written out in the source."""
        t, k = struct.unpack_from('<ii', self.names.b, self.frefs[0] + 8 * i); n = self.names; d = n.defaults.get(n.types[self.class_of(t)][9] + k)
        return None if d is None else n.b[n.at['defdata'][0] + d:n.at['defdata'][0] + d + size]

    def slot(self, va):
        """What a slot stands for, in words: ('method', 'Class::Method'), ('text', '...'), ('class', name) ..."""
        kind, i = self.slots[va]
        if kind in ('class', 'type'): return kind, self.type_name(i)
        if kind == 'method': return kind, self.method_name(i)
        if kind == 'text': return kind, self.text(i)
        if kind == 'instance': d, c, m = self.instance(i); return kind, self.method_name(d) + ('<%s>' % ','.join(m) if m else '')
        return kind, i


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('game'); a.add_argument('--method'); a.add_argument('--class', dest='kind'); q = a.parse_args(); P = Program(q.game)
    if q.method:
        for i in P.where.get(q.method, []):
            va = P.address(i); e = P.extent(va) if va else None
            print('%s  %s%s(%s) -> %s' % ('%x, %d bytes' % (va - P.base, e[1] - e[0]) if e else 'no code', 'static ' if P.is_static(i) else '', q.method, ', '.join('%s %s' % (t, n) for n, t in P.parameters(i)), P.returns(i)))
    elif q.kind:
        t = P.names.index[q.kind]
        for n, ty, at, static in P.fields(t): print('field   %-6s %s %s%s' % ('' if at is None else hex(at), ty, n, ' (static)' if static else ''))
        for k in range(P.names.types[t][17]): i = P.names.types[t][10] + k; va = P.address(i); print('method  %-8s %s/%d' % ('%x' % (va - P.base) if va else '-', P.method(i)[0], P.method(i)[7]))
        print('table  ', ', '.join(P.method_name(i).split('.')[-1] if i is not None else '-' for i in P.table(t)))
    else: print('%d methods with code at %d addresses, %d functions, %d slots, %d images' % (sum(map(len, P.at.values())), len(P.at), len(P.bounds), len(P.slots), len(P.modules)))
    return 0


if __name__ == '__main__':
    try: sys.exit(main())
    except BrokenPipeError: pass
