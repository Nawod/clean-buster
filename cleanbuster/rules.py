"""Junk-file rules: places that only hold caches, temp files, logs and crash data.

Every rule lists base folders (env vars and globs allowed). The cleaner only
ever deletes files *inside* those bases, never the base itself, and never
follows junctions or symlinks out of them. Ideas drawn from Winapp2.ini,
Mole and BleachBit-style cleaners, trimmed to entries that are safe to wipe:
each one is rebuilt automatically by Windows or the app that owns it.

Fields
  id        stable key
  name      label in the UI
  group     section in the UI
  desc      one-line explanation of what is removed
  paths     base folders or single files (globs ok)
  pattern   fnmatch pattern for files (default "*")
  min_age_h only files untouched for this many hours (protects in-use temp files)
  admin     needs administrator rights to read/clean
  default   pre-selected after a scan
"""

SYSTEM = "Windows"
BROWSERS = "Browsers"
APPS = "Apps"
DEV = "Developer tools"

_CHROMIUM_CACHE_DIRS = ["Cache", "Code Cache", "GPUCache", "DawnCache", "DawnGraphiteCache", "DawnWebGPUCache", "GrShaderCache", "ShaderCache"]


def _chromium(root):
    """Cache folders for every profile of a Chromium browser user-data dir."""
    out = []
    for d in _CHROMIUM_CACHE_DIRS:
        out.append(root + "\\*\\" + d)          # Default, Profile 1, ...
    out += [root + "\\GrShaderCache", root + "\\ShaderCache", root + "\\Crashpad\\reports"]
    return out


RULES = [
    # ---------------- Windows ----------------
    dict(id="user_temp", name="User temporary files", group=SYSTEM,
         desc="Leftovers in %TEMP% older than 24 hours (installers, extract folders, app scratch files).",
         paths=["%TEMP%"], min_age_h=24),
    dict(id="win_temp", name="Windows temporary files", group=SYSTEM,
         desc="Files in C:\\Windows\\Temp older than 24 hours.",
         paths=["%WINDIR%\\Temp"], min_age_h=24, admin=True),
    dict(id="thumbcache", name="Thumbnail cache", group=SYSTEM,
         desc="Explorer picture/video thumbnails. Rebuilt as you browse folders.",
         paths=["%LOCALAPPDATA%\\Microsoft\\Windows\\Explorer"], pattern="thumbcache_*.db"),
    dict(id="wer_user", name="Error reports", group=SYSTEM,
         desc="Windows Error Reporting archives and queued reports.",
         paths=["%LOCALAPPDATA%\\Microsoft\\Windows\\WER\\ReportArchive",
                "%LOCALAPPDATA%\\Microsoft\\Windows\\WER\\ReportQueue",
                "%LOCALAPPDATA%\\Microsoft\\Windows\\WER\\Temp"]),
    dict(id="wer_system", name="System error reports", group=SYSTEM,
         desc="Machine-wide Windows Error Reporting files.",
         paths=["%PROGRAMDATA%\\Microsoft\\Windows\\WER\\ReportArchive",
                "%PROGRAMDATA%\\Microsoft\\Windows\\WER\\ReportQueue",
                "%PROGRAMDATA%\\Microsoft\\Windows\\WER\\Temp"], admin=True),
    dict(id="crash_dumps", name="App crash dumps", group=SYSTEM,
         desc="Memory dumps written when programs crash.",
         paths=["%LOCALAPPDATA%\\CrashDumps"]),
    dict(id="sys_dumps", name="System crash dumps", group=SYSTEM,
         desc="Blue-screen minidumps and MEMORY.DMP.",
         paths=["%WINDIR%\\Minidump", "%WINDIR%\\MEMORY.DMP", "%WINDIR%\\LiveKernelReports"], admin=True),
    dict(id="wu_cache", name="Windows Update download cache", group=SYSTEM,
         desc="Update packages that are already installed. Windows re-downloads anything it still needs.",
         paths=["%WINDIR%\\SoftwareDistribution\\Download"], admin=True),
    dict(id="delivery_opt", name="Delivery Optimization cache", group=SYSTEM,
         desc="Update pieces shared with other PCs.",
         paths=["%WINDIR%\\ServiceProfiles\\NetworkService\\AppData\\Local\\Microsoft\\Windows\\DeliveryOptimization\\Cache"],
         admin=True),
    dict(id="dx_shader", name="DirectX shader cache", group=SYSTEM,
         desc="Compiled GPU shaders. Games rebuild them on next launch.",
         paths=["%LOCALAPPDATA%\\D3DSCache"]),
    dict(id="gpu_cache", name="Graphics driver shader caches", group=SYSTEM,
         desc="NVIDIA / AMD / Intel shader caches.",
         paths=["%LOCALAPPDATA%\\NVIDIA\\DXCache", "%LOCALAPPDATA%\\NVIDIA\\GLCache",
                "%LOCALAPPDATA%\\AMD\\DxCache", "%LOCALAPPDATA%\\AMD\\GLCache", "%LOCALAPPDATA%\\AMD\\VkCache",
                "%LOCALAPPDATA%\\Intel\\ShaderCache"]),
    dict(id="win_logs", name="Old Windows setup & update logs", group=SYSTEM,
         desc="Log and .cab files in Windows\\Logs older than 7 days.",
         paths=["%WINDIR%\\Logs\\CBS", "%WINDIR%\\Logs\\DISM", "%WINDIR%\\Logs\\WindowsUpdate", "%WINDIR%\\Logs\\MoSetup"],
         min_age_h=24 * 7, admin=True),
    dict(id="recycle_bin", name="Recycle Bin", group=SYSTEM, special="recycle_bin",
         desc="Everything currently in the Recycle Bin on all drives.", paths=[], default=False),

    # ---------------- Browsers ----------------
    dict(id="chrome", name="Google Chrome cache", group=BROWSERS,
         desc="Web cache, code cache and GPU cache. History, passwords and logins are not touched.",
         paths=_chromium("%LOCALAPPDATA%\\Google\\Chrome\\User Data")),
    dict(id="edge", name="Microsoft Edge cache", group=BROWSERS,
         desc="Web cache, code cache and GPU cache. History, passwords and logins are not touched.",
         paths=_chromium("%LOCALAPPDATA%\\Microsoft\\Edge\\User Data")),
    dict(id="brave", name="Brave cache", group=BROWSERS,
         desc="Web cache, code cache and GPU cache. History, passwords and logins are not touched.",
         paths=_chromium("%LOCALAPPDATA%\\BraveSoftware\\Brave-Browser\\User Data")),
    dict(id="vivaldi", name="Vivaldi cache", group=BROWSERS,
         desc="Web cache, code cache and GPU cache.",
         paths=_chromium("%LOCALAPPDATA%\\Vivaldi\\User Data")),
    dict(id="opera", name="Opera cache", group=BROWSERS,
         desc="Web cache, code cache and GPU cache.",
         paths=["%LOCALAPPDATA%\\Opera Software\\Opera Stable\\Cache",
                "%LOCALAPPDATA%\\Opera Software\\Opera GX Stable\\Cache",
                "%APPDATA%\\Opera Software\\Opera Stable\\Code Cache",
                "%APPDATA%\\Opera Software\\Opera Stable\\GPUCache"]),
    dict(id="firefox", name="Firefox cache", group=BROWSERS,
         desc="Web cache and startup cache. Bookmarks, history and logins are not touched.",
         paths=["%LOCALAPPDATA%\\Mozilla\\Firefox\\Profiles\\*\\cache2",
                "%LOCALAPPDATA%\\Mozilla\\Firefox\\Profiles\\*\\startupCache",
                "%LOCALAPPDATA%\\Mozilla\\Firefox\\Profiles\\*\\thumbnails"]),
    dict(id="webview2", name="Embedded browser (WebView2) caches", group=BROWSERS,
         desc="Caches of apps built on Edge WebView2.",
         paths=["%LOCALAPPDATA%\\*\\EBWebView\\*\\Cache", "%LOCALAPPDATA%\\*\\EBWebView\\*\\Code Cache",
                "%LOCALAPPDATA%\\*\\*\\EBWebView\\*\\Cache", "%LOCALAPPDATA%\\*\\*\\EBWebView\\*\\Code Cache"]),

    # ---------------- Apps ----------------
    dict(id="teams", name="Microsoft Teams cache", group=APPS,
         desc="Teams (classic and new) web caches.",
         paths=["%APPDATA%\\Microsoft\\Teams\\Cache", "%APPDATA%\\Microsoft\\Teams\\Code Cache",
                "%APPDATA%\\Microsoft\\Teams\\GPUCache", "%APPDATA%\\Microsoft\\Teams\\Service Worker\\CacheStorage",
                "%LOCALAPPDATA%\\Packages\\MSTeams_8wekyb3d8bbwe\\LocalCache\\Microsoft\\MSTeams\\EBWebView\\*\\Cache",
                "%LOCALAPPDATA%\\Packages\\MSTeams_8wekyb3d8bbwe\\LocalCache\\Microsoft\\MSTeams\\EBWebView\\*\\Code Cache"]),
    dict(id="discord", name="Discord cache", group=APPS,
         desc="Images, media and code cache.",
         paths=["%APPDATA%\\discord\\Cache", "%APPDATA%\\discord\\Code Cache", "%APPDATA%\\discord\\GPUCache"]),
    dict(id="slack", name="Slack cache", group=APPS,
         desc="Images, media and code cache.",
         paths=["%APPDATA%\\Slack\\Cache", "%APPDATA%\\Slack\\Code Cache", "%APPDATA%\\Slack\\GPUCache",
                "%APPDATA%\\Slack\\Service Worker\\CacheStorage"]),
    dict(id="spotify", name="Spotify streaming cache", group=APPS,
         desc="Streamed song cache (downloaded playlists are kept in a separate folder).",
         paths=["%LOCALAPPDATA%\\Spotify\\Data", "%LOCALAPPDATA%\\Spotify\\Browser\\Cache"]),
    dict(id="steam", name="Steam web cache", group=APPS,
         desc="Steam store/browser cache and old dumps. Games are not touched.",
         paths=["%LOCALAPPDATA%\\Steam\\htmlcache", "%PROGRAMFILES(X86)%\\Steam\\dumps", "%PROGRAMFILES(X86)%\\Steam\\logs"]),
    dict(id="zoom", name="Zoom logs", group=APPS,
         desc="Zoom client logs.", paths=["%APPDATA%\\Zoom\\logs"]),
    dict(id="adobe_media", name="Adobe media cache", group=APPS, default=False,
         desc="Premiere/After Effects conformed audio & peak files. Rebuilt when projects reopen (takes time).",
         paths=["%APPDATA%\\Adobe\\Common\\Media Cache Files", "%APPDATA%\\Adobe\\Common\\Media Cache",
                "%APPDATA%\\Adobe\\Common\\Peak Files"]),

    # ---------------- Developer tools ----------------
    dict(id="vscode", name="VS Code caches & logs", group=DEV,
         desc="Editor web cache, cached extension installers and logs. Settings/extensions are kept.",
         paths=["%APPDATA%\\Code\\Cache", "%APPDATA%\\Code\\CachedData", "%APPDATA%\\Code\\CachedExtensionVSIXs",
                "%APPDATA%\\Code\\Code Cache", "%APPDATA%\\Code\\GPUCache", "%APPDATA%\\Code\\logs",
                "%APPDATA%\\Cursor\\Cache", "%APPDATA%\\Cursor\\CachedData", "%APPDATA%\\Cursor\\logs"]),
    dict(id="npm", name="npm cache", group=DEV,
         desc="Downloaded package tarballs. npm re-downloads on demand.",
         paths=["%LOCALAPPDATA%\\npm-cache\\_cacache", "%LOCALAPPDATA%\\npm-cache\\_logs"]),
    dict(id="yarn", name="Yarn cache", group=DEV,
         desc="Downloaded package archives.", paths=["%LOCALAPPDATA%\\Yarn\\Cache"]),
    dict(id="pip", name="pip cache", group=DEV,
         desc="Downloaded Python wheels.", paths=["%LOCALAPPDATA%\\pip\\Cache"]),
    dict(id="nuget", name="NuGet HTTP cache", group=DEV,
         desc="Downloaded NuGet metadata/packages cache (not the global packages folder).",
         paths=["%LOCALAPPDATA%\\NuGet\\v3-cache", "%LOCALAPPDATA%\\NuGet\\plugins-cache"]),
    dict(id="gradle", name="Gradle caches", group=DEV, default=False,
         desc="Downloaded Gradle dependencies and build caches. Next build re-downloads them.",
         paths=["%USERPROFILE%\\.gradle\\caches"]),
    dict(id="go_build", name="Go build cache", group=DEV,
         desc="Compiled Go build artifacts.", paths=["%LOCALAPPDATA%\\go-build"]),
]

# What happens after cleaning: (level, [effects]). level: safe | caution | risky
_BROWSER = ("safe", ["Pages, images and scripts are downloaded again, so sites load a little slower the first time.",
                     "You stay signed in. History, bookmarks, passwords and extensions are not touched.",
                     "Files in use while the browser is open are skipped; close it first to clean everything."])
_APPCACHE = ("safe", ["The app re-downloads images and media as needed and may feel slower briefly.",
                      "Your account, messages and settings are not affected."])
_DEVCACHE = ("safe", ["Nothing breaks. The next install/build re-downloads what it needs, so it needs internet "
                      "and takes longer once."])
IMPACT = {
    "user_temp": ("safe", ["Leftovers from installers and apps. Only files older than 24 hours are removed, so "
                           "running setups are not disturbed.", "Nothing depends on these files."]),
    "win_temp": ("safe", ["Windows' own scratch files older than 24 hours.", "Nothing depends on them."]),
    "thumbcache": ("safe", ["Explorer re-creates thumbnails as you open folders; picture folders may show "
                            "blank icons for a moment.", "Your actual photos and videos are not touched."]),
    "wer_user": ("safe", ["You lose old crash reports that Windows would send to Microsoft.",
                          "No program depends on them."]),
    "wer_system": ("safe", ["You lose old crash reports. No program depends on them."]),
    "crash_dumps": ("safe", ["You lose memory dumps of past app crashes, only useful to developers debugging them.",
                             "No program depends on them."]),
    "sys_dumps": ("safe", ["You lose blue-screen dump files, used only to diagnose past system crashes.",
                           "Keep them if a technician is investigating crashes."]),
    "wu_cache": ("safe", ["Installed updates stay installed and can still be uninstalled.",
                          "If an update is still pending, Windows simply downloads it again.",
                          "Best done when Windows Update is not busy installing."]),
    "delivery_opt": ("safe", ["Your PC stops sharing already-downloaded update pieces with other PCs.",
                              "Nothing breaks; updates download normally."]),
    "dx_shader": ("safe", ["Games rebuild compiled shaders on next launch; the first load or first minutes may stutter."]),
    "gpu_cache": ("safe", ["Games and apps rebuild GPU shaders on next launch; expect brief stutter or longer "
                           "loading the first time."]),
    "win_logs": ("safe", ["Old setup and update logs are removed. Only needed when troubleshooting a failed "
                          "Windows update."]),
    "recycle_bin": ("caution", ["Everything in the Recycle Bin is deleted for good and can no longer be restored.",
                                "Check it first if you might want something back."]),
    "chrome": _BROWSER, "edge": _BROWSER, "brave": _BROWSER, "vivaldi": _BROWSER, "opera": _BROWSER,
    "firefox": ("safe", _BROWSER[1]),
    "webview2": ("safe", ["Apps built on Edge WebView2 reload their web content; they may start slower once.",
                          "Logins and settings are kept."]),
    "teams": _APPCACHE, "discord": _APPCACHE, "slack": _APPCACHE,
    "spotify": ("safe", ["Recently streamed songs are streamed again (uses data).",
                         "Songs you downloaded for offline listening are stored separately and kept."]),
    "steam": ("safe", ["Steam's store pages and old crash logs are removed. Games, saves and downloads are not touched."]),
    "zoom": ("safe", ["Old Zoom logs are removed. Recordings and settings are kept."]),
    "adobe_media": ("caution", ["Premiere Pro / After Effects must rebuild audio and preview files when you reopen "
                                "projects, which can take a long time for big projects.",
                                "Your projects and footage are not touched."]),
    "vscode": ("safe", ["VS Code rebuilds its caches; old logs are removed.",
                        "Settings, extensions and open workspaces are kept."]),
    "npm": _DEVCACHE, "yarn": _DEVCACHE, "pip": _DEVCACHE, "nuget": _DEVCACHE, "go_build": _DEVCACHE,
    "gradle": ("caution", ["Every Gradle/Android project re-downloads all dependencies on the next build, "
                           "which can take a long time and needs internet.",
                           "Offline builds will fail until then."]),
}

for _r in RULES:
    _r.setdefault("impact", IMPACT.get(_r["id"], ("safe", ["Rebuilt automatically by the app that owns it."])))
    _r.setdefault("pattern", "*")
    _r.setdefault("min_age_h", 0)
    _r.setdefault("admin", False)
    _r.setdefault("default", True)
    _r.setdefault("special", None)
