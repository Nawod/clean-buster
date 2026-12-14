"""Regenerate docs/screenshots/*.png from a demo folder of empty placeholder files and made-up programs.

Run:  python scripts\\screenshots.py [demo_root]
The demo folder is created, scanned and removed again; nothing else is touched or deleted.
"""
import ctypes
import msvcrt
import os
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from cleanbuster import engine, finder, gui, memory, settings  # noqa: E402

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
    (r"Projects\website\package.json", 0, 200),
    (r"Projects\website\node_modules\packages.js", 780, 200),
    (r"Projects\website\.next\cache.js", 1300, 200),
    (r"Projects\shop\package.json", 0, 150),
    (r"Projects\shop\node_modules\packages.js", 610, 150),
    (r"Temp\render-cache.bin", 1250, 12),
]
GB = 1024 ** 3


def demo_memory(job=None):
    day = time.time() - 86400
    rows = [("Web Browser", "open", 2.9, 41, 3, []), ("Code Editor", "open", 1.1, 14, 1, []),
            ("Node.js JavaScript Runtime", "background", .62, 9, 0, ["Code Editor"]), ("Chat", "background", .41, 6, 0, []),
            ("Node.js JavaScript Runtime", "leftover", .38, 3, 0, []), ("Cloud Drive", "background", .17, 5, 0, []),
            ("Python", "leftover", .12, 1, 0, []), ("Music Player", "background", .11, 4, 0, [])]
    groups = [dict(id=f"demo{i}", name=n, state=s, mem=int(m * GB), count=c, cpu=cpu, by=by, ports=[], protected="",
                   exe="", detail=n, started=day - i * 9000, procs=[]) for i, (n, s, m, c, cpu, by) in enumerate(rows)]
    return dict(groups=groups, total=16 * GB, used=int(13.4 * GB), available=int(2.6 * GB))


def demo_apps(job=None):
    old = time.time() - 300 * 86400
    return dict(prefetch=True, admin=False, items=[
        dict(id=f"demo{i}", name=n, publisher="Example Studio", version="1.0", size=s * 1024 ** 2, installed=old,
             last_used=old, last_used_source="prefetch", location="", scope="user", runtime=False)
        for i, (n, s) in enumerate([("Old Photo Editor", 1900), ("Space Rally Demo", 1400), ("PDF Converter", 320)])])


def pump(app, n=25):
    for _ in range(n):
        app.processEvents()


def main():
    if os.path.exists(DEMO):
        sys.exit(f"{DEMO} already exists. Remove it or pass another folder; this script only deletes what it created.")
    try:
        run()
    finally:
        shutil.rmtree(DEMO, ignore_errors=True)
    print("saved to", OUT)


def placeholder(path, size):
    """A file that reports `size` but takes no disk space (NTFS sparse file). Python's truncate() would write zeros."""
    k32 = ctypes.windll.kernel32
    with open(path, "wb") as f:
        handle, n = ctypes.c_void_p(msvcrt.get_osfhandle(f.fileno())), ctypes.c_ulong()
        if not (k32.DeviceIoControl(handle, 0x900C4, None, 0, None, 0, ctypes.byref(n), None)  # FSCTL_SET_SPARSE
                and k32.SetFilePointerEx(handle, ctypes.c_longlong(size), None, 0) and k32.SetEndOfFile(handle)):
            raise SystemExit("This drive has no sparse files, so the demo would fill it. Use a folder on an NTFS drive.")


def run():
    for rel, mb, age in FILES:
        p = os.path.join(DEMO, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        placeholder(p, mb * 1024 * 1024)
        t = time.time() - age * 86400
        os.utime(p, (t, t))
    os.makedirs(OUT, exist_ok=True)

    # Only demo data may appear in public screenshots, never this PC's own folders and programs.
    engine.local_roots = lambda: [DEMO]
    finder.find_app_caches = lambda *a, **k: []
    settings.custom_folders = lambda: []
    memory.snapshot = demo_memory
    memory.startup_items = lambda: []
    gui.apps.scan_apps = demo_apps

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

    win.go("suggest")
    win.suggest.scan()
    wait(lambda: win.suggest.data is not None)
    win.grab().save(os.path.join(OUT, "suggestions.png"))
    win.go("memory")
    pump(app)
    win.grab().save(os.path.join(OUT, "memory.png"))
    win.go("junk")
    pump(app)
    win.grab().save(os.path.join(OUT, "junk.png"))

    win.go("large")
    win.large.scope.insertItem(win.large.scope.count() - 1, DEMO, DEMO)
    win.large.scope.setCurrentIndex(win.large.scope.count() - 2)
    win.large.f_min.setCurrentIndex(0)
    win.storage = None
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


if __name__ == "__main__":
    main()
