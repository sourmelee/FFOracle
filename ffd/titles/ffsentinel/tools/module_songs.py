#!/usr/bin/env python3
"""The songs of a game module: the reference rule of which song plays on a map, and where it is after a while (docs/modules/format.md, "Songs on the maps").

  python3 -B tools/module_songs.py MODULE                         the songs with their files, lengths and maps, and what cannot be heard
  python3 -B tools/module_songs.py MODULE --route 5000 [--out F]  the walk of tools/module_ways.py with the song after every step, a line whenever it changes
  python3 -B tools/module_songs.py MODULE --places [--out F]      which sample of each song is heard so many samples after it began
  python3 -B tools/module_songs.py --rule                         the rule in words

FFSeraph (src/neutral/songs.*, branch `modules`) walks the same route and must play the same song, begun as often: its tests do so on the made-up module
of docs/modules/example-ways, a private run on the owner's modules. The module is only read. For builders: `keep` writes a song into a module.
"""
import argparse
import array
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

RULE = """\
A map names its song by number (`song` of the table maps). Who comes to a map hears its song: when it is the song that plays, it goes on where it is,
otherwise it begins with its first sample and the one before falls silent. -1 says nothing: what plays goes on. A number the table songs does not
have, or whose row names no file that can be played (.ogg, .wav), is silence. A module begins, and a saved game goes on, as if one had come to
the map from a place without a song.

A song plays from its first sample to `loop_last` and goes on from there with `loop_first`, for ever. Without them (-1) the whole file comes round.
`repeats` 0: it is played once, then there is silence, and it is still the song that plays: a map with the same number does not begin it again.
What stands in the file itself about a loop counts only where the table says nothing.

Something may lay a song over the map's (a battle, a chest's few notes). The map's song stands still meanwhile and then goes on where it stood, or
begins again when whoever laid the song over it says so. When one has come to another map in between, the rule above decides at that moment.

A battle: the song the battle names itself (`song` of the table battles), else the one its map names for battles (`battle_song` of maps), is laid over
the map's as the battle begins. -1 in both: the map's song goes on through it. When the battle is won the map's `won_song` is laid over instead (-1: what
plays goes on). When the battle is left the map's song goes on where it stood. A battle out of the menu counts as one on the map
where the party stands. When the game is over one hears the map's `lost_song` (-1: silence)."""

#: the common columns of `songs`, and what holds without them
COLUMNS = {'file': 'text', 'loop_first': 'i32', 'loop_last': 'i32', 'repeats': 'u8'}
WITHOUT = {'loop_first': -1, 'loop_last': -1, 'repeats': 1}
#: the same for the game's own older recording of a song, when it has two: the player chooses (page config)
OLDER = {'file_old': 'text', 'old_first': 'i32', 'old_last': 'i32'}
PLAYED = '.ogg', '.wav'
SILENCE, NOTHING = -1, -1                       # what plays when nothing plays; what a map says when it says nothing
#: for the `from` of a table songs
SAYS = 'loop_first and loop_last: the first and the last sample of what comes round, -1 the whole file; repeats 0: played once (tools/module_songs.py --rule)'


# ---------------------------------------------------------------------------------------------- the files
def wav_head(b, long=None):
    """(rate, channels, frames, where the samples begin) of a WAV of 16 bits, or ValueError. `long`: the bytes of the whole file, when `b` is only its beginning."""
    long = len(b) if long is None else long
    if b[:4] != b'RIFF' or b[8:12] != b'WAVE': raise ValueError('is not a WAV file')
    p, how = 12, None
    while p + 8 <= len(b):
        kind, size = b[p:p + 4], struct.unpack_from('<I', b, p + 4)[0]
        if kind == b'fmt ' and size >= 16: how = struct.unpack_from('<HHIIHH', b, p + 8)
        if kind == b'data':
            if not how or how[0] != 1 or how[5] != 16 or how[1] not in (1, 2) or not 8000 <= how[2] <= 48000: raise ValueError('is not plain samples of 16 bits, one or two channels, 8,000 to 48,000 a second')
            size = min(size, long - p - 8); return how[2], how[1], size // (2 * how[1]), p + 8
        p += 8 + size + (size & 1)
    raise ValueError('has no samples')


def ogg_head(b):
    """(rate, channels, frames) of an Ogg Vorbis file by its first and last page (its beginning and its end are enough), or ValueError."""
    if b[:4] != b'OggS' or b[28:35] != b'\1vorbis' or len(b) < 58: raise ValueError('is not an Ogg Vorbis file')
    channels, rate = b[39], struct.unpack_from('<I', b, 40)[0]; last = b.rfind(b'OggS')
    if channels not in (1, 2) or not 8000 <= rate <= 192000: raise ValueError('has %d channels at %d' % (channels, rate))
    return rate, channels, struct.unpack_from('<q', b, last + 6)[0]


def head(path):
    with open(path, 'rb') as f:
        b, long = f.read(4096), os.fstat(f.fileno()).st_size
        if path.endswith('.ogg') and long > 4096: f.seek(max(4096, long - 65536)); b += f.read()      # a page has 65,307 bytes at most
    return ogg_head(b) if path.endswith('.ogg') else wav_head(b, long)[:3]


def wav(rate, channels, samples):
    """A WAV of samples as they lie (array 'h', or bytes in the order of a WAV)."""
    d = samples if isinstance(samples, (bytes, bytearray)) else (samples if sys.byteorder == 'little' else swapped(samples)).tobytes()
    return b'RIFF' + struct.pack('<I', 36 + len(d)) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, channels, rate, 2 * channels * rate, 2 * channels, 16) + b'data' + struct.pack('<I', len(d)) + bytes(d)


def swapped(samples): s = array.array('h', samples); s.byteswap(); return s


def taken(folder, name, ogg, first=-1, last=-1, repeats=1):
    """An Ogg Vorbis file as the game has it, written unchanged as music/NAME.ogg; the common columns of its row."""
    frames = ogg_head(ogg)[2]
    if last >= frames: raise ValueError('%s: the loop ends at sample %d of %d' % (name, last, frames))
    os.makedirs(os.path.join(folder, 'music'), exist_ok=True)
    with open(os.path.join(folder, 'music', name + '.ogg'), 'wb') as f: f.write(ogg)
    return {'file': name + '.ogg', 'loop_first': first, 'loop_last': last, 'repeats': int(repeats)}


def keep(folder, name, rate, channels, samples, first=-1, last=-1, repeats=1, tool=None):
    """Writes music/NAME.ogg, or NAME.wav where there is no ffmpeg on the machine (`tool`: its path, '' for none), and gives the common columns of its row.
    `samples`: array 'h' or bytes, the channels in turn. An encoder keeps every sample at its place, so a loop's numbers hold for both."""
    tool = shutil.which('ffmpeg') if tool is None else tool; b = wav(rate, channels, samples); os.makedirs(os.path.join(folder, 'music'), exist_ok=True); path = os.path.join(folder, 'music', name)
    if tool:
        with tempfile.TemporaryDirectory() as tmp:
            made = os.path.join(tmp, 'a.ogg'); subprocess.run([tool, '-v', 'error', '-y', '-f', 'wav', '-i', 'pipe:0', '-map_metadata', '-1', '-fflags', '+bitexact', '-flags:a', '+bitexact', '-c:a', 'libvorbis', '-q:a', '5', made], input=b, check=True)
            with open(made, 'rb') as f: ogg = f.read()
        if ogg_head(ogg)[2] != wav_head(b)[2]: raise ValueError('%s: %d samples became %d' % (name, wav_head(b)[2], ogg_head(ogg)[2]))
        with open(path + '.ogg', 'wb') as f: f.write(ogg)
    else:
        with open(path + '.wav', 'wb') as f: f.write(b)
    return {'file': name + ('.ogg' if tool else '.wav'), 'loop_first': first, 'loop_last': last, 'repeats': int(repeats)}


# ---------------------------------------------------------------------------------------------- the rule
class Songs:
    """The songs of a module as the rule has them: `rows` by number."""
    def __init__(self, folder):
        self.folder = folder; read = lambda *p: json.load(open(os.path.join(folder, *p), encoding='utf-8'))
        m = read('module.json'); table = lambda name: read(m['tables'][name])['rows'] if name in m['tables'] else []
        said = lambda column, of='maps': [max(NOTHING, r.get(column, NOTHING)) for r in table(of)]; self.maps, self.fought, self.won, self.lost, self.battles = said('song'), said('battle_song'), said('won_song'), said('lost_song'), said('song', 'battles')
        self.rows = {}; self.start = m.get('start', {}).get('map', '')
        for i, r in enumerate(table('songs')): self.rows.setdefault(-2 - i if r.get('number', i) < 0 else r.get('number', i), {                    # one without a number, which no map can name, is kept below -1
                **WITHOUT, 'name': '', 'file_old': '', 'old_first': -1, 'old_last': -1, **r})

    def of(self, row): return self.maps[row] if 0 <= row < len(self.maps) else NOTHING
    def of_battle(self, row, battle=-1):
        """The song a battle on that map lays over the map's; NOTHING: the map's goes on."""
        own = self.battles[battle] if 0 <= battle < len(self.battles) else NOTHING; return own if own != NOTHING else self.fought[row] if 0 <= row < len(self.fought) else NOTHING
    def of_victory(self, row): return self.won[row] if 0 <= row < len(self.won) else NOTHING
    def of_defeat(self, row): return self.lost[row] if 0 <= row < len(self.lost) else NOTHING
    def heard(self, number): return number in self.rows and self.rows[number]['file'].endswith(PLAYED)

    def frames(self, number):
        r = self.rows[number]; return head(os.path.join(self.folder, 'music', r['file']))[2]

    def loop(self, number):
        """(first, last) of what comes round, or None for a song that is played once."""
        r = self.rows[number]; n = self.frames(number)
        if not r['repeats']: return None
        first, last = (r['loop_first'], min(r['loop_last'], n - 1)) if 0 <= r['loop_first'] < r['loop_last'] and r['loop_first'] < n - 1 else (0, n - 1); return first, last

    def sample(self, number, after):
        """Which sample of the file is heard `after` samples of its beginning; -1: none, it is over."""
        loop = self.loop(number)
        if loop is None: r = self.rows[number]; end = min(r['loop_last'], self.frames(number) - 1) if r['loop_last'] > 0 else self.frames(number) - 1; return after if after <= end else -1
        first, last = loop; return after if after <= last else first + (after - first) % (last - first + 1)


class Playing:
    """What plays: `number` of the song, SILENCE for none; `begun` counts how often a song was begun."""
    def __init__(self, songs): self.songs, self.number, self.begun = songs, SILENCE, 0
    def arrive(self, row):
        says = self.songs.of(row)
        if says == NOTHING: return
        number = says if self.songs.heard(says) else SILENCE
        if number == self.number: return
        self.number = number; self.begun += number != SILENCE


def route(folder, many, through=False):
    """[(step, row of maps, song, begun)] of the route of tools/module_ways.py: the first line is where the module begins (step 0), then one whenever the map or the song is another."""
    import module_ways
    module_ways.Land.through = through; w = module_ways.Ways(folder); p = Playing(Songs(folder)); p.arrive(w.begin[0]); row = w.begin[0]; out = [(0, row, p.number, p.begun)]
    for n, (_what, where) in enumerate(w.route(many), 1):
        if where[0] == row: continue
        row = where[0]; p.arrive(row); out.append((n, row, p.number, p.begun))
    return out


def places(folder):
    """[(song, samples after its beginning, sample heard)] around the seams of every song that can be heard: the end of the first round, of the second, and far on."""
    s = Songs(folder); out = []
    for number in sorted(s.rows):
        if not s.heard(number): continue
        loop = s.loop(number); n = s.frames(number); first, last = loop or (0, s.rows[number]['loop_last'] if 0 < s.rows[number]['loop_last'] < n else n - 1); round_ = last - first + 1
        for after in sorted({0, 1, first, last - 1, last, last + 1, last + 2, last + round_, last + round_ + 1, last + 7 * round_ + 3}): out.append((number, after, s.sample(number, after)))
    return out


def listing(folder):
    s = Songs(folder); on = {}; lines = []; fights = {*s.fought, *s.won, *s.lost, *s.battles}
    for r in s.maps: on[r] = on.get(r, 0) + 1
    for number, r in sorted(s.rows.items()):
        if not s.heard(number): lines.append('%4s  %-34s %-30s %4d maps' % ('-' if number < 0 else number, r['name'][:34], 'not to be heard: ' + (r['file'] or 'no file'), on.get(number, 0))); continue
        rate, channels, n = head(os.path.join(folder, 'music', r['file'])); loop = s.loop(number)
        lines.append('%4s  %-34s %5.1f s %-22s %4d maps  %s%s' % ('-' if number < 0 else number, r['name'][:34], n / rate, 'once' if loop is None else 'again from %.1f s' % (loop[0] / rate), on.get(number, 0), r['file'], ('  and ' + r['file_old'] if r['file_old'] else '') + ('  (battles)' if number in fights and number >= 0 else '')))
    here = sum(v for k, v in on.items() if s.heard(k)); lines.append('%d songs, %d to be heard; of %d maps %d have a song one hears, %d say nothing, %d are silent' % (len(s.rows), sum(map(s.heard, s.rows)), len(s.maps), here, on.get(NOTHING, 0), len(s.maps) - here - on.get(NOTHING, 0)))
    return lines


def example(folder):
    """Gives the made-up module of the ways its songs: a WAV whose samples count (so that what is heard says where it is), one that is played once, an Ogg, one nobody can play, two without a number."""
    import math
    count = lambda n: array.array('h', range(n)); tone = array.array('h', (int(9000 * math.sin(2 * math.pi * 440 * i / 22050) * (1 - (i % 5512) / 5512)) for i in range(33072)))
    rows = [{'number': 10, 'name': 'Open land', **keep(folder, 'open-land', 8000, 1, count(6000), 1000, 4999, tool=''), 'file_old': 'open-land-old.wav', 'old_first': 0, 'old_last': 2999},
            {'number': 11, 'name': 'A town', **keep(folder, 'a-town', 22050, 1, tone, 11024, 33071)}, {'number': 12, 'name': 'The cellar', **keep(folder, 'the-cellar', 8000, 1, count(3000), repeats=0, tool='')},
            {'number': 13, 'name': 'Heard by nobody', 'file': 'heard-by-nobody.mid', 'loop_first': -1, 'loop_last': -1, 'repeats': 1},
            {'number': NOTHING, 'name': '', 'file': 'open-land-old.wav', 'loop_first': -1, 'loop_last': -1, 'repeats': 1}, {'number': NOTHING, 'name': 'No map names it', 'file': 'the-cellar.wav', 'loop_first': -1, 'loop_last': -1, 'repeats': 0}]
    keep(folder, 'open-land-old', 8000, 1, count(3000), tool='')
    for r in rows: r.setdefault('file_old', ''); r.setdefault('old_first', -1); r.setdefault('old_last', -1)
    source = {'game': 'example', 'edition': 'made up for this page', 'from': 'tools/module_songs.py, example; ' + SAYS}
    return {'table': 'songs', 'source': source, 'columns': {'number': 'i16', 'name': 'text', **COLUMNS, **OLDER}, 'rows': rows}, [10, 11, NOTHING, 12, 99]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('module', nargs='?'); ap.add_argument('--route', type=int, metavar='STEPS'); ap.add_argument('--places', action='store_true'); ap.add_argument('--out', metavar='FILE'); ap.add_argument('--through', action='store_true', help='with walls that stop nobody'); ap.add_argument('--rule', action='store_true')
    a = ap.parse_args()
    if a.rule: print(RULE); return 0
    if not a.module: ap.error('the folder of a module is needed')
    lines = [' '.join(map(str, r)) for r in (route(a.module, a.route, a.through) if a.route else places(a.module))] if a.route or a.places else listing(a.module); text = ''.join(s + '\n' for s in lines)
    if a.out:
        with open(a.out, 'w', encoding='ascii', newline='\n') as f: f.write(text)
    else: sys.stdout.write(text)
    return 0


if __name__ == '__main__': sys.exit(main())
