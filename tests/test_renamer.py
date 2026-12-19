import json
import os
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

BASE_TIME_NS = 1_765_000_000_000_000_000


def write_build(folder: Path, file_stem: str, name: str, link: str, order: int = 0, passives: int = 10):
    """Write a build file. ``order`` sets its timestamp, as a download would."""
    data = {
        "author": "x",
        "link": link,
        "ascendancy": "Ranger3",
        "inventory_slots": [{"additional_text": "Crone Knife\n1. 40% increased Physical Damage", "slot_x": 0}],
        "name": name,
        "passives": [{"id": f"p{i}"} for i in range(passives)],
        "skills": [],
    }
    path = folder / f"{file_stem}.build"
    path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    t = BASE_TIME_NS + order * 10_000_000
    os.utime(path, ns=(t, t))
    return path


class ParseNameTests(unittest.TestCase):
    def test_versioned_name_with_order_mark(self):
        section, fragment, complete, hint = renamer.parse_name("Act 5-6 {5} - [1.0] Ky's Poison Blade Vo")
        self.assertEqual((section, fragment, complete, hint), ("Act 5-6", "Ky's Poison Blade Vo", False, 5))

    def test_cut_on_a_space_means_last_word_is_whole(self):
        _, fragment, complete, _ = renamer.parse_name("Act 1 - [1.0] The Roaming Sandstorm, No ")
        self.assertEqual(fragment.strip(), "The Roaming Sandstorm, No")
        self.assertTrue(complete)

    def test_cut_inside_version(self):
        section, fragment, _, _ = renamer.parse_name("Twink Poison Burst Arrow Character - [1.")
        self.assertEqual((section, fragment), ("Twink Poison Burst Arrow Character", ""))

    def test_name_without_version(self):
        section, fragment, _, _ = renamer.parse_name("Default - Kripp's Gigantic Minion Army I")
        self.assertEqual((section, fragment), ("Default", "Kripp's Gigantic Minion Army I"))

    def test_organised_name(self):
        self.assertEqual(
            renamer.parse_organised("Woolie's WOLFMAN - 04 Mid Endgame [READ NOTES]"),
            ("Woolie's WOLFMAN", 4, "Mid Endgame [READ NOTES]"),
        )

    def test_downloaded_names_are_not_mistaken_for_organised(self):
        self.assertIsNone(renamer.parse_organised("Act 1 {1} - [1.0] Ky's Poison Blade Vort"))
        self.assertIsNone(renamer.parse_organised("Endgame - 100 Div - [1.0] Some Build"))
        self.assertIsNone(renamer.parse_organised("Default - Kripp's Gigantic Minion Army I"))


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

    def load(self):
        packages, problems = renamer.load_folder(self.folder)
        self.assertEqual(problems, [])
        return packages

    def plan(self, **kwargs):
        packages = self.load()
        return packages, renamer.plan_renames(packages, **kwargs)

    def names_inside(self):
        return sorted(
            json.loads(p.read_text(encoding="utf-8"))["name"] for p in self.folder.glob("*.build")
        )

    def test_groups_by_link_and_numbers_in_download_order(self):
        write_build(self.folder, "Late Atlas - [1.0] Ancestral Shadow Bell", "Late Atlas - [1.0] Ancestral Shadow Bell", BELLS, order=1)
        write_build(self.folder, "Early Endgame - [0.5.5] Woolie's WOLFMAN", "Early Endgame - [0.5.5] Woolie's WOLFMAN", WOOLIE, order=3)
        write_build(self.folder, "Acts 1-3 - [0.5.5] Woolie's WOLFMAN (Lea", "Acts 1-3 - [0.5.5] Woolie's WOLFMAN (Lea", WOOLIE, order=2)
        packages, planned = self.plan()
        self.assertEqual([p.name for p in packages], ["Ancestral Shadow Bells", "Woolie's WOLFMAN"])
        self.assertEqual(
            [p.display_name for p in planned],
            [
                "Ancestral Shadow Bells - 01 Late Atlas",
                "Woolie's WOLFMAN - 01 Acts 1-3",
                "Woolie's WOLFMAN - 02 Early Endgame",
            ],
        )

    def test_apply_sets_in_game_name_and_keeps_everything_else(self):
        a = write_build(self.folder, "Act 1 - [1.0] The Roaming Sandstorm, No", "Act 1 - [1.0] The Roaming Sandstorm, No ", SAND)
        original_text = a.read_text(encoding="utf-8")
        original_mtime = a.stat().st_mtime_ns
        (self.folder / "notes.txt").write_text("leave me")
        _, planned = self.plan()
        result = renamer.apply_renames(self.folder, planned)

        self.assertEqual(result.errors, [])
        new = self.folder / "The Roaming Sandstorm, No - 01 Act 1.build"
        self.assertEqual(result.renamed, [(a.name, new.name)])
        expected = json.loads(original_text)
        expected["name"] = "The Roaming Sandstorm, No - 01 Act 1"
        self.assertEqual(new.read_text(encoding="utf-8"), json.dumps(expected, separators=(",", ":")))
        self.assertEqual(new.stat().st_mtime_ns, original_mtime)
        old = self.folder / "Old Files" / a.name
        self.assertEqual(old.read_text(encoding="utf-8"), original_text)
        self.assertFalse(a.exists())
        self.assertTrue((self.folder / "notes.txt").exists())
        self.assertIn("->", (self.folder / "Old Files" / "rename log.txt").read_text(encoding="utf-8"))

    def test_second_run_changes_nothing(self):
        write_build(self.folder, "x", "Act 1 {1} - [1.0] Ky's Poison Blade Vort", KY, order=1)
        write_build(self.folder, "y", "BV Swap - [1.0] Ky's Poison Blade Vortex", KY, order=2)
        _, planned = self.plan()
        renamer.apply_renames(self.folder, planned)
        packages, planned = self.plan()
        self.assertEqual([p.action for p in planned], ["keep", "keep"])
        self.assertEqual(packages[0].name, "Ky's Poison Blade")

    def test_package_name_edit_is_remembered(self):
        write_build(self.folder, "x", "Act 1 {1} - [1.0] Ky's Poison Blade Vort", KY, order=1)
        packages = self.load()
        packages[0].name = "Ky's Poison Blade Vortex"
        renamer.apply_renames(self.folder, renamer.plan_renames(packages))
        # A new section downloaded later joins the package, after the others.
        write_build(self.folder, "BV Swap - [1.0] Ky's Poison Blade Vortex", "BV Swap - [1.0] Ky's Poison Blade Vortex", KY, order=0)
        packages, planned = self.plan()
        self.assertEqual(packages[0].name, "Ky's Poison Blade Vortex")
        self.assertEqual(
            [(p.action, p.display_name) for p in planned],
            [("keep", "Ky's Poison Blade Vortex - 01 Act 1"), ("update", "Ky's Poison Blade Vortex - 02 BV Swap")],
        )

    def test_reuses_package_name_from_file_names(self):
        write_build(self.folder, "Ky's Poison Blade Vortex - Act 1", "Act 1 {1} - [1.0] Ky's Poison Blade Vort", KY, order=1)
        write_build(self.folder, "Kripp's Gigantic Minion Army Infernalist", "Default - Kripp's Gigantic Minion Army I", "https://x/kripp")
        packages, _ = self.plan()
        self.assertEqual(
            sorted(p.name for p in packages), ["Kripp's Gigantic Minion Army Infernalist", "Ky's Poison Blade Vortex"]
        )

    def test_reordering_and_section_edits(self):
        a = write_build(self.folder, "a", "Act 1 - [1.0] The Roaming Sandstorm, No ", SAND, order=1)
        b = write_build(self.folder, "b", "Endgame - [1.0] The Roaming Sandstorm, N", SAND, order=2)
        packages = self.load()
        packages[0].files.reverse()
        planned = renamer.plan_renames(packages, section_overrides={b.name: "Maps"})
        self.assertEqual(
            [p.display_name for p in planned],
            ["The Roaming Sandstorm, No - 01 Maps", "The Roaming Sandstorm, No - 02 Act 1"],
        )
        renamer.apply_renames(self.folder, planned)
        self.assertEqual(self.names_inside(), ["The Roaming Sandstorm, No - 01 Maps", "The Roaming Sandstorm, No - 02 Act 1"])
        # The order sticks on the next run because the numbers are in the names.
        _, planned = self.plan()
        self.assertTrue(all(p.action == "keep" for p in planned))

    def test_same_package_name_twice_gets_a_counter(self):
        write_build(self.folder, "x1", "Act 1 - [1.0] Same Build", "https://x/one")
        write_build(self.folder, "x2", "Act 1 - [1.0] Same Build", "https://x/two")
        _, planned = self.plan()
        self.assertEqual(
            sorted(p.new_name for p in planned), ["Same Build - 01 Act 1 (2).build", "Same Build - 01 Act 1.build"]
        )

    def test_apply_handles_swapped_names_and_existing_old_files(self):
        a = write_build(self.folder, "P - 02 One", "P - 02 One", "https://x/p", order=1)
        b = write_build(self.folder, "P - 01 Two", "P - 01 Two", "https://x/p", order=2)
        packages = self.load()
        packages[0].files.reverse()  # now One, Two: each wants the other's file name
        old = self.folder / "Old Files"
        old.mkdir()
        (old / "P - 02 One.build").write_text("from an earlier run")
        result = renamer.apply_renames(self.folder, renamer.plan_renames(packages))

        self.assertEqual(result.errors, [])
        self.assertEqual(self.names_inside(), ["P - 01 One", "P - 02 Two"])
        self.assertEqual(json.loads((self.folder / "P - 01 One.build").read_text())["name"], "P - 01 One")
        self.assertEqual((old / "P - 02 One.build").read_text(), "from an earlier run")
        self.assertTrue((old / "P - 02 One (2).build").exists())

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
