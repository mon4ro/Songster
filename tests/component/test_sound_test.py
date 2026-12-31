"""The start page's "Test the sound": 4 songs played by the running Songster's own player."""
import os
import time

from helpers import Case, ServerCase


class SoundTest(Case):
    clicking = True

    def setUp(self):
        super().setUp()
        self.g.COMPAT.update(ok=True, text="")
        self.player.app.problem = lambda: ""  # the stand-in works on Windows too, without osascript
        typed = self.g.Clicker.typeable
        for artist, title, *_ in self.g.SOUND_SONGS[:3]:
            self.music.catalogue[typed(artist + " " + self.g.plain_title(title))] = [
                (title, "Song", artist)]
        artist, title, *_ = self.g.SOUND_SONGS[3]  # Vivaldi: only somebody else's song
        self.music.catalogue[typed(artist + " " + self.g.plain_title(title))] = [
            ("Winter", "Song", "Helmi Testaaja")]

    def state(self):
        return self.g.HELP["sound"]

    def run_test(self):
        self.g.start_sound_test()
        end = __import__("time").time() + 30
        while self.state()["busy"] and __import__("time").time() < end:
            __import__("time").sleep(0.02)
        return self.state()

    def refused(self):
        with self.assertRaises(self.g.Oops) as e:
            self.g.start_sound_test()
        return str(e.exception)

    def test_each_song_is_told_and_written_down(self):
        t = self.run_test()
        self.assertEqual([r["ok"] for r in t["results"]], [True, True, True, False], t["results"])
        self.assertEqual(t["done"], "3 of 4 songs played. Make a report, so that it can be fixed.")
        text = self.read("sound_test.txt")
        self.assertIn("OK      a-ha - Take On Me", text)
        self.assertIn("FAILED  Antonio Vivaldi", text)

    def test_the_games_own_songs_stay_as_they_were(self):
        before = dict(self.g.SONGS)
        self.run_test()
        self.assertEqual(self.g.SONGS, before)

    def test_not_during_a_game(self):
        self.g.GAME = self.g.Game.new(self.settings())
        self.assertEqual(self.refused(), "Finish or end the game first.")

    def test_not_when_other_music_plays(self):
        self.music.playing = True
        self.assertIn("Pause it first", self.refused())

    def test_not_without_clicking(self):
        self.player.clicker = None
        self.assertIn("--allow-clicking", self.refused())


class FromThePhone(ServerCase):
    def test_only_on_the_computer(self):
        self.assertEqual(self.phone("/api/sound_test", {})[0], 403)
