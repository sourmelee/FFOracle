"""Playing a sound: what is written for the player, from where it begins, and that nothing is left behind."""
import sys
import tempfile
import time
import unittest
import wave
from pathlib import Path

from ffd.services import sound_out


@unittest.skipIf(sys.platform == "win32", "Windows plays without another program")
class SoundOutTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.copy = Path(self.folder.name) / "heard.wav"
        self.out = sound_out.SoundOut()
        self.addCleanup(self.out.close)
        self.out.words = [sys.executable, "-c", "import shutil, sys, time; shutil.copy(sys.argv[2], sys.argv[1] + '.part'); __import__('os').replace(sys.argv[1] + '.part', sys.argv[1]); time.sleep(30)", str(self.copy)]

    def heard(self):
        end = time.time() + 20
        while not self.copy.exists() and time.time() < end:
            time.sleep(.02)
        with wave.open(str(self.copy)) as sound:
            return sound.getnchannels(), sound.getframerate(), sound.readframes(99)

    def test_begins_in_the_middle_and_ends_at_once(self):
        self.out.play(bytes(range(80)), 10, 2, .5)
        self.assertEqual(self.heard(), (2, 10, bytes(range(20, 80))))
        process = self.out._process
        self.out.stop()
        self.assertIsNotNone(process.poll())
        self.assertFalse(self.out.playing)
        folder = Path(self.out._folder.name)
        self.out.close()
        self.assertFalse(folder.exists())

    def test_nothing_left_or_no_player(self):
        self.out.play(bytes(40), 10, 2, 5)
        self.assertFalse(self.out.playing)
        self.out.words = None
        self.out.play(bytes(40), 10)
        self.assertFalse(self.out.playing)


if __name__ == "__main__":
    unittest.main()
