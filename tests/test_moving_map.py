"""A map whose picture moves: the pictures made beside the window, and the button of the Maps page. One test plays a field of Final Fantasy VIII (``FF8_PSX_DISC``)."""
import gc
import itertools
import os
import time
import tkinter as tk
import unittest

from PIL import Image

from ffd.data.ffdata import FFData
from ffd.files_io import sources
from ffd.titles.moving_map import MovingMap

DISC = os.environ.get("FF8_PSX_DISC")


def wait(what, seconds=20, meanwhile=lambda: None):
    until = time.time() + seconds
    while not what() and time.time() < until:
        meanwhile()
        time.sleep(0.005)
    return what()


class MovingMapTests(unittest.TestCase):
    def test_pictures_come_again_once_all_are_made(self):
        moving = MovingMap(iter("abc"), str.upper)
        self.assertTrue(wait(lambda: moving.over))
        self.assertEqual([moving.at(n) for n in range(7)], list("ABCABCA"))

    def test_only_so_many_are_kept(self):
        moving = MovingMap(itertools.count(), kept=5)
        self.assertTrue(wait(lambda: moving.over))
        self.assertEqual((moving.made, moving.at(12)), ([0, 1, 2, 3, 4], 2))

    def test_a_picture_that_is_not_made_yet(self):
        slow = iter(lambda: time.sleep(0.05) or 1, None)
        moving = MovingMap(slow)
        self.assertIsNone(moving.at(100))
        moving.close()
        moving._thread.join(5)
        self.assertFalse(moving._thread.is_alive())

    def test_an_error_is_kept_in_words(self):
        moving = MovingMap(iter(()).__next__() for _ in range(1))
        self.assertTrue(wait(lambda: moving.over))
        self.assertIn("Error", moving.error)
        self.assertIsNone(moving.at(0))


@unittest.skipUnless(DISC, "set FF8_PSX_DISC to the first disc of your Final Fantasy VIII (.chd, USA)")
class RetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = FFData()
        sources.add(cls.data, DISC)
        from ffd.titles.ff8psx.data import KEY, game_of
        cls.game = game_of(cls.data, KEY)

    def test_particles_fly(self):
        moving = [n for n in range(28, 48) if self.game.map_moves(n)]      # 26 of the first disc's fields have particles
        self.assertEqual(moving, [29, 34, 43])
        number = moving[1]
        self.assertIn("source(s) of particles", self.game.map_moves(number))
        still = self.game.map_image(number)[0]
        made = list(itertools.islice(self.game.map_motion(number), 4))
        self.assertEqual({image.size for image in made}, {still.size})
        self.assertEqual(len({image.tobytes() for image in made}), 4)
        shown = self.game.map_image(number, ("particles",))[0].convert("RGB")
        later = next(itertools.islice(self.game.map_motion(number), 59, None))      # the still picture shows the sixtieth round
        self.assertEqual(later.tobytes(), shown.tobytes())

    def test_the_button(self):
        from ffd.titles.ff8psx import views as pages
        root = tk.Tk()
        try:
            root.geometry("1200x800")
            tab = pages.PsxMapTab(root, type("App", (), {"data": self.data})())
            tab.pack(fill="both", expand=True)
            tab.on_data_change()
            moving, quiet = 34, 33
            tab.goto(quiet)
            root.update()
            self.assertEqual(tab.play_button.winfo_manager(), "")
            tab.goto(moving)
            root.update()
            self.assertEqual(tab.play_button.winfo_manager(), "pack")
            first = tab.panel._img
            tab.play_button.invoke()
            self.assertEqual(tab.play_button.cget("text"), "Stop")
            self.assertTrue(wait(lambda: tab.panel._img is not first and len(tab.moving.made) > 3, meanwhile=root.update))
            tab.play_button.invoke()
            self.assertEqual((tab.play_button.cget("text"), tab.moving), ("Play", None))
            self.assertIs(tab.panel._img, first)
            tab.play_button.invoke()
            tab.goto(quiet)                                   # another map stops it
            root.update()
            self.assertIsNone(tab.moving)
        finally:
            root.destroy()
            gc.collect()


if __name__ == "__main__":
    unittest.main()
