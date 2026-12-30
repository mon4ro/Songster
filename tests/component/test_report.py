"""songster_report.py: one file that tells what's wrong, without the players' names."""
import getpass
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from helpers import ROOT


def load():
    spec = importlib.util.spec_from_file_location("songster_report",
                                                  os.path.join(ROOT, "songster_report.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Report(unittest.TestCase):
    def setUp(self):
        self.r = load()
        self.folder = tempfile.mkdtemp(prefix="songster")
        self.addCleanup(shutil.rmtree, self.folder, True)
        home = os.path.expanduser("~")
        files = {
            "VERSION": "2.5.0\n",
            "songster.py": 'BUILD = "20261230-120000"\nimport sys\nprint("Tested.")\n',
            "results.json": [{"players": [{"name": "Aarne"}, {"name": "Bea Ström"}], "winner": "Aarne"}],
            "players.json": {"merged": {"Aarnee": "Aarne"}, "hidden": ["Testaaja"]},
            "game_save.json": {"teams": [{"name": "Cecilia"}, {"name": "Jo"}]},
            "phone_key.txt": "zx9k2q",
            "game_log.txt": ("2026-12-30 10:00:00 NEW GAME | Aarne, Bea Ström, Danny | lightning | 5\n"
                             "2026-12-30 10:01:00 reveal | Queen - Bohemian Rhapsody | winner: | Aarne\n"
                             "2026-12-30 10:02:00 click failed | a-ha - Take On Me | row 1 | "
                             "Couldn't find the song's place on the screen.\n"
                             "2026-12-30 10:03:00 reveal | Dingo - Autiotalo | winner: | bea ström\n"
                             "2026-12-30 10:04:00 note | Jo and Johanna played Aarnee's tune\n"),
            "mac_check.txt": "Songster 2.5.0. Opened %s/Songster/x for Cecilia at http://192.168.1.23:8766/p?k=zx9k2q\n" % home,
            "not_found_songs.json": {"Hall & Oates - Private Eyes": "not found"},
        }
        for name, value in files.items():
            with open(os.path.join(self.folder, name), "w", encoding="utf-8") as f:
                f.write(value if isinstance(value, str) else json.dumps(value))
        os.makedirs(os.path.join(self.folder, "tests"))
        with open(os.path.join(self.folder, "tests", "run.py"), "w") as f:
            f.write("import sys\nprint('FAILED unit.test_x.T.test_y')\n"
                    "print('FAILED: 3 tests (unit 3), 1 failed, 0.1 s')\nsys.exit(1)\n")

    def test_names_are_replaced_everywhere(self):
        text = self.r.report(self.folder, tests=False)
        for name in ("Aarne", "Aarnee", "Bea Ström", "bea ström", "Cecilia", "Testaaja", "Danny"):
            self.assertNotIn(name, text)
        self.assertIn("winner: | Player", text)
        self.assertIn("Jo and Johanna", text)          # too short to tell from a word: kept
        self.assertIn("6 player names replaced", text)
        # The same name always gets the same number, whatever its case.
        import re
        aarne = re.findall(r"Player \d+", self.r.anonymizer(self.folder)[0]("Aarne aarne AARNE"))
        self.assertEqual((len(aarne), len(set(aarne))), (3, 1))

    def test_the_computer_and_its_secrets_stay_out(self):
        text = self.r.report(self.folder, tests=False)
        self.assertNotIn(os.path.expanduser("~"), text)
        if len(getpass.getuser()) >= 3:
            self.assertNotIn(getpass.getuser(), text)
        self.assertNotIn("zx9k2q", text)
        self.assertNotIn("192.168.1.23", text)
        self.assertIn("p?k=<key>", text)

    def test_what_helps_is_there(self):
        text = self.r.report(self.folder, tests=True)
        for part in ("===== About this report", "===== Computer", "Songster: 2.5.0, build "
                     "20261230-120000", "===== Setup", "Clicking package (lib): missing",
                     "===== Songster's tests", "FAILED unit.test_x.T.test_y",
                     "Couldn't find the song's place", "===== mac_check.txt",
                     "===== not_found_songs.json", "Private Eyes"):
            self.assertIn(part, text)
        self.assertNotIn("results.json =====", text)    # results themselves aren't sent

    def test_the_players_own_words_come_first(self):
        text = self.r.report(self.folder, tests=False,
                             said="Aarne pressed Play,\nbut no song started.")
        first = text.split("=====")[1:3]
        self.assertEqual(first[0].strip(), "What the player says")
        self.assertIn("Player", first[1])
        self.assertIn("pressed Play,\nbut no song started.", first[1])
        self.assertNotIn("Aarne", text)
        self.assertIn("(nothing written)", self.r.report(self.folder, tests=False))

    def test_asking_ends_at_an_empty_line(self):
        from unittest import mock
        for answers, said in ((["It hangs", "after the 3rd song", "", "not this"], "It hangs\nafter the 3rd song"),
                              ([""], "")):
            with mock.patch("builtins.input", side_effect=answers), mock.patch("builtins.print"):
                self.assertEqual(self.r.ask_what_happened(), said)

    def test_a_copy_from_before_versions(self):
        os.remove(os.path.join(self.folder, "VERSION"))
        self.assertIn("no VERSION file", self.r.report(self.folder, tests=False))

    def test_damaged_files_do_not_stop_the_report(self):
        """That is when a report is needed most. Names from the whole files still go."""
        names = ("results.json", "played.json", "players.json", "game_heard.json",
                 "game_save.json", "last_settings.json")
        for damage in ('["mine"]', '{"a": 1}', '{"merged": 5, "hidden": 7, "teams": 3}', "[[1], null]",
                       '[{"players": 4, "knew": 5}]', "7", '"x"', "null", '{"half', ""):
            for name in names:
                with open(os.path.join(self.folder, name), "w", encoding="utf-8") as f:
                    f.write(damage)
            text = self.r.report(self.folder, tests=False)
            self.assertIn("===== Computer", text, damage)
            self.assertNotIn("Danny", text, damage)     # known from the log

    def test_files_that_powershell_wrote_are_cleaned_too(self):
        """setup_tests.txt is UTF-16 on Windows: names in it must be recognised."""
        with open(os.path.join(self.folder, "setup_tests.txt"), "w", encoding="utf-16") as f:
            f.write("File %s in %s, for Cecilia" % (getpass.getuser(), os.path.expanduser("~")))
        text = self.r.report(self.folder, tests=False)
        part = text.split("===== setup_tests.txt =====")[1]
        self.assertRegex(part, r"File \S+ in ~, for Player \d")
        self.assertNotIn("\0", text)
        if len(getpass.getuser()) >= 3:
            self.assertNotIn(getpass.getuser(), text)

    def test_it_writes_the_file_and_says_where(self):
        # Run in the made-up folder: the tests must never depend on the players' own files.
        shutil.copy2(os.path.join(ROOT, "songster_report.py"), self.folder)
        out = tempfile.mkdtemp(prefix="report")
        self.addCleanup(shutil.rmtree, out, True)
        done = subprocess.run([sys.executable, os.path.join(self.folder, "songster_report.py"),
                               "--no-tests", "--no-questions", "--no-show"], stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=120,
                              env=dict(os.environ, SONGSTER_REPORT_DIR=out))
        self.assertEqual(done.returncode, 0, done.stderr)
        [name] = os.listdir(out)
        self.assertRegex(name, r"^Songster report \d{4}-\d\d-\d\d \d{4}\.txt$")
        self.assertIn("Saved: ", done.stdout)
        with open(os.path.join(out, name), encoding="utf-8") as f:
            self.assertIn("===== Computer", f.read())


if __name__ == "__main__":
    unittest.main()
