"""Android pictures in the phone's style, on invented pictures."""
import unittest

import numpy as np
from PIL import Image

from ffd.ports import phone_style as style


def picture(rows, scale=2):
    a = np.array([[c + (255,) if c else (0, 0, 0, 0) for c in row] for row in rows], np.uint8)
    return a.repeat(scale, 0).repeat(scale, 1)


RED, DARK, BLUE, NIGHT = (200, 40, 40), (90, 10, 10), (40, 40, 200), (10, 10, 90)


class PhoneStyleTests(unittest.TestCase):
    def test_big_pixels_of_colours_that_are_there(self):
        rng = np.random.default_rng(1)
        a = np.dstack([rng.integers(0, 255, (12, 10, 3), np.uint8), np.full((12, 10), 255, np.uint8)])
        a[:4, :4, 3] = 0
        out = style.reduced(a, 6)
        self.assertEqual(out.shape, a.shape)
        self.assertTrue((out[::2, ::2] == out[1::2, 1::2]).all())
        self.assertFalse(out[:4, :4].any())
        colours = {tuple(c) for c in out[out[..., 3] > 0][:, :3]}
        self.assertLessEqual(len(colours), 6)
        self.assertLessEqual(colours, {tuple(c) for c in a[a[..., 3] > 0][:, :3]})

    def test_a_picture_in_big_pixels_stays(self):
        self.assertIsNone(style.reduced(picture([[RED, DARK], [None, RED]]), 15))

    def test_an_odd_edge_is_covered(self):
        a = np.full((5, 4, 4), 255, np.uint8)
        a[0, 0, 0] = 9
        self.assertTrue((style.reduced(a, 4)[..., 3] == 255).all())

    def test_the_phones_shape_in_other_colours(self):
        phone = picture([[RED, RED, None], [DARK, RED, RED]], 8)
        same, other = phone.copy(), picture([[BLUE, BLUE, None], [NIGHT, BLUE, BLUE]], 8)
        same[1, 1, :3] = other[1, 1, :3] = 255                                                  # a finer detail of Android's
        self.assertEqual(style.recoloured(phone, same, other).tolist(), picture([[BLUE, BLUE, None], [NIGHT, BLUE, BLUE]], 8).tolist())
        self.assertIsNone(style.recoloured(phone, same, picture([[BLUE, None, None], [NIGHT, BLUE, BLUE]], 8)))

    def test_fill_leaves_the_phones_own_and_words_alone(self):
        rng = np.random.default_rng(2)
        fine = Image.fromarray(np.dstack([rng.integers(0, 255, (32, 32, 3), np.uint8), np.full((32, 32), 255, np.uint8)]))
        names = ["mon1_0", "mon1_1", "mon2_0", "efcimg3_1_0", "sysimg0_0", "feimg0_0"]
        out = style.fill(names, lambda n: fine, {"mon1_0": lambda: fine})
        self.assertEqual({n: how for n, (_im, how) in out.items()}, {"mon1_1": "recoloured", "mon2_0": "reduced", "feimg0_0": "reduced"})


if __name__ == "__main__":
    unittest.main()
