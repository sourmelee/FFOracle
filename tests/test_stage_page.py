"""The Effect Player of the disc games. The first tests use a made-up bench and need no file; the last ones run the battle programs of your own discs (``FF7_PSX_DISC``, ``FF8_PSX_DISC``, ``FF9_PSX_DISC``)."""
import gc
import json
import os
import tempfile
import threading
import time
import unittest
import wave
import zlib
from pathlib import Path
from unittest import mock

from PIL import Image

from ffd.data.ffdata import FFData
from ffd.effects import stage_page
from ffd.effects.shows import Entry
from ffd.files_io import sources

FF7, FF8, FF9 = (os.environ.get(f"FF{n}_PSX_DISC") for n in (7, 8, 9))


class MadeUp:
    """A bench whose show is five pictures of one colour each; number 9 cannot be shown, at number 8 nothing happens."""

    def __init__(self):
        self.asked, self.number = [], 0

    def ask(self, query):
        self.asked.append(query)
        self.number += 1
        return self.number

    def records(self):
        number = self.asked[-1]["number"]
        yield b"P", 7, 0, 2, 2, zlib.compress(bytes(12))                  # what is left of the show before
        yield b"E", 7, 0, 0, 0, b"{}"
        yield b"B", self.number, 0, 0, 0, b""
        if number == 9:
            yield b"X", 0, 0, 0, 0, b"Refused: no such order"
            return
        for i in range(1, 6):
            if i == 3 and number != 8:
                yield b"S", i, 8, 0, 0, b"Goblin loses 5 HP"
            yield b"P", i, 4 * (i - 1), 4, 2, zlib.compress(bytes((40 * i, 0, 0)) * 8)
        if self.asked[-1].get("sound"):
            yield b"W", 0, 0, 8000, 2, bytes(range(256)) * 32                                            # a quarter of a second
        yield b"E", 5, 0, 0, 0, b"{}"

    def close(self):
        pass


class Few(stage_page.StagedShows):
    THEIRS = "Theirs"
    EMPTY = {("Magic", 8): "She only waits."}
    members, battles, first_battle = ["Ann", "Ben", "Cy"], ["0  Goblin", "3  2 Goblin"], 3

    def __init__(self):
        self.game, self.bench, self.busy = None, MadeUp(), threading.Lock()

    def party(self, member):
        return [member, *[m for m in range(3) if m != member][:1]]

    def opponents(self, battle):
        return [4] if battle == 0 else [4, 5]

    def groups(self, battle):
        order = stage_page.Order
        return {"Magic": [Entry("Magic", 1, "Fire", order("magic", 1)), Entry("Magic", 2, "Cure", order("magic", 2, opponents=False)), Entry("Magic", 9, "Broken", order("magic", 9)), Entry("Magic", 8, "Defend", order("magic", 8))],
                "Limits": [Entry("Limits", 3, "Leap", order("limits", 3, by=2, several=True))],
                self.THEIRS: [Entry(self.THEIRS, 5, "Bite", order("enemies", 5, by=n)) for n in self.opponents(battle)]}


def page(case, cls, data):
    """A page of its own, or a skipped test where there is no screen."""
    import tkinter as tk
    try:
        root = tk.Tk()
    except tk.TclError:
        case.skipTest("no display")
    root.withdraw()
    case.addCleanup(gc.collect)
    case.addCleanup(root.destroy)
    app = type("App", (), {"data": data, "edition": None})()
    tab = cls(root, app)
    tab.pack()
    return root, tab


def until(root, done, seconds):
    end = time.time() + seconds
    while not done() and time.time() < end:
        root.update()
        time.sleep(.005)


class ReelTests(unittest.TestCase):
    def reel(self, number):
        shows = Few()
        return stage_page.StagedReel(shows, Entry("Magic", number, "x", None), {"number": number}).run()

    def test_pictures_steps_and_pace(self):
        reel = self.reel(1)
        self.assertEqual((reel.done, reel.error, reel.count), (True, "", 5))       # the pictures of the show before are passed over
        self.assertEqual(reel.frame(4).getpixel((0, 0)), (200, 0, 0))
        self.assertEqual(reel.steps, [(2, None, "Goblin loses 5 HP")])
        self.assertAlmostEqual(reel.rate, 59.94 / 4)

    def test_what_cannot_be_shown_says_so(self):
        reel = self.reel(9)
        self.assertEqual((reel.done, reel.error, reel.count), (True, "no such order", 0))

    def test_what_the_loaded_disc_lacks_is_not_asked_of_the_bench(self):
        shows = Few()
        shows.lacks = lambda query: "it is on another disc" if query["number"] == 2 else ""
        run = lambda number: stage_page.StagedReel(shows, Entry("Magic", number, "x", None), {"number": number}).run()
        reel = run(2)
        self.assertEqual((reel.done, reel.error, reel.count, shows.bench.asked), (True, "it is on another disc", 0, []))
        self.assertEqual((run(1).error, len(shows.bench.asked)), ("", 1))

    def test_saved_with_every_picture(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "show.png"
            self.assertEqual(self.reel(1).save(path), 5)
            with Image.open(path) as image:
                self.assertEqual((image.n_frames, image.size), (5, (4, 2)))
                self.assertEqual(round(image.info["duration"]), 67)


class PageTests(unittest.TestCase):
    def test_who_acts_and_at_whom(self):
        class Tab(stage_page.StagePage):
            def _find(self, edition):
                return type("Game", (), {"path": "made-up.chd"})

            def shows_of(self, game):
                return Few()
        root, tab = page(self, Tab, FFData())
        tab.on_data_change()
        self.assertEqual(tab._battle, 3)
        groups = tab._all_groups()

        def asked(entry, **choices):
            for name, value in choices.items():
                getattr(tab, name).set(value)
            tab._open(entry)
            until(root, lambda: tab.reel.done, 5)
            q = tab.shows.bench.asked[-1]
            return q["party"], q["user"], q["at"]
        fire, cure, *_rest = groups["Magic"]
        self.assertEqual(asked(fire), ([0, 1], 0, [4]))
        self.assertEqual(asked(cure), ([0, 1], 0, [0]))
        self.assertEqual(asked(fire, by="Ben", aim="all opponents"), ([1, 0], 0, [4, 5]))
        self.assertEqual(asked(groups["Limits"][0], aim="as usual"), ([2, 0], 0, [4, 5]))                   # its owner stands first, whoever is chosen
        self.assertEqual(asked(groups["Theirs"][1]), ([1, 0], 5, [0]))
        tab.formation.set("0  Goblin")
        tab._other_battle()
        self.assertEqual(len(tab._all_groups()["Theirs"]), 1)
        until(root, lambda: tab.reel.done, 5)                                                               # the entry on show goes on in the new battle
        self.assertIn("5 pictures, 0.3 s", tab._describe(True))


    def test_a_show_in_which_nothing_happens_says_why(self):
        class Tab(stage_page.StagePage):
            def _find(self, edition):
                return type("Game", (), {"path": "made-up.chd"})

            def shows_of(self, game):
                return Few()
        root, tab = page(self, Tab, FFData())
        tab.on_data_change()
        tab._open(next(e for e in tab._all_groups()["Magic"] if e.number == 8))
        until(root, lambda: tab.reel.done, 5)
        self.assertEqual(tab._describe(True), "Defend: the game has no show for this. She only waits.")

    def test_the_sound_begins_where_the_picture_stands(self):
        class Tab(stage_page.StagePage):
            def _find(self, edition):
                return type("Game", (), {"path": "made-up.chd"})

            def shows_of(self, game):
                return Few()

        class Out:
            words, playing = [], False

            def __init__(self):
                self.heard = []

            def play(self, pcm, rate, channels, seconds):
                self.playing = True
                self.heard.append((len(pcm), rate, channels, round(seconds, 2)))

            def stop(self):
                self.playing = False
            close = stop
        with mock.patch.object(stage_page, "SoundOut", Out):
            root, tab = page(self, Tab, FFData())
        tab.on_data_change()
        tab._open(tab._all_groups()["Magic"][0])
        until(root, lambda: tab.out.heard, 5)
        self.assertEqual(tab.out.heard[0][:3], (8192, 8000, 2))
        until(root, lambda: len(tab.out.heard) > 1, 5)                                                       # the show begins anew, and so does its sound
        self.assertEqual(tab.out.heard[1][3], 0)
        tab._pause()
        self.assertFalse(tab.out.playing)
        tab.index = 3
        tab.again.set(False)
        tab._run()
        self.assertEqual(tab.out.heard[-1][3], round(3 / tab.reel.rate, 2))
        tab.speed.set("50 %")                                                                                # slower: without sound
        tab._set_clock()
        self.assertFalse(tab.out.playing)
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(stage_page.filedialog, "asksaveasfilename", return_value=str(Path(folder) / "a.wav")):
            tab.save_sound()
            with wave.open(str(Path(folder) / "a.wav")) as sound:
                self.assertEqual((sound.getnchannels(), sound.getframerate(), sound.getnframes()), (2, 8000, 2048))
        asked = len(tab.shows.bench.asked)
        tab.sound_box.invoke()                                                                               # off: nothing is made again
        self.assertEqual((len(tab.shows.bench.asked), tab.out.playing), (asked, False))
        tab._open(tab._all_groups()["Magic"][1])
        until(root, lambda: tab.reel.done, 5)
        self.assertNotIn("sound", tab.shows.bench.asked[-1])
        tab.sound_box.invoke()                                                                               # on again: this show was made without
        until(root, lambda: tab.reel.done, 5)
        self.assertEqual((tab.shows.bench.asked[-1]["sound"], tab.shows.bench.asked[-1]["number"]), (True, 2))

    def test_music_is_an_option_and_needs_the_sound(self):
        class Tab(stage_page.StagePage):
            def _find(self, edition):
                return type("Game", (), {"path": "made-up.chd"})

            def shows_of(self, game):
                return Few()
        with mock.patch.object(stage_page, "SoundOut", mock.MagicMock):
            root, tab = page(self, Tab, FFData())
        tab.on_data_change()
        asked = tab.shows.bench.asked
        tab._open(tab._all_groups()["Magic"][0])
        until(root, lambda: tab.reel.done, 5)
        self.assertEqual((asked[-1]["sound"], "music" in asked[-1]), (True, False))                          # off by itself
        tab.sound_box.invoke()
        tab.music_box.invoke()                                                                               # music alone would be silence: the sound comes with it
        until(root, lambda: tab.reel.done, 5)
        self.assertEqual((tab.sound.get(), asked[-1]["sound"], asked[-1]["music"]), (True, True, True))
        many = len(asked)
        tab.sound_box.invoke()
        tab.music_box.invoke()                                                                               # neither: nothing is made
        self.assertEqual(len(asked), many)
        tab.sound_box.invoke()                                                                               # the show that is there has the music in its sound
        until(root, lambda: tab.reel.done, 5)
        self.assertEqual((len(asked), "music" in asked[-1]), (many + 1, False))

    def test_names_and_numbers_are_asked_for_where_the_bench_leaves_them_out(self):
        class Bare(Few):
            WINDOWS = True

        class Tab(stage_page.StagePage):
            kind = Bare

            def _find(self, edition):
                return type("Game", (), {"path": "made-up.chd"})

            def shows_of(self, game):
                return self.kind()
        root, tab = page(self, Tab, FFData())
        tab.on_data_change()
        self.assertEqual(tab.windows_box.winfo_manager(), "pack")
        tab._open(tab._all_groups()["Magic"][0])
        until(root, lambda: tab.reel.done, 5)
        self.assertNotIn("windows", tab.shows.bench.asked[-1])                                               # off by itself
        self.assertIn("camera and light, painted", tab._describe(True))
        tab.windows_box.invoke()                                                                             # the entry on show is asked for again
        until(root, lambda: tab.reel.done, 5)
        self.assertEqual([q.get("windows") for q in tab.shows.bench.asked], [None, True])
        self.assertIn("light and numbers, painted", tab._describe(True))
        tab.kind = Few                                                                                       # a game whose program paints them anyway has no box
        tab._loaded = None, None
        tab.on_data_change()
        self.assertEqual(tab.windows_box.winfo_manager(), "")


class RetailTests(unittest.TestCase):
    @unittest.skipUnless(FF8, "set FF8_PSX_DISC to a disc of Final Fantasy VIII (.chd, USA)")
    def test_a_battle_that_has_begun_is_kept_and_goes_on_the_same(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, FFORACLE_GUI_CACHE=folder):
            seen, sounds = [], []
            for windows, music in ((False, False), (False, True), (True, False)):
                bench = stage_page.Bench("ff8_stage", [FF8])
                try:
                    bench.ask({"battle": 15, "party": [0, 1, 2], "kind": "attack", "number": 1, "user": 0, "at": [3], "limit": 40, "windows": windows, "sound": True, "music": music})
                    pictures = []
                    for kind, n, _clock, _w, _h, data in bench.records():
                        self.assertNotEqual(kind, b"X", data)
                        if kind == b"P":
                            pictures.append(zlib.decompress(data))
                        elif kind == b"W":
                            sounds.append(data)
                        elif kind == b"E":
                            break
                    seen.append(pictures)
                finally:
                    bench.close()
                self.assertEqual(len(list((Path(folder) / "stages").iterdir())), 1)
            self.assertEqual((len(seen[0]), seen[0] == seen[1]), (40, True))
            self.assertEqual((sounds[0] == sounds[2], len(sounds[0]) > 100000, max(sounds[0]) > 0), (True, True, True))
            loud = [sum(abs(x) for x in memoryview(b[:100000]).cast("h")) for b in sounds]
            self.assertGreater(loud[1], 2 * loud[0])                                                             # the battle's song begins with the show
            below = 3 * 320 * 170                                                                                # names and HP stand below line 170
            self.assertTrue(all(a[below:] != b[below:] for a, b in zip(seen[0], seen[2])))

    @unittest.skipUnless(FF9, "set FF9_PSX_DISC to the first disc of Final Fantasy IX (.chd, USA)")
    def test_final_fantasy_ix(self):
        from ffd.titles.ff9psx.shows_tab import ShowTab
        data = FFData()
        sources.add_all(data, [FF9])
        root, tab = page(self, ShowTab, data)
        tab.on_data_change()
        self.addCleanup(tab.shows.close)
        groups = tab._all_groups()
        self.assertEqual({k: len(v) for k, v in groups.items()},
                         {"Black magic": 24, "White magic": 24, "Eidolons": 12, "Blue magic": 24, "Skill": 8, "Dyne": 8, "Dragon": 8, "Flair": 8, "Elan": 8, "Sword Art": 12, "Sword Magic": 13,
                          "Seiken": 4, "Commands": 8, "Items": 31, "Throw": 88, "Attack": 1, "Opponents' attacks": 4})
        magic = {e.number: e for e in groups["Black magic"]}
        self.assertEqual(magic[25].name, "Fire (Vivi)")
        aim = {e.name: (e.show.opponents, e.show.several) for k in ("White magic", "Black magic", "Eidolons") for e in groups[k]}
        self.assertEqual([aim[n] for n in ("Cure (Garnet)", "Fire (Vivi)", "Meteor (Vivi)", "Shiva (Garnet)")], [(False, False), (True, False), (True, True), (True, True)])
        tab._open(groups["Attack"][0])
        until(root, lambda: tab.reel.done, 110)
        self.assertEqual((tab.reel.error, tab.reel.count), ("", 54))
        self.assertTrue(any("Goblin (4) loses" in words for _n, _who, words in tab.reel.steps))
        self.assertEqual(tab.reel.query["party"], [0, 1, 2, 3])
        for group, number in (("Items", 236), ("Throw", 1)):                                                  # only what is in the bag is used
            tab._open(next(e for e in groups[group] if e.number == number))
            until(root, lambda: tab.reel.done, 110)
            self.assertGreater(tab.reel.count, 60)
            self.assertTrue(any(words.startswith("reads") for _n, _who, words in tab.reel.steps))

    @unittest.skipUnless(FF8, "set FF8_PSX_DISC to a disc of Final Fantasy VIII (.chd, USA)")
    def test_final_fantasy_viii(self):
        from ffd.titles.ff8psx.shows_tab import ShowTab
        data = FFData()
        sources.add_all(data, [FF8])
        root, tab = page(self, ShowTab, data)
        tab.on_data_change()
        self.addCleanup(tab.shows.close)
        groups = tab._all_groups()
        self.assertEqual({k: len(v) for k, v in groups.items() if k != "Opponents' attacks"}, {"Magic": 56, "Guardian Forces": 16, "Blue magic": 16, "Items": 32, "Commands": 12, "Limits": 37, "Attack": 1})
        limit = {e.name: (e.show.by, e.show.opponents, e.show.several) for e in groups["Limits"]}
        self.assertEqual([limit[n] for n in ("Renzokuken, Lion Heart (Squall)", "Burning Rave (Zell)", "Invincible Moon (Rinoa)", "Desperado (Laguna)")], [(0, True, False), (1, True, True), (4, False, True), (8, True, True)])
        self.assertEqual(groups["Guardian Forces"][0].name, "Quezacotl: Thunder Storm")
        aim = {e.name: (e.show.opponents, e.show.several) for e in groups["Magic"]}
        self.assertEqual([aim[n] for n in ("Fire", "Cure", "Tornado", "Full-cure")], [(True, False), (False, False), (True, True), (False, True)])
        tab._open(groups["Attack"][0])
        until(root, lambda: tab.reel.done, 110)
        self.assertEqual((tab.reel.error, tab.reel.count), ("", 59))
        self.assertTrue(any("G-Soldier (3) loses" in words for _n, _who, words in tab.reel.steps))
        card = next(e for e in groups["Commands"] if e.number == 29)
        tab._open(card)                                                                                     # a soldier has no card
        until(root, lambda: tab.reel.done, 110)
        self.assertIn("choose another battle, such as 40", tab._describe(True))

    @unittest.skipUnless(FF7, "set FF7_PSX_DISC to the first disc of Final Fantasy VII (.chd, USA)")
    def test_an_attack_and_a_spell_by_the_program_of_the_disc(self):
        from ffd.titles.ff7psx.shows_tab import ShowTab
        data = FFData()
        sources.add_all(data, [FF7])
        root, tab = page(self, ShowTab, data)
        tab.on_data_change()
        self.addCleanup(tab.shows.close)
        groups = tab._all_groups()
        self.assertEqual({k: len(v) for k, v in groups.items()}, {"Magic": 54, "Summons": 16, "Enemy skills": 24, "Limits": 61, "Items": 105, "Commands": 13, "Attack": 1, "Opponents' attacks": 4})
        tab._open(groups["Attack"][0])
        until(root, lambda: tab.reel.done, 110)
        reel = tab.reel
        self.assertEqual((reel.error, reel.count), ("", 33))
        self.assertTrue(any("loses" in words for _n, _who, words in reel.steps))
        self.assertAlmostEqual(reel.rate, 59.94 / 4, 1)
        self.assertGreater(len(set(reel.frame(20).getdata())), 200)
        self.assertEqual(json.loads(json.dumps(reel.query))["at"], [4])


if __name__ == "__main__":
    unittest.main()
