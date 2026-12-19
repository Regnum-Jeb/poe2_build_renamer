"""Core logic for renaming Path of Exile 2 build planner files.

A downloaded ``.build`` file is JSON. Its ``name`` field looks like::

    "Act 1 {1} - [1.0] Ky's Poison Blade Vort"

that is ``<section> [{order}] - [<version>] <package title>``, cut off at 40
characters, so the package title is usually incomplete. Every section of one
package shares the same ``link`` (the build guide URL), so files are grouped
by link and the package name is pieced together from the whole group.

The new file name is ``<package> - <section>.build``. Originals are moved into
an "Old Files" folder next to the renamed copies, so nothing is lost.
"""

from __future__ import annotations

import json
import re
import shutil
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

BUILD_EXT = ".build"
OLD_FILES_DIR = "Old Files"
LOG_FILE = "rename log.txt"
# Exported files cut the "name" field off at this many characters.
NAME_FIELD_LIMIT = 40

_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_ORDER_MARK = re.compile(r"\s*\{(\d+)\}")
_VERSIONED = re.compile(r"^(?P<section>.*?) - \[(?P<version>[^\]]*)(?:\](?P<rest>.*))?$", re.S)
_TRAILING_JUNK = " ,;:-–—([{&+/"


@dataclass
class BuildFile:
    """One ``.build`` file and what its contents say about it."""

    path: Path
    raw_name: str
    link: str
    author: str
    section: str
    fragment: str  # the part of the package title that survived the cut, as found
    fragment_complete: bool  # True when the fragment's last word is known to be whole
    order_hint: int | None  # the {N} marker some guides put after the section
    passives: int
    skills: int

    @property
    def stem(self) -> str:
        return self.path.name[: -len(BUILD_EXT)]

    @property
    def progression_key(self) -> tuple:
        # Passive point count grows as a build progresses, so it is a fair
        # guide to the order of sections in a package.
        hint = self.order_hint if self.order_hint is not None else 10_000
        return (self.passives, hint, self.skills, self.section.lower())


@dataclass
class Package:
    """All the files that come from one build guide."""

    key: str
    files: list[BuildFile]
    guessed_name: str
    name: str
    author: str
    link: str


@dataclass
class PlannedFile:
    build: BuildFile
    package: Package
    new_name: str  # full file name, including .build
    action: str  # "rename" or "keep"
    reason: str


@dataclass
class Problem:
    path: Path
    message: str


@dataclass
class ApplyResult:
    renamed: list[tuple[str, str]]
    errors: list[str]
    old_files_dir: Path


# --------------------------------------------------------------------------
# Reading files


def sanitize_filename(text: str) -> str:
    """Make text safe to use as a Windows file name."""
    text = _INVALID_CHARS.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text.rstrip(". ")


def clean_section(section: str) -> str:
    section = _ORDER_MARK.sub("", section)
    section = re.sub(r"\s+", " ", section).strip(" -")
    return section or "Build"


def parse_name(raw: str) -> tuple[str, str, bool, int | None]:
    """Split a ``name`` field into (section, title fragment, complete, order hint)."""
    truncated = len(raw) >= NAME_FIELD_LIMIT
    match = _VERSIONED.match(raw)
    if match:
        section = match.group("section")
        rest = match.group("rest")
        fragment = rest.lstrip() if rest is not None else ""
    elif " - " in raw:
        section, fragment = raw.split(" - ", 1)
        fragment = fragment.lstrip()
    else:
        section, fragment = raw, ""

    # A whole word is guaranteed when the name was never cut, or when the cut
    # landed on a space or punctuation.
    complete = (not truncated) or (fragment != "" and not fragment[-1].isalnum())

    hint_match = _ORDER_MARK.search(section)
    hint = int(hint_match.group(1)) if hint_match else None
    return clean_section(section), fragment, complete, hint


def read_build(path: Path) -> BuildFile:
    with open(path, encoding="utf-8-sig") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("not a build planner file")
    raw = str(data.get("name") or "")
    section, fragment, complete, hint = parse_name(raw)
    return BuildFile(
        path=path,
        raw_name=raw,
        link=str(data.get("link") or "").strip(),
        author=str(data.get("author") or "").strip(),
        section=section,
        fragment=fragment,
        fragment_complete=complete,
        order_hint=hint,
        passives=len(data.get("passives") or []),
        skills=len(data.get("skills") or []),
    )


def scan_folder(folder: Path) -> tuple[list[BuildFile], list[Problem]]:
    """Read every .build file directly inside ``folder`` (not subfolders)."""
    builds: list[BuildFile] = []
    problems: list[Problem] = []
    for path in sorted(Path(folder).iterdir(), key=lambda p: p.name.lower()):
        if not path.is_file() or not path.name.lower().endswith(BUILD_EXT):
            continue
        try:
            builds.append(read_build(path))
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            problems.append(Problem(path, f"could not read: {exc}"))
    return builds, problems


# --------------------------------------------------------------------------
# Working out package names


def _slug_words(link: str) -> list[str]:
    slug = link.rstrip("/").rsplit("/", 1)[-1]
    return [w for w in re.split(r"[^a-z0-9]+", slug.lower()) if w]


def tidy_fragment(fragment: str, complete: bool, slug_words: list[str]) -> str:
    """Turn a cut-off title into a clean name.

    A last word that may have been cut mid-way is completed from the build
    guide's URL when it matches a word there ("Bell" -> "Bells"), and dropped
    otherwise ("WOLFMAN (Lea" -> "WOLFMAN").
    """
    words = fragment.strip().split()
    if words and not complete:
        last = words[-1]
        core = re.sub(r"^\W+", "", last)
        match = None
        if len(core) >= 2:
            match = next((w for w in slug_words if w.startswith(core.lower())), None)
        if match:
            words[-1] = last + match[len(core):]
        else:
            words.pop()
    text = " ".join(words)
    while text and text[-1] in _TRAILING_JUNK:
        text = text[:-1].rstrip()
    return text


def _organised_prefix(build: BuildFile) -> str | None:
    """If the file is already named ``<package> - <section>``, return the package."""
    stem = build.stem
    if stem.strip() == sanitize_filename(build.raw_name):
        return None
    pattern = rf"^(?P<pkg>.+?) - (?:\d+ )?{re.escape(sanitize_filename(build.section))}(?: \(\d+\))?$"
    match = re.match(pattern, stem)
    if match and "[" not in match.group("pkg"):
        return match.group("pkg").strip()
    return None


def guess_package_name(files: list[BuildFile]) -> str:
    # 1. A name already chosen in an earlier run (or by hand) wins.
    chosen = Counter(p for p in (_organised_prefix(f) for f in files) if p)
    if chosen:
        return chosen.most_common(1)[0][0]

    # 2. The longest surviving piece of the title holds the most of it.
    best = max(files, key=lambda f: len(f.fragment.strip()))
    fragment = best.fragment.strip()
    if fragment:
        # 3. A file name that carries on past the cut (e.g. renamed by hand).
        for f in files:
            if f.stem.startswith(fragment) and len(f.stem) > len(fragment):
                return sanitize_filename(fragment + f.stem[len(fragment):].split(" - ", 1)[0])
        complete = any(f.fragment.strip() == fragment and f.fragment_complete for f in files)
        name = tidy_fragment(fragment, complete, _slug_words(best.link))
        if name:
            return sanitize_filename(name)

    # 4. Nothing usable in the names: fall back to the guide's URL or author.
    slug = _slug_words(best.link)
    if slug:
        return " ".join(w.capitalize() for w in slug)
    if best.author:
        return f"{best.author}'s Build"
    return "Unknown Build"


def group_packages(builds: list[BuildFile]) -> list[Package]:
    groups: dict[str, list[BuildFile]] = {}
    for b in builds:
        if b.link:
            key = b.link
        elif b.author:
            key = f"author:{b.author.lower()}"
        else:
            key = f"file:{b.path.name}"
        groups.setdefault(key, []).append(b)
    packages = []
    for key, files in groups.items():
        files.sort(key=lambda f: f.progression_key)
        name = guess_package_name(files)
        packages.append(
            Package(
                key=key,
                files=files,
                guessed_name=name,
                name=name,
                author=files[0].author,
                link=files[0].link,
            )
        )
    packages.sort(key=lambda p: p.name.lower())
    return packages


# --------------------------------------------------------------------------
# Planning and applying


def _with_counter(stem: str, n: int) -> str:
    return stem if n == 1 else f"{stem} ({n})"


def plan_renames(
    packages: list[Package],
    number_sections: bool = False,
    rename_organised: bool = False,
    file_overrides: dict[str, str] | None = None,
) -> list[PlannedFile]:
    """Work out the new name for every file, without touching anything.

    ``file_overrides`` maps a current file name to a new name (without
    ``.build``) that the user typed in.
    """
    file_overrides = file_overrides or {}
    planned: list[PlannedFile] = []
    for pkg in packages:
        pkg_name = sanitize_filename(pkg.name) or "Unknown Build"
        for index, b in enumerate(pkg.files, start=1):
            section = sanitize_filename(b.section) or "Build"
            label = f"{index:02d} {section}" if number_sections else section
            target = sanitize_filename(f"{pkg_name} - {label}")
            override = file_overrides.get(b.path.name)
            if override:
                target = sanitize_filename(override.removesuffix(BUILD_EXT)) or target

            if target == b.stem:
                action, reason = "keep", "already named"
            elif override:
                action, reason = "rename", "your name"
            elif not rename_organised and b.stem.lower().startswith(f"{pkg_name} - ".lower()):
                action, reason = "keep", "already organised"
            else:
                action, reason = "rename", ""
            planned.append(PlannedFile(b, pkg, target + BUILD_EXT, action, reason))

    # Files that stay put keep their names; renamed files must not collide with
    # them or with each other. (Windows file names ignore case.)
    taken = {p.build.path.name.lower() for p in planned if p.action == "keep"}
    for p in planned:
        if p.action != "rename":
            continue
        stem = p.new_name[: -len(BUILD_EXT)]
        n = 1
        while (_with_counter(stem, n) + BUILD_EXT).lower() in taken:
            n += 1
        p.new_name = _with_counter(stem, n) + BUILD_EXT
        taken.add(p.new_name.lower())
        if n > 1:
            p.reason = (p.reason + "; " if p.reason else "") + "name was taken"
    return planned


def _free_path(path: Path) -> Path:
    if not path.exists():
        return path
    ext = path.suffix
    stem = path.name[: -len(ext)] if ext else path.name
    n = 2
    while (candidate := path.with_name(f"{stem} ({n}){ext}")).exists():
        n += 1
    return candidate


def apply_renames(folder: Path, planned: list[PlannedFile]) -> ApplyResult:
    """Move each original into "Old Files" and write it back under its new name."""
    folder = Path(folder)
    old_dir = folder / OLD_FILES_DIR
    todo = [p for p in planned if p.action == "rename"]
    result = ApplyResult(renamed=[], errors=[], old_files_dir=old_dir)
    if not todo:
        return result
    old_dir.mkdir(exist_ok=True)

    # Move every original out first, so a new name can reuse an old one.
    moved: list[tuple[PlannedFile, Path]] = []
    for p in todo:
        try:
            archived = _free_path(old_dir / p.build.path.name)
            shutil.move(str(p.build.path), str(archived))
            moved.append((p, archived))
        except OSError as exc:
            result.errors.append(f"{p.build.path.name}: could not move to {OLD_FILES_DIR}: {exc}")

    for p, archived in moved:
        try:
            target = _free_path(folder / p.new_name)
            shutil.copy2(str(archived), str(target))
            result.renamed.append((p.build.path.name, target.name))
        except OSError as exc:
            result.errors.append(
                f"{p.build.path.name}: moved to {OLD_FILES_DIR} but could not write {p.new_name}: {exc}"
            )

    try:
        with open(old_dir / LOG_FILE, "a", encoding="utf-8") as log:
            log.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S} ---\n")
            for old, new in result.renamed:
                log.write(f"{old}  ->  {new}\n")
            for err in result.errors:
                log.write(f"ERROR {err}\n")
    except OSError:
        pass
    return result


def load_folder(folder: Path) -> tuple[list[Package], list[Problem]]:
    builds, problems = scan_folder(folder)
    return group_packages(builds), problems
