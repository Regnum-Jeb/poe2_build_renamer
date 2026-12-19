# poe2_build_renamer
An installable exe that renames PoE 2 build files, including their internal names. The desired result is they sort better when searching through multiple different sets of build files in PoE 2.

```
Shown in game before                        Shown in game after (and the new file name)
Act 1 {1} - [1.0] Ky's Poison Blade Vort    Ky's Poison Blade Vortex - 01 Act 1
Acts 1-3 - [0.5.5] Woolie's WOLFMAN (Lea    Woolie's WOLFMAN - 01 Acts 1-3
Campaign Start - [1.0] Ancestral Shadow     Ancestral Shadow Bells - 01 Campaign Start
```

The game's Build Planner lists builds by the `name` stored inside each `.build` file, not by the file name. PoE2 Build Renamer sets both to `<package> - <NN> <section>`. Each package's sections then appear together in the game, in order.

## Installing

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

This copies the program to `Documents\PoE2 Build Renamer\` and adds a Start menu entry. Then type **PoE2** or **renamer** into Windows Search to launch it. The script builds the .exe first if it's missing or the source has changed, so rerun it after any change. Add `-Uninstall` to remove the program and its Start menu entry.

## Using it

1. Launch **PoE2 Build Renamer** from Windows Search. It opens on `Documents\My Games\Path of Exile 2\BuildPlanner`; use **Browse…** to pick another folder.
2. Check the preview. It lists the files in the order the game will show them.
   - Double-click a **package name** to change it for every file in that package.
   - Double-click a **new name** to change that file's section label.
   - Select a file and use **Move up** / **Move down** (or Alt+↑ / Alt+↓) to change its place in the package.
3. Click **Update**. Each file gets its new name, both as a file and inside the game. The original is moved into an **Old Files** folder in the same directory. `Old Files\rename log.txt` lists every change.

Run it again after downloading more builds. Files it has already done are left alone and keep their numbers. New sections of a package it already knows are added after the existing ones.

## How names and order are worked out

A downloaded `.build` file is JSON. Its `name` reads `<section> - [<version>] <package title>`, cut off at 40 characters, so the package title is usually incomplete. Every section of a package shares the same `link` (the build guide URL), so the tool:

1. groups files by `link`;
2. reuses a package name it already wrote into the files, or one you gave the file names yourself;
3. otherwise takes the longest piece of the title from the group. A last word that may have been cut off is completed from the guide URL when it matches a word there (`Bell` → `Bells`); otherwise it's dropped (`WOLFMAN (Lea` → `WOLFMAN`).

The full title isn't stored anywhere in the file, so some guesses need a fix (e.g. `The Roaming Sandstorm, No`). Rename the package once in the window, and later runs keep that name.

**Order:** a guide's files are saved one after another, in the guide's order, when it's downloaded. So sections are numbered by their saved time. The tool keeps those timestamps when it rewrites a file. Once a file is numbered, its number is kept on later runs.

Only the `name` inside each file changes; everything else in the file is left exactly as it was. Files the tool can't read are listed in red and left untouched. Subfolders, including `Old Files`, are ignored.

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
