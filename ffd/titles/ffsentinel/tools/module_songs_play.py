#!/usr/bin/env python3
"""Plays the songs of a console game into a game module that is already built: the game's own sound program on the bench where there is one, else its reader and a plain model of the chip.

  python3 -B tools/module_songs_play.py MODULE GAME                     the songs the module's maps name, those that are not there yet; GAME: the disc, cartridge or folder the module was built from
  python3 -B tools/module_songs_play.py MODULE GAME --songs all         every song of the game; or numbers: --songs 3,6,17
  python3 -B tools/module_songs_play.py MODULE GAME --minutes 2.5       begins no song after so long; run it again to go on where it stopped
  python3 -B tools/module_songs_play.py MODULE --from OTHER             takes the songs of the same module built before instead of playing them again
  python3 -B tools/module_songs_play.py --list                          the modules it knows

It writes MODULE/music/ (Ogg where ffmpeg is on the machine, else WAV), the table `songs` with the common columns (docs/modules/format.md, "Songs on the maps"), `maps.song` where the module's recipe names a song for a map
and the table has none, and packs the module again. A song costs about a fifth of its length on one processor with numpy; the songs share the processors. The module is the owner's game: it stays on his machine.
"""
import argparse
import concurrent.futures
import importlib
import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import module_check as C
import module_songs as S

KEPT = {}                                       # {path: (the process that opened it, the game)}


def opened(how, path):
    """The game, opened once in every process: workers must not share the place in a file. What has been gathered from it already (the songs of a disc) comes along."""
    who, game = KEPT.get(path, (None, None))
    if who != os.getpid():
        old, game = game, how.open(path)
        for k in ('kept_songs', '_kept'):
            if hasattr(old, k): setattr(game, k, getattr(old, k))
        KEPT[path] = os.getpid(), game
    return game


class PlayStation:
    """A disc whose sound program runs on the bench: `reader` opens it (`opened`), `sound` has the Driver and says which songs there are (`song_numbers`)."""
    def __init__(self, reader, opened, sound, source): self.reader, self.opened, self.sound, self.source = reader, opened, sound, source
    def open(self, path): return getattr(importlib.import_module(self.reader), self.opened)(path)
    def numbers(self, game): return importlib.import_module(self.sound).song_numbers(game)

    def play(self, game, n):
        import psx_songs
        sound = importlib.import_module(self.sound); one = psx_songs.render(lambda chip: sound.Driver(game, chip=chip), n, getattr(sound, 'LONGEST', 900.0)); return one.samples(min(1.0, 32000 / max(1.0, one.top()))), 44100, 2, one.first, one.last, one.repeats, one.said


class Advance:
    """A cartridge for Game Boy Advance whose sound program runs on the bench (tools/gba_sound.py)."""
    source = 'played by the cartridge\'s own sound program on the bench, its recorded waves with their fractions, the console\'s simple voices from their public description (tools/gba_sound.py)'

    def __init__(self, numbers): self.numbers_ = numbers
    def open(self, path): import gba_sound; return gba_sound.cartridge(path)

    def numbers(self, game):
        at = lambda n: int.from_bytes(game[0][game[1] + 8 * n:game[1] + 8 * n + 4], 'little') & 0x1FFFFFF
        return [n for n in self.numbers_ if game[0][at(n)]]                                                                    # a song without a track is none

    def play(self, game, n):
        import gba_sound
        one = gba_sound.play(game, n); return one.samples(min(self.LOUD, 32000 / max(1.0, one.top()))), 44100, 2, one.first, one.last, one.repeats, one.said

    LOUD = 1.6                                                                                                                 # the console leaves room for eight voices at their loudest


class Famicom:
    """A cartridge whose sound routine is written again as a Player, a picture of the screen at a time, and a plain model of the chip (tools/ff3_nes_sound.py, render)."""
    LONGEST, SETTLE = 900.0, .5

    def __init__(self, sound, begin, where, numbers, kinds): self.sound, self.begin, self.where, self.numbers_, self.kinds = sound, begin, where, numbers, kinds; self.source = 'played by the game\'s sound routine as tools/%s.py writes it again, into a plain model of the chip (tools/ff3_nes_sound.py, render)' % sound

    def open(self, path):
        m = importlib.import_module(self.sound); reader = self.sound.replace('_sound', ''); return m.Sound(path if reader == 'ff3_nes' else getattr(importlib.import_module(reader), 'Rom')(path))

    def numbers(self, _game): return self.numbers_

    def play(self, game, n):
        import array
        import psx_songs as P
        import ff3_nes_sound as N
        m = importlib.import_module(self.sound); player = self.begin(m, game, n); frames, seen, begin, before = [], {}, None, None; more = int(self.SETTLE * N.FRAMES) + 2
        while len(frames) < self.LONGEST * N.FRAMES:
            now = self.where(player)                                                              # where its voices stand in the song, as psx_songs.where says it; None once all have ended
            if now is None: break
            if now != before:
                if now in seen: begin, end = seen[now], len(frames); break
                seen[now] = len(frames); before = now
            frames.append(player.frame())
        else: raise ValueError('neither ends nor comes round')
        frames += [player.frame() for _i in range(more if begin is not None else 30)]; b = array.array('h'); b.frombytes(N.render(frames, self.kinds)); x = [float(v) for v in b]; at = lambda f: int(f * N.RATE / N.FRAMES); np = P.np
        if np is not None: x = np.array(x, dtype=np.float32)
        copy = lambda: x.copy() if np is not None else list(x)
        if begin is None: return P.Song(copy(), copy(), -1, -1, 0, '').samples(), N.RATE, 2, -1, -1, 0, 'ends after %.1f seconds' % (len(frames) / N.FRAMES)
        one = P.closed(copy(), copy(), at(begin) + int(self.SETTLE * N.RATE), at(end) - at(begin), 'goes round from %.1f seconds on, %.1f seconds long' % (begin / N.FRAMES, (end - begin) / N.FRAMES), N.RATE)
        mono = one.samples(); mono = b''.join(mono[i:i + 2] for i in range(0, len(mono), 4)); return mono, N.RATE, 1, one.first, one.last, 1, one.said


def famicom_one(p): return None if p.ended else tuple((v['ptr'], v['wait'], v['loop']) for v in p.v)
def famicom_two(p): return None if all(x is None for x in p.ptr) else tuple(p.ptr) + tuple(p.wait) + tuple(l if x is not None else 0 for x, l in zip(p.ptr, p.loop))
def famicom_three(p): return tuple((v.p, v.wait, v.depth & 3, tuple(v.counts) if v.depth >= 0 else ()) if v.on else None for v in p.v) if any(v.on for v in p.v) else None


class Files:
    """A game that keeps its songs as Ogg Vorbis files with a head that says what comes round: Dimensions for Android (raw_obb: snd0_N.dat, bgm_loop.dat)."""
    source = 'the game\'s own files snd0_N.dat without their head of 16 bytes (magic, length, first and last sample of what comes round); repeats: bgm_loop.dat (FFOracle docs/formats/audio.md)'

    def open(self, path):
        import struct
        with open(os.path.join(path, 'bgm_loop.dat'), 'rb') as f: b = f.read()
        return path, b[2:2 + struct.unpack_from('>H', b, 0)[0]]

    def numbers(self, game): return [n for n in range(1, 256) if os.path.isfile(os.path.join(game[0], 'snd0_%d.dat' % n))]

    def play(self, game, n):
        import struct
        with open(os.path.join(game[0], 'snd0_%d.dat' % n), 'rb') as f: b = f.read()
        again = n < len(game[1]) and bool(game[1][n]); first = last = -1
        if b[:4] == b'mtxs': _long, first, last = struct.unpack_from('<3I', b, 4); b = b[16:]                    # a few songs have no such head: the whole file
        if b[:4] != b'OggS': raise ValueError('is no song')
        last = min(last, S.ogg_head(b)[2] - 1) if last > 0 else last                                    # its end can stand one behind the last sample (songs 40 and 42)
        return b, 0, 0, first if again else -1, last if again else -1, int(again), 'comes round' if again else 'played once'


class FamicomThree(Famicom):
    def __init__(self): super().__init__('ff3_nes_sound', lambda m, game, n: m.player(game, song=n), famicom_three, range(65), (0, 1, 2, 3, 4))

    def of_a_choice(self, game, n):
        """A map's song from 80h on is a choice by flags (tools/ff3_nes.py, Scripts.songs): the one of a new game, in which no flag is set."""
        import ff3_nes
        return next((song for on, _off, song in ff3_nes.Scripts(game.r).songs(n & 7) or () if not on), n)


GAMES = {'ff7': PlayStation('ff7_psx', 'Game', 'ff7_sound', 'played by the game\'s own sound program on the bench into a model of the chip with its echo (tools/ff7_sound.py, Driver; tools/psx_songs.py); the number is what a song calls itself'),
         'ff8': PlayStation('ff8_psx', 'Disc', 'ff8_sound', 'played by the game\'s own sound program on the bench into a model of the chip with its echo (tools/ff8_sound.py, Driver; tools/psx_songs.py)'),
         'ff9': PlayStation('ff9_psx', 'Disc', 'ff9_sound', 'played by the game\'s own sound program on the bench into a model of the chip with its echo (tools/ff9_sound.py, Driver; tools/psx_songs.py)'),
         'ff1-famicom': Famicom('ff1_nes_sound', lambda m, game, n: m.Player(game, n), famicom_one, range(1, 25), (0, 1, 2)),
         'ff2-famicom': Famicom('ff2_nes_sound', lambda m, game, n: m.Player(game, game.song(n)), famicom_two, range(1, 31), (0, 1, 2)),
         'ff3-famicom': FamicomThree(),
         'ff4-advance': Advance(range(151, 221)), 'ff5-advance': Advance(range(72)), 'ff6-advance': Advance(range(85)),
         'ffd': Files()}


def one(module, path, folder, n, name, tool):
    """In a worker: (n, the common columns of the song's row, what was heard), or what went wrong."""
    try:
        how = GAMES[module]; samples, rate, channels, first, last, repeats, said = how.play(opened(how, path), n)
        if not rate: return n, S.taken(folder, name, samples, first, last, repeats), said                        # an Ogg already
        return n, S.keep(folder, name, rate, channels, samples, first, last, repeats, tool), said
    except Exception as e: return n, None, '%s: %s' % (type(e).__name__, e)


def recipe(module):
    """The module's recipe, or one that says nothing."""
    path = os.path.join(HERE, '..', 'data', module + '_module_recipe.json')
    if not os.path.isfile(path): return {'maps': []}
    with open(path, encoding='utf-8') as f: return json.load(f)


def recipe_songs(module):
    """{map: the song the module's recipe names for it}."""
    return {m['name']: m['song'] for m in recipe(module)['maps'] if 'song' in m}


def named_songs(module):
    """{number: (name, file)} as the recipe has them; the discs have no titles."""
    return {s['number']: (s['name'], s['file']) for s in recipe(module).get('songs', ())}


def of_recipe(module, game, book, folder, source, log=print):
    """For the builder: the table `songs` of a recipe's `songs`, each played into FOLDER/music."""
    rows = []
    for s in book['songs']:
        log('song %d, %s ...' % (s['number'], s['name'])); samples, rate, channels, first, last, repeats, _said = GAMES[module].play(game, s['number']); rows.append({'number': s['number'], 'name': s['name'], **S.keep(folder, s['file'], rate, channels, samples, first, last, repeats)})
    return {'table': 'songs', 'source': dict(source, **{'from': GAMES[module].source + '; ' + S.SAYS}), 'columns': {'number': 'u16', 'name': 'text', **S.COLUMNS}, 'rows': rows}


class Module:
    """The tables `maps` and `songs` of a built module, read, changed and written back."""
    def __init__(self, folder):
        self.folder = folder; self.manifest = self.read('module.json'); self.id = self.manifest['id']; self.at = self.manifest['tables']; self.maps = self.read(self.at['maps']) if 'maps' in self.at else None
        self.songs = self.read(self.at['songs']) if 'songs' in self.at else None

    def read(self, *p):
        with open(os.path.join(self.folder, *p), encoding='utf-8') as f: return json.load(f)

    def write(self, value, *p):
        path = os.path.join(self.folder, *p)
        with open(path + '.new', 'w', encoding='utf-8', newline='\n') as f: f.write(json.dumps(value, indent=1, ensure_ascii=False) + '\n')
        os.replace(path + '.new', path)

    def name_maps(self, songs):
        """`maps.song` by the recipe, where the table does not say it; a module of one place may have no table `maps` yet."""
        if not songs or self.maps is not None and 'song' in self.maps['columns']: return 0
        if self.maps is None: self.maps = {'table': 'maps', 'source': dict(self.manifest['sources'][0], **{'from': 'the recipe'}), 'columns': {'map': 'text'}, 'rows': [{'map': k} for k in songs]}; self.at['maps'] = 'tables/maps.json'
        self.maps['columns']['song'] = 'i16'
        for r in self.maps['rows']: r['song'] = songs.get(r['map'], S.NOTHING)
        self.write(self.maps, self.at['maps']); return sum(r['song'] >= 0 for r in self.maps['rows'])

    def settle_choices(self, how, game):
        """Maps whose song is a choice by what the story has done get the one of a new game; the choice stays beside it as `song_choice`."""
        if not hasattr(how, 'of_a_choice') or self.maps is None or 'song_choice' in self.maps['columns']: return 0
        self.maps['columns']['song_choice'] = 'i16'; many = 0
        for r in self.maps['rows']:
            r['song_choice'] = r['song'] & 7 if r['song'] >= 0x80 else -1
            if r['song'] >= 0x80: r['song'] = how.of_a_choice(game, r['song']); many += 1
        self.write(self.maps, self.at['maps']); return many

    def table(self, numbers, source):
        """The table `songs` with a row for every song of the game and all common columns; what stands there already stays, a MIDI moves to the column `notes`."""
        t = self.songs or {'table': 'songs', 'source': dict(source), 'columns': {}, 'rows': []}; rows = {r.get('number', i): r for i, r in enumerate(t['rows'])}; t['source'] = dict(t['source'], **{'from': source['from']}) if not self.songs else t['source']
        for c, kind in {'number': 'u16', 'name': 'text', **S.COLUMNS}.items(): t['columns'].setdefault(c, kind)
        for i, r in enumerate(t['rows']): r.setdefault('number', i)
        for n in numbers:
            if n not in rows: rows[n] = {'number': n}; t['rows'].append(rows[n])
        if any((r.get('file') or '').endswith('.mid') for r in t['rows']): t['columns'].setdefault('notes', 'text')
        for r in t['rows']:
            if (r.get('file') or '').endswith('.mid'): r['notes'], r['file'] = r['file'], ''
            for c, kind in t['columns'].items(): r.setdefault(c, {**S.WITHOUT, 'name': '', 'file': '', 'notes': ''}.get(c, '' if kind == 'text' else 0))
        t['rows'].sort(key=lambda r: r['number']); self.songs = t; return {r['number']: r for r in t['rows']}

    def keep(self): self.at.setdefault('songs', 'tables/songs.json'); self.write(self.songs, self.at['songs']); self.write(self.manifest, 'module.json')

    def pack(self):
        m, tables = C.load(self.folder); b = C.pack(tables); C.need(C.same(tables, C.read(b)), 'the packed tables do not come back as written')
        with open(os.path.join(self.folder, 'tables.ffmd.new'), 'wb') as f: f.write(b)
        os.replace(os.path.join(self.folder, 'tables.ffmd.new'), os.path.join(self.folder, 'tables.ffmd'))
        with open(os.path.join(self.folder, 'ffseraph-game.txt'), 'w', encoding='utf-8', newline='\n') as f: f.write(C.card(m))


def taken(module, other):
    """The songs of the same module built before: files, rows and what its maps name. A song the new module already plays stays as it is, file and row. Returns (files copied, maps whose song was set)."""
    old = Module(other)
    if old.id != module.id or not old.songs: raise SystemExit('%s is no module %s with songs' % (other, module.id))
    os.makedirs(os.path.join(module.folder, 'music'), exist_ok=True); many = 0; rows = (module.songs or {'rows': []})['rows']
    mine = {r.get('number', i): r for i, r in enumerate(rows) if (r.get('file') or '').endswith(S.PLAYED) and os.path.isfile(os.path.join(module.folder, 'music', r['file']))}
    for i, r in enumerate(old.songs['rows']):
        if r.get('number', i) in mine: continue
        for c in ('file', 'file_old', 'notes'):
            if r.get(c) and not os.path.isfile(os.path.join(module.folder, 'music', r[c])): shutil.copyfile(os.path.join(other, 'music', r[c]), os.path.join(module.folder, 'music', r[c])); many += 1
    here, theirs = module.maps, old.maps; lack = [c for c in ('song', 'song_choice') if theirs and c in theirs['columns'] and (here is None or c not in here['columns'])]; songs = 0
    if lack and here is not None and 'song' not in lack and [r['map'] for r in here['rows']][:len(theirs['rows'])] != [r['map'] for r in theirs['rows']]: raise SystemExit('the maps of the two modules stand in another order')
    if lack and here is None: module.maps, module.at['maps'] = theirs, 'tables/maps.json'; module.write(theirs, module.at['maps']); songs = len(theirs['rows'])
    elif lack:                                                                                      # by the name of the map; two rows of one name have one song
        by = {r['map']: r for r in theirs['rows'] if r['map']}; pairs = zip(here['rows'], theirs['rows']) if 'song' not in lack else ((r, by.get(r['map'], {})) for r in here['rows'])
        for r, t in pairs:
            for c in ('song', 'song_choice'):
                if c in theirs['columns']: r[c] = t.get(c, S.NOTHING)
            songs += r['song'] >= 0
        for r in here['rows'][len(theirs['rows']):] if 'song' not in lack else ():                     # maps that came behind the old ones since: the song they say
            if 'song_choice' in theirs['columns']: r['song_choice'] = S.NOTHING
            songs += r['song'] >= 0
        for c in ('song', 'song_choice'):
            if c in theirs['columns']: here['columns'][c] = theirs['columns'][c]
        module.write(here, module.at['maps'])
    table = old.songs; blank = {c: '' if kind == 'text' else 0 for c, kind in table['columns'].items()}
    for c, kind in (module.songs or {'columns': {}})['columns'].items() if mine else (): table['columns'].setdefault(c, kind)
    table['rows'] = [mine.get(r.get('number', i), r) for i, r in enumerate(table['rows'])] + [r for n, r in mine.items() if n not in {r.get('number', i) for i, r in enumerate(old.songs['rows'])}]
    for r in table['rows']:
        for c, kind in table['columns'].items(): r.setdefault(c, {**blank, **S.WITHOUT}.get(c, '' if kind == 'text' else 0))
    module.songs = table; module.keep(); return many, songs


def play(folder, path, which='maps', jobs=0, minutes=0.0, tool=None, say=print):
    """Returns (songs played now, songs wanted that are still to be played, what went wrong)."""
    begun = time.time(); module = Module(folder)
    if module.id not in GAMES: raise SystemExit('no songs are known for the module %s; it knows %s' % (module.id, ', '.join(sorted(GAMES))))
    how = GAMES[module.id]; game = opened(how, path); numbers = list(how.numbers(game)); named = module.name_maps(recipe_songs(module.id)); source = dict(module.manifest['sources'][0], **{'from': how.source + '; ' + S.SAYS})
    if named: say('maps.song: %d maps, from the recipe' % named)
    if many := module.settle_choices(how, game): say('maps.song: %d maps choose by the story, now as in a new game' % many)
    rows = module.table(numbers, source); names = named_songs(module.id); on_maps = {r['song'] for r in module.maps['rows']} if module.maps and 'song' in module.maps['columns'] else set()
    want = numbers if which == 'all' else [n for n in numbers if n in on_maps] if which == 'maps' else [int(n) for n in which.split(',')]
    if bad := [n for n in want if n not in rows]: raise SystemExit('the game has no song ' + ', '.join(map(str, bad)))
    there = lambda n: rows[n]['file'].endswith(S.PLAYED) and os.path.isfile(os.path.join(folder, 'music', rows[n]['file']))
    for n, (name, _file) in names.items():
        if n in rows and not rows[n]['name']: rows[n]['name'] = name
    called = lambda n: names[n][1] if n in names else os.path.splitext(rows[n]['notes'])[0] if rows[n].get('notes') else 'song-%02d' % n; todo = [n for n in want if not there(n)]; module.keep(); made, wrong = [], []; jobs = jobs or os.cpu_count() or 1; rest = list(todo)

    def done(n, columns, said):
        if columns is None: wrong.append((n, said)); say('song %d: %s' % (n, said)); return
        rows[n].update(columns); made.append(n); module.keep(); say('song %d: %s' % (n, said))

    if jobs == 1:
        while rest and (not minutes or time.time() - begun < 60 * minutes): done(*one(module.id, path, folder, (n := rest.pop(0)), called(n), tool))
    else:
        with concurrent.futures.ProcessPoolExecutor(jobs) as pool:
            running = set()
            while running or rest:
                while rest and len(running) < jobs and (not minutes or time.time() - begun < 60 * minutes): n = rest.pop(0); running.add(pool.submit(one, module.id, path, folder, n, called(n), tool))
                if not running: break
                ready, running = concurrent.futures.wait(running, return_when=concurrent.futures.FIRST_COMPLETED)
                for f in ready: done(*f.result())
    module.pack(); return made, [n for n in want if not there(n)], wrong


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('module', nargs='?'); p.add_argument('game', nargs='?'); p.add_argument('--songs', default='maps', help='maps (those the maps name), all, or numbers with commas'); p.add_argument('--from', dest='old', metavar='OTHER')
    p.add_argument('--jobs', type=int, default=0, help='how many songs at a time (0: as many as processors)'); p.add_argument('--minutes', type=float, default=0.0); p.add_argument('--list', action='store_true'); a = p.parse_args()
    if a.list: print('\n'.join('%s: %s' % (k, v.source) for k, v in sorted(GAMES.items()))); return 0
    if not a.module or not (a.game or a.old): p.error('give a module and the game it was built from, or --from another build of the module')
    if a.old: module = Module(a.module); print('%d files taken, the song of %d maps' % taken(module, a.old)); module.pack(); return 0
    made, left, wrong = play(a.module, a.game, a.songs, a.jobs, a.minutes); print('%d songs played now, %d still to play%s' % (len(made), len(left) - len(wrong), ', %d went wrong' % len(wrong) if wrong else '')); return 1 if wrong else 0


if __name__ == '__main__': sys.exit(main())
