# poe_2_build_file_renamer
Renames build files to more-easily manage multiple different build sets, starting their names with the package, followed by the act.

```
Act 1 {1} - [1.0] Ky's Poison Blade Vort.build   ->   Ky's Poison Blade Vortex - Act 1.build
Acts 1-3 - [0.5.5] Woolie's WOLFMAN (Lea.build   ->   Woolie's WOLFMAN - Acts 1-3.build
Late Atlas - [1.0] Ancestral Shadow Bell.build   ->   Ancestral Shadow Bells - Late Atlas.build
```

## Installing

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

This copies the program to `Documents\PoE2 Build Renamer\` and adds a Start menu entry. Then type **PoE2** or **renamer** into Windows Search to launch it. The script builds the .exe first if it's missing or the source has changed, so rerun it after any change. Add `-Uninstall` to remove the program and its Start menu entry.

## Using it

1. Launch **PoE2 Build Renamer** from Windows Search. It opens on `Documents\My Games\Path of Exile 2\BuildPlanner`; use **Browse…** to pick another folder.
2. Check the preview. Double-click a **package name** to change it for every file in that package, or a **new name** to change one file.
3. Click **Rename**. Each file gets its new name, and its original is moved into an **Old Files** folder in the same directory. `Old Files\rename log.txt` lists every change.

Options:

- **Number sections in progression order** gives names like `Woolie's WOLFMAN - 01 Acts 1-3`, so sections sort in order rather than alphabetically. The order comes from each section's passive point count, so check it.
- **Also rename files that already start with their package name** renames files you have already named by hand. It's off by default, so those files are left alone.

## How names are worked out

A `.build` file is JSON. Its `name` field reads `<section> - [<version>] <package title>`, but the export cuts it off at 40 characters, so the package title is usually incomplete. Every section of a package shares the same `link` (the build guide URL), so the tool:

1. groups files by `link`;
2. reuses a package name you already chose, if some files are already named `<package> - <section>`;
3. otherwise takes the longest piece of the title from the group. A last word that may have been cut off is completed from the guide URL when it matches a word there (`Bell` → `Bells`); otherwise it's dropped (`WOLFMAN (Lea` → `WOLFMAN`).

The full title isn't stored anywhere in the file, so some guesses need a fix (e.g. `The Roaming Sandstorm, No`). Rename the package once in the window. Later runs reuse that name for new downloads from the same guide.

Files the tool can't read are listed in red and left untouched. Subfolders, including `Old Files`, are ignored.

## Building the .exe

Needs Python 3.10+ (with tkinter, which the python.org installer includes).

```powershell
.\build.ps1
```

This creates `.venv`, installs PyInstaller, runs the tests, and writes `dist\PoE2 Build Renamer.exe`.

To run from source instead: `python app.py [folder]`. Tests: `python -m unittest discover -s tests`.

## How it was made

This project was vibe-coded: written by AI from plain-English requests, with a person steering and testing it.

- **AI:** Claude Opus 5.5 (`claude-opus-5-5`) by Anthropic, running in Claude Code (desktop app)
- **Language:** Python 3.15 using only the standard library, with tkinter for the window and `unittest` for the tests
- **Packaging:** PyInstaller 6.22, which bundles everything into one `.exe`
- **Build and install scripts:** Windows PowerShell
