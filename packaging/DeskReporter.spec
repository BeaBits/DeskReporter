# PyInstaller spec for DeskReporter.exe: one file, no console window.
# Build from the repository root:  pyinstaller packaging/DeskReporter.spec
from pathlib import Path

ROOT = Path(SPECPATH).parent
PKG = ROOT / "src" / "deskreporter"

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT / "src")],
    datas=[
        (str(PKG / "default_config.toml"), "deskreporter"),
        (str(PKG / "icons"), "deskreporter/icons"),
    ],
    hiddenimports=[
        "deskreporter.reporter.tab",
        "deskreporter.viewer.tab",
        "deskreporter.statistics.tab",
    ],
    excludes=["pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name="DeskReporter",
    icon=str(PKG / "icons" / "deskreporter.ico"),
    version=str(ROOT / "packaging" / "version_info.txt"),
    console=False,
    upx=False,
)
