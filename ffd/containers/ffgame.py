"""Games made with FFArchitect: ``.ffgame`` files, read over the reader's own Final Fantasy Dimensions files.

A game file holds what its maker changed and made, never the original: changed files as pieces that point into the
original's, pictures drawn over an original the same way, own pictures and sounds whole. The format ``ffgame/1`` is
specified in FFSeraph ``docs/GAME_LIBRARY.md``; this is an independent reader. Nothing is written to disk.

* :class:`GameFile` reads and checks one file; ``build(get)`` gives its files, made from the original's.
* :class:`GameAssets` is an ``AssetSource`` that shows the game: its files first, then the original's.
* :func:`merged` is the same as a whole ``{name: bytes}``, for :class:`ffd.data.ffdata.FFData`.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import struct
import zipfile
import zlib
from collections import OrderedDict
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from typing import Callable, Optional

from ..services.assets import AssetSource, decode_image_bytes
from .obb import convert_for_proper_mode

SUFFIX = '.ffgame'
FORMAT = 'ffgame/1'
FEATURES = {'own pictures and sounds'}
KINDS = (('base', 'game', {'ffd'}), ('content', None, {'ffd-files'}), ('ruleset', None, {'ffd'}))
FILE_LIMIT, INFO_LIMIT, ENTRY_LIMIT, SIDE_LIMIT = 64 << 20, 4 << 20, 20000, 4096
ID = re.compile(r'[a-z0-9][a-z0-9-]{7,63}')
NAME = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}')
SHA = re.compile(r'[0-9a-f]{64}')
SONG = re.compile(r'snd([01]_\d+)\.ogg')
DAMAGED = 'This game file is damaged or not a game file. Get it again from its maker.'
FAILURES = (zipfile.BadZipFile, zlib.error, UnicodeDecodeError, json.JSONDecodeError, NotImplementedError, RuntimeError, KeyError,
            TypeError, AttributeError, IndexError, EOFError, RecursionError, struct.error)


class GameFileError(ValueError):
    """The file is no game file, is damaged, needs a newer FFOracle or other original files."""


def _need(ok, text=DAMAGED):
    if not ok:
        raise GameFileError(text)


def _facts(data: bytes) -> dict:
    return {'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def _pixels(raw: Optional[bytes]):
    """([width, height], RGBA bytes) of a picture in any of the game's packings, or (None, b'')."""
    image = decode_image_bytes(raw) if raw else None
    return ([image.width, image.height], image.tobytes()) if image is not None else (None, b'')


def rebuild(pieces: bytes, sources: list, size: int) -> bytes:
    """Pieces of ``sources`` (1, u16 source, u32 offset, u32 length) and new bytes (2, u32 length, bytes)."""
    out, at = bytearray(), 0
    while at < len(pieces):
        kind = pieces[at]
        if kind == 1:
            source, offset, length = struct.unpack_from('<HII', pieces, at + 1)
            at += 11
            _need(source < len(sources) and offset + length <= len(sources[source]))
            out += sources[source][offset:offset + length]
        else:
            _need(kind == 2)
            length, = struct.unpack_from('<I', pieces, at + 1)
            at += 5
            _need(at + length <= len(pieces))
            out += pieces[at:at + length]
            at += length
        _need(len(out) <= size)
    return bytes(out)


def extracted(get: Callable, name: str) -> Optional[bytes]:
    """A file under the name that extraction gives it, also from the raw files of the expansion file."""
    raw = get(name)
    if raw is None and not name.endswith('.dat'):
        raw = get(f'{PurePosixPath(name).stem}.dat')
        if raw is not None:
            converted, raw, _kind = convert_for_proper_mode(f'{PurePosixPath(name).stem}.dat', raw)
            raw = raw if converted == name else None
    return raw


class GameFile:
    """One checked ``.ffgame``. The original's files are not needed to read it, only to :meth:`build`."""

    def __init__(self, path):
        self.path = str(path)
        try:
            with zipfile.ZipFile(self.path) as archive:
                names = archive.namelist()
                _need(len(names) == len(set(names)) <= ENTRY_LIMIT and 'game.json' in names)
                self.info = info = json.loads(self._read(archive, 'game.json', INFO_LIMIT).decode('utf-8'))
                self._check(info, set(names))
                self._parts = {name: self._read(archive, name, FILE_LIMIT) for name in names if name.split('/')[0] in ('changes', 'files', 'pictures')}
        except FAILURES:
            raise GameFileError(DAMAGED) from None
        self.id, self.title, self.author, self.version, self.saves = (info[key] for key in ('id', 'title', 'author', 'version', 'saves'))
        self.changes, self.own, self.pictures = info['changes'], info.get('own', {}), info.get('pictures', {})

    @staticmethod
    def _read(archive, name, limit) -> bytes:
        entry = archive.getinfo(name)
        _need(entry.file_size <= limit)
        with archive.open(entry) as stream:
            data = stream.read(limit + 1)
        _need(len(data) <= limit)
        return data

    @staticmethod
    def _check(info, names):
        _need(isinstance(info, dict))
        newer = 'This game needs a newer FFOracle.'
        _need(isinstance(info.get('format'), str) and info['format'].startswith('ffgame/'))
        _need(info['format'] == FORMAT and set(info.get('needs') or ()) <= FEATURES, newer)
        for key, inside, known in KINDS:
            _need((info[key][inside] if inside else info[key]) in known, newer)
        _need(ID.fullmatch(info['id']) and type(info['saves']) is int and 0 < info['saves'] < 10 ** 9)
        # FFSeraph's game card stores these as individual UTF-8 lines.
        for key in ('title', 'author', 'version'):
            value = info[key]
            _need(isinstance(value, str) and value.isprintable() and len(value.encode('utf-8')) <= 200)
        _need(info['title'].strip())
        _need(isinstance(info.get('description'), str) and len(info['description']) <= 4000)
        files, pictures = info['base']['files'], info['base'].get('pictures', {})
        for name, facts in (*files.items(), *info['changes'].items(), *info.get('own', {}).items()):
            _need(NAME.fullmatch(name) and type(facts['size']) is int and 0 <= facts['size'] <= FILE_LIMIT and SHA.fullmatch(facts['sha256']))
        for name, facts in (*pictures.items(), *info.get('pictures', {}).items()):
            width, height = facts['size']
            _need(NAME.fullmatch(name) and name.endswith('.png') and SHA.fullmatch(facts['sha256'])
                  and all(type(side) is int and 0 < side <= SIDE_LIMIT for side in (width, height)))
        for name, facts in info['changes'].items():
            _need(f'changes/{name}' in names and all(source in files for source in facts['from']))
        for name in info.get('own', {}):
            _need(f'files/{name}' in names and name.endswith(('.png', '.ogg')))
        for name, facts in info.get('pictures', {}).items():
            _need(f'pictures/{name}' in names and facts['from'] in pictures)

    def __str__(self):
        return ' '.join(part for part in (self.title, self.version, f'by {self.author}' if self.author else '') if part)

    def __len__(self):
        """How many files of the original it changes or adds to."""
        return len(self.changes) + len(self.own) + len(self.pictures)

    def missing(self, get: Callable) -> list:
        """The names of the original's files that are not the ones this game was made from."""
        base = self.info['base']
        wrong = [name for name, facts in base['files'].items()
                 if (raw := extracted(get, name)) is None or _facts(raw) != {key: facts[key] for key in ('size', 'sha256')}]
        for name, facts in base.get('pictures', {}).items():
            size, pixels = _pixels(extracted(get, name))        # by pixels: every extractor packs a picture in its own way
            if size != facts['size'] or hashlib.sha256(pixels).hexdigest() != facts['sha256']:
                wrong.append(name)
        return wrong

    def build(self, get: Callable) -> dict:
        """{name: bytes} of everything the game has of its own; ``get(name)`` gives the original's files."""
        if wrong := self.missing(get):
            edition = self.info['base'].get('edition')
            raise GameFileError(f'“{self.title}” was made from other Final Fantasy Dimensions files'
                                + (f' (Android {edition})' if edition else '') + f'. Different or missing: {", ".join(wrong[:3])}'
                                + (f' and {len(wrong) - 3} more' if len(wrong) > 3 else '') + '.')
        out = {}
        try:
            for name, facts in self.changes.items():
                out[name] = rebuild(self._parts[f'changes/{name}'], [extracted(get, source) for source in facts['from']], facts['size'])
                _need(_facts(out[name]) == {key: facts[key] for key in ('size', 'sha256')})
            for name, facts in self.own.items():
                out[name] = self._parts[f'files/{name}']
                _need(_facts(out[name]) == {key: facts[key] for key in ('size', 'sha256')})
            for name, facts in self.pictures.items():
                width, height = facts['size']
                pixels = rebuild(self._parts[f'pictures/{name}'], [_pixels(extracted(get, facts['from']))[1]], 4 * width * height)
                _need(len(pixels) == 4 * width * height and hashlib.sha256(pixels).hexdigest() == facts['sha256'])
                out[name] = _png(width, height, pixels)
        except FAILURES:
            raise GameFileError(DAMAGED) from None
        return out

    def hidden(self) -> set:
        """Files of the original that the game does not have: the chiptune versions of songs that are the maker's now."""
        return {f'sndc{match[1]}{end}' for name in self.own if (match := SONG.fullmatch(name)) and f'sndc{match[1]}.ogg' not in self.own
                for end in ('.ogg', '.dat')}


def _png(width, height, pixels) -> bytes:
    from PIL import Image
    out = io.BytesIO()
    Image.frombytes('RGBA', (width, height), pixels).save(out, 'PNG', compress_level=1)
    return out.getvalue()


class GameAssets(AssetSource):
    """The files of a game, then those of ``base``, the original, for everything the maker left as it was."""

    def __init__(self, base: AssetSource, game: GameFile):
        super().__init__(None, None)
        self.base, self.game = base, game
        self.files, self.hidden = game.build(base.get), game.hidden()
        self._stems = {PurePosixPath(name).stem: name for name in self.files}

    def get(self, name: str) -> Optional[bytes]:
        if name in self.files:
            return self.files[name]
        if name in self.hidden:
            return None
        stem, _dot, kind = name.rpartition('.')
        if kind == 'dat' and stem in self._stems:           # the name inside the expansion file
            return self.files[self._stems[stem]]
        return self.base.get(name)

    def describe(self) -> str:
        return f'{self.game} over {self.base.describe()}'


def merged(files: dict, game: GameFile) -> OrderedDict:
    """The original's ``files`` as the game has them, in the same order, then what is new."""
    assets = GameAssets(AssetSource(SimpleNamespace(in_obb=files.get, obb_files=files)), game)
    out = OrderedDict((name, data) for name in files if (data := assets.get(name)) is not None)
    raw = 'msg0.dat' in files                                       # named as inside the expansion file
    for name, data in assets.files.items():
        stored = f'{PurePosixPath(name).stem}.dat' if raw else name
        out.setdefault(stored, data)
    return out


def beside(save_path) -> Optional[str]:
    """The game file of a save in FFSeraph's library, ``library/<id>/saves/x.ffsave``, or None."""
    for folder in list(Path(save_path).absolute().parents)[:3]:
        if (folder / 'game.ffgame').is_file():
            return str(folder / 'game.ffgame')
    return None
