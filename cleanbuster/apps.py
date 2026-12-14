"""Installed programs from the registry, with a best-effort "last used" date.

Last used comes from (best first):
  1. Prefetch files (C:\\Windows\\Prefetch\\EXE-HASH.pf, written each time an exe
     runs) -- readable only as administrator.
  2. Last-access time of the program's .exe files.
Uninstalling launches the program's own uninstaller (its normal UI), never a
silent removal.
"""
import ctypes
import os
import re
import time
import winreg

from . import engine

UNINSTALL = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
SOURCES = [
    (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY, "machine"),
    (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY, "machine"),
    (winreg.HKEY_CURRENT_USER, 0, "user"),
]
APPS = {}
# Shared runtimes and drivers: other programs depend on them, so never suggest removing them.
RUNTIME_RE = re.compile(
    r"redistributable|runtime|\.net|framework|driver|chipset|serial io|update health|webview2|directx|"
    r"visual c\+\+|vc\+\+|gameinput|bonjour|common components|control panels|\bsdk\b|management engine",
    re.I)


def _val(k, name):
    try:
        return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def prefetch_times():
    out = {}
    pf = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Prefetch")
    try:
        for e in os.scandir(pf):
            if e.name.lower().endswith(".pf") and "-" in e.name:
                exe = e.name.rsplit("-", 1)[0].lower()
                t = e.stat().st_mtime
                if t > out.get(exe, 0):
                    out[exe] = t
    except OSError:
        pass
    return out


def _exe_from_icon(icon):
    if not icon:
        return None
    icon = icon.strip().strip('"')
    icon = re.sub(r",\s*-?\d+$", "", icon).strip('"')
    return icon if icon.lower().endswith(".exe") else None


def _program_exes(location, icon_exe, limit=300):
    exes = []
    if icon_exe and os.path.isfile(icon_exe):
        exes.append(icon_exe)
    if location and os.path.isdir(location) and not engine.norm(location) in (
            engine.norm(os.environ.get("ProgramFiles", "")), engine.norm(os.environ.get("ProgramFiles(x86)", "")),
            engine.norm(os.environ.get("WINDIR", ""))):
        base_depth = location.rstrip("\\").count("\\")
        for root, dirs, files in os.walk(location):
            if root.count("\\") - base_depth >= 2:
                dirs[:] = []
            for f in files:
                if f.lower().endswith(".exe") and not re.search(r"unins|uninst|setup|update|crash|helper", f, re.I):
                    exes.append(os.path.join(root, f))
                    if len(exes) >= limit:
                        return exes
    return exes


def _install_date(raw, key_time):
    if raw and re.fullmatch(r"\d{8}", str(raw)):
        try:
            return time.mktime(time.strptime(str(raw), "%Y%m%d"))
        except ValueError:
            pass
    return key_time


def scan_apps(job):
    pf = prefetch_times()
    seen = set()
    items = []
    APPS.clear()
    scan_no = next(engine.scan_numbers)
    for hive, view, scope in SOURCES:
        try:
            root = winreg.OpenKey(hive, UNINSTALL, 0, winreg.KEY_READ | view)
        except OSError:
            continue
        with root:
            n = winreg.QueryInfoKey(root)[0]
            for i in range(n):
                if job.cancelled:
                    break
                try:
                    sub = winreg.EnumKey(root, i)
                    k = winreg.OpenKey(root, sub)
                except OSError:
                    continue
                with k:
                    name = _val(k, "DisplayName")
                    uninstall = _val(k, "UninstallString")
                    if not name or not uninstall:
                        continue
                    if _val(k, "SystemComponent") == 1 or _val(k, "ParentKeyName") or \
                            str(_val(k, "ReleaseType") or "").lower() in ("update", "hotfix", "security update"):
                        continue
                    version = _val(k, "DisplayVersion") or ""
                    dedupe = (name.lower(), str(version))
                    if dedupe in seen:
                        continue
                    seen.add(dedupe)
                    key_time = winreg.QueryInfoKey(k)[2] / 1e7 - 11644473600  # FILETIME -> epoch
                    location = (_val(k, "InstallLocation") or "").strip().strip('"')
                    icon_exe = _exe_from_icon(_val(k, "DisplayIcon"))
                    if not location and icon_exe:
                        location = os.path.dirname(icon_exe)
                    size_kb = _val(k, "EstimatedSize")
                    job.progress = dict(label=name, count=len(items))
                    exes = _program_exes(location, icon_exe)
                    last, how = 0, None
                    for exe in exes:
                        t = pf.get(os.path.basename(exe).lower())
                        if t and t > last:
                            last, how = t, "prefetch"
                    if not last:
                        for exe in exes:
                            try:
                                t = os.stat(exe).st_atime
                            except OSError:
                                continue
                            if t > last:
                                last, how = t, "file access"
                    runtime = bool(RUNTIME_RE.search(name))
                    aid = f"a{scan_no}-{len(items)}"
                    APPS[aid] = dict(name=name, uninstall=uninstall, quiet=_val(k, "QuietUninstallString"))
                    items.append(dict(id=aid, name=name, publisher=_val(k, "Publisher") or "", version=str(version),
                                      size=int(size_kb) * 1024 if isinstance(size_kb, int) else None,
                                      installed=_install_date(_val(k, "InstallDate"), key_time),
                                      last_used=last or None, last_used_source=how, location=location,
                                      scope=scope, runtime=runtime))
    items.sort(key=lambda a: a["name"].lower())
    return dict(items=items, prefetch=bool(pf), admin=engine.is_admin())


def _split_command(cmd):
    cmd = cmd.strip()
    if cmd.startswith('"'):
        end = cmd.find('"', 1)
        return cmd[1:end], cmd[end + 1:].strip()
    m = re.match(r"(.+?\.exe)\b(.*)", cmd, re.I)
    if m:
        return m.group(1), m.group(2).strip()
    parts = cmd.split(" ", 1)
    return parts[0], parts[1] if len(parts) > 1 else ""


def uninstall(aid):
    app = APPS.get(aid)
    if not app:
        return False, "Unknown app (scan again)."
    exe, args = _split_command(app["uninstall"])
    if os.path.basename(exe).lower() in ("msiexec", "msiexec.exe"):
        args = re.sub(r"/I\s*(\{)", r"/X\1", args, flags=re.I)  # /I opens repair UI; /X uninstalls
    # ShellExecute so uninstallers that need admin get a normal UAC prompt.
    rc = ctypes.windll.shell32.ShellExecuteW(None, "open", exe, args or None, None, 1)
    if rc <= 32:
        return False, f"Windows could not start the uninstaller (code {rc})."
    return True, f"Opened the uninstaller for {app['name']}. Follow its steps to finish."
