"""Render the app icon to assets/icon.ico + assets/icon.png and write the Windows
version resource used by PyInstaller (build/version_info.txt)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

import cleanbuster  # noqa: E402
from cleanbuster import gui  # noqa: E402


def main():
    app = QApplication([])  # noqa: F841 (needed for QPixmap)
    os.makedirs(os.path.join(ROOT, "assets"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "build"), exist_ok=True)
    icon = gui.app_icon()
    assert icon.pixmap(256, 256).save(os.path.join(ROOT, "assets", "icon.ico"), "ICO")
    assert icon.pixmap(512, 512).save(os.path.join(ROOT, "assets", "icon.png"), "PNG")

    v = cleanbuster.__version__
    nums = ", ".join((v.split(".") + ["0", "0", "0"])[:4])
    info = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({nums}), prodvers=({nums}), mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', '{cleanbuster.__publisher__}'),
      StringStruct('FileDescription', '{cleanbuster.__app_name__}'),
      StringStruct('FileVersion', '{v}'),
      StringStruct('InternalName', 'CleanBuster'),
      StringStruct('LegalCopyright', 'Copyright (C) {cleanbuster.__publisher__}. GPL-3.0 license.'),
      StringStruct('OriginalFilename', 'CleanBuster.exe'),
      StringStruct('ProductName', '{cleanbuster.__app_name__}'),
      StringStruct('ProductVersion', '{v}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    with open(os.path.join(ROOT, "build", "version_info.txt"), "w", encoding="utf-8") as f:
        f.write(info)
    print(v)


if __name__ == "__main__":
    main()
