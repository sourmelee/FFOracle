"""A frame that scrolls up and down when its contents are taller than the space it has."""

from __future__ import annotations

from ..gui_stub import tk, ttk

_WHEEL = ("<MouseWheel>", "<Button-4>", "<Button-5>")


class ScrollFrame(ttk.Frame):
    """Put widgets in ``inner``. ``on_width`` is called with the width they have."""

    def __init__(self, parent, on_width=None, **kw):
        super().__init__(parent, **kw)
        self._on_width = on_width
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = ttk.Frame(self.canvas)
        self._window = self.canvas.create_window(0, 0, anchor="nw", window=self.inner)
        self.inner.bind("<Configure>", lambda _e: self._fit())
        self.canvas.bind("<Configure>", self._resized)
        self.bind("<Enter>", lambda _e: self._wheel(True))
        self.bind("<Leave>", lambda _e: self._wheel(self._under_pointer()))

    def _resized(self, event):
        self.canvas.itemconfigure(self._window, width=event.width)
        if self._on_width is not None:
            self._on_width(event.width)
        self._fit()

    def _fit(self):
        """The bar is there only when it is needed."""
        height = self.inner.winfo_reqheight()
        self.canvas.configure(scrollregion=(0, 0, 1, height))
        needed = height > self.canvas.winfo_height()
        if needed and not self.bar.winfo_manager():
            self.bar.pack(side="right", fill="y", before=self.canvas)
        elif not needed and self.bar.winfo_manager():
            self.bar.pack_forget()
            self.canvas.yview_moveto(0)

    def _under_pointer(self) -> bool:
        x, y = (a - b for a, b in zip(self.winfo_pointerxy(), (self.winfo_rootx(), self.winfo_rooty())))
        return 0 <= x < self.winfo_width() and 0 <= y < self.winfo_height()

    def _wheel(self, on):
        """Wheel events go to the widget under the pointer, so they are taken for the whole window
        while the pointer is over this frame."""
        for event in _WHEEL:
            self.bind_all(event, self._scroll) if on else self.unbind_all(event)

    def _scroll(self, event):
        if self.bar.winfo_manager():
            up = getattr(event, "num", 0) == 4 or getattr(event, "delta", 0) > 0
            self.canvas.yview_scroll(-2 if up else 2, "units")

    def destroy(self):
        self._wheel(False)
        super().destroy()

    def reset(self):
        for child in self.inner.winfo_children():
            child.destroy()
        self.canvas.yview_moveto(0)
