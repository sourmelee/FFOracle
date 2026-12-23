#!/usr/bin/env python3
"""Decode the end of a deflate stream (zip, gzip, PNG) whose beginning is lost.

  python3 -B tools/inflate_tail.py FILE [--start N] [--end N]        report what can be decoded

Deflate works in blocks. The reader tries every bit position as the start of a block with its own code tables; a wrong
position fails within a few symbols because the tables must fill their code space exactly. From the first block on
everything decodes. A copy from the lost history gives a *negative* number: -1 is the last lost byte, -2 the one before.
The same lost byte keeps its number wherever it is copied, so one known value fills all its copies.
Standard library only, read-only.
"""
import argparse, collections

ORDER = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15]
LENGTH = [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258]
LENGTH_BITS = [0] * 8 + [1] * 4 + [2] * 4 + [3] * 4 + [4] * 4 + [5] * 4 + [0]
DISTANCE = [1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577]
DISTANCE_BITS = [0, 0, 0, 0] + [i for i in range(1, 14) for _ in (0, 1)]


class Bad(Exception):
    """Not a block."""


class Reader:
    def __init__(self, data, bit):
        self.data, self.at, self.end = data, bit, 8 * len(data)

    def bit(self):
        if self.at >= self.end:
            raise Bad
        x = self.data[self.at >> 3] >> (self.at & 7) & 1
        self.at += 1
        return x

    def bits(self, n):
        return sum(self.bit() << i for i in range(n))

    def symbol(self, table):
        code = 0
        for n in range(1, 16):
            code = code << 1 | self.bit()
            if (n, code) in table:
                return table[n, code]
        raise Bad


def codes(lengths, full=True):
    """{(length, code): symbol}; ``full``: the code must fill its space."""
    count = [0] * 16
    for n in lengths:
        count[n] += 1
    count[0], left = 0, 1
    for n in range(1, 16):
        left = (left << 1) - count[n]
        if left < 0:
            raise Bad
    if left and full and sum(count) > 1:
        raise Bad
    code, following = 0, [0] * 16
    for n in range(1, 16):
        code = (code + count[n - 1]) << 1
        following[n] = code
    table = {}
    for symbol, n in enumerate(lengths):
        if n:
            table[n, following[n]] = symbol
            following[n] += 1
    return table


def block(r, out):
    """Decode one block behind ``out``; true when it is the last one."""
    last, kind = r.bit(), r.bits(2)
    if kind == 3:
        raise Bad
    if kind == 0:
        r.at = (r.at + 7) & ~7
        n, check = r.bits(16), r.bits(16)
        if n ^ check != 0xffff:
            raise Bad
        out.extend(r.bits(8) for _ in range(n))
        return last
    if kind == 1:
        literals, distances = codes([8] * 144 + [9] * 112 + [7] * 24 + [8] * 8), codes([5] * 30, False)
    else:
        n_lit, n_dist, n_code = r.bits(5) + 257, r.bits(5) + 1, r.bits(4) + 4
        if n_lit > 286 or n_dist > 30:
            raise Bad
        first = [0] * 19
        for i in range(n_code):
            first[ORDER[i]] = r.bits(3)
        table, lengths = codes(first), []
        while len(lengths) < n_lit + n_dist:
            s = r.symbol(table)
            if s < 16:
                lengths.append(s)
            elif s == 16:
                if not lengths:
                    raise Bad
                lengths += [lengths[-1]] * (3 + r.bits(2))
            else:
                lengths += [0] * (3 + r.bits(3) if s == 17 else 11 + r.bits(7))
        if len(lengths) != n_lit + n_dist or not lengths[256]:
            raise Bad
        literals, distances = codes(lengths[:n_lit]), codes(lengths[n_lit:], False)
    while True:
        s = r.symbol(literals)
        if s < 256:
            out.append(s)
        elif s == 256:
            return last
        elif s > 285:
            raise Bad
        else:
            n = LENGTH[s - 257] + r.bits(LENGTH_BITS[s - 257])
            d = r.symbol(distances)
            if d > 29:
                raise Bad
            start = len(out) - DISTANCE[d] - r.bits(DISTANCE_BITS[d])
            for i in range(start, start + n):
                out.append(out[i] if i >= 0 else i)


def tail(data):
    """(bit where decoding starts, values) of the longest end of the stream; ``data`` must end with the stream."""
    for bit in range(8 * len(data) - 60):
        head = int.from_bytes(data[bit >> 3:(bit >> 3) + 4], 'little') >> (bit & 7)
        if head >> 1 & 3 != 2 or head >> 3 & 31 > 29 or head >> 8 & 31 > 29:
            continue
        r, out = Reader(data, bit), []
        try:
            while not block(r, out):
                pass
        except Bad:
            continue
        if (r.at + 7) // 8 == len(data):
            return bit, out
    return None, []


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('file')
    ap.add_argument('--start', type=int, default=0)
    ap.add_argument('--end', type=int)
    o = ap.parse_args()
    with open(o.file, 'rb') as fh:
        data = fh.read()[o.start:o.end]
    bit, out = tail(data)
    if bit is None:
        print('no block found')
        return
    lost = collections.Counter(v for v in out if v < 0)
    print('decodes from bit %d (byte %d of %d): %d bytes, %d known, %d copies of %d lost bytes' % (
        bit, bit >> 3, len(data), len(out), len(out) - sum(lost.values()), sum(lost.values()), len(lost)))


if __name__ == '__main__':
    main()
