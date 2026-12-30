"""Final Fantasy IV's versions matched (FFSentinel's ff4_concord) and the recipe of its game module, as FFOracle ships and offers them.

The stored pairs are numbers only, so most of this needs no game file. With FF4_GBA_ROM set the module's tables are built and checked.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PY = os.path.dirname(HERE)
sys.path.insert(0, PY)
TOOLS = os.path.join(PY, 'ffd', 'titles', 'ffsentinel', 'tools')
sys.path.insert(0, TOOLS)

import ff4_concord  # noqa: E402
import song_match  # noqa: E402
from ffd.tools_view import catalog as C  # noqa: E402
from ffd.tools_view import introspect as I  # noqa: E402


class TestPairs(unittest.TestCase):
    def setUp(self):
        self.c = ff4_concord.Concord()

    def test_every_kind_and_version_is_there(self):
        d = self.c.d
        self.assertEqual(tuple(d['kinds']), ff4_concord.KINDS)
        self.assertEqual(d['lead'], 'snes-japan')
        for kind in d['kinds'].values():
            for name, pair in kind['editions'].items():
                self.assertIn(name, ff4_concord.EDITIONS)
                self.assertIn(pair['confidence'], ('HIGH', 'MEDIUM', 'LOW'))
                self.assertEqual(len(pair['equal']), 2)

    def test_same_numbers(self):
        self.assertEqual(self.c.to('monsters', 5, 'gba-usa'), [5])
        self.assertEqual(self.c.back('monsters', 5, 'wsc-japan'), 5)
        self.assertIsNone(self.c.back('monsters', 240, 'gba-usa'))          # one of the monsters Advance added
        self.assertEqual(self.c.to('items', 0, 'gba-usa'), [0])
        self.assertIsNone(self.c.back('items', 256, 'gba-usa'))

    def test_songs_by_melody(self):
        first_battle = self.c.across('songs', 39)
        self.assertEqual((first_battle['gba-usa'], first_battle['wsc-japan'], first_battle['nds-usa'], first_battle['psx-usa']), ([158], [158], [8], [39]))
        self.assertEqual(self.c.back('songs', 158, 'gba-usa'), 39)
        self.assertEqual(self.c.across('songs', 8, 'nds-usa')['gba-usa'], [158])

    def test_characters_are_those_of_the_editions_view(self):
        from ffd.comparison.editions import Ff4AdvanceSide
        for there, here in enumerate(Ff4AdvanceSide.MEMBERS):
            if here is not None:
                self.assertEqual(self.c.to('characters', here, 'gba-usa'), [there])

    def test_maps_through_other_files(self):
        self.assertEqual(self.c.to('maps', 36, 'gba-usa'), [5])
        self.assertEqual(self.c.to('maps', 36, 'wsc-japan'), [5])
        self.assertEqual(self.c.back('maps', 5, 'gba-usa'), 36)
        self.assertTrue(self.c.to('maps', 36, 'nds-usa'))

    def test_the_psp_disc_names_its_songs(self):
        self.assertEqual(self.c.to('songs', 39, 'psp-usa'), ['BGM_BATTLE1'])
        self.assertEqual(self.c.back('songs', 'BGM_ZOT', 'psp-usa'), 25)
        self.assertEqual(self.c.across('songs', 'BGM_ZOT', 'psp-usa')['gba-usa'], [189])
        self.assertEqual(self.c.to('monsters', 5, 'psp-usa'), [5])

    def test_every_pair_comes_back(self):
        d = self.c.d
        for kind in ff4_concord.KINDS:
            for name, pair in d['kinds'][kind]['editions'].items():
                if 'file' in pair:
                    continue
                for n in range(d['kinds'][kind]['rows']):
                    for there in self.c.to(kind, n, name):                      # the same words can stand twice in the cartridge: back names one of them
                        self.assertIn(there, self.c.to(kind, self.c.back(kind, there, name), name), (kind, name, n))

    def test_messages_and_events(self):
        first_line = self.c.across('messages', 31)                              # the first line of the game
        self.assertEqual((first_line['wsc-japan'], first_line['gba-usa'], first_line['psp-usa']), ([0], [3242], [2704]))
        self.assertEqual(self.c.back('messages', 3242, 'gba-usa'), 31)
        self.assertIn(145, self.c.to('events', 16, 'gba-usa'))                  # the opening scene, in pieces
        self.assertEqual(self.c.back('events', 129, 'psp-usa'), 16)
        self.assertEqual(len(self.c.d['between']['gba-usa>psp-usa']['scripts']), 1192)
        self.assertIn(39, self.c.d['kinds']['events']['everywhere'])
        self.assertIn(16, self.c.back_all('events', 150, 'gba-usa') if hasattr(self.c, 'back_all') else [self.c.back('events', 150, 'gba-usa')])
        self.assertEqual(self.c.d['kinds']['events']['editions']['gba-usa']['equal'], [177, 235])
        self.assertEqual(self.c.to('shops', 0, 'gba-usa'), [5])


class TestFinalFantasyV(unittest.TestCase):
    """The same for Final Fantasy V (FFSentinel's ff5_concord): the stored pairs, no game file."""
    def setUp(self):
        import ff5_concord
        self.m = ff5_concord
        self.c = ff5_concord.Concord()

    def test_kinds(self):
        self.assertEqual(tuple(self.c.d['kinds']), self.m.KINDS)
        self.assertEqual(self.c.d['lead'], 'snes-japan')

    def test_events_by_the_programs_table(self):
        self.assertEqual(self.c.to('events', 20, 'gba-usa'), [135])
        self.assertEqual(self.c.back('events', 135, 'gba-usa'), 20)
        pair = self.c.pair('events', 'gba-usa')
        self.assertEqual(pair['calls'], [1678, 1678])
        self.assertEqual(len(set(pair['to'])), 1940)

    def test_android_is_found_by_what_rows_hold(self):
        self.assertEqual(self.c.to('monsters', 0, 'android'), [1])               # met on the way: one higher
        self.assertEqual(self.c.to('monsters', 300, 'android'), [333])           # bosses: 33 higher
        self.assertEqual(self.c.pair('monsters', 'android')['equal'], [384, 384])
        self.assertEqual(self.c.to('jobs', 0, 'android'), [2])                   # its list begins with a job for testing
        self.assertEqual(self.c.to('jobs', 21, 'android'), [1])
        self.assertEqual(self.c.pair('jobs', 'android')['by_name'], [20, 21])
        self.assertEqual(self.c.pair('items', 'android')['equal'], [215, 256])
        self.assertEqual(self.c.pair('messages', 'android')['equal'], [1633, 2038])
        self.assertEqual(self.c.to('formations', 0, 'android'), [1])             # battles: one higher, the same monsters in each
        self.assertEqual(self.c.pair('formations', 'android')['equal'], [512, 512])
        self.assertEqual(self.c.pair('formations', 'android')['same_rewards'], 511)
        self.assertEqual(self.c.to('magic', 18, 'android'), [19])
        self.assertEqual(self.c.pair('magic', 'android')['same_cost'], 182)

    def test_android_maps_lie_on_the_cartridges(self):
        p = self.c.pair('maps', 'android')
        self.assertEqual(p['equal'], [449, 582])
        self.assertEqual(self.c.back('maps', 100300, 'android'), 225)           # a town of the second world
        self.assertEqual(p['offsets']['100300'], [5, 17])                       # a square of Android + this = the cartridge's square
        self.assertIn(100306, self.c.to('maps', 225, 'android'))                # Android cut a house out of the town's map
        self.assertEqual(p['neighbours'][0], 387)                               # exits of other pairs lead to the same map
        self.assertEqual((p['chests']['same_item'], p['chests']['items']), (176, 177))
        self.assertEqual(self.c.pair('events', 'android')['equal'], [769, 1928])
        self.assertEqual(self.c.pair('shops', 'android')['equal'], [56, 64])
        self.assertEqual(self.c.pair('songs', 'android')['equal'], [30, 72])

    def test_bosses_stand_higher_in_advance(self):
        self.assertEqual(self.c.to('monsters', 5, 'gba-usa'), [5])
        self.assertEqual(self.c.to('monsters', 300, 'gba-usa'), [556])
        self.assertEqual(self.c.to('monsters', 300, 'psx-usa'), [300])

    def test_messages_in_runs(self):
        self.assertEqual(self.c.to('messages', 100, 'gba-usa'), [187])
        self.assertEqual(self.c.to('messages', 2100, 'gba-usa'), [2190])
        self.assertEqual(self.c.to('messages', 2000, 'gba-usa'), [])           # between the runs: not known
        self.assertEqual(self.c.to('songs', 5, 'gba-usa'), [5])


class TestMelodies(unittest.TestCase):
    @staticmethod
    def midi(notes):
        track = b''.join(bytes((0, 0x90, n, 100, 10, 0x80, n, 0)) for n in notes) + b'\x00\xff\x2f\x00'
        return b'MThd' + (6).to_bytes(4, 'big') + bytes((0, 1, 0, 1, 0, 48)) + b'MTrk' + len(track).to_bytes(4, 'big') + track

    def test_a_melody_is_found_in_another_key(self):
        tune = [60, 62, 64, 65, 67, 69, 71, 72, 71, 67, 64, 60, 62, 65, 69, 72, 74, 76, 72, 69, 65, 62, 59, 55, 57, 60, 64, 67]
        other = [60, 60, 67, 67, 69, 69, 67, 65, 65, 64, 64, 62, 62, 60, 67, 65, 64, 62, 67, 65, 64, 62, 60, 72, 71, 69, 67, 65, 64]
        a, up, b = (song_match.song(self.midi(x)) for x in (tune, [n + 5 for n in tune], other))
        self.assertEqual(song_match.alike(a, up), 1.0)
        self.assertLess(song_match.alike(a, b), 0.2)
        self.assertEqual(song_match.marry({'tune': a, 'other': b}, {'x': b, 'y': up}), {'tune': ('y', 1.0, 1.0), 'other': ('x', 1.0, 1.0)})


class TestOffered(unittest.TestCase):
    def test_the_tools_page_reads_their_options(self):
        tools = C.by_key(C.discover())
        for key, option in (('ffsentinel:ff4-concord', 'summary'), ('ffsentinel:ff3-concord', 'summary'), ('ffsentinel:ff1-concord', 'summary'), ('ffsentinel:ff2-concord', 'summary'), ('ffsentinel:ff1-module', 'plan'), ('ffsentinel:ff2-module', 'plan'), ('ffsentinel:ff4-module', 'plan'), ('ffsentinel:ff5-module', 'plan'), ('ffsentinel:ff6-module', 'plan'), ('ffsentinel:ff3-module', 'plan'), ('ffsentinel:module-check', 'self_test'), ('ffsentinel:module-ways', 'rule')):
            self.assertTrue(tools[key].available(), key)
            spec = I.describe(tools[key].script_path())
            self.assertIn(option, str(spec), key)


@unittest.skipUnless(os.environ.get('FF4_GBA_ROM') and os.path.isfile(os.environ.get('FF4_GBA_ROM', '')), 'needs FF4_GBA_ROM')
class TestModule(unittest.TestCase):
    def test_the_tables_pass_the_format(self):
        import ff4_module
        lines = ff4_module.check(os.environ['FF4_GBA_ROM'])
        self.assertGreaterEqual(len(lines), 6)                                   # the sixth: maps drawn again from the module
        for what, ok, said in lines:
            self.assertTrue(ok, (what, said))

    @unittest.skipUnless(os.path.isfile(os.path.join(os.environ.get('FF4_PSP_FOLDER', ''), 'PAC0.BIN')), 'needs FF4_PSP_FOLDER with PAC0.BIN and PAC1.BIN')
    def test_the_psp_look_passes_the_format(self):
        import ff4_module
        lines = ff4_module.check(os.environ['FF4_GBA_ROM'], os.environ['FF4_PSP_FOLDER'])
        self.assertGreaterEqual(len(lines), 9)                                   # with people, chests and doors
        for what, ok, said in lines:
            self.assertTrue(ok, (what, said))



class TestFinalFantasyIII(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import ff3_concord
        cls.c = ff3_concord.Concord()

    def test_the_fan_translation_keeps_every_number(self):
        for kind in ('monsters', 'items', 'magic', 'jobs', 'formations', 'shops', 'maps', 'chests', 'songs', 'events'):
            p = self.c.pair(kind, 'nes-english')
            self.assertEqual(self.c.to(kind, 5, 'nes-english'), [5], kind)
            self.assertEqual(p['equal'][0], p['equal'][1], kind)

    def test_the_remake_in_the_numbers_of_the_famicom(self):
        c = self.c
        self.assertEqual(c.to('formations', 77, 'nds-usa'), [1002])               # the first boss: a row of event_monster_party_table, told 1000 higher
        self.assertEqual(c.to('maps', 114, 'nds-usa'), ['t01_01'])
        self.assertEqual(c.back('maps', 't01_04', 'psp-usa'), 3)
        self.assertEqual(c.to('shops', 231, 'nds-usa'), ['t01:1'])
        self.assertEqual(c.across('events', 'd01_03:2', 'nds-usa')['nes-japan'], [49])
        self.assertEqual(c.pair('maps', 'nds-usa')['equal'], [309, 339])
        self.assertEqual(c.pair('songs', 'nds-usa')['equal'], [49, 65])

    def test_what_the_pairs_of_maps_were_not_made_from_agrees(self):
        w = self.c.pair('maps', 'nds-usa')['witness']
        self.assertEqual(w['songs'], [264, 268])
        self.assertEqual(w['monsters'], [164, 170])

    def test_the_disc_holds_the_ds_games_pairs(self):
        for kind in ('monsters', 'items', 'magic', 'jobs', 'formations', 'shops', 'events'):
            a, b = self.c.pair(kind, 'nds-usa'), self.c.pair(kind, 'psp-usa')
            self.assertEqual(a.get('to', a.get('groups')), b.get('to', b.get('groups')), kind)


class TestTheFirstTwo(unittest.TestCase):
    """Final Fantasy and Final Fantasy II: the stored pairs, no game file; rebuilt from the files where a folder with Analysis/ff1 and Analysis/ff2 is named."""
    @classmethod
    def setUpClass(cls):
        import ff1_concord
        import ff2_concord
        cls.one, cls.two = ff1_concord, ff2_concord
        cls.a, cls.b = ff1_concord.Concord(), ff2_concord.Concord()

    def test_the_cartridges_keep_every_number(self):
        for c, editions in ((self.a, ('nes-japan-b', 'nes-usa', 'msx-japan')), (self.b, ('nes-prototype',))):
            for kind, row in c.d['kinds'].items():
                for edition in editions:
                    if (kind, edition) != ('songs', 'msx-japan'):
                        self.assertEqual(c.to(kind, 5, edition), [5], (kind, edition))

    def test_the_first_game(self):
        c = self.a
        self.assertEqual(c.to('songs', 19, 'wsc-japan'), [18])                    # a battle won
        self.assertEqual(c.to('attacks', 3, 'gba-usa'), [68])
        self.assertEqual(c.pair('maps', 'psp-europe')['equal'], [62, 62])
        self.assertEqual(c.pair('maps', 'wsc-japan')['witness'], {'fights': [46, 46], 'songs': [67, 67], 'chests': [36, 36]})
        self.assertEqual(c.pair('events', 'psx-usa')['equal'], [178, 182])

    def test_the_second_game(self):
        c = self.b
        self.assertEqual(c.to('items', 172, 'gba-usa'), [172])
        self.assertEqual(c.to('items', 172, 'psp-europe'), [173])                 # two tomes put in
        self.assertEqual(sorted(c.to('events', 15, 'psx-usa')), [46, 47])         # the last battle, and the ending
        self.assertEqual(c.back('events', 32778, 'wsc-japan'), 1010)
        self.assertEqual(c.pair('chests', 'wsc-japan')['equal'], [234, 234])
        agree = c.pair('songs', 'gba-usa')['maps_agree']
        self.assertEqual(agree[0], agree[1])

    @unittest.skipUnless(os.path.isdir(os.path.join(os.environ.get('FF_ANALYSIS_ROOT', ''), 'Analysis', 'ff1')), 'needs FF_ANALYSIS_ROOT, the folder that holds Analysis/ff1 and Analysis/ff2')
    def test_rebuilt_from_the_files(self):
        import json
        for module, game in ((self.one, 'ff1'), (self.two, 'ff2')):
            files = self.one.wanted(module, game, os.environ['FF_ANALYSIS_ROOT'])
            old = module.load()
            self.assertEqual(json.loads(json.dumps(module.build(files, old))), old, game)
            self.assertIn('wsc-japan', module.BUILT)


class TestFinalFantasyVI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import ff6_concord
        cls.c = ff6_concord.Concord()

    def test_every_version_keeps_the_cartridges_numbers(self):
        for kind in ('monsters', 'items', 'magic', 'espers', 'characters', 'formations', 'shops', 'maps', 'messages', 'songs'):
            for edition in ('snes-usa', 'psx-usa', 'gba-usa', 'android'):
                self.assertEqual(self.c.to(kind, 5, edition), [5], (kind, edition))
        self.assertEqual(self.c.pair('monsters', 'psx-usa')['equal'], [384, 384])
        self.assertEqual(self.c.pair('monsters', 'gba-usa')['equal'], [331, 384])   # the same monsters, changed values
        self.assertEqual(self.c.pair('monsters', 'gba-usa')['more'], 39)

    def test_scripts_are_the_same_bytes_or_ten_bytes_further(self):
        self.assertEqual(self.c.pair('events', 'psx-usa')['equal'], [48581, 48581])
        self.assertEqual(self.c.pair('events', 'gba-usa')['equal'], [48581, 48581])
        usa = self.c.pair('events', 'snes-usa')
        self.assertEqual(usa['distances'], [0, 10])
        self.assertEqual(len(usa['places']), 1761)
        self.assertEqual(usa['equal'], [48148, 48581])
        self.assertEqual(self.c.pair('events', 'android')['equal'], [48532, 48581])   # Advance's scripts with the corrections its program makes at the start

    def test_what_stands_on_the_maps(self):
        for kind, n in (('people', 2193), ('triggers', 1164), ('exits', 1281), ('chests', 286)):
            for edition in ('snes-usa', 'psx-usa'):
                self.assertEqual(self.c.pair(kind, edition)['equal'], [n, n], (kind, edition))
        self.assertEqual(self.c.pair('people', 'gba-usa')['equal'], [2193, 2193])
        self.assertEqual(self.c.pair('people', 'gba-usa')['more'], 99)
        t = self.c.pair('triggers', 'gba-usa')                                   # an added trigger takes the place of an old one on its square
        self.assertEqual((t['equal'], t['changed_count'], t['gone']), ([1048, 1164], 116, 0))
        self.assertEqual(self.c.pair('chests', 'android')['changed_count'], 1)  # the chest its program corrects at the start


@unittest.skipUnless(os.path.isfile(os.environ.get('FF5_GBA_ROM', '')), 'needs FF5_GBA_ROM')
class TestModuleOfV(unittest.TestCase):
    def test_the_advance_look_passes_the_format(self):
        import ff5_module
        lines = ff5_module.check(os.environ['FF5_GBA_ROM'])
        self.assertGreaterEqual(len(lines), 6)                                   # the sixth: planes drawn again from the module's sheets
        for what, ok, said in lines:
            self.assertTrue(ok, (what, said))


@unittest.skipUnless(os.path.isfile(os.path.join(os.environ.get('FF5_ANDROID_FOLDER', ''), 'mpkh0.dat')), 'needs FF5_ANDROID_FOLDER with the files of the obb')
class TestModuleOfAndroidV(unittest.TestCase):
    def test_android_alone_makes_a_module_with_walls(self):
        import ff5_module
        lines = ff5_module.check(None, os.environ['FF5_ANDROID_FOLDER'])           # no other game file is needed
        self.assertGreaterEqual(len(lines), 6)                                   # the fifth: walls; the sixth: people stand on free squares
        for what, ok, said in lines:
            self.assertTrue(ok, (what, said))



@unittest.skipUnless(os.path.isfile(os.environ.get('FF6_GBA_ROM', '')), 'needs FF6_GBA_ROM')
class TestModuleOfVI(unittest.TestCase):
    def test_the_module_passes_the_format_and_has_walls(self):
        import ff6_module
        lines = ff6_module.check(os.environ['FF6_GBA_ROM'])
        self.assertEqual(len(lines), 10)                                          # the seventh: walls, and what witnesses them; the eighth: the two worlds
        for what, ok, said in lines:
            self.assertTrue(ok, (what, said))



@unittest.skipUnless(os.path.isfile(os.environ.get('FF3_NES_ROM', '')), 'needs FF3_NES_ROM (and FF3_ENGLISH for the fan translation)')
class TestModuleOfIII(unittest.TestCase):
    def test_the_module_passes_the_format_and_has_walls_and_the_card(self):
        import ff3_module
        lines = ff3_module.check(os.environ['FF3_NES_ROM'], os.environ.get('FF3_ENGLISH') or None)
        self.assertEqual(len(lines), 8)                                           # the seventh: the four worlds
        for what, ok, said in lines:
            self.assertTrue(ok, (what, said))


@unittest.skipUnless(os.path.isdir(os.path.join(os.environ.get('FF_ANALYSIS_ROOT', ''), 'Analysis', 'ff1')), 'needs FF_ANALYSIS_ROOT, the folder that holds Analysis/ff1 and Analysis/ff2')
class TestModulesOfIAndII(unittest.TestCase):
    def built(self, module, game):
        root = os.environ['FF_ANALYSIS_ROOT']
        files = [next((h for g in (game, 'ff1') for h in [module.find(root, g, folder, patterns)] if h), None) for folder, patterns, _help in module.PLACES.values()]
        lines = module.check(*files)
        self.assertEqual(len(lines), 8)
        for what, ok, said in lines:
            self.assertTrue(ok, (what, said))

    def test_the_first(self):
        import ff1_module
        self.built(ff1_module, 'ff1')

    def test_the_second(self):
        import ff2_module
        self.built(ff2_module, 'ff2')


if __name__ == '__main__':
    unittest.main()
