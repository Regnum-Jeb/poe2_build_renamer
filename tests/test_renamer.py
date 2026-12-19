import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import renamer  # noqa: E402

KY = "https://mobalytics.gg/poe-2/builds/acidic-concoction-pathfinder"
WOOLIE = "https://mobalytics.gg/poe-2/builds/woolie-wolfman"
BELLS = "https://mobalytics.gg/poe-2/builds/ancestral-shadow-bells-martial-artist"
SAND = "https://mobalytics.gg/poe-2/builds/skadoosh-sand-disk-master-at-arms"


def write_build(folder: Path, file_stem: str, name: str, link: str, passives: int = 10, author="x"):
    data = {
        "author": author,
        "link": link,
        "ascendancy": "Ranger3",
        "inventory_slots": [],
        "name": name,
        "passives": [{"id": f"p{i}"} for i in range(passives)],
        "skills": [],
    }
    path = folder / f"{file_stem}.build"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


class ParseNameTests(unittest.TestCase):
    def test_versioned_name_with_order_mark(self):
        section, fragment, complete, hint = renamer.parse_name("Act 5-6 {5} - [1.0] Ky's Poison Blade Vo")
        self.assertEqual(section, "Act 5-6")
        self.assertEqual(fragment, "Ky's Poison Blade Vo")
        self.assertFalse(complete)
        self.assertEqual(hint, 5)

    def test_cut_on_a_space_means_last_word_is_whole(self):
        _, fragment, complete, _ = renamer.parse_name("Act 1 - [1.0] The Roaming Sandstorm, No ")
        self.assertEqual(fragment.strip(), "The Roaming Sandstorm, No")
        self.assertTrue(complete)

    def test_cut_inside_version(self):
        section, fragment, _, _ = renamer.parse_name("Twink Poison Burst Arrow Character - [1.")
        self.assertEqual(section, "Twink Poison Burst Arrow Character")
        self.assertEqual(fragment, "")

    def test_name_without_version(self):
        section, fragment, _, _ = renamer.parse_name("Default - Kripp's Gigantic Minion Army I")
        self.assertEqual(section, "Default")
        self.assertEqual(fragment, "Kripp's Gigantic Minion Army I")

    def test_short_name_is_complete(self):
        _, fragment, complete, _ = renamer.parse_name("Act 1 - [1.0] Short Build")
        self.assertEqual(fragment, "Short Build")
        self.assertTrue(complete)


class TidyFragmentTests(unittest.TestCase):
    def test_completes_cut_word_from_link(self):
        self.assertEqual(
            renamer.tidy_fragment("Ancestral Shadow Bell", False, ["ancestral", "shadow", "bells"]),
            "Ancestral Shadow Bells",
        )

    def test_drops_cut_word_and_dangling_bracket(self):
        self.assertEqual(renamer.tidy_fragment("Woolie's WOLFMAN (Lea", False, ["woolie", "wolfman"]), "Woolie's WOLFMAN")

    def test_keeps_whole_fragment(self):
        self.assertEqual(renamer.tidy_fragment("The Roaming Sandstorm, No", True, []), "The Roaming Sandstorm, No")

    def test_sanitize_removes_windows_invalid_characters(self):
        self.assertEqual(renamer.sanitize_filename('A: B/C? "D"*.'), "A BC D")


class FolderTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def plan(self, **kwargs):
        packages, problems = renamer.load_folder(self.folder)
        self.assertEqual(problems, [])
        return packages, renamer.plan_renames(packages, **kwargs)

    def test_groups_by_link_and_uses_longest_fragment(self):
        write_build(self.folder, "Acts 1-3 - [0.5.5] Woolie's WOLFMAN (Lea", "Acts 1-3 - [0.5.5] Woolie's WOLFMAN (Lea", WOOLIE)
        write_build(self.folder, "Act 4+ (t4 supports) - [0.5.5] Woolie's", "Act 4+ (t4 supports) - [0.5.5] Woolie's ", WOOLIE)
        write_build(self.folder, "Late Atlas - [1.0] Ancestral Shadow Bell", "Late Atlas - [1.0] Ancestral Shadow Bell", BELLS)
        packages, planned = self.plan()
        self.assertEqual(sorted(p.name for p in packages), ["Ancestral Shadow Bells", "Woolie's WOLFMAN"])
        self.assertEqual(
            sorted(p.new_name for p in planned),
            [
                "Ancestral Shadow Bells - Late Atlas.build",
                "Woolie's WOLFMAN - Act 4+ (t4 supports).build",
                "Woolie's WOLFMAN - Acts 1-3.build",
            ],
        )

    def test_reuses_name_from_already_organised_files(self):
        write_build(self.folder, "Ky's Poison Blade Vortex - Act 1", "Act 1 {1} - [1.0] Ky's Poison Blade Vort", KY)
        new = write_build(self.folder, "BV Swap - [1.0] Ky's Poison Blade Vortex", "BV Swap - [1.0] Ky's Poison Blade Vortex", KY)
        _, planned = self.plan()
        by_file = {p.build.path.name: p for p in planned}
        self.assertEqual(by_file["Ky's Poison Blade Vortex - Act 1.build"].action, "keep")
        self.assertEqual(by_file[new.name].new_name, "Ky's Poison Blade Vortex - BV Swap.build")

    def test_hand_named_sections_are_left_alone_unless_asked(self):
        write_build(self.folder, "Ky's Poison Blade Vortex - Act 1", "Act 1 {1} - [1.0] Ky's Poison Blade Vort", KY)
        write_build(self.folder, "Ky's Poison Blade Vortex - BV Step 1", "BV Swap - [1.0] Ky's Poison Blade Vortex", KY)
        _, planned = self.plan()
        self.assertTrue(all(p.action == "keep" for p in planned))
        _, planned = self.plan(rename_organised=True)
        step = next(p for p in planned if "BV Step 1" in p.build.path.name)
        self.assertEqual(step.action, "rename")
        self.assertEqual(step.new_name, "Ky's Poison Blade Vortex - BV Swap.build")

    def test_numbering_follows_passive_count(self):
        write_build(self.folder, "a", "Endgame - [1.0] The Roaming Sandstorm, N", SAND, passives=180)
        write_build(self.folder, "b", "Act 1 - [1.0] The Roaming Sandstorm, No ", SAND, passives=8)
        _, planned = self.plan(number_sections=True)
        self.assertEqual(
            [p.new_name for p in planned],
            ["The Roaming Sandstorm, No - 01 Act 1.build", "The Roaming Sandstorm, No - 02 Endgame.build"],
        )

    def test_duplicate_targets_get_a_counter(self):
        write_build(self.folder, "x1", "Act 1 - [1.0] The Roaming Sandstorm, No ", SAND)
        write_build(self.folder, "x2", "Act 1 - [1.0] The Roaming Sandstorm, No ", SAND)
        _, planned = self.plan()
        self.assertEqual(
            sorted(p.new_name for p in planned),
            ["The Roaming Sandstorm, No - Act 1 (2).build", "The Roaming Sandstorm, No - Act 1.build"],
        )

    def test_overrides_and_package_edits(self):
        write_build(self.folder, "Act 1 - [1.0] The Roaming Sandstorm, No", "Act 1 - [1.0] The Roaming Sandstorm, No ", SAND)
        write_build(self.folder, "Endgame - [1.0] The Roaming Sandstorm, N", "Endgame - [1.0] The Roaming Sandstorm, N", SAND)
        packages, _ = renamer.load_folder(self.folder)
        packages[0].name = "Skadoosh Sand Disk"
        planned = renamer.plan_renames(
            packages, file_overrides={"Endgame - [1.0] The Roaming Sandstorm, N.build": "Sand - Maps.build"}
        )
        self.assertEqual(sorted(p.new_name for p in planned), ["Sand - Maps.build", "Skadoosh Sand Disk - Act 1.build"])

    def test_apply_moves_originals_to_old_files(self):
        a = write_build(self.folder, "Act 1 - [1.0] The Roaming Sandstorm, No", "Act 1 - [1.0] The Roaming Sandstorm, No ", SAND)
        original = a.read_bytes()
        keep = write_build(self.folder, "Ky's Poison Blade Vortex - Act 1", "Act 1 {1} - [1.0] Ky's Poison Blade Vort", KY)
        (self.folder / "notes.txt").write_text("leave me")
        _, planned = self.plan()
        result = renamer.apply_renames(self.folder, planned)

        self.assertEqual(result.errors, [])
        self.assertEqual(result.renamed, [(a.name, "The Roaming Sandstorm, No - Act 1.build")])
        old = self.folder / "Old Files"
        self.assertEqual((old / a.name).read_bytes(), original)
        self.assertEqual((self.folder / "The Roaming Sandstorm, No - Act 1.build").read_bytes(), original)
        self.assertFalse(a.exists())
        self.assertTrue(keep.exists())
        self.assertFalse((old / keep.name).exists())
        self.assertTrue((self.folder / "notes.txt").exists())
        self.assertIn("->", (old / "rename log.txt").read_text(encoding="utf-8"))

    def test_apply_handles_swapped_names_and_existing_old_files(self):
        # File A should become B's name and B should become A's name.
        a = write_build(self.folder, "P - Two", "One - [1.0] P", "https://x/p", passives=1)
        b = write_build(self.folder, "P - One", "Two - [1.0] P", "https://x/p", passives=2)
        a_bytes, b_bytes = a.read_bytes(), b.read_bytes()
        old = self.folder / "Old Files"
        old.mkdir()
        (old / "P - Two.build").write_text("from an earlier run")
        _, planned = self.plan(rename_organised=True)
        result = renamer.apply_renames(self.folder, planned)

        self.assertEqual(result.errors, [])
        self.assertEqual((self.folder / "P - One.build").read_bytes(), a_bytes)
        self.assertEqual((self.folder / "P - Two.build").read_bytes(), b_bytes)
        self.assertEqual((old / "P - Two.build").read_text(), "from an earlier run")
        self.assertEqual((old / "P - Two (2).build").read_bytes(), a_bytes)

    def test_unreadable_file_is_reported_not_touched(self):
        bad = self.folder / "broken.build"
        bad.write_text("not json")
        packages, problems = renamer.load_folder(self.folder)
        self.assertEqual(packages, [])
        self.assertEqual([p.path for p in problems], [bad])

    def test_subfolders_are_ignored(self):
        (self.folder / "Old Files").mkdir()
        write_build(self.folder / "Old Files", "Act 1 - [1.0] X", "Act 1 - [1.0] X", SAND)
        packages, _ = renamer.load_folder(self.folder)
        self.assertEqual(packages, [])


if __name__ == "__main__":
    unittest.main()
