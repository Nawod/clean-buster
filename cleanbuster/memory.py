"""Running programs, leftover background processes and startup apps.

Safety model
- Closing works on ids from the last snapshot. Every process is checked again
  (same pid, same start time) right before it is touched.
- Windows' own processes, services, other users' processes, security and driver
  software, Clean Buster itself and whatever started it are never closable.
- close() asks windows to close the normal way. Only kill() ends a process, and
  the UI asks a second time before it calls that.
- Startup apps are switched the way Task Manager does it (StartupApproved),
  so nothing is deleted and they can be switched back on.
"""
import ctypes
import os
import re
import struct
import time
import winreg
from ctypes import wintypes

import psutil

from . import engine

HOUR = 3600
# Command-line runtimes and helpers that are often left running by tools. Normal desktop apps are never flagged.
TOOL_RE = re.compile(r"^(node|python\d*|pythonw|py|java|javaw|deno|bun|ruby|php|esbuild|workerd|ffmpeg|ffprobe|"
                     r"chromedriver|geckodriver|msedgedriver|chrome-headless-shell|headless_shell|adb|uv|uvx|git|"
                     r"tsserver|watchman|turbo|next-server|blender|ollama|rg)(\.exe)?$", re.I)
VENDOR_RE = re.compile(r"\\(nvidia corporation|realtek|intel|amd|nahimic|a-volute|synaptics|elan|dolby|lenovo|asus|msi|"
                       r"dell|hp|acer|windows defender|windows defender advanced threat protection|malwarebytes|avast software|"
                       r"avg|kaspersky lab|eset|bitdefender|norton|mcafee|sophos|driverstore)\\", re.I)
SHARED = {"msedgewebview2.exe", "conhost.exe", "crashpad_handler.exe", "openconsole.exe"}
GROUPS = {}


# ------------------------------------------------------------------ names and windows

_names = {}


def display_name(exe):
    """FileDescription from the program's version info, e.g. "Google Chrome"."""
    if exe in _names:
        return _names[exe]
    name = os.path.splitext(os.path.basename(exe))[0]
    try:
        ver = ctypes.windll.version
        size = ver.GetFileVersionInfoSizeW(exe, None)
        if size:
            buf = ctypes.create_string_buffer(size)
            ver.GetFileVersionInfoW(exe, 0, size, buf)
            ptr, n = ctypes.c_void_p(), wintypes.UINT()
            if ver.VerQueryValueW(buf, "\\VarFileInfo\\Translation", ctypes.byref(ptr), ctypes.byref(n)) and n.value >= 4:
                lang, code = struct.unpack("<HH", ctypes.string_at(ptr, 4))
                if ver.VerQueryValueW(buf, f"\\StringFileInfo\\{lang:04x}{code:04x}\\FileDescription",
                                      ctypes.byref(ptr), ctypes.byref(n)) and n.value > 1:
                    name = ctypes.wstring_at(ptr, n.value).split("\0")[0].strip() or name
    except (OSError, ValueError, struct.error):
        pass
    _names[exe] = name
    return name


def visible_windows():
    """{pid: [window handle, ...]} for visible top-level windows."""
    out = {}
    u = ctypes.windll.user32
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(hwnd, _):
        if u.IsWindowVisible(hwnd) and u.GetWindowTextLengthW(hwnd):
            pid = wintypes.DWORD()
            u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            out.setdefault(pid.value, []).append(hwnd)
        return True

    u.EnumWindows(proto(each), 0)
    return out


def _session(pid):
    s = wintypes.DWORD()
    return s.value if ctypes.windll.kernel32.ProcessIdToSessionId(pid, ctypes.byref(s)) else None


# ------------------------------------------------------------------ snapshot

def _own_family():
    """This process and every process above it."""
    out = {os.getpid()}
    try:
        out |= {p.pid for p in psutil.Process().parents()}
    except psutil.Error:
        pass
    return out


def _protected(p, family, session, windir):
    if p["pid"] in family:
        return "Clean Buster is running from it."
    if p["pid"] <= 4 or not p["exe"]:
        return "Windows protects this process."
    if p["session"] != session:
        return "A Windows service or another user's program."
    exe = os.path.normcase(p["exe"])
    if exe.startswith(windir + os.sep):
        return "Part of Windows."
    if VENDOR_RE.search(exe):
        return "Driver or security software."
    return ""


def _command(cmd, limit=160):
    text = " ".join(os.path.basename(c) if i == 0 else c for i, c in enumerate(cmd))
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _parents():
    """{pid: parent pid}. psutil's public ppid() rebuilds this whole table on every call, which takes seconds."""
    try:
        return psutil._psplatform.ppid_map()
    except AttributeError:
        return {p.pid: p.ppid() for p in psutil.process_iter()}


def collect(sample=0.4):
    procs = {}
    parents = _parents()
    objs = []
    for p in psutil.process_iter():
        try:
            p.cpu_percent()
            objs.append(p)
        except psutil.Error:
            continue
    time.sleep(sample)
    ports = {}
    try:
        for c in psutil.net_connections("inet"):
            if c.status == psutil.CONN_LISTEN and c.pid:
                ports.setdefault(c.pid, set()).add(c.laddr.port)
    except (psutil.Error, OSError):
        pass
    for p in objs:
        try:
            with p.oneshot():
                rec = dict(pid=p.pid, ppid=parents.get(p.pid, 0), name=p.name(), started=p.create_time(), cpu=p.cpu_percent(),
                           mem=p.memory_info().rss, exe="", cmd=[])
                for key, get in (("exe", p.exe), ("cmd", p.cmdline)):
                    try:
                        rec[key] = get()
                    except (psutil.Error, OSError):
                        pass
        except (psutil.Error, OSError):
            continue
        rec["session"] = _session(p.pid)
        rec["ports"] = sorted(ports.get(p.pid, ()))
        procs[p.pid] = rec
    return procs


def parent_of(p, procs):
    """The parent record, or None when it is gone (Windows reuses pids, so the parent must be older)."""
    q = procs.get(p["ppid"])
    return q if q and q["pid"] != p["pid"] and q["started"] <= p["started"] + 1 else None


def classify(procs, windows, family, session, windir, now=None):
    """Group processes by program and flag leftovers. Pure function, see tests."""
    now = now or time.time()
    for p in procs.values():
        p["why"] = _protected(p, family, session, windir)
        p["window"] = p["pid"] in windows
    children = {}
    for p in procs.values():
        q = parent_of(p, procs)
        if q:
            children.setdefault(q["pid"], []).append(p)

    def started_by(p):
        """Name of the desktop app at the top of the chain, e.g. Claude for the Node.js helpers it runs."""
        top, q = None, parent_of(p, procs)
        while q:
            if q["exe"] and not os.path.normcase(q["exe"]).startswith(windir + os.sep) and q["session"] == session \
                    and q["exe"] != p["exe"]:
                top = q
            q = parent_of(q, procs)
        return display_name(top["exe"]) if top else ""

    def tree(p):
        out, stack = [], [p]
        while stack:
            x = stack.pop()
            out.append(x)
            stack += children.get(x["pid"], [])
        return out

    groups, used = [], set()
    for p in procs.values():
        headless = any(a.startswith("--headless") for a in p["cmd"])
        if p["why"] or p["window"] or parent_of(p, procs) or not (TOOL_RE.match(p["name"]) or headless):
            continue
        family_tree = tree(p)
        ports = sorted({x for q in family_tree for x in q["ports"]})
        busy = sum(q["cpu"] for q in family_tree) >= 1
        if any(q["window"] or (q["why"] and q["name"].lower() not in SHARED) for q in family_tree) \
                or now - p["started"] < HOUR:
            continue
        members = [q for q in family_tree if not q["why"]]
        used |= {q["pid"] for q in members}
        # A program that answers on a port or is working was probably started on purpose.
        state = "background" if ports or busy else "leftover"
        groups.append(dict(name=display_name(p["exe"]), exe=p["exe"], state=state, protected="", procs=members,
                           detail=_command(p["cmd"]) or p["name"], ports=ports, by=[]))

    by_app = {}
    for p in procs.values():
        if p["pid"] in used:
            continue
        owner = p
        while owner["name"].lower() in SHARED and parent_of(owner, procs):
            owner = parent_of(owner, procs)  # web view and console helpers count for the app that uses them
        key = os.path.normcase(owner["exe"]) or owner["name"].lower()
        by_app.setdefault(key, (owner, []))[1].append(p)
    for owner, members in by_app.values():
        why = owner["why"] or next((m["why"] for m in members if m["pid"] in family), "")
        closable = [m for m in members if not m["why"]]
        windowed = any(m["window"] for m in members)
        groups.append(dict(name=display_name(owner["exe"]) if owner["exe"] else owner["name"], exe=owner["exe"],
                           state="protected" if why else "open" if windowed else "background", protected=why,
                           procs=members if why else closable or members,
                           detail=owner["name"], by=sorted({started_by(m) for m in members if m["exe"] == owner["exe"]} - {"", display_name(owner["exe"])}) if owner["exe"] else [],
                           ports=sorted({x for m in members for x in m["ports"]})))
    for g in groups:
        g["mem"] = sum(p["mem"] for p in g["procs"])
        g["cpu"] = sum(p["cpu"] for p in g["procs"]) / (psutil.cpu_count() or 1)
        g["count"] = len(g["procs"])
        g["started"] = min(p["started"] for p in g["procs"])
    groups.sort(key=lambda g: -g["mem"])
    return groups


def snapshot(job=None):
    procs = collect()
    windir = os.path.normcase(os.environ.get("WINDIR", r"C:\Windows"))
    groups = classify(procs, visible_windows(), _own_family(), _session(os.getpid()), windir)
    GROUPS.clear()
    scan_no = next(engine.scan_numbers)
    for i, g in enumerate(groups):
        g["id"] = f"p{scan_no}-{i}"
        GROUPS[g["id"]] = [(p["pid"], p["started"]) for p in g["procs"]] if not g["protected"] else []
        g["procs"] = [dict(pid=p["pid"], name=p["name"], mem=p["mem"]) for p in g["procs"]]
    vm = psutil.virtual_memory()
    return dict(groups=groups, total=vm.total, available=vm.available, used=vm.total - vm.available)


# ------------------------------------------------------------------ closing

def _alive(ids):
    """Processes of these groups that are still the same ones as in the snapshot."""
    out = []
    family = _own_family()
    for gid in ids:
        for pid, started in GROUPS.get(gid, []):
            try:
                p = psutil.Process(pid)
                if abs(p.create_time() - started) < 0.01 and p.is_running() and pid not in family:
                    out.append((gid, p))
            except psutil.Error:
                continue
    return out


def _result(ids, before):
    still = {}
    for gid, p in _alive(ids):
        still[gid] = still.get(gid, 0) + 1
    return dict(still=still, closed=[i for i in ids if i in GROUPS and i not in still],
                freed=max(0, psutil.virtual_memory().available - before))


def close(job, ids, wait=8):
    """Ask the programs' windows to close, as if the user clicked X. Programs without a window stay."""
    before = psutil.virtual_memory().available
    windows = visible_windows()
    asked = []
    for gid, p in _alive(ids):
        for hwnd in windows.get(p.pid, []):
            ctypes.windll.user32.PostMessageW(wintypes.HWND(hwnd), 0x10, 0, 0)  # WM_CLOSE
            asked.append(gid)
    end = time.time() + wait
    while asked and time.time() < end and not job.cancelled:
        left = {gid for gid, _ in _alive(asked)}
        job.progress = dict(label="Waiting for programs to close…", step=len(set(asked)) - len(left), total=len(set(asked)))
        if not left:
            break
        time.sleep(0.25)
    return _result(ids, before)


def kill(job, ids):
    """End the processes. Unsaved work in them is lost, so the UI asks first."""
    before = psutil.virtual_memory().available
    procs = [p for _, p in _alive(ids)]
    for p in procs:
        try:
            p.terminate()
        except psutil.Error:
            continue
    psutil.wait_procs(procs, timeout=4)
    time.sleep(0.3)
    return _result(ids, before)


# ------------------------------------------------------------------ startup apps

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN32 = r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"
HKCU, HKLM = winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE
KEEP_RE = re.compile(r"securityhealth|defender|realtek|rtkaud|nahimic|synaptics|antivirus|malwarebytes", re.I)
STARTUP = {}


def _values(hive, key):
    try:
        with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            return [winreg.EnumValue(k, i)[:2] for i in range(winreg.QueryInfoKey(k)[1])]
    except OSError:
        return []


def _enabled(hive, kind, name):
    for n, data in _values(hive, APPROVED + "\\" + kind):
        if n.lower() == name.lower() and isinstance(data, bytes) and data:
            return not data[0] & 1  # 02/06 = on, 03/07 = switched off
    return True


def startup_items():
    found = []
    for hive, key, kind in ((HKCU, RUN, "Run"), (HKLM, RUN, "Run"), (HKLM, RUN32, "Run32")):
        found += [(hive, kind, n, str(v)) for n, v in _values(hive, key) if n]
    for hive, var in ((HKCU, "APPDATA"), (HKLM, "PROGRAMDATA")):
        folder = os.path.join(os.environ.get(var, ""), r"Microsoft\Windows\Start Menu\Programs\Startup")
        try:
            found += [(hive, "StartupFolder", f, os.path.join(folder, f)) for f in os.listdir(folder)
                      if f.lower() != "desktop.ini"]
        except OSError:
            continue
    STARTUP.clear()
    out = []
    admin = engine.is_admin()
    scan_no = next(engine.scan_numbers)
    for i, (hive, kind, name, command) in enumerate(found):
        sid = f"s{scan_no}-{i}"
        STARTUP[sid] = (hive, kind, name)
        machine = hive == HKLM
        keep = bool(KEEP_RE.search(name + " " + command))
        out.append(dict(id=sid, name=os.path.splitext(name)[0] if kind == "StartupFolder" else name, command=command,
                        enabled=_enabled(hive, kind, name), machine=machine,
                        locked="Security or driver software" if keep else "Needs admin" if machine and not admin else ""))
    return sorted(out, key=lambda s: s["name"].lower())


def set_startup(sid, on):
    """Switch a startup app on or off for the next sign-in. Returns (ok, message)."""
    if sid not in STARTUP:
        return False, "Unknown startup app (refresh the list)."
    hive, kind, name = STARTUP[sid]
    when = b"\0" * 8 if on else struct.pack("<Q", int((time.time() + 11644473600) * 1e7))
    try:
        with winreg.CreateKeyEx(hive, APPROVED + "\\" + kind, 0, winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY) as k:
            winreg.SetValueEx(k, name, 0, winreg.REG_BINARY, struct.pack("<I", 2 if on else 3) + when)
    except OSError as e:
        return False, f"Windows did not allow the change: {e.strerror or e}"
    return True, "It starts with Windows again." if on else "It no longer starts with Windows. The program stays installed."
