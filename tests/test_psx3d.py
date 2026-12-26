"""The fast painter of PlayStation polygons gives what FFSentinel's plain one gives. Made-up shapes, no game files."""
import random
import unittest

import numpy as np

from ffd.titles import psx3d
from ffd.titles.ffsentinel import tool


class Painter(unittest.TestCase):
    def test_same_dots(self):
        D, rnd = tool("psx_3d"), random.Random(7)
        memory = D.Memory()
        memory.v = [rnd.choice((0, 0x8000, 0x801F, 0xFC1F, 0x83E0, 0xFFFF, 0x9234)) for _ in memory.v]

        def shapes():
            rnd = random.Random(3)
            out = []
            for i in range(90):
                n, x, y, size = rnd.choice((3, 4)), rnd.uniform(-10, 100), rnd.uniform(-10, 80), rnd.choice((3, 9, 30, 90))
                at = [(x + rnd.uniform(0, size), y + rnd.uniform(0, size), rnd.uniform(1, 9)) for _ in range(n)]
                colours = [tuple(rnd.randrange(256) for _ in range(3)) for _ in range(rnd.choice((1, n)))]
                uv = [(rnd.randrange(256), rnd.randrange(256)) for _ in range(n)] if i % 3 else None
                out.append(D.Polygon(at, colours, uv, rnd.choice((0, 0x85, 0x112)), rnd.randrange(1 << 15), rnd.choice((None, None, 0, 1, 2, 3))))
            return out
        slow = D.Canvas(96, 72)
        slow.paint(shapes(), memory)
        fast = psx3d.paint(shapes(), memory, 96, 72)
        a, b = np.frombuffer(slow.rows(), np.uint8).reshape(72, 96, 4).astype(int), np.asarray(fast).astype(int)
        self.assertGreater(int((a[:, :, 3] > 0).sum()), 2000)
        self.assertLessEqual(int(np.abs(a - b).max()), 1)

    def test_nothing_to_paint(self):
        self.assertIsNone(psx3d.fitted([], None, 20, 10).getbbox())


if __name__ == "__main__":
    unittest.main()
