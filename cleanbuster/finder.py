"""Finds junk that has no fixed address.

Fixed locations live in rules.py. This module looks through the local drives
for folders that are recognisable by name *and* by what sits next to them:
  temp      folders called Temp / tmp (some tools, e.g. Claude Code, keep their own)
  build     output of web builds (.next, .nuxt ...) next to a package.json
  packages  node_modules next to a package.json, Python environments with pyvenv.cfg
  testcache __pycache__, .pytest_cache and similar
  appcache  web caches of any Electron / WebView2 app in AppData
Every hit becomes an ordinary junk rule, so the engine's safety checks apply.
"""
import hashlib
import os
import re
import time

from . import impact, settings

TEMP_GROUP = "Temp folders found on your drives"
BUILD_GROUP = "Project build output"
PKG_GROUP = "Project packages"
TEST_GROUP = "Code caches"
APP_GROUP = "Other app caches"
CUSTOM_GROUP = "Your folders"

TEMP_NAMES = {"temp", "tmp", ".tmp", ".temp"}
BUILD_NAMES = {".next", ".nuxt", ".svelte-kit", ".parcel-cache", ".turbo", ".angular"}
TEST_NAMES = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
VENV_NAMES = {".venv", "venv", "env"}
WEB_CACHES = {"cache", "code cache", "gpucache", "dawncache", "dawngraphitecache", "dawnwebgpucache",
              "grshadercache", "shadercache"}
SKIP = {"windows", "program files", "program files (x86)", "programdata", "appdata", "$recycle.bin",
        "system volume information", "windowsapps", "windows.old", "recovery", "config.msi", "perflogs",
        "$winreagent", "$sysreset", ".git", ".svn", ".hg", "site-packages", "steamapps", "node_modules"}
PROJECT_MARKERS = {".git", "package.json", "pyproject.toml", "requirements.txt", "cargo.toml", "go.mod", "pom.xml",
                   "build.gradle", "setup.py"}
MAX_DEPTH = 9
MIN_FOUND = 1024 ** 2  # found folders smaller than this are not worth a row
REPARSE = 0x400


def _rid(path):
    return "found:" + hashlib.sha1(os.path.normcase(path).encode("utf-8", "replace")).hexdigest()[:14]


def _rule(path, name, group, desc, level, effects, kind, paths=None, whole=False, default=False, min_age_h=0, **meta):
    return dict(id=_rid(path), name=name, group=group, desc=desc, paths=paths or [path], literal=True, whole=whole,
                default=default, min_age_h=min_age_h, impact=(level, effects), pattern="*", admin=False, special=None,
                found=True, meta=dict(kind=kind, path=path, **meta))


def idle_text(days):
    if days is None:
        return "Last change unknown"
    if days < 2:
        return "Project changed in the last 2 days"
    if days < 60:
        return f"Project last changed {int(days)} days ago"
    if days < 730:
        return f"Project last changed {int(days / 30.4)} months ago"
    return f"Project last changed {int(days / 365)} years ago"


def _subdirs(d):
    """(folder entries, lower-case file names) of d, junctions and links left out."""
    dirs, files = [], set()
    try:
        with os.scandir(d) as it:
            for e in it:
                try:
                    if e.stat(follow_symlinks=False).st_file_attributes & REPARSE:
                        continue
                    if e.is_dir(follow_symlinks=False):
                        dirs.append(e)
                    else:
                        files.add(e.name.lower())
                except OSError:
                    continue
    except OSError:
        pass
    return dirs, files


def project_idle_days(project, limit=4000):
    """Days since the newest change to the project's own files (dependencies and build output ignored)."""
    ignore = BUILD_NAMES | TEST_NAMES | VENV_NAMES | TEMP_NAMES | {"node_modules", "objects"}
    newest, seen = 0, 0
    stack = [(project, 0)]
    while stack and seen < limit:
        d, depth = stack.pop()
        try:
            entries = list(os.scandir(d))
        except OSError:
            continue
        for e in entries:
            seen += 1
            try:
                st = e.stat(follow_symlinks=False)
                if st.st_file_attributes & REPARSE:
                    continue
                if e.is_dir(follow_symlinks=False):
                    if depth < 5 and e.name.lower() not in ignore:
                        stack.append((e.path, depth + 1))
                else:
                    newest = max(newest, st.st_mtime)
            except OSError:
                continue
    return max(0, (time.time() - newest) / 86400) if newest else None


def _temp_rule(path):
    return _rule(path, path, TEMP_GROUP,
                 "Files older than 24 hours. Creative project files (.blend, .psd …) are kept.", "caution",
                 ["Tools that use this folder create new temp files when they need them.",
                  "Only files untouched for 24 hours are removed. Creative project files such as Blender autosaves are kept.",
                  "The folder is recognised by its name only. Open it first to check that you did not store anything "
                  "of your own there."],
                 "temp", min_age_h=24)


def find_on_drives(roots, job=None):
    out, code, projects = [], [], {}

    def idle(project):
        if project not in projects:
            projects[project] = project_idle_days(project)
        return projects[project]

    looked = 0
    stack = [(os.path.abspath(r), 0) for r in roots]
    while stack and not (job and job.cancelled):
        d, depth = stack.pop()
        looked += 1
        if job and looked % 300 == 0:
            job.progress = dict(job.progress, label=f"drives for temp and project folders: {d}")
        dirs, files = _subdirs(d)
        proj = os.path.basename(d) or d
        # Packages below a dot-folder (.claude, .codex, .vscode ...) belong to an installed tool, not to a project.
        tool = any(part.startswith(".") for part in d.split(os.sep))
        for e in dirs:
            n, p = e.name.lower(), e.path
            if n == "node_modules":
                if "package.json" in files and not tool and (idle(d) or 0) < 365 * 20:  # npm archives are dated 1985
                    out.append(_rule(p, f"{proj}  ›  node_modules", PKG_GROUP, f"{idle_text(idle(d))}. {d}", "caution", [
                        "The project does not run until you install its packages again (npm install, pnpm install or yarn).",
                        "Reinstalling needs internet. Your own source code is not touched.",
                        "Skipped when a running program is using the project."],
                        "packages", whole=True, project=d, idle=idle(d)))
            elif n in VENV_NAMES and os.path.isfile(os.path.join(p, "pyvenv.cfg")):
                if tool:
                    continue
                has_list = bool(files & {"requirements.txt", "pyproject.toml", "pipfile", "environment.yml"})
                out.append(_rule(p, f"{proj}  ›  {e.name}", PKG_GROUP, f"{idle_text(idle(d))}. {d}",
                                 "caution" if has_list else "risky", [
                    "The Python project does not run until you create its environment again and reinstall its packages.",
                    "Your own scripts are not touched." if has_list else
                    "No requirements file was found, so you would have to work out the needed packages yourself."],
                    "packages", whole=True, project=d, idle=idle(d)))
            elif n in BUILD_NAMES:
                if ("package.json" in files or "angular.json" in files) and not tool:
                    out.append(_rule(p, f"{proj}  ›  {e.name}", BUILD_GROUP, f"{idle_text(idle(d))}. {d}", "caution", [
                        "This is generated from your source code, which is not touched.",
                        "A site or app you start from this folder needs to be built again first (for example: npm run build).",
                        "Skipped when a running program is using the project."],
                        "build", whole=True, project=d, idle=idle(d)))
            elif n in TEST_NAMES:
                code.append(p)
            elif n in SKIP or depth + 1 > MAX_DEPTH:
                continue
            else:
                if n in TEMP_NAMES:
                    inner_dirs, inner_files = _subdirs(p)
                    inside = {x.name.lower() for x in inner_dirs} | inner_files
                    if not inside & PROJECT_MARKERS and not impact.owner_of(impact._n(p)):
                        out.append(_temp_rule(p))
                        continue
                stack.append((p, depth + 1))
    if code:
        out.append(_rule("code-caches", "Python bytecode and test caches", TEST_GROUP,
                         f"{len(code):,} __pycache__, .pytest_cache and similar folders in your projects.", "safe",
                         ["Python and the test tools create these again on the next run."],
                         "testcache", paths=code, default=True))
    return out


def _app_name(path, bases):
    for b in bases:
        if os.path.normcase(path).startswith(os.path.normcase(b) + os.sep):
            parts = path[len(b) + 1:].split(os.sep)
            if parts[0].lower() == "packages" and len(parts) > 1:
                return re.sub(r"^[0-9A-F]{6,}\.", "", parts[1].split("_")[0], flags=re.I).replace(".", " ")
            if parts[0].lower() in ("microsoft", "google", "programs") and len(parts) > 1:
                return f"{parts[0]} {parts[1]}"
            return parts[0]
    return os.path.basename(path)


def find_app_caches(bases=None, job=None):
    """Web caches of Electron / WebView2 apps: folders that hold at least two of Chromium's cache names."""
    bases = bases or [os.environ[v] for v in ("LOCALAPPDATA", "APPDATA") if os.environ.get(v)]
    apps = {}
    stack = [(b, 0) for b in bases]
    while stack and not (job and job.cancelled):
        d, depth = stack.pop()
        dirs, _ = _subdirs(d)
        hits = [e for e in dirs if e.name.lower() in WEB_CACHES]
        if len(hits) >= 2:
            apps.setdefault(_app_name(d, bases), []).extend(e.path for e in hits)
        if depth < 7:
            stack += [(e.path, depth + 1) for e in dirs
                      if e.name.lower() not in WEB_CACHES and e.name.lower() not in ("temp", "node_modules", "indexeddb")]
    return [_rule("appcache:" + name, f"{name} cache", APP_GROUP, "Web cache, code cache and GPU cache of this app.", "safe",
                  ["The app downloads pages and images again when it needs them and may start slower once.",
                   "Accounts, messages and settings are not touched. Close the app first to clean everything."],
                  "appcache", paths=paths, default=True) for name, paths in sorted(apps.items())]


# ------------------------------------------------------------------ folders added by the user

def check_custom(path):
    """None if the folder may be added, otherwise the reason why not."""
    from . import engine
    p = engine.norm(path)
    if not os.path.isdir(p):
        return "That folder does not exist."
    if len(p) <= 3:
        return "A whole drive is too much. Choose a folder."
    if engine.is_protected(p):
        return "That is a protected system folder."
    home = engine.norm(os.environ.get("USERPROFILE", ""))
    keep = {home} | {os.path.join(home, x) for x in (
        "desktop", "documents", "pictures", "videos", "music", "downloads", "appdata", r"appdata\local",
        r"appdata\roaming", r"appdata\locallow", "onedrive")}
    for v in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        if os.environ.get(v):
            keep.add(engine.norm(os.environ[v]))
    if p in keep or home.startswith(p + os.sep):
        return "That folder holds your personal files. Choose a temp or cache folder inside it."
    return None


def custom_rules():
    return [_rule(p, p, CUSTOM_GROUP, "A folder you added. Everything in it older than 24 hours.", "caution",
                  ["Every file in this folder that has not changed for 24 hours is deleted permanently, whatever it is.",
                   "Creative project files (.blend, .psd …) are kept."], "custom", min_age_h=24)
            for p in settings.custom_folders() if not check_custom(p)]


def find_all(job, roots):
    """All rules that are not at a fixed address. Folders the user added win over the same folder found by name."""
    found = custom_rules()
    mine = [impact._n(r["meta"]["path"]) for r in found]
    hits = find_on_drives(roots, job)
    have = {impact._n(r["meta"]["path"]) for r in hits}
    local = impact._n(os.environ.get("LOCALAPPDATA", "?"))
    for v in ("TEMP", "TMP", "CLAUDE_CODE_TMPDIR"):  # a tool's own temp folder with an unusual name
        t = os.environ.get(v)
        if t and not check_custom(t) and impact._n(t) not in have and not impact._n(t).startswith(local):
            hits.append(_temp_rule(os.path.abspath(t)))
            have.add(impact._n(t))

    def covered(r):
        p = impact._n(r["meta"]["path"])
        return any(p == m or p.startswith(m + os.sep) for m in mine)

    return found + [r for r in hits if not covered(r)] + find_app_caches(job=job)
