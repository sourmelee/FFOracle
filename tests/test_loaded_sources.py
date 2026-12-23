"""Views read the files loaded in the project; no folder beside the repository is needed."""
import gc
import os
import tempfile
import unittest
from unittest import mock

from ffd.data.ffdata import FFData
from ffd.services import mobile as M


def project(**slots):
    data = FFData()
    for label, files in slots.items():
        slot = label.replace("_", " ")
        data.sp_slots[slot] = files
        data.sp_paths[slot] = f"/games/{label.replace('_', '')}.sp"
    return data


class MobileSourceTests(unittest.TestCase):
    def test_loaded_chapters_come_first_and_are_not_repeated_from_disk(self):
        data = project(Chapter_1={"a": b"1"}, Chapter_4={"a": b"4"})
        with mock.patch.object(M, "scratchpads", return_value=["/disk/Chapter1.sp", "/disk/Chapter5.sp"]):
            sources = M.mobile_sources(data)
        self.assertEqual(list(sources), ["Chapter 1 (loaded)", "Chapter 4 (loaded)", "Chapter5.sp"])
        self.assertEqual(sources["Chapter 4 (loaded)"]().get("a"), b"4")
        self.assertEqual(M.default_source(sources), "Chapter 1 (loaded)")

    def test_chapter_3_is_the_default_when_offered(self):
        self.assertEqual(M.default_source({"Chapter 1 (loaded)": 0, "Chapter 3 (loaded)": 0}), "Chapter 3 (loaded)")
        self.assertEqual(M.default_source({"Chapter1.sp": 0, "Chapter3.sp": 0}), "Chapter3.sp")
        self.assertIsNone(M.default_source({}))

    def test_no_source_gives_empty_assets(self):
        with mock.patch.object(M, "scratchpads", return_value=[]):
            self.assertEqual(M.mobile_sources(FFData()), {})
            self.assertEqual(M.mobile_sources(None), {})


class LoadedFileTests(unittest.TestCase):
    def test_only_empty_paths_are_written_from_the_project(self):
        from ffd.tools_view.analysis_tabs import write_loaded
        data = FFData()
        data.obb_files = {"boot_data.dat": b"boot", "bsc.dat": b"bsc"}
        with tempfile.TemporaryDirectory() as folder:
            out = write_loaded({"boot": "", "bsc": "/mine/bsc.dat", "form": ""}, data, folder)
            self.assertEqual(out["bsc"], "/mine/bsc.dat")
            self.assertEqual(out["form"], "")
            with open(out["boot"], "rb") as fh:
                self.assertEqual(fh.read(), b"boot")
            self.assertEqual(os.listdir(folder), ["boot_data.dat"])


class ViewTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        self.addCleanup(lambda: (self.__dict__.pop("root", None), gc.collect()))  # runs last: Tk freed later, on another test's worker thread, aborts Python
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        patcher = mock.patch.object(M, "scratchpads", return_value=[])
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_picker_follows_the_project_and_keeps_a_valid_choice(self):
        from ffd.gui_core.mobile_source import MobileSourceBox
        data = project(Chapter_1={"a": b"1"}, Chapter_3={"a": b"3"})
        box = MobileSourceBox(self.root, data)
        self.assertEqual(box.assets().get("a"), b"3")
        box.var.set("Chapter 1 (loaded)")
        box.refresh(data)
        self.assertEqual(box.assets().get("a"), b"1")
        data.sp_slots["Chapter 1"] = None
        box.refresh(data)
        self.assertEqual(box.assets().get("a"), b"3")
        box.refresh(FFData())
        self.assertIsNone(box.assets().get("a"))

    def test_data_browser_clears_rows_of_the_previous_source(self):
        from ffd.browser.tab import DataBrowserTab
        view = DataBrowserTab(self.root, FFData())
        view.tree.delete(*view.tree.get_children())        # a raw folder on this machine may fill it
        view.tree["columns"] = ("id",)
        view.tree.insert("", "end", iid="1", values=("1",))
        view.platform.set("Mobile")
        view.on_data_change()
        self.assertEqual(view.tree.get_children(), ())
        self.assertIn("load an .sp", view.note.cget("text"))

    def test_file_fields_stay_empty_when_the_project_has_the_file(self):
        from ffd.tools_view.analysis_tabs import FilesBar
        from ffd.tools_view.settings import Settings
        data = FFData()
        data.obb_files = {"bsc.dat": b"x"}
        settings = Settings()
        with mock.patch.object(settings, "derived", return_value="/default/file"):
            bar = FilesBar(self.root, ("bsc", "form"), settings, {"bsc": "/gone/bsc.dat"}, data=data)
        self.assertEqual(bar.values(), {"bsc": "", "form": "/default/file"})
        self.assertTrue(bar.available("bsc"))
        self.assertFalse(bar.available("form"))
        self.assertIn("loaded project", bar.hint.cget("text"))


if __name__ == "__main__":
    unittest.main()
