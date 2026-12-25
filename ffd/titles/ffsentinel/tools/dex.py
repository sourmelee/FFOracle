#!/usr/bin/env python3
"""Read-only reader for Android programs (classes.dex): classes, and the values of their static fields; standard library only.

  python3 dex.py APK_OR_DEX --classes [PART]            names of classes
  python3 dex.py APK_OR_DEX --statics CLASS             names, types and values of the static fields of a class (its last names are enough)

Tables of a Java program stand in no file: the set-up routine of a class (<clinit>) builds them. ``Dex.statics`` walks through that routine
with a small machine that knows moves, constants, arrays, fields, sums, branches and calls inside the same program; anything else (calls into
Android or Java itself) gives an ``Unknown``, never a guess.
"""
import argparse, struct, sys, zipfile

NAMES = {0x90: 'add', 0x91: 'sub', 0x92: 'mul', 0x93: 'div', 0x94: 'rem', 0x95: 'and', 0x96: 'or', 0x97: 'xor', 0x98: 'shl', 0x99: 'shr', 0x9A: 'ushr'}


def s32(v): v &= 0xFFFFFFFF; return v - (1 << 32) if v >> 31 else v


def s64(v): v &= (1 << 64) - 1; return v - (1 << 64) if v >> 63 else v


class Unknown:
    def __init__(self, what): self.what = what

    def __repr__(self): return '<unknown: %s>' % self.what


class Thing(dict):
    """An object of a class of the program: its fields by name."""
    def __init__(self, kind): super().__init__(); self.kind = kind


class Stop(Exception): pass


class Dex:
    def __init__(self, path=None, data=None):
        if data is None:
            with open(path, 'rb') as f: data = f.read(4)
            if data == b'PK\x03\x04': data = zipfile.ZipFile(path).read('classes.dex')
            else:
                with open(path, 'rb') as f: data = f.read()
        if data[:4] != b'dex\n': raise ValueError('not a DEX program')
        self.b = b = data; H = struct.unpack_from('<14I', b, 0x38)
        (ns, os_, nt, ot, np_, op, nf, of, nm, om, nc, oc) = H[:12]
        self._strings = struct.unpack_from('<%dI' % ns, b, os_); self._types = struct.unpack_from('<%dI' % nt, b, ot)
        self._fields = [struct.unpack_from('<HHI', b, of + 8 * i) for i in range(nf)]
        self._methods = [struct.unpack_from('<HHI', b, om + 8 * i) for i in range(nm)]
        self._protos = [struct.unpack_from('<III', b, op + 12 * i) for i in range(np_)]
        self.classes = {}
        for i in range(nc):
            r = struct.unpack_from('<8I', b, oc + 32 * i); self.classes[self.type(r[0])] = r
        self._made = {}; self._data = {}; self.steps = 0

    # ---- names
    def leb(self, p):
        v = s = 0
        while True:
            c = self.b[p]; p += 1; v |= (c & 127) << s; s += 7
            if c < 128: return v, p

    def string(self, i):
        _n, p = self.leb(self._strings[i]); e = self.b.index(0, p); raw = self.b[p:e].replace(b'\xc0\x80', b'\0')
        try: return raw.decode('utf-8')
        except UnicodeDecodeError: return raw.decode('utf-8', 'surrogatepass').encode('utf-16', 'surrogatepass').decode('utf-16', 'replace')

    def type(self, i): return self.string(self._types[i])

    def field(self, i): c, t, n = self._fields[i]; return self.type(c), self.string(n), self.type(t)

    def method(self, i): c, p, n = self._methods[i]; return self.type(c), self.string(n), p

    def find(self, name):
        """The full name of a class by its last names, written with dots or slashes."""
        part = '/' + name.replace('.', '/') + ';'; L = [c for c in self.classes if c.endswith(part) or c == 'L' + part[1:]]
        if len(L) != 1: raise KeyError('%s: %d classes' % (name, len(L)))
        return L[0]

    def members(self, cls):
        """(static fields [(name, type)], {(name, proto): place of its code})"""
        if cls in self._data: return self._data[cls]
        r = self.classes[cls]; statics, code = [], {}
        if r[6]:
            n = []; p = r[6]
            for _ in range(4): v, p = self.leb(p); n.append(v)
            for k in range(2):
                i = 0
                for _ in range(n[k]):
                    d, p = self.leb(p); _a, p = self.leb(p); i += d
                    if k == 0: _c, name, t = self.field(i); statics.append((name, t))
            for k in range(2, 4):
                i = 0
                for _ in range(n[k]):
                    d, p = self.leb(p); _a, p = self.leb(p); at, p = self.leb(p); i += d
                    _c, name, proto = self.method(i); code[name, proto] = at
        self._data[cls] = statics, code; return self._data[cls]

    # ---- values
    def _encoded(self, p):
        c = self.b[p]; p += 1; kind, n = c & 31, (c >> 5) + 1; raw = self.b[p:p + n]
        if kind in (0x00, 0x02, 0x04, 0x06): return int.from_bytes(raw, 'little', signed=True), p + n
        if kind == 0x03: return int.from_bytes(raw, 'little'), p + n
        if kind == 0x10: return struct.unpack('<f', bytes(4 - n) + raw)[0], p + n
        if kind == 0x11: return struct.unpack('<d', bytes(8 - n) + raw)[0], p + n
        if kind == 0x17: return self.string(int.from_bytes(raw, 'little')), p + n
        if kind == 0x1E: return None, p
        if kind == 0x1F: return n - 1, p
        if kind == 0x1C:
            count, p = self.leb(p); out = []
            for _ in range(count): v, p = self._encoded(p); out.append(v)
            return out, p
        return Unknown('value of kind %X' % kind), p + n

    def statics(self, cls):
        """{name: value} of a class, after its set-up routine has run."""
        if cls in self._made: return self._made[cls]
        if cls not in self.classes: return self._made.setdefault(cls, {})
        fields, code = self.members(cls); out = self._made[cls] = {n: 0 if t[0] not in '[L' else None for n, t in fields}; r = self.classes[cls]
        if r[7]:
            n, p = self.leb(r[7])
            for i in range(n): out[fields[i][0]], p = self._encoded(p)
        for (name, _p), at in code.items():
            if name == '<clinit>' and at:
                try: self.run(at, [])
                except Stop as e: out['<stopped>'] = str(e)
        return out

    def _call(self, i, args, depth):
        c, name, proto = self.method(i)
        while c in self.classes:
            at = self.members(c)[1].get((name, proto))
            if at: return self.run(at, args, depth + 1)
            up = self.classes[c][2]; c = self.type(up) if up != 0xFFFFFFFF else None
        if args and isinstance(args[0], str):                                            # the few methods of a text that set-up code asks for
            x, more = args[0], args[1:]
            if name in ('compareTo', 'equals') and more and isinstance(more[0], str): return int(x == more[0]) if name == 'equals' else (x > more[0]) - (x < more[0])
            if name == 'length': return len(x)
        return None if name == '<init>' else Unknown('call of %s' % name)

    def run(self, at, args, depth=0):
        """What the routine at ``at`` returns."""
        if depth > 40: raise Stop('too deep')
        b = self.b; nr, ni = struct.unpack_from('<HH', b, at); base = at + 16; R = [0] * (nr + 1); u = lambda p: b[p] | b[p + 1] << 8
        for k, v in enumerate(args): R[nr - ni + k] = v
        pc = base; got = None; num = lambda v: v if isinstance(v, (int, float)) else 0
        cmp = (lambda x, y: x == y, lambda x, y: x != y, lambda x, y: x < y, lambda x, y: x >= y, lambda x, y: x > y, lambda x, y: x <= y)
        def sums(k, x, y, cut=s32, bits=31):
            if isinstance(x, Unknown) or isinstance(y, Unknown) or x is None or y is None: return Unknown('sum')
            if k == 'div': return cut(abs(x) // abs(y) * (1 if (x < 0) == (y < 0) else -1)) if y else Unknown('division by 0')
            if k == 'rem': return cut((abs(x) % abs(y)) * (-1 if x < 0 else 1)) if y else Unknown('division by 0')
            if k == 'ushr': return cut((x & ((1 << bits + 1) - 1)) >> (y & bits))
            return cut({'add': lambda: x + y, 'sub': lambda: x - y, 'mul': lambda: x * y, 'and': lambda: x & y, 'or': lambda: x | y, 'xor': lambda: x ^ y, 'shl': lambda: x << (y & bits), 'shr': lambda: x >> (y & bits)}[k]())
        while True:
            self.steps += 1
            if self.steps > 30_000_000: raise Stop('too long')
            w = u(pc); op, a = w & 255, w >> 8; lo, hi = a & 15, a >> 4
            if op == 0: pc += 2
            elif op in (1, 4, 7): R[lo] = R[hi]; pc += 2
            elif op in (2, 5, 8): R[a] = R[u(pc + 2)]; pc += 4
            elif op in (3, 6, 9): R[u(pc + 2)] = R[u(pc + 4)]; pc += 6
            elif op in (0x0A, 0x0B, 0x0C): R[a] = got; pc += 2
            elif op == 0x0D: R[a] = Unknown('error'); pc += 2
            elif op == 0x0E: return None
            elif op in (0x0F, 0x10, 0x11): return R[a]
            elif op == 0x12: R[lo] = hi - 16 if hi > 7 else hi; pc += 2
            elif op in (0x13, 0x16): R[a] = struct.unpack_from('<h', b, pc + 2)[0]; pc += 4
            elif op in (0x14, 0x17): R[a] = struct.unpack_from('<i', b, pc + 2)[0]; pc += 6
            elif op == 0x15: R[a] = s32(u(pc + 2) << 16); pc += 4
            elif op == 0x18: R[a] = struct.unpack_from('<q', b, pc + 2)[0]; pc += 10
            elif op == 0x19: R[a] = s64(u(pc + 2) << 48); pc += 4
            elif op == 0x1A: R[a] = self.string(u(pc + 2)); pc += 4
            elif op == 0x1B: R[a] = self.string(struct.unpack_from('<I', b, pc + 2)[0]); pc += 6
            elif op == 0x1C: R[a] = self.type(u(pc + 2)); pc += 4
            elif op in (0x1D, 0x1E): pc += 2
            elif op == 0x1F: pc += 4
            elif op == 0x20: x = R[hi]; R[lo] = int(isinstance(x, Thing) and x.kind == self.type(u(pc + 2))); pc += 4
            elif op == 0x21: R[lo] = len(R[hi]) if isinstance(R[hi], (list, str)) else Unknown('length'); pc += 2
            elif op == 0x22: R[a] = Thing(self.type(u(pc + 2))); pc += 4
            elif op == 0x23:
                t = self.type(u(pc + 2)); n = R[hi]; R[lo] = [None if t[1] in '[L' else 0] * n if isinstance(n, int) else Unknown('array'); pc += 4
            elif op in (0x24, 0x25):
                if op == 0x24: x = u(pc + 4); L = [x & 15, x >> 4 & 15, x >> 8 & 15, x >> 12, lo][:hi]
                else: x = u(pc + 4); L = range(x, x + a)
                got = [R[k] for k in L]; pc += 6
            elif op == 0x26:
                p = pc + 2 * struct.unpack_from('<i', b, pc + 2)[0]; _i, width, n = struct.unpack_from('<HHI', b, p)
                R[a][:] = struct.unpack_from('<%d%s' % (n, {1: 'b', 2: 'h', 4: 'i', 8: 'q'}[width]), b, p + 8); pc += 6
            elif op == 0x27: raise Stop('it throws an error')
            elif op == 0x28: pc += 2 * (a - 256 if a > 127 else a)
            elif op == 0x29: pc += 2 * struct.unpack_from('<h', b, pc + 2)[0]
            elif op == 0x2A: pc += 2 * struct.unpack_from('<i', b, pc + 2)[0]
            elif op in (0x2B, 0x2C):
                p = pc + 2 * struct.unpack_from('<i', b, pc + 2)[0]; _i, n = struct.unpack_from('<HH', b, p); v = R[a]; to = 6
                if op == 0x2B:
                    first = struct.unpack_from('<i', b, p + 4)[0]
                    if isinstance(v, int) and 0 <= v - first < n: to = 2 * struct.unpack_from('<i', b, p + 8 + 4 * (v - first))[0]
                else:
                    keys = struct.unpack_from('<%di' % n, b, p + 4)
                    if v in keys: to = 2 * struct.unpack_from('<i', b, p + 4 + 4 * n + 4 * keys.index(v))[0]
                pc += to
            elif op in (0x2D, 0x2E, 0x2F, 0x30, 0x31): x, y = R[b[pc + 2]], R[b[pc + 3]]; R[a] = Unknown('comparison') if Unknown in (type(x), type(y)) else (x > y) - (x < y); pc += 4
            elif 0x32 <= op <= 0x3D:
                x, y = (R[lo], R[hi]) if op < 0x38 else (R[a], 0)
                if isinstance(x, Unknown) or isinstance(y, Unknown): raise Stop('a branch on something unknown')
                if x is None: x = 0
                if y is None: y = 0
                if type(x) in (list, Thing, str) or type(y) in (list, Thing, str): right = (x is y) if op in (0x32, 0x38) else x is not y
                else: right = cmp[(op - 0x32) % 6](x, y)
                pc += 2 * struct.unpack_from('<h', b, pc + 2)[0] if right else 4
            elif 0x44 <= op <= 0x4A:
                x, i = R[b[pc + 2]], R[b[pc + 3]]; R[a] = x[i] if isinstance(x, list) and isinstance(i, int) and 0 <= i < len(x) else Unknown('element'); pc += 4
            elif 0x4B <= op <= 0x51:
                x, i = R[b[pc + 2]], R[b[pc + 3]]
                if isinstance(x, list) and isinstance(i, int): x[i] = R[a]
                pc += 4
            elif 0x52 <= op <= 0x58: x = R[hi]; _c, name, t = self.field(u(pc + 2)); R[lo] = x.get(name, None if t[0] in '[L' else 0) if isinstance(x, Thing) else Unknown(name); pc += 4
            elif 0x59 <= op <= 0x5F:
                x = R[hi]
                if isinstance(x, Thing): x[self.field(u(pc + 2))[1]] = R[lo]
                pc += 4
            elif 0x60 <= op <= 0x66:
                c, name, _t = self.field(u(pc + 2))
                while c in self.classes and name not in self.statics(c):                 # an inherited or an interface's constant
                    r = self.classes[c]; ups = [self.type(r[2])] if r[2] != 0xFFFFFFFF else []
                    if r[3]: ups += [self.type(u(r[3] + 4 + 2 * k)) for k in range(struct.unpack_from('<I', b, r[3])[0])]
                    c = next((x for x in ups if x in self.classes and name in self.statics(x)), None)
                R[a] = self.statics(c)[name] if c in self.classes else Unknown(name); pc += 4
            elif 0x67 <= op <= 0x6D: c, name, _t = self.field(u(pc + 2)); self.statics(c)[name] = R[a]; pc += 4
            elif 0x6E <= op <= 0x72 or 0x74 <= op <= 0x78:
                if op < 0x73: x = u(pc + 4); L = [x & 15, x >> 4 & 15, x >> 8 & 15, x >> 12, lo][:hi]
                else: x = u(pc + 4); L = range(x, x + a)
                got = self._call(u(pc + 2), [R[k] for k in L], depth); pc += 6
            elif 0x7B <= op <= 0x8F:
                x = R[hi]
                if isinstance(x, Unknown) or x is None: R[lo] = Unknown('number')
                elif op in (0x7B, 0x7D): R[lo] = -x
                elif op in (0x7C, 0x7E): R[lo] = ~x
                elif op == 0x7F: R[lo] = s32(x ^ 0x80000000)
                elif op == 0x82: R[lo] = struct.unpack('<i', struct.pack('<f', x))[0]
                elif op == 0x87: R[lo] = int(struct.unpack('<f', struct.pack('<i', x))[0])
                elif op == 0x84: R[lo] = s32(x)
                elif op == 0x8D: R[lo] = (x & 255) - 256 if x & 128 else x & 255
                elif op == 0x8E: R[lo] = x & 0xFFFF
                elif op == 0x8F: R[lo] = (x & 0xFFFF) - 65536 if x & 0x8000 else x & 0xFFFF
                elif op == 0x81: R[lo] = x
                else: R[lo] = Unknown('number of another kind')
                pc += 2
            elif 0x90 <= op <= 0x9A: R[a] = sums(NAMES[op], R[b[pc + 2]], R[b[pc + 3]]); pc += 4
            elif 0x9B <= op <= 0xA5: R[a] = sums(NAMES[op - 11], R[b[pc + 2]], R[b[pc + 3]], s64, 63); pc += 4
            elif 0xB0 <= op <= 0xBA: R[lo] = sums(NAMES[op - 32], R[lo], R[hi]); pc += 2
            elif 0xBB <= op <= 0xC5: R[lo] = sums(NAMES[op - 43], R[lo], R[hi], s64, 63); pc += 2
            elif 0xA6 <= op <= 0xAF: R[a] = Unknown('sum of fractions'); pc += 4
            elif 0xC6 <= op <= 0xCF: R[lo] = Unknown('sum of fractions'); pc += 2
            elif 0xD0 <= op <= 0xD7:
                k = struct.unpack_from('<h', b, pc + 2)[0]; R[lo] = sums('sub', k, R[hi]) if op == 0xD1 else sums(NAMES[op - 0xD0 + 0x90], R[hi], k); pc += 4
            elif 0xD8 <= op <= 0xE2:
                k = struct.unpack_from('<b', b, pc + 3)[0]; x = R[b[pc + 2]]; R[a] = sums('sub', k, x) if op == 0xD9 else sums(NAMES[op - 0xD8 + 0x90], x, k); pc += 4
            else: raise Stop('command %02X' % op)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('program'); p.add_argument('--classes', nargs='?', const=''); p.add_argument('--statics'); a = p.parse_args(); sys.setrecursionlimit(10000)
    d = Dex(a.program)
    if a.classes is not None: print(*sorted(c[1:-1] for c in d.classes if a.classes in c), sep='\n')
    if a.statics:
        for k, v in d.statics(d.find(a.statics)).items(): print(k, '=', (str(len(v)) + ' values: ' if isinstance(v, list) else '') + repr(v)[:160])


if __name__ == '__main__': main()
