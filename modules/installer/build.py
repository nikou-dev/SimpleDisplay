"""Builds dist/SimpleDisplay-Setup.exe. The steps are in README.md."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))
from modules.core.version import VERSION  # noqa: E402

DIST = ROOT / "dist"
APP = DIST / "SimpleDisplay"
ICON = ROOT / "modules" / "assets" / "icon.ico"
UNUSED = ("PySide6.QtQml", "PySide6.QtOpenGL", "PySide6.QtQuick", "PySide6.QtPdf", "numpy", "PIL", "tkinter")


def find_makensis():
    """The one that is installed, or the copy that Electron Builder keeps."""
    cache = Path(os.environ.get("LOCALAPPDATA", ""), "electron-builder", "Cache", "nsis")
    places = (Path(shutil.which("makensis") or "-"),
              Path(os.environ.get("ProgramFiles(x86)", ""), "NSIS", "makensis.exe"),
              *sorted(cache.glob("nsis-3*/makensis.exe"), reverse=True))
    return next((place for place in places if place.exists()), None)


def main():
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN",
                    "--windowed", "--name", "SimpleDisplay", "--icon", ICON,
                    "--add-data", f"{ROOT / 'modules' / 'assets'}{os.pathsep}modules/assets",
                    *(arg for name in UNUSED for arg in ("--exclude-module", name)), "--distpath", DIST,
                    "--workpath", DIST / "build", "--specpath", DIST / "build", ROOT / "simpledisplay.py"],
                   check=True, cwd=ROOT)
    print(f"Built {APP}")

    makensis = find_makensis()
    if not makensis:
        sys.exit("The app is built, but not the installer: that needs NSIS from https://nsis.sourceforge.io/Download")
    setup = DIST / "SimpleDisplay-Setup.exe"
    subprocess.run([makensis, "-V2", f"-DVERSION={VERSION}", f"-DAPP={APP}", f"-DICON={ICON}",
                    f"-DOUTPUT={setup}", HERE / "installer.nsi"], check=True)
    print(f"Built {setup}")


if __name__ == "__main__":
    main()
