"""Directions of field charas (``ffd/field/directions.py``) against the original engine.

``tests/fixtures/field_direction_vectors.json`` holds what ``tools/direction_oracle.py`` read from
the library (the step table) and what its routines returned; the model must agree, and the
script words must name the directions the same way."""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))

from ffd.field import directions as D  # noqa: E402


class DirectionTests(unittest.TestCase):
    def test_model_agrees_with_the_library(self):
        import direction_oracle
        with open(os.path.join(ROOT, 'tests', 'fixtures', 'field_direction_vectors.json'), encoding='utf-8') as fh:
            doc = json.load(fh)
        self.assertEqual(doc['schema'], direction_oracle.SCHEMA)
        self.assertEqual(direction_oracle.differences(doc['native'], direction_oracle.model()), [])
        self.assertEqual(doc['native']['steps'][:4], [[0, -1], [0, 1], [-1, 0], [1, 0]])

    def test_names_follow_the_steps(self):
        for number, (dx, dy) in enumerate(D.STEPS):
            words = D.name(number)
            self.assertEqual('up' in words, dy < 0, number)
            self.assertEqual('down' in words, dy > 0, number)
            self.assertEqual('left' in words, dx < 0, number)
            self.assertEqual('right' in words, dx > 0, number)
        self.assertEqual(D.FACING, {0: 'up', 1: 'down', 2: 'left', 3: 'right'})

    def test_walks_and_faces(self):
        self.assertEqual([D.face_command_of_walk(c) for c in range(8)], [0x10, 0x11, 0x12, 0x13, 0x10, 0x11, 0x10, 0x11])
        self.assertEqual([D.face_direction(c) for c in range(0x10, 0x14)], [0, 1, 2, 3])
        with self.assertRaises(ValueError):
            D.walk_direction(8)
        with self.assertRaises(ValueError):
            D.face_direction(0x14)

    def test_script_words_use_the_same_names(self):
        from ffd.titles.dimensions import scripts
        self.assertEqual(scripts.DIRECTION, D.FACING)
        self.assertEqual([scripts._Words.move(c) for c in (0, 1, 4, 7)],
                         ['walk up', 'walk down', 'walk up-left', 'walk down-right'])
        self.assertEqual([scripts._Words.move(c) for c in (0x10, 0x11)], ['face up', 'face down'])

    def test_imode_uses_the_same_four_numbers(self):
        from ffd.mobile import field_chara
        self.assertEqual(tuple(D.NAMES[:4]), tuple(field_chara.DIRECTIONS))


if __name__ == '__main__':
    unittest.main()
