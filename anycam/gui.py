"""AnyCam GUI: a thin, dependency-free (tkinter) front end for the anycam CLI.

Frozen mode runs this executable twice: once windowed (no arguments) as the GUI, and once
with `--cli ...` per render, so the GUI process never imports torch and stays responsive.
"""
from __future__ import annotations

import os
import queue
import re
import struct
import subprocess
import tempfile
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

APP = "AnyCam Studio"
VERSION = "1.4.0"
FROZEN = bool(getattr(sys, "frozen", False))
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

ADOBE_DEFAULT = Path(r"C:\ProgramData\Adobe\CameraRaw\CameraProfiles\Adobe Standard")
RAW_SUFFIXES = (".dng", ".arw", ".raf", ".cr3", ".cr2", ".nef", ".orf", ".rw2", ".pef", ".srw", ".3fr", ".erf", ".mrw")

FUJI_FILMS = ["provia", "velvia", "astia", "classic_chrome", "reala_ace", "pro_neg_hi", "pro_neg_std",
              "classic_neg", "nostalgic_neg", "eterna", "bleach_bypass", "acros", "acros_ye", "acros_r",
              "acros_g", "monochrome", "monochrome_ye", "monochrome_r", "monochrome_g", "sepia"]

FILM_STOCKS = ["portra400", "ektar100", "gold200", "ultramax400", "kodacolor100", "pro400h", "pro160ns",
               "superia200", "superia400", "c200", "reala100", "reala500d", "verita200d", "lomocolor100",
               "phoenix200", "cinestill400d", "cinestill800t", "vision500t", "vision250d", "eterna500",
               "eternavivid500", "f64d", "aerocolor2460", "provia100f", "velvia50", "astia100f",
               "ektachromee100", "kodachrome25", "kodachrome64", "kodachrome200", "agfachrome50",
               "agfachrome100", "agfachrome200", "lomochromemetropolis", "lomochromepurple",
               "lomochrometurquoise", "acros100", "trix400", "tmax100", "doublex5222", "hp5plus400",
               "fp4plus125", "delta3200", "instaxmini"]

WB_PRESETS = ["auto", "camera", "daylight", "cloudy", "shade", "tungsten", "fluorescent", "flash", "5200K"]

# (arg, label, kind, choices/default, hint) — kind: choice | spin | float | int | text | bool | path
ENGINE_PARAMS: dict[str, list[tuple]] = {
    "fuji": [
        ("--film", "胶片模拟", "choice", FUJI_FILMS, "X100VI 的 20 种机内模拟"),
        ("--dr", "动态范围", "choice", ["100", "200"], "DR100 / DR200"),
        ("--highlight", "高光色调", "float", "-2 到 +4", "默认 0"),
        ("--shadow", "阴影色调", "float", "-2 到 +4", "默认 0"),
        ("--color", "色彩", "int", "-4 到 +4", "默认 0"),
        ("--grain", "颗粒", "choice", ["off", "weak", "strong"], "48 µm 尺度不变颗粒"),
        ("--grain-size", "颗粒尺寸", "choice", ["small", "large"], ""),
        ("--cce", "彩色铬效应", "choice", ["0", "1", "2"], "0 关 / 1 弱 / 2 强"),
        ("--fxb", "铬蓝效应", "choice", ["0", "1", "2"], "0 关 / 1 弱 / 2 强"),
    ],
    "m9": [
        ("--wb", "白平衡", "choice", WB_PRESETS, "auto = M9 机身 AWB"),
        ("--contrast", "对比度", "choice", ["-2", "-1", "0", "1", "2"], ""),
        ("--saturation", "饱和度", "choice", ["-2", "-1", "0", "1", "2"], ""),
        ("--mono", "黑白", "bool", False, "M9 机内黑白"),
        ("--enhance", "高光处理", "choice", ["off", "soft", "range"], "range = HDR 扩展"),
        ("--display", "输出显示", "choice", ["sdr", "hdr"], "hdr = 16 位 HLG P3 PNG"),
    ],
    "m10r": [
        ("--wb", "白平衡", "choice", WB_PRESETS, "auto = M10-R 机身 AWB"),
        ("--contrast", "对比度", "choice", ["-1", "0", "1"], "低 / 中 / 高"),
        ("--saturation", "饱和度", "choice", ["-1", "0", "1"], "低 / 中 / 高"),
        ("--mono", "黑白", "bool", False, "Monochrome"),
    ],
    "m240p": [
        ("--wb", "白平衡", "choice", WB_PRESETS, "camera = 沿用 RAW 白平衡"),
        ("--mode", "胶片模式", "choice", ["standard", "vivid", "natural", "smooth"], ""),
        ("--contrast", "对比度", "choice", ["-2", "-1", "0", "1", "2"], "仅 standard 生效"),
        ("--saturation", "饱和度", "choice", ["-2", "-1", "0", "1", "2"], "仅 standard 生效"),
        ("--enhance", "增强", "choice", ["off", "soft", "gamut"], "gamut = Display P3 宽色域"),
        ("--mono", "黑白", "bool", False, "BT.601 单色"),
    ],
    "x2d": [
        ("--look", "HNCS 预设", "choice", ["standard", "saturated", "extra_contrast", "lighten",
                                            "old_standard", "reproduction"], ""),
        ("--wb", "白平衡", "choice", ["camera", "auto"] + [f"{t}K" for t in (2850, 4000, 5200, 5600, 6500, 7500)], ""),
        ("--wb-temp", "温度微调 (K)", "float", "-800 到 +800", "Phocus 温度修正"),
        ("--wb-tint", "色调微调", "float", "-50 到 +50", "Phocus tint"),
        ("--display", "输出显示", "choice", ["sdr", "hdr"], "hdr = 16 位 HLG P3 PNG"),
    ],
    "film": [
        ("--film", "胶片", "choice", FILM_STOCKS, "44 种 FotuFilm 档案"),
        ("--medium", "成像介质", "choice", ["print", "match-film", "digital-reference", "negative"], "print = 印片匹配"),
        ("--push", "推拉冲", "float", "如 1 / -1", "档"),
        ("--expired", "过期年数", "float", "0 到 40", "模拟过期片"),
        ("--filter", "滤镜", "text", "yellow-8 等", "可留空"),
        ("--bleach", "漂白旁路", "float", "0 到 1", "保留银盐"),
        ("--frame", "画幅", "choice", ["135", "645", "half", "6x6", "6x7", "4x5"], "影响颗粒与光晕尺度"),
        ("--no-grain", "关闭颗粒", "bool", False, ""),
        ("--no-halation", "关闭光晕", "bool", False, ""),
    ],
    "arri": [
        ("--look", "Look Library", "text", "如 3110", "留空 = 仅显示变换"),
        ("--display", "输出显示", "choice", ["sdr", "hdr"], "hdr = PQ 2000 nit P3"),
        ("--arri-dir", "ARRI 资源目录", "path", "", "含 LUTs/ 与 LookLibrary/"),
    ],
    "llog": [
        ("--look", "Look 名", "text", "pure", "如 pure / cine"),
        ("--lut", "LUT 文件", "path", "", "直接指定 .cube 可覆盖 --look"),
        ("--llog-dir", "LLog 目录", "path", "", "含 L-Log .cube 的目录"),
        ("--size", "LUT 网格", "choice", ["33", "65"], ""),
    ],
    "oppo": [
        ("--look", "LMT 组", "choice", ["x9u", "x8u", "x7u"], ""),
        ("--wb", "白平衡", "choice", ["camera", "auto"] + [f"{t}K" for t in (2850, 4000, 5200, 6500)], ""),
        ("--tone", "影调", "float", "-100 到 +100", ""),
        ("--saturation", "饱和度", "float", "-100 到 +100", ""),
        ("--warmth", "冷暖", "float", "-100 到 +100", ""),
        ("--tint", "色调", "float", "-100 到 +100", ""),
        ("--display", "输出显示", "choice", ["uhdr", "sdr", "hdr"], "uhdr = Ultra HDR JPEG"),
    ],
}

ENGINE_LABEL = {
    "fuji": "富士 X100VI 虚拟传感器",
    "m9": "徕卡 M9 虚拟 CCD",
    "m10r": "徕卡 M10-R 虚拟传感器",
    "m240p": "徕卡 M (Typ 240)",
    "x2d": "哈苏 X2D II 100C HNCS",
    "film": "FotuFilm 光谱胶片",
    "arri": "ARRI LogC3",
    "llog": "徕卡 L-Log",
    "oppo": "OPPO Find X9 Ultra 大师",
}

ENGINES = list(ENGINE_PARAMS)

BG, CARD, LINE, TEXT, MUTED, ACCENT = "#eef1f6", "#ffffff", "#d8dee9", "#1c2128", "#697586", "#2f6fed"
LOG_BG = "#0f172a"


def exif_model(path: Path) -> tuple[str, str]:
    """(Make, Model) from a TIFF-based RAW header; ('','') when unavailable."""
    try:
        with open(path, "rb") as f:
            buf = f.read(400000)
        le = buf[:2] == b"II"
        e = "<" if le else ">"
        ifd = struct.unpack(e + "I", buf[4:8])[0]
        count = struct.unpack(e + "H", buf[ifd:ifd + 2])[0]
        out = {}
        for i in range(count):
            base = ifd + 2 + 12 * i
            tag, typ, cnt = struct.unpack(e + "HHI", buf[base:base + 8])
            if typ == 2 and tag in (271, 272):
                if cnt <= 4:
                    raw = buf[base + 8:base + 8 + cnt]
                else:
                    off = struct.unpack(e + "I", buf[base + 8:base + 12])[0]
                    raw = buf[off:off + cnt]
                out[tag] = raw.split(b"\x00")[0].decode("utf-8", "replace").strip()
        return out.get(271, ""), out.get(272, "")
    except Exception:
        return "", ""


def _is_number(s: str) -> bool:
    try:
        float(s)
        return True
    except (TypeError, ValueError):
        return False


def _choice_default(spec: list[str]) -> str:
    """Numeric option lists (contrast -2..+2, cce 0/1/2, ...) default to 0, not to the first entry."""
    if not spec:
        return ""
    if "0" in spec and all(_is_number(s) for s in spec):
        return "0"
    return str(spec[0])


def pick_cache_dir() -> str:
    """A writable RAW-decode cache: the requested one, then LOCALAPPDATA, temp, next to the exe."""
    forced = os.environ.get("ANYCAM_CACHE_DIR")
    if forced:
        return forced
    bases = [Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "AnyCam" / "cache",
             Path(tempfile.gettempdir()) / "AnyCam" / "cache"]
    if FROZEN:
        bases.append(Path(sys.executable).parent / "cache")
    for cand in bases:
        try:
            cand.mkdir(parents=True, exist_ok=True)
            probe = cand / ".probe"
            probe.write_bytes(b"1")
            probe.unlink()
            return str(cand)
        except OSError:
            continue
    return str(bases[0])


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.raws: list[Path] = []
        self.dcp = tk.StringVar()
        self.out_dir = tk.StringVar()
        self.out_ext = tk.StringVar(value=".jpg")
        self.engine = tk.StringVar(value="m240p")
        self.out_space = tk.StringVar(value="srgb")
        self.raw_space = tk.StringVar(value="srgb")
        self.ev = tk.StringVar(value="0")
        self.denoise = tk.StringVar(value="off")
        self.device = tk.StringVar(value="auto")
        self.half = tk.BooleanVar(value=False)
        self.nocache = tk.BooleanVar(value=False)
        self.vars: dict[str, tk.Variable] = {}
        self.proc: subprocess.Popen | None = None
        self.q: queue.Queue = queue.Queue()
        self.t0 = 0.0
        self._build_style()
        self._build_ui()
        self._on_engine_change()
        self.root.after(120, self._drain)

    # ---------------- look ----------------
    def _build_style(self):
        st = ttk.Style()
        try:
            st.theme_use("vista")
        except tk.TclError:
            pass
        st.configure(".", background=BG, foreground=TEXT, font=("Microsoft YaHei UI", 9))
        st.configure("Card.TFrame", background=CARD)
        st.configure("Card.TLabelframe", background=CARD, bordercolor=LINE, relief="solid", borderwidth=1)
        st.configure("Card.TLabelframe.Label", background=CARD, foreground=ACCENT,
                     font=("Microsoft YaHei UI", 9, "bold"))
        st.configure("TLabel", background=CARD, foreground=TEXT)
        st.configure("Hint.TLabel", background=CARD, foreground=MUTED, font=("Microsoft YaHei UI", 8))
        st.configure("Title.TLabel", background=BG, foreground=TEXT, font=("Microsoft YaHei UI", 15, "bold"))
        st.configure("Sub.TLabel", background=BG, foreground=MUTED, font=("Microsoft YaHei UI", 9))
        st.configure("TButton", padding=(10, 5))
        st.configure("Accent.TButton", padding=(16, 8), font=("Microsoft YaHei UI", 10, "bold"))
        st.configure("TCheckbutton", background=CARD)
        st.configure("TRadiobutton", background=CARD)
        st.configure("TNotebook", background=BG, borderwidth=0)
        st.configure("TNotebook.Tab", padding=(14, 6))

    def _build_ui(self):
        self.root.title(f"{APP}  {VERSION}")
        self.root.geometry("1180x780")
        self.root.minsize(1040, 660)
        self.root.configure(bg=BG)

        head = ttk.Frame(self.root, padding=(16, 12, 16, 6))
        head.pack(fill="x")
        ttk.Label(head, text=APP, style="Title.TLabel").pack(side="left")
        ttk.Label(head, text="  RealSensor → VirtualSensor · GPU 相机与胶片引擎",
                  style="Sub.TLabel").pack(side="left", pady=(6, 0))
        ttk.Button(head, text="关于与许可", command=self._show_licenses).pack(side="right", padx=(12, 0))
        self.dev_badge = ttk.Label(head, text="检测中…", style="Sub.TLabel")
        self.dev_badge.pack(side="right", pady=(6, 0))

        body = ttk.Frame(self.root, padding=(16, 4, 16, 6))
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=False, padx=(0, 12))
        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True)
        self._build_left(left)
        self._build_right(right)
        self._build_footer()

    def _show_licenses(self):
        folder = Path(__file__).resolve().parent.parent
        documents = {
            "版权与第三方声明": "NOTICE.md",
            "GNU GPL v3": "LICENSE",
            "Fotufilm 声明": "licenses/Fotufilm-NOTICE.txt",
            "Fotufilm 胶片配置": "licenses/FILM-PROFILES.txt",
            "CC BY-SA 4.0": "licenses/CC-BY-SA-4.0.txt",
            "Apache 2.0": "licenses/Apache-2.0.txt",
            "资源授权记录": "docs/资源授权.md",
        }
        dialog = tk.Toplevel(self.root)
        dialog.title(f"{APP} {VERSION} · 关于与许可")
        dialog.transient(self.root)
        dialog.configure(bg=BG)
        choice = ttk.Combobox(dialog, values=list(documents), state="readonly")
        choice.pack(fill="x", padx=16, pady=12)
        body = ScrolledText(dialog, wrap="word", width=82, height=25, padx=12, pady=10)
        body.pack(fill="both", expand=True, padx=16, pady=(0, 12))

        def display_document(event=None):
            path = folder / documents[choice.get()]
            try:
                content = path.read_text(encoding="utf-8")
            except OSError as exc:
                content = f"无法读取 {path}。\n{exc}"
            body.configure(state="normal")
            body.delete("1.0", "end")
            body.insert("1.0", content)
            body.configure(state="disabled")
            body.yview_moveto(0)

        choice.current(0)
        choice.bind("<<ComboboxSelected>>", display_document)
        dialog.bind("<Escape>", lambda event: dialog.destroy())
        display_document()

    def _scroll_host(self, parent):
        outer = ttk.Frame(parent, width=470)
        outer.pack_propagate(False)
        canvas = tk.Canvas(outer, bg=BG, highlightthickness=0, width=470)
        bar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas)
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        win = canvas.create_window((0, 0), window=inner, anchor="nw", width=470)
        canvas.configure(yscrollcommand=bar.set)
        canvas.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")

        def _wheel(ev):
            canvas.yview_scroll(int(-1 * (ev.delta / 120)), "units")
        canvas.bind_all("<MouseWheel>", _wheel)
        return outer, inner

    def _build_left(self, parent):
        outer, inner = self._scroll_host(parent)
        outer.pack(fill="both", expand=True)

        # ---- input
        f = ttk.Labelframe(inner, text=" 1 · 输入 ", style="Card.TLabelframe", padding=10)
        f.pack(fill="x", pady=(0, 10))
        row = ttk.Frame(f, style="Card.TFrame"); row.pack(fill="x")
        ttk.Button(row, text="选择 RAW…", command=self.pick_raw).pack(side="left")
        ttk.Button(row, text="清空", command=self.clear_raw).pack(side="left", padx=(6, 0))
        self.raw_info = ttk.Label(row, text="未选择", style="Hint.TLabel")
        self.raw_info.pack(side="left", padx=8)

        ttk.Label(f, text="源相机 Adobe Standard 配置 (.dcp)", style="TLabel").pack(anchor="w", pady=(8, 2))
        row = ttk.Frame(f, style="Card.TFrame"); row.pack(fill="x")
        ttk.Entry(row, textvariable=self.dcp).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="浏览…", command=self.pick_dcp).pack(side="left", padx=(6, 0))
        row2 = ttk.Frame(f, style="Card.TFrame"); row2.pack(fill="x", pady=(4, 0))
        ttk.Button(row2, text="按 RAW 自动匹配", command=self.autodetect_dcp).pack(side="left")
        self.dcp_hint = ttk.Label(row2, text="", style="Hint.TLabel")
        self.dcp_hint.pack(side="left", padx=8)

        # ---- engine
        f = ttk.Labelframe(inner, text=" 2 · 引擎 ", style="Card.TLabelframe", padding=10)
        f.pack(fill="x", pady=(0, 10))
        row = ttk.Frame(f, style="Card.TFrame"); row.pack(fill="x")
        cb = ttk.Combobox(row, textvariable=self.engine, values=ENGINES, state="readonly", width=10)
        cb.pack(side="left")
        cb.set(self.engine.get())
        cb.bind("<<ComboboxSelected>>", lambda e: self._on_engine_change())
        self.eng_desc = ttk.Label(row, text="", style="Hint.TLabel")
        self.eng_desc.pack(side="left", padx=8)
        self.param_host = ttk.Frame(f, style="Card.TFrame")
        self.param_host.pack(fill="x", pady=(8, 0))

        # ---- common
        f = ttk.Labelframe(inner, text=" 3 · 处理 ", style="Card.TLabelframe", padding=10)
        f.pack(fill="x", pady=(0, 10))
        g = ttk.Frame(f, style="Card.TFrame"); g.pack(fill="x")
        for i, (lab, var, vals) in enumerate([
            ("曝光 EV", self.ev, None),
            ("降噪", self.denoise, ["off", "low", "medium", "high"]),
            ("设备", self.device, ["auto", "cuda", "cpu"]),
            ("输出色域", self.out_space, ["srgb", "p3", "adobe"]),
        ]):
            cell = ttk.Frame(g, style="Card.TFrame")
            cell.grid(row=i // 2, column=i % 2, sticky="ew", padx=(0, 10), pady=3)
            ttk.Label(cell, text=lab, style="TLabel", width=9).pack(side="left")
            if vals:
                ttk.Combobox(cell, textvariable=var, values=vals, state="readonly", width=10).pack(side="left")
            else:
                ttk.Entry(cell, textvariable=var, width=12).pack(side="left")
        g.columnconfigure(0, weight=1); g.columnconfigure(1, weight=1)
        row = ttk.Frame(f, style="Card.TFrame"); row.pack(fill="x", pady=(6, 0))
        ttk.Checkbutton(row, text="半尺寸预览（快）", variable=self.half).pack(side="left")
        ttk.Checkbutton(row, text="不复用解码缓存", variable=self.nocache).pack(side="left", padx=12)

        # ---- output
        f = ttk.Labelframe(inner, text=" 4 · 输出 ", style="Card.TLabelframe", padding=10)
        f.pack(fill="x", pady=(0, 10))
        row = ttk.Frame(f, style="Card.TFrame"); row.pack(fill="x")
        ttk.Entry(row, textvariable=self.out_dir).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="目录…", command=self.pick_outdir).pack(side="left", padx=(6, 0))
        row = ttk.Frame(f, style="Card.TFrame"); row.pack(fill="x", pady=(6, 0))
        ttk.Label(row, text="格式", style="TLabel").pack(side="left")
        for lab, val in (("JPG 8 位", ".jpg"), ("PNG 8 位", ".png"), ("TIFF 16 位", ".tif")):
            ttk.Radiobutton(row, text=lab, value=val, variable=self.out_ext).pack(side="left", padx=(8, 0))
        ttk.Label(f, text="留空目录 = 输出到 RAW 同目录", style="Hint.TLabel").pack(anchor="w", pady=(6, 0))

    def _build_right(self, parent):
        bar = ttk.Frame(parent)
        bar.pack(fill="x")
        ttk.Label(bar, text="运行日志", style="Sub.TLabel").pack(side="left")
        ttk.Button(bar, text="清空", command=lambda: self.log.delete("1.0", "end")).pack(side="right")
        ttk.Button(bar, text="打开输出目录", command=self.open_out).pack(side="right", padx=6)

        wrap = tk.Frame(parent, bg=LOG_BG, highlightthickness=0)
        wrap.pack(fill="both", expand=True, pady=(6, 0))
        self.log = tk.Text(wrap, bg=LOG_BG, fg="#c9d4e3", insertbackground="#c9d4e3", relief="flat",
                           font=("Consolas", 9), wrap="word", padx=12, pady=10)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=sb.set)
        self.log.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.log.tag_configure("cmd", foreground="#7dd3fc")
        self.log.tag_configure("ok", foreground="#6ee7b7")
        self.log.tag_configure("err", foreground="#fca5a5")
        self.log.tag_configure("dim", foreground="#64748b")

        self.preview = tk.Label(parent, bg=CARD, text="输出预览会显示在这里", fg=MUTED,
                                font=("Microsoft YaHei UI", 9), height=1)
        self.preview.pack(fill="x", pady=(8, 0))

    def _build_footer(self):
        foot = ttk.Frame(self.root, padding=(16, 6, 16, 12))
        foot.pack(fill="x")
        self.status = ttk.Label(foot, text="就绪", style="Sub.TLabel")
        self.status.pack(side="left")
        self.run_btn = ttk.Button(foot, text="开始渲染", style="Accent.TButton", command=self.start)
        self.run_btn.pack(side="right")
        self.cancel_btn = ttk.Button(foot, text="停止", command=self.stop, state="disabled")
        self.cancel_btn.pack(side="right", padx=8)

    # ---------------- engine params ----------------
    def _on_engine_change(self):
        for w in self.param_host.winfo_children():
            w.destroy()
        self.vars.clear()
        eng = self.engine.get()
        self.eng_desc.configure(text=ENGINE_LABEL.get(eng, ""))
        specs = ENGINE_PARAMS.get(eng, [])
        grid = ttk.Frame(self.param_host, style="Card.TFrame")
        grid.pack(fill="x")
        for i, (arg, label, kind, spec, hint) in enumerate(specs):
            r, c = divmod(i, 2)
            cell = ttk.Frame(grid, style="Card.TFrame")
            cell.grid(row=r, column=c, sticky="w", padx=(0, 12), pady=2)
            ttk.Label(cell, text=label, style="TLabel", width=11).pack(side="left")
            if kind == "bool":
                var = tk.BooleanVar(value=bool(spec))
                ttk.Checkbutton(cell, variable=var).pack(side="left")
            elif kind == "choice":
                var = tk.StringVar(value=_choice_default(spec))
                ttk.Combobox(cell, textvariable=var, values=spec, state="readonly", width=16).pack(side="left")
            elif kind == "path":
                var = tk.StringVar(value="")
                ttk.Entry(cell, textvariable=var, width=13).pack(side="left")
                ttk.Button(cell, text="…", width=2,
                           command=lambda v=var: self._pick_path(v)).pack(side="left")
            else:
                var = tk.StringVar(value="0" if kind in ("float", "int") else "")
                ttk.Entry(cell, textvariable=var, width=18).pack(side="left")
            self.vars[arg] = var

    def _pick_path(self, var: tk.StringVar):
        p = filedialog.askdirectory()
        if p:
            var.set(p)

    # ---------------- selection helpers ----------------
    def pick_raw(self):
        files = filedialog.askopenfilenames(
            title="选择 RAW 文件",
            filetypes=[("RAW 文件", " ".join("*" + s for s in RAW_SUFFIXES)), ("所有文件", "*.*")])
        if not files:
            return
        self.raws = [Path(f) for f in files]
        make, model = exif_model(self.raws[0])
        text = f"{len(self.raws)} 个文件" if len(self.raws) > 1 else self.raws[0].name
        if model:
            text += f"　[{make} {model}]".replace("  ", " ")
        self.raw_info.configure(text=text)
        if not self.out_dir.get():
            self.out_dir.set(str(self.raws[0].parent))
        self.log_write(f"已选择 {len(self.raws)} 个 RAW\n", "dim")
        for r in self.raws[:8]:
            self.log_write(f"  {r}\n", "dim")
        self.autodetect_dcp(silent=True)

    def clear_raw(self):
        self.raws = []
        self.raw_info.configure(text="未选择")

    def pick_dcp(self):
        base = ADOBE_DEFAULT if ADOBE_DEFAULT.exists() else Path.home()
        p = filedialog.askopenfilename(title="选择源相机 Adobe Standard .dcp",
                                       initialdir=str(base), filetypes=[("DCP 配置", "*.dcp")])
        if p:
            self.dcp.set(p)

    def pick_outdir(self):
        p = filedialog.askdirectory()
        if p:
            self.out_dir.set(p)

    def autodetect_dcp(self, silent=False):
        if not self.raws:
            if not silent:
                messagebox.showinfo(APP, "先选 RAW，再自动匹配。")
            return
        make, model = exif_model(self.raws[0])
        if not model:
            self.dcp_hint.configure(text="读不到 EXIF 机型")
            return
        folder = Path(os.environ.get("ANYCAM_ADOBE_DIR") or ADOBE_DEFAULT)
        if not folder.exists():
            self.dcp_hint.configure(text="找不到 Adobe 配置目录")
            return
        want = f"{make} {model} Adobe Standard.dcp".replace("  ", " ").strip()
        cands = list(folder.glob("*.dcp"))
        hit = [c for c in cands if c.name.lower() == want.lower()]
        if not hit:
            key = model.split()[0].lower() if model else ""
            hit = [c for c in cands if key and key in c.name.lower()][:5]
        if hit:
            self.dcp.set(str(hit[0]))
            self.dcp_hint.configure(text=f"已匹配 {hit[0].name}")
            self.log_write(f"源配置匹配: {hit[0].name}\n", "dim")
        else:
            self.dcp_hint.configure(text=f"库中没有 {make} {model} 的配置")
            self.log_write(f"未找到 {make} {model} 的 Adobe Standard 配置\n", "err")

    # ---------------- run ----------------
    def _argv(self) -> list[str]:
        a = [self.engine.get(), "--raw", str(self.raws[0])]
        if self.dcp.get().strip():
            a += ["--dcp", self.dcp.get().strip()]
        for arg, var in self.vars.items():
            val = var.get()
            if isinstance(val, bool):
                if val:
                    a.append(arg)
                continue
            val = str(val).strip()
            if not val or val in ("0", "0.0") and arg in ("--ev", "--push", "--expired", "--bleach",
                                                         "--wb-temp", "--wb-tint", "--highlight",
                                                         "--shadow", "--color", "--contrast",
                                                         "--saturation"):
                continue
            a += [arg, val]
        if self.ev.get().strip() not in ("", "0"):
            a += ["--ev", self.ev.get().strip()]
        if self.denoise.get() != "off":
            a += ["--denoise", self.denoise.get()]
        if self.out_space.get() != "srgb":
            a += ["--out-space", self.out_space.get()]
        if self.device.get() != "auto":
            a += ["--device", self.device.get()]
        if self.half.get():
            a.append("--half-size")
        if self.nocache.get():
            a.append("--no-raw-cache")
        return a

    def _child_cmd(self, argv: list[str]) -> list[str]:
        if FROZEN:
            return [sys.executable, "--cli"] + argv
        return [sys.executable, "-m", "anycam"] + argv

    def _out_path(self, raw: Path) -> Path:
        ext = self.out_ext.get()
        base = f"{raw.stem}_{self.engine.get()}"
        folder = Path(self.out_dir.get()) if self.out_dir.get().strip() else raw.parent
        return folder / f"{base}{ext}"

    def _preflight(self) -> str | None:
        """Prove the output folder is writable *before* spending a render on it."""
        folder = Path(self.out_dir.get()).expanduser() if self.out_dir.get().strip() else self.raws[0].parent
        try:
            folder.mkdir(parents=True, exist_ok=True)
            probe = folder / ".anycam_write_test"
            probe.write_bytes(b"1")
            probe.unlink()
        except OSError as exc:
            return (f"输出目录无法写入：\n{folder}\n\n{exc}\n\n"
                    f"请换一个目录（例如「文档」、「桌面」或 RAW 所在目录）。")
        return None

    def start(self):
        if not self.raws:
            messagebox.showwarning(APP, "先选择至少一个 RAW 文件。")
            return
        if not self.dcp.get().strip():
            messagebox.showwarning(APP, "缺少源相机的 Adobe Standard .dcp。\n点击「按 RAW 自动匹配」或手动选择。")
            return
        problem = self._preflight()
        if problem:
            self.log_write("✗ " + problem.replace("\n\n", "\n") + "\n", "err")
            messagebox.showerror(APP, problem)
            return
        self.run_btn.configure(state="disabled")
        self.cancel_btn.configure(state="normal")
        self.t0 = time.perf_counter()
        threading.Thread(target=self._worker, daemon=True).start()

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            self.log_write("\n已请求停止\n", "err")

    def _worker(self):
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        env.setdefault("ANYCAM_CACHE_DIR", pick_cache_dir())
        env.setdefault("ANYCAM_ADOBE_DIR", str(ADOBE_DEFAULT))
        total = len(self.raws)
        ok = 0
        self.q.put(("log", f"缓存目录: {env['ANYCAM_CACHE_DIR']}\n", "dim"))
        for i, raw in enumerate(self.raws, 1):
            argv = self._argv()
            argv[2] = str(raw)
            out = self._out_path(raw)
            argv += ["--out", str(out)]
            self.q.put(("log", f"\n[{i}/{total}] {raw.name}\n", "cmd"))
            self.q.put(("log", "  " + " ".join(argv) + "\n", "dim"))
            t = time.perf_counter()
            denied = False
            try:
                self.proc = subprocess.Popen(self._child_cmd(argv), stdout=subprocess.PIPE,
                                             stderr=subprocess.STDOUT, env=env, cwd=str(Path.cwd()),
                                             text=True, encoding="utf-8", errors="replace",
                                             creationflags=CREATE_NO_WINDOW)
                for line in self.proc.stdout:
                    if "PermissionError" in line or "Access is denied" in line:
                        denied = True
                    self.q.put(("log", "  " + line, None))
                rc = self.proc.wait()
            except Exception as exc:  # noqa: BLE001
                self.q.put(("log", f"  启动失败: {exc}\n", "err"))
                rc = -1
            if rc == 0 and out.exists():
                ok += 1
                mb = out.stat().st_size / 1048576
                self.q.put(("log", f"  ✓ 完成 {out.name}  {mb:.1f} MB  {time.perf_counter() - t:.1f}s\n", "ok"))
                self.q.put(("preview_path", out))
            else:
                self.q.put(("log", f"  ✗ 失败（退出码 {rc}）\n", "err"))
                if denied:
                    self.q.put(("log", "  ⚠ 输出目录不可写：请在「4 · 输出」里换一个目录"
                                        "（例如 RAW 所在目录、桌面或文档），或检查该文件是否被其它程序占用。\n", "err"))
        self.q.put(("done", (ok, total, time.perf_counter() - self.t0)))

    def _drain(self):
        try:
            while True:
                kind, *payload = self.q.get_nowait()
                if kind == "log":
                    self.log_write(payload[0], payload[1] if len(payload) > 1 else None)
                elif kind == "preview_path":
                    self._show_preview(payload[0])
                elif kind == "done":
                    ok, total, secs = payload[0]
                    self.run_btn.configure(state="normal")
                    self.cancel_btn.configure(state="disabled")
                    self.status.configure(text=f"完成 {ok}/{total}　总耗时 {secs:.1f}s")
                    self.log_write(f"\n=== 完成 {ok}/{total}，耗时 {secs:.1f}s ===\n", "ok")
        except queue.Empty:
            pass
        self.root.after(120, self._drain)

    def _show_preview(self, path: Path):
        try:
            from PIL import Image, ImageTk
            im = Image.open(path)
            im.thumbnail((760, 190))
            self._tkimg = ImageTk.PhotoImage(im)
            self.preview.configure(image=self._tkimg, text="", height=im.size[1])
        except Exception:
            self.preview.configure(text=f"已生成 {path.name}", image="", height=1)

    def log_write(self, text: str, tag: str | None = None):
        self.log.insert("end", text, tag or ())
        self.log.see("end")

    def open_out(self):
        folder = self.out_dir.get().strip() or (str(self.raws[0].parent) if self.raws else "")
        if not folder:
            return
        try:
            os.startfile(folder)  # noqa: S606
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP, str(exc))


def probe_device() -> str:
    try:
        import torch
        if torch.cuda.is_available():
            return f"CUDA · {torch.cuda.get_device_name(0)}"
        return "CPU（未检测到 CUDA）"
    except Exception:
        return "设备未知"


def _icon_path() -> Path | None:
    """anycam.ico next to the bundle (frozen) or beside the package (dev)."""
    roots = [Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)),
             Path(__file__).resolve().parent.parent,
             Path(sys.executable).parent]
    for base in roots:
        cand = base / "anycam.ico"
        if cand.exists():
            return cand
    return None


def _claim_taskbar_identity():
    """Without an explicit AppUserModelID the taskbar groups us under python/Tk and shows its icon."""
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AnyCam.Studio.1.4")
    except Exception:
        pass


def main() -> int:
    _claim_taskbar_identity()
    root = tk.Tk()
    ico = _icon_path()
    if ico is not None:
        try:
            root.iconbitmap(default=str(ico))
        except tk.TclError:
            pass
    app = App(root)

    def _probe():
        name = probe_device()
        root.after(0, lambda: app.dev_badge.configure(text=name))
    if not FROZEN:
        threading.Thread(target=_probe, daemon=True).start()
    else:
        app.dev_badge.configure(text="CUDA（按需加载）")
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
