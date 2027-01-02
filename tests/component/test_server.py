"""The web server: who may do what, and what the pages get."""
import json
import threading
import time

from helpers import ServerCase


class Doors(ServerCase):
    """The TV page is for this Mac only; phones need the key."""

    def test_pages(self):
        import urllib.request
        with urllib.request.urlopen("http://localhost:%d/" % self.server.server_port) as link:
            self.assertEqual(link.headers["Content-Type"], "text/html; charset=utf-8")
            self.assertEqual(link.headers["Cache-Control"], "no-store")
        code, page = self.ask("/")
        self.assertEqual(code, 200)
        self.assertIn(self.g.VERSION, page)
        self.assertNotIn("@VERSION@", page)
        self.assertEqual(self.phone("/")[0], 404)
        self.assertEqual(self.phone("/p")[0], 200)
        self.assertEqual(self.ask("/song_list")[0], 404)

    def test_state_needs_the_key(self):
        self.assertEqual(self.ask("/api/state", host="192.168.1.5")[0], 403)
        self.assertEqual(self.ask("/api/state", key="wrong1")[0], 403)
        self.assertEqual(self.phone("/api/state")[0], 200)
        self.assertEqual(self.ask("/api/state")[0], 200)

    def test_only_the_mac_sees_the_setup(self):
        self.assertIn("setup", self.ask("/api/state")[1])
        self.assertNotIn("setup", self.phone("/api/state")[1])

    def test_phones_cannot_start_games_or_change_the_list(self):
        for do in ("new", "scan", "list", "add"):
            self.assertEqual(self.phone("/api/" + do, self.settings())[0], 403, do)
        self.assertIsNone(self.g.GAME)

    def test_other_web_sites_cannot_press_buttons(self):
        """A page elsewhere can send forms to this Mac, but not JSON."""
        for kind in ("text/plain", "application/x-www-form-urlencoded"):
            self.assertEqual(self.ask("/api/quit", {}, headers={"Content-Type": kind})[0], 404)
        self.assertEqual(self.ask("/api/state", host="evil.example")[0], 403)

    def test_nonsense_gets_an_answer(self):
        self.assertEqual(self.ask("/api/new", raw=b"{broken")[0], 400)
        self.assertEqual(self.ask("/api/new", {})[0], 400)
        self.assertEqual(self.ask("/api/new", [1])[0], 400)
        self.assertEqual(self.ask("/api/place", {"gap": 0})[0], 400)
        self.assertEqual(self.ask("/api/__init__", {})[0], 400)
        self.ask("/api/new", self.settings())
        for body in ({}, {"gap": "x"}, {"gap": None}, {"gap": 0, "team": "x"}):
            self.assertEqual(self.ask("/api/place", body)[0], 400, body)
        self.assertEqual(self.ask("/api/draw", {})[0], 400)
        self.assertEqual(self.g.GAME.d["phase"], "guess")

    def test_too_much_text(self):
        """Refused: the server answers 404 and closes the connection without reading it all.
        On a busy computer the closing can come first: that is a refusal too (it was flaky)."""
        try:
            code = self.ask("/api/name", {"artist": "x" * 200000})[0]
        except (ConnectionResetError, BrokenPipeError):
            code = 404
        self.assertEqual(code, 404)


class Playing(ServerCase):
    def setUp(self):
        super().setUp()
        code, self.state = self.ask("/api/new", self.settings("Aino", "Mikko"))
        self.assertEqual(code, 200)

    def test_a_round_over_the_network(self):
        code, s = self.phone("/api/lock", {"round": 1})
        self.assertEqual((code, s["game"]["phase"]), (200, "revealed"))
        code, s = self.phone("/api/next", {"round": 1})
        self.assertEqual((s["game"]["turn"], s["game"]["round"]), (1, 2))
        self.assertEqual(self.read("game_save.json")["turn"], 1)

    def test_two_people_pressing_next_move_on_only_once(self):
        self.phone("/api/lock", {"round": 1})
        answers = []
        threads = [threading.Thread(target=lambda: answers.append(
            self.phone("/api/next", {"round": 1}))) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual([c for c, _ in answers], [200] * 6)
        self.assertEqual(self.g.GAME.d["round"], 2)

    def test_a_refused_move_changes_nothing(self):
        before = json.dumps(self.g.GAME.d)
        code, s = self.phone("/api/place", {"gap": 5})
        self.assertEqual((code, s["error"]), (400, "No such place."))
        self.assertEqual(json.dumps(self.g.GAME.d), before)

    def test_only_news_is_sent(self):
        rev = self.phone("/api/state")[1]["rev"]
        self.assertNotIn("game", self.phone("/api/state?rev=%d" % rev)[1])
        self.phone("/api/place", {"gap": 0})
        news = self.phone("/api/state?rev=%d" % rev)[1]
        self.assertIn("game", news)
        self.assertGreater(news["rev"], rev)

    def test_the_tv_knows_when_phones_come_and_go(self):
        self.assertFalse(self.ask("/api/state")[1]["phones"])
        self.phone("/api/state")
        self.assertTrue(self.ask("/api/state")[1]["phones"])
        self.g.PHONE_SEEN -= 16
        self.assertFalse(self.ask("/api/state?rev=%d" % self.g.REV)[1]["phones"])

    def test_ending_stops_the_music(self):
        orders = []
        self.player.order = lambda *what: orders.append(what)
        self.phone("/api/quit", {})
        self.assertEqual((orders, self.player.wanted), ([("pause",)], None))

    def test_a_silent_game_after_one_with_sound(self):
        self.player.state = "playing"
        self.ask("/api/new", self.settings())
        self.assertEqual(self.player.state, "idle")

    def test_the_tv_hears_when_the_first_phone_joins(self):
        rev = self.g.REV
        self.phone("/api/state")
        self.assertEqual(self.g.REV, rev + 1)
        self.phone("/api/state")
        self.assertEqual(self.g.REV, rev + 1)

    def test_ending_early(self):
        self.assertIsNone(self.phone("/api/quit", {})[1]["game"])
        self.assertIsNone(self.read("game_save.json"))
        self.assertEqual(self.g.leaderboard()["games"], 0)

    def test_new_songs_start_the_music(self):
        self.silent_player()
        started = []
        self.player.start = lambda song, settings: started.append(song["id"])
        self.ask("/api/new", self.settings(sound=True))
        self.g.GAME.active["tokens"] = 1
        for do in ("swap", "skip"):
            self.phone("/api/" + do, {})
        self.phone("/api/lock", {})
        self.phone("/api/next", {})
        self.assertEqual(len(started), 4)
        self.assertEqual(started[-1], self.g.GAME.d["song"]["id"])
        self.phone("/api/place", {"gap": 0})
        self.assertEqual(len(started), 4)

    def test_looking_through_the_library_again(self):
        done = threading.Event()
        self.player.scan = lambda songs: done.set()
        self.ask("/api/scan", {})
        self.assertTrue(done.wait(2))

    def test_a_phone_that_only_waits_still_counts(self):
        self.phone("/api/state")
        self.assertTrue(self.phone("/api/state?rev=%d" % self.g.REV)[1]["phones"])

    def test_finnish_letters(self):
        import urllib.request
        self.g.GAME.d["teams"][0]["name"] = "Äijä"
        link = urllib.request.urlopen("http://localhost:%d/api/state" % self.server.server_port)
        self.assertIn("Äijä", link.read().decode())

    def test_the_shopping_list(self):
        songs = self.ask("/api/list", self.settings())[1]["list"].splitlines()
        self.assertGreater(len(songs), 150)
        self.assertEqual(len(songs), len(set(songs)))
        self.assertIsNotNone(self.g.GAME)

    def test_too_few_songs_leaves_the_old_game(self):
        old = self.g.GAME
        code, s = self.ask("/api/new", self.settings(sound=True))
        self.assertEqual(code, 400)
        self.assertIn("No songs left", s["error"])
        self.assertIs(self.g.GAME, old)


class Reports(ServerCase):
    def setUp(self):
        super().setUp()
        self.ask("/api/new", self.settings("Aino", "Mikko"))
        self.song_id = self.g.GAME.d["song"]["id"]

    def report(self, **k):
        return self.phone("/api/report", dict({"id": self.song_id, "kind": "year", "text": "1984",
                                               "by": "Aino"}, **k))

    def now(self):
        return self.g.GAME.d["song"]["id"]

    def test_saved_with_instructions(self):
        self.report()
        self.report(kind="nonsense")
        saved = self.read("reports.json")
        self.assertIn("corrections.json", saved["about"])
        first, second = saved["reports"]
        self.assertEqual((first["problem"], first["details"], first["by"], first["fixed"]),
                         ("wrong year", "1984", "Aino", False))
        self.assertEqual(first["song"]["id"], self.song_id)
        self.assertEqual(second["problem"], "other")
        self.assertEqual(self.now(), self.song_id)

    def test_replay_throws_the_song_out(self):
        self.phone("/api/lock", {})
        self.report(replay=True)
        self.assertNotEqual(self.now(), self.song_id)
        self.assertEqual(self.read("bad_songs.json"), {self.song_id: "wrong year"})
        self.assertEqual(self.g.GAME.d["teams"][0]["cards"], [])

    def test_replay_from_an_old_screen_only_reports(self):
        self.report(replay=True)                       # not revealed yet
        self.assertEqual(self.now(), self.song_id)

    def test_what_was_typed_and_what_music_played(self):
        d = self.g.GAME.d
        d["naming"] = {"artist": "typed", "title": ""}
        d["song"]["also_artists"] = ["Guest"]
        self.player.clicker = type("", (), {"label": ("Song (Live)", "Somebody")})()
        self.player.loaded = self.song_id
        self.report()
        other = next(i for i in self.g.SONGS if i != self.song_id)
        self.report(id=other)
        mine, theirs = self.read("reports.json")["reports"]
        self.assertEqual((mine["typed"]["artist"], mine["also_accepted"]), ("typed", ["Guest"]))
        self.assertEqual(mine["music_app_label"], "Song (Live) / Somebody")
        self.assertNotIn("typed", theirs)
        self.assertNotIn("music_app_label", theirs)
        self.g.GAME = None
        self.assertEqual(self.report()[0], 200)

    def test_an_unknown_song(self):
        self.assertEqual(self.report(id="No - Such")[0], 400)


class Leaderboard(ServerCase):
    def win(self, teams, winner):
        self.ask("/api/new", self.settings(*teams, goal=2))
        g = self.g
        for _ in range(2 * len(teams) + 2):
            d = g.GAME.d
            mine = d["turn"] == winner
            years = [c["year"] for c in g.GAME.active["cards"]] if d["turn"] < len(teams) else []
            gaps = [i for i in range(len(years) + 1)
                    if g.fits(g.GAME.active["cards"], i, d["song"]["year"]) == mine]
            if not years:
                self.phone("/api/lock", {})
            elif gaps:
                self.phone("/api/place", {"gap": gaps[0]})
                self.phone("/api/lock", {})
                if g.GAME.d["phase"] == "steal":
                    self.phone("/api/reveal", {})
            if g.GAME.d["phase"] == "won":
                return
            self.phone("/api/next", {})
        self.fail("nobody won")

    def test_wins_are_counted_once(self):
        self.win(["Aino", "Mikko"], 0)
        board = lambda: self.ask("/api/state")[1]["setup"]["board"]
        self.assertEqual(board()["games"], 1)            # already while the winner is shown
        self.phone("/api/quit", {})
        self.assertEqual(board()["games"], 1)
        self.win(["AINO", "Lars"], 1)
        self.ask("/api/new", self.settings("Aino"))      # a new game stores it too
        rows = {r["name"]: (r["games"], r["wins"]) for r in board()["rows"]}
        self.assertEqual(rows, {"AINO": (2, 1), "Mikko": (1, 0), "Lars": (1, 1)})
        self.assertEqual(board()["rows"][0]["name"], "Lars")   # 1 of 1 beats 1 of 2
        self.assertEqual(len(self.read("results.json")), 2)


    def test_a_win_counts_once_when_the_others_play_on(self):
        self.win(["A", "B", "C"], 0)
        round_ = self.g.GAME.d["round"]
        for _ in range(2):                                # two phones press at once
            self.assertEqual(self.phone("/api/go_on", {"round": round_})[0], 200)
        self.assertEqual((self.g.GAME.d["round"], self.g.GAME.d["phase"]), (round_ + 1, "guess"))
        self.assertIsNone(self.g.read_json(self.path("results.json"), None))
        self.phone("/api/quit", {})                       # they stop halfway
        saved = self.read("results.json")
        self.assertEqual([(g["winner"], [p["place"] for p in g["players"]]) for g in saved],
                         [("A", [1, None, None])])


class AddArtist(ServerCase):
    def setUp(self):
        super().setUp()
        import sys
        from helpers import FakeDatabase, load
        index = load("build_songs", self.folder)
        index.PAUSE = 0
        self.db = FakeDatabase({
            "Dirty Loops": {"country": "SE", "begin": "2008", "songs": {
                "Hit Me": (2014, 900), "Hit Me (Live)": (2015, 800), "Work Shit Out": (2020, 500),
                "No Year": (None, 9)}},
            "Uusi Bändi": {"country": "FI", "songs": {"Hitti": (2024, 5)}}})
        index.raw_request = self.db.answer
        sys.modules["build_songs"] = index
        self.addCleanup(sys.modules.pop, "build_songs", None)

    def add(self, artist, genre="jazz", title=""):
        code, s = self.ask("/api/add", {"artist": artist, "genre": genre, "title": title})
        if code != 200:
            return s["error"]
        for _ in range(500):
            if not self.g.ADDED["busy"]:
                return self.g.ADDED["message"]
            time.sleep(0.01)
        self.fail("still busy")

    def test_best_known_songs_with_years(self):
        self.assertEqual(self.add("Dirty Loops"),
                         "Added 2 songs by Dirty Loops: Hit Me (2014), Work Shit Out (2020). "
                         "They can come up from the next game on.")
        s = self.g.SONGS["Dirty Loops - Hit Me"]
        self.assertEqual((s["genre"], s["era"], s["region"]), ("jazz", "2010s", "INT"))
        self.assertTrue(self.g.right_artist("dirty loop", "Dirty Loops", True))
        self.assertIn("already has them", self.add("Dirty Loops"))
        self.assertIn("Dirty Loops - Hit Me", self.g.load_songs()[0])      # after a restart
        self.assertFalse(__import__("os").path.exists(self.path("build_cache.json")))

    def test_the_page_shows_that_it_is_working(self):
        rev = self.g.REV
        seen = []
        import sys
        index = sys.modules["build_songs"]
        real = index.raw_request
        index.raw_request = lambda *a: seen.append(dict(self.g.ADDED)) or real(*a)
        self.add("Dirty Loops")
        self.assertTrue(seen[0]["busy"])
        self.assertIn("Looking up Dirty Loops", seen[0]["message"])
        self.assertGreaterEqual(self.g.REV, rev + 3)

    def test_the_new_songs_can_be_drawn(self):
        self.add("Dirty Loops")
        self.g.HISTORY.update({i: 1 for i in self.g.SONGS if "Dirty" not in i})
        picker = self.g.Picker(self.g.clean_settings(self.settings(finnish=0, genres={"jazz": 1})))
        self.assertEqual(picker.pick()["artist"], "Dirty Loops")

    def test_one_song(self):
        self.assertIn("Added 1 song by", self.add("Dirty Loops", title="Work Shit Out"))

    def test_genres(self):
        self.add("Dirty Loops", "polka", "Hit Me")
        self.assertEqual(self.g.SONGS.pop("Dirty Loops - Hit Me")["genre"], "pop")
        self.add("Dirty Loops", "iskelmä")
        self.assertEqual(self.g.SONGS["Dirty Loops - Hit Me"]["genre"], "pop")
        self.add("Dirty Loops", "lastenlaulut", "Work Shit Out")
        s = self.g.SONGS.pop("Dirty Loops - Work Shit Out", None) or self.fail("not added")
        self.add("Uusi Bändi", "iskelmä")
        s = self.g.SONGS["Uusi Bändi - Hitti"]
        self.assertEqual((s["genre"], s["region"]), ("iskelmä", "FI"))

    def test_problems_are_told_and_it_can_be_used_again(self):
        self.assertIn("doesn't know", self.add("Nobody"))
        self.assertIn("Type the artist", self.add("  "))
        self.db.busy = [404]
        self.assertIn("Couldn't look up", self.add("Dirty Loops"))
        self.assertIn("Added 2", self.add("Dirty Loops"))

    def test_a_disk_problem_does_not_block_it_for_good(self):
        real = self.g.write_json

        def full(path, value):
            if "extra" in path:
                raise OSError("disk full")
            real(path, value)
        self.g.write_json = full
        self.assertIn("disk full", self.add("Dirty Loops"))
        self.g.write_json = real
        self.assertNotIn("Still looking", self.add("Dirty Loops"))

    def test_a_dead_database_does_not_hang(self):
        """build_songs.py itself waits for an hour."""
        from helpers import Clock
        import sys
        index = sys.modules["build_songs"]
        index.time, index.PAUSE = Clock(), 1.1
        self.g.time = index.time
        index.raw_request = lambda *a: (503, b"", None)
        self.g.add_artist("Dirty Loops", "jazz", "")
        self.assertIn("too busy", self.g.ADDED["message"])
        self.assertLess(index.time.now - 1_800_000_000, 300)


class Network(ServerCase):
    """2026-12-31: started without Wi-Fi, the QR code kept 127.0.0.1 until a restart."""

    def test_the_qr_code_follows_the_address(self):
        g = self.g
        self.assertTrue(g.refresh_join("127.0.0.1"))
        join = self.ask("/api/state")[1]["setup"]["join"]
        self.assertTrue(join["offline"])
        self.assertIn("127.0.0.1", join["url"])
        self.assertTrue(g.refresh_join("192.168.1.23"))               # joined the Wi-Fi
        join = self.ask("/api/state")[1]["setup"]["join"]
        self.assertFalse(join["offline"])
        self.assertEqual(join["url"], "http://192.168.1.23:%d/p?k=abc234" % g.PORT)
        self.assertIn("<svg", join["qr"])
        self.assertFalse(g.refresh_join("192.168.1.23"))              # nothing new: nothing done


class Library(AddArtist):
    """The menu's Songs and library: the list, Leave out, and removing added songs."""

    def songs(self):
        code, d = self.ask("/api/songs")
        self.assertEqual(code, 200)
        return {r[0]: r for r in d["rows"]}, d

    def test_only_the_main_screen_reads_it(self):
        self.assertEqual(self.ask("/api/songs", key="abc234")[0], 404)    # a phone would see every year
        for action in ("leave_out", "remove_song"):
            self.assertEqual(self.phone("/api/" + action, {"id": "x"})[0], 403, action)

    def test_every_song_with_where_it_comes_from(self):
        self.add("Dirty Loops")
        rows, d = self.songs()
        self.assertEqual(len(rows), len(self.g.SONGS))
        self.assertEqual(rows["Dirty Loops - Hit Me"][1:7], [2014, "Hit Me", "Dirty Loops", "jazz", "INT", "added"])
        self.assertEqual(d["added"], 2)
        built = next(r for r in rows.values() if r[6] != "added")
        self.assertEqual(built[6], "built")                              # the tests' list is the built-in one

    def test_leave_out_and_put_back(self):
        song = next(iter(self.g.SONGS))
        before = self.songs()[1]["songs"]
        self.assertEqual(self.ask("/api/leave_out", {"id": song, "out": True})[0], 200)
        rows, d = self.songs()
        self.assertEqual((rows[song][8], rows[song][9], d["songs"]), ("out", "left out", before - 1))
        self.assertIn(song, self.read("bad_songs.json"))
        self.assertEqual(self.ask("/api/leave_out", {"id": song, "out": False})[0], 200)
        self.assertEqual(self.songs()[0][song][8], "")
        self.assertNotIn(song, self.read("bad_songs.json"))

    def test_a_song_left_out_never_comes_up(self):
        out = sorted(self.g.SONGS)[::2]                                  # half of them
        for song in out:
            self.ask("/api/leave_out", {"id": song, "out": True})
        drawn = set()
        for _ in range(30):
            self.assertEqual(self.ask("/api/new", self.settings("Aino", "Mikko"))[0], 200)
            drawn.add(self.g.GAME.d["song"]["id"])
        self.assertEqual(drawn & set(out), set())

    def test_removing_an_added_song(self):
        self.add("Dirty Loops")
        self.assertEqual(self.ask("/api/remove_song", {"id": "Dirty Loops - Hit Me"})[0], 200)
        self.assertNotIn("Dirty Loops - Hit Me", self.g.SONGS)
        self.assertEqual([s["title"] for s in self.read("extra_songs.json")], ["Work Shit Out"])
        built = next(s for s in self.g.SONGS.values() if s.get("from") != "added")
        code, answer = self.ask("/api/remove_song", {"id": built["id"]})
        self.assertEqual((code, answer["error"]), (400, "Only songs added with Add an artist can be removed."))
        self.assertIn(built["id"], self.g.SONGS)


class AddArtistWithoutListenBrainz(AddArtist):
    def test_a_refusal_says_so_and_a_named_song_still_works(self):
        import sys
        sys.modules["build_songs"].top_songs = lambda artist: []   # ListenBrainz asks for a login
        said = self.add("Dirty Loops")
        self.assertIn("ListenBrainz didn't answer", said)
        self.assertNotIn("Dirty Loops - Hit Me", self.g.SONGS)
        self.assertIn("Added 1 song by Dirty Loops", self.add("Dirty Loops", title="Hit Me"))


class AskForSongs(AddArtist):
    """Add an artist's "Ask for these songs": an email with the songs in it; nothing is sent."""

    def setUp(self):
        super().setUp()
        self.opened = []
        self.g.OPEN["it"] = lambda target, reveal=False: self.opened.append(target)

    def body(self):
        import urllib.parse
        link = self.opened[-1]
        self.assertTrue(link.startswith("mailto:?subject=Songster%3A%20songs%20to%20add&body="), link)
        return urllib.parse.unquote(link.split("&body=", 1)[1])

    def test_the_typed_artist_and_the_added_songs(self):
        self.add("Dirty Loops")
        code, _ = self.ask("/api/ask_songs", {"artist": "Aino  Band", "title": "Kesä", "genre": "rock"})
        self.assertEqual(code, 200)
        body = self.body()
        self.assertIn("- Aino Band - Kesä (rock)", body)
        self.assertIn("Added with Add an artist on this computer:\n- Dirty Loops - Hit Me (2014, jazz)", body)
        self.assertIn("From Songster ", body)

    def test_an_artist_without_a_song(self):
        self.ask("/api/ask_songs", {"artist": "Aino Band", "title": "", "genre": "metal"})
        self.assertIn("- Aino Band, the best-known songs (metal)", self.body())
        self.assertNotIn("Added with", self.body())

    def test_nothing_to_ask_for(self):
        code, answer = self.ask("/api/ask_songs", {"artist": " ", "title": "", "genre": "pop"})
        self.assertEqual((code, answer["error"]), (400, "Type an artist, and a song if you like, then ask."))
        self.assertEqual(self.opened, [])

    def test_only_from_the_computer(self):
        self.assertEqual(self.phone("/api/ask_songs", {"artist": "x"})[0], 403)
