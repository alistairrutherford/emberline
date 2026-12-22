# PyInstaller recipe for Emberline.app. Run it through packaging/build.sh.
import tomllib
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

root = Path(SPECPATH).parent
version = tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]

analysis = Analysis(
    [str(root / "packaging/launch.py")],
    pathex=[str(root)],
    datas=[(str(root / "emberline/shaders"), "emberline/shaders"), *collect_data_files("wgpu")],
    hiddenimports=["rendercanvas.glfw", "sounddevice"],
    excludes=["tkinter", "pytest", "IPython", "PIL", "matplotlib"],
)
program = EXE(
    PYZ(analysis.pure), analysis.scripts, exclude_binaries=True, name="Emberline", console=False
)
folder = COLLECT(program, analysis.binaries, analysis.datas, name="Emberline")
app = BUNDLE(
    folder,
    name="Emberline.app",
    icon=str(root / "build/Emberline.icns"),
    bundle_identifier="local.emberline.game",
    version=version,
    info_plist={
        "NSHighResolutionCapable": True,
        "LSApplicationCategoryType": "public.app-category.arcade-games",
    },
)
