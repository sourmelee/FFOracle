"""Action commands of op 0x68 (``ffd/field/chara_commands.py``) against the original engine.

``tests/fixtures/field_chara_command_vectors.json`` holds what the library's own routines did to synthetic
charas (``tools/chara_command_oracle.py``); the model must agree, and the words must say what happened."""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ffd.field import chara_commands as C  # noqa: E402


class CharaCommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, 'tests', 'fixtures', 'field_chara_command_vectors.json'), encoding='utf-8') as fh:
            cls.doc = json.load(fh)

    def test_model_agrees_with_the_library(self):
        self.assertEqual({v['command'] for v in self.doc['vectors']}, set(C.TABLE))
        for v in self.doc['vectors']:
            const = {int(k): x for k, x in v['const'].items()}
            got = C.start(v['command'], v['chara'], const)
            native = v['result']
            for key in ('action', 'pose', 'frequency', 'speed', 'alpha', 'flags', 'frames'):
                self.assertEqual(got[key], native[key], (v['command'], key))
            if 'heights' in native:
                self.assertEqual([C.height_after(got, f + 1) for f in range(len(native['heights']))], native['heights'])
                self.assertEqual(native['heights'][native['frames'] - 1] - v['chara']['height'],
                                 {C.RISE: 32, C.SINK: -32}[got['action']])
                self.assertEqual(native['alpha_after'], v['chara']['alpha'])

    def test_each_group_changes_only_its_own_word(self):
        groups = (('frequency', range(0x20, 0x25)), ('speed', range(0x25, 0x2a)), ('alpha', range(0x2a, 0x2e)))
        changed = set()
        for v in self.doc['vectors']:
            for word, commands in groups:
                if v['command'] in commands:
                    for other, _ in groups:
                        if other != word:
                            self.assertEqual(v['result'][other], v['chara'][other], (v['command'], other))
                    if v['result'][word] != v['chara'][word]:
                        changed.add(v['command'])
        self.assertEqual(changed, set(range(0x20, 0x2e)))

    def test_words(self):
        self.assertEqual([C.name(c) for c in (0x0c, 0x0d)], ['rise one tile', 'sink one tile'])
        self.assertEqual([C.name(c) for c in range(0x20, 0x25)],
                         ['movement frequency up', 'movement frequency down', 'highest movement frequency',
                          'lowest movement frequency', 'default movement frequency'])
        self.assertEqual([C.name(c) for c in range(0x2a, 0x2e)],
                         ['opacity up', 'opacity down', 'highest opacity', 'lowest opacity'])
        self.assertEqual((C.name(0x0b), C.name(0x45)), ('pause', 'stand and wait'))
        self.assertEqual(C.name(0x99), '99')

    def test_script_words_use_the_same_names(self):
        from ffd.titles.dimensions import scripts
        self.assertEqual([scripts._Words.move(c) for c in range(256)], [C.name(c) for c in range(256)])


if __name__ == '__main__':
    unittest.main()
