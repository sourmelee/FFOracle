"""Patches laid over cartridge files: the three forms, their checks, and where the Sources page puts them."""
from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ffd.titles import patches  # noqa: E402


def number(value: int) -> bytes:
    """A number of varying length, as BPS and UPS write it."""
    out = bytearray()
    while True:
        x = value & 0x7F
        value >>= 7
        if value == 0:
            out.append(0x80 | x)
            return bytes(out)
        out.append(x)
        value -= 1


def closed(body: bytes, source: bytes, target: bytes) -> bytes:
    body += zlib.crc32(source).to_bytes(4, "little") + zlib.crc32(target).to_bytes(4, "little")
    return body + zlib.crc32(body).to_bytes(4, "little")


def ups(source: bytes, target: bytes) -> bytes:
    body, at, last = bytearray(b"UPS1" + number(len(source)) + number(len(target))), 0, 0
    size = max(len(source), len(target))
    get = lambda data, i: data[i] if i < len(data) else 0
    while at < size:
        if get(source, at) == get(target, at):
            at += 1
            continue
        body += number(at - last)
        while at < size and get(source, at) != get(target, at):
            body.append(get(source, at) ^ get(target, at))
            at += 1
        body.append(0)
        at += 1
        last = at
    return closed(bytes(body), source, target)


def bps(source: bytes, target: bytes, actions) -> bytes:
    """``actions``: (0, length) the same bytes; (1, bytes) new bytes; (2, step, length) from the file; (3, step, length) from the result."""
    body = bytearray(b"BPS1" + number(len(source)) + number(len(target)) + number(0))
    for action in actions:
        kind = action[0]
        if kind == 0:
            body += number((action[1] - 1) << 2)
        elif kind == 1:
            body += number((len(action[1]) - 1) << 2 | 1) + action[1]
        else:
            body += number((action[2] - 1) << 2 | kind) + number(abs(action[1]) << 1 | (action[1] < 0))
    return closed(bytes(body), source, target)


SOURCE = bytes(range(256)) * 4


class Forms(unittest.TestCase):
    def test_numbers_of_varying_length(self):
        for value in (0, 1, 127, 128, 255, 16383, 16384, 0x80000, 0x7FFFFF):
            self.assertEqual(patches._number(number(value), 0), (value, len(number(value))))

    def test_ips_writes_repeats_and_grows(self):
        blob = b"PATCH" + b"\x00\x00\x10\x00\x03abc" + b"\x00\x00\x20\x00\x00\x00\x05Z" + b"\x00\x04\x02\x00\x02!!" + b"EOF"
        out = patches.apply(SOURCE, blob)
        self.assertEqual(out[0x10:0x13], b"abc")
        self.assertEqual(out[0x20:0x25], b"ZZZZZ")
        self.assertEqual((len(out), out[0x400:0x402], out[0x402:]), (0x404, bytes(2), b"!!"))
        self.assertEqual(out[:0x10] + out[0x13:0x20] + out[0x25:0x400], SOURCE[:0x10] + SOURCE[0x13:0x20] + SOURCE[0x25:])
        self.assertEqual(patches.kind(blob), "IPS")

    def test_ips_may_cut_the_result(self):
        self.assertEqual(len(patches.apply(SOURCE, b"PATCH" + b"EOF" + b"\x00\x01\x00")), 0x100)

    def test_ips_without_its_mark_is_refused(self):
        with self.assertRaises(patches.PatchError):
            patches.apply(SOURCE, b"PATCH\x00\x00\x10\x00\x03abc")

    def test_ups_changes_and_grows(self):
        target = bytearray(SOURCE + b"more")
        target[5:9] = b"WXYZ"
        target[700] ^= 0xFF
        self.assertEqual(patches.apply(SOURCE, ups(SOURCE, bytes(target))), bytes(target))

    def test_bps_reads_and_copies(self):
        target = SOURCE[:16] + b"new!" + b"new!new!new" + SOURCE[512:520] + SOURCE[31:40]
        actions = [(0, 16), (1, b"new!"), (3, 16, 11), (2, 512, 8), (2, -489, 9)]     # the third copies from what it is writing
        blob = bps(SOURCE, target, actions)
        self.assertEqual(patches.apply(SOURCE, blob), target)
        self.assertIn("made for a file with check sum", patches.describe(blob))

    def test_a_patch_for_another_file_says_so(self):
        target = SOURCE[:-1] + b"!"
        for blob in (ups(SOURCE, target), bps(SOURCE, target, [(0, len(SOURCE) - 1), (1, b"!")])):
            with self.assertRaises(patches.PatchError) as raised:
                patches.apply(SOURCE[::-1], blob)
            self.assertIn("made for another file", str(raised.exception))

    def test_a_damaged_patch_is_refused(self):
        blob = bytearray(ups(SOURCE, SOURCE[:-1] + b"!"))
        blob[8] ^= 1
        with self.assertRaises(patches.PatchError):
            patches.apply(SOURCE, bytes(blob))

    def test_the_bytes_of_a_copier_are_kept(self):
        copier, cartridge = b"\xAA" * 0x200, bytes(0x8000)
        target = b"hack" + cartridge[4:]
        out = patches.apply(copier + cartridge, ups(cartridge, target))
        self.assertEqual(out, copier + target)

    def test_a_zip_gives_its_one_patch(self):
        blob = b"PATCH" + b"\x00\x00\x00\x00\x01!" + b"EOF"
        with tempfile.TemporaryDirectory() as folder:
            one, two = Path(folder) / "one.zip", Path(folder) / "two.zip"
            with zipfile.ZipFile(one, "w") as z:
                z.writestr("readme.txt", "words")
                z.writestr("folder/Hack.IPS", blob)
            with zipfile.ZipFile(two, "w") as z:
                z.writestr("a.ips", blob)
                z.writestr("b.bps", blob)
            self.assertTrue(patches.is_patch(one))
            self.assertEqual(patches.read(one), ("Hack.IPS", blob))
            with self.assertRaises(patches.PatchError):
                patches.read(two)
            (Path(folder) / "notes.ips").write_bytes(b"not one")
            self.assertFalse(patches.is_patch(Path(folder) / "notes.ips"))


class Fields(unittest.TestCase):
    def test_cartridges_and_the_floppy_disk_take_a_patch_and_nothing_else_does(self):
        from ffd import titles
        from ffd.files_io import sources
        for card in sources.CARDS:
            kinds = [f.kind for f in card.fields]
            cartridge = any(f.kind == "title" and f.label in ("Cartridge", "Game disk") and f.key == titles.SAME_FILE.get(card.edition, card.edition) for f in card.fields)
            self.assertEqual("patch" in kinds, cartridge, card.edition)
        for field in sources.FIELDS:
            if field.kind == "patch":
                self.assertTrue(field.optional)
                self.assertIn(("title", field.key), sources.BY_KEY)

    def test_a_patch_alone_asks_for_its_cartridge(self):
        from ffd.data.ffdata import FFData
        from ffd.files_io import sources
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "hack.ips"
            path.write_bytes(b"PATCH" + b"EOF")
            with self.assertRaises(ValueError) as raised:
                sources.recognise(path)
            self.assertIn("Patch field", str(raised.exception))
            with self.assertRaises(ValueError) as raised:
                sources.add(FFData(), path)
            self.assertIn("Load the cartridge", str(raised.exception))
            with self.assertRaises(ValueError):
                FFData().set_patch("ff4-snes", path)


if __name__ == "__main__":
    unittest.main()
