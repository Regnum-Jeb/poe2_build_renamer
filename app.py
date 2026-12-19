"""Desktop window for PoE2 Build Renamer."""

from __future__ import annotations

import ctypes
import os
import sys
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import renamer

APP_TITLE = "PoE2 Build Renamer"


def default_folder() -> Path:
    """The game's BuildPlanner folder, wherever Windows keeps Documents."""
    documents = Path.home() / "Documents"
    if sys.platform == "win32":
        buf = ctypes.create_unicode_buffer(260)
        # CSIDL_PERSONAL = 5: the user's Documents folder (follows OneDrive redirects).
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
            documents = Path(buf.value)
    planner = documents / "My Games" / "Path of Exile 2" / "BuildPlanner"
    return planner if planner.is_dir() else documents


class App(tk.Tk):
    def __init__(self, folder: Path | None = None):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1320x780")
        self.minsize(900, 540)

        self.folder_var = tk.StringVar(value=str(folder or default_folder()))
        self.status_var = tk.StringVar()

        self.packages: list[renamer.Package] = []
        self.problems: list[renamer.Problem] = []
        self.planned: list[renamer.PlannedFile] = []
        self.section_overrides: dict[str, str] = {}
        self._editor: ttk.Entry | None = None

        self._style()
        self._build()
        self.after(10, self.load)

    # ------------------------------------------------------------------ layout

    def _style(self):
        style = ttk.Style(self)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        font = tkfont.nametofont("TkDefaultFont")
        row = int(font.metrics("linespace") * 1.6)
        style.configure("Treeview", rowheight=row)
        style.configure("Accent.TButton", font=(font.actual("family"), font.actual("size"), "bold"), padding=(14, 6))
        style.configure("Hint.TLabel", foreground="#555555")

    def _build(self):
        outer = ttk.Frame(self, padding=12)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(2, weight=1)

        # Folder picker
        top = ttk.Frame(outer)
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(1, weight=1)
        ttk.Label(top, text="Build folder:").grid(row=0, column=0, padx=(0, 6))
        entry = ttk.Entry(top, textvariable=self.folder_var)
        entry.grid(row=0, column=1, sticky="ew")
        entry.bind("<Return>", lambda _e: self.load())
        ttk.Button(top, text="Browse…", command=self.browse).grid(row=0, column=2, padx=(6, 0))
        ttk.Button(top, text="Reload", command=self.load).grid(row=0, column=3, padx=(6, 0))

        # Packages
        pkg_frame = ttk.LabelFrame(outer, text=" Packages — double-click a name to change it ", padding=6)
        pkg_frame.grid(row=1, column=0, sticky="ew", pady=(10, 6))
        pkg_frame.columnconfigure(0, weight=1)
        self.pkg_tree = ttk.Treeview(
            pkg_frame, columns=("name", "author", "files", "guide"), show="headings", height=6, selectmode="browse"
        )
        for col, text, width, stretch in (
            ("name", "Package name", 380, True),
            ("author", "Author", 120, False),
            ("files", "Files", 60, False),
            ("guide", "Build guide", 440, True),
        ):
            self.pkg_tree.heading(col, text=text, anchor="w")
            self.pkg_tree.column(col, width=width, stretch=stretch, anchor="center" if col == "files" else "w")
        self.pkg_tree.grid(row=0, column=0, sticky="ew")
        pkg_scroll = ttk.Scrollbar(pkg_frame, orient="vertical", command=self.pkg_tree.yview)
        pkg_scroll.grid(row=0, column=1, sticky="ns")
        self.pkg_tree.configure(yscrollcommand=pkg_scroll.set)
        self.pkg_tree.bind("<Double-1>", self._on_package_double_click)
        self.pkg_tree.bind("<<TreeviewSelect>>", self._on_package_select)

        # Files
        file_frame = ttk.LabelFrame(
            outer,
            text=" Files, in the order the game will list them — double-click a new name to change its section ",
            padding=6,
        )
        file_frame.grid(row=2, column=0, sticky="nsew")
        file_frame.columnconfigure(0, weight=1)
        file_frame.rowconfigure(0, weight=1)
        self.file_tree = ttk.Treeview(
            file_frame, columns=("num", "file", "ingame", "new", "status"), show="headings", selectmode="browse"
        )
        for col, text, width, stretch in (
            ("num", "#", 40, False),
            ("file", "Current file name", 280, True),
            ("ingame", "Shown in game now", 290, True),
            ("new", "New name (file and in game)", 380, True),
            ("status", "Will change", 150, False),
        ):
            self.file_tree.heading(col, text=text, anchor="w")
            self.file_tree.column(col, width=width, stretch=stretch, anchor="center" if col == "num" else "w")
        self.file_tree.grid(row=0, column=0, sticky="nsew")
        file_scroll = ttk.Scrollbar(file_frame, orient="vertical", command=self.file_tree.yview)
        file_scroll.grid(row=0, column=1, sticky="ns")
        self.file_tree.configure(yscrollcommand=file_scroll.set)
        self.file_tree.tag_configure("keep", foreground="#7a7a7a")
        self.file_tree.tag_configure("problem", foreground="#b00020")
        self.file_tree.tag_configure("package", background="#eef2f7")
        self.file_tree.bind("<Double-1>", self._on_file_double_click)
        self.file_tree.bind("<<TreeviewSelect>>", lambda _e: self._update_move_buttons())
        self.file_tree.bind("<Alt-Up>", lambda _e: self.move(-1) or "break")
        self.file_tree.bind("<Alt-Down>", lambda _e: self.move(1) or "break")

        moves = ttk.Frame(file_frame)
        moves.grid(row=0, column=2, sticky="n", padx=(8, 0))
        self.up_button = ttk.Button(moves, text="▲ Move up", command=lambda: self.move(-1), state="disabled")
        self.up_button.pack(fill="x")
        self.down_button = ttk.Button(moves, text="▼ Move down", command=lambda: self.move(1), state="disabled")
        self.down_button.pack(fill="x", pady=(6, 0))

        # Status and action
        bottom = ttk.Frame(outer)
        bottom.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        bottom.columnconfigure(0, weight=1)
        ttk.Label(bottom, textvariable=self.status_var, style="Hint.TLabel", wraplength=900, justify="left").grid(
            row=0, column=0, sticky="w"
        )
        self.rename_button = ttk.Button(bottom, text="Update", style="Accent.TButton", command=self.rename)
        self.rename_button.grid(row=0, column=1, sticky="e", padx=(12, 0))

    # ------------------------------------------------------------------ data

    @property
    def folder(self) -> Path:
        return Path(self.folder_var.get().strip().strip('"'))

    def browse(self):
        start = self.folder if self.folder.is_dir() else default_folder()
        chosen = filedialog.askdirectory(parent=self, initialdir=str(start), title="Choose your BuildPlanner folder")
        if chosen:
            self.folder_var.set(os.path.normpath(chosen))
            self.load()

    def load(self):
        self._close_editor()
        self.section_overrides.clear()
        folder = self.folder
        if not folder.is_dir():
            self.packages, self.problems = [], []
            self._fill_packages()
            self.refresh_plan()
            self.status_var.set("That folder doesn't exist. Choose your BuildPlanner folder.")
            return
        try:
            self.packages, self.problems = renamer.load_folder(folder)
        except OSError as exc:
            self.packages, self.problems = [], []
            messagebox.showerror(APP_TITLE, f"Couldn't read the folder:\n{exc}", parent=self)
        self._fill_packages()
        self.refresh_plan()

    def refresh_plan(self, select: Path | None = None):
        self.planned = renamer.plan_renames(self.packages, section_overrides=self.section_overrides)
        self._fill_files()
        if select is not None:
            for i, p in enumerate(self.planned):
                if p.build.path == select:
                    self.file_tree.selection_set(f"f{i}")
                    self.file_tree.focus(f"f{i}")
                    self.file_tree.see(f"f{i}")
                    break
        self._update_move_buttons()

        count = sum(p.action == "update" for p in self.planned)
        total = len(self.planned)
        self.rename_button.configure(
            text=f"Update {count} file{'s' if count != 1 else ''}", state="normal" if count else "disabled"
        )
        if not self.folder.is_dir():
            return
        if total == 0:
            msg = "No .build files in this folder."
        elif count == 0:
            msg = f"All {total} build files are already named and in order."
        else:
            msg = (
                f"{count} of {total} files will be updated. Each file's name and its name inside the game "
                f'will both become the new name. The originals go into "{renamer.OLD_FILES_DIR}".'
            )
        if self.problems:
            msg += f" {len(self.problems)} file(s) couldn't be read and will be left alone."
        self.status_var.set(msg)

    def _fill_packages(self):
        self.pkg_tree.delete(*self.pkg_tree.get_children())
        for i, pkg in enumerate(self.packages):
            self.pkg_tree.insert("", "end", iid=str(i), values=(pkg.name, pkg.author, len(pkg.files), pkg.link))

    def _fill_files(self):
        self.file_tree.delete(*self.file_tree.get_children())
        current_pkg = None
        for i, p in enumerate(self.planned):
            if p.package is not current_pkg:
                current_pkg = p.package
                self.file_tree.insert("", "end", values=("", f"▸ {p.package.name}", "", "", ""), tags=("package",))
            tags = () if p.action == "update" else ("keep",)
            self.file_tree.insert(
                "",
                "end",
                iid=f"f{i}",
                values=(p.number, p.build.path.name, p.build.raw_name, p.display_name, p.changes),
                tags=tags,
            )
        for prob in self.problems:
            self.file_tree.insert("", "end", values=("", prob.path.name, "", "", prob.message), tags=("problem",))

    # ------------------------------------------------------------------ ordering

    def _selected_file(self) -> renamer.PlannedFile | None:
        sel = self.file_tree.selection()
        if not sel or not sel[0].startswith("f"):
            return None
        return self.planned[int(sel[0][1:])]

    def _update_move_buttons(self):
        p = self._selected_file()
        files = p.package.files if p else []
        index = files.index(p.build) if p else -1
        self.up_button.configure(state="normal" if p and index > 0 else "disabled")
        self.down_button.configure(state="normal" if p and index < len(files) - 1 else "disabled")

    def move(self, step: int):
        self._close_editor()
        p = self._selected_file()
        if p is None:
            return
        files = p.package.files
        i = files.index(p.build)
        j = i + step
        if 0 <= j < len(files):
            files[i], files[j] = files[j], files[i]
            self.refresh_plan(select=p.build.path)

    # ------------------------------------------------------------------ editing

    def _on_package_select(self, _event=None):
        sel = self.pkg_tree.selection()
        if not sel:
            return
        pkg = self.packages[int(sel[0])]
        for i, p in enumerate(self.planned):
            if p.package is pkg:
                self.file_tree.see(f"f{i}")
                break

    def _on_package_double_click(self, event):
        item = self.pkg_tree.identify_row(event.y)
        if not item or self.pkg_tree.identify_region(event.x, event.y) != "cell":
            return
        pkg = self.packages[int(item)]

        def commit(value: str):
            name = renamer.sanitize_filename(value)
            if name:
                pkg.name = name
                self.pkg_tree.item(item, values=(pkg.name, pkg.author, len(pkg.files), pkg.link))
                self.refresh_plan()

        self._open_editor(self.pkg_tree, item, "#1", pkg.name, commit)

    def _on_file_double_click(self, event):
        item = self.file_tree.identify_row(event.y)
        if not item or not item.startswith("f") or self.file_tree.identify_region(event.x, event.y) != "cell":
            return
        p = self.planned[int(item[1:])]

        def commit(value: str):
            value = renamer.sanitize_filename(value)
            if value:
                self.section_overrides[p.build.path.name] = value
            else:
                self.section_overrides.pop(p.build.path.name, None)
            self.refresh_plan(select=p.build.path)

        self._open_editor(self.file_tree, item, "#4", p.section, commit)

    def _open_editor(self, tree: ttk.Treeview, item: str, column: str, initial: str, on_commit):
        self._close_editor()
        tree.see(item)
        tree.update_idletasks()
        bbox = tree.bbox(item, column)
        if not bbox:
            return
        x, y, w, h = bbox
        editor = ttk.Entry(tree)
        editor.insert(0, initial)
        editor.select_range(0, "end")
        editor.place(x=x, y=y, width=w, height=h)
        editor.focus_set()
        self._editor = editor
        done = False

        def finish(save: bool):
            nonlocal done
            if done:
                return
            done = True
            value = editor.get().strip()
            self._close_editor()
            if save and value != initial:
                on_commit(value)

        editor.bind("<Return>", lambda _e: finish(True))
        editor.bind("<KP_Enter>", lambda _e: finish(True))
        editor.bind("<FocusOut>", lambda _e: finish(True))
        editor.bind("<Escape>", lambda _e: finish(False))

    def _close_editor(self):
        if self._editor is not None:
            editor, self._editor = self._editor, None
            editor.destroy()

    # ------------------------------------------------------------------ action

    def rename(self):
        self._close_editor()
        todo = [p for p in self.planned if p.action == "update"]
        if not todo:
            return
        folder = self.folder
        if not messagebox.askokcancel(
            APP_TITLE,
            f"Update {len(todo)} build file{'s' if len(todo) != 1 else ''}?\n\n"
            "Each one gets its new name, both as a file and inside the game.\n"
            f"The originals will be moved into:\n{folder / renamer.OLD_FILES_DIR}",
            parent=self,
        ):
            return
        result = renamer.apply_renames(folder, self.planned)
        msg = f"Updated {len(result.renamed)} file{'s' if len(result.renamed) != 1 else ''}."
        if result.renamed:
            msg += f'\nOriginals are in "{result.old_files_dir}".'
        if result.errors:
            msg += "\n\nSome files had problems:\n" + "\n".join(result.errors[:10])
            if len(result.errors) > 10:
                msg += f"\n…and {len(result.errors) - 10} more (see the log in {renamer.OLD_FILES_DIR})."
            messagebox.showwarning(APP_TITLE, msg, parent=self)
        else:
            messagebox.showinfo(APP_TITLE, msg, parent=self)
        self.load()


def _enable_dpi_awareness():
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


def main():
    _enable_dpi_awareness()
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    App(folder).mainloop()


if __name__ == "__main__":
    main()
