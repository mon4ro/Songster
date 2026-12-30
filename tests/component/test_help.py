"""The start page's "Help and updates": a report from a button, made while the game goes on."""
import os
import time

from helpers import ServerCase

STAND_IN = '''
import os, time, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
def make_report(folder, said="", tests=True):
    """Waits for the test to say go, like a report that takes its time."""
    while not os.path.exists(os.path.join(HERE, "go")):
        time.sleep(0.02)
    if os.path.exists(os.path.join(HERE, "fail")):
        raise OSError("disk full")
    with open(os.path.join(folder, "said.txt"), "w") as f:
        f.write(said)
    base = os.path.join(folder, "reports")
    os.makedirs(base, exist_ok=True)
    packed = os.path.join(base, "Songster report 2026-12-31 10.00.zip")
    zipfile.ZipFile(packed, "w").close()
    return base, packed
'''


class Report(ServerCase):
    def setUp(self):
        super().setUp()
        with open(self.path("songster_report.py"), "w") as f:
            f.write(STAND_IN)
        self.opened = []
        self.g.OPEN["it"] = lambda target, reveal=False: self.opened.append((target, reveal))

    def report(self):
        return self.ask("/api/state")[1]["setup"]["help"]["report"]

    def until(self, test, seconds=5):
        end = time.time() + seconds
        while time.time() < end:
            if test():
                return
            time.sleep(0.02)
        self.fail("waited too long")

    def test_made_in_the_background_while_the_game_answers(self):
        began = time.time()
        self.assertEqual(self.ask("/api/make_report", {"said": "It hangs"})[0], 200)
        self.assertLess(time.time() - began, 2)
        self.assertTrue(self.report()["busy"])
        self.assertEqual(self.ask("/api/new", self.settings("Aino", "Mikko"))[0], 200)  # meanwhile
        self.assertEqual(self.ask("/api/make_report", {})[0], 400)                     # one at a time
        open(self.path("go"), "w").close()
        self.until(lambda: not self.report()["busy"])
        self.assertEqual(self.report(), {"busy": False, "error": "",
                                         "zip": "Songster report 2026-12-31 10.00.zip"})
        self.assertEqual(self.read("said.txt"), "It hangs")

    def test_show_the_file_and_write_an_email(self):
        self.assertEqual(self.ask("/api/show_report", {})[0], 400)          # nothing made yet
        open(self.path("go"), "w").close()
        self.ask("/api/make_report", {"said": ""})
        self.until(lambda: self.report()["zip"])
        self.ask("/api/show_report", {})
        self.assertEqual(len(self.opened), 1)
        self.assertTrue(self.opened[0][1] and self.opened[0][0].endswith(".zip"))
        self.ask("/api/email_report", {})
        mail, shown = self.opened[1:]
        self.assertTrue(mail[0].startswith("mailto:?subject=Songster%20report%202026-12-31"))
        self.assertIn("drag%20it%20into%20this%20message", mail[0])
        self.assertEqual(self.g.REPORT_TO, "")                               # no address yet
        self.assertTrue(shown[1])

    def test_a_failed_report_is_told(self):
        open(self.path("go"), "w").close()
        open(self.path("fail"), "w").close()
        self.ask("/api/make_report", {})
        self.until(lambda: not self.report()["busy"])
        self.assertEqual(self.report()["error"], "The report couldn't be made: disk full")

    def test_the_page_never_gets_whole_paths(self):
        open(self.path("go"), "w").close()
        self.ask("/api/make_report", {})
        self.until(lambda: self.report()["zip"])
        self.assertNotIn(os.sep, self.report()["zip"])

    def test_only_on_the_computer(self):
        for action in ("make_report", "show_report", "email_report"):
            self.assertEqual(self.phone("/api/" + action, {})[0], 403, action)

    def test_without_the_report_script(self):
        os.remove(self.path("songster_report.py"))
        code, answer = self.ask("/api/make_report", {})
        self.assertEqual(code, 400)
        self.assertIn("songster_report.py is missing", answer["error"])
