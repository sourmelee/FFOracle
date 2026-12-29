"""The window shell: registry, editions, themes and the page host."""
import gc
import unittest
from unittest import mock

from ffd.data.ffdata import FFData
from ffd.gui_core import editions, registry

ANDROID, MOBILE = editions.BY_KEY["ffd-android"], editions.BY_KEY["ffl-mobile"]


class RegistryTests(unittest.TestCase):
    def test_accepted_sidebar(self):
        plain = [v.label for v in registry.VIEWS if not v.advanced]
        self.assertEqual(plain, ["Sources", "Export", "Saves", "Save Editor", "Maps", "Script Tools", "Gallery",
                                 "Animation", "Effect Player", "Data Browser", "Compare", "Battle Sandbox",
                                 "Card Table", "Text", "Music", "Ports"])
        self.assertEqual(len(registry.VIEWS) - len(plain), 7)

    def test_every_page_class_exists_once_and_is_found(self):
        classes = registry.page_classes()
        self.assertEqual(len(classes), len(set(classes)))
        for cls in classes:
            view, page, family = registry.find(cls)
            self.assertIs(view.pages_for(family or "ffd")[page].cls, cls)

    def test_needs_are_known_and_every_view_is_reachable(self):
        offered = frozenset().union(*(e.capabilities for e in editions.EDITIONS))
        for view in registry.VIEWS:
            self.assertLessEqual(view.needs, offered, view.key)

    def test_visibility_follows_edition_and_advanced(self):
        keys = lambda edition, advanced: {v.key for v in registry.visible(edition, advanced)}
        self.assertIn("effects", keys(ANDROID, False))
        self.assertNotIn("effects", keys(MOBILE, False))
        self.assertNotIn("tools", keys(ANDROID, False))
        self.assertIn("tools", keys(MOBILE, True))


class EditionTests(unittest.TestCase):
    def test_preferred_edition_wins_only_with_data(self):
        data = FFData()
        self.assertIs(editions.best_edition(data, MOBILE), MOBILE)
        data.sp_slots["Chapter 1"] = {"a": b""}
        self.assertIs(editions.best_edition(data, ANDROID), MOBILE)
        data.obb_files = {"boot_data.dat": b""}
        self.assertIs(editions.best_edition(data, ANDROID), ANDROID)
        self.assertIs(editions.best_edition(data, MOBILE), MOBILE)


class WindowTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        from ffd import theme
        from ffd.gui_core import app as module
        self.config, self.theme = {}, theme
        for name, fake in (("load_config", lambda: dict(self.config)), ("save_config", self.config.update),
                           ("get_last_project", lambda: None)):
            patcher = mock.patch.object(module, name, fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        try:
            self.app = module.FFDApp()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.app.withdraw()
        self.addCleanup(setattr, theme, "_name", "light")
        self.addCleanup(self.close)
        self.app.update()

    def close(self):
        """Free Tk here: collected on another test's worker thread it would abort Python."""
        self.app.destroy()
        del self.app
        gc.collect()

    def entries(self):
        nav = self.app.nav
        return [nav.item(i, "text") for g in nav.get_children() for i in nav.get_children(g)]

    def test_pages_are_built_when_opened_and_told_when_hidden(self):
        from ffd.music.tab import MusicTab
        from ffd.effects.tab import EffectPlayerTab
        self.assertEqual(len(self.app.tabs), 1)
        music = self.app.open_view(MusicTab)
        self.app.update()
        self.assertIsInstance(music, MusicTab)
        self.assertTrue(music._active)
        effects = self.app.open_view(EffectPlayerTab)
        self.app.update()
        self.assertFalse(music._active)
        self.assertTrue(effects._active)
        self.app.show("sources")
        self.assertFalse(effects._active)
        self.assertIs(self.app.open_view(MusicTab), music)

    def test_edition_changes_sidebar_and_views(self):
        from ffd.music.tab import MusicTab
        music = self.app.open_view(MusicTab)
        self.assertEqual(music.src_var.get(), "Android")
        self.app.show("effects")
        self.app.choose_edition(MOBILE)
        self.assertEqual(music.src_var.get(), "Mobile")
        self.assertNotIn("Effect Player", self.entries())
        self.assertEqual(self.app._current, "sources")
        self.assertEqual(self.config["window"]["edition"], "ffl-mobile")

    def test_a_page_that_games_share_follows_the_game(self):
        """Compare stands in the sidebar of most games, not of all: it kept the game it was first opened with."""
        from ffd.comparison.page import CompareTab
        page = self.app.open_view(CompareTab)
        for key in ("ff1-wsc", "ff2-nes", "ff6-snes"):
            self.app.choose_edition(editions.BY_KEY[key])
            self.assertEqual((self.app._current, page.edition.key), ("compare", key))
            self.assertIs(self.app.open_view(CompareTab), page)
            self.assertEqual(self.app.edition.key, key)

    def test_loading_files_selects_an_edition_with_data(self):
        self.app.data.sp_slots["Chapter 1"] = {"a": b""}
        self.app.data._notify()
        self.assertIs(self.app.edition, MOBILE)
        self.assertNotIn("edition", self.config.get("window", {}))

    def test_jump_to_an_advanced_view_reveals_it(self):
        from ffd.tools_view.tab import ToolRunnerTab
        self.assertNotIn("Tool Runner", self.entries())
        self.assertIsInstance(self.app.open_view(ToolRunnerTab), ToolRunnerTab)
        self.assertIn("Tool Runner", self.entries())
        self.assertEqual(self.app.nav.selection(), ("v:tools",))

    def test_theme_recolours_existing_and_later_widgets(self):
        from ffd.gui_stub import tk, ttk
        label = ttk.Label(self.app, text="x", foreground="#a00")
        text = tk.Text(self.app)
        text.tag_configure("bad", foreground="#a00")
        art = tk.Canvas(self.app, background="#222")
        self.app._toggle_theme()
        self.assertEqual(self.config["window"]["theme"], "dark")
        self.assertNotEqual(str(label.cget("foreground")), "#a00")
        self.assertEqual(text.cget("background"), self.theme.DARK["field"])
        self.assertNotEqual(text.tag_cget("bad", "foreground"), "#a00")
        self.assertEqual(art.cget("background"), "#222")
        label.configure(foreground="#080")
        self.assertNotEqual(str(label.cget("foreground")), "#080")
        self.assertEqual(tk.Listbox(self.app).cget("background"), self.theme.DARK["field"])
        self.app._toggle_theme()
        self.assertEqual(str(label.cget("foreground")), "#080")
        self.assertEqual(text.tag_cget("bad", "foreground"), "#a00")
        self.assertEqual(text.cget("background"), self.theme.LIGHT["field"])

    def test_a_view_that_fails_is_reported_in_place(self):
        class Broken:
            label, target = "Broken", "nowhere:Tab"
            cls = property(lambda _self: 1 / 0)
        with mock.patch("traceback.print_exc"), mock.patch("sys.stderr"):
            frame = self.app.view_host
            self.assertIsNone(self.app._build_page(frame, Broken()))
        self.assertIn("ZeroDivisionError", frame.winfo_children()[-1].cget("text"))


if __name__ == "__main__":
    unittest.main()
