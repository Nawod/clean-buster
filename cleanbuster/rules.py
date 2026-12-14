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
         desc="Leftovers in your Windows temp folder older than 24 hours (installers, extract folders, app scratch files).",
         paths=["%LOCALAPPDATA%\\Temp"], min_age_h=24),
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

    dict(id="updaters", name="Leftover app updaters", group=SYSTEM,
         desc="Installers that apps downloaded to update themselves, older than 24 hours.",
         paths=["%LOCALAPPDATA%\\*-updater"], min_age_h=24),
    dict(id="inet_cache", name="Windows web cache", group=SYSTEM,
         desc="Web files cached by Windows components and older programs.",
         paths=["%LOCALAPPDATA%\\Microsoft\\Windows\\INetCache"], min_age_h=24),
    dict(id="nv_download", name="Old NVIDIA driver downloads", group=SYSTEM,
         desc="Driver installers downloaded by the NVIDIA app.",
         paths=["%PROGRAMDATA%\\NVIDIA Corporation\\Downloader"], min_age_h=24 * 7, admin=True),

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
    dict(id="browser_offline", name="Offline site data", group=BROWSERS, default=False,
         desc="Files that websites stored in Chrome, Edge and Brave so they open faster or work offline.",
         paths=["%LOCALAPPDATA%\\Microsoft\\Edge\\User Data\\*\\Service Worker\\CacheStorage",
                "%LOCALAPPDATA%\\Google\\Chrome\\User Data\\*\\Service Worker\\CacheStorage",
                "%LOCALAPPDATA%\\BraveSoftware\\Brave-Browser\\User Data\\*\\Service Worker\\CacheStorage"]),

    # ---------------- Apps ----------------
    dict(id="whatsapp", name="WhatsApp cache", group=APPS,
         desc="Web cache and code cache of WhatsApp Desktop.",
         paths=["%LOCALAPPDATA%\\Packages\\*WhatsAppDesktop*\\LocalCache\\EBWebView\\*\\" + d
                for d in ("Cache", "Code Cache", "GPUCache")]),
    dict(id="whatsapp_offline", name="WhatsApp offline data", group=APPS, default=False,
         desc="Photos, videos and app files WhatsApp keeps on this PC.",
         paths=["%LOCALAPPDATA%\\Packages\\*WhatsAppDesktop*\\LocalCache\\EBWebView\\*\\Service Worker\\CacheStorage"]),
    dict(id="telegram", name="Telegram media cache", group=APPS,
         desc="Photos and videos cached by Telegram Desktop.",
         paths=["%APPDATA%\\Telegram Desktop\\tdata\\user_data\\cache",
                "%APPDATA%\\Telegram Desktop\\tdata\\user_data\\media_cache"]),
    dict(id="capcut_logs", name="CapCut logs and web cache", group=APPS,
         desc="Log files and the built-in browser's cache.",
         paths=["%LOCALAPPDATA%\\CapCut\\User Data\\Log", "%LOCALAPPDATA%\\CapCut\\User Data\\CEF\\Cache"]),
    dict(id="capcut_cache", name="CapCut downloads cache", group=APPS, default=False,
         desc="Effects, fonts, music and previews CapCut downloaded.",
         paths=["%LOCALAPPDATA%\\CapCut\\User Data\\Cache"]),
    dict(id="sync_logs", name="OneDrive and Google Drive logs", group=APPS,
         desc="Sync logs older than 24 hours. Your synced files are not touched.",
         paths=["%LOCALAPPDATA%\\Microsoft\\OneDrive\\logs", "%LOCALAPPDATA%\\Google\\DriveFS\\Logs"], min_age_h=24),
    dict(id="epic", name="Epic Games Launcher cache", group=APPS,
         desc="Store page cache and logs. Games are not touched.",
         paths=["%LOCALAPPDATA%\\EpicGamesLauncher\\Saved\\webcache*", "%LOCALAPPDATA%\\EpicGamesLauncher\\Saved\\Logs"]),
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
    dict(id="pnpm", name="pnpm and Bun download cache", group=DEV,
         desc="Package details and archives. Downloaded again on demand.",
         paths=["%LOCALAPPDATA%\\pnpm-cache", "%USERPROFILE%\\.bun\\install\\cache"]),
    dict(id="uv", name="uv, Cargo and Electron downloads", group=DEV,
         desc="Downloaded packages and archives.",
         paths=["%LOCALAPPDATA%\\uv\\cache", "%USERPROFILE%\\.cargo\\registry\\cache",
                "%LOCALAPPDATA%\\electron\\Cache", "%LOCALAPPDATA%\\electron-builder\\Cache"]),
    dict(id="test_browsers", name="Automation browsers", group=DEV, default=False,
         desc="Copies of Chrome, Firefox and WebKit downloaded by Playwright and Puppeteer.",
         paths=["%LOCALAPPDATA%\\ms-playwright", "%USERPROFILE%\\.cache\\puppeteer"]),
    dict(id="ai_models", name="Downloaded AI models", group=DEV, default=False,
         desc="Models kept by Hugging Face, Whisper and PyTorch.",
         paths=["%USERPROFILE%\\.cache\\huggingface", "%USERPROFILE%\\.cache\\whisper",
                "%USERPROFILE%\\.cache\\torch"]),
    dict(id="hyperframes", name="HyperFrames downloads", group=DEV, default=False,
         desc="Browser and models downloaded by the HyperFrames video tool.",
         paths=["%USERPROFILE%\\.cache\\hyperframes"]),
    dict(id="claude_sessions", name="Old Claude Code conversations", group=DEV, default=False, pattern="*.jsonl",
         desc="Saved conversations not touched for 30 days. Claude's memory and settings are kept.",
         paths=["%USERPROFILE%\\.claude\\projects"], min_age_h=24 * 30),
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
    "updaters": ("safe", ["The apps stay installed. They download the next update in full, which can take a little longer."]),
    "inet_cache": ("safe", ["Web files are downloaded again when a program needs them."]),
    "nv_download": ("safe", ["The installed driver is not touched. The NVIDIA app downloads a driver again if you ask for it."]),
    "browser_offline": ("caution", ["Websites download their files again, so web apps start slower the first time.",
                                    "Sites that work offline (mail, documents, games) may lose their offline copies.",
                                    "Passwords, bookmarks and history are not touched."]),
    "whatsapp": ("safe", ["WhatsApp starts slower once. Your chats are not touched.",
                          "Close WhatsApp first to clean everything."]),
    "whatsapp_offline": ("caution", ["WhatsApp downloads media and app files again when you open a chat.",
                                     "Old media that is no longer on your phone may not come back, so save what you need first.",
                                     "Close WhatsApp first."]),
    "telegram": ("safe", ["Telegram downloads photos and videos again when you open a chat."]),
    "capcut_logs": ("safe", ["Only logs and web pages are removed. Your drafts are not touched."]),
    "capcut_cache": ("caution", ["Drafts can show missing effects, fonts or music until CapCut downloads them again "
                                 "(needs internet).",
                                 "An effect that CapCut has withdrawn may not come back.", "Close CapCut first."]),
    "sync_logs": ("safe", ["Only useful when support staff investigate a sync problem."]),
    "epic": ("safe", ["The launcher's store pages load slower once. Games and saves are not touched."]),
    "test_browsers": ("caution", ["Browser tests and automation scripts stop working until the browsers are downloaded again."]),
    "ai_models": ("caution", ["Tools that use these models download them again, often several GB.",
                              "Offline use fails until then."]),
    "hyperframes": ("caution", ["HyperFrames downloads its browser and models again on the next render."]),
    "claude_sessions": ("caution", ["You can no longer open or resume those conversations in Claude Code.",
                                    "Your project files, Claude's memory and settings are kept."]),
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
    "pnpm": _DEVCACHE, "uv": _DEVCACHE,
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
