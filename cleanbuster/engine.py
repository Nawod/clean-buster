"""Scanning and deleting. Pure stdlib + ctypes, Windows only.

Safety model
- The UI never sends paths to delete. It sends ids of items this process
  found during a scan; the engine maps ids back to paths it recorded.
- Junk files must still lie inside the rule's base folder at delete time.
- Junctions / symlinks are never followed or deleted through.
- User files (large/old) go to the Recycle Bin unless the user picks
  permanent delete in the confirm dialog.
- Windows, Program Files and ProgramData are never offered as user files.
"""
import ctypes
import fnmatch
import glob
import heapq
import itertools
import os
import re
import stat
import string
import threading
import time
import uuid
from ctypes import wintypes

from . import finder, impact
from .rules import RULES

REPARSE = 0x400  # FILE_ATTRIBUTE_REPARSE_POINT


def norm(p):
    return os.path.normcase(os.path.abspath(p))


def is_reparse(st):
    return bool(getattr(st, "st_file_attributes", 0) & REPARSE)


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


# --------------------------------------------------------------------------
# Jobs: long work runs in a thread; the UI polls progress.
# --------------------------------------------------------------------------
class Job:
    def __init__(self, kind):
        self.id = uuid.uuid4().hex[:12]
        self.kind = kind
        self.status = "running"
        self.progress = {}
        self.result = None
        self.error = None
        self.cancelled = False

    def to_dict(self):
        return dict(id=self.id, kind=self.kind, status=self.status,
                    progress=self.progress, result=self.result, error=self.error)


JOBS = {}


def start_job(kind, fn, *args):
    job = Job(kind)
    JOBS[job.id] = job

    def run():
        try:
            job.result = fn(job, *args)
            job.status = "cancelled" if job.cancelled else "done"
        except Exception as e:  # surface to UI
            job.status = "error"
            job.error = f"{type(e).__name__}: {e}"

    threading.Thread(target=run, daemon=True).start()
    return job


# Results of the latest scans, keyed by id. Deletion only works on these.
STATE = {"junk": {}, "files": {}}
scan_numbers = itertools.count(1)  # makes ids unique per scan, so an id from an older list can never hit a different item
_state_lock = threading.Lock()


# --------------------------------------------------------------------------
# Drives
# --------------------------------------------------------------------------
def is_virtual_device(device):
    """Local disks and USB sticks sit on \\Device\\HarddiskVolume<n>. Google Drive, SUBST and similar drives do not,
    even when they report a normal volume name. Reading a cloud drive downloads its files, so scans leave them out."""
    return not re.match(r"\\Device\\HarddiskVolume\d+$", device, re.I)


def fixed_drives():
    out = []
    mask = ctypes.windll.kernel32.GetLogicalDrives()
    for i, letter in enumerate(string.ascii_uppercase):
        if not mask & (1 << i):
            continue
        root = f"{letter}:\\"
        dtype = ctypes.windll.kernel32.GetDriveTypeW(root)
        if dtype not in (2, 3):  # removable, fixed
            continue
        try:
            total, used, free = _disk_usage(root)
        except OSError:
            continue
        label = ctypes.create_unicode_buffer(261)
        ctypes.windll.kernel32.GetVolumeInformationW(root, label, 261, None, None, None, None, 0)
        device = ctypes.create_unicode_buffer(512)
        ctypes.windll.kernel32.QueryDosDeviceW(root[:2], device, 512)
        virtual = is_virtual_device(device.value)
        out.append(dict(root=root, label=label.value or ("Local Disk" if dtype == 3 else "Removable"),
                        total=total, used=used, free=free, removable=dtype == 2, virtual=virtual,
                        system=norm(root) == norm(os.environ.get("SystemDrive", "C:") + "\\")))
    return out


def _disk_usage(root):
    import shutil
    u = shutil.disk_usage(root)
    return u.total, u.used, u.free


# --------------------------------------------------------------------------
# Recycle Bin
# --------------------------------------------------------------------------
class SHQUERYRBINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("i64Size", ctypes.c_longlong), ("i64NumItems", ctypes.c_longlong)]


def recycle_bin_info():
    info = SHQUERYRBINFO()
    info.cbSize = ctypes.sizeof(info)
    hr = ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info))
    if hr != 0:
        return 0, 0
    return int(info.i64Size), int(info.i64NumItems)


def empty_recycle_bin():
    # SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND (we confirm in our own UI)
    return ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x7) == 0


# --------------------------------------------------------------------------
# Junk scan / clean
# --------------------------------------------------------------------------
def expand_bases(rule):
    if rule.get("literal"):  # exact paths from finder.py (may contain [ ], which glob would misread)
        return [os.path.abspath(p) for p in rule["paths"] if os.path.isdir(p) and not is_reparse(os.lstat(p))]
    bases = []
    for p in rule["paths"]:
        p = os.path.expandvars(p)
        if "%" in p:  # unresolved env var -> skip
            continue
        for hit in glob.glob(p) if any(c in p for c in "*?[") else [p]:
            if os.path.exists(hit):
                try:
                    if is_reparse(os.lstat(hit)):
                        continue
                except OSError:
                    continue
                bases.append(os.path.abspath(hit))
    # drop bases nested inside another base of the same rule
    bases.sort(key=len)
    out = []
    for b in bases:
        nb = norm(b)
        if not any(nb == norm(o) or nb.startswith(norm(o) + os.sep) for o in out):
            out.append(b)
    return out


def walk_files(base, job=None):
    """Yield (path, lstat) for regular files under base, never crossing reparse points."""
    try:
        st = os.lstat(base)
    except OSError:
        return
    if not stat.S_ISDIR(st.st_mode):
        if stat.S_ISREG(st.st_mode):
            yield base, st
        return
    stack = [base]
    while stack:
        if job and job.cancelled:
            return
        d = stack.pop()
        try:
            it = os.scandir(d)
        except OSError:
            continue
        with it:
            for e in it:
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                if is_reparse(st) or e.is_symlink():
                    continue
                if stat.S_ISDIR(st.st_mode):
                    stack.append(e.path)
                elif stat.S_ISREG(st.st_mode):
                    yield e.path, st


def local_roots():
    return [d["root"] for d in fixed_drives() if not d["virtual"]]


def _keep(rule, path):
    """Creative project files (Blender autosaves ...) are never treated as temp files."""
    return rule["min_age_h"] and path.rsplit(".", 1)[-1].lower() in impact.PROJECT_EXT


def programs_in_use():
    """[(program name, folder + command line)] of everything running, for used_by()."""
    import psutil
    out = []
    for p in psutil.process_iter():
        if p.pid == os.getpid():
            continue
        text = []
        for get in (p.cwd, p.exe, lambda: " ".join(p.cmdline())):
            try:
                text.append(get() or "")
            except (psutil.Error, OSError):
                pass
        try:
            out.append((p.name(), os.path.normcase((" | ".join(text)).replace("/", os.sep)) + " "))
        except (psutil.Error, OSError):
            continue
    return out


def used_by(folder, programs):
    f = norm(folder)
    for name, text in programs:
        if any(f + end in text for end in (os.sep, '"', " ")):
            return name
    return None


def scan_junk(job, rules=None, roots=None):
    admin = is_admin()
    if rules is None:
        job.progress = dict(step=0, total=100, label="drives for temp and project folders")
        impact.install_owners(refresh=True)
        rules = RULES + finder.find_all(job, roots if roots is not None else local_roots())
    running = programs_in_use() if any(r.get("whole") for r in rules) else []
    now = time.time()
    seen = set()
    cats = {}
    summary = []
    for i, rule in enumerate(rules):
        if job.cancelled:
            break
        job.progress = dict(step=i + 1, total=len(rules), label=rule["name"])
        entry = dict(id=rule["id"], name=rule["name"], group=rule["group"], desc=rule["desc"],
                     admin=rule["admin"], default=rule["default"], size=0, count=0, meta=rule.get("meta", {}),
                     locked="Needs admin" if rule["admin"] and not admin else "",
                     impact=dict(level=rule.get("impact", ("safe", []))[0],
                                 effects=list(rule.get("impact", ("safe", ["Rebuilt automatically."]))[1])))
        if rule["special"] == "recycle_bin":
            size, n = recycle_bin_info()
            entry.update(size=size, count=n)
            cats[rule["id"]] = dict(rule=rule, bases=[], files=[])
            summary.append(entry)
            continue
        bases = expand_bases(rule)
        files = []
        min_age = rule["min_age_h"] * 3600
        if rule.get("whole"):  # a generated folder that goes as a whole: only its size is kept in memory
            for base in bases:
                for _, st in walk_files(base, job):
                    entry["size"] += st.st_size
                    entry["count"] += 1
            user = used_by(rule["meta"]["project"], running)
            if user:
                entry["locked"] = "In use"
                entry["desc"] = f"In use by {user}. " + entry["desc"]
        else:
            for base in bases:
                for path, st in walk_files(base, job):
                    if rule["pattern"] != "*" and not fnmatch.fnmatch(os.path.basename(path).lower(), rule["pattern"].lower()):
                        continue
                    if min_age and now - st.st_mtime < min_age or _keep(rule, path):
                        continue
                    key = norm(path)
                    if key in seen:
                        continue
                    seen.add(key)
                    files.append((path, st.st_size))
                    entry["size"] += st.st_size
                    entry["count"] += 1
        if rule.get("found") and rule["meta"]["kind"] != "custom" and entry["size"] < finder.MIN_FOUND:
            continue
        cats[rule["id"]] = dict(rule=rule, bases=bases, files=files)
        entry["locations"] = bases[:6]
        summary.append(entry)
    with _state_lock:
        STATE["junk"] = cats
    return dict(categories=summary, admin=admin)


def _inside(path, bases):
    p = norm(path)
    return any(p.startswith(norm(b) + os.sep) or p == norm(b) for b in bases)


def _remove_file(path):
    try:
        os.remove(path)
        return True
    except PermissionError:
        try:  # read-only attribute
            os.chmod(path, stat.S_IWRITE)
            os.remove(path)
            return True
        except OSError:
            return False
    except FileNotFoundError:
        return True
    except OSError:
        return False


def _prune_empty_dirs(base, job=None):
    """Remove empty sub-folders under base (bottom-up). Never removes base."""
    try:
        if not os.path.isdir(base) or is_reparse(os.lstat(base)):
            return
    except OSError:
        return
    for root, dirs, files in os.walk(base, topdown=False, followlinks=False):
        if norm(root) == norm(base):
            continue
        try:
            if is_reparse(os.lstat(root)):
                continue
            os.rmdir(root)  # only succeeds if empty
        except OSError:
            pass


def _remove_tree(base, job):
    """Remove a generated folder completely. Links inside it are unlinked, never followed."""
    freed, removed, failed = 0, 0, 0
    dirs, stack = [], [base]
    while stack and not job.cancelled:
        d = stack.pop()
        dirs.append(d)
        try:
            entries = list(os.scandir(d))
        except OSError:
            failed += 1
            continue
        for e in entries:
            try:
                st = e.stat(follow_symlinks=False)
                if is_reparse(st):
                    (os.rmdir if st.st_file_attributes & 0x10 else os.unlink)(e.path)  # the link only
                elif stat.S_ISDIR(st.st_mode):
                    stack.append(e.path)
                elif _remove_file(e.path):
                    freed += st.st_size
                    removed += 1
                else:
                    failed += 1
            except OSError:
                failed += 1
    for d in reversed(dirs):
        try:
            os.rmdir(d)
        except OSError:
            pass
    return freed, removed, failed


def clean_junk(job, ids):
    with _state_lock:
        cats = {i: STATE["junk"].get(i) for i in ids}
    results = []
    freed_total = 0
    running = programs_in_use() if any(c and c["rule"].get("whole") for c in cats.values()) else []
    for n, cid in enumerate(ids):
        cat = cats.get(cid)
        if not cat or job.cancelled:
            continue
        rule = cat["rule"]
        job.progress = dict(step=n + 1, total=len(ids), label=rule["name"])
        freed, removed, failed = 0, 0, 0
        if rule["special"] == "recycle_bin":
            before, cnt = recycle_bin_info()
            if empty_recycle_bin():
                freed, removed = before, cnt
            else:
                after, _ = recycle_bin_info()
                freed = max(0, before - after)
        elif rule.get("whole"):
            if used_by(rule["meta"]["project"], running):  # started since the scan
                failed = 1
            else:
                for b in cat["bases"]:
                    if os.path.isdir(b) and not is_reparse(os.lstat(b)) and not is_protected(b):
                        f, r, x = _remove_tree(b, job)
                        freed, removed, failed = freed + f, removed + r, failed + x
        else:
            min_age = rule["min_age_h"] * 3600
            bases = cat["bases"]
            for path, size in cat["files"]:
                if job.cancelled:
                    break
                if not _inside(path, bases):
                    failed += 1
                    continue
                try:
                    st = os.lstat(path)
                    if is_reparse(st):
                        failed += 1
                        continue
                    if min_age and time.time() - st.st_mtime < min_age:
                        continue  # written again since the scan
                except FileNotFoundError:
                    continue
                except OSError:
                    failed += 1
                    continue
                if _remove_file(path):
                    freed += size
                    removed += 1
                else:
                    failed += 1  # usually "in use" by a running app
            for b in bases:
                _prune_empty_dirs(b)
        freed_total += freed
        results.append(dict(id=cid, name=rule["name"], freed=freed, removed=removed, failed=failed))
    return dict(freed=freed_total, categories=results)


# --------------------------------------------------------------------------
# Storage scan: large + old files across drives
# --------------------------------------------------------------------------
TYPES = {
    "Video": "mp4 mkv avi mov wmv flv webm m4v mts m2ts mpg mpeg 3gp prores mxf braw r3d",
    "Images": "jpg jpeg png gif bmp tif tiff psd psb raw cr2 cr3 nef arw dng heic webp exr hdr tga",
    "Audio": "mp3 wav flac aac m4a ogg wma aiff opus",
    "Archives": "zip rar 7z tar gz bz2 xz tgz zst cab",
    "Installers": "exe msi msix msixbundle appx appxbundle",
    "Disk images": "iso img vhd vhdx vmdk ova ovf qcow2 dmg wim esd",
    "Documents": "pdf doc docx ppt pptx xls xlsx odt txt csv",
    "3D & projects": "blend fbx obj glb gltf usd usdz abc c4d max ma mb drp prproj aep",
}
EXT_TYPE = {ext: t for t, exts in TYPES.items() for ext in exts.split()}

# names skipped anywhere in the tree
SKIP_DIR_NAMES = {n.lower() for n in [
    "$Recycle.Bin", "System Volume Information", "$WinREAgent", "$SysReset", "$Windows.~BT", "$Windows.~WS",
    "$GetCurrent", "Recovery", "Config.Msi", "WindowsApps", "Windows.old", "MSOCache", "$AV_ASW", "found.000",
]}
SKIP_FILE_NAMES = {"pagefile.sys", "hiberfil.sys", "swapfile.sys", "dumpstack.log.tmp", "dumpstack.log"}


def protected_roots():
    roots = []
    for var in ("WINDIR", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData"):
        v = os.environ.get(var)
        if v:
            roots.append(norm(v))
    return roots


def is_protected(path):
    p = norm(path)
    for r in protected_roots():
        if p == r or p.startswith(r + os.sep):
            return True
    parts = {x.lower() for x in p.split(os.sep)}
    return bool(parts & SKIP_DIR_NAMES) or os.path.basename(p) in SKIP_FILE_NAMES


def scan_storage(job, roots, min_size=10 * 1024 ** 2, keep=8000):
    prot = protected_roots()
    impact.install_owners(refresh=True)
    virtual = {norm(d['root']) for d in fixed_drives() if d.get('virtual')}
    heap = []  # min-heap of (size, counter, record)
    counter = 0
    types = {}
    files_seen = 0
    bytes_seen = 0
    t0 = time.time()
    for root in roots:
        stack = [os.path.abspath(root)]
        while stack:
            if job.cancelled:
                break
            d = stack.pop()
            nd = norm(d)
            if nd in prot:
                continue
            try:
                it = os.scandir(d)
            except OSError:
                continue
            with it:
                for e in it:
                    try:
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if is_reparse(st):
                        continue
                    name_l = e.name.lower()
                    if stat.S_ISDIR(st.st_mode):
                        if name_l in SKIP_DIR_NAMES:
                            continue
                        stack.append(e.path)
                        continue
                    if not stat.S_ISREG(st.st_mode) or name_l in SKIP_FILE_NAMES:
                        continue
                    size = st.st_size
                    files_seen += 1
                    bytes_seen += size
                    ext = name_l.rsplit(".", 1)[-1] if "." in name_l else ""
                    t = EXT_TYPE.get(ext, "Other")
                    tt = types.setdefault(t, [0, 0])
                    tt[0] += size
                    tt[1] += 1
                    if size >= min_size:
                        counter += 1
                        rec = (e.path, size, st.st_mtime, st.st_atime, ext, t)
                        if len(heap) < keep:
                            heapq.heappush(heap, (size, counter, rec))
                        elif size > heap[0][0]:
                            heapq.heapreplace(heap, (size, counter, rec))
                    if files_seen % 3000 == 0:
                        job.progress = dict(files=files_seen, bytes=bytes_seen, current=d,
                                            elapsed=round(time.time() - t0, 1))
    recs = sorted((r for _, _, r in heap), key=lambda r: -r[1])
    items, state = [], {}
    scan_no = next(scan_numbers)
    for i, (path, size, mtime, atime, ext, t) in enumerate(recs):
        fid = f"f{scan_no}-{i}"
        state[fid] = dict(path=path, size=size)
        items.append(dict(id=fid, path=path, name=os.path.basename(path), dir=os.path.dirname(path),
                          size=size, mtime=mtime, atime=atime, used=max(mtime, atime), ext=ext, type=t,
                          impact=impact.assess(path, ext, t, norm(path)[:3] in virtual)))
    with _state_lock:
        STATE["files"] = state
    job.progress = dict(files=files_seen, bytes=bytes_seen, current="", elapsed=round(time.time() - t0, 1))
    return dict(items=items, types=[dict(type=k, size=v[0], count=v[1]) for k, v in
                                     sorted(types.items(), key=lambda kv: -kv[1][0])],
                files=files_seen, bytes=bytes_seen, roots=roots, scanned_at=time.time())


# --------------------------------------------------------------------------
# Deleting user files
# --------------------------------------------------------------------------
class SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]


FO_DELETE = 3
FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI, FOF_WANTNUKEWARNING = 0x4, 0x10, 0x40, 0x400, 0x4000


def send_to_recycle_bin(path):
    """Move to Recycle Bin. If a file is too big for the bin, Windows asks before nuking it."""
    op = SHFILEOPSTRUCTW()
    op.wFunc = FO_DELETE
    op.pFrom = path + "\0\0"
    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI | FOF_WANTNUKEWARNING
    rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    return rc == 0 and not op.fAnyOperationsAborted and not os.path.exists(path)


def delete_files(job, ids, recycle=True):
    with _state_lock:
        recs = [(i, STATE["files"].get(i)) for i in ids]
    done, failed = [], []
    freed = 0
    for n, (fid, rec) in enumerate(recs):
        if job.cancelled:
            break
        job.progress = dict(step=n + 1, total=len(recs))
        if not rec:
            failed.append(dict(id=fid, reason="Not part of the last scan"))
            continue
        path = rec["path"]
        if is_protected(path):
            failed.append(dict(id=fid, path=path, reason="Protected system location"))
            continue
        try:
            st = os.lstat(path)
            if is_reparse(st) or not stat.S_ISREG(st.st_mode):
                failed.append(dict(id=fid, path=path, reason="Not a regular file"))
                continue
        except FileNotFoundError:
            done.append(fid)
            continue
        except OSError as e:
            failed.append(dict(id=fid, path=path, reason=str(e)))
            continue
        ok = send_to_recycle_bin(path) if recycle else _remove_file(path)
        if ok:
            freed += rec["size"]
            done.append(fid)
            with _state_lock:
                STATE["files"].pop(fid, None)
        else:
            failed.append(dict(id=fid, path=path, reason="In use, access denied or cancelled"))
    return dict(done=done, failed=failed, freed=freed, recycled=recycle)


def file_status(fid):
    """Live facts for the info dialog: does it still exist, is a program holding it open?"""
    with _state_lock:
        rec = STATE["files"].get(fid)
    if not rec:
        return None
    path = rec["path"]
    exists = os.path.exists(path)
    return dict(exists=exists, in_use=exists and impact.in_use(path))


def reveal(fid):
    with _state_lock:
        rec = STATE["files"].get(fid)
    if not rec:
        return False
    import subprocess
    subprocess.Popen(["explorer", "/select,", rec["path"]])
    return True
