# -*- mode: python ; coding: utf-8 -*-
import os
import PySide6

PROJECT_ROOT = os.path.abspath(SPECPATH)
PYSIDE6_DIR = os.path.dirname(PySide6.__file__)

lazer_lib_dir = os.path.join(PROJECT_ROOT, "lazer_reader", "lib")
lazer_datas = [
    (os.path.join(lazer_lib_dir, fn), "lazer_reader")
    for fn in os.listdir(lazer_lib_dir)
    if os.path.isfile(os.path.join(lazer_lib_dir, fn))
]

assets_dir = os.path.join(PROJECT_ROOT, "assets")
asset_datas = [
    (os.path.join(assets_dir, fn), "assets")
    for fn in ("app_icon.ico", "app_icon.png", "chevron_down.png", "alignment_lab_logo.png")
    if os.path.isfile(os.path.join(assets_dir, fn))
]

qt_binaries = []
mm_dir = os.path.join(PYSIDE6_DIR, "plugins", "multimedia")
if os.path.isdir(mm_dir):
    for fn in os.listdir(mm_dir):
        if fn.lower().endswith(".dll"):
            qt_binaries.append((os.path.join(mm_dir, fn), os.path.join("PySide6", "plugins", "multimedia")))

for fn in os.listdir(PYSIDE6_DIR):
    low = fn.lower()
    if low.endswith(".dll") and low.startswith(("avcodec", "avformat", "avutil", "swresample", "swscale")):
        qt_binaries.append((os.path.join(PYSIDE6_DIR, fn), "PySide6"))

excludes = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets",
    "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.Qt3DInput", "PySide6.Qt3DLogic", "PySide6.Qt3DExtras",
    "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtGraphs",
    "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
    "PySide6.QtSvg", "PySide6.QtSvgWidgets", "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets",
    "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtLocation", "PySide6.QtPositioning",
    "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtBluetooth", "PySide6.QtNfc",
    "PySide6.QtRemoteObjects", "PySide6.QtScxml", "PySide6.QtStateMachine",
    "PySide6.QtWebChannel", "PySide6.QtWebSockets",
    "numpy", "sympy", "weasyprint", "playwright", "imageio_ffmpeg", "unittest", "pydoc",
]

a = Analysis(
    [os.path.join(PROJECT_ROOT, "src", "main.py")],
    pathex=[os.path.join(PROJECT_ROOT, "src")],
    binaries=qt_binaries,
    datas=lazer_datas + asset_datas,
    hiddenimports=["PIL.ImageFilter", "PIL.Image"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

splash = Splash(
    os.path.join(PROJECT_ROOT, "assets", "splash.png"),
    binaries=a.binaries,
    datas=a.datas,
    text_pos=None,
    minify_script=True,
    always_on_top=True,
)

exe = EXE(
    pyz,
    a.scripts,
    splash,
    splash.binaries,
    a.binaries,
    a.datas,
    [],
    name="OsuMusicPlayer",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(PROJECT_ROOT, "assets", "app_icon.ico"),
)
