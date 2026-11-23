"""Regenerate docs/screenshots/*.png from a demo folder of empty placeholder files.

Run:  python scripts\\screenshots.py [demo_root]
The demo folder is created, scanned and removed again; nothing else is touched or deleted.
"""
import os
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from cleanbuster import gui  # noqa: E402

DEMO = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.splitdrive(ROOT)[0] + "\\", "CleanBusterDemo")
OUT = os.path.join(ROOT, "docs", "screenshots")
FILES = [  # (relative path, MB, days since last use)
    (r"Videos\Family trip 2023.mp4", 4200, 400),
    (r"Downloads\Win11_24H2_English_x64.iso", 5800, 300),
    (r"VMs\Ubuntu Dev\Ubuntu Dev.vmdk", 9100, 120),
    (r"Games\SteamLibrary\steamapps\common\Space Rally\content\world.pak", 6300, 60),
    (r"Downloads\Blender-4.2-windows-x64.msi", 380, 220),
    (r"Projects\website\.git\objects\pack\pack-7f3a.pack", 1400, 30),
    (r"Projects\ai\models\checkpoints\sdxl_base.safetensors", 6900, 200),
    (r"Documents\Backups\phone-backup-2024.zip", 2600, 500),
    (r"Downloads\old-photos.rar", 1100, 700),
    (r"Projects\film\edit_final.drp", 650, 90),
]


def pump(app, n=25):
    for _ in range(n):
        app.processEvents()


def main():
    shutil.rmtree(DEMO, ignore_errors=True)
    for rel, mb, age in FILES:
        p = os.path.join(DEMO, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.truncate(mb * 1024 * 1024)  # sparse placeholder, uses no real disk space
        t = time.time() - age * 86400
        os.utime(p, (t, t))
    os.makedirs(OUT, exist_ok=True)

    app = QApplication(sys.argv)
    gui.apply_theme(app)
    win = gui.MainWindow()
    win.resize(1320, 840)
    win.show()

    def wait(cond, timeout=300):
        t0 = time.time()
        while not cond() and time.time() - t0 < timeout:
            app.processEvents()
            time.sleep(0.05)
        pump(app)

    win.go("junk", autoscan=True)
    wait(lambda: win.junk.data is not None)
    win.grab().save(os.path.join(OUT, "junk.png"))

    win.go("large")
    win.large.scope.insertItem(win.large.scope.count() - 1, DEMO, DEMO)
    win.large.scope.setCurrentIndex(win.large.scope.count() - 2)
    win.large.f_min.setCurrentIndex(0)
    win.scan_storage()
    wait(lambda: win.storage is not None and win.storage_runner is None)
    rows = win.large.model.rows
    win.large.model.set_checked_rows([r for r in rows if r["impact"]["level"] == "safe"], True)
    win.large.update_selection()
    pump(app)
    win.grab().save(os.path.join(OUT, "large-files.png"))

    win.go("old")
    pump(app)
    win.grab().save(os.path.join(OUT, "unused-files.png"))

    target = next(r for r in rows if r["name"].endswith(".pak"))

    def snap():
        dlg = QApplication.activeModalWidget()
        if not dlg:
            return QTimer.singleShot(100, snap)
        pump(app, 5)
        dlg.grab().save(os.path.join(OUT, "impact-info.png"))
        dlg.accept()

    QTimer.singleShot(300, snap)
    win.large.show_info(target)

    shutil.rmtree(DEMO, ignore_errors=True)
    print("saved to", OUT)


if __name__ == "__main__":
    main()
