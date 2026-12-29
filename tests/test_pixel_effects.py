"""Effects of the Pixel Remasters: the quick painter beside FFSentinel's own, and shows from real games.

Retail tests: ``FFPR_STEAM``, the folder that holds the Steam folders."""
from __future__ import annotations

import os
import random
import unittest
from pathlib import Path

import numpy as np

from ffd.titles import pixel
from ffd.titles.ffsentinel import load_json, tool
from ffd.titles.pixel import effects

STEAM = os.environ.get("FFPR_STEAM", "")
WORDS = ("PIXELATE_ON", "NOISE_ON", "SCALE_WITH_ALPHA_ON", "POLAR_ON", "SCROLL_ON", "BASE_TO_ALPHA_ON", "MASK_ON", "MASK_SCROLL_ON", "DISSOLVE_ON", "SUBTRACT_ON", "ALPHA_REDUCTION_ON", "CUTOFF_ON",
         "GRDIENT_ON", "ALPHA_EDGE_ON", "COLOR_REDUCTION_ON", "PREMULTIPLYALPHA_ON", "GRADIENT_TEX_ON", "RAMP_ON")


def material(r, mix=(5, 1), keys=None):
    """A made-up material with every number the picture program asks for."""
    n = {k: r.uniform(-1, 1.5) for k in tool("pr_shader").NUMBERS}
    n.update(_Edge=r.uniform(.1, 1), _CutOffThreshold=r.uniform(0, .5), _AEmission=r.random(), _Emission=r.random(), _BuiltInTime=1.0, _PixelScale=float(r.choice((8, 16))), _ColorReductionLevel=float(r.randint(2, 9)),
             _AlphaReductionLevel=float(r.randint(2, 9)), _Src=float(mix[0]), _Dst=float(mix[1]), _AlphaMask=float(r.choice((14, 15))), _FlipX=float(r.random() < .3))
    n["_AlphaEdgeMax"] = n["_AlphaEdgeMin"] + r.uniform(.1, 1)
    c = {k: tuple(r.random() for _ in range(4)) for k in ("_GradientWhiteColor", "_GradientBlackColor", "_AlphaEdgeColor", "_GradientTexBase")}
    return tool("pr_effects").Paint("made", frozenset(k for k in WORDS if r.random() < .3) if keys is None else frozenset(keys), n, c, {}, 0, -1)


def picture(r, smooth):
    w, h = r.choice((4, 8)), r.choice((4, 8))
    return tool("pr_effects").Picture("made", w, h, bytes(r.randrange(256) for _ in range(4 * w * h)), smooth, (r.randrange(3), r.randrange(3)))


class PaintTests(unittest.TestCase):
    def test_the_picture_program_on_many_dots(self):
        r, play = random.Random(4), tool("pr_effect_play")
        for turn in range(60):
            q, pictures = material(r), {name: picture(r, r.random() < .5) for name in ("_MainTex", "_MaskTex", "_NoiseTex", "_GradientTex", "_RampTex")}
            u, v = (np.array([r.random() for _ in range(25)]) for _ in range(2))
            tint, clock = tuple(r.uniform(.05, 1) for _ in range(4)), r.uniform(0, 3)
            colour, alpha, drawn = effects.dots(q.keys, q.n, q.c, pictures, u, v, tint, clock)
            take, off = play.taker(pictures), 0
            for i in range(25):
                one = play.dot(q.keys, q.n, q.c, take, (u[i], v[i]), tint, clock)
                if one is None or drawn is not None and not drawn[i]:
                    off += (one is None) != (drawn is not None and not drawn[i])
                else:
                    off += max(abs(a - b) for a, b in zip(one, (*colour[i], alpha[i]))) > 2e-3
            self.assertLessEqual(off, 1, (turn, sorted(q.keys)))           # a step of alpha or colour can fall to the other side by the last digit

    def test_faces_meet_the_ground_alike(self):
        r, play = random.Random(9), tool("pr_effect_play")
        Face = play.Face
        for mix in ((5, 1), (1, 1), (5, 10), (1, 10), (3, 1), (0, 6), (4, 1), (7, 10)):
            q, pictures = material(r, mix, ("GRDIENT_ON",)), {"_MainTex": picture(r, False)}
            faces = [Face([(x, y), (x + a, y + b), (x + a - b, y + b + a), (x - b, y + a)][:r.choice((3, 4))], [(0, 0), (1, 0), (1, 1), (0, 1)], tuple(r.random() for _ in range(4)), q, 0)
                     for x, y, a, b in ((r.uniform(-9, 9), r.uniform(-9, 9), r.uniform(3, 9), r.uniform(-4, 4)) for _ in range(5))]
            for f in faces:
                f.uv = f.uv[:len(f.p)]
            slow, quick = play.Canvas((24, 20), 1.25, (.2, .3, .4, .5)), effects.Painter((24, 20), 1.25, (.2, .3, .4, .5))
            slow.run(faces, pictures, .5)
            quick.run(faces, pictures, .5)
            self.assertLess(np.abs(np.array(slow.d, np.float32).reshape(20, 24, 4) - quick.d).max(), 3e-3, mix)
            slow.lay(slow.clear())
            quick.lay(quick.clear())
            self.assertLess(np.abs(np.array(slow.d, np.float32).reshape(20, 24, 4) - quick.d).max(), 3e-3, mix)

    def test_a_figure_under_a_reaction(self):
        r, play = random.Random(2), tool("pr_effect_play")
        for add in (False, True):
            n, c = {**play.PLAIN, "_ColorWeight": .7, "_ColorSpeed": 2.0, "_NegaposiWeight": .4, "_TintColorWeight": .6}, {k: tuple(r.random() for _ in range(3)) + (0.0 if add else 1.0,) for k in ("_Color1", "_Color2", "_TintColor")}
            p = np.array([[r.random() for _ in range(4)] for _ in range(20)], np.float32)
            got = effects.tinted(p, np.full(20, .5), (add, n, c), 1.3)
            for i in range(20):
                one = play.figure(add, n, c, lambda name, u, v: tuple(float(x) for x in p[i]), (.5, .5), 1.3)
                self.assertLess(max(abs(min(1, max(0, a)) - b) for a, b in zip(one, got[i])), 2e-3)

    def test_the_readers_are_copied(self):
        recorded = load_json("SOURCE.json")["files"]
        for name in ("tools/pr_effects.py", "tools/pr_effect_play.py", "tools/pr_shader.py"):
            self.assertIn(name, recorded)


@unittest.skipUnless(STEAM and Path(STEAM).is_dir(), "FFPR_STEAM is not set")
class RetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ffd.titles.pixel.data import PixelGame
        cls.games = {}
        for entry in sorted(os.scandir(STEAM), key=lambda e: e.name):
            found = pixel.open_folder(entry.path) if entry.is_dir() else None
            if found is not None:
                cls.games[pixel.NUMBER_OF[found.key]] = PixelGame(found.path, found.key)

    def test_every_effect_is_listed(self):
        for n, game in self.games.items():
            shows = effects.PixelShows(game)
            listed = {e.show.effect for entries in shows.groups.values() for e in entries}
            self.assertEqual(listed, set(shows.effects.names), n)
            self.assertGreater(len(shows.monsters), 100, n)
            self.assertGreater(len(shows.members), 10, n)
            self.assertGreater(len(shows.grounds), 20, n)
            self.assertIn(shows.poses[0], (["default_00"], ["idle_00"]), n)

    def test_a_spell_from_beginning_to_end(self):
        for n, game in self.games.items():
            shows = effects.PixelShows(game)
            entry = next(e for e in shows.groups["Abilities"] if e.name == "Cure")
            if not list(Path(game.files.place).glob(entry.show.effect + "_*")):
                continue                                                      # the folder may hold a part of the game
            self.assertIn("first version", entry.show.users, n)
            reel = shows.play(entry, next(iter(shows.monsters)), next(iter(shows.members)), next(iter(shows.grounds))).run()
            self.assertEqual(reel.error, "", n)
            self.assertGreater(reel.count, 10, n)
            first, middle, last = (np.asarray(reel.frame(k)).astype(int) for k in (0, reel.count // 2, reel.count - 1))
            self.assertEqual(first.shape, (effects.SIZE[1], effects.SIZE[0], 3))
            self.assertGreater((np.abs(middle - last).max(2) > 24).sum(), 100, n)

    def test_the_page_opens(self):
        import tkinter as tk
        from ffd.data.ffdata import FFData
        from ffd.titles.pixel import views
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        try:
            n, game = next(iter(self.games.items()))
            data = FFData()
            empty = getattr(views, f"Pr{n}ShowTab")(root, data)
            empty.on_data_change()
            self.assertIn("Steam folder", empty.note.cget("text"))
            data.set_title(game.key, game.files.folder)
            page = getattr(views, f"Pr{n}ShowTab")(root, data)
            page.on_data_change()
            page.goto("Abilities", next(e.number for e in page.shows.groups["Abilities"] if e.name == "Cure"))
            root.update()
            page.reel.wait(60)
            page._poll()
            self.assertIn("pictures", page.note.cget("text"))
            self.assertEqual(page.reel.error, "")
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
