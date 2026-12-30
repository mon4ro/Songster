"""build_songs.py: the plan, and finding artists, songs and years."""
import os

from helpers import Case, Clock, FakeDatabase, load


class Index(Case):
    def setUp(self):
        super().setUp()
        self.b = load("build_songs", self.folder)
        self.b.time, self.b.random = Clock(), __import__("random").Random(1)
        self.db = FakeDatabase({
            "ABBA": {"country": "SE", "begin": "1972", "songs": {
                "Waterloo": (1974, 500), "Waterloo (Live)": (1980, 400), "SOS": (1975, 300),
                "Mamma Mia - Remix": (1999, 200), "Unknown Year": (None, 100)}},
            "Nirvana": {"country": "US", "begin": "1987", "fans": 900, "songs": {"Lithium": (1991, 9)}},
            "Nirvana UK": {"name": "Nirvana", "country": "GB", "begin": "1965", "fans": 3, "songs": {}},
            "Haloo Helsinki": {"country": "FI", "songs": {}},
            "Elvis": {"country": "US", "type": "Person", "begin": "1935", "songs": {}}})
        self.b.raw_request = self.db.answer

    def test_the_plan(self):
        plan = self.b.parse_plan()
        self.assertGreater(len(plan), 600)
        self.assertEqual({p[0] for p in plan}, {"INT", "FI"})
        self.assertTrue(all(name and name == name.strip() and cap in (6, 12)
                            for _, _, name, cap in plan))
        self.assertEqual([p[2] for p in plan if "NSYNC" in p[2]], ["*NSYNC"])
        allowed = {"INT": set(self.g.GENRES), "FI": set(self.g.FINNISH)}
        self.assertEqual([p for p in plan if p[1] not in allowed[p[0]]], [])

    def test_punk_has_its_own_artists(self):
        plan = {(p[0], p[2]): p[1] for p in self.b.parse_plan()}
        for region, name in (("INT", "Ramones"), ("INT", "Green Day"), ("INT", "Bad Religion"),
                             ("FI", "Pelle Miljoona"), ("FI", "Klamydia")):
            self.assertEqual(plan[region, name], "punk", name)
        self.assertEqual(plan["INT", "Iggy Pop"], "rock")
        names = [p[2] for p in self.b.parse_plan()]
        for name in ("Ramones", "Green Day", "Pelle Miljoona", "Klamydia"):
            self.assertEqual(names.count(name), 1, name)                  # moved, not copied

    def test_indie_has_its_own_artists(self):
        plan = self.b.parse_plan()
        for region, name in (("INT", "Arctic Monkeys"), ("INT", "Radiohead"), ("FI", "Ultra Bra")):
            self.assertEqual([p[:2] for p in plan if p[2] == name], [(region, "indie")], name)

    def test_an_artist(self):
        self.assertEqual(self.b.find_artist("ABBA", False),
                         {"id": "id ABBA", "country": "SE", "first": 1972})
        self.assertIsNone(self.b.find_artist("Nobody At All", False))

    def test_a_shared_name_means_the_best_known(self):
        self.assertEqual(self.b.find_artist("Nirvana", False)["id"], "id Nirvana")

    def test_a_person_does_not_record_as_a_baby(self):
        self.assertEqual(self.b.find_artist("Elvis", False)["first"], 1943)

    def test_top_songs_leave_out_other_versions(self):
        top = self.b.top_songs(self.b.find_artist("ABBA", False))
        self.assertEqual([t for t, _ in top], ["Waterloo", "SOS", "Unknown Year"])

    def test_years(self):
        abba = self.b.find_artist("ABBA", False)
        self.assertEqual(self.b.first_years(abba, ["SOS", "Waterloo", "Unknown Year"]),
                         [1975, 1974, None])

    def test_answers_are_remembered(self):
        abba = self.b.find_artist("ABBA", False)
        self.b.first_years(abba, ["SOS"])
        n = len(self.db.asked)
        self.b.find_artist("ABBA", False)
        self.b.first_years(abba, ["SOS"])
        self.assertEqual(len(self.db.asked), n)
        self.assertTrue(os.path.exists(self.path("build_cache.json")))

    def test_a_busy_server_is_asked_again(self):
        self.db.busy = [503] * 5
        self.assertTrue(self.b.find_artist("ABBA", False))
        self.assertEqual(self.b.STATS["busy"], 5)

    def test_a_refusal_is_not_repeated(self):
        self.db.busy = [404]
        self.assertRaises(self.b.Refused, self.b.find_artist, "ABBA", False)
        self.assertEqual(len(self.db.asked), 1)

    def refuse_top_lists(self, code=401):
        answer = self.db.answer
        self.b.raw_request = lambda url, body: (
            (code, b'{"error": "you need to provide an Auth token"}', None)
            if "popularity" in url else answer(url, body))
        return answer

    def test_a_refused_top_list_is_asked_again_next_time(self):
        abba = self.b.find_artist("ABBA", False)
        answer = self.refuse_top_lists()
        self.assertEqual(self.b.top_songs(abba), [])
        self.assertNotIn(abba["id"], self.b.CACHE["top"])
        self.b.raw_request = answer
        self.assertEqual(self.b.top_songs(abba)[0][0], "Waterloo")

    def test_the_check_really_asks_listenbrainz(self):
        """A remembered list for ABBA hid that ListenBrainz now wants a login."""
        self.b.top_songs(self.b.find_artist("ABBA", False))
        self.refuse_top_lists()
        with self.assertRaises(SystemExit) as stop:
            self.b.check_connections()
        self.assertIn("--token", str(stop.exception))

    def test_at_most_one_question_a_second(self):
        times = []
        answer = self.db.answer
        self.b.raw_request = lambda *a: times.append(self.b.time.now) or answer(*a)
        for name in ("ABBA", "Elvis", "Haloo Helsinki"):
            self.b.find_artist(name, False)
        self.assertTrue(all(b - a >= 1 for a, b in zip(times, times[1:])), times)

    def test_it_gives_up_after_an_hour(self):
        self.b.raw_request = lambda *a: (503, b"", None)
        self.assertRaisesRegex(SystemExit, "Gave up", self.b.find_artist, "ABBA", False)

    def test_song_names_are_compared_like_in_the_game(self):
        for s in list(self.g.SONGS.values()):
            self.assertEqual(self.b.plain(s["title"]), self.g.plain(s["title"]))
