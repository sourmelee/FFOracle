"""Plays a sound through what the system brings along: ``winsound`` on Windows, ``afplay`` on a Mac, one of several small players elsewhere. No package is needed; without a player it stays silent and says so."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import List, Optional

PLAYERS = (["pw-play"], ["paplay"], ["aplay", "-q"], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"])


def write_wav(path, pcm: bytes, rate: int, channels: int = 2) -> None:
    """``pcm``: 16 bits a sample, the channels in turn."""
    with wave.open(str(path), "wb") as out:
        out.setnchannels(channels)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(pcm)


def player() -> Optional[List[str]]:
    """The words that start a player; an empty list for Windows, which needs none; None if there is nothing."""
    if sys.platform == "win32":
        return []
    if sys.platform == "darwin":
        return ["afplay"]
    return next((words for words in PLAYERS if shutil.which(words[0])), None)


class SoundOut:
    """One sound at a time; a new one ends the one before."""

    def __init__(self):
        self.words = player()
        self._folder, self._process, self._turn, self.playing = None, None, 0, False

    def play(self, pcm: bytes, rate: int, channels: int = 2, seconds: float = 0.0) -> None:
        """From ``seconds`` on."""
        self.stop()
        pcm = pcm[max(0, int(seconds * rate)) * 2 * channels:]
        if self.words is None or not pcm:
            return
        if self._folder is None:
            self._folder = tempfile.TemporaryDirectory(prefix="fforacle-sound-", ignore_cleanup_errors=True)
        self._turn ^= 1                                    # the file before may still be open
        path = Path(self._folder.name) / f"{self._turn}.wav"
        write_wav(path, pcm, rate, channels)
        if self.words:
            self._process = subprocess.Popen([*self.words, str(path)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            import winsound
            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        self.playing = True

    def stop(self) -> None:
        if self._process is not None:
            self._process.kill()
            self._process.wait()
            self._process = None
        elif self.playing and self.words == []:
            import winsound
            winsound.PlaySound(None, winsound.SND_PURGE)
        self.playing = False

    def close(self) -> None:
        self.stop()
        if self._folder is not None:
            self._folder.cleanup()
            self._folder = None
