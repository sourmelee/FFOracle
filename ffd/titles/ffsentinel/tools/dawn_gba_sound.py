"""Sound of Final Fantasy I & II: Dawn of Souls (Game Boy Advance, USA), shared by both games: songs and sounds as MIDI, waves as WAV.

    python3 tools/dawn_gba_sound.py CARTRIDGE --check
    python3 tools/dawn_gba_sound.py CARTRIDGE --list                    songs with their number in the older versions
    python3 tools/dawn_gba_sound.py CARTRIDGE --out local/dawn          everything as MIDI and WAV

The driver is Nintendo's MP2000 (tools/mp2000.py); places are in data/ff2_gba.json under "sound". Read-only; standard library only."""
import argparse, bisect, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ff2_gba import BOOK, Rom
from mp2000 import Mp2000

SOUND = BOOK['sound']


class Sound(Mp2000):
    SONGS, NSONGS, WAVES = int(SOUND['at'], 16), SOUND['count'], tuple(int(x, 16) for x in SOUND['waves'])

    def __init__(self, path): self.b = Rom(path).b

    @staticmethod
    def older(i):
        """[(1 or 2, number of the song on the WonderSwan Color and the PlayStation)] for entry ``i``."""
        return [(g, n) for g in (1, 2) for n, k in SOUND['older']['FF%d' % g] if k == i]


def checks(s):
    H = {s.song(i)[0]: s.song(i) for i in range(s.NSONGS)}; T = sorted({t for h in H.values() for t in h[4]}); E = [(t, s.track(t)[1]) for t in T]
    begin = sorted(set(T) | set(H)); near = lambda e: 0 <= begin[bisect.bisect_left(begin, e)] - e < 4 if e <= begin[-1] else True
    first = s.SONGS + 8 * s.NSONGS; W = s.samples()
    return [('entries of the list that name a song', sum(0 < s._at(s.SONGS + 8 * i) < len(s.b) for i in range(s.NSONGS)), s.NSONGS), ('tracks that end where another thing begins', sum(near(e) for _, e in E), len(E)),
            ('waves behind the list and before the first track', sum(first <= w < T[0] for w in W), len(W))]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('cartridge'); p.add_argument('--check', action='store_true'); p.add_argument('--list', action='store_true'); p.add_argument('--out')
    a = p.parse_args(); s = Sound(a.cartridge)
    if a.check:
        for what, x, y in checks(s): print('%-60s %d of %d' % (what, x, y))
    if a.list:
        for i in range(SOUND['songs']): print(i, len(s.song(i)[4]), 'tracks', ', '.join('song %d of Final Fantasy %s' % (n, 'I' * g) for g, n in s.older(i)))
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        for i in range(s.NSONGS):
            with open(os.path.join(a.out, '%s%03d.mid' % ('song' if i < SOUND['songs'] else 'sound', i)), 'wb') as f: f.write(s.song_midi(i))
        for w in s.samples():
            with open(os.path.join(a.out, 'wave%06X.wav' % w), 'wb') as f: f.write(s.sample_wav(w))


if __name__ == '__main__': main()
