"""The Sources page: every edition has its fields, and a file finds its own."""
import gc
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from ffd.data.ffdata import FFData
from ffd.files_io import sources
from ffd.gui_core import editions


def cartridge(folder, name="game.sfc", title=b"FINAL FANTASY 6", size=0x300000, region=0):
    """A file with only the header of a cartridge."""
    body = bytearray(size)
    body[0xFFC0:0xFFC0 + len(title)] = title
    body[0xFFD9] = region
    path = Path(folder, name)
    path.write_bytes(body)
    return path


class FieldTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)

    def file(self, name, body=b""):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        return path

    def test_every_edition_has_a_card(self):
        self.assertEqual([c.edition for c in sources.CARDS], [e.key for e in editions.EDITIONS])
        self.assertEqual(len(sources.BY_KEY), len(sources.FIELDS) - 19)               # Final Fantasy for PSP, 3DS and Android lend to each other in four more fields, Final Fantasy II for PSP and Android in two; the PSP disc of FF4 fills three cards, that of FF3 two, that of Origins six, the American version of I three, that of II and Dawn of Souls (with its patch) two each
        for card in sources.CARDS:
            for field in card.fields:
                self.assertTrue(field.what.endswith("."), field)

    def test_recognise(self):
        found = lambda path: (lambda f: (f.kind, f.key))(sources.recognise(path))
        self.assertEqual(found(self.file("Chapter3.sp")), ("sp", "Chapter 3"))
        self.assertEqual(found(self.file("ChapterOnline.sp")), ("sp", "Prologue"))
        self.assertEqual(found(self.file("A.JAR")), ("archive", "jar"))
        self.assertEqual(found(self.file("a.apk")), ("archive", "apk"))
        self.assertEqual(found(self.file("raw/boot_data.dat").parent), ("archive", "obb"))
        self.assertEqual(found(self.file("app/AndroidManifest.xml").parent), ("archive", "apk"))
        self.assertEqual(found(self.file("jar/META-INF/MANIFEST.MF").parent.parent), ("archive", "jar"))
        for name in ("boot_data_ad.dat", "capk2.dat", "mpkh2.dat", "boot_data.dat"):
            self.file("five/" + name)
        self.assertEqual(found(self.folder / "five"), ("title", "ff5-android"))
        self.assertEqual(found(cartridge(self.folder)), ("title", "ff6-snes"))

    def test_refused_with_a_reason(self):
        for path, reason in ((self.file("mine.sp"), "which chapter"), (self.file("notes.txt"), "kind of file"),
                             (self.file("other.sfc", bytes(0x8000)), "does not|not a game"),
                             (self.file("other.obb", bytes(64)), "not a game"),
                             (self.file("empty/notes.txt").parent, "does not look like"),
                             (self.folder / "gone.sfc", "not there")):
            with self.assertRaisesRegex(ValueError, reason, msg=path.name):
                sources.recognise(path)

    def test_app_of_another_game(self):
        name = "com.square_enix.android_googleplay."
        self.assertEqual(sources.recognise(self.file("ours.apk")).key, "apk")
        for package, encoding, known in (("ffl_gp", "utf-16-le", True), ("FFV_GP", "utf-16-le", False),
                                         ("FFV_GP", "ascii", False)):
            path = self.folder / f"{package}-{encoding}.apk"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("AndroidManifest.xml", (name + package).encode(encoding))
            if known:
                self.assertEqual(sources.recognise(path).key, "apk")
            else:
                with self.assertRaisesRegex(ValueError, "another game"):
                    sources.add(FFData(), path, sources.BY_KEY["archive", "apk"])

    def test_add_state_remove(self):
        data, path = FFData(), cartridge(self.folder, region=1)
        done, failed = sources.add_all(data, [self.file("notes.txt"), path])
        self.assertEqual([f.key for f in done], ["ff6-snes"])
        self.assertEqual([Path(p).name for p, _reason in failed], ["notes.txt"])
        field = done[0]
        self.assertEqual(sources.state(data, field), (str(path), "USA"))
        self.assertEqual((sources.loaded(data, "ff6-snes"), sources.loaded(data, "ff5-snes")), (1, 0))
        self.assertIn(str(path), sources.details(data, "ff6-snes"))
        sources.remove(data, field)
        self.assertIsNone(sources.state(data, field))

    def test_file_in_the_wrong_field_goes_to_its_own(self):
        data = FFData()
        for chosen in (("title", "ff5-snes"), ("archive", "obb")):
            field = sources.add(data, cartridge(self.folder), sources.BY_KEY[chosen])
            self.assertEqual(field.key, "ff6-snes")
        self.assertIsNone(data.obb_files)

    def test_part_of_the_game_data_in_a_folder(self):
        """A folder with some extracted files works in its own field, as before."""
        data, folder = FFData(), self.file("part/mc0.png").parent
        self.assertEqual(sources.add(data, folder, sources.BY_KEY["archive", "obb"]).key, "obb")
        with self.assertRaises(ValueError):
            sources.add(data, folder)


class PageTests(unittest.TestCase):
    def test_page(self):
        import tkinter as tk
        from ffd.files_io.files_tab import FilesTab
        from ffd.gui_core import app as module
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(module, "load_config", dict), \
                mock.patch.object(module, "save_config", lambda _c: None), \
                mock.patch.object(module, "get_last_project", lambda: None):
            self.addCleanup(gc.collect)  # runs last: Tk freed later, on another test's worker thread, aborts Python
            try:
                app = module.FFDApp()
            except tk.TclError as exc:
                self.skipTest(str(exc))
            errors = []
            app.report_callback_exception = lambda *e: errors.append(e[1])
            try:
                app.withdraw()
                page = app.open_view(FilesTab)
                for edition in editions.EDITIONS:          # the window's game picker leads the page
                    app.choose_edition(edition)
                    app.update()
                    self.assertEqual(page.game, edition.game)
                    self.assertIn(edition.key, {sources.EDITION_OF[row.field] for row in page._rows})
                done, failed = page.add([cartridge(folder), Path(folder, "none.sfc")])
                app.update()
                self.assertEqual((len(done), len(failed)), (1, 1))
                self.assertEqual((page.game, app.edition.key), (editions.FF6, "ff6-snes"))
                self.assertIn("Final Fantasy VI 1", app.status_var.get())
                row = next(r for r in page._rows if r.field.key == "ff6-snes")
                self.assertIn("game.sfc", row.note.cget("text"))
                self.assertTrue(row.remove.winfo_manager())
                page.games.selection_set("0")              # the page leads the window's game picker
                app.update()
                self.assertEqual(app.edition.game, editions.FFD)
                page._resized(300)
                page._resized(900)
                page._toggle_more()
                with mock.patch("ffd.files_io.files_tab.messagebox.askyesno", return_value=True):
                    page.remove_all()
                app.update()
                self.assertFalse(app.data.has_anything())
                self.assertEqual(app.status_var.get(), "Loaded files: none")
                self.assertEqual(errors, [])
            finally:
                app.destroy()
                del app
                gc.collect()


if __name__ == "__main__":
    unittest.main()
