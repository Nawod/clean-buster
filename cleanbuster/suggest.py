"""Turns the results of the other scans into a ranked list of things worth doing.

build() is a pure function of the scan results. Suggestions only point at
items; every action still goes through the normal page and its confirm dialog.
"""
import hashlib
import os
import time

DAY = 86400
MB = 1024 ** 2
GB = 1024 ** 3
OFFLINE = 0x1000 | 0x40000 | 0x400000  # cloud placeholders: reading them would download the file


# ------------------------------------------------------------------ duplicates

SPOTS, SPOT = 24, 128 * 1024


def _sample(path, size):
    """Digest of 24 small parts spread over the file, including its start and end. Fast even on a hard disk."""
    h = hashlib.blake2b(digest_size=20)
    with open(path, "rb") as f:
        for n in range(SPOTS):
            f.seek(max(0, size - SPOT) * n // (SPOTS - 1))
            h.update(f.read(SPOT))
    return h.hexdigest()


def _full(path, job, done):
    h = hashlib.blake2b(digest_size=20)
    with open(path, "rb") as f:
        while chunk := f.read(4 * MB):
            if job.cancelled:
                return None
            h.update(chunk)
            done(len(chunk))
    return h.hexdigest()


def _same(files, digest):
    keyed = {}
    for i in files:
        try:
            k = digest(i)
        except OSError:
            continue
        if k:
            keyed.setdefault(k, []).append(i)
    return [g for g in keyed.values() if len(g) > 1]


def find_duplicates(job, items, min_size=50 * MB):
    """Groups of files that look identical (same size, same samples): [[item id, ...], ...], biggest first.
    Run verify_duplicates() before telling the user they are copies."""
    by_size = {}
    for i in items:
        if i["size"] >= min_size:
            by_size.setdefault(i["size"], []).append(i)
    todo = sorted(((s, g) for s, g in by_size.items() if len(g) > 1), key=lambda x: -x[0])
    groups = []
    for n, (size, group) in enumerate(todo):
        if job.cancelled:
            break
        job.progress = dict(step=n + 1, total=len(todo), label=group[0]["name"])
        files, seen = [], set()
        for i in group:
            try:
                st = os.stat(i["path"])
            except OSError:
                continue
            if st.st_file_attributes & OFFLINE or (st.st_dev, st.st_ino) in seen:
                continue  # cloud-only file, or a second name for the same data (deleting it frees nothing)
            seen.add((st.st_dev, st.st_ino))
            files.append(i)
        groups += _same(files, lambda i: _sample(i["path"], i["size"]))
    return [[i["id"] for i in g] for g in groups]


def verify_duplicates(job, items, groups):
    """Reads the files completely and keeps only real copies. Stopping returns what was confirmed so far."""
    by_id = {i["id"]: i for i in items}
    sets = [[by_id[x] for x in g if x in by_id] for g in groups]
    total = sum(i["size"] for g in sets for i in g)
    read = [0]

    def done(n):
        read[0] += n
        job.progress = dict(read=read[0], total=total)

    out = []
    for g in sets:
        if job.cancelled:
            break
        out += _same(g, lambda i: _full(i["path"], job, done))
    return [[i["id"] for i in g] for g in out]


# ------------------------------------------------------------------ suggestions

def _s(sid, title, reason, size, level, effects, target, button, fix=None, **extra):
    return dict(id=sid, title=title, reason=reason, size=size, target=target, button=button, extra=extra,
                impact=dict(level=level, title=reason, effects=effects, fix=fix))


def _n(count, one, many=None):
    return f"{count:,} {one if count == 1 else many or one + 's'}"


def build(junk=None, storage=None, apps=None, dups=(), memory=None, system=None, now=None):
    """junk/storage/apps: scan results. memory: memory.snapshot(). system: {hiberfil, windows_old}."""
    now = now or time.time()
    out = []
    cats = [c for c in (junk or {}).get("categories", []) if c["size"] and not c["locked"]]

    safe = [c for c in cats if c["default"] and c["impact"]["level"] == "safe"]
    if sum(c["size"] for c in safe) >= 50 * MB:
        top = ", ".join(c["name"] for c in sorted(safe, key=lambda c: -c["size"])[:3])
        out.append(_s("junk", "Clean the safe junk", f"{_n(len(safe), 'place')}, mostly {top}.",
                      sum(c["size"] for c in safe), "safe",
                      ["Caches, logs and temp files that Windows and your apps create again.",
                       "Files in use are skipped."], "junk", "Review", ids=[c["id"] for c in safe]))

    temps = [c for c in cats if c["meta"].get("kind") in ("temp", "custom")]
    if sum(c["size"] for c in temps) >= 20 * MB:
        big = max(temps, key=lambda c: c["size"])
        out.append(_s("temps", "Empty temp folders that tools left on your drives",
                      f"{_n(len(temps), 'folder')}. The biggest is {big['meta']['path']}.",
                      sum(c["size"] for c in temps), "caution", big["impact"]["effects"], "junk", "Review",
                      ids=[c["id"] for c in temps]))

    old = [c for c in cats if c["meta"].get("kind") in ("build", "packages") and (c["meta"].get("idle") or 0) >= 90
           and c["impact"]["level"] != "risky"]
    if sum(c["size"] for c in old) >= 50 * MB:
        projects = {c["meta"]["project"] for c in old}
        out.append(_s("projects", "Slim down old code projects",
                      f"{_n(len(projects), 'project')} not changed for 3 months or more. Removes downloaded packages and "
                      "build output, not your code.", sum(c["size"] for c in old), "caution",
                      ["Your source code stays. Each project needs its packages installed (npm install, pip install) "
                       "and a new build before it runs again.", "Projects that a running program is using are skipped."],
                      "junk", "Review", ids=[c["id"] for c in old]))

    for c in cats:
        if not c["default"] and not c["meta"] and c["size"] >= 300 * MB and c["id"] != "recycle_bin":
            out.append(_s("cat:" + c["id"], c["name"], c["desc"], c["size"], c["impact"]["level"],
                          c["impact"]["effects"], "junk", "Review", ids=[c["id"]]))
        if c["id"] == "recycle_bin" and c["size"] >= 50 * MB:
            out.append(_s("bin", "Empty the Recycle Bin", f"{_n(c['count'], 'item')} waiting in it.", c["size"],
                          "caution", c["impact"]["effects"], "junk", "Review", ids=["recycle_bin"]))

    items = {i["id"]: i for i in (storage or {}).get("items", [])}
    groups = [[items[x] for x in g if x in items] for g in dups]
    groups = [g for g in groups if len(g) > 1]
    if groups:
        out.append(_s("dups", "Remove extra copies of large files",
                      f"{_n(len(groups), 'file')} that seem to be stored more than once.",
                      sum(g[0]["size"] * (len(g) - 1) for g in groups), "caution",
                      ["Compare reads the files completely and then shows only exact copies. This can take several minutes.",
                       "You keep the file as long as one copy stays.",
                       "A program or project may expect a copy in its own folder. Check the folders before you remove one."],
                      "dups", "Compare"))
    dl = [i for i in items.values() if "\\downloads\\" in i["path"].lower() and i["impact"]["level"] == "safe"
          and i["used"] < now - 30 * DAY]
    if sum(i["size"] for i in dl) >= 100 * MB:
        out.append(_s("downloads", "Delete old installers and archives in Downloads",
                      f"{_n(len(dl), 'file')} not used for a month or more.", sum(i["size"] for i in dl), "safe",
                      ["Programs you installed from them stay installed.", "Check that you unpacked what you need from archives."],
                      "files", "Review", ids=[i["id"] for i in dl]))
    stale = [i for i in items.values() if i["used"] < now - 365 * DAY and i["size"] >= 100 * MB
             and i["impact"]["level"] != "risky" and i not in dl]
    if stale:
        out.append(_s("stale", "Look at large files you have not used for a year",
                      f"{_n(len(stale), 'file')}. Move them to another disk or remove them.",
                      sum(i["size"] for i in stale), "caution",
                      ["These are mostly your own files. Nothing breaks, but you lose the file unless you have a copy."],
                      "old", "Review"))

    unused = [a for a in (apps or {}).get("items", []) if not a["runtime"] and (a["size"] or 0) >= 100 * MB
              and (a["last_used"] or a["installed"] or 0) < now - 90 * DAY]
    if unused:
        top = ", ".join(a["name"] for a in sorted(unused, key=lambda a: -a["size"])[:3])
        out.append(_s("apps", "Uninstall programs you no longer use",
                      f"{_n(len(unused), 'program')} not used for 3 months, such as {top}.", sum(a["size"] for a in unused),
                      "caution", ["Each program opens its own uninstaller, one at a time, and you can cancel there.",
                                  "Documents you made with it stay."], "apps", "Review"))

    system = system or {}
    if system.get("hiberfil"):
        out.append(_s("hibernate", "Turn off hibernation", "The hibernation file on the Windows drive takes this much space.",
                      system["hiberfil"], "caution",
                      ["The Hibernate option and Fast Startup stop working. Sleep, shut down and restart still work.",
                       "Starting the PC after a shutdown can take a few seconds longer.",
                       "On a laptop, an empty battery during sleep loses unsaved work."],
                      "hibernate", "Turn off…",
                      fix="You can turn it on again at any time with the command  powercfg /hibernate on  (as administrator)."))
    if system.get("windows_old"):
        out.append(_s("winold", "Remove the previous Windows version", "Windows.old is left from an upgrade.",
                      None, "caution", ["You can no longer go back to the previous Windows version.",
                                        "Windows removes it by itself some days after an upgrade."],
                      "storagesense", "Open Settings"))
    out.sort(key=lambda s: -(s["size"] or 0))

    if memory:
        left = [g for g in memory["groups"] if g["state"] == "leftover"]
        if left:
            out.insert(0, _s("leftovers", "Close leftover background processes",
                             f"{_n(len(left), 'process', 'processes')} still running after the program that started them closed.",
                             None, "caution", ["Frees memory, not disk space. Check the list first, in case one is "
                                               "something you started on purpose."], "memory", "Review",
                             memory=sum(g["mem"] for g in left)))
        if memory["total"] and memory["available"] / memory["total"] < 0.2:
            top = [g for g in memory["groups"] if not g["protected"]][:3]
            out.insert(0, _s("ram", "Memory is almost full",
                             "Biggest users: " + ", ".join(g["name"] for g in top) + ".", None, "caution",
                             ["Windows slows down when it runs out of memory. Closing apps you are not using helps at once.",
                              "Save your work in an app before you close it."], "memory", "Review",
                             memory=sum(g["mem"] for g in top)))
    return out


def system_facts():
    drive = os.environ.get("SystemDrive", "C:") + "\\"
    out = dict(windows_old=os.path.isdir(drive + "Windows.old"), hiberfil=0)
    try:  # scandir reads the size from the folder entry, the file itself is locked
        with os.scandir(drive) as it:
            for e in it:
                if e.name.lower() == "hiberfil.sys":
                    out["hiberfil"] = e.stat(follow_symlinks=False).st_size
    except OSError:
        pass
    return out
