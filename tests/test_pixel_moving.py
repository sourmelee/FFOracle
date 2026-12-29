"""Maps of the Pixel Remasters that move: the quick painter beside the reader's own, on a floor made up here; and, with ``FFPR_STEAM`` set, on floors of the games."""
import itertools
import os
import random
import types
import unittest
from collections import namedtuple
from pathlib import Path

import numpy as np

from ffd.titles import pixel
from ffd.titles.ffsentinel import load_json, tool
from ffd.titles.pixel.moving import LivingFloor, View

STEAM = os.environ.get("FFPR_STEAM")
Layer = namedtuple("Layer", "name squares opacity shown")


def dots(r, wide, high, clear=0.0, masks=False):
    """Rows of made-up dots; some of the clear ones stand for a run of colours."""
    rows = []
    for _ in range(high):
        row = bytearray()
        for _ in range(wide):
            if r.random() < clear:
                row += bytes([r.choice((0, 128, 255)) for _ in range(3)]) + b"\0"
            elif masks:
                row += bytes([255 if r.random() < .1 else 0, r.randrange(256) if r.random() < .3 else 0, r.randrange(256), r.choice((90, 180, 255))])
            else:
                row += bytes(r.randrange(256) for _ in range(3)) + bytes([r.choice((255, 255, 255, 120))])
        rows.append(bytes(row))
    return rows


def made_up(seed=1, sea=False):
    """A ``pr_moving.Moving`` of 7 by 5 squares without any game: a sheet of squares, one of masks, water, what lies far and near."""
    r, M = random.Random(seed), tool("pr_moving")
    m = object.__new__(M.Moving)
    look = lambda w, h, smooth=True: M.Look(rows=dots(r, w, h), smooth=smooth)
    m.S = object.__new__(tool("pr_media").Sheet)
    sheet, masks = {"firstgid": 1, "tilewidth": 16, "tileheight": 16}, {"firstgid": 33, "tilewidth": 16, "tileheight": 16}
    m.S.sets, m.S.kept = [(masks, dots(r, 64, 32, .3, True), 4), (sheet, dots(r, 128, 64, .15), 8)], {}
    squares = lambda first, many, none: [0 if r.random() < none else r.randint(first, first + many - 1) | r.choice((0, 0, 0x80000000)) * (first == 1) for _ in range(35)]
    m.layers = [Layer("TileGroup/BottomLayer", squares(1, 32, .4 if sea else 0), 1, True), Layer("TileGroup/GroundLayer", squares(1, 32, .7), 1, True), Layer("TileGroup/UpperLayer", squares(1, 32, .8), .5, True)]
    m.F = types.SimpleNamespace(width=7, height=5, tile=16, objects=())
    m.size, m.wide, m.tall, m.back, m.corner = 16, 112, 80, (.1, .2, .3, 1.0), [0, 0]
    m.shows, m.regions = {4: [(130, 4), (90, 5), (200, 6)], 9: [(100, 9), (100, 10)]}, {(None, 2, 2): True}
    m.runs_at, m.pal, m.speed = {}, [M.Look(rows=dots(r, 128, 128), smooth=False)] * 2, {layer.name: 1.3 for layer in m.layers}
    n = {"_PalAnimSpeed": 1.3, "_ScrollSpeedX": .03, "_ScrollSpeedY": -.02, "_FluctuationSpeedScale": .05, "_FluctuationMagnification": 1.4, "_FluctuationAspectRatio": .3, "_NormalSpeedX": -.01, "_NormalSpeedY": .01, "_NormalSpeedScaleL": 2.0,
         "_HighlightCutoffThreshold": .9, "_HighlightIntensity": 2.0, "_ReflectionIntensity": .25, "_UseCustomWaterColor": .4, "_WaterBlendRatio": .5, "_BaseColorSaturation": .78, "_BaseColorBrightness": .7, "_CondensingPatternSpeed": 1.0,
         "_CondensingPatternScale": 4.0, "_CondensingPatternIntensity": .6, "_FallFluctuationSpeed": .4, "_FallFluctuationHeight": 4.0, "_FallSpeed": .04, "_FallLength": .16, "_WaterOffsetX": 0.0, "_WaterOffsetY": 0.0}
    c = {"_WaterColor": (.1, .3, .7, .9), "_CondensingPatternColor": (.9, .8, 1.0, 1.0)}
    m.water = {"TileGroup/BottomLayer": (squares(33, 8, .3), n, c)}
    m.looks = {M.COMMON % name: look(32, 32) for name in M.PICTURES.values()}
    far, near = (object.__new__(M.Ground) for _ in range(2))
    for ground, own in ((far, {"width": 112, "height": 80, "h_center_width": 48, "v_center_height": 32, "h_manual_scroll": True, "h_manual_speed_scale": .5, "v_manual_scroll": True, "v_manual_speed_scale": .5}),
                        (near, {"width": 200, "height": 300, "h_center_width": 48, "v_center_height": 32, "auto_scroll": True, "h_speed": 20, "v_speed": -7})):
        ground.own, ground.sea, ground.off = own, False, False
    far.mix, near.mix, far.name, near.name, far.path, near.path = "over", "multiply", "FarBGLayer1", "NearBGLayer1", "far", "near"
    m.looks.update(far=M.Look(rows=dots(r, 48, 32), smooth=False), near=M.Look(rows=dots(r, 48, 32, .3), smooth=False))
    m.far, m.near, m.seas = [far], [near], {}
    if sea:
        far.sea, tex = True, {"_MainTex": look(32, 32), "_OceanTex": look(64, 64), "_FreshTex": look(32, 32), "_NoiseTex": look(32, 32)}
        names = "_OceanScrollSpeed _WaveDirection _WaveSpeed _WaveLength _SubSolarX _SubSolarY _SubSolarRadius _OceanDisplacementSpeed _OceanDisplacementScaleFactor _OceanHorizontalDisplacementScale _OceanVerticalDisplacementScale " \
                "_OceanAlphaIntensity _OceanBaseIntensity _FreshAlphaIntensity _FreshBaseIntensity _OceanRiverBlendRatio _WaterControllerChannel".split()
        numbers = dict(zip(names, (.08, 4.0, .005, .016, .9, .6, 1.8, .025, 128.0, 4.0, 4.0, .7, .7, 1.0, .2, 1.0, 1.0)))
        m.seas = {"FarBGLayer1": (numbers, {k: (.2, .3, .5, 1.0) for k in ("_OceanBaseColor", "_OceanAddColor", "_FreshBaseColor", "_FreshAddColor")}, tex)}
    return m


class PainterTests(unittest.TestCase):
    def test_a_made_up_floor_is_painted_alike(self):
        for seed, sea in ((1, False), (2, False), (3, True)):
            m = made_up(seed, sea)
            floor = LivingFloor(m)
            for clock in (0.0, .37, 2.9):
                slow = m.picture(clock)
                slow = np.frombuffer(slow.rgba(), np.uint8).reshape(80, 112, 4)[..., :3].astype(int)
                off = np.abs(floor.paint(clock).astype(int) - slow).max(2)
                self.assertLessEqual((off > 2).sum(), 12, (seed, clock, int(off.max())))       # a dot on the edge between two can fall to the other side by the last digit

    def test_a_part_and_every_third_dot(self):
        floor = LivingFloor(made_up(5))
        whole = floor.paint(1.5)
        self.assertTrue((floor.paint(1.5, np.arange(20, 90, 3), np.arange(5, 70, 3)) == whole[5:70:3, 20:90:3]).all())
        view = View(floor, 1.5, {})
        self.assertTrue((np.asarray(view.seen((20, 5, 90, 70), 3)) == whole[5:70:3, 20:90:3]).all())
        self.assertTrue((np.asarray(view.crop((3, 4, 9, 10))) == whole[4:10, 3:9]).all())

    def test_boxes_over_a_view(self):
        from ffd.titles.rom_common import KINDS, draw_objects
        marks, floor = {}, LivingFloor(made_up(5))
        objects = {"exits": [{"x": 1, "y": 1}]}
        shown = draw_objects(View(floor, 0.0, marks), objects, 16, ["exits"])
        self.assertEqual(shown.crop((16, 16, 17, 17)).getpixel((0, 0)), KINDS["exits"][1])
        kept = marks["boxes"]
        draw_objects(View(floor, 1.0, marks), objects, 16, ["exits"])
        self.assertIs(marks["boxes"], kept)                                      # drawn once for a whole play
        self.assertGreater(shown.took, 0)

    def test_the_reader_is_copied(self):
        self.assertIn("tools/pr_moving.py", load_json("SOURCE.json")["files"])


@unittest.skipUnless(STEAM and Path(STEAM).is_dir(), "FFPR_STEAM is not set")
class RetailTests(unittest.TestCase):
    #: game -> floor, a part of it in squares, what moves there
    SPOTS = {1: ("Map_30051_1", (10, 10, 12, 8), "squares of water"), 3: ("Map_30191_3", (24, 5, 10, 8), "squares of water"), 4: ("Map_30050", (5, 5, 12, 8), "ground(s)"), 5: ("Map_30241_1", (0, 0, 12, 8), "colours that run"), 6: ("Map_10010", (88, 40, 12, 8), "the sea")}

    @classmethod
    def setUpClass(cls):
        from ffd.titles.pixel.data import PixelGame
        cls.games = {}
        for entry in sorted(os.scandir(STEAM), key=lambda e: e.name):
            found = pixel.open_folder(entry.path) if entry.is_dir() else None
            if found is not None:
                cls.games[pixel.NUMBER_OF[found.key]] = PixelGame(found.path, found.key)

    def test_floors_are_painted_alike(self):
        for number, (floor, (x, y, w, h), words) in self.SPOTS.items():
            if number not in self.games:
                continue
            game = self.games[number]
            key = next(k for k, v in game.floors.items() if v[1] == floor)
            self.assertIn(words, game.map_moves(key))
            living = game.living(key)
            slow = living.living.picture(1.3, (x, y, w, h))
            slow = np.frombuffer(slow.rgba(), np.uint8).reshape(16 * h, 16 * w, 4)[..., :3].astype(int)
            quick = living.paint(1.3, np.arange(16 * x, 16 * (x + w)), np.arange(16 * y, 16 * (y + h)))
            self.assertLessEqual((np.abs(quick.astype(int) - slow).max(2) > 2).sum(), 4, floor)

    def test_pictures_one_after_the_other(self):
        for number, game in self.games.items():
            small = next(k for k in game.floors if game.map_moves(k) and game.living(k).width * game.living(k).height < 600 * 256)
            made = list(itertools.islice(game.map_motion(small), 8))
            self.assertGreater(len({image.tobytes() for image in made}), 1, (number, small))
            self.assertEqual(made[0].tobytes(), game.map_image(small)[0].convert("RGB").tobytes())
            world = next(k for k, v in game.floors.items() if v[1] == "Map_10010")
            self.assertIsInstance(game.map_image(world)[0], View)
            first, second = (view.crop((0, 0, 64, 64)) for view in itertools.islice(game.map_motion(world), 2))
            self.assertEqual(first.size, second.size)


if __name__ == "__main__":
    unittest.main()
