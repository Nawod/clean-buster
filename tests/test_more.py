"""Tests for the finder, suggestions, memory and startup parts. Uses only dummy files and dummy processes."""
import os
import subprocess
import sys
import tempfile
import time
import unittest
import winreg

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import psutil  # noqa: E402

from cleanbuster import engine, finder, memory, settings, suggest  # noqa: E402
from tests.test_engine import touch  # noqa: E402

MB = 1024 ** 2


def junction(link, target):
    subprocess.run(["cmd", "/c", "mklink", "/J", link, target], capture_output=True, check=True)


class FinderTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="cb_")
        self.config = os.environ.get("CLEANBUSTER_CONFIG")
        os.environ["CLEANBUSTER_CONFIG"] = os.path.join(self.root, "_config")

    def tearDown(self):
        os.environ.pop("CLEANBUSTER_CONFIG")
        if self.config:
            os.environ["CLEANBUSTER_CONFIG"] = self.config

    def p(self, *parts):
        return os.path.join(self.root, *parts)

    def find(self):
        return {os.path.relpath(r["meta"]["path"], self.root): r for r in finder.find_on_drives([self.root])
                if r["meta"]["kind"] != "testcache"}

    def test_recognises_by_name_and_neighbours(self):
        touch(self.p("tool", "Temp", "a.bin"))
        touch(self.p("site", "package.json"))
        touch(self.p("site", "node_modules", "x", "i.js"))
        touch(self.p("site", ".next", "b.js"))
        touch(self.p("py", "requirements.txt"))
        touch(self.p("py", ".venv", "pyvenv.cfg"))
        # things that must not be offered
        touch(self.p("notes", "node_modules", "mine.txt"))          # no package.json next to it
        touch(self.p("work", "tmp", "package.json"))                # a project that happens to be called tmp
        touch(self.p(".claude", "skills", "s", "package.json"))     # installed tool
        touch(self.p(".claude", "skills", "s", "node_modules", "x.js"))
        touch(self.p("music", "venv", "song.wav"))                  # not a Python environment
        found = self.find()
        self.assertEqual(set(found), {r"tool\Temp", r"site\node_modules", r"site\.next", r"py\.venv"})
        self.assertFalse(any(r["default"] for r in found.values()), "found folders must start unticked")

    def scan(self, rules):
        return {c["id"]: c for c in engine.scan_junk(engine.Job("s"), rules)["categories"]}

    def test_temp_folder_keeps_fresh_and_project_files(self):
        touch(self.p("Temp", "old.bin"), 2 * MB, age_h=48)
        touch(self.p("Temp", "scene_autosave.blend"), 100, age_h=48)
        touch(self.p("Temp", "new.bin"), 100)
        touch(self.p("Temp", "rewritten.bin"), 100, age_h=48)
        rule = self.find()["Temp"]
        self.assertEqual(self.scan([rule])[rule["id"]]["count"], 2)
        touch(self.p("Temp", "rewritten.bin"), 100)  # a tool writes to it between scan and clean
        engine.clean_junk(engine.Job("c"), [rule["id"]])
        self.assertEqual(sorted(os.listdir(self.p("Temp"))), ["new.bin", "rewritten.bin", "scene_autosave.blend"])

    def test_packages_removed_whole_without_following_links(self):
        touch(self.p("site", "package.json"))
        touch(self.p("site", "src", "app.js"))
        touch(self.p("shared", "lib.js"), 50)
        touch(self.p("site", "node_modules", "x", "big.js"), 2 * MB)
        junction(self.p("site", "node_modules", "linked"), self.p("shared"))
        rule = self.find()[r"site\node_modules"]
        self.assertEqual(self.scan([rule])[rule["id"]]["locked"], "")
        r = engine.clean_junk(engine.Job("c"), [rule["id"]])
        self.assertEqual(r["freed"], 2 * MB)
        self.assertFalse(os.path.exists(self.p("site", "node_modules")))
        self.assertTrue(os.path.exists(self.p("shared", "lib.js")), "link target was touched!")
        self.assertTrue(os.path.exists(self.p("site", "src", "app.js")))

    def test_project_in_use_is_locked(self):
        touch(self.p("site", "package.json"))
        touch(self.p("site", "node_modules", "x.js"), 2 * MB)
        rule = self.find()[r"site\node_modules"]
        self.assertEqual(self.scan([rule])[rule["id"]]["locked"], "")
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], cwd=self.p("site"))
        try:
            time.sleep(0.5)
            # started after the scan: cleaning must notice it too
            r = engine.clean_junk(engine.Job("c"), [rule["id"]])
            self.assertEqual(r["freed"], 0)
            self.assertTrue(os.path.exists(self.p("site", "node_modules", "x.js")))
            self.assertEqual(self.scan([rule])[rule["id"]]["locked"], "In use")
        finally:
            child.kill()
            child.wait()

    def test_custom_folders(self):
        home = os.environ["USERPROFILE"]
        for bad in ("C:\\", home, os.path.dirname(home), os.path.join(home, "Documents"), os.environ["WINDIR"],
                    self.p("missing")):
            self.assertIsNotNone(finder.check_custom(bad), bad)
        touch(self.p("odd name [1]", "x.bin"), 10, age_h=48)
        settings.set_custom_folders([self.p("odd name [1]"), "C:\\"])
        rules = finder.custom_rules()
        self.assertEqual([r["meta"]["path"] for r in rules], [self.p("odd name [1]")])
        self.assertEqual(self.scan(rules)[rules[0]["id"]]["count"], 1)

    def test_app_caches_need_two_cache_names(self):
        touch(self.p("Roaming", "SomeApp", "Cache", "a"))
        touch(self.p("Roaming", "SomeApp", "Code Cache", "a"))
        touch(self.p("Roaming", "Other", "Cache", "a"))
        rules = finder.find_app_caches([self.p("Roaming")])
        self.assertEqual([r["name"] for r in rules], ["SomeApp cache"])


class ScanIdTests(unittest.TestCase):
    def test_old_ids_never_hit_a_new_item(self):
        a, b = tempfile.mkdtemp(prefix="cb_"), tempfile.mkdtemp(prefix="cb_")
        touch(os.path.join(a, "one.bin"), 2 * MB)
        touch(os.path.join(b, "precious.bin"), 2 * MB)
        old = engine.scan_storage(engine.Job("s"), [a], min_size=MB)["items"][0]["id"]
        engine.scan_storage(engine.Job("s"), [b], min_size=MB)
        r = engine.delete_files(engine.Job("d"), [old], recycle=False)
        self.assertEqual(len(r["failed"]), 1)
        self.assertTrue(os.path.exists(os.path.join(b, "precious.bin")))


class DriveTests(unittest.TestCase):
    def test_cloud_drives_are_virtual(self):
        self.assertFalse(engine.is_virtual_device(r"\Device\HarddiskVolume4"))
        self.assertTrue(engine.is_virtual_device(r"\Device\Volume{042dcf0d-1a89-3c45-87b7-1a3469d2a54b}"))  # Google Drive
        self.assertTrue(engine.is_virtual_device(r"\??\C:\work"))  # SUBST
        system = [d for d in engine.fixed_drives() if d["system"]]
        self.assertTrue(system and not system[0]["virtual"])


class SuggestTests(unittest.TestCase):
    def test_duplicates_compare_content(self):
        d = tempfile.mkdtemp(prefix="cb_")
        body = os.urandom(8 * MB)
        middle = bytearray(body)
        middle[suggest.SPOT + 10] ^= 1  # same size, one byte different between the samples
        for name, data in (("a.bin", body), ("b.bin", body), ("c.bin", bytes(middle))):
            with open(os.path.join(d, name), "wb") as f:
                f.write(data)
        os.link(os.path.join(d, "a.bin"), os.path.join(d, "hardlink.bin"))
        items = engine.scan_storage(engine.Job("s"), [d], min_size=MB)["items"]
        maybe = suggest.find_duplicates(engine.Job("d"), items, min_size=MB)
        self.assertEqual([len(g) for g in maybe], [3])  # samples alone cannot tell c.bin apart
        groups = suggest.verify_duplicates(engine.Job("v"), items, maybe)
        names = {i["id"]: i["name"] for i in items}
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0]), 2)
        self.assertIn("b.bin", [names[x] for x in groups[0]])
        self.assertNotIn("c.bin", [names[x] for x in groups[0]])

    def test_build_ranks_and_filters(self):
        def cat(cid, size, default=True, level="safe", locked="", **meta):
            return dict(id=cid, name=cid, desc="", size=size, count=1, default=default, locked=locked, meta=meta,
                        impact=dict(level=level, effects=[]))
        junk = dict(categories=[
            cat("tmp", 100 * MB), cat("admin", 900 * MB, locked="Needs admin"),
            cat("old", 500 * MB, False, "caution", kind="packages", project="P", idle=200, path="P\\node_modules"),
            cat("active", 700 * MB, False, "caution", kind="packages", project="Q", idle=3, path="Q\\node_modules")])
        out = suggest.build(junk=junk, system=dict(hiberfil=6 * 1024 * MB))
        self.assertEqual([s["id"] for s in out], ["hibernate", "projects", "junk"])
        self.assertEqual(out[1]["extra"]["ids"], ["old"])
        self.assertEqual(out[2]["extra"]["ids"], ["tmp"])


def proc(pid, ppid, name, exe=None, started=0, **kw):
    return dict(dict(pid=pid, ppid=ppid, name=name, exe=exe or rf"D:\apps\{name}", started=started, cpu=0, mem=10,
                     cmd=[name], session=1, ports=[]), **kw)


class MemoryTests(unittest.TestCase):
    def classify(self, *procs, windows=()):
        groups = memory.classify({p["pid"]: p for p in procs}, {w: [1] for w in windows}, {999}, 1, r"c:\windows", now=100000)
        return {g["procs"][0]["pid"]: g for g in groups}

    def test_leftovers(self):
        g = self.classify(
            proc(10, 1, "node.exe"),                                     # parent gone, idle: leftover
            proc(11, 10, "esbuild.exe"),                                 # its child goes with it
            proc(20, 1, "node.exe", exe=r"D:\b\node.exe", ports=[3000]),   # answers on a port
            proc(30, 1, "python.exe", exe=r"D:\c\python.exe", cpu=50),     # working
            proc(40, 1, "node.exe", exe=r"D:\d\node.exe", started=99000),  # only just started
            proc(50, 60, "node.exe", exe=r"D:\e\node.exe"), proc(60, 1, "editor.exe"),  # parent still running
            proc(70, 1, "chat.exe"))                                     # a normal app
        self.assertEqual(g[10]["state"], "leftover")
        self.assertEqual(g[10]["count"], 2)
        for pid in (20, 30, 40, 50, 60, 70):
            self.assertEqual(g[pid]["state"], "background", pid)

    def test_reused_parent_pid_counts_as_gone(self):
        g = self.classify(proc(10, 5, "node.exe", started=10), proc(5, 1, "other.exe", started=5000))
        self.assertEqual(g[10]["state"], "leftover")

    def test_protected(self):
        g = self.classify(
            proc(10, 1, "svchost.exe", exe=r"C:\Windows\System32\svchost.exe"),
            proc(11, 1, "node.exe", exe=r"D:\s\node.exe", session=0),
            dict(proc(12, 1, "secret.exe"), exe=""),
            proc(13, 1, "nv.exe", exe=r"C:\Program Files\NVIDIA Corporation\nv.exe"),
            proc(999, 1, "python.exe", exe=r"D:\x\python.exe"))
        self.assertTrue(all(x["protected"] for x in g.values()))

    def spawn(self, code):
        child = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        self.addCleanup(child.stdout.close)
        self.addCleanup(child.kill)
        child.stdout.readline()
        memory.GROUPS["test"] = [(p.pid, p.create_time()) for p in
                                 [psutil.Process(child.pid)] + psutil.Process(child.pid).children(recursive=True)]
        self.addCleanup(memory.GROUPS.pop, "test", None)
        return child

    def test_close_asks_the_window(self):
        child = self.spawn("import tkinter as t; r = t.Tk(); r.title('Clean Buster test'); r.update(); "
                           "print('up', flush=True); r.mainloop(); print('closed normally', flush=True)")
        res = memory.close(engine.Job("c"), ["test"])
        self.assertEqual(res["closed"], ["test"])
        self.assertEqual(child.stdout.read().strip(), "closed normally")

    def test_windowless_needs_kill(self):
        self.spawn("import time; print('up', flush=True); time.sleep(60)")
        res = memory.close(engine.Job("c"), ["test"])
        self.assertIn("test", res["still"])
        self.assertEqual(memory.kill(engine.Job("k"), ["test"])["closed"], ["test"])

    def test_other_process_with_same_pid_is_left_alone(self):
        child = self.spawn("import time; print('up', flush=True); time.sleep(60)")
        memory.GROUPS["test"] = [(child.pid, 12345.0)]
        memory.kill(engine.Job("k"), ["test"])
        self.assertIsNone(child.poll())

    def test_startup_switch_round_trip(self):
        name = "CleanBusterTest"
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, memory.RUN, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, "cmd /c rem")
        try:
            def item():
                return next(s for s in memory.startup_items() if s["name"] == name)
            self.assertTrue(item()["enabled"])
            self.assertTrue(memory.set_startup(item()["id"], False)[0])
            self.assertFalse(item()["enabled"])
            self.assertTrue(memory.set_startup(item()["id"], True)[0])
            self.assertTrue(item()["enabled"])
        finally:
            for key in (memory.RUN, memory.APPROVED + r"\Run"):
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as k:
                    try:
                        winreg.DeleteValue(k, name)
                    except OSError:
                        pass


if __name__ == "__main__":
    unittest.main(verbosity=2)
