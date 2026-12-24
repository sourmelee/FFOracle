"""Save Editor: the character rules, the book that both save formats share, and the pages.  Invented data only."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ffd.formats import android_save as AS
from ffd.formats import ffseraph_save as F
from ffd.formats import save_edit as E
from ffd.gui_stub import tk
from ffd.saves_view.book import SaveBook
from tests import save_world as W
from tools import ffsave_edit as CLI
from tools import save_rules_check


def book(kind='ordinary', catalog=None):
    return SaveBook(F.NativeSaveFile(W.save(kind)), 0, catalog or W.Catalog())


def android_file() -> bytes:
    """An original save.bin with a game in slot 0, written by the format's own encoder."""
    raw = bytearray(AS.FILE_SIZE)
    file = E.SaveFile(bytes(raw))
    record = bytearray(AS.SAVE_SIZE)
    record[0] = AS.VERSION
    data = E.decode_record(record)
    data['members'][0].update(name='Alpha', job=1, hp=10, mp=5)
    data['parties'] = [[0, 1, -1, -1, -1, -1, -1, -1], [-1] * 8, [-1] * 8]
    data['map_id'], data['field_bytes'] = 1, [0, 3, 4, 1]
    data['bags'][0].update(quantities={'1': 2}, order=[1])
    at = AS.slot_offset(0)
    file.data[at:at + AS.SAVE_SIZE] = record
    file.encode(0, data)
    return bytes(file.data)


class CharacterRules(unittest.TestCase):
    def setUp(self):
        self.book = book()

    def change(self, *step):
        return self.book.change_member(step[0], 0, *step[1:])

    def test_level_brings_its_numbers(self):
        self.assertEqual(self.change('set_level', 20), [])
        member = self.book.member(0)
        self.assertEqual((member['level'], member['exp'], member['max_hp'], member['stats']), (20, 10 * 19 * 19, 400, [4] * 5))
        self.change('set_exp', 10 * 19 * 19 - 1)
        self.assertEqual(self.book.member(0)['level'], 19)
        for level in (0, 100, 'x'):
            with self.assertRaises(F.SaveEditError):
                self.change('set_level', level)

    def test_job_change_returns_equipment_and_unlocks(self):
        self.change('set_job', W.FIGHTER)
        self.assertEqual(self.change('set_equipment', 0, W.HEAVY), ['Heavy Axe was added'])
        notes = self.change('set_job', W.MAGE)
        self.assertEqual(notes, ['Heavy Axe went back to the bag', 'The job was unlocked'])
        self.assertIn((W.HEAVY, 1), self.book.items(0))
        self.assertIn(W.MAGE, self.book.learned_jobs())
        self.assertEqual(self.book.member(0)['equipment'], [0] * 5)
        with self.assertRaisesRegex(F.SaveEditError, 'does not fit'):
            self.change('set_equipment', 0, W.HEAVY)

    def test_equipment_uses_the_bag_and_the_lock(self):
        self.assertEqual(self.book.ask(lambda rules, w: rules.equippable(w, 0, 0)), [W.SWORD])
        self.assertEqual(self.change('set_equipment', 0, W.SWORD), ['Sword came from the bag'])
        self.assertEqual(self.book.items(0), [(W.SWORD, 4)])
        self.change('set_lock', 0, True)
        with self.assertRaisesRegex(F.SaveEditError, 'locks this slot'):
            self.change('set_equipment', 0, 0)
        self.change('set_lock', 0, False)
        self.assertEqual(self.change('set_equipment', 0, 0), ['Sword went back to the bag'])
        self.assertEqual(self.book.items(0), [(W.SWORD, 5)])

    def test_job_level_teaches_and_abilities_need_room(self):
        self.change('set_job', W.FIGHTER)
        self.assertEqual(self.change('set_job_level', W.FIGHTER, 5), ['The level cap is now 5', '1 new ability learned'])
        self.assertEqual(self.book.member(0)['ability_cells'], 3)        # level 2 grants a slot
        top = self.book.member(0)['max_hp']
        self.change('set_ability', 0, W.STRONG)
        self.assertGreater(self.book.member(0)['max_hp'], top)
        with self.assertRaisesRegex(F.SaveEditError, 'not learned'):
            self.change('set_ability', 1, W.MAGIC)
        self.change('learn', 'ability', [W.MAGIC], True)
        self.change('set_ability', 1, W.MAGIC)
        self.assertEqual(self.book.member(0)['ability_slots'][:3], [W.STRONG, W.MAGIC, -1])
        self.assertEqual(self.change('learn', 'ability', [W.STRONG], False), ['Strong was taken off'])
        self.assertEqual(self.book.member(0)['max_hp'], top)

    def test_points_and_ko_go_together(self):
        self.assertEqual(self.change('set_status', 0x80), ['HP is now 0'])
        self.assertEqual(self.book.member(0)['hp'], 0)
        self.change('set_points', 'hp', 7)
        self.assertEqual(self.book.member(0)['status'], 0)
        with self.assertRaises(F.SaveEditError):
            self.change('set_points', 'hp', 10 ** 6)
        with self.assertRaises(F.SaveEditError):
            self.change('set_status', 1 << 20)

    def test_refresh_changes_nothing_that_it_made(self):
        data = F.decode(self.book.file.data)
        self.assertEqual([found for _id, found in save_rules_check.compare(W.Catalog().rules, data)], [[], []])


class Book(unittest.TestCase):
    def test_the_same_edits_on_both_formats(self):
        for file in (F.NativeSaveFile(W.save()), E.SaveFile(android_file())):
            with self.subTest(type(file).__name__):
                b = SaveBook(file, 0, W.Catalog())
                b.change('gil', 0, 777)
                b.change('gil', 2, 5)
                self.assertEqual((b.wallets()[0], b.wallets()[2]), (777, 5))
                b.change('item', 0, W.POTION, 9, b.catalog)
                self.assertEqual(sorted(b.items(0)), [(W.SWORD, dict(b.items(0))[W.SWORD]), (W.POTION, 9)])
                b.change('sort_items', 0)
                b.change('move_item', 0, W.POTION, -1)
                self.assertEqual(b.items(0)[0], (W.POTION, 9))
                b.change('sort_items', 0)
                self.assertEqual(b.items(0)[0][0], W.SWORD)
                with self.assertRaisesRegex(F.SaveEditError, 'carried in the bag'):
                    b.change('item', 0, W.KEY, 1, b.catalog)
                b.change('story', 'flags', 1, 2, 82, 1)
                b.change('story', 'vars', 1, 3, 7, -9)
                self.assertEqual((b.story('flags', 1, 2)[82], b.story('vars', 1, 3)[7]), (1, -9))
                b.change('position', (30, 0, 9, 8, 2), b.catalog, 4)
                place = b.place()
                self.assertEqual([place[k] for k in ('map', 'x', 'y', 'direction', 'story', 'name_id')], [30, 9, 8, 2, 4, 6])
                with self.assertRaises(F.SaveEditError):
                    b.change('position', (30, 0, 20, 8, 2), b.catalog, 4)
                b.change('dungeon', (30, 1, 2, 0), b.catalog)
                self.assertEqual(b.dungeon(), (30, 1, 2, 0))
                b.change('dungeon', None, b.catalog)
                self.assertIsNone(b.dungeon())
                b.set_play_seconds(3661)
                b.change('saved_at', 1_700_000_000)
                b.set_recollect(1, 60)
                b.change('config', 'bgm_volume', 30)
                self.assertEqual((b.play_seconds(), b.saved_at(), b.recollect()[1], b.config()['bgm_volume']),
                                 (3661, 1_700_000_000, 60, 30))
                b.share(0, 'magic', [W.FIRE, W.CURE], True)
                b.share(0, 'magic', [W.CURE], False)
                self.assertEqual(b.shared(0, 'magic'), {W.FIRE})
                b.change('learn_job', 9)
                self.assertIn(9, b.learned_jobs())
                b.change('bag_in_use', 2)
                self.assertEqual(b.bag_in_use, 2)

    def test_chapter_move_follows_the_chapter(self):
        b = book()
        b.change('story', 'flags', 1, 3, 0, 1)
        b.change('position', (30, 0, 1, 1, 0), b.catalog, 4)
        bank = b.data['bank']
        self.assertEqual((bank['story'], bank['message_bank'], bank['page'], bank['base_page']), (4, 4, 3, 3))
        self.assertEqual(b.story('flags', 1, 3)[0], 0)

    def test_android_characters_change_only_their_own_bytes(self):
        raw = android_file()
        b = SaveBook(E.SaveFile(raw), 0, W.Catalog())
        b.change_member('set_name', 0, 'Beta')
        b.change_member('set_name', 0, 'Alpha')
        self.assertEqual(bytes(b.file.data), raw)
        b.change_member('set_level', 0, 30)
        again = SaveBook(E.SaveFile(bytes(b.file.data)), 0, W.Catalog())
        self.assertEqual((again.member(0)['level'], again.file.state(0)), (30, 'ok'))

    def test_recovery_and_session(self):
        b = book('recovery')
        self.assertEqual(b.kind, 'recovery')
        self.assertEqual(b.change('position', (1, 0, 5, 5, 0), b.catalog), ['This is now an ordinary save at the new place'])
        self.assertEqual(b.kind, 'ordinary')
        b = book('session')
        self.assertTrue(b.locked)
        for edit in (lambda: b.change('gil', 0, 1), lambda: b.change_member('set_level', 0, 9), lambda: b.replace(b.data),
                     lambda: b.share(0, 'magic', [1], True)):
            with self.assertRaisesRegex(F.SaveEditError, 'suspended session'):
                edit()
        b.make_ordinary()
        self.assertEqual(b.kind, 'ordinary')
        b.change_member('set_level', 0, 9)

    def test_without_game_data(self):
        for file in (F.NativeSaveFile(W.save()), E.SaveFile(android_file())):
            b = SaveBook(file, 0, W.no_data())
            b.change_member('set_name', 0, 'Gamma')
            b.change_member('set_points', 0, 'hp', 3)
            b.change_member('set_row', 0, 1)
            member = b.member(0)
            self.assertEqual((member['name'], member['hp'], member['row']), ('Gamma', 3, 1))
            with self.assertRaisesRegex(F.SaveEditError, 'Load the Android game data'):
                b.change_member('set_level', 0, 9)


class CommandLine(unittest.TestCase):
    def test_member_and_move(self):
        with tempfile.TemporaryDirectory() as folder:
            source, target = Path(folder) / 'a.ffsave', Path(folder) / 'b.ffsave'
            source.write_bytes(W.save())
            (Path(folder) / 'boot_data.dat').write_bytes(W.boot())
            CLI.main(['member', str(source), '0', 'level=12', 'job=2', 'equipment.0=4', 'learn.magic.1=1', 'hp=5',
                      '--data', folder, '-o', str(target)])
            member = SaveBook(F.NativeSaveFile.load(target), 0, W.Catalog()).member(0)
            self.assertEqual((member['level'], member['job'], member['equipment'][0], member['hp']), (12, W.FIGHTER, W.HEAVY, 5))
            for bad in ('level=0', 'nothing=1', 'equipment=1'):
                with self.assertRaises(SystemExit):
                    CLI.main(['member', str(source), '0', bad, '--data', folder, '-o', str(target)])
            with self.assertRaises(SystemExit):
                CLI.main(['member', str(source), '0', 'level=3', '-o', str(target)])
            self.assertEqual(source.read_bytes(), W.save())


class Window(unittest.TestCase):
    """Every page through its own widgets."""

    def setUp(self):
        try:
            self.root = tk.Tk()
        except Exception as exc:                              # no display, or the stub without Tk
            self.skipTest(f'no display: {exc}')
        self.addCleanup(self.root.destroy)
        self.errors = []
        self.root.report_callback_exception = lambda *error: self.errors.append(error)
        self.addCleanup(lambda: self.assertEqual(self.errors, []))
        from ffd.data.ffdata import FFData
        from ffd.saves_view.tab import SaveEditorTab
        self.tab = SaveEditorTab(self.root, FFData())
        self.tab.__dict__['save_catalog'] = W.Catalog()
        self.tab.pack()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def open(self, raw, name='a.ffsave'):
        path = self.folder / name
        path.write_bytes(raw)
        self.tab.open_file(str(path))
        self.root.update()
        return path

    def fill(self, form, **values):
        for key, value in values.items():
            form.variables[key].set(value)

    def test_all_pages_show_both_formats_unchanged(self):
        for raw, name in ((W.save(), 'a.ffsave'), (W.save('session'), 's.ffsave'), (android_file(), 'save.bin')):
            for catalog in (W.Catalog(), W.no_data()):
                self.tab.__dict__['save_catalog'] = catalog
                self.open(raw, name)
                for key in list(self.tab._nav_keys):
                    if key not in ('characters', 'items', 'advanced'):
                        self.assertTrue(self.tab.go(key))
                        self.root.update()
                        self.assertFalse(self.tab.page.dirty(), (name, key))
                self.assertFalse(self.tab.dirty)

    def test_a_form_is_one_step_with_undo_and_redo(self):
        path = self.open(W.save())
        self.tab.go('member:0')
        form = self.tab.page.status_form
        self.fill(form, name='Gamma', level='20', status3=True)
        self.assertTrue(form.apply())
        self.assertEqual((self.tab.book.member(0)['name'], self.tab.book.member(0)['max_hp']), ('Gamma', 400))
        self.assertEqual(self.tab.nav.item('member:0', 'text'), 'Gamma')
        self.assertEqual(len(self.tab._undo), 1)
        self.tab.undo()
        self.assertFalse(self.tab.dirty)
        self.tab.redo()
        self.assertEqual(self.tab.book.member(0)['name'], 'Gamma')
        with mock.patch('ffd.saves_view.tab.messagebox') as box:
            box.askyesno.return_value = True
            self.tab.save_in_place()
            self.assertFalse(self.tab.dirty)
            self.assertTrue(self.tab.may_close())
            self.tab.run('Gil', lambda b: b.change('gil', 0, 1))
            box.askyesno.return_value = False
            self.assertFalse(self.tab.may_close())
        self.assertEqual(Path(str(path) + '.bak').read_bytes(), W.save())
        self.assertEqual(SaveBook(F.NativeSaveFile.load(path), 0, W.Catalog()).member(0)['level'], 20)

    def test_a_refused_form_changes_nothing_and_keeps_the_draft(self):
        self.open(W.save())
        self.tab.go('member:0')
        form = self.tab.page.status_form
        self.fill(form, level='20', name='')
        self.assertFalse(form.apply())
        self.assertIn('Names must use', form.note.get())
        self.assertFalse(self.tab.dirty)
        self.assertEqual(form.variables['level'].get(), '20')
        self.tab.page.edit('Lock', 'set_lock', 2, True)       # another change leaves the draft alone
        self.assertEqual(form.variables['level'].get(), '20')
        with mock.patch('ffd.saves_view.tab.messagebox') as box:
            box.askyesnocancel.return_value = None
            self.assertFalse(self.tab.go('party'))
            self.assertEqual(self.tab.node, 'member:0')
            box.askyesnocancel.return_value = False
            self.assertTrue(self.tab.go('party'))
        self.assertEqual(self.tab.book.member(0)['level'], 4)

    def test_lists_apply_at_once(self):
        self.open(W.save())
        self.tab.go('member:0')
        page = self.tab.page
        page.gear.select(0)
        with mock.patch('ffd.saves_view.pages.pick', return_value=W.SWORD):
            page.choose_item()
        self.assertEqual(self.tab.book.member(0)['equipment'][0], W.SWORD)
        page.known_spells.many(True)
        self.assertEqual(page.known_spells.known(), {W.FIRE, W.CURE})
        self.tab.go('bag:0')
        with mock.patch('ffd.saves_view.pages.pick', return_value=W.POTION):
            self.tab.page.add()
        self.root.update()
        self.fill(self.tab.page.quantity, count='12')
        self.assertTrue(self.tab.page.quantity.apply())
        self.assertIn((W.POTION, 12), self.tab.book.items(0))
        self.tab.go('switches')
        self.tab.page.only.set(False)
        self.tab.page.fill()
        self.tab.page.table.select(82)
        self.tab.page.toggle()
        self.assertEqual(self.tab.book.story('flags', 1, 0)[82], 1)
        while self.tab._undo:
            self.tab.undo()
        self.assertFalse(self.tab.dirty)

    def test_place_and_settings_forms(self):
        self.open(W.save())
        self.tab.go('place')
        page = self.tab.page
        self.fill(page.place, story='Chapter 4')
        page.chapter_chosen()
        self.assertEqual([page.place.variables[k].get() for k in ('map', 'x', 'y')], ['Map #30', '3', '4'])
        self.assertTrue(page.place.apply())
        self.assertEqual(self.tab.book.place()['story'], 4)
        self.tab.go('settings')
        form = self.tab.page.main
        self.fill(form, time='1:02:03', saved='2026-01-02 03:04', battle_speed='3')
        self.assertTrue(form.apply(), form.note.get())
        self.assertEqual((self.tab.book.play_seconds(), self.tab.book.config()['battle_speed']), (3723, 2))
        self.fill(form, time='soon')
        self.assertFalse(form.apply())
        form.revert()

    def test_advanced_pages_and_slots(self):
        self.open(android_file(), 'save.bin')
        with mock.patch('ffd.saves_view.tab.pick', return_value=3):
            self.tab.copy_slot()
        self.tab.choose_slot(3)
        self.assertEqual(self.tab.book.member_name(0), 'Alpha')
        self.tab.clear_slot()
        self.assertIsNone(self.tab.book)
        self.tab.undo()
        self.assertEqual(self.tab.book.member_name(0), 'Alpha')
        self.tab.go('json')
        page = self.tab.page
        data = json.loads(page.text.get('1.0', 'end'))
        data['gil'][1] = 44
        page.text.delete('1.0', 'end')
        page.text.insert('1.0', json.dumps(data))
        self.assertTrue(page.apply())
        self.assertEqual(self.tab.book.wallets()[1], 44)
        self.tab.go('fields')
        page = self.tab.page
        top = next(item for item, path in page.paths.items() if path == ('gil',))
        page.expand(top)
        item = next(item for item, path in page.paths.items() if path == ('gil', 1))
        with mock.patch('ffd.saves_view.pages.ask_text', return_value='45'):
            page.edit(item)
        self.assertEqual(self.tab.book.wallets()[1], 45)


if __name__ == '__main__':
    unittest.main()
