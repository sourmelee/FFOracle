"""A text log that background threads may write to.

Tk widgets belong to the thread that created them. ``ThreadLog`` queues lines written from a
worker and inserts them on the Tk thread, so a long export can report progress without touching
the window (doing so directly aborted the interpreter on Linux with Tk 9.0).
"""

from __future__ import annotations

import queue
import threading
import traceback
from typing import Callable

POLL_MS = 60
MAX_LINES_PER_POLL = 400


class ThreadLog:
    """Line sink for ``text``; callable from any thread."""

    def __init__(self, text):
        self.text = text
        self._owner = threading.get_ident()
        self._lines: "queue.Queue[str]" = queue.Queue()

    def __call__(self, line) -> None:
        self._lines.put(str(line))
        if threading.get_ident() == self._owner:
            self.flush()

    def clear(self) -> None:
        self.flush()
        self.text.delete("1.0", "end")

    def flush(self, limit: int | None = None) -> bool:
        """Insert queued lines (Tk thread only); true when some are still waiting."""
        out = []
        while limit is None or len(out) < limit:
            try:
                out.append(self._lines.get_nowait())
            except queue.Empty:
                break
        if out:
            self.text.insert("end", "\n".join(out) + "\n")
            self.text.see("end")
        return not self._lines.empty()

    def run(self, work: Callable[[], None], done: Callable[[], None]) -> threading.Thread:
        """Run ``work`` on a thread and ``done`` on the Tk thread once its log is written.

        ``work`` must not read or write Tk objects: read variables first and pass the values in.
        An exception in ``work`` is logged with its traceback.
        """
        def target():
            try:
                work()
            except Exception:                              # reported in the log
                self("ERROR:\n" + traceback.format_exc().rstrip())

        thread = threading.Thread(target=target, daemon=True)
        thread.start()

        def poll():
            alive = thread.is_alive()                      # before flushing: no line is missed
            waiting = self.flush(MAX_LINES_PER_POLL)
            if alive or waiting:
                self.text.after(POLL_MS, poll)
            else:
                done()

        self.text.after(POLL_MS, poll)
        return thread
