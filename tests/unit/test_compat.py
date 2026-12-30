"""Which computers Songster has been checked on, and what an untested one is told."""
import subprocess
import sys
from unittest import mock

from helpers import Case


class App:
    def __init__(self, version, problem=""):
        self.v, self.trouble = version, problem

    def problem(self):
        return self.trouble

    def version(self):
        if self.v is None:
            raise RuntimeError("Music didn't answer")
        return self.v


class Compatibility(Case):
    def check(self, mac, music, system="darwin"):
        with mock.patch.object(self.g.sys, "platform", system), \
                mock.patch.object(self.g.platform, "mac_ver", lambda: (mac, ("", "", ""), "")):
            return self.g.compatibility(App(music))

    def test_a_tested_mac(self):
        ok, text = self.check("26.6.2", "1.6.6")
        self.assertEqual((ok, text), (True, "Tested on macOS 26.6 with Music 1.6."))

    def test_small_updates_count_as_tested(self):
        self.assertTrue(self.check("26.6", "1.6.9")[0])

    def test_a_newer_music_is_not_tested_yet(self):
        """Music 1.7 changed its search results: an untested version says what to do."""
        ok, text = self.check("27.0.1", "1.7")
        self.assertIsNone(ok)
        self.assertIn("macOS 27.0 with Music 1.7 hasn't been tested yet", text)
        self.assertIn("mac_check.py", text)

    def test_music_that_does_not_answer(self):
        self.assertIsNone(self.check("26.6", None)[0])

    def test_windows_goes_by_the_version_of_spotify(self):
        self.g.TESTED_SPOTIFY = ["1.3"]
        self.assertEqual(self.check("", "1.3.14.3042", "win32"),
                         (True, "Tested on Windows with Spotify 1.3."))
        ok, text = self.check("", "1.4.1", "win32")
        self.assertIsNone(ok)
        self.assertIn("Spotify 1.4 hasn't been tested yet", text)
        self.assertIn("spotify_check.py", text)
        self.assertIn("Open Spotify", self.check("", None, "win32")[1])

    def test_windows_without_its_parts_and_others_have_no_sound(self):
        with mock.patch.object(self.g.sys, "platform", "win32"):
            self.assertEqual(self.g.compatibility(App("1.3", "Run setup_wizard.bat.")),
                             (False, "Run setup_wizard.bat."))
        self.assertEqual(self.check("", "1.6", "linux")[0], False)

    def test_versions_in_the_table_are_short(self):
        for mac, music in self.g.TESTED:
            self.assertRegex(mac, r"^\d+\.\d+$")
            self.assertRegex(music, r"^\d+\.\d+$")

    def test_the_start_page_is_told_when_untested(self):
        self.g.COMPAT.update(ok=None, text="Not tested yet.")
        self.assertEqual(self.g.setup_info()["compat"], "Not tested yet.")
        self.g.COMPAT.update(ok=True, text="Tested.")
        self.assertEqual(self.g.setup_info()["compat"], "")

    def test_the_wizard_asks_with_compat(self):
        """--compat answers at once: 0 tested, 1 not yet, 2 won't work."""
        # In the test's own folder: the players' own files must not decide this.
        done = subprocess.run([sys.executable, self.path("songster.py"), "--compat"],
                              capture_output=True, text=True, timeout=60)
        self.assertIn(done.returncode, (0, 1, 2))
        self.assertTrue(done.stdout.strip())
