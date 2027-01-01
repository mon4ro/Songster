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
import zipfile

from helpers import ROOT


def load():
    spec = importlib.util.spec_from_file_location("songster_report",
                                                  os.path.join(ROOT, "tools", "songster_report.py"))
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
        shutil.copy2(os.path.join(ROOT, "tools", "songster_report.py"), self.folder)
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


class Folders(unittest.TestCase):
    """make_report: a folder of cleaned copies and a zip of it, for the page's button."""

    def setUp(self):
        self.r = load()
        self.folder = tempfile.mkdtemp(prefix="songster")
        self.addCleanup(shutil.rmtree, self.folder, True)
        home = os.path.expanduser("~")
        files = {"VERSION": "2.12.0\n", "songster.py": 'BUILD = "20261230-120000"\n',
                 "results.json": json.dumps([{"players": [{"name": "Aarne"}], "winner": "Aarne"}]),
                 "players.json": json.dumps({"merged": {}, "hidden": ["Testaaja"]}),
                 "phone_key.txt": "zx9k2q",
                 "game_log.txt": ("2026-12-30 10:00:00 NEW GAME | Aarne, Bea Ström | lightning | 5\n"
                                  "2026-12-30 10:01:00 reveal | Queen - Bohemian Rhapsody | winner: | Aarne\n"
                                  "Opened %s/Songster for http://192.168.1.23:8766/p?k=zx9k2q\n" % home),
                 "mac_check.txt": "Testaaja checked it in %s\n" % home}
        for name, text in files.items():
            with open(os.path.join(self.folder, name), "w", encoding="utf-8") as f:
                f.write(text)

    def test_cleaned_copies_and_a_zip(self):
        where, packed = self.r.make_report(self.folder, said="Aarne pressed Play", tests=False)
        self.assertTrue(packed.endswith(".zip"))
        self.assertRegex(os.path.basename(packed), r"^Songster report \d{4}-\d\d-\d\d \d\d\.\d\d\.zip$")
        with zipfile.ZipFile(packed) as z:
            names = z.namelist()
            texts = {n: z.read(n).decode("utf-8") for n in names}
        inside = sorted(n.split("/", 1)[1] for n in names)
        self.assertEqual(inside, ["game_log.txt", "mac_check.txt", "report.txt"])
        for name, text in texts.items():
            for secret in ("Aarne", "Bea Ström", "Testaaja", "zx9k2q", "192.168.1.23",
                           os.path.expanduser("~")):
                self.assertNotIn(secret, text, (name, secret))
                self.assertNotIn(secret, name)
        self.assertIn("pressed Play", texts[[n for n in names if n.endswith("report.txt")][0]])
        self.assertEqual(sorted(os.listdir(where)), inside)

    def test_the_newest_games_records_go_in_without_names(self):
        where = os.path.join(self.folder, "data", "game_records")
        os.makedirs(where)
        for n in range(1, 6):
            with open(os.path.join(where, "game-%d.jsonl" % n), "w", encoding="utf-8") as f:
                f.write(json.dumps({"do": "new", "game": {"teams": [{"name": 'Veera "V" K'}]}}) + "\n")
                f.write(json.dumps({"do": "join", "with": {"team": 'Veera "V" K'}, "by": 0}) + "\n{half a li")
            os.utime(f.name, (n * 1000, n * 1000))
        folder, _ = self.r.make_report(self.folder, tests=False)
        self.assertEqual(sorted(n for n in os.listdir(folder) if n.startswith("game-")),
                         ["game-3.jsonl", "game-4.jsonl", "game-5.jsonl"])
        with open(os.path.join(folder, "game-5.jsonl"), encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn("Veera", text)
        new, join = map(json.loads, text.splitlines())
        self.assertRegex(join["with"]["team"], r"^Player \d$")
        self.assertEqual(new["game"]["teams"][0]["name"], join["with"]["team"])

    def test_a_damaged_log_doesnt_stop_it(self):
        with open(os.path.join(self.folder, "game_log.txt"), "wb") as f:
            f.write(b"\xff\xfe\x00broken \x80\x81 log")
        where, packed = self.r.make_report(self.folder, tests=False)
        self.assertTrue(os.path.exists(packed))

    def test_the_newest_ten_stay(self):
        base = os.path.join(self.folder, "data", "reports")
        os.makedirs(base)
        for n in range(12):
            os.makedirs(os.path.join(base, "2026-12-%02d 10.00" % (n + 1)))
            open(os.path.join(base, "Songster report 2026-12-%02d 10.00.zip" % (n + 1)), "w").close()
        self.r.make_report(self.folder, tests=False)
        left = os.listdir(base)
        self.assertEqual(sum(e.endswith(".zip") for e in left), 10)
        self.assertEqual(sum(os.path.isdir(os.path.join(base, e)) for e in left), 10)
        self.assertNotIn("2026-12-01 10.00", left)
