"""Stopping and starting the program, and the indexer's whole run."""
import csv
import io
import os
import sys
import contextlib
from unittest import mock

from helpers import Case, Clock, FakeDatabase, load


class Restart(Case):
    clicking = True

    def main(self, *args):
        """Run main() until Ctrl + C, which comes at once."""
        server = mock.Mock()
        server.serve_forever.side_effect = KeyboardInterrupt
        self.g.GameServer = lambda *a: server
        self.g.threading.Thread = mock.Mock()
        self.g.webbrowser = mock.Mock()
        self.g.lan_address = lambda: "192.168.1.5"
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["songster.py", *args]), contextlib.redirect_stdout(out):
            self.g.main()
        return out.getvalue()

    def saved(self, **changes):
        self.silent_player()
        self.g.GAME = self.g.Game.new(self.settings(sound=True, **changes))
        return self.g.GAME

    def again(self):
        self.g.write_json(self.g.SAVE_FILE, self.g.GAME.d)
        self.start_program()
        return self.main("--no-browser")

    def test_first_start(self):
        text = self.main()
        self.assertIn("Songster " + self.g.version_text(), text)
        self.assertRegex(self.g.JOIN["url"], r"^http://192.168.1.5:8766/p\?k=[a-z2-9]{6}$")
        self.assertIn("<svg", self.g.JOIN["qr"])
        self.g.webbrowser.open.assert_called_once()
        self.assertIsNone(self.g.GAME)

    def test_the_game_goes_on(self):
        game = self.saved()
        game.lock({})
        game.next({})
        song, key = game.d["song"]["id"], self.g.phone_key()
        self.again()
        self.assertEqual((self.g.GAME.d["song"]["id"], self.g.GAME.d["turn"]), (song, 1))
        self.assertEqual(self.g.KEY, key)
        self.assertIn(song, self.g.HISTORY)
        self.assertNotIn("left", self.g.GAME.view())        # until the song plays again

    def test_in_the_middle_of_stealing(self):
        game = self.saved()
        game.d["teams"][0]["cards"] = [dict(game.d["song"], year=1900)]
        game.d["teams"][1]["tokens"] = 1
        game.lock({}, time_up=True)
        self.assertEqual(game.d["phase"], "steal")
        self.clock.sleep(9999)
        self.again()
        self.assertEqual(self.g.GAME.view()["left"], 15)

    def test_a_paused_game_stays_paused(self):
        game = self.saved()
        game.start_clock(60)
        game.freeze({})
        self.again()
        self.assertEqual((self.g.GAME.view()["paused"], self.g.GAME.view()["left"]), (True, 120))

    def test_a_save_from_an_older_version_is_left_alone(self):
        self.write("game_save.json", {"settings": {}})
        self.main("--no-browser")
        self.assertIsNone(self.g.GAME)

    def test_the_port_is_taken(self):
        self.g.GameServer = mock.Mock(side_effect=OSError)
        self.assertRaisesRegex(SystemExit, "already running", self.g.main)

    def test_a_second_songster_on_the_same_port_is_refused(self):
        """Windows lets two programs share a port unless told not to."""
        first = self.g.GameServer(("127.0.0.1", 0), self.g.Handler)
        self.addCleanup(first.server_close)
        with self.assertRaises(OSError):
            self.g.GameServer(first.server_address, self.g.Handler).server_close()

    def test_windows_starts_without_sound(self):
        """Songster.bat always asks for clicking: that mustn't stop the game from starting."""
        self.g.PLAYER = self.g.Player(self.g.SpotifyApp())
        with mock.patch.object(self.g.sys, "platform", "win32"):
            text = self.main("--allow-clicking", "--no-browser")
        self.assertIn("Songster is running", text)
        self.assertIn("Titles shown", text)
        self.assertIsNone(self.g.PLAYER.clicker)
        self.assertNotIn("Mac", text)
        self.assertNotIn("start with --allow-clicking", text)

    def test_clicking_needs_the_lib_folder(self):
        self.g.GameServer = mock.Mock()
        with mock.patch.object(sys, "argv", ["x", "--allow-clicking"]), \
                mock.patch.dict(sys.modules, {"applemusic_mcp": None}), mock.patch.dict(os.environ):
            path = list(sys.path)
            self.assertRaisesRegex(SystemExit, "lib folder", self.g.main)
            sys.path[:] = path

    def test_clicking_needs_the_permission(self):
        package = mock.MagicMock()
        with mock.patch.dict(sys.modules, {"applemusic_mcp": package}), mock.patch.dict(os.environ):
            path = list(sys.path)
            package.macperms.accessibility.return_value = False
            package.macperms.ui_permission.return_value = "Accessibility"
            self.assertRaisesRegex(RuntimeError, "Accessibility", self.g.Clicker)
            package.macperms.accessibility.return_value = True
            self.assertIs(self.g.Clicker().app, package.applescript)
            self.assertEqual(os.environ["APPLEMUSIC_LEVEL"], "music")   # nothing more than Music
            sys.path[:] = path

    def test_a_new_file_means_a_new_version(self):
        old = self.g.VERSION
        with open(self.path("songster.py"), "a") as f:
            f.write("\n")
        self.start_program()
        self.assertNotEqual(self.g.VERSION, old)


class WholeIndex(Case):
    def setUp(self):
        super().setUp()
        self.db = FakeDatabase({
            "ABBA": {"country": "SE", "songs": {"SOS": (1975, 300), "Waterloo": (1974, 500)}},
            "Eppu Normaali": {"country": "FI", "songs": {"Murheellisten laulujen maa": (1982, 5)}},
            "Toto": {"country": "US", "songs": {"Africa": (1982, 7), "Rosanna": (1982, 6)}}})
        self.ready()

    def ready(self):
        self.b = b = load("build_songs", self.folder)
        b.time, b.raw_request = Clock(), self.db.answer
        b.ARTISTS = {"INT": {"pop": "ABBA; Nobody Known"}, "FI": {"rock": "Eppu Normaali"}}
        b.SINGLES, b.CLASSICAL = "rock|Toto|Africa", "Bach|DE|Suite: Air|1731"

    def run_it(self):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["build_songs.py"]), contextlib.redirect_stdout(out):
            self.b.main()
        return out.getvalue()

    def test_from_nothing_to_a_song_list(self):
        text = self.run_it()
        songs = {(s["artist"], s["title"], s["year"], s["genre"], s["country"])
                 for s in self.read("songs.json")}
        self.assertEqual(songs, {
            ("Bach", "Suite: Air", 1731, "classical", "DE"), ("ABBA", "SOS", 1975, "pop", "SE"),
            ("ABBA", "Waterloo", 1974, "pop", "SE"), ("Toto", "Africa", 1982, "rock", "US"),
            ("Eppu Normaali", "Murheellisten laulujen maa", 1982, "rock", "FI")})
        self.assertIn("DONE: 5 songs", text)
        self.assertIn("No songs found for: Nobody Known", text)
        with open(self.path("songs.csv"), encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f, delimiter=";"))
        self.assertEqual((len(rows), rows[0][0]), (6, "artist"))

    def test_a_second_run_goes_on_from_the_first(self):
        self.run_it()
        n = len(self.db.asked)
        self.ready()
        self.run_it()
        self.assertLess(len(self.db.asked) - n, 3)
        self.assertEqual(len(self.read("songs.json")), 5)

    def test_a_service_that_wants_a_login(self):
        self.db.artists["ABBA"]["songs"] = {}
        with self.assertRaisesRegex(SystemExit, "token"):
            self.run_it()
