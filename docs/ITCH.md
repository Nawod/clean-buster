# Publishing on itch.io

## 1. Create the project page

itch.io → **Dashboard → Create new project**

| Field | Value |
|---|---|
| Title | Clean Buster |
| Project URL | `clean-buster` |
| Short description | Find and safely remove unwanted files on Windows: free, open source, no ads. |
| Classification | **Tools** |
| Kind of project | **Downloadable** |
| Pricing | No payments, or "Donate" (pay what you want, $0 minimum) |
| Uploads | `CleanBuster-Setup-<version>.exe` and `CleanBuster-<version>-portable.zip`, both marked **Windows** |
| Cover image | 630×500: use `docs/screenshots/large-files.png` cropped, or the icon on a dark background |
| Screenshots | everything in `docs/screenshots/` |
| Genre / tags | `utility`, `windows`, `open-source`, `cleaner`, `disk-space`, `tool` |
| Community | Comments on (good for bug reports) |

### Description (paste into the page)

> **Clean Buster** finds the files that are wasting space on your Windows PC and removes them
> safely.
>
> - **Junk files:** browser caches, temp files, crash dumps, shader caches, Windows Update leftovers
>   and more. Everything ticked for you is rebuilt automatically by Windows or the app that owns it.
> - **Suggestions:** one click checks everything and lists what is worth doing, biggest first.
> - **Hidden leftovers:** temp folders on any drive, old project packages and build output, extra copies.
> - **Memory:** running programs, likely leftover background processes and startup apps.
> - **Large files:** the biggest files on all your drives, with a breakdown by type.
> - **Unused files:** downloads and files you haven't touched in months.
> - **Unused apps:** programs you haven't opened in a long time.
>
> **Know before you delete.** Every item is rated *Safe*, *Check first* or *Risky*. Click it to see
> exactly what would happen: which program it belongs to, what would stop working, and a safer
> way to free the space.
>
> Nothing is deleted without your confirmation, and your own files go to the Recycle Bin first.
>
> Free and open source (GPL-3.0). No ads, no account, no telemetry; it works offline.
>
> **Windows SmartScreen:** the app is signed with the project's own certificate. If Windows shows
> "Windows protected your PC", click *More info → Run anyway*.

## 2. Upload with butler (recommended, supports updates)

Install butler once: https://itch.io/docs/butler/ then `butler login`.

```powershell
$v = "1.1.0"
butler push dist\CleanBuster-Setup-$v.exe        <itch-user>/clean-buster:windows-installer --userversion $v
butler push dist\CleanBuster-$v-portable.zip     <itch-user>/clean-buster:windows-portable  --userversion $v
```

Channel names containing `windows` are tagged as Windows downloads automatically.
You can also just drag the two files onto the page's **Uploads** section in the browser.

## 3. GitHub release

Create a tag `v1.1.0` and attach everything in `dist\` (setup, portable zip, `SHA256SUMS.txt`).
Paste the matching section of `CHANGELOG.md` as release notes.
