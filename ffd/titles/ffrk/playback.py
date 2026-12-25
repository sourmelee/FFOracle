"""Playing a figure or scene without a window: which frame belongs to which moment, frames drawn ahead, animated PNG."""
from __future__ import annotations

import threading
from collections import OrderedDict
from pathlib import Path

from PIL import Image

from .data import FfrkGame, Show
from .drawing import M

MOST_BYTES = 192 << 20                     # frames kept in memory
AHEAD = 180                                # frames drawn ahead of the one shown


class Playback:
    """One move of a figure, or one part of a scene. ``every``: only each n-th frame is drawn."""

    def __init__(self, game: FfrkGame, show: Show, tag: str = "", every=1, ground=(.13, .13, .13), shadow=True):
        self.game, self.show = game, show
        self.tags = game.tags(show)
        self.tag = tag if tag in self.tags else game.first_tag(self.tags)
        self.first, self.last, self.loop, fps = self.tags[self.tag]
        self.first, self.last = int(self.first), int(self.last)
        self.every, self.fps = every, fps / every
        self.count = (self.last - self.first) // every + 1
        self.ground, self.shadow = ground, shadow
        self.size = self._size()
        self._frames, self._bytes = OrderedDict(), 0
        self._lock, self._wake, self._stop = threading.Lock(), threading.Event(), False
        self._thread, self.position = None, 0
        self.error = ""

    def _size(self):
        if not self.show.figure:
            return self.game.size(self.show)
        across = [0, 0]                                    # a figure has no screen: its largest frame gives the size
        for _seconds, layers in M.figure(self.game.store, self.show.file).moves[self.tag]["frames"]:
            for image, part, x, y in layers:
                sheet = self.game.store.sheet(image) if self.game.store.has(image) else {}
                if part in sheet:
                    whole = sheet[part]["sourceSize"]
                    across = [max(across[0], whole["w"] + 2 * abs(x)), max(across[1], whole["h"] + 2 * abs(y))]
        return max(48, int(across[0]) + 8), max(48, int(across[1]) + 8)

    def number(self, index) -> int:
        """The game's number of the n-th drawn frame."""
        return self.first + index * self.every

    @property
    def seconds(self) -> float:
        return self.count / self.fps

    # ---- drawing
    def render(self, index, ground=...) -> Image.Image:
        return self.game.draw(self.show, self.tag, self.number(index), self.size, self.ground if ground is ... else ground, () if self.shadow else M.SHADOW)

    def frame(self, index, wait=True):
        """A drawn frame; ``None`` when it is not ready and ``wait`` is off."""
        with self._lock:
            if index in self._frames:
                self._frames.move_to_end(index)
                return self._frames[index]
        if not wait:
            return None
        image = self.render(index)
        self._keep(index, image)
        return image

    def _keep(self, index, image):
        with self._lock:
            if index not in self._frames:
                self._frames[index] = image
                self._bytes += image.width * image.height * 4
                while self._bytes > MOST_BYTES and len(self._frames) > 2:
                    _old, gone = self._frames.popitem(last=False)
                    self._bytes -= gone.width * gone.height * 4

    def start(self):
        """Draw ahead in the background until ``stop``."""
        if self._thread is None and self.count > 1:
            self._thread = threading.Thread(target=self._ahead, daemon=True)
            self._thread.start()

    def stop(self):
        self._stop = True
        self._wake.set()

    def seek(self, index):
        self.position = index
        self._wake.set()

    def _ahead(self):
        most = min(AHEAD, max(2, MOST_BYTES // (self.size[0] * self.size[1] * 4) - 8))
        while not self._stop:
            start = self.position
            for k in range(min(most, self.count)):
                index = (start + k) % self.count if self.loop else start + k
                if self._stop or index >= self.count or self.position < start or self.position > start + k + 30:
                    break
                with self._lock:
                    there = index in self._frames
                if not there:
                    try:
                        self._keep(index, self.render(index))
                    except Exception as exc:               # a broken file of the game: say so, keep the window
                        self.error = f"{type(exc).__name__}: {exc}"
                        return
            else:
                self._wake.wait(.25)
                self._wake.clear()
                continue
            if self.position == start:
                self._wake.wait(.25)
                self._wake.clear()

    def ready(self) -> int:
        with self._lock:
            return len(self._frames)

    # ---- what happens at a frame
    def cues(self):
        """[(frame, words)] of the part that is played."""
        if self.show.figure:
            return []
        from .scripts import FfrkEventService
        out, inside = [], False
        for _op, text, _links in FfrkEventService(self.game).lines(self.show):
            if not text.startswith("frame "):
                inside = text.startswith(f"{self.tag}: ")
            elif inside:
                number, _colon, words = text[6:].partition(": ")
                out.append((float(number), words))
        return out

    # ---- saving
    def save(self, path, scale=1, clear=True, log=lambda done, all_: None, stopped=lambda: False) -> int:
        """An animated PNG at whole multiples of the size; ``clear``: without the ground. Returns the number of pictures."""
        pictures, times = [], []
        for index in range(self.count):
            if stopped():
                return 0
            image = self.render(index, None) if clear else self.frame(index).convert("RGBA")
            image = image.resize((image.width * scale, image.height * scale), Image.NEAREST)
            if pictures and pictures[-1].tobytes() == image.tobytes():
                times[-1] += 1                             # nothing moved: the picture before stays
            else:
                pictures.append(image)
                times.append(1)
            log(index + 1, self.count)
        if clear:                                          # one border for all
            boxes = [b for b in (p.getchannel("A").getbbox() for p in pictures) if b]
            if boxes:
                box = min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)
                pictures = [p.crop(box) for p in pictures]
        pictures[0].save(Path(path), format="PNG", save_all=len(pictures) > 1, append_images=pictures[1:], duration=[n * 1000 / self.fps for n in times] if len(times) > 1 else 0, loop=0, disposal=1, blend=0)
        return len(pictures)
