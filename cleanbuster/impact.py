"""What happens if a file is deleted?

assess() looks at where a file lives, what type it is and which installed
program owns its folder, and returns:
    level    "safe" | "caution" | "risky"
    title    one-line verdict
    effects  list of plain-language consequences
    owner    program/game the file belongs to (or None)
    fix      how to get it back / the better way to free the space (or None)
It is a heuristic: it never opens the file, so it is fast enough to run on
thousands of scan results.
"""
import ctypes
import os
import re
import winreg

SAFE, CAUTION, RISKY = "safe", "caution", "risky"
LEVEL_ORDER = {SAFE: 0, CAUTION: 1, RISKY: 2}

SEP = os.sep
MEDIA = {"Video", "Images", "Audio", "Documents"}
MODEL_EXT = {"safetensors", "ckpt", "gguf", "ggml", "pt", "pth", "onnx", "tflite", "pb", "h5"}
VM_EXT = {"vmdk", "vdi", "qcow2", "vhd", "vhdx", "avhdx", "vmem", "vmsn", "nvram", "vmss", "sav", "ova", "ovf"}
DB_EXT = {"db", "sqlite", "sqlite3", "mdf", "ldf", "ndf", "edb", "jrs", "accdb", "mdb", "frm", "ibd", "realm", "ldb"}
BINARY_EXT = {"dll", "sys", "ocx", "drv", "so", "pyd", "node", "jar", "dat", "pak", "bundle", "asar", "assets",
              "bnk", "pck", "vpk", "upk", "uasset", "forge", "big", "arc", "res", "rpf", "cache", "idx"}
BACKUP_EXT = {"bak", "tib", "tibx", "vbk", "vib", "wbcat", "mrimg", "adi", "gho", "backup", "old"}
TEMP_EXT = {"tmp", "temp", "log", "dmp", "etl", "crdownload", "part", "partial", "!ut", "download"}
PROJECT_EXT = {"blend", "blend1", "drp", "drt", "prproj", "aep", "psd", "psb", "kra", "c4d", "max", "ma", "mb",
               "hip", "fla", "aup3", "flp", "als", "cpr", "ptx", "sesx", "veg", "kdenlive", "mlt", "fcpbundle"}


def _n(p):
    return os.path.normcase(os.path.abspath(p)).rstrip(SEP)


def _has(p, *parts):
    return any((SEP + x.lower() + SEP) in p for x in parts)


# ------------------------------------------------------------------ owners

_OWNERS = None
_GENERIC_DIRS = None


def install_owners(refresh=False):
    """[(normcased install folder, program name)] longest path first."""
    global _OWNERS, _GENERIC_DIRS
    if _OWNERS is not None and not refresh:
        return _OWNERS
    generic = set()
    for v in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData", "LOCALAPPDATA", "APPDATA",
              "USERPROFILE", "SystemDrive", "WINDIR"):
        if os.environ.get(v):
            generic.add(_n(os.environ[v] + ("\\" if v == "SystemDrive" else "")))
    generic |= {_n(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs"))}
    _GENERIC_DIRS = generic
    out = {}
    keys = [(winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY), (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY),
            (winreg.HKEY_CURRENT_USER, 0)]
    for hive, view in keys:
        try:
            root = winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", 0, winreg.KEY_READ | view)
        except OSError:
            continue
        with root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                try:
                    with winreg.OpenKey(root, winreg.EnumKey(root, i)) as k:
                        name = winreg.QueryValueEx(k, "DisplayName")[0]
                        try:
                            loc = winreg.QueryValueEx(k, "InstallLocation")[0]
                        except OSError:
                            loc = ""
                        if not loc:
                            try:
                                icon = winreg.QueryValueEx(k, "DisplayIcon")[0]
                                icon = re.sub(r",\s*-?\d+$", "", icon.strip().strip('"')).strip('"')
                                loc = os.path.dirname(icon) if icon.lower().endswith(".exe") else ""
                            except OSError:
                                loc = ""
                except OSError:
                    continue
                loc = (loc or "").strip().strip('"')
                if not name or len(loc) < 4:
                    continue
                nl = _n(loc)
                if nl in generic or len(nl) <= 3:
                    continue
                out.setdefault(nl, name)
    _OWNERS = sorted(out.items(), key=lambda kv: -len(kv[0]))
    return _OWNERS


def owner_of(p):
    for loc, name in install_owners():
        if p == loc or p.startswith(loc + SEP):
            return name
    m = re.search(r"\\steamapps\\common\\([^\\]+)", p)
    if m:
        return f"Steam game “{_title(m.group(1))}”"
    m = re.search(r"\\epic games\\([^\\]+)", p)
    if m and m.group(1) not in ("launcher", "epic online services"):
        return f"Epic Games title “{_title(m.group(1))}”"
    return None


def _title(s):
    return s if any(c.isupper() for c in s) else s.title()


def _in_system_temp(p):
    """Only Windows' real temp folders, not any folder that happens to be called Temp."""
    roots = {os.environ.get("TEMP"), os.environ.get("TMP"),
             os.path.join(os.environ.get("LOCALAPPDATA", ""), "Temp"),
             os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Temp")}
    return any(r and p.startswith(_n(r) + SEP) for r in roots)


def _cloud_root(p):
    roots = []
    for v in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        if os.environ.get(v):
            roots.append((_n(os.environ[v]), "OneDrive"))
    home = os.environ.get("USERPROFILE", "")
    for sub, name in (("Dropbox", "Dropbox"), ("Google Drive", "Google Drive"), ("iCloudDrive", "iCloud Drive"),
                      ("MEGA", "MEGA"), ("pCloud Drive", "pCloud")):
        roots.append((_n(os.path.join(home, sub)), name))
    for r, name in roots:
        if p.startswith(r + SEP):
            return name
    if "\\my drive\\" in p or "\\shared drives\\" in p:
        return "Google Drive"
    return None


# ------------------------------------------------------------------ assess

def assess(path, ext, ftype, virtual_drive=False):
    p = _n(path)
    name = os.path.basename(p)
    downloads = _has(p, "downloads")
    in_user = p.startswith(_n(os.environ.get("USERPROFILE", "C:\\Users\\x")) + SEP)
    appdata = _has(p, "appdata")
    owner = owner_of(p)
    cloud = _cloud_root(p) or ("this cloud drive" if virtual_drive else None)
    extra = []
    if cloud:
        extra.append(f"It is synced with {cloud}: deleting it here also deletes it from the cloud and your other devices.")

    def out(level, title, effects, fix=None, own=owner):
        return dict(level=level, title=title, effects=effects + extra, owner=own, fix=fix)

    # --- virtual machines / WSL / Docker
    if ext in ("vhdx", "vhd") and ("ext4.vhdx" in name or _has(p, "wsl", "docker", "docker desktop", "rancher-desktop")
                                   or re.search(r"\\packages\\[^\\]*(canonical|ubuntu|debian|kali|suse|wsl)", p)):
        which = "Docker" if "docker" in p else "a WSL Linux distribution"
        return out(RISKY, f"Virtual disk of {which}",
                   [f"This single file holds the whole of {which}: every file, program and container inside it.",
                    f"Deleting it breaks {which}; it will not start until reinstalled, and everything inside is lost."],
                   fix="To shrink it safely, delete files inside Linux/Docker (e.g. `docker system prune`) "
                       "or unregister the distro with `wsl --unregister <name>`.")
    if ext in VM_EXT:
        return out(RISKY, "Virtual machine disk or state file",
                   ["A virtual machine (Hyper-V, VirtualBox, VMware…) uses this file as its hard drive or memory snapshot.",
                    "Deleting it stops that VM from starting and its data is lost."],
                   fix="Remove the VM from inside its manager app if you no longer need it.")

    # --- version control / dev
    if _has(p, ".git"):
        return out(RISKY, "Part of a Git repository",
                   ["Git stores your project history in this folder.",
                    "Deleting it corrupts the repository: history, branches or unpushed commits can be lost."],
                   fix="Run `git gc` inside the repository to compact it instead.")
    if _has(p, "site-packages") and not _has(p, ".venv", "venv", "env") and re.search(r"\\python\d*\\lib\\", p):
        pkg = p.split(SEP + "site-packages" + SEP, 1)[1].split(SEP)[0]
        return out(CAUTION, f"Installed Python package “{pkg}”",
                   [f"Part of the “{pkg}” package in your main Python installation.",
                    f"Every script or tool that imports {pkg} will crash until it is reinstalled."],
                   fix=f"Remove it properly with `pip uninstall {pkg}`.", own="Python")
    if _has(p, "node_modules", "site-packages", ".venv", "venv", ".gradle", ".m2", ".nuget"):
        if not owner:
            return out(CAUTION, "Project dependency",
                       ["A downloaded library used by a code project.",
                        "The project will fail to build or run until dependencies are reinstalled."],
                       fix="Reinstall later with the project's package manager (npm install, pip install -r …).")

    # --- programs / games
    if owner:
        return out(RISKY, f"Part of {owner}",
                   [f"This file belongs to {owner}.",
                    f"Deleting it will most likely stop {owner} from working, or force a repair or re-download."],
                   fix=f"To free this space, uninstall {owner} (Unused apps page) instead of deleting single files."
                   + (" In Steam you can also use “Verify integrity of game files” to restore it." if "steam" in owner.lower() else ""))
    if ext in BINARY_EXT or ext == "exe" and not downloads:
        return out(RISKY, "Program or game data file",
                   ["This looks like part of an installed or portable program (code library, game data or resource pack).",
                    "Programs that rely on it may crash or refuse to start."],
                   fix="Uninstall the program it belongs to instead.")

    # --- data stores
    if ext == "pst":
        return out(RISKY, "Outlook mail archive (.pst)",
                   ["Contains emails, contacts and calendar items stored only on this PC.",
                    "Deleting it permanently loses that mail unless you have another copy."])
    if ext == "ost":
        return out(CAUTION, "Outlook offline mailbox cache (.ost)",
                   ["A local copy of a mailbox that also lives on the mail server.",
                    "Outlook re-downloads it next time (can take a while). Close Outlook first."])
    if ext in DB_EXT:
        return out(RISKY, "Database file",
                   ["An app stores its data (library, history, settings or records) in this database.",
                    "Deleting it can reset the app or lose the data it holds."])
    if ext in MODEL_EXT or (_has(p, "models", "checkpoints", "loras", ".ollama", "huggingface") and ext in ("bin", "")):
        return out(CAUTION, "AI model file",
                   ["A downloaded AI model (e.g. for ComfyUI, Stable Diffusion, Ollama or LM Studio).",
                    "Apps or workflows that use this model will fail until it is downloaded again."],
                   fix="Usually re-downloadable from where it came from (Hugging Face, Civitai, ollama pull).")

    # --- disposable
    if ext in TEMP_EXT or _in_system_temp(p):
        return out(SAFE, "Temporary or log file",
                   ["Scratch data, logs or an unfinished download.",
                    "Nothing depends on it; the app that made it creates a new one if needed."])
    if _has(p, "cache", "caches", ".cache", "cache2", "code cache", "gpucache", "shadercache", "dxcache", "media cache files"):
        return out(SAFE, "Cache file",
                   ["Stored only to make an app faster.",
                    "The app rebuilds it automatically; things may load a bit slower the first time."])

    # --- backups
    if ext in BACKUP_EXT or "backup" in name or _has(p, "mobilesync", "backup", "backups"):
        return out(CAUTION, "Backup",
                   ["This looks like a backup (phone, app or system backup).",
                    "No software breaks, but if it is your only backup you lose the ability to restore from it."])

    # --- downloads
    if downloads:
        if ftype == "Installers" or ext in ("msi", "exe", "msix"):
            return out(SAFE, "Downloaded installer",
                       ["A setup file you downloaded. The program it installed stays installed.",
                        "You only lose the installer; download it again if you ever need to reinstall."])
        if ftype == "Archives":
            return out(SAFE, "Downloaded archive",
                       ["A compressed download (zip/rar/7z). Nothing depends on it.",
                        "Check you have already extracted what you need from it."])
        if ftype == "Disk images":
            return out(SAFE, "Downloaded disk image",
                       ["An ISO/IMG download (e.g. an OS installer).",
                        "Nothing depends on it unless it is mounted or a virtual machine boots from it."])

    if ftype == "Disk images":
        return out(CAUTION, "Disk image",
                   ["An ISO/IMG/WIM image. Nothing breaks unless it is mounted, or a virtual machine "
                    "or tool uses it as a drive.", "If you made this image yourself it may be your only copy."])

    if _has(p, "user data") and re.search(r"\\(chrome|edge|brave-browser|vivaldi|chromium)\\user data\\", p) \
            or _has(p, "firefox") and _has(p, "profiles"):
        return out(CAUTION, "Browser profile data",
                   ["Part of your browser profile: site storage, extensions, history or offline data.",
                    "The browser may lose that data, sign you out of sites, or reset extensions. Close the browser first."],
                   fix="Clear it from the browser's own settings (Privacy → Clear browsing data) instead.")
    if appdata:
        return out(CAUTION, "App data",
                   ["Stored by an app in your AppData folder (settings, downloads, offline content or saves).",
                    "The app may lose settings or data, or re-download content next time it starts."])

    if ext in PROJECT_EXT or ftype == "3D & projects":
        return out(CAUTION, "Project file",
                   ["A project file from a creative app (Blender, Resolve, Premiere, Photoshop…).",
                    "No software breaks, but the project and your edits are gone unless backed up."])

    if ftype in MEDIA:
        kind = {"Video": "video", "Images": "image", "Audio": "audio file", "Documents": "document"}[ftype]
        return out(CAUTION, f"Your own {kind}",
                   [f"A personal {kind}. No program depends on it, so nothing will break.",
                    "But it cannot be recovered unless it is backed up elsewhere (Recycle Bin lets you undo)."])

    if ftype == "Archives":
        return out(CAUTION, "Archive",
                   ["A compressed file (zip/rar/7z). Usually nothing depends on it.",
                    "It may be a backup or the only copy of what is inside: check before removing."])

    return out(CAUTION, "Unknown file type",
               [f"Clean Buster can't tell what uses “.{ext}” files." if ext else "This file has no extension, so its use is unclear.",
                "Look at the folder it is in. If unsure, move it to the Recycle Bin rather than deleting it permanently."])


# ------------------------------------------------------------------ live checks

def in_use(path):
    """True if a running program has the file open without sharing (deleting would fail)."""
    k32 = ctypes.windll.kernel32
    k32.CreateFileW.restype = ctypes.c_void_p
    GENERIC_READ, OPEN_EXISTING, ATTR = 0x80000000, 3, 0x80
    h = k32.CreateFileW(path, GENERIC_READ, 0, None, OPEN_EXISTING, ATTR, None)
    if h in (None, ctypes.c_void_p(-1).value):
        return k32.GetLastError() == 32  # ERROR_SHARING_VIOLATION
    k32.CloseHandle(ctypes.c_void_p(h))
    return False
