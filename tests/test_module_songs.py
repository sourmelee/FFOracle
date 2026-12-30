"""Songs of game modules: the players FFSentinel brings, on made-up tunes, and taking songs from a module built before."""
import json
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "ffd" / "titles" / "ffsentinel" / "tools"


class TestSongs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(TOOLS))
        cls.addClassCleanup(sys.path.remove, str(TOOLS))

    def test_a_made_up_tune_comes_round_without_a_click(self):
        import psx_songs
        said = []
        self.assertTrue(psx_songs.test(lambda *a: said.append(a)), said)

    def test_the_builders_offer_songs(self):
        import argparse
        import importlib.util
        spec = importlib.util.spec_from_file_location("ff7_module_builder", ROOT / "tools" / "ff7_module.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        p = argparse.ArgumentParser()
        builder.song_options(p)
        self.assertEqual(p.parse_args([]).songs, "maps")
        a = p.parse_args(["--songs", "none"])
        self.assertEqual(builder.add_songs(a), 0)

    def test_songs_are_taken_from_a_module_built_before(self):
        import module_songs
        import module_songs_play as play

        def module(folder, song):
            os.makedirs(folder / "tables")
            columns = {"map": "text"}
            rows = [{"map": "here"}, {"map": "there"}]
            if song:
                columns["song"] = "i16"
                rows[0]["song"], rows[1]["song"] = 7, -1
            (folder / "tables" / "maps.json").write_text(json.dumps({"table": "maps", "source": {}, "columns": columns, "rows": rows}), encoding="utf-8")
            (folder / "module.json").write_text(json.dumps({"id": "ff8", "sources": [{}], "tables": {"maps": "tables/maps.json"}}), encoding="utf-8")
            return play.Module(str(folder))

        with tempfile.TemporaryDirectory() as t:
            old, new = module(Path(t) / "old", True), module(Path(t) / "new", False)
            row = module_songs.keep(old.folder, "tune", 8000, 1, struct.pack("<800h", *range(800)), 100, 799, 1)
            old.table([7], {"from": "made up"})[7].update(row)
            old.keep()
            files, maps = play.taken(new, old.folder)
            self.assertEqual((files, maps), (1, 1))
            again = play.Module(new.folder)
            self.assertEqual([r["song"] for r in again.maps["rows"]], [7, -1])
            self.assertEqual((again.songs["rows"][0]["number"], again.songs["rows"][0]["loop_first"], again.songs["rows"][0]["loop_last"]), (7, 100, 799))
            self.assertTrue((Path(new.folder) / "music" / row["file"]).is_file())


if __name__ == "__main__":
    unittest.main()
