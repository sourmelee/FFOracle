"""Integer-zoom image viewer with viewport-sized Tk images and pixel inspection."""
import math
from PIL import Image
from ..gui_stub import tk, ttk, filedialog, ImageTk


class ImagePanel(ttk.Frame):
    def __init__(self, parent, zoom_out=False, auto=False):
        """``zoom_out`` allows views below 100%. Leave it off in views that place things on the
        canvas from ``_zoom`` alone. ``auto`` shows every picture as large as it fits, until a zoom is chosen;
        **Fit** goes back to that."""
        super().__init__(parent)
        self._zoom, self._img, self._photo = 1, None, None
        self._shrink, self._most = 1, 16 if zoom_out else 1       # shows every n-th pixel; largest n
        self._auto, self._fits = auto, auto
        self._job, self._pixel, self._image_item = None, "", None
        bar = ttk.Frame(self)
        bar.pack(fill="x")
        for label, command in (("−", self.zoom_out), ("+", self.zoom_in), ("1:1", self.actual_size), ("Fit", self.fit)):
            ttk.Button(bar, text=label, width=4, command=command).pack(side="left", padx=1, pady=2)
        self._zoom_lbl = ttk.Label(bar, text="100%")
        self._zoom_lbl.pack(side="left", padx=4)
        self.background = tk.StringVar(value="dark")
        bg = ttk.Combobox(bar, textvariable=self.background, values=("dark", "white", "magenta"), state="readonly", width=8)
        bg.pack(side="left")
        bg.bind("<<ComboboxSelected>>", lambda _e: self.canvas.configure(bg={"dark":"#222", "white":"#fff", "magenta":"#ff00ff"}[self.background.get()]))
        self._save_btn = ttk.Button(bar, text="Save PNG...", command=self.save_png)
        self._save_btn.pack(side="right", padx=2)
        ttk.Button(bar, text="Copy pixel", command=self._copy_pixel).pack(side="right")
        self._info = ttk.Label(self, text="", foreground="#666", wraplength=1000)
        self._info.pack(fill="x")
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(body, bg="#222", highlightthickness=0)
        hbar = ttk.Scrollbar(body, orient="horizontal", command=lambda *a: self._scroll("x", *a))
        vbar = ttk.Scrollbar(body, orient="vertical", command=lambda *a: self._scroll("y", *a))
        self.canvas.configure(xscrollcommand=hbar.set, yscrollcommand=vbar.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        vbar.grid(row=0, column=1, sticky="ns")
        hbar.grid(row=1, column=0, sticky="ew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        self.pixel_info = ttk.Label(self, text="Move over the image to inspect source coordinates and RGBA.")
        self.pixel_info.pack(fill="x")
        self.canvas.bind("<Configure>", lambda _e: self._resized())
        self.canvas.bind("<Motion>", self._hover)
        self.canvas.bind("<MouseWheel>", self._wheel)
        self.canvas.bind("<Button-4>", lambda _e: self._scroll("y", "scroll", -1, "units"))
        self.canvas.bind("<Button-5>", lambda _e: self._scroll("y", "scroll", 1, "units"))
        self.canvas.bind("<ButtonPress-2>", lambda e: self.canvas.scan_mark(e.x,e.y))
        self.canvas.bind("<B2-Motion>", self._pan)

    def destroy(self):
        if self._job:
            self.after_cancel(self._job)
        super().destroy()

    def _scroll(self, axis, *args):
        getattr(self.canvas, axis+"view")(*args)
        self._schedule()

    def _wheel(self, event):
        self._scroll("x" if event.state & 1 else "y", "scroll", -int(event.delta/120) or (-1 if event.delta > 0 else 1), "units")
        return "break"

    def _pan(self, event):
        self.canvas.scan_dragto(event.x,event.y,gain=1)
        self._schedule()

    def _schedule(self):
        if self._job is None:
            self._job = self.after_idle(self._render)

    def show(self, img, info=""):
        self._img = img
        self._info.configure(text=info)
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)
        self._pixel = ""
        if self._fits:
            self.fit()
        else:
            self._render()

    def replace(self, img):
        """The next picture of something that moves: the place and the zoom stay."""
        self._img = img
        self._schedule()

    def _resized(self):
        if self._fits and self._img is not None:
            self.fit()
        else:
            self._schedule()

    def _render(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = None
        self.canvas.delete("all")
        if self._img is None:
            self._photo = None
            self.canvas.configure(scrollregion=(0,0,0,0))
            return
        z, n = max(1,int(self._zoom)), self._shrink
        width, height = self._img.size
        self.canvas.configure(scrollregion=(0,0,width*z//n,height*z//n))
        vw = min(4096,max(64,self.canvas.winfo_width()))
        vh = min(4096,max(64,self.canvas.winfo_height()))
        x0 = max(0,int(self.canvas.canvasx(0))//z)*n
        y0 = max(0,int(self.canvas.canvasy(0))//z)*n
        x1 = min(width,x0+(math.ceil(vw/z)+2)*n)
        y1 = min(height,y0+(math.ceil(vh/z)+2)*n)
        if x1 <= x0 or y1 <= y0:
            return
        painted = hasattr(self._img, "seen")               # a picture that is painted only where it is looked at
        display = self._img.seen((x0,y0,x1,y1),n) if painted else self._img.crop((x0,y0,x1,y1))
        if n != 1 and not painted:                         # every n-th pixel
            display = display.crop((0,0,math.ceil(display.width/n)*n,math.ceil(display.height/n)*n)).resize(
                (math.ceil(display.width/n),math.ceil(display.height/n)),Image.Resampling.NEAREST)
        elif z != 1:
            display = display.resize((display.width*z,display.height*z),Image.Resampling.NEAREST)
        self._photo = ImageTk.PhotoImage(display, master=self)
        self._image_item = self.canvas.create_image(x0*z//n,y0*z//n,anchor="nw",image=self._photo)
        self._zoom_lbl.configure(text=f"{z*100}%" if n == 1 else f"1:{n}")

    def _hover(self, event):
        if self._img is None:
            return
        x,y = (int(at(v)//self._zoom)*self._shrink for at,v in
               ((self.canvas.canvasx,event.x),(self.canvas.canvasy,event.y)))
        if 0 <= x < self._img.width and 0 <= y < self._img.height:
            # Convert only one pixel when a caller passes P or RGB imagery.
            rgba = self._img.crop((x,y,x+1,y+1)).convert("RGBA").getpixel((0,0))
            self._pixel = f"x={x}, y={y}, RGBA={rgba}, #{rgba[0]:02X}{rgba[1]:02X}{rgba[2]:02X}"
            self.pixel_info.configure(text=self._pixel)

    def _copy_pixel(self):
        if self._pixel:
            self.clipboard_clear()
            self.clipboard_append(self._pixel)

    def zoom_in(self):
        self._fits = False
        if self._shrink > 1:
            self._shrink -= 1
        else:
            self._zoom = min(16,self._zoom+1)
        self._render()

    def zoom_out(self):
        """Whole steps only: 200%, 100%, then every 2nd pixel, every 3rd pixel and so on."""
        self._fits = False
        if self._zoom > 1:
            self._zoom -= 1
        else:
            self._shrink = min(self._most,self._shrink+1)
        self._render()

    def actual_size(self):
        self._fits = False
        self._zoom = self._shrink = 1
        self._render()

    def fit(self):
        self._fits = self._auto
        if self._img is not None:
            wide, high = max(64,self.canvas.winfo_width()), max(64,self.canvas.winfo_height())
            self._zoom = min(16,max(1,min(wide//self._img.width,high//self._img.height)))
            self._shrink = min(self._most,max(math.ceil(self._img.width/wide),math.ceil(self._img.height/high)))
        self._render()

    def save_png(self):
        if self._img is not None:
            path = filedialog.asksaveasfilename(parent=self,defaultextension=".png",filetypes=[("PNG","*.png")])
            if path:
                self._img.save(path)
