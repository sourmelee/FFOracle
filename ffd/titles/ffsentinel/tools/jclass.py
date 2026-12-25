#!/usr/bin/env python3
"""Values that a Java class sets up when it is loaded or made: numbers, strings and arrays of its fields. For the programs of i-mode phones, which keep tables in their classes.

  python3 -B tools/jclass.py FILE.jar CLASS [FIELD]        the fields of a class (all, or those of one name) with what their arrays hold

`Classes(path)` reads the .class files of a .jar; `fields(name)` runs the straight part of <clinit> and <init> (up to the first jump) and gives {(field, descriptor): value}. Names of
fields repeat in these programs, so the descriptor belongs to the key. Whatever comes from a call is an `Unknown`. Read-only, standard library only; the output is data of the game."""
import argparse, struct, zipfile

ARRAYS = {4: 'Z', 5: 'C', 6: 'F', 7: 'D', 8: 'B', 9: 'S', 10: 'I', 11: 'J'}


class Unknown:
    def __init__(self, what): self.what = what

    def __repr__(self): return '<%s>' % self.what


class Class:
    def __init__(self, b):
        if b[:4] != b'\xCA\xFE\xBA\xBE': raise ValueError('no class file')
        n = struct.unpack_from('>H', b, 8)[0]; p = 10; self.pool = P = [None] * n; i = 1
        while i < n:
            t = b[p]; p += 1
            if t == 1: k = struct.unpack_from('>H', b, p)[0]; P[i] = b[p + 2:p + 2 + k].replace(b'\xC0\x80', b'\0').decode('utf8', 'surrogatepass'); p += 2 + k
            elif t in (3, 4): P[i] = struct.unpack_from('>i' if t == 3 else '>f', b, p)[0]; p += 4
            elif t in (5, 6): P[i] = struct.unpack_from('>q' if t == 5 else '>d', b, p)[0]; p += 8; i += 1
            elif t in (7, 8): P[i] = (t, struct.unpack_from('>H', b, p)[0]); p += 2
            elif t in (9, 10, 11, 12): P[i] = (t, *struct.unpack_from('>2H', b, p)); p += 4
            else: raise ValueError('constant of kind %d' % t)
            i += 1
        _flags, this, up, many = struct.unpack_from('>4H', b, p); p += 8 + 2 * many; self.name = P[P[this][1]]; self.up = P[P[up][1]] if up else None; self.members = [[], []]
        for kind in (0, 1):
            many = struct.unpack_from('>H', b, p)[0]; p += 2
            for _ in range(many):
                _f, name, how, extra = struct.unpack_from('>4H', b, p); p += 8; code = b''
                for _ in range(extra):
                    tag, size = struct.unpack_from('>HI', b, p)
                    if P[tag] == 'Code': code = b[p + 14:p + 14 + struct.unpack_from('>I', b, p + 10)[0]]
                    p += 6 + size
                self.members[kind].append((P[name], P[how], code))

    def ref(self, i): _t, c, k = self.pool[i]; _t, name, how = self.pool[k]; return self.pool[self.pool[c][1]], self.pool[name], self.pool[how]

    def constant(self, i): v = self.pool[i]; return self.pool[v[1]] if isinstance(v, tuple) else v

    def method(self, name, how=None): return next((c for n, h, c in self.members[1] if n == name and how in (None, h)), b'')


def size(code, p):
    """Bytes of the command at ``p``."""
    o = code[p]
    if o in (16, 18, 188, 169) or 21 <= o <= 25 or 54 <= o <= 58: return 2
    if o in (17, 19, 20, 132, 187, 189, 192, 193, 198, 199) or 153 <= o <= 168 or 178 <= o <= 184: return 3
    if o == 197: return 4
    if o in (185, 186, 200, 201): return 5
    if o == 196: return 6 if code[p + 1] == 132 else 4
    if o in (170, 171):
        q = (p + 4) & ~3; a, b = struct.unpack_from('>2i', code, q + 4); return q - p + (12 + 4 * (b - a + 1) if o == 170 else 8 + 8 * a)
    return 1


def _args(how):
    """(words that a call takes, whether it gives something back)."""
    n = 0; p = 1
    while how[p] != ')':
        if how[p] == '[':
            while how[p] == '[': p += 1
            n += 1; p = how.index(';', p) + 1 if how[p] == 'L' else p + 1
        elif how[p] == 'L': n += 1; p = how.index(';', p) + 1
        else: n += 1; p += 1                                               # a long or double is one value here
    return n, how[p + 1] != 'V'


def _room(sizes, kind): return [_room(sizes[1:], kind) for _ in range(sizes[0])] if len(sizes) > 1 else [kind] * sizes[0]


def run(c, code):
    """{(field, descriptor): value} after the straight part of ``code``."""
    out, stack, here, p = {}, [], {0: Unknown('this')}, 0; pop = stack.pop; push = stack.append; u2 = lambda q: struct.unpack_from('>H', code, q)[0]
    whole = lambda *v: all(isinstance(x, int) for x in v)
    while p < len(code):
        o = code[p]
        if o == 0: p += 1
        elif o == 1: push(None); p += 1
        elif 2 <= o <= 8: push(o - 3); p += 1
        elif o in (9, 10): push(o - 9); p += 1
        elif o == 16: push(struct.unpack_from('b', code, p + 1)[0]); p += 2
        elif o == 17: push(struct.unpack_from('>h', code, p + 1)[0]); p += 3
        elif o == 18: push(c.constant(code[p + 1])); p += 2
        elif o in (19, 20): push(c.constant(u2(p + 1))); p += 3
        elif 21 <= o <= 25: push(here.get(code[p + 1], Unknown('local'))); p += 2
        elif 26 <= o <= 45: push(here.get((o - 26) % 4, Unknown('local'))); p += 1
        elif 46 <= o <= 53: i, a = pop(), pop(); push(a[i] if isinstance(a, list) and whole(i) and i < len(a) else Unknown('element')); p += 1
        elif 54 <= o <= 58: here[code[p + 1]] = pop(); p += 2
        elif 59 <= o <= 78: here[(o - 59) % 4] = pop(); p += 1
        elif 79 <= o <= 86:
            v, i, a = pop(), pop(), pop(); p += 1
            if isinstance(a, list) and whole(i): a[i] = v
        elif o == 87: pop(); p += 1
        elif o == 89: push(stack[-1]); p += 1
        elif o == 90: v, w = pop(), pop(); stack += [v, w, v]; p += 1
        elif o == 92: stack += stack[-2:]; p += 1
        elif 96 <= o <= 131 and o not in (116, 117):
            v, w = pop(), pop(); f = {96: lambda: w + v, 100: lambda: w - v, 104: lambda: w * v, 120: lambda: w << v, 122: lambda: w >> v, 126: lambda: w & v, 128: lambda: w | v}.get(o); push(f() if f and whole(v, w) else Unknown('sum')); p += 1
        elif o in (116, 117): v = pop(); push(-v if whole(v) else Unknown('sum')); p += 1
        elif 133 <= o <= 147: p += 1
        elif o in (177, 176, 172): break
        elif o == 178: _c, n, h = c.ref(u2(p + 1)); push(out.get((n, h), Unknown(n)) if _c == c.name else Unknown(_c + '.' + n)); p += 3
        elif o == 179: _c, n, h = c.ref(u2(p + 1)); v = pop(); out[(n, h) if _c == c.name else (_c + '.' + n, h)] = v; p += 3
        elif o == 180: pop(); _c, n, h = c.ref(u2(p + 1)); push(out.get((n, h), Unknown(n))); p += 3
        elif o == 181: v = pop(); pop(); _c, n, h = c.ref(u2(p + 1)); out[(n, h)] = v; p += 3
        elif 182 <= o <= 185:
            _c, n, h = c.ref(u2(p + 1)); many, back = _args(h); del stack[len(stack) - many - (o != 184):]
            if back: push(Unknown(n))
            p += 5 if o == 185 else 3
        elif o == 187: push(Unknown('new ' + c.constant(u2(p + 1)))); p += 3
        elif o == 188: n = pop(); push([0] * n if whole(n) else Unknown('array')); p += 2
        elif o == 189: n = pop(); push([None] * n if whole(n) else Unknown('array')); p += 3
        elif o == 190: a = pop(); push(len(a) if isinstance(a, list) else Unknown('length')); p += 1
        elif o in (192,): p += 3
        elif o == 197: n = code[p + 3]; sizes = stack[-n:]; del stack[-n:]; push(_room(sizes, 0) if whole(*sizes) else Unknown('array')); p += 4
        else: break                                                        # a jump, or something these tables do not need
    return out


class Classes:
    def __init__(self, path):
        with zipfile.ZipFile(path) as z: self.files = {n[:-6]: z.read(n) for n in z.namelist() if n.endswith('.class')}
        self._read = {}

    def __getitem__(self, name):
        if name not in self._read: self._read[name] = Class(self.files[name])
        return self._read[name]

    def classes(self): return [self[name] for name in self.files]

    def fields(self, name):
        c = self[name]; out = run(c, c.method('<clinit>'))
        for n, _h, code in c.members[1]:
            if n == '<init>': out.update({k: v for k, v in run(c, code).items() if not isinstance(v, Unknown)})
        return out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('jar'); a.add_argument('name'); a.add_argument('field', nargs='?'); a = a.parse_args()
    for (n, h), v in Classes(a.jar).fields(a.name).items():
        if a.field in (None, n): t = repr(v); print('%s %s (%s) %s' % (n, h, len(v) if isinstance(v, list) else '-', t if a.field else t[:120]))


if __name__ == '__main__': main()
