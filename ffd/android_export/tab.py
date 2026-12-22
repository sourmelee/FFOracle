"""GUI tab for the Mobile -> Android exporter + PNG -> .dat encoder."""

from __future__ import annotations

from pathlib import Path

from ..gui_stub import tk, ttk, filedialog, messagebox, ScrolledText
from ..gui_core.base import TabBase
from ..gui_core.thread_log import ThreadLog

from .exporter import (
    AndroidExportOptions, export_all_chapters,
)
from .icp import encode_icp_directory


class AndroidExportTab(TabBase):
    """Tab: convert loaded .sp data into Android-formatted PNGs, OR re-encode
    a folder of PNGs back into ICP .dat files."""

    LABEL = "Android Export"

    def __init__(self, parent, data):
        super().__init__(parent, data)
        self._build()

    # ----------------------------- layout -------------------------------- #
    def _build(self):
        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=8, pady=8)

        # Sub-tab 1: Mobile -> Android extractor ---------------------------
        exp_frame = ttk.Frame(notebook)
        notebook.add(exp_frame, text="Extract Mobile -> Android PNGs")
        self._build_extract_tab(exp_frame)

        # Sub-tab 2: PNG folder -> .dat encoder ----------------------------
        enc_frame = ttk.Frame(notebook)
        notebook.add(enc_frame, text="Encode PNG -> .dat")
        self._build_encode_tab(enc_frame)

        # Sub-tab 3: Mass convert character sheets -------------------------
        mc_frame = ttk.Frame(notebook)
        notebook.add(mc_frame, text="Mass convert characters")
        self._build_mass_convert_tab(mc_frame)

        # Sub-tab 4: Mass convert tileset sheets ---------------------------
        mt_frame = ttk.Frame(notebook)
        notebook.add(mt_frame, text="Mass convert tilesets")
        self._build_mass_convert_tilesets_tab(mt_frame)

    def _build_extract_tab(self, parent):
        intro = ttk.Label(parent, text=(
            "Extract assets from every loaded .sp scratchpad in the "
            "Android filename format (mon<id>_<var>.png, "
            "fldchr<id>_<var>.png, mc<id>_<pal>.png). 2x nearest-neighbor "
            "upscaling, one subfolder per chapter."),
            wraplength=820)
        intro.pack(anchor="w", padx=4, pady=4)

        # Output folder
        outf = ttk.Frame(parent)
        outf.pack(fill="x", padx=4, pady=4)
        ttk.Label(outf, text="Output folder:").pack(side="left")
        self._out_var = tk.StringVar(
            value=str(Path.home() / "ffd_android_export"))
        ttk.Entry(outf, textvariable=self._out_var).pack(
            side="left", fill="x", expand=True, padx=4)
        ttk.Button(outf, text="Choose...",
                   command=self._pick_out).pack(side="left")

        # Options
        optf = ttk.LabelFrame(parent, text="Options")
        optf.pack(fill="x", padx=4, pady=4)
        self._var_monsters = tk.BooleanVar(value=True)
        self._var_chars    = tk.BooleanVar(value=True)
        self._var_tiles    = tk.BooleanVar(value=True)
        self._var_gifs     = tk.BooleanVar(value=True)
        ttk.Checkbutton(optf, text="Monsters (ene.dat) -> mon<id>_<var>.png",
                        variable=self._var_monsters).grid(row=0, column=0, sticky="w", padx=6, pady=2)
        ttk.Checkbutton(optf, text="Characters (chpk.dat) -> fldchr<id>_<var>.png",
                        variable=self._var_chars).grid(row=0, column=1, sticky="w", padx=6, pady=2)
        ttk.Checkbutton(optf, text="Tilesets (cpk*.dat) -> mc<id>_<pal>.png",
                        variable=self._var_tiles).grid(row=1, column=0, sticky="w", padx=6, pady=2)
        ttk.Checkbutton(optf, text="Include hidden-GIF entries (some monsters)",
                        variable=self._var_gifs).grid(row=1, column=1, sticky="w", padx=6, pady=2)

        # Scale
        scalef = ttk.Frame(optf)
        scalef.grid(row=2, column=0, columnspan=2, sticky="w", padx=6, pady=2)
        ttk.Label(scalef, text="Scale (nearest-neighbor):").pack(side="left")
        self._scale_var = tk.IntVar(value=2)
        ttk.Spinbox(scalef, from_=1, to=4, textvariable=self._scale_var,
                    width=4).pack(side="left", padx=4)

        # Run button + log
        runf = ttk.Frame(parent)
        runf.pack(fill="x", padx=4, pady=4)
        self._run_btn = ttk.Button(runf, text="Export",
                                   command=self._run_extract)
        self._run_btn.pack(side="left")
        self._prog = ttk.Progressbar(runf, mode="indeterminate")
        self._prog.pack(side="left", fill="x", expand=True, padx=8)

        log_frame = ttk.LabelFrame(parent, text="Log")
        log_frame.pack(fill="both", expand=True, padx=4, pady=4)
        self._log = ScrolledText(log_frame, height=15, wrap="word",
                                 font=("TkFixedFont", 9))
        self._log.pack(fill="both", expand=True, padx=4, pady=4)
        self._log_out = ThreadLog(self._log)

    def _build_encode_tab(self, parent):
        intro = ttk.Label(parent, text=(
            "Encode a folder of PNGs back into ICP-wrapped .dat files "
            "(Android-readable). The encoder is the inverse of the "
            "proper-mode .obb extractor: pick a PNG folder, the output "
            ".dat folder, and optionally an originals folder (raw_obb/) "
            "so header metadata is preserved per-file."),
            wraplength=820)
        intro.pack(anchor="w", padx=4, pady=4)

        # PNG source folder
        pf = ttk.Frame(parent)
        pf.pack(fill="x", padx=4, pady=4)
        ttk.Label(pf, text="PNG folder:").pack(side="left")
        self._enc_png_var = tk.StringVar()
        ttk.Entry(pf, textvariable=self._enc_png_var).pack(
            side="left", fill="x", expand=True, padx=4)
        ttk.Button(pf, text="Choose...",
                   command=lambda: self._pick_dir(self._enc_png_var)
                   ).pack(side="left")

        # Output .dat folder
        df = ttk.Frame(parent)
        df.pack(fill="x", padx=4, pady=4)
        ttk.Label(df, text=".dat output folder:").pack(side="left")
        self._enc_out_var = tk.StringVar()
        ttk.Entry(df, textvariable=self._enc_out_var).pack(
            side="left", fill="x", expand=True, padx=4)
        ttk.Button(df, text="Choose...",
                   command=lambda: self._pick_dir(self._enc_out_var)
                   ).pack(side="left")

        # Reference raw_obb folder (optional)
        rf = ttk.Frame(parent)
        rf.pack(fill="x", padx=4, pady=4)
        ttk.Label(rf, text="Reference raw_obb folder (optional):").pack(side="left")
        self._enc_ref_var = tk.StringVar()
        ttk.Entry(rf, textvariable=self._enc_ref_var).pack(
            side="left", fill="x", expand=True, padx=4)
        ttk.Button(rf, text="Choose...",
                   command=lambda: self._pick_dir(self._enc_ref_var)
                   ).pack(side="left")
        ttk.Label(parent, text=(
            "When given, matching <name>.dat files in this folder are read "
            "to copy filter flag and unknown header bytes -- byte-faithful "
            "round-trip for existing assets."),
            wraplength=820, foreground="#666").pack(anchor="w", padx=4)

        # Filter flag default
        ff = ttk.Frame(parent)
        ff.pack(fill="x", padx=4, pady=4)
        ttk.Label(ff, text="Default filter flag (when no reference):").pack(side="left")
        self._enc_flag_var = tk.IntVar(value=1)
        ttk.Radiobutton(ff, text="1 = GL_NEAREST (pixel art)",
                        variable=self._enc_flag_var, value=1).pack(side="left", padx=4)
        ttk.Radiobutton(ff, text="0 = GL_LINEAR (smooth)",
                        variable=self._enc_flag_var, value=0).pack(side="left", padx=4)

        # Run + log
        runf = ttk.Frame(parent)
        runf.pack(fill="x", padx=4, pady=4)
        self._enc_btn = ttk.Button(runf, text="Encode",
                                   command=self._run_encode)
        self._enc_btn.pack(side="left")
        self._enc_prog = ttk.Progressbar(runf, mode="indeterminate")
        self._enc_prog.pack(side="left", fill="x", expand=True, padx=8)

        log_frame = ttk.LabelFrame(parent, text="Log")
        log_frame.pack(fill="both", expand=True, padx=4, pady=4)
        self._enc_log = ScrolledText(log_frame, height=12, wrap="word",
                                     font=("TkFixedFont", 9))
        self._enc_log.pack(fill="both", expand=True, padx=4, pady=4)
        self._enc_out = ThreadLog(self._enc_log)

    # ----------------------------- helpers ------------------------------- #
    def _pick_out(self):
        d = filedialog.askdirectory(initialdir=self._out_var.get() or ".")
        if d:
            self._out_var.set(d)

    def _pick_dir(self, var):
        d = filedialog.askdirectory(initialdir=var.get() or ".")
        if d:
            var.set(d)

    @staticmethod
    def _start(log, button, progress, interval, work):
        """Run ``work`` on a worker thread; it may only write to ``log``, never to Tk objects."""
        log.clear()
        button.configure(state="disabled")
        progress.start(interval)

        def done():
            progress.stop()
            button.configure(state="normal")

        log.run(work, done)

    # ----------------------------- extract ------------------------------- #
    def _run_extract(self):
        outdir = Path(self._out_var.get())
        if not self.data.sp_slots or not any(self.data.sp_slots.values()):
            messagebox.showinfo(
                "No .sp loaded",
                "Load at least one .sp scratchpad via the Files tab "
                "before exporting.")
            return
        opts = AndroidExportOptions(
            scale=max(1, int(self._scale_var.get())),
            include_monsters=self._var_monsters.get(),
            include_characters=self._var_chars.get(),
            include_tilesets=self._var_tiles.get(),
            include_hidden_gifs=self._var_gifs.get(),
        )
        log = self._log_out
        self._start(log, self._run_btn, self._prog, 40,
                    lambda: export_all_chapters(self.data.sp_slots, outdir, opts, log=log))

    # ----------------------------- encode -------------------------------- #
    def _run_encode(self):
        png_dir = self._enc_png_var.get().strip()
        out_dir = self._enc_out_var.get().strip()
        ref_dir = self._enc_ref_var.get().strip() or None
        if not png_dir or not Path(png_dir).is_dir():
            messagebox.showerror("Pick a PNG folder",
                                 "Choose a folder containing PNGs to encode.")
            return
        if not out_dir:
            messagebox.showerror("Pick an output folder",
                                 "Choose a folder for the produced .dat files.")
            return
        flag = int(self._enc_flag_var.get())
        log = self._enc_out

        def work():
            n = encode_icp_directory(
                png_dir, out_dir, ref_raw_dir=ref_dir,
                filter_flag=flag, log=log)
            log(f"Done: {n} .dat files written.")

        self._start(log, self._enc_btn, self._enc_prog, 40, work)

    # ------------------------------------------------------------------ #
    # Sub-tab 3: Mass convert characters
    # ------------------------------------------------------------------ #
    def _build_mass_convert_tab(self, parent):
        intro = ttk.Label(parent, text=(
            "Run the Mobile -> Android sprite converter over every Mobile "
            "chpk entry / palette across the loaded .sp slots. Each entry "
            "is matched against the appropriate template "
            "(character_main.json by default, character_frog.json for "
            "chpk[2], character_mini.json for chpk[4], or "
            "character_battle.json for 112x48 sheets) and written as "
            "fldchr<id>_<palette>.png in one subfolder per chapter. Existing "
            "files there are overwritten."),
            wraplength=820)
        intro.pack(anchor="w", padx=4, pady=4)

        outf = ttk.Frame(parent)
        outf.pack(fill="x", padx=4, pady=4)
        ttk.Label(outf, text="Output folder:").pack(side="left")
        self._mc_out_var = tk.StringVar(
            value=str(Path.home() / "ffd_converted_characters"))
        ttk.Entry(outf, textvariable=self._mc_out_var).pack(
            side="left", fill="x", expand=True, padx=4)
        ttk.Button(outf, text="Choose...",
                   command=lambda: self._pick_dir(self._mc_out_var)
                   ).pack(side="left")

        # Filter options
        optf = ttk.LabelFrame(parent, text="Filter")
        optf.pack(fill="x", padx=4, pady=4)
        self._mc_only_first_pal = tk.BooleanVar(value=False)
        ttk.Checkbutton(optf, text=
            "Only emit palette 0 (skip _1.._N variants)",
            variable=self._mc_only_first_pal
            ).grid(row=0, column=0, sticky="w", padx=6, pady=2)
        self._mc_skip_existing = tk.BooleanVar(value=False)
        ttk.Checkbutton(optf, text=
            "Skip if output file already exists",
            variable=self._mc_skip_existing
            ).grid(row=0, column=1, sticky="w", padx=6, pady=2)

        runf = ttk.Frame(parent); runf.pack(fill="x", padx=4, pady=4)
        self._mc_run_btn = ttk.Button(runf, text="Mass convert",
                                       command=self._run_mass_convert)
        self._mc_run_btn.pack(side="left")
        self._mc_prog = ttk.Progressbar(runf, mode="indeterminate")
        self._mc_prog.pack(side="left", fill="x", expand=True, padx=8)

        logf = ttk.LabelFrame(parent, text="Log")
        logf.pack(fill="both", expand=True, padx=4, pady=4)
        self._mc_log = ScrolledText(logf, height=20, wrap="word",
                                    font=("TkFixedFont", 9))
        self._mc_log.pack(fill="both", expand=True, padx=4, pady=4)
        self._mc_out = ThreadLog(self._mc_log)

    def _mc_logln(self, msg):
        self._mc_out(msg)

    def _run_mass_convert(self):
        """Kick off mass conversion in a worker thread."""
        out_path = self._mc_out_var.get().strip()
        if not out_path:
            messagebox.showinfo("Output folder",
                "Choose an output folder first.")
            return
        try:
            Path(out_path).mkdir(parents=True, exist_ok=True)
        except Exception as e:
            messagebox.showerror("Error", f"Cannot create output folder:\n{e}")
            return
        first_palette_only = self._mc_only_first_pal.get()
        skip_existing = self._mc_skip_existing.get()
        self._start(self._mc_out, self._mc_run_btn, self._mc_prog, 10,
                    lambda: self._mass_convert_impl(out_path, first_palette_only, skip_existing))

    def _mass_convert_impl(self, out_path, first_palette_only=False, skip_existing=False):
        """Iterate every Mobile chpk entry across loaded .sp slots,
        pick the appropriate template + convert + save."""
        # Imports kept local so the tab module loads cleanly without
        # PIL/Tk during headless test
        import os
        from ..sprites.container import parse_sprite_container
        from ..images.ic import render_ic
        from ..sprites.mobile_to_android import (
            load_mapping_spec, convert_mobile_sheet_to_android,
        )
        from ..animation.parser import parse_field_anm, parse_btl_anm

        # Cache the parsed anim files (loaded once per run)
        obb = self.data.obb_files or {}
        field_entries = None
        btl_entries = None
        if "field_anm.dat" in obb:
            try: field_entries = parse_field_anm(obb["field_anm.dat"])
            except Exception as e: self._mc_logln(f"WARN field_anm: {e}")
        if "btlanm_sp.dat" in obb:
            try: btl_entries = parse_btl_anm(obb["btlanm_sp.dat"])
            except Exception as e: self._mc_logln(f"WARN btlanm_sp: {e}")

        # Locate templates folder
        here = os.path.dirname(os.path.abspath(__file__))
        templates_dir = os.path.normpath(
            os.path.join(here, "..", "sprites", "mappings"))
        self._mc_logln(f"Templates: {templates_dir}")
        self._mc_logln(f"Output:    {out_path}")
        self._mc_logln(f"Has field_anm: {field_entries is not None}, "
                       f"has btlanm: {btl_entries is not None}")
        self._mc_logln("")

        # Size-based default rule (mirrors SpriteConverterTab)
        MAIN_SIZES = ((80,144),(80,72),(64,72),(48,72))
        BATTLE_SIZE = (112,48)
        ENTRY_OVR = {2: "character_frog.json", 4: "character_mini.json"}

        def default_template(size, entry):
            if size == BATTLE_SIZE: return "character_battle.json"
            if size in MAIN_SIZES:
                return ENTRY_OVR.get(entry, "character_main.json")
            return None

        # Cache loaded templates so we don't re-read JSON for each entry
        tpl_cache = {}
        def load_template(name):
            if name not in tpl_cache:
                p = os.path.join(templates_dir, name)
                if not os.path.exists(p):
                    tpl_cache[name] = None
                else:
                    try:
                        tpl_cache[name] = load_mapping_spec(p)
                    except Exception as e:
                        self._mc_logln(f"WARN template {name}: {e}")
                        tpl_cache[name] = None
            return tpl_cache[name]

        n_done = 0
        n_skipped = 0
        n_failed = 0
        for slot_label, files in (self.data.sp_slots or {}).items():
            if not files:
                continue
            chpk = files.get("chpk.dat") if hasattr(files, "get") else None
            if chpk is None:
                continue
            self._mc_logln(f"[{slot_label}] scanning chpk.dat...")
            try:
                entries = list(parse_sprite_container(chpk))
            except Exception as e:
                self._mc_logln(f"  parse failed: {e}")
                continue
            chapter_dir = os.path.join(out_path, slot_label.replace(" ", "_"))
            os.makedirs(chapter_dir, exist_ok=True)
            for (e_idx, v_idx, ic, _raw) in entries:
                if first_palette_only and v_idx != 0:
                    continue
                size = (ic.width, ic.height)
                tpl_name = default_template(size, e_idx)
                if tpl_name is None:
                    n_skipped += 1
                    continue
                tpl = load_template(tpl_name)
                if tpl is None:
                    self._mc_logln(
                        f"  chpk[{e_idx:02d}] pal{v_idx:02d} {size}: "
                        f"NO TEMPLATE ({tpl_name})")
                    n_skipped += 1
                    continue

                out_file = os.path.join(
                    chapter_dir, f"fldchr{e_idx}_{v_idx}.png")
                if (skip_existing
                        and os.path.exists(out_file)):
                    n_skipped += 1
                    continue

                # Customize template for this specific (entry, palette)
                import copy
                spec = copy.deepcopy(tpl)
                ms = spec.setdefault("mobile_source", {})
                ms["chpk_entry"] = e_idx
                ms["palette"] = v_idx
                at = spec.setdefault("android_target", {})
                at["fldchr_id"] = e_idx

                # Pick the right anim entry from the right parser
                mode = at.get("mode", "field")
                anim_entry = None
                if mode == "battle":
                    be = at.get("btl_entry", 0)
                    bs = at.get("btl_sub", 0)
                    if btl_entries:
                        for be_obj in btl_entries:
                            if (be_obj.get("btl_entry") == be
                                    and be_obj.get("btl_sub") == bs):
                                anim_entry = be_obj
                                break
                else:
                    fae = at.get("field_anm_entry", 1)
                    if field_entries and 0 <= fae < len(field_entries):
                        anim_entry = field_entries[fae]

                if anim_entry is None:
                    self._mc_logln(
                        f"  chpk[{e_idx:02d}] pal{v_idx:02d}: "
                        f"no anim entry for {mode} (skipped)")
                    n_skipped += 1
                    continue

                try:
                    mobile_img = render_ic(ic).convert("RGBA")
                    out_img = convert_mobile_sheet_to_android(
                        mobile_img, anim_entry, spec, fill_missing=False)
                    out_img.save(out_file)
                    n_done += 1
                    self._mc_logln(
                        f"  chpk[{e_idx:02d}] pal{v_idx:02d} {size} "
                        f"-> {os.path.basename(out_file)} ({tpl_name})")
                except Exception as e:
                    n_failed += 1
                    self._mc_logln(
                        f"  chpk[{e_idx:02d}] pal{v_idx:02d}: FAIL: {e}")

        self._mc_logln("")
        self._mc_logln(f"DONE: {n_done} converted, "
                       f"{n_skipped} skipped, {n_failed} failed.")

    # ------------------------------------------------------------------ #
    # Sub-tab 4: Mass convert tilesets
    # ------------------------------------------------------------------ #
    def _build_mass_convert_tilesets_tab(self, parent):
        intro = ttk.Label(parent, text=(
            "Run the Mobile -> Android tileset converter over every "
            "Mobile cpk entry across the loaded .sp slots. Each entry "
            "is auto-matched to its Android mc_id via cpk_to_mc.json "
            "(with numeric fallback when missing) and written as "
            "mc<id>_0.png (variant 0). Non-zero color variants of each "
            "tileset are handled per the 'Variant strategy' option "
            "(verbatim copy from Android, or palette swap from the "
            "Mobile-sourced base). Existing files in the output folder "
            "are overwritten."),
            wraplength=820)
        intro.pack(anchor="w", padx=4, pady=4)

        outf = ttk.Frame(parent)
        outf.pack(fill="x", padx=4, pady=4)
        ttk.Label(outf, text="Output folder:").pack(side="left")
        self._mt_out_var = tk.StringVar(
            value=str(Path.home() / "ffd_converted_tilesets"))
        ttk.Entry(outf, textvariable=self._mt_out_var).pack(
            side="left", fill="x", expand=True, padx=4)
        ttk.Button(outf, text="Choose...",
                   command=lambda: self._pick_dir(self._mt_out_var)
                   ).pack(side="left")

        # Filter / strategy options
        optf = ttk.LabelFrame(parent, text="Options")
        optf.pack(fill="x", padx=4, pady=4)
        self._mt_fill_from_android = tk.BooleanVar(value=True)
        ttk.Checkbutton(optf,
            text="Fill missing tiles from Android original",
            variable=self._mt_fill_from_android
            ).grid(row=0, column=0, sticky="w", padx=6, pady=2)
        self._mt_skip_existing = tk.BooleanVar(value=False)
        ttk.Checkbutton(optf,
            text="Skip if output file already exists",
            variable=self._mt_skip_existing
            ).grid(row=0, column=1, sticky="w", padx=6, pady=2)
        self._mt_include_variants = tk.BooleanVar(value=True)
        ttk.Checkbutton(optf,
            text="Also emit non-zero variants (mc_<id>_1, _2, ...)",
            variable=self._mt_include_variants
            ).grid(row=1, column=0, sticky="w", padx=6, pady=2)
        ttk.Label(optf, text="Variant strategy:"
                  ).grid(row=2, column=0, sticky="w", padx=6, pady=2)
        self._mt_palette_strategy = tk.StringVar(value="verbatim")
        ttk.Combobox(optf, textvariable=self._mt_palette_strategy,
                     values=("verbatim", "swap", "nearest"), width=10,
                     state="readonly"
                     ).grid(row=2, column=1, sticky="w", padx=6, pady=2)
        ttk.Label(optf,
            text=("verbatim = copy Android variant byte-for-byte (lossless, "
                  "doesn't reflect Mobile edits); swap = re-color Mobile "
                  "base via palette LUT extracted from Android variants"),
            wraplength=820, foreground="#666"
            ).grid(row=3, column=0, columnspan=2,
                   sticky="w", padx=6, pady=2)

        runf = ttk.Frame(parent); runf.pack(fill="x", padx=4, pady=4)
        self._mt_run_btn = ttk.Button(runf, text="Mass convert tilesets",
                                       command=self._run_mass_convert_tilesets)
        self._mt_run_btn.pack(side="left")
        self._mt_prog = ttk.Progressbar(runf, mode="indeterminate")
        self._mt_prog.pack(side="left", fill="x", expand=True, padx=8)

        logf = ttk.LabelFrame(parent, text="Log")
        logf.pack(fill="both", expand=True, padx=4, pady=4)
        self._mt_log = ScrolledText(logf, height=20, wrap="word",
                                    font=("TkFixedFont", 9))
        self._mt_log.pack(fill="both", expand=True, padx=4, pady=4)
        self._mt_out = ThreadLog(self._mt_log)

    def _mt_logln(self, msg):
        self._mt_out(msg)

    def _run_mass_convert_tilesets(self):
        out_path = self._mt_out_var.get().strip()
        if not out_path:
            messagebox.showinfo("Output folder",
                "Choose an output folder first.")
            return
        try:
            Path(out_path).mkdir(parents=True, exist_ok=True)
        except Exception as e:
            messagebox.showerror("Error", f"Cannot create output folder:\n{e}")
            return
        options = dict(
            fill_from_android=bool(self._mt_fill_from_android.get()),
            strategy=self._mt_palette_strategy.get(),
            include_variants=bool(self._mt_include_variants.get()),
            skip_existing=bool(self._mt_skip_existing.get()))
        self._start(self._mt_out, self._mt_run_btn, self._mt_prog, 10,
                    lambda: self._mt_impl(out_path, **options))

    def _mt_impl(self, out_path, *, fill_from_android, strategy, include_variants, skip_existing):
        """Use the same source selection and sheet renderer as Maps/extraction."""
        from ..tilesets.substitution import mobile_tileset_provider, export_targets
        provider = mobile_tileset_provider(
            self.data, fill_from_android=fill_from_android, strategy=strategy)
        targets = export_targets(provider, self.data.obb_files or {},
                                 self.data.custom_palettes(),
                                 include_variants)
        self._mt_logln(f"Output: {out_path}; {len(targets)} target sheets")
        done = skipped = failed = 0
        for mc, variant in targets:
            output = Path(out_path) / f"mc{mc}_{variant}.png"
            if skip_existing and output.exists():
                skipped += 1
                continue
            try:
                image = provider(mc, variant)
                if image is None:
                    self._mt_logln(f"  {output.name}: source unavailable, skipped")
                    skipped += 1
                    continue
                image.save(output)
                binding = provider.resolutions[(mc, variant)]
                self._mt_logln(
                    f"  {output.name}: {binding.chapter} cpk{binding.entry} "
                    f"palette {binding.palette if binding.palette is not None else 0} "
                    f"[{binding.method}]")
                done += 1
            except Exception as exc:
                self._mt_logln(f"  {output.name}: FAIL: {exc}")
                failed += 1
        self._mt_logln(f"DONE: {done} sheets converted, {skipped} skipped, {failed} failed.")
