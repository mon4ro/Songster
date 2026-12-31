"""How names and titles are compared, for finding duplicates and songs in Music."""
from helpers import Case


class Names(Case):
    def check(self, function, table):
        for given, wanted in table:
            with self.subTest(given):
                self.assertEqual(function(given), wanted)

    def test_plain_text(self):
        self.check(self.g.plain, [
            ("Hey Jude (Remastered 2015)", "heyjude"), ("Käärijä", "kaarija"), ("AC/DC", "acdc"),
            ("Simon & Garfunkel", "simonandgarfunkel"), ("Song - 2011 Remaster", "song"),
            ("Help! - Mono Version", "help"), ("(Everything I Do)", "everythingido"),
            ("Song [Deluxe]", "song"), ("", ""), (None, ""), ("Up - Down", "updown")])

    def test_the_in_front_of_a_name(self):
        self.check(self.g.short_name, [
            ("The Animals", "animals"), ("Animals", "animals"), ("The The", "the"),
            ("Theo", "theo"), ("Them", "them")])

    def test_versions_of_a_song_have_one_key(self):
        same = ["Song", "Song (Live)", "Song - 2006 Mix", "Song, Pt. 2", "Song, Part Two",
                "Song [Mono]", "SONG"]
        self.assertEqual({self.g.title_key(t) for t in same}, {"song"})

    def test_parts_of_a_classical_work_have_their_own_keys(self):
        self.assertNotEqual(self.g.title_key("The Four Seasons: Spring"),
                            self.g.title_key("The Four Seasons: Winter"))

    def test_a_title_that_is_only_brackets_keeps_a_key(self):
        self.assertTrue(self.g.title_key("(Intro)"))

    def test_every_year_has_an_era(self):
        for year, era in [(1723, "Before 1920"), (1919, "Before 1920"), (1920, "1920-49"),
                          (1949, "1920-49"), (1950, "1950s"), (1999, "1990s"), (2000, "2000s"),
                          (2026, "2020s")]:
            self.assertEqual(self.g.era_of(year), era)

    def test_search_text_can_be_typed_on_a_finnish_keyboard(self):
        self.check(self.g.Clicker.typeable, [
            ("Käärijä", "Käärijä"), ("Beyoncé", "Beyonce"), ("Motörhead", "Motörhead"),
            ("Don’t Stop", "Don't Stop"), ("Wake‐up", "Wake-up"), ("Antonín Dvořák", "Antonin Dvorak")])

    def test_search_text_has_no_brackets(self):
        self.check(self.g.plain_title, [("Song (2011 Remaster)", "Song"), ("Song", "Song"),
                                        ("(I Can't Get No) Satisfaction",
                                         "(I Can't Get No) Satisfaction")])

    def test_music_labels(self):
        read = self.g.Clicker.kind_and_artist
        for kind, artist in [("Song · Rick Astley", ""), ("Song\u2004·\u2004Rick Astley", ""),
                             ("Song", "Rick Astley"), ("Song\u200e • \u200eRick Astley", "")]:
            self.assertEqual(read({"type": kind, "artist": artist}), ("Song", "Rick Astley"))
        self.assertEqual(read({"type": "Artist"}), ("Artist", ""))


class Matching(Case):
    """Which search result, or library track, is the song?"""

    def results(self, *rows):
        self.music.rows = list(rows)
        return self.music.parsed()

    def best(self, song, *rows):
        c = self.g.Clicker.__new__(self.g.Clicker)
        return [r["index"] for r in c.matches(self.results(*rows), song)]

    pop = {"artist": "Bon Jovi", "title": "It's My Life", "genre": "rock"}
    spring = {"artist": "Antonio Vivaldi", "title": "The Four Seasons: Spring",
              "genre": "classical"}

    def test_another_version_only_if_there_is_nothing_better(self):
        self.assertEqual(self.best(
            self.pop, ("It's My Life (Live)", "Song", "Bon Jovi"),
            ("It's My Life", "Album", "Bon Jovi"), ("It's My Life", "Song", "Bon Jovi")), [3])
        self.assertEqual(self.best(self.pop, ("It's My Life (Live)", "Song", "Bon Jovi")), [1])

    def test_other_artists_albums_and_videos_are_no_match(self):
        self.assertEqual(self.best(
            self.pop, ("It's My Life", "Song", "Dr. Alban"), ("Bon Jovi", "Artist", ""),
            ("It's My Life", "Music Video", "Bon Jovi"), ("Always", "Song", "Bon Jovi")), [])

    def test_finnish_and_swedish_music_app(self):
        self.assertEqual(self.best(self.pop, ("It's My Life", "Kappale", "Bon Jovi")), [1])
        self.assertEqual(self.best(self.pop, ("It's My Life", "Låt", "Bon Jovi")), [1])

    def test_joint_artists_match(self):
        self.assertEqual(self.best(self.pop, ("It's My Life", "Song", "Bon Jovi & Friends")), [1])

    def test_curly_apostrophe_matches(self):
        self.assertEqual(self.best(self.pop, ("It’s My Life", "Song", "Bon Jovi")), [1])

    def test_classical_works_are_listed_under_the_performer(self):
        self.assertEqual(self.best(
            self.spring, ("The Four Seasons, Winter", "Song", "Janine Jansen"),
            ("Violin Concerto in E Major, \"Spring\": I. Allegro", "Song", "Janine Jansen")), [2])

    def test_library_tracks(self):
        songs = {n: dict(s, id=n) for n, s in (("pop", self.pop), ("spring", self.spring))}
        rows = [["T1", "", "It's My Life (Live)", "Bon Jovi", "", "Live", 200],
                ["T2", "", "It's My Life", "Bon Jovi", "", "Crush", 200],
                ["T3", "", "It's My Life", "No Doubt", "", "Hits", 200],
                ["T4", "L", "Spring: I. Allegro", "Janine Jansen", "Vivaldi", "Album", 200],
                ["T5", "", "Spring", "Somebody Else", "", "Pop", 200]]
        found = self.g.match(songs, rows)
        self.assertEqual(found["pop"], ("T2", "", "It's My Life", "Bon Jovi"))
        self.assertEqual(found["spring"][:2], ("T4", "L"))

    def test_the_exact_title_comes_first(self):
        song = dict(self.pop, title="Runaway")
        self.assertEqual(self.best(song, ("Runaway (Remastered)", "Song", "Bon Jovi"),
                                   ("Runaway", "Song", "Bon Jovi")), [2, 1])
        rows = [["T1", "", "Runaway (Remastered)", "Bon Jovi", "", "A", 200],
                ["T2", "", "Runaway", "Bon Jovi", "", "B", 200]]
        self.assertEqual(self.g.match({"x": dict(song, id="x")}, rows)["x"][0], "T2")

    def test_a_live_album_is_a_live_version(self):
        rows = [["T1", "", "It's My Life", "Bon Jovi", "", "Live in London", 200],
                ["T2", "", "It's My Life", "Bon Jovi", "", "Crush", 200]]
        self.assertEqual(self.g.match({"x": dict(self.pop, id="x")}, rows)["x"][0], "T2")

    def test_library_artists_may_be_longer_or_shorter(self):
        rows = [["T1", "", "It's My Life", "Bon Jovi & Friends", "", "A", 200]]
        self.assertTrue(self.g.match({"x": dict(self.pop, id="x")}, rows))
        song = dict(self.pop, id="x", artist="Bon Jovi & Friends")
        rows[0][3] = "Bon Jovi"
        self.assertTrue(self.g.match({"x": song}, rows))

    def test_composers_with_a_number(self):
        need = self.g.work_words({"artist": "Johann Strauss II", "title": "The Blue Danube"})
        self.assertEqual(need, ({"strauss"}, {"blue", "danube"}))

    def test_library_without_the_song(self):
        self.assertEqual(self.g.match({"pop": dict(self.pop, id="pop")}, []), {})


class ComposersAndSpellings(Case):
    """2026-12-31: "Pyotr Tchaikovsky" and the Finnish "Tsaikovski" were counted wrong."""

    def right(self, typed, artist):
        song = {"artist": artist, "also_artists": []}
        return self.g.any_artist(typed, song, True)

    def test_a_middle_name_can_be_left_out(self):
        self.assertTrue(self.right("Pyotr Tchaikovsky", "Pyotr Ilyich Tchaikovsky"))
        self.assertTrue(self.right("Wolfgang Mozart", "Wolfgang Amadeus Mozart"))

    def test_other_languages_spellings(self):
        for typed, artist in (("Tsaikovski", "Pyotr Ilyich Tchaikovsky"),
                              ("Tšaikovski", "Pyotr Ilyich Tchaikovsky"),
                              ("Rahmaninov", "Sergei Rachmaninoff"),
                              ("Prokofjev", "Sergei Prokofiev"),
                              ("Stravinski", "Igor Stravinsky"),
                              ("Pjotr Tšaikovski", "Pyotr Ilyich Tchaikovsky")):
            with self.subTest(typed):
                self.assertTrue(self.right(typed, artist))

    def test_wrong_ones_stay_wrong(self):
        for typed, artist in (("Mozart", "Pyotr Ilyich Tchaikovsky"), ("Bach", "Johann Strauss II"),
                              ("Rahmaninov", "Sergei Prokofiev"), ("Tsai", "Pyotr Ilyich Tchaikovsky")):
            with self.subTest(typed):
                self.assertFalse(self.right(typed, artist))
