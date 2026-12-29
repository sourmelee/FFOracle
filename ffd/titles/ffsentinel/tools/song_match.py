#!/usr/bin/env python3
"""Which song of one version of a game is which song of another: melodies compared as steps between notes.

  python3 -B tools/song_match.py A_DIR B_DIR                 # two folders of MIDI files (as the media tools write them): best partner of each
  python3 -B tools/song_match.py A_DIR B_DIR --least 0.5     # show only pairs that share that part of their figures

A song is read as the notes of each track in the order they begin. A figure is five steps in a row (six notes), so a melody is the same in
another key and at another speed; drums and held chords make few figures. Two songs are alike by the best pair of tracks: the share of the
smaller track's figures that the other has too. Used as a library by the tools that pair the versions of a game (tools/ff4_concord.py). The
folders hold game content: keep them out of Git. Standard library only.
"""
import argparse, os, sys

GRAM = 5                                                                      # steps in a figure
FEW = 12                                                                      # a track with fewer different figures says nothing


def tracks(midi):
    """[[pitch, ...]] for every track and channel of a MIDI file (bytes), notes in the order they begin; channel 10 (drums) left out."""
    if midi[:4] != b'MThd': raise ValueError('not a MIDI file')
    n = int.from_bytes(midi[10:12], 'big'); p = 8 + int.from_bytes(midi[4:8], 'big'); out = []
    for _ in range(n):
        if midi[p:p + 4] != b'MTrk': raise ValueError('track expected at %d' % p)
        end = p + 8 + int.from_bytes(midi[p + 4:p + 8], 'big'); p += 8; status = 0; notes = {}
        while p < end:
            while midi[p] & 0x80: p += 1                                      # the time before the event
            p += 1; b = midi[p]
            if b & 0x80: status = b; p += 1
            kind = status & 0xF0
            if status == 0xFF: size = midi[p + 1]; q = p + 2                  # a meta event: kind, length (below 128 in what our tools write, else read in full)
            if status == 0xFF or status in (0xF0, 0xF7):
                q = p + (1 if status == 0xFF else 0); size = 0
                while True:
                    size = size << 7 | midi[q] & 0x7F; q += 1
                    if not midi[q - 1] & 0x80: break
                p = q + size; continue
            if kind == 0x90 and midi[p + 1] and status & 0x0F != 9: notes.setdefault(status & 0x0F, []).append(midi[p])
            p += 1 if kind in (0xC0, 0xD0) else 2
        out += [v for _, v in sorted(notes.items())]; p = end
    return out


def figures(notes):
    """The set of figures of a track: GRAM steps in a row, notes repeated at once counted once."""
    line = [a for a, b in zip(notes, [None] + list(notes)) if a != b]; steps = [b - a for a, b in zip(line, line[1:])]
    return {tuple(steps[k:k + GRAM]) for k in range(len(steps) - GRAM + 1)}


def song(midi):
    """The figures of each track of a song that has enough of them."""
    return [f for f in map(figures, tracks(midi)) if len(f) >= FEW]


def alike(a, b):
    """0 to 1: the best pair of tracks of two songs (as `song` gives them)."""
    return max((len(x & y) / min(len(x), len(y)) for x in a for y in b), default=0.0)


def whole(a, b):
    """0 to 1: how much of every track of both songs is found in the other; tells apart two songs that share one melody."""
    best = lambda x, other: max((len(x & y) / len(x) for y in other), default=0.0)
    parts = [best(x, b) for x in a] + [best(y, a) for y in b]
    return sum(parts) / len(parts) if parts else 0.0


def pairs(A, B):
    """{name of A: (best name of B, how alike, the second best)} for two dictionaries name -> song."""
    out = {}
    for n, a in A.items():
        s = sorted(((alike(a, b), whole(a, b), m) for m, b in B.items()), reverse=True, key=lambda x: x[:2])
        if s: out[n] = (s[0][2], s[0][0], s[1][0] if len(s) > 1 else 0.0)
    return out


def marry(A, B, least=0.5):
    """{name of A: (name of B, best track, whole)}: each song at most one partner, the surest pairs first; pairs below `least` stay apart."""
    all_ = sorted(((alike(a, b), whole(a, b), n, m) for n, a in A.items() for m, b in B.items()), key=lambda x: (-round(x[0], 2), -round(x[1], 1), x[2], x[3]))   # among equals the lower number
    out, taken = {}, set()
    for s, w, n, m in all_:
        if s < least: break
        if n not in out and m not in taken: out[n] = (m, s, w); taken.add(m)
    return out


def folder(path):
    out = {}
    for f in sorted(os.listdir(path)):
        if f.lower().endswith('.mid'):
            with open(os.path.join(path, f), 'rb') as h: out[os.path.splitext(f)[0]] = song(h.read())
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('a'); p.add_argument('b'); p.add_argument('--least', type=float, default=0.0)
    a = p.parse_args(); A, B = folder(a.a), folder(a.b)
    for n, (m, s, t) in pairs(A, B).items():
        if s >= a.least: print('%-24s %-24s %3d %%   next %3d %%' % (n, m, 100 * s, 100 * t))
    return 0


if __name__ == '__main__': sys.exit(main())
