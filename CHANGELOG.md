# Changelog

## 1.1.0 (2026-12-14)

- **Suggestions page.** "Analyze my PC" runs every check and lists what is worth doing, biggest first.
- **Memory page.** Running programs grouped by memory use, likely leftover background processes, and startup apps
  that can be switched off and on.
- **Finds junk without a fixed address:** temp folders that tools keep on any drive, web build output, `node_modules`
  and Python environments, caches of any Electron / WebView2 app. You can also add your own folders.
- About 15 new fixed locations, including WhatsApp, CapCut, Telegram, offline site data, leftover app updaters,
  downloaded AI models and old Claude Code conversations.
- Finds extra copies of large files and compares them completely before it calls them copies.
- Temp folders: creative project files such as Blender autosaves are kept, and files changed after the scan are skipped.
- Fixed: Google Drive was treated as a local disk, so "all local drives" scans read it over the internet.
- Fixed: an item list from before a rescan could have pointed at a different file or program. Ids are now unique per scan.

## 1.0.0 (2026-11-24)

First public release.

- Junk cleaner with ~35 safe cache and temp locations (Windows, browsers, chat apps, developer tools).
- Large files and unused files across all local drives or a chosen folder, with a breakdown by type.
- Unused apps list with last-used dates; uninstall through each program's own uninstaller.
- Safe / Check first / Risky impact rating with a details dialog for every item, including owning
  program, cloud-sync warning and "open right now" check.
- Confirmation before every deletion; Recycle Bin by default; extra confirmation for risky files.
- Native Windows desktop app (PySide6), light and dark theme.
- Signed installer and portable zip.
