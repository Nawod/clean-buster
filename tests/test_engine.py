import os
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cleanbuster import engine, apps, impact  # noqa: E402


def touch(path, size=10, age_h=0):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"x" * size)
    if age_h:
        t = time.time() - age_h * 3600
        os.utime(path, (t, t))


class JunkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="dt_")
        self.base = os.path.join(self.tmp, "cache")
        self.outside = os.path.join(self.tmp, "precious")
        touch(os.path.join(self.base, "a.tmp"), 100, age_h=48)
        touch(os.path.join(self.base, "sub", "b.tmp"), 200, age_h=48)
        touch(os.path.join(self.base, "fresh.tmp"), 50)            # too new
        touch(os.path.join(self.outside, "keep.txt"), 999)
        # junction inside the cache pointing at precious data: must never be followed
        subprocess.run(["cmd", "/c", "mklink", "/J", os.path.join(self.base, "link"), self.outside],
                       capture_output=True)
        self.rule = dict(id="t", name="t", group="g", desc="", paths=[self.base], pattern="*",
                         min_age_h=24, admin=False, default=True, special=None)

    def test_scan_and_clean_stays_inside_base(self):
        job = engine.Job("x")
        res = engine.scan_junk(job, [self.rule])
        cat = res["categories"][0]
        self.assertEqual(cat["count"], 2)
        self.assertEqual(cat["size"], 300)
        r = engine.clean_junk(engine.Job("y"), ["t"])
        self.assertEqual(r["freed"], 300)
        self.assertTrue(os.path.exists(os.path.join(self.base, "fresh.tmp")))
        self.assertTrue(os.path.exists(os.path.join(self.outside, "keep.txt")), "junction target was touched!")
        self.assertTrue(os.path.isdir(self.base), "base folder itself must remain")
        self.assertFalse(os.path.exists(os.path.join(self.base, "sub")), "empty subfolder pruned")

    def test_unknown_ids_do_nothing(self):
        engine.scan_junk(engine.Job("x"), [self.rule])
        r = engine.clean_junk(engine.Job("y"), ["does_not_exist"])
        self.assertEqual(r["freed"], 0)


class FileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="dt_")
        touch(os.path.join(self.tmp, "big.bin"), 3 * 1024 * 1024)
        touch(os.path.join(self.tmp, "small.txt"), 10)
        touch(os.path.join(self.tmp, "deep", "video.mp4"), 2 * 1024 * 1024)

    def test_scan_finds_large_files(self):
        res = engine.scan_storage(engine.Job("s"), [self.tmp], min_size=1024 * 1024)
        names = sorted(i["name"] for i in res["items"])
        self.assertEqual(names, ["big.bin", "video.mp4"])
        self.assertEqual(res["items"][0]["name"], "big.bin")  # sorted by size desc
        self.assertEqual(res["items"][1]["type"], "Video")

    def test_delete_permanent_and_recycle(self):
        res = engine.scan_storage(engine.Job("s"), [self.tmp], min_size=1024 * 1024)
        ids = {i["name"]: i["id"] for i in res["items"]}
        r = engine.delete_files(engine.Job("d"), [ids["big.bin"]], recycle=False)
        self.assertEqual(r["done"], [ids["big.bin"]])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "big.bin")))
        r = engine.delete_files(engine.Job("d"), [ids["video.mp4"]], recycle=True)
        self.assertEqual(r["done"], [ids["video.mp4"]])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "deep", "video.mp4")))
        # ids already used / never scanned are rejected
        r = engine.delete_files(engine.Job("d"), ["f999"], recycle=False)
        self.assertEqual(len(r["failed"]), 1)

    def test_protected_paths(self):
        self.assertTrue(engine.is_protected(os.path.join(os.environ["WINDIR"], "System32", "kernel32.dll")))
        self.assertTrue(engine.is_protected(os.path.join(os.environ["ProgramFiles"], "x", "y.exe")))
        self.assertTrue(engine.is_protected(r"C:\pagefile.sys"))
        self.assertFalse(engine.is_protected(os.path.join(self.tmp, "big.bin")))


class AppsTests(unittest.TestCase):
    def test_split_command(self):
        self.assertEqual(apps._split_command(r'"C:\A B\unins000.exe" /S'), (r"C:\A B\unins000.exe", "/S"))
        self.assertEqual(apps._split_command("MsiExec.exe /I{ABC}"), ("MsiExec.exe", "/I{ABC}"))
        self.assertEqual(apps._split_command(r"C:\Prog\u.exe --remove"), (r"C:\Prog\u.exe", "--remove"))

    def test_scan_apps_runs(self):
        res = apps.scan_apps(engine.Job("a"))
        self.assertGreater(len(res["items"]), 0)


class ImpactTests(unittest.TestCase):
    def lvl(self, path, ext, ftype="Other"):
        return impact.assess(path, ext, ftype)["level"]

    def test_verdicts(self):
        home, local = os.environ["USERPROFILE"], os.environ["LOCALAPPDATA"]
        self.assertEqual(self.lvl(home + r"\Downloads\setup.exe", "exe", "Installers"), "safe")
        self.assertEqual(self.lvl(home + r"\Videos\trip.mp4", "mp4", "Video"), "caution")
        self.assertEqual(self.lvl(local + r"\Packages\CanonicalGroupLimited.Ubuntu\LocalState\ext4.vhdx", "vhdx"), "risky")
        self.assertEqual(self.lvl(r"D:\VMs\win.vmdk", "vmdk"), "risky")
        self.assertEqual(self.lvl(r"D:\code\x\.git\objects\pack\p.pack", "pack"), "risky")
        self.assertEqual(self.lvl(r"D:\SteamLibrary\steamapps\common\Game\data.pak", "pak"), "risky")
        self.assertEqual(self.lvl(local + r"\Temp\a.bin", "bin"), "safe")
        # a folder merely *named* Temp is not the system temp folder
        self.assertNotEqual(impact.assess(r"D:\Projects\Temp\clip.mp4", "mp4", "Video")["title"], "Temporary or log file")

    def test_cloud_warning(self):
        r = impact.assess(r"G:\My Drive\clip.mp4", "mp4", "Video", virtual_drive=True)
        self.assertTrue(any("cloud" in e for e in r["effects"]))

    def test_scan_attaches_impact(self):
        tmp = tempfile.mkdtemp(prefix="dt_")
        touch(os.path.join(tmp, "big.vmdk"), 2 * 1024 * 1024)
        res = engine.scan_storage(engine.Job("s"), [tmp], min_size=1024 * 1024)
        self.assertEqual(res["items"][0]["impact"]["level"], "risky")


if __name__ == "__main__":
    unittest.main(verbosity=2)
