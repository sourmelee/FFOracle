#!/usr/bin/env python3
"""Packed pictures: blocks of four by four dots as graphics cards read them. DXT1, DXT5 and BC7 (the Steam versions of the Pixel Remasters), ETC, ETC2 and ETC2 with alpha (Android), and the ETC that Unity
packs once more ("crunched"). Page: docs/games/pr-engine.md. Used by tools/pr_media.py; nothing to run.

``rgba(form, width, height, data)`` gives four bytes a dot, row after row in the order of the data. The forms are described openly (Khronos data format specification; the crunch library is in the public domain); the
code is written for this repository and gives, dot for dot, what Pillow 13 (DXT) and texture2ddecoder 1.0.6 (BC7, ETC) give on 65,536 dots of chance each: ``answers()`` repeats a small part of it. Standard library only."""
import functools, hashlib, random, struct

NAMES = {10: 'DXT1', 12: 'DXT5', 25: 'BC7', 34: 'ETC', 45: 'ETC2', 47: 'ETC2 with alpha', 64: 'ETC, crunched', 65: 'ETC2 with alpha, crunched'}
SIZES = {10: 8, 12: 16, 25: 16, 34: 8, 45: 8, 47: 16}


def cut(v): return 0 if v < 0 else 255 if v > 255 else v


# -- DXT (BC1 and BC3)

@functools.lru_cache(1 << 16)
def four(a, b, always):
    """The four colours of a block as bytes; without ``always`` a block whose first colour is not the greater has three and a hole."""
    one, two = (((c >> 11) << 3 | c >> 13, (c >> 5 & 63) << 2 | c >> 9 & 3, (c & 31) << 3 | c >> 2 & 7) for c in (a, b)); mix = lambda p, q: bytes((p * x + q * y) // (p + q) for x, y in zip(one, two)) + b'\xff'
    return (mix(1, 0), mix(0, 1), mix(2, 1), mix(1, 2)) if a > b or always else (mix(1, 0), mix(0, 1), mix(1, 1), b'\0\0\0\0')


def dxt1(b, at, always=False):
    x, y, bits = struct.unpack_from('<HHI', b, at); c = four(x, y, always); return [c[bits >> 2 * k & 3] for k in range(16)]


@functools.lru_cache(1 << 16)
def eight(a, b): return (a, b, *(((7 - k) * a + k * b) // 7 for k in range(1, 7))) if a > b else (a, b, *(((5 - k) * a + k * b) // 5 for k in range(1, 5)), 0, 255)


def dxt5(b, at):
    a = eight(b[at], b[at + 1]); bits = int.from_bytes(b[at + 2:at + 8], 'little'); return [c[:3] + bytes((a[bits >> 3 * k & 7],)) for k, c in enumerate(dxt1(b, at + 8, True))]


# -- BC7: eight ways to write a block
#          parts, bits for the part, turn, index choice, colour bits, alpha bits, a bit for each end, a bit for each part, index bits, second index bits
WAYS = ((3, 4, 0, 0, 4, 0, 1, 0, 3, 0), (2, 6, 0, 0, 6, 0, 0, 1, 3, 0), (3, 6, 0, 0, 5, 0, 0, 0, 2, 0), (2, 6, 0, 0, 7, 0, 1, 0, 2, 0), (1, 0, 2, 1, 5, 6, 0, 0, 2, 3), (1, 0, 2, 0, 7, 8, 0, 0, 2, 2), (1, 0, 0, 0, 7, 7, 1, 0, 4, 0), (2, 6, 0, 0, 5, 5, 1, 0, 2, 0))
WEIGHT = {2: (0, 21, 43, 64), 3: (0, 9, 18, 27, 37, 46, 55, 64), 4: (0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64)}
TWO = [int(x, 16) for x in '''CCCC 8888 EEEE ECC8 C880 FEEC FEC8 EC80 C800 FFEC FE80 E800 FFE8 FF00 FFF0 F000 F710 008E 7100 08CE 008C 7310 3100 8CCE 088C 3110 6666 366C 17E8 0FF0 718E 399C AAAA F0F0 5A5A 33CC 3C3C 55AA 9696 A55A 73CE 13C8 324C 3BDC 6996
C33C 9966 0660 0272 04E4 4E40 2720 C936 936C 39C6 639C 9336 9CC6 817E E718 CCF0 0FCC 7744 EE22'''.split()]
THREE = [int(x, 16) for x in '''AA685050 6A5A5040 5A5A4200 5450A0A8 A5A50000 A0A05050 5555A0A0 5A5A5050 AA550000 AA555500 AAAA5500 90909090 94949494 A4A4A4A4 A9A59450 2A0A4250 A5945040 0A425054 A5A5A500 55A0A0A0 A8A85454 6A6A4040 A4A45000 1A1A0500
0050A4A4 AAA59090 14696914 69691400 A08585A0 AA821414 50A4A450 6A5A0200 A9A58000 5090A0A8 A8A09050 24242424 00AA5500 24924924 24499224 50A50A50 500AA550 AAAA4444 66660000 A5A0A5A0 50A050A0 69286928 44AAAA44 66666600 AA444444 54A854A8
95809580 96969600 A85454A8 80959580 AA141414 96960000 AAAA1414 A05050A0 A0A5A5A0 96000000 40804080 A9A8A9A8 AAAAAA44 2A4A5254'''.split()]
LAST = {2: [int(x) for x in '15 15 15 15 15 15 15 15 15 15 15 15 15 15 15 15 15 2 8 2 2 8 8 15 2 8 2 2 8 8 2 2 15 15 6 8 2 8 15 15 2 8 2 2 2 15 15 6 6 2 6 8 15 15 2 2 15 15 15 15 15 2 2 15'.split()],
        3: [int(x) for x in '3 3 15 15 8 3 15 15 8 8 6 6 6 5 3 3 3 3 8 15 3 3 6 10 5 8 8 6 8 5 15 15 8 15 3 5 6 10 8 15 15 3 15 5 15 15 15 15 3 15 5 5 5 8 5 10 5 10 8 13 15 12 3 3'.split()],
        4: [int(x) for x in '15 8 8 3 15 15 3 8 15 15 15 15 15 15 15 8 15 8 15 3 15 8 15 8 3 15 6 10 15 15 10 8 15 3 15 10 10 8 9 10 6 15 8 15 3 6 6 8 15 3 15 15 15 15 15 15 15 15 15 15 3 15 15 8'.split()]}


def bc7(b, at):
    v = int.from_bytes(b[at:at + 16], 'little'); way = 0
    while way < 8 and not v >> way & 1: way += 1
    if way == 8: return [b'\0\0\0\0'] * 16
    v >>= way + 1

    def read(n):
        nonlocal v
        x = v & (1 << n) - 1; v >>= n; return x
    parts, partbits, turnbits, choice, colour, alpha, each, shared, first, second = WAYS[way]; shape = read(partbits); turn = read(turnbits); swap = read(choice); ends = 2 * parts
    rows = [[read(colour) for _ in range(ends)] for _ in range(3)] + ([[read(alpha) for _ in range(ends)]] if alpha else []); depth = [colour] * 3 + [alpha] * bool(alpha)
    if each or shared:
        low = [read(1) for _ in range(ends if each else parts)]; low = low if each else [x for x in low for _ in (0, 1)]; rows = [[x << 1 | p for x, p in zip(row, low)] for row in rows]; depth = [n + 1 for n in depth]
    rows = [[x << 8 - n | x >> 2 * n - 8 for x in row] for row, n in zip(rows, depth)]
    if not alpha: rows.append([255] * ends)
    where = [0] * 16 if parts == 1 else [TWO[shape] >> k & 1 for k in range(16)] if parts == 2 else [THREE[shape] >> 2 * k & 3 for k in range(16)]; short = {0} | ({LAST[2][shape]} if parts == 2 else {LAST[3][shape], LAST[4][shape]} if parts == 3 else set())
    one = [read(first - (k in short)) for k in range(16)]; two = [read(second - (k == 0)) for k in range(16)] if second else one; w1, w2 = WEIGHT[first], WEIGHT[second or first]
    if swap: one, two, w1, w2 = two, one, w2, w1
    out = []
    for k in range(16):
        p = 2 * where[k]; a, c = w1[one[k]], w2[two[k]]; dot = [(row[p] * (64 - x) + row[p + 1] * x + 32) >> 6 for row, x in zip(rows, (a, a, a, c))]
        if turn: dot[3], dot[turn - 1] = dot[turn - 1], dot[3]
        out.append(bytes(dot))
    return out


# -- ETC, ETC2 and the alpha beside it (EAC): colours and steps of light; the dots of a block go down the columns

LIGHT = ((2, 8), (5, 17), (9, 29), (13, 42), (18, 60), (24, 80), (33, 106), (47, 183))
APART = (3, 6, 11, 16, 23, 32, 41, 64)
EAC = [[int(x) for x in row.split()] for row in '''-3 -6 -9 -15 2 5 8 14|-3 -7 -10 -13 2 6 9 12|-2 -5 -8 -13 1 4 7 12|-2 -4 -6 -13 1 3 5 12|-3 -6 -8 -12 2 5 7 11|-3 -7 -9 -11 2 6 8 10|-4 -7 -8 -11 3 6 7 10|-3 -5 -8 -11 2 4 7 10
-2 -6 -8 -10 1 5 7 9|-2 -5 -8 -10 1 4 7 9|-2 -4 -8 -10 1 3 7 9|-2 -5 -7 -10 1 4 6 9|-3 -4 -7 -10 2 3 6 9|-1 -2 -3 -10 0 1 2 9|-4 -6 -8 -9 3 5 7 8|-3 -5 -7 -9 2 4 6 8'''.replace('\n', '|').split('|')]


@functools.lru_cache(1 << 16)
def lit(colour, table): a, b = LIGHT[table]; return [bytes(cut(c + d) for c in colour) + b'\xff' for d in (a, b, -a, -b)]


def etc(b, at, two=True):
    v = int.from_bytes(b[at:at + 8], 'big'); bits = v & 0xFFFFFFFF; which = lambda k: (bits >> k + 16 & 1) << 1 | bits >> k & 1; order = [4 * (k & 3) + (k >> 2) for k in range(16)]
    five = lambda x: x << 3 | x >> 2
    if v >> 33 & 1:
        base = [v >> s & 31 for s in (59, 51, 43)]; step = [(v >> s & 7) - 8 * (v >> s + 2 & 1) for s in (56, 48, 40)]; other = [x + y for x, y in zip(base, step)]; bad = next((k for k, x in enumerate(other) if not 0 <= x < 32), None)
        if bad is not None and two: return wide(v, bad, which)
        pair = tuple(map(five, base)), tuple(five(x & 31) for x in other)
    else: pair = tuple((v >> s & 15) * 17 for s in (60, 52, 44)), tuple((v >> s & 15) * 17 for s in (56, 48, 40))
    c = lit(pair[0], v >> 37 & 7), lit(pair[1], v >> 34 & 7); lying = v >> 32 & 1; return [c[(k >> 1 & 1) if not lying else k >> 3][which(4 * (k & 3) + (k >> 2))] for k in range(16)]


def wide(v, kind, which):
    """The three ways that ETC2 added: colours far apart (T, H) and a slope."""
    if kind == 2:                                                       # a slope between three corners
        six = lambda x: x << 2 | x >> 4; seven = lambda x: x << 1 | x >> 6
        o = six(v >> 57 & 63), seven((v >> 56 & 1) << 6 | v >> 49 & 63), six((v >> 48 & 1) << 5 | (v >> 43 & 3) << 3 | v >> 39 & 7); h = six((v >> 34 & 31) << 1 | v >> 32 & 1), seven(v >> 25 & 127), six(v >> 19 & 63); d = six(v >> 13 & 63), seven(v >> 6 & 127), six(v & 63)
        return [bytes(cut((x * (q - p) + y * (r - p) + 4 * p + 2) >> 2) for p, q, r in zip(o, h, d)) + b'\xff' for y in range(4) for x in range(4)]
    wide4 = lambda *x: tuple(17 * y for y in x)
    if kind == 0:
        one = wide4((v >> 59 & 3) << 2 | v >> 56 & 3, v >> 52 & 15, v >> 48 & 15); two = wide4(v >> 44 & 15, v >> 40 & 15, v >> 36 & 15); d = APART[(v >> 34 & 3) << 1 | v >> 32 & 1]
        c = [one, tuple(cut(x + d) for x in two), two, tuple(cut(x - d) for x in two)]
    else:
        a = v >> 59 & 15, (v >> 56 & 7) << 1 | v >> 52 & 1, (v >> 51 & 1) << 3 | v >> 47 & 7; b = v >> 43 & 15, v >> 39 & 15, v >> 35 & 15; far = (v >> 34 & 1) << 2 | (v >> 32 & 1) << 1 | (a >= b); d = APART[far]; one, two = wide4(*a), wide4(*b)
        c = [tuple(cut(x + d) for x in one), tuple(cut(x - d) for x in one), tuple(cut(x + d) for x in two), tuple(cut(x - d) for x in two)]
    c = [bytes(x) + b'\xff' for x in c]; return [c[which(4 * (k & 3) + (k >> 2))] for k in range(16)]


def alpha(b, at):
    base, how = b[at], b[at + 1]; row = EAC[how & 15]; m = how >> 4; bits = int.from_bytes(b[at + 2:at + 8], 'big'); return [cut(base + row[bits >> 45 - 3 * (4 * (k & 3) + (k >> 2)) & 7] * m) for k in range(16)]


def etc_alpha(b, at): return [c[:3] + bytes((a,)) for a, c in zip(alpha(b, at), etc(b, at + 8))]


# -- all together

BLOCKS = {10: dxt1, 12: dxt5, 25: bc7, 34: lambda b, at: etc(b, at, False), 45: etc, 47: etc_alpha}


def rgba(form, width, height, data):
    """Four bytes a dot, row after row in the order of the data. Smaller copies behind the picture are left off."""
    if form not in BLOCKS: raise ValueError('pictures stored as %s are not read' % NAMES.get(form, form))
    size, one = SIZES[form], functools.lru_cache(1 << 14)(lambda block: BLOCKS[form](block, 0)); across, down = (width + 3) // 4, (height + 3) // 4; out = []
    if len(data) < size * across * down: raise ValueError('%d bytes for %d by %d blocks of %d' % (len(data), across, down, size))
    for y in range(down):
        at = size * across * y; row = [one(data[at + size * x:at + size * (x + 1)]) for x in range(across)]
        out += [b''.join(b''.join(d[4 * k:4 * k + 4]) for d in row)[:4 * width] for k in range(min(4, height - 4 * y))]
    return b''.join(out)


KNOWN = {10: 'b011ae8b0b4d', 12: '86d38757ee86', 25: '2cdc16a8e352', 34: '73992fa14b29', 45: '5462b34fc507', 47: '3c2973cdea11'}


def answers():
    """{form: whether 256 blocks of chance (the same ones every time) give the dots that the two other decoders gave}"""
    out = {}
    for f in BLOCKS:
        d = bytearray(random.Random(f).randbytes(SIZES[f] * 256))
        if f == 25:
            for k in range(0, len(d), 16): m = k // 16 % 8; d[k] = d[k] & ~((2 << m) - 1) & 255 | 1 << m                 # all eight ways in turn
        out[f] = hashlib.sha256(rgba(f, 64, 64, bytes(d))).hexdigest()[:12] == KNOWN[f]
    return out
