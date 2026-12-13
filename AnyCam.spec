# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec: AnyCam Studio (onedir, windowed, CUDA torch bundled).

Build:  .venv\Scripts\python.exe -m PyInstaller AnyCam.spec --noconfirm --clean
"""
from PyInstaller.utils.hooks import collect_dynamic_libs, collect_submodules

# `assets/` sits next to the package, and the engines resolve it as
# Path(__file__).parent.parent.parent / "assets" -> sys._MEIPASS/assets when frozen.
datas = [
    ("assets", "assets"),
    ("anycam.ico", "."),
    ("LICENSE", "."),
    ("NOTICE.md", "."),
    ("licenses", "licenses"),
    ("docs/资源授权.md", "docs"),
]

binaries = collect_dynamic_libs("torch") + collect_dynamic_libs("rawpy")

hiddenimports = collect_submodules("anycam") + [
    "PIL.ImageTk",
    "rawpy",
    "tifffile",
    "threadpoolctl",
]

excludes = [
    # not needed for rendering; keeps the bundle small and build deterministic
    "cv2",                    # only the optional --bokeh depth preview uses it
    "depth_pro_2",            # optional Depth Pro 2 weights, not shipped
    "matplotlib", "scipy", "pandas", "IPython", "pytest", "notebook",
    "torchvision", "torchaudio", "torch.utils.tensorboard", "torch.utils.bottleneck",
    "torch.onnx", "torch.test", "torch.include",
    "tkinter.test",
    # NOTE: do not exclude unittest/test — torch.utils._config_module imports unittest
]

a = Analysis(
    ["AnyCamGUI.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AnyCam",
    icon="anycam.ico",
    version="version_info.txt",
    manifest="anycam.manifest",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,          # windowed: the GUI child process gets pipes, not a console
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="AnyCam",
)
