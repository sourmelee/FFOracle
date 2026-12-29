"""Battle shows of the SNES games: the picture chip on made-up memory, a reel on a made-up bench, the page. The retail tests read your own
cartridges: ``FF4_SNES_ROM``, ``FF5_SNES_ROM``, ``FF6_SNES_ROM`` or ``FF6_SNES_USA_ROM``, with ``FF5_GBA_ROM`` or ``FF6_GBA_ROM`` for borrowed shows."""
import collections
import gc
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
from PIL import Image

from ffd.data.ffdata import FFData
from ffd.effects import shows as module, snes_screen as chip
from ffd.files_io import sources
from ffd.gui_core import editions, registry

ROMS = {k: os.environ.get(v) for k, v in {"ff4-snes": "FF4_SNES_ROM", "ff5-snes": "FF5_SNES_ROM", "ff6-snes": "FF6_SNES_ROM", "ff5-gba": "FF5_GBA_ROM", "ff6-gba": "FF6_GBA_ROM"}.items()}
RED, GREEN, BLUE = (255, 0, 0), (0, 255, 0), (0, 0, 255)


class Screen:
    """A picture of one layer in mode 1: tile 1 is a corner (red top row, green left column, clear else), at the upper left."""

    def __init__(self):
        self.vram, self.oam = bytearray(0x10000), bytearray(544)
        colours = bytearray(512)
        for i, value in {0: 0, 1: 31, 2: 31 << 5, 3: 31 << 10, 129: 31, 130: 31 << 5}.items():
            colours[2 * i:2 * i + 2] = value.to_bytes(2, "little")
        self.colours = bytes(colours)
        self.regs = bytearray(64)
        self.regs[0], self.regs[5], self.regs[7], self.regs[0x2C] = 15, 1, 0x04, 1      # full light, mode 1, map at 0800, layer 1 shown
        self.across, self.down, self.turn, self.fixed = [0] * 4, [0] * 4, [0x100, 0, 0, 0x100, 0, 0, 0, 0], [0, 0, 0]
        for row in range(8):                               # planes 0 and 1: colour 1 in the top row, colour 2 in the left column below
            self.vram[32 + 2 * row], self.vram[33 + 2 * row] = (0xFF, 0) if row == 0 else (0, 0x80)
        self.tile(0, 0, 1)
        for k in range(128):
            self.oam[4 * k + 1] = 240                      # objects below the picture
        self.changes = {}

    def tile(self, x, y, entry):
        at = 0x800 + 2 * (32 * y + x)
        self.vram[at:at + 2] = entry.to_bytes(2, "little")

    def lines(self):
        out = []
        for y in range(224):
            regs = bytearray(self.regs)
            for register, value in self.changes.get(y, {}).items():
                regs[register] = value
            out.append((bytes(regs), tuple(self.across), tuple(self.down), tuple(self.turn), tuple(self.fixed), self.colours))
        return out

    def draw(self, **more):
        return chip.draw(chip.pack(self.lines()), bytes(self.vram), bytes(self.oam), **more)


class ChipTests(unittest.TestCase):
    def setUp(self):
        self.s = Screen()
        self.s.down[0] = -1 & 1023                         # the chip begins with line 1: this puts the first row of the map on line 0

    def at(self, picture, x, y):
        return tuple(int(v) for v in picture[y, x])

    def test_a_tile_its_place_and_its_mirrors(self):
        s = self.s
        p = s.draw()
        self.assertEqual(p.shape, (224, 256, 3))
        self.assertEqual([self.at(p, x, y) for x, y in ((0, 0), (7, 0), (0, 5), (3, 3), (8, 0))], [RED, RED, GREEN, (0, 0, 0), (0, 0, 0)])
        s.tile(0, 0, 0x4001)
        self.assertEqual([self.at(s.draw(), x, y) for x, y in ((7, 5), (0, 5))], [GREEN, (0, 0, 0)])
        s.tile(0, 0, 0x8001)
        self.assertEqual([self.at(s.draw(), x, y) for x, y in ((3, 7), (3, 0))], [RED, (0, 0, 0)])
        s.across[0] = -3 & 1023
        self.assertEqual([self.at(s.draw(), x, y) for x, y in ((3, 7), (10, 7), (2, 7), (11, 7))], [RED, RED, (0, 0, 0), (0, 0, 0)])

    def test_large_tiles_take_their_four_neighbours(self):
        s = self.s
        s.regs[5] |= 0x10
        s.vram[32 * 18:32 * 18 + 32] = s.vram[32:64]       # tile 1 + 17: right and below
        p = s.draw()
        self.assertEqual([self.at(p, x, y) for x, y in ((0, 0), (8, 8), (8, 9), (0, 8))], [RED, RED, GREEN, (0, 0, 0)])

    def test_light_and_darkness(self):
        self.s.regs[0] = 7
        self.assertEqual(self.at(self.s.draw(), 0, 0)[0], 15 * 255 // 31)
        self.s.regs[0] = 0x8F
        self.assertFalse(self.s.draw().any())

    def test_a_register_may_change_on_any_line(self):
        self.s.tile(0, 1, 1)
        self.s.changes = {8: {0x2C: 0}}
        p = self.s.draw()
        self.assertEqual([self.at(p, 0, y) for y in (0, 8, 9)], [RED, (0, 0, 0), GREEN])

    def test_objects(self):
        s = self.s
        s.regs[0x2C], s.regs[1] = 0x11, 0
        s.oam[0:4] = bytes([4, 2, 1, 0x00])                # lowest priority: the layer goes before it only with its own priority
        p = s.draw()
        self.assertEqual([self.at(p, x, y) for x, y in ((4, 2), (11, 2), (4, 5), (4, 0))], [RED, RED, GREEN, RED])
        s.oam[0:4] = bytes([256 - 4, 2, 1, 0x40])
        s.oam[512] = 1                                     # the ninth bit of x: 4 dots beyond the left side
        self.assertEqual([self.at(s.draw(), x, y) for x, y in ((3, 4), (3, 2), (4, 2))], [GREEN, RED, (0, 0, 0)])
        self.assertEqual(self.at(s.draw(without=(4,)), 3, 4), (0, 0, 0))

    def test_windows_hide_a_layer_inside_or_outside(self):
        s = self.s
        s.regs[0x23], s.regs[0x26], s.regs[0x27], s.regs[0x2E] = 2, 2, 4, 1
        self.assertEqual([self.at(s.draw(), x, 0) for x in (1, 2, 4, 5)], [RED, (0, 0, 0), (0, 0, 0), RED])
        s.regs[0x23] = 3
        self.assertEqual([self.at(s.draw(), x, 0) for x in (1, 2, 4, 5)], [(0, 0, 0), RED, RED, (0, 0, 0)])

    def test_colours_are_added_halved_and_taken_away(self):
        s = self.s
        s.fixed, s.regs[0x31] = [0, 0, 31], 0x01
        self.assertEqual([self.at(s.draw(), x, 0) for x in (0, 9)], [(255, 0, 255), (0, 0, 0)])
        s.regs[0x31] = 0x41
        self.assertEqual(self.at(s.draw(), 0, 0), (15 * 255 // 31, 0, 15 * 255 // 31))
        s.fixed, s.regs[0x31] = [10, 0, 0], 0x81
        self.assertEqual(self.at(s.draw(), 0, 0), (21 * 255 // 31, 0, 0))

    def test_mode_7(self):
        s = self.s
        s.regs[5], s.down[0] = 7, 0
        s.vram[2 * 3] = 5                                  # map: fourth tile of the first row
        for row in range(8):
            for x in range(8):
                s.vram[2 * (5 * 64 + 8 * row + x) + 1] = 3 if x == 0 else 0
        self.assertEqual([self.at(s.draw(), x, 1) for x in (24, 25)], [BLUE, (0, 0, 0)])
        s.turn[0] = 0x80                                   # half the step: twice as wide
        self.assertEqual([self.at(s.draw(), x, 1) for x in (47, 48, 49, 50)], [(0, 0, 0), BLUE, BLUE, (0, 0, 0)])

    def test_packed_lines_share_what_did_not_change(self):
        first = chip.pack(self.s.lines())
        self.s.fixed = [1, 0, 0]
        second = chip.pack(self.s.lines(), first)
        self.assertIs(second.regs, first.regs)
        self.assertIs(second.colours, first.colours)
        self.assertIsNot(second.fixed, first.fixed)


Frame = collections.namedtuple("Frame", "lines vram oam course sounds")
Show = collections.namedtuple("Show", "group number name how")


class Bench:
    """Stands in for a stage of FFSentinel: the light of the picture rises with every frame."""
    LONGEST = 0

    def __init__(self, frames=4, error=None):
        self.frames, self.error, self.opened = frames, error, []

    def shows(self):
        return [Show("Magic", 0, "ファイア", ()), Show("Magic", 54, "ラムウ", ()), Show("Magic", 85, "", ()), Show("Weapons", 3, "sword", ())]

    def open(self, *scene):
        self.opened.append(scene)

    def words(self, address):
        return f"step {address:X}"

    def play(self, show, by):
        s = Screen()
        for n in range(self.frames):
            s.regs[0] = n
            yield Frame(s.lines(), bytes(s.vram), bytes(s.oam), [(16, 0xD00000 + n)] if n == 1 else [], [7] if n == 2 else [])
        if self.error:
            raise RuntimeError(self.error)


def shows_of(bench, key="ff6-snes", names=None, borrower=None):
    name = lambda table: SimpleNamespace(name=lambda kind, n: table.get((kind, n), ""), rows=lambda _k: [None, None])
    grounds = [SimpleNamespace(key="background00", name="Plain"), SimpleNamespace(key="background04b", name="Cave, other colours")]
    cartridge = SimpleNamespace(key=key, rom=None, tables=name(names or {}), version="test", pictures=lambda _kind: grounds)
    with mock.patch("ffd.titles.ffsentinel.tool", lambda _module: SimpleNamespace(Ff6Stage=lambda _rom: bench, Ff4Stage=lambda _rom: bench)):
        return module.Shows(borrower or cartridge, cartridge)


class ReelTests(unittest.TestCase):
    def test_a_reel_keeps_frames_and_steps(self):
        bench = Bench()
        s = shows_of(bench)
        reel = s.play(s.groups["Magic"][0], formation=3).start().wait(20)
        self.assertEqual((reel.count, reel.done, reel.error, bench.opened, bench.LONGEST), (4, True, "", [(3, 0)], module.MOST))
        self.assertEqual(reel.steps, [(1, 16, "step D00001"), (2, None, "sound effect 7")])
        self.assertIs(reel.frames[0][1], reel.frames[3][1])                 # picture memory that did not change is kept once
        light = [np.asarray(reel.frame(i)).max() for i in range(4)]
        self.assertEqual(light, sorted(light))
        self.assertLess(light[0], light[3])

    def test_what_goes_wrong_is_told(self):
        s = shows_of(Bench(error="no battle"))
        self.assertEqual(s.play(s.groups["Magic"][0]).run().error, "no battle")
        with mock.patch.object(module, "MOST", 4):
            reel = s.play(s.groups["Magic"][0]).run()
        self.assertEqual((reel.endless, reel.error, reel.count), (True, "", 4))

    def test_a_stopped_reel_ends(self):
        s = shows_of(Bench())
        reel = s.play(s.groups["Magic"][0])
        reel.stop()
        self.assertEqual(reel.run().count, 0)

    def test_saving(self):
        s = shows_of(Bench(frames=9))
        reel = s.play(s.groups["Magic"][0]).run()
        with tempfile.TemporaryDirectory() as folder:
            for name in ("a.png", "a.gif"):
                path = Path(folder) / name
                n = reel.save(path)
                with Image.open(path) as image:
                    self.assertEqual((image.size, image.n_frames), ((256, 224), n))

    def test_names_of_grounds(self):
        self.assertEqual(shows_of(Bench()).grounds, {"00  Plain": 0, "04b  Cave, other colours": 0x24})

    def test_names(self):
        s = shows_of(Bench(), names={("magic", 0): "Fire", ("items", 3): "Sword"})
        self.assertEqual([e.label for e in s.groups["Magic"]], ["000  Fire", "054  ラムウ", "085"])
        self.assertEqual(s.groups["Weapons"][0].name, "Sword")

    def test_a_borrower_has_its_own_names_with_those_of_the_cartridge(self):
        own = {("magic", 0): "Fire", ("magic", 54): "Flood", ("espers", 0): "Ramuh", ("items", 3): "sword"}
        game = SimpleNamespace(key="ff6-gba", tables=SimpleNamespace(name=lambda kind, n: own.get((kind, n), "")))
        s = shows_of(Bench(), borrower=game)
        self.assertEqual([e.name for g in s.groups.values() for e in g], ["Fire [SNES: ファイア]", "Ramuh [SNES: ラムウ]", "", "sword"])


class PageTests(unittest.TestCase):
    def test_the_editions_with_the_page(self):
        having = {e.key for e in editions.EDITIONS if "effects" in e.capabilities and e.family in registry.WITH_SHOWS}
        self.assertEqual(having, {*module.STAGES, *module.LENDERS})
        self.assertEqual(set(registry.WITH_SHOWS), set(registry.BY_KEY["effects"].other) - {"ff5", *registry.WITH_STAGE, *registry.REMASTERS})

    def test_the_page(self):
        import tkinter as tk
        from ffd.gui_core import app as window
        with mock.patch.object(window, "load_config", dict), mock.patch.object(window, "save_config", lambda _c: None), mock.patch.object(window, "get_last_project", lambda: None):
            self.addCleanup(gc.collect)
            try:
                app = window.FFDApp()
            except tk.TclError as error:
                self.skipTest(str(error))
            try:
                app.withdraw()
                app.choose_edition(editions.BY_KEY["ff6-gba"])
                page = app.open_view(registry.BY_KEY["effects"].pages_for("ff6gba")[0].cls)
                self.assertIn("Load a Final Fantasy VI Advance file", page.note.cget("text"))
                game, cartridge = SimpleNamespace(key="ff6-gba"), SimpleNamespace(key="ff6-snes")
                with mock.patch.object(type(page), "_find", lambda _self, key: game if key == "ff6-gba" else None):
                    page.on_data_change()
                    self.assertIn("load the SNES cartridge as well", page.note.cget("text"))
                made = shows_of(Bench(frames=30), names={("magic", 0): "Fire"})
                with mock.patch.object(type(page), "_find", lambda _self, key: game if key == "ff6-gba" else cartridge), mock.patch("ffd.effects.show_tab.Shows", lambda _g, _c: made):
                    page.on_data_change()
                    self.assertEqual(page.number.cget("text"), "4 of 4")
                    page.query.set("fire")
                    page._fill()
                    self.assertEqual(page.number.cget("text"), "1 of 4")
                    page.goto("Magic", 0)
                    app.update()
                    page.reel.wait(20)
                    page._poll()
                    self.assertTrue(page.playing)
                    self.assertIn("Fire: 30 frames", page.note.cget("text"))
                    page._step(1)
                    self.assertFalse(page.playing)
                    page.index = 2
                    page._draw(True)
                    self.assertEqual((page.place.cget("text"), page.steps.selection()), ("frame 2 of 29", ("1",)))
                    page.steps.selection_set("0")
                    page._to_step()
                    self.assertEqual(page.index, 1)
                    with tempfile.TemporaryDirectory() as folder, mock.patch("ffd.effects.show_tab.filedialog.asksaveasfilename", return_value=str(Path(folder) / "f.png")) as ask:
                        page.save_picture()
                        self.assertEqual(ask.call_args.kwargs["initialfile"], "magic_000_fire_1.png")
                        with Image.open(Path(folder) / "f.png") as image:
                            self.assertEqual(image.size, (256, 224))
            finally:
                app.destroy()


def loaded(*keys):
    data = FFData()
    for key in keys:
        sources.add(data, ROMS[key])
    return data


@unittest.skipUnless(any(ROMS.values()), "set FF4_SNES_ROM, FF5_SNES_ROM or FF6_SNES_ROM")
class CartridgeTests(unittest.TestCase):
    #: a spell, a weapon, a command; some thing that is program alone
    CHOSEN = {"ff4-snes": (("Black Magic", 25), ("Weapons", 20), ("Summons", 88)), "ff5-snes": (("Black Magic", 36), ("Weapons", 20), ("Summons", 100)),
              "ff6-snes": (("Magic", 0), ("Weapons", 5), ("Espers", 65))}

    def find(self, key, data):
        from importlib import import_module
        return import_module(f"ffd.titles.{key[:3]}rom.data").game_of(data, key)

    def test_shows_play_and_change_the_picture(self):
        for key, chosen in self.CHOSEN.items():
            if not ROMS[key]:
                continue
            game = self.find(key, loaded(key))
            s = module.Shows(game, game)
            self.assertGreater(len(s.formations), 200)
            for group, number in chosen:
                with self.subTest(key, group=group, number=number):
                    entry = next(e for e in s.groups[group] if e.number == number)
                    self.assertTrue(entry.name)
                    reel = s.play(entry).run()
                    self.assertEqual((reel.error, reel.endless), ("", False))
                    self.assertGreater(reel.count, 20)
                    pictures = {reel.frame(i).tobytes() for i in range(0, reel.count, 8)}
                    self.assertGreater(len(pictures), 2)
                    self.assertTrue(any(who is None for _n, who, _w in reel.steps))              # a sound effect began

    def test_a_battle_begins_on_every_background(self):
        for key in module.STAGES:
            if ROMS[key]:
                game = self.find(key, loaded(key))
                s = module.Shows(game, game)
                seen = set()
                for ground in list(s.grounds.values())[1::5]:
                    s.stage.open(3, ground)
                    s.stage.m.frame()
                    seen.add(bytes(s.stage.m.vram) + bytes(s.stage.m.cgram))
                self.assertEqual(len(seen), len(list(s.grounds)[1::5]), key)

    @unittest.skipUnless(ROMS["ff6-snes"] and ROMS["ff6-gba"], "set FF6_SNES_ROM and FF6_GBA_ROM")
    def test_the_advance_borrows(self):
        data = loaded("ff6-snes", "ff6-gba")
        s = module.Shows(self.find("ff6-gba", data), self.find("ff6-snes", data))
        self.assertEqual([s.groups["Espers"][0].name, s.groups["Magic"][0].name], ["Ramuh [SNES: ラムウ]", "Fire [SNES: ファイア]"])


if __name__ == "__main__":
    unittest.main()
