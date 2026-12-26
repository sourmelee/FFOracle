"""Games made with FFArchitect: the ``.ffgame`` reader, the game over the loaded files, and its saves in the Save Editor.

Invented data only. The files are written by hand here, after FFSeraph ``docs/GAME_LIBRARY.md``."""
import hashlib
import io
import json
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from PIL import Image

from ffd.containers import ffgame as G
from ffd.data.ffdata import FFData
from ffd.files_io import sources
from ffd.formats import ffseraph_save as F
from ffd.gui_stub import tk
from ffd.project import serialize
from ffd.services.assets import AssetSource
from tests import save_world as W
from tests.test_ffseraph_save import rehash, synthetic
from tools import ffsave_edit as CLI


def png(size, colour, mark=None) -> bytes:
    image = Image.new('RGBA', size, colour)
    if mark:
        image.paste(mark, (2, 2, 4, 4))
    out = io.BytesIO()
    image.save(out, 'PNG')
    return out.getvalue()


def pixels(raw: bytes) -> bytes:
    return Image.open(io.BytesIO(raw)).convert('RGBA').tobytes()


def facts(data):
    return {'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def copy(source, offset, length):
    return struct.pack('<BHII', 1, source, offset, length)


def new(data):
    return struct.pack('<BI', 2, len(data)) + data


ORIGINAL = {'boot_data.dat': W.boot(), 'msg0.msd': b'the texts of the original', 'mc1_0.png': png((16, 16), 'green'),
            'snd0_4.ogg': b'OggS original', 'sndc0_4.ogg': b'OggS chiptune', 'mon2_0.png': png((8, 8), 'blue')}
BLADE = W.boot().replace(b'\x05Sword\0', b'\x05Blade\0')


def game_file(path: Path, original=None, ident='my-game-0001', saves=1, **more) -> Path:
    """A game that renames an item, changes a text, draws over a tileset and has a monster and a song of its own."""
    original = original or ORIGINAL
    boot, text = original['boot_data.dat'], original['msg0.msd']
    at = boot.index(b'Sword')
    drawn, monster, song = png((16, 16), 'green', 'white'), png((30, 20), 'red'), b'OggS my song'
    body, old = pixels(drawn), pixels(original['mc1_0.png'])
    first = next(i for i in range(0, len(body), 4) if body[i:i + 4] != old[i:i + 4])
    info = {'format': 'ffgame/1', 'id': ident, 'title': 'My Game', 'author': 'Me', 'version': '1.2', 'description': '', 'saves': saves,
            'base': {'game': 'ffd', 'edition': '1.2.0', 'files': {name: facts(original[name]) for name in ('boot_data.dat', 'msg0.msd')},
                     'pictures': {'mc1_0.png': {'size': [16, 16], 'sha256': hashlib.sha256(old).hexdigest()}}},
            'content': 'ffd-files', 'ruleset': 'ffd', 'needs': ['own pictures and sounds'],
            'changes': {'boot_data.dat': {**facts(BLADE), 'from': ['boot_data.dat']},
                        'msg0.msd': {**facts(b'my texts of the original'), 'from': ['boot_data.dat', 'msg0.msd']}},
            'own': {'mon2_0.png': facts(monster), 'snd0_4.ogg': facts(song), 'mc80_0.png': facts(monster)},
            'pictures': {'mc1_3.png': {'size': [16, 16], 'sha256': hashlib.sha256(body).hexdigest(), 'from': 'mc1_0.png'}}, **more}
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('game.json', json.dumps(info))
        archive.writestr('changes/boot_data.dat', copy(0, 0, at) + new(b'Blade') + copy(0, at + 5, len(boot) - at - 5))
        archive.writestr('changes/msg0.msd', new(b'my') + copy(1, 3, len(text) - 3))
        archive.writestr('pictures/mc1_3.png', copy(0, 0, first) + new(body[first:first + 200]) + copy(0, first + 200, len(old) - first - 200))
        for name, data in (('mon2_0.png', monster), ('snd0_4.ogg', song), ('mc80_0.png', monster)):
            archive.writestr(f'files/{name}', data)
    return path


def game_save(ident='my-game-0001', saves=1) -> bytes:
    data = F.decode(W.save())
    data['game'] = {'id': ident, 'saves': saves, 'ruleset': 'ffd', 'title': 'My Game', 'version': '1.0'}
    return F.encode(data)


class Base(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        patcher = mock.patch('ffd.saves_view.tab.default_raw_dir', return_value=None)       # not the files of this machine
        patcher.start()
        self.addCleanup(patcher.stop)
        self.path = game_file(self.folder / 'My Game.ffgame')

    def data(self, files=None):
        data = FFData()
        with mock.patch('ffd.data.ffdata.load_zip_container', return_value=dict(files or ORIGINAL)), \
                mock.patch('ffd.titles.open_title', return_value=None):
            data.set_archive('obb', 'main.obb')
        return data


class ReaderTests(Base):
    def test_game_card_text_matches_the_launcher(self):
        for field in ('title', 'author', 'version'):
            for value in ('a' * 201, '前' * 67, 'two\nlines', 'tab\there', '\ud800'):
                with self.subTest(field=field, value=value), self.assertRaises(G.GameFileError):
                    G.GameFile(game_file(self.path, **{field: value}))
            good = '前' * 66 + 'ab'
            self.assertEqual(getattr(G.GameFile(game_file(self.path, **{field: good})), field), good)
        with self.assertRaises(G.GameFileError):
            G.GameFile(game_file(self.path, description='x' * 4001))
        G.GameFile(game_file(self.path, description='a\nb', author='', version=''))

    def test_a_game_is_made_from_the_original_files(self):
        game = G.GameFile(self.path)
        self.assertEqual((game.id, game.saves, str(game), len(game)), ('my-game-0001', 1, 'My Game 1.2 by Me', 6))
        made = game.build(ORIGINAL.get)
        self.assertEqual((made['boot_data.dat'], made['msg0.msd'], made['snd0_4.ogg']), (BLADE, b'my texts of the original', b'OggS my song'))
        self.assertEqual(pixels(made['mc1_3.png']), pixels(png((16, 16), 'green', 'white')))

    def test_files_as_the_expansion_file_names_them(self):
        packed = {'msg0.dat': ORIGINAL['msg0.msd'], 'boot_data.dat': ORIGINAL['boot_data.dat'], 'mc1_0.dat': b'INP\0' + ORIGINAL['mc1_0.png'],
                  'snd0_4.dat': b'mtxs' + bytes(12) + ORIGINAL['snd0_4.ogg'], 'sndc0_4.dat': b'mtxs' + bytes(12) + b'OggS chiptune'}
        files = G.merged(packed, G.GameFile(self.path))
        self.assertEqual(sorted(files), ['boot_data.dat', 'mc1_0.dat', 'mc1_3.dat', 'mc80_0.dat', 'mon2_0.dat', 'msg0.dat', 'snd0_4.dat'])
        self.assertEqual((files['msg0.dat'], files['snd0_4.dat']), (b'my texts of the original', b'OggS my song'))

    def test_other_original_files_are_named(self):
        for wrong, name in (({'msg0.msd': b'other'}, 'msg0.msd'), ({'mc1_0.png': png((16, 16), 'red')}, 'mc1_0.png')):
            with self.assertRaisesRegex(G.GameFileError, rf'(?s)My Game.*Android 1.2.0.*{name}'):
                G.GameFile(self.path).build({**ORIGINAL, **wrong}.get)
        repacked = io.BytesIO()
        Image.open(io.BytesIO(ORIGINAL['mc1_0.png'])).save(repacked, 'PNG', compress_level=0)      # another extractor
        self.assertEqual(len(G.GameFile(self.path).build({**ORIGINAL, 'mc1_0.png': repacked.getvalue()}.get)), 6)

    def test_damaged_and_newer_files(self):
        broken = self.folder / 'broken.ffgame'
        for more in ({'format': 'ffgame/2'}, {'needs': ['own-rules']}, {'ruleset': 'mine'}):
            with self.assertRaisesRegex(G.GameFileError, 'newer FFOracle'):
                G.GameFile(game_file(broken, **more))
        for more in ({'changes': {'../x': {}}}, {'changes': {'a.dat': facts(b'')}}, {'own': {'x.exe': facts(b'')}}, {'title': 5},
                     {'pictures': {'mc1_3.png': {'size': [1, 9 ** 9], 'sha256': '0' * 64, 'from': 'mc1_0.png'}}}):
            with self.subTest(more), self.assertRaisesRegex(G.GameFileError, 'damaged'):
                G.GameFile(game_file(broken, **more))
        broken.write_bytes(self.path.read_bytes()[:400])
        with self.assertRaises(G.GameFileError):
            G.GameFile(broken)
        for pieces in (b'\1', copy(0, 0, 99), copy(1, 0, 1), b'\3', new(b'abc')[:-1], new(bytes(50))):
            with self.assertRaises((G.GameFileError, struct.error)):
                G.rebuild(pieces, [b'0123456789'], 20)


class LoadedTests(Base):
    def test_every_page_sees_the_game_and_the_original_comes_back(self):
        data, seen = self.data(), []
        data.add_listener(lambda: seen.append(data.game is not None))
        self.assertEqual(sources.add(data, self.path).kind, 'game')
        self.assertEqual((data.in_obb('boot_data.dat'), data.in_obb('sndc0_4.ogg'), data.in_obb('mc80_0.png') is None), (BLADE, None, False))
        self.assertEqual(data.retail.in_obb('boot_data.dat'), ORIGINAL['boot_data.dat'])
        field = sources.BY_KEY['game', 'ffgame']
        self.assertIn('My Game 1.2 by Me, 6 files', sources.state(data, field).note)
        self.assertIn('My Game', AssetSource(data, str(self.folder)).describe())
        (self.folder / 'sndc0_4.ogg').write_bytes(b'x')
        self.assertIsNone(AssetSource(data, str(self.folder)).get('sndc0_4.ogg'))       # no original's file from a folder either
        with self.assertRaisesRegex(ValueError, 'Remove the FFArchitect game'), \
                mock.patch('ffd.data.ffdata.load_zip_container', return_value={'boot_data.dat': b'5'}), \
                mock.patch('ffd.titles.open_title', return_value=None):
            data.set_archive('obb', 'other.obb')
        self.assertEqual((data.obb_path, data.in_obb('boot_data.dat')), ('main.obb', BLADE))
        sources.remove(data, field)
        self.assertEqual((data.obb_files, data.game, seen), (ORIGINAL, None, [True, False]))
        data.set_game(self.path)
        data.clear_archive('obb')
        self.assertEqual((data.obb_files, data.game, data.retail_files), (None, None, None))

    def test_it_needs_the_original(self):
        with self.assertRaisesRegex(ValueError, 'Load the game data'):
            sources.add(FFData(), self.path)
        project = self.folder / 'x.ffarchitect'
        project.write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError, 'Make a game file'):
            sources.add(self.data(), project)
        with mock.patch('ffd.data.ffdata.load_zip_container', return_value=dict(ORIGINAL)), \
                mock.patch('ffd.titles.open_title', return_value=None), \
                mock.patch('ffd.files_io.sources.recognise', side_effect=lambda path: sources.BY_KEY[
                    ('game', 'ffgame') if str(path).endswith('.ffgame') else ('archive', 'obb')]):
            data = FFData()
            done, failed = sources.add_all(data, [self.path, 'main.obb'])       # the game last, in whatever order they come
        self.assertEqual((len(done), failed, data.game.title), (2, [], 'My Game'))

    def test_a_project_file_keeps_it(self):
        original = self.folder / 'original'
        original.mkdir()
        for name, raw in ORIGINAL.items():
            (original / name).write_bytes(raw)
        data = FFData()
        data.set_archive('obb', str(original))
        data.set_game(self.path)
        with mock.patch.object(serialize, 'remember_project'):
            path = serialize.save_project(data, self.folder / 'x.ffdproj')
            again = FFData()
            result = serialize.apply_project(again, serialize.load_project(path), path)
            self.assertEqual((result.warnings, again.game.title, again.in_obb('boot_data.dat')), ([], 'My Game', BLADE))
            self.path.unlink()
            result = serialize.apply_project(again, serialize.load_project(path), path)
        self.assertIn('FFArchitect game', result.warnings[0])
        self.assertEqual((again.game, again.in_obb('boot_data.dat')), (None, ORIGINAL['boot_data.dat']))


class SaveFormatTests(unittest.TestCase):
    def test_the_game_of_a_save_is_kept_and_read_only(self):
        raw = game_save()
        data = F.decode(raw)
        self.assertEqual((data['game']['title'], F.encode(data, raw)), ('My Game', raw))
        self.assertTrue(F.summary(data).startswith('My Game'))
        data['gil']['wallets'][0] = 777
        self.assertEqual(F.decode(F.encode(data, raw))['game'], data['game'])
        for change in ({'saves': 2}, {'id': 'another-0001'}):
            with self.assertRaisesRegex(F.FFSeraphSaveError, 'game is read-only'):
                F.encode({**data, 'game': {**data['game'], **change}}, raw)
        with self.assertRaisesRegex(F.FFSeraphSaveError, 'game is read-only'):
            F.encode({key: value for key, value in data.items() if key != 'game'}, raw)
        optional = bytearray(raw)
        optional[raw.index(b'GAME') + 4] = 0
        with self.assertRaisesRegex(F.FFSeraphSaveError, 'must be required'):
            F.decode(rehash(bytes(optional)))

    def test_boosts(self):
        data = F.decode(synthetic())
        plain = F.persistent_fingerprint(data)
        data['assists'] = {'encounters': 0, 'text_speed': 0}
        marked = F.encode(data)
        self.assertNotIn('boosts', F.decode(marked))
        data['boosts'] = {**F.NO_BOOSTS, 'gil': 300, 'one_hit': 1}
        raw = F.encode(data)
        again = F.decode(raw)
        self.assertEqual((again['boosts'], F.encode(again, raw)), (data['boosts'], raw))
        self.assertEqual(len({plain, F.persistent_fingerprint(F.decode(marked)), F.persistent_fingerprint(again)}), 3)
        for wrong in ({'gil': 10001}, {'one_hit': 2}, {'gil': -1}):
            with self.assertRaisesRegex(F.FFSeraphSaveError, 'Boosts'):
                F.encode({**data, 'boosts': {**data['boosts'], **wrong}})
        future = bytearray(raw)
        future[raw.index(b'ASST') + 12] = 3
        with self.assertRaisesRegex(F.FFSeraphSaveError, 'newer reader'):
            F.decode(rehash(bytes(future)))

    def test_a_session_of_a_current_ffseraph(self):
        session = F.decode_session('FFSERAPH_SESSION 1 "0.3.7"\n10 25 9002 1 -1 0 3\n0 2 1073741824 0 0 ""\n30 1 0 0 17 ""\n31 1 0 0 131372 ""\n')
        self.assertEqual((session['runtime'], session['ticks']), ('0.3.7', 2))
        for wrong in ('30 1 0 0 3 ""', '31 1 0 0 720896 ""', '32 1 0 0 0 ""'):
            with self.assertRaises(F.FFSeraphSaveError):
                F.decode_session(f'FFSERAPH_SESSION 1 "0.3.7"\n10 25 9002 1 -1 0 1\n{wrong}\n')


class EditorTests(Base):
    def tab(self, data):
        from ffd.saves_view.tab import SaveEditorTab
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        root.withdraw()
        for name in ('showerror', 'askyesno'):
            patcher = mock.patch(f'ffd.saves_view.tab.messagebox.{name}', return_value=True)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)
        return SaveEditorTab(root, data)

    def save(self, name='a.ffsave', raw=None) -> str:
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw or game_save())
        return str(path)

    def item(self, tab):
        return tab.save_catalog.label('items', W.SWORD)

    def test_a_save_asks_for_its_game(self):
        tab = self.tab(self.data())
        tab.open_file(self.save())
        self.assertIn('Open its game file', tab.banner_var.get())
        self.assertTrue(tab.game_button.winfo_manager())
        self.assertIsNone(tab.book.rules)                       # never with the original's names and rules
        self.assertEqual(self.item(tab), f'#{W.SWORD}')
        tab.open_game(str(game_file(self.folder / 'other.ffgame', ident='other-game-0001')))
        self.assertIn('not to “My Game”', self.showerror.call_args.args[1])
        tab.open_game(str(self.path))
        self.assertEqual((self.item(tab), tab.game_problem, tab.banner_var.get()), (f'Blade  [#{W.SWORD}]', '', ''))
        self.assertIn('My Game 1.2', tab.path_var.get())
        tab.run('Level', lambda book: book.change_member('set_level', 0, 20))
        self.assertEqual(tab.book.member(0)['level'], 20)
        tab.save_in_place()
        self.assertEqual(F.decode(Path(tab.path).read_bytes())['game']['id'], 'my-game-0001')
        tab.open_file(self.save('ffd.ffsave', W.save()))        # the next save is one of Final Fantasy Dimensions
        self.assertEqual((self.item(tab), tab.game), (f'Sword  [#{W.SWORD}]', None))

    def test_boosts_on_the_settings_page(self):
        data = F.decode(W.save())
        data['assists'] = {'encounters': 0, 'text_speed': 0}
        tab = self.tab(self.data())
        tab.open_file(self.save(raw=F.encode(data)))
        tab.go('settings')
        self.assertFalse(tab.page.dirty())
        form = tab.page.main
        form.variables['boost_gil'].set('400')
        form.variables['boost_one_hit'].set(True)
        self.assertTrue(form.apply(), form.note.get())
        self.assertEqual(F.decode(tab.file.data)['boosts'], {**F.NO_BOOSTS, 'gil': 400, 'one_hit': 1})
        tab.run('Off', lambda book: book.change('boost', 'gil', 100), lambda book: book.change('boost', 'one_hit', 0))
        self.assertNotIn('boosts', F.decode(tab.file.data))

    def test_the_library_of_ffseraph_has_the_game_beside_the_save(self):
        (self.folder / 'library' / 'my-game-0001').mkdir(parents=True)
        game_file(self.folder / 'library' / 'my-game-0001' / 'game.ffgame', saves=2)
        tab = self.tab(self.data())
        tab.open_file(self.save('library/my-game-0001/saves/a.ffsave'))
        self.assertEqual(self.item(tab), f'Blade  [#{W.SWORD}]')
        self.assertIn('another save number (2) than this save (1)', tab.banner_var.get())

    def test_the_game_in_sources_is_for_its_own_saves_only(self):
        data = self.data()
        data.set_game(self.path)
        tab = self.tab(data)
        tab.open_file(self.save())
        self.assertEqual(self.item(tab), f'Blade  [#{W.SWORD}]')
        tab.open_file(self.save('ffd.ffsave', W.save()))
        self.assertEqual(self.item(tab), f'Sword  [#{W.SWORD}]')
        tab.open_file(self.save('b.ffsave', game_save('other-game-0001')))
        self.assertIn('Open its game file', tab.banner_var.get())

    def test_without_the_original_or_with_another_one(self):
        tab = self.tab(FFData())
        tab.open_file(self.save())
        tab.open_game(str(self.path))
        self.assertIn('Load the Android game data', tab.banner_var.get())
        tab = self.tab(self.data({**ORIGINAL, 'msg0.msd': b'1.1.9'}))
        tab.open_file(self.save())
        tab.open_game(str(self.path))
        self.assertIn('msg0.msd', tab.banner_var.get())

    def test_the_command(self):
        original, out = self.folder / 'original', self.folder / 'out.ffsave'
        original.mkdir()
        for name, raw in ORIGINAL.items():
            (original / name).write_bytes(raw)
        command = ['member', self.save(), '0', 'level=20', '--data', str(original), '-o', str(out)]
        with self.assertRaisesRegex(SystemExit, '--game'):
            CLI.main(command)
        with mock.patch('builtins.print'):
            CLI.main([*command, '--game', str(self.path)])
        self.assertEqual(F.decode(out.read_bytes())['game']['title'], 'My Game')


if __name__ == '__main__':
    unittest.main()
