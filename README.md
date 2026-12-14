<p align="center">
  <img src="assets/icon.png" width="96" alt="Clean Buster logo">
</p>

<h1 align="center">Clean Buster</h1>

<p align="center">
  <b>Find and safely remove unwanted files on Windows.</b><br>
  Junk caches, huge forgotten files, unused apps and leftover background processes, with a clear
  explanation of what happens before anything is deleted or closed.
</p>

<p align="center">
  Windows 10 / 11 &nbsp;·&nbsp; Free &amp; open source (GPL-3.0) &nbsp;·&nbsp; No ads, no telemetry, works offline
</p>

<p align="center">
  <img src="docs/screenshots/suggestions.png" width="860" alt="Clean Buster suggestions screen">
</p>

## Features

- **Suggestions.** One click checks junk, files, programs and memory, then lists what is worth doing, biggest first.
- **Junk files.** About 50 cache and temp locations that Windows and apps rebuild by themselves: temp
  folders, thumbnail cache, crash dumps, error reports, Windows Update download cache, Delivery
  Optimization, GPU shader caches, browser caches (Chrome, Edge, Brave, Vivaldi, Opera, Firefox),
  Teams, Discord, Slack, WhatsApp, CapCut, Spotify, Steam, VS Code, npm / yarn / pip / NuGet / Go caches,
  downloaded AI models, and the Recycle Bin.
- **Junk without a fixed address.** Temp folders that tools keep on any drive, web build output (`.next`, `.angular` …),
  `node_modules`, Python environments, and caches of any Electron or WebView2 app. You can add your own folders too.
- **Memory.** Running programs by memory use, likely leftover background processes, and apps that start with
  Windows. Programs are asked to close normally first.
- **Large files.** The biggest files on every local drive (or one folder you choose), with a
  breakdown of where your space goes by type.
- **Extra copies.** Large files that are stored more than once, compared completely before they are shown as copies.
- **Unused files.** Files you haven't opened or changed in 3 months to 2 years, with a quick
  "only Downloads" filter.
- **Unused apps.** Installed programs and when you last ran them. Uninstalling opens the program's
  own uninstaller.
- **Impact ratings.** Every item is rated **Safe**, **Check first** or **Risky**. Click the rating to see
  exactly what would happen if you delete it (see below).
- **Always asks first.** Nothing is deleted until you review the list and confirm. Your own files go
  to the Recycle Bin by default.

<p align="center">
  <img src="docs/screenshots/large-files.png" width="860" alt="Large files with impact ratings">
</p>

<p align="center">
  <img src="docs/screenshots/junk.png" width="860" alt="Junk files grouped by type">
</p>

<p align="center">
  <img src="docs/screenshots/memory.png" width="860" alt="Running programs by memory use">
</p>

## What happens if I delete it?

Clean Buster explains every item before you remove it:

<p align="center">
  <img src="docs/screenshots/impact-info.png" width="520" alt="Impact details dialog">
</p>

- what the file is, and which installed **program or game it belongs to**;
- **what would break or be lost** if you delete it;
- a **better way** to free the space when there is one (uninstall the app, `git gc`, `wsl --unregister`, `pip uninstall`…);
- whether a **running program has the file open** right now;
- a warning when the file is in a **cloud-synced folder** (OneDrive, Google Drive, Dropbox), because
  deleting it also removes it from the cloud.

| Rating | Typical examples |
|---|---|
| ✅ **Safe** | caches, temp files, downloaded installers, archives and ISOs |
| ⚠️ **Check first** | your photos, videos, documents and projects (nothing breaks, but they can't be recovered), app data, AI models, backups |
| 🛑 **Risky** | program and game files, WSL / Docker / virtual machine disks, Git repositories, databases, Outlook `.pst` |

Removing risky files needs an extra "I understand" confirmation. Ratings are heuristics based on the
file's location, type and owning program. Clean Buster never opens or uploads your files.

## Safety

- The window can only delete items that its own scan found. It never takes arbitrary paths.
- Junk cleaning only deletes files *inside* known cache folders (never the folder itself) and never
  follows junctions or symbolic links out of them. Temp files younger than 24 hours are left alone.
- Temp folders and project folders that were found by name always start unticked. Creative project files (`.blend`,
  `.psd`, `.prproj` …) inside temp folders are kept, and projects that a running program uses are locked.
- Windows, driver and security processes can't be closed. A program is only forced to close after a second confirmation.
- Startup apps are switched off the way Task Manager does it, so you can switch them on again.
- `Windows`, `Program Files`, `ProgramData`, the page file, the hibernation file, `$Recycle.Bin` and
  `System Volume Information` are never offered for deletion.
- Shared components (Visual C++ runtimes, .NET, drivers) are never suggested as unused apps.
- Cloud and virtual drives are left out of "all drives" scans unless you pick them.
- No network access, no accounts, no telemetry.

## Install

Download from the **Releases** page (or itch.io):

| File | Use it when |
|---|---|
| `CleanBuster-Setup-<version>.exe` | You want a normal install with a Start menu entry and uninstaller. |
| `CleanBuster-<version>-portable.zip` | You want to run it without installing (unzip, then run `CleanBuster.exe`). |

To clean system caches too (Windows Update, system temp, crash dumps), click **Restart as
administrator** on the Overview page.

> **"Windows protected your PC"?** Releases are signed with the project's own (self-signed)
> certificate, which Windows SmartScreen doesn't know yet. Click **More info → Run anyway**.
> You can check the file against `SHA256SUMS.txt` on the release page.

## Run from source

Requires Windows 10/11 and Python 3.10+.

```powershell
git clone <this repository>
cd clean-buster
python -m pip install -r requirements.txt
python CleanBuster.pyw
```

Run the tests:

```powershell
python -m unittest discover -s tests -v
```

## Build the exe, installer and portable zip

Needs [Inno Setup 6](https://jrsoftware.org/isinfo.php) (`winget install JRSoftware.InnoSetup`) and,
for signing, `signtool` from the Windows SDK.

```powershell
.\scripts\new-selfsigned-cert.ps1   # once: creates a code-signing certificate in your user store
.\scripts\build.ps1                 # tests -> exe -> sign -> installer (signed) -> zip -> checksums
```

Output goes to `dist\`. Useful options:

```powershell
.\scripts\build.ps1 -NoSign                            # unsigned test build
$env:CB_CERT_PASSWORD = "..."                          # sign with a purchased certificate instead
.\scripts\build.ps1 -PfxPath C:\path\to\certificate.pfx
$env:CB_PROJECT_URL = "https://github.com/you/clean-buster"   # URL embedded in signature and installer
```

Certificates and keys (`*.pfx`, `*.p12`, `*.key`) are git-ignored and must never be committed.

## Project layout

```
cleanbuster/
  gui.py       desktop window (PySide6 / Qt)
  engine.py    scanning, junk cleaning, Recycle Bin and safe deletion
  rules.py     junk locations and what cleaning each one does
  impact.py    Safe / Check first / Risky ratings for files
  apps.py      installed programs, last-used dates, uninstall
  finder.py    temp folders, project folders and app caches without a fixed address
  memory.py    running programs, leftover processes, startup apps
  suggest.py   duplicate check and ranked suggestions
  pages.py     Suggestions and Memory pages
  settings.py  folders you added (%APPDATA%\CleanBuster\settings.json)
tests/         unit tests (safety rules, scanning, ratings)
scripts/       build, signing and asset scripts
installer/     Inno Setup script
assets/        icon and public signing certificate
```

## Contributing

Bug reports, new junk locations and better impact rules are welcome. See
[CONTRIBUTING.md](CONTRIBUTING.md). A new junk rule is a few lines in `cleanbuster/rules.py`.

## Credits

Inspired by [Mole](https://github.com/tw93/Mole), [Cleanly](https://github.com/0xCodez/cleanly) and the
[Winapp2](https://github.com/MoscaDotTo/Winapp2) cleaning database. Built with
[PySide6 / Qt](https://doc.qt.io/qtforpython/) and [psutil](https://github.com/giampaolo/psutil), packaged with [PyInstaller](https://pyinstaller.org/)
and [Inno Setup](https://jrsoftware.org/isinfo.php).

## License

Clean Buster is free software, released under the [GNU General Public License v3.0](LICENSE).
You may use, study, share and modify it. Copies and modified versions must stay under the GPL.
It comes with no warranty: always review what you delete.
