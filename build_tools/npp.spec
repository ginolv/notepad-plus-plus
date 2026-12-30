# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build spec for notepad-plus-plus (M9 distribution).

Builds an ``--onedir`` bundle so the app ships as a self-contained directory
(``dist/notepad-plus-plus/``) with the ``npp`` executable -- the only shape that works unchanged
across Linux / macOS / Windows and that AppImage / .deb / .dmg / .msi wrappers
can each consume.  Invoke via ``make release``.

Data layout inside the bundle:
  * ``npp_resources/`` -- runtime assets (app icon) resolved by
    ``npp.app.application_icon`` through ``sys._MEIPASS``.
"""
import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

# ``SPECPATH`` is the directory holding the spec (build_tools/); the project
# root is its parent.  All paths below are absolute so the build is CWD-independent.
ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

# QScintilla is a compiled extension imported through ``npp.qt``; the stock
# hook-PyQt6.Qsci handles the binary, but we pin it explicitly so a future
# refactor of ``npp.qt`` cannot silently drop it from the bundle.
hiddenimports = [
    "PyQt6.Qsci",
    "PyQt6.QtSvg",
]

# Runtime resources bundled under ``npp_resources`` (see npp/app.py).
# ``application_icon`` prefers ``npp-256.png`` first, so bundle that size.
datas = [
    (os.path.join(ROOT, "build_tools", "icon", "npp-256.png"), "npp_resources"),
    (os.path.join(ROOT, "build_tools", "icon", "npp.png"), "npp_resources"),
]

a = Analysis(
    [os.path.join(ROOT, "run.py")],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Never drag in heavyweight Qt modules the app does not use.
        "PyQt6.QtWebEngineCore",
        "PyQt6.QtWebEngineWidgets",
        "PyQt6.QtQuick",
        "PyQt6.QtQml",
        "PyQt6.QtMultimedia",
        "PyQt6.QtPdf",
        "PyQt6.Qt3DCore",
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="npp",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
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
    name="notepad-plus-plus",
)
