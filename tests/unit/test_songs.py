"""The song list: built-in, indexed, corrected, added."""
import json
import os

from helpers import ROOT, Case


def song(artist, title, year, genre="pop", country="GB", listeners=100):
    return dict(artist=artist, title=title, year=year, genre=genre, country=country,
                listeners=listeners)


def index(*songs):
    """An index must have 200 songs to count."""
    return list(songs) + [song("Filler %d" % i, "Tune %d" % i, 1980, listeners=1)
                          for i in range(200)]


class BuiltIn(Case):
    def test_300_good_songs(self):
        songs = [s for s in self.g.SONGS.values()
                 if not s["kids"] and not s.get("track") and s["genre"] != self.g.ANIME]
        self.assertEqual(len(songs), 300)
        self.assertEqual(self.g.SOURCE, "300 built-in songs")
        for s in songs:
            self.assertIn(s["genre"], self.g.GENRES if s["region"] == "INT" else self.g.FINNISH)
            self.assertTrue(1600 < s["year"] <= 2026 and s["era"] == self.g.era_of(s["year"]), s)
            self.assertTrue(0 < s["fame"] <= 1)

    def test_names_can_be_searched(self):
        for s in self.g.SONGS.values():
            for text in (s["artist"], s["title"]):
                self.assertEqual(text, text.strip())
                self.assertTrue(self.g.answer_words(text), text)


class Films(Case):
    def test_the_list(self):
        films = [s for s in self.g.SONGS.values() if s["genre"] == self.g.FILM]
        self.assertGreaterEqual(len(films), 100)
        self.assertEqual(len({s["title"] for s in films}), len(films))
        for s in films:
            self.assertTrue(1930 < s["year"] <= 2026, s)
            self.assertTrue(s["track"] and self.g.words(s["track"]), s)
            self.assertTrue(s["id"].endswith("(film)"))
        self.assertGreaterEqual(len({s["era"] for s in films}), 8)

    def test_only_in_its_own_game(self):
        for film in (False, True):
            picker = self.g.Picker(self.g.clean_settings(self.settings(film=film)))
            genres = {picker.pick()["genre"] == self.g.FILM for _ in range(60)}
            self.assertEqual(genres, {film})

    def test_the_film_and_its_composer_are_the_answer(self):
        g = self.g
        jaws = g.card(next(s for s in g.SONGS.values() if s["title"] == "Jaws"))
        for strict in (True, False):
            for name in ("John Williams", "williams", "Williams"):
                self.assertTrue(g.any_artist(name, jaws, not strict), name)
            for name in ("Jaws", "Tappajahai", "tappajahai"):
                self.assertTrue(g.any_title(name, jaws, not strict), name)
            self.assertFalse(g.any_artist("Hans Zimmer", jaws, not strict))
            self.assertFalse(g.any_title("Star Wars", jaws, not strict))
        lotr = g.card(next(s for s in g.SONGS.values() if s["title"].startswith("The Lord")))
        self.assertTrue(g.any_title("Taru sormusten herrasta", lotr, True))
        self.assertTrue(g.any_title("Lord of the Rings", lotr, True))
        self.assertEqual(g.other_artists(jaws, "Jaws", "Boston Pops & John Williams"), [])

    def test_a_song_with_the_same_name_as_a_film_stays_apart(self):
        self.write("songs.json", index(song("Vangelis", "Chariots of Fire", 1981, "electronic")))
        songs = self.g.load_songs()[0]
        self.assertEqual(songs["Vangelis - Chariots of Fire"]["genre"], "electronic")
        self.assertIn("Vangelis - Chariots of Fire (film)", songs)


class Anime(Case):
    def songs(self):
        return [s for s in self.g.SONGS.values() if s["genre"] == self.g.ANIME]

    def test_the_list(self):
        songs = self.songs()
        self.assertGreaterEqual(len(songs), 70)
        self.assertEqual(len({(s["artist"], s["title"]) for s in songs}), len(songs))
        for s in songs:
            self.assertEqual(s["region"], "INT")
            self.assertTrue(1950 < s["year"] <= 2026, s)
            self.assertNotIn("", s["also_titles"] + s["also_artists"], s)
        self.assertGreaterEqual(len({s["era"] for s in songs}), 7)   # a timeline needs spread
        asked = {(s["artist"], s["title"]) for s in songs}
        for wanted in (("Ikimonogakari", "Blue Bird"), ("Masatoshi Ono", "departure!"),
                       ("Yugo Kanno", "Il vento d'oro")):
            self.assertIn(wanted, asked)
        self.assertTrue(any(s["artist"] == "TUYU" for s in songs))

    def test_the_well_known_artists_are_in_the_list(self):
        """A name spelled another way would leave its songs out without a word."""
        with open(os.path.join(ROOT, "songs", "songs.json"), encoding="utf-8") as f:
            have = {(s["genre"], s["artist"]) for s in json.load(f)}
        self.assertEqual([(g, n) for g, names in self.g.WELL_KNOWN.items() for n in names
                          if (g, n) not in have], [])
        self.assertLessEqual(set(self.g.WELL_KNOWN), set(self.g.GENRES))

    def test_only_for_those_who_choose_it(self):
        g = self.g
        self.assertFalse(g.clean_settings(self.settings())["genres"][g.ANIME])   # not by default
        picker = g.Picker(g.clean_settings(self.settings(finnish=0, genres={g.ANIME: 10})))
        self.assertEqual({picker.pick()["genre"] for _ in range(40)}, {g.ANIME})

    def test_the_anime_goes_with_the_card(self):
        g = self.g
        card = g.card(g.SONGS["Ikimonogakari - Blue Bird"])
        self.assertEqual(card["anime"], "Naruto Shippuden")
        self.assertEqual(g.card(g.SONGS["Mariya Takeuchi - Plastic Love"])["anime"], "")

    def test_other_names_are_right_answers(self):
        g = self.g
        blue = g.card(g.SONGS["Tatsuya Kitani - Ao no Sumika"])
        we_are = g.card(g.SONGS["Hiroshi Kitadani - We Are!"])
        for lenient in (False, True):
            self.assertTrue(g.any_title("Where Our Blue Is", blue, lenient))
            self.assertTrue(g.any_title("Ao no Sumika", blue, lenient))
            self.assertTrue(g.any_artist("Kitadani Hiroshi", we_are, lenient))
            self.assertFalse(g.any_title("Kaikai Kitan", blue, lenient))

    def test_apple_musics_names_are_found(self):
        g = self.g
        clicker = g.Clicker.__new__(g.Clicker)
        row = lambda name, artist: {"name": name, "type": "Song · " + artist, "artist": ""}
        cases = [("Tatsuya Kitani - Ao no Sumika", row("Where Our Blue Is", "Tatsuya Kitani")),
                 ("Hiroshi Kitadani - We Are!", row("We Are!", "Kitadani Hiroshi")),
                 ("DAOKO - Uchiage Hanabi", row("Uchiagehanabi", "DAOKO×米津玄師")),
                 ("Youmi Kimura - Itsumo Nando Demo", row("Always With Me", "木村弓"))]
        for song_id, right in cases:
            song = g.SONGS[song_id]
            cover = row(right["name"], "AmaLee")
            other = row("Lemon", right["type"].split(" · ")[1])
            self.assertEqual(clicker.matches([cover, other, right], song), [right], song_id)


class Kids(Case):
    def test_50_childrens_songs(self):
        songs = [s for s in self.g.SONGS.values() if s["kids"]]
        self.assertEqual(len(songs), 50)
        for s in songs:
            self.assertEqual((s["genre"], s["region"]), ("lastenlaulut", "FI"))
            self.assertTrue(1940 < s["year"] <= 2026)
        self.assertGreaterEqual(len({s["era"] for s in songs}), 7)   # a timeline needs spread

    def test_a_grown_ups_song_can_be_both(self):
        self.write("songs.json", index(song("Tapio Rautavaara", "Päivänsäde ja menninkäinen", 1965,
                                            "iskelmä", "FI")))
        songs = self.g.load_songs()[0]
        s = songs["Tapio Rautavaara - Päivänsäde ja menninkäinen"]
        self.assertEqual((s["genre"], s["kids"], s["year"]), ("iskelmä", True, 1949))
        self.assertEqual(sum(s["kids"] for s in songs.values()), 50)


class Indexed(Case):
    files = {"songs.json": index(
        song("Queen", "Bohemian Rhapsody", 1975, "rock", listeners=900),
        song("Queen", "Bohemian Rhapsody - 2011 Mix", 1974, "rock", listeners=50),
        song("The Queen", "Bohemian Rhapsody (Live)", 1986, "rock", listeners=40),
        song("Nightwish", "Nemo", 2004, "metal", "FI", 80),
        song("Bach", "Suite: Air", 1731, "classical", "DE", 0),
        song("Bach", "Toccata", 1708, "classical", "DE", 9),
        song("Bach", "Toccata (Live)", 1700, "classical", "DE", 0),
        song("Late", "Known", 1980, listeners=700), song("Late", "Known (Mix)", 1999)),
        "corrections.json": {"Nightwish - Nemo": {"year": 2005, "genre": "rock",
                                                  "artists": ["Tarja"], "titles": ["Nobody"]},
                             "Filler 7 - Tune 7": {"remove": True},
                             "Not - There": {"year": 1}}}

    def test_used_instead_of_the_built_in_list(self):
        self.assertEqual(self.g.SOURCE, "your indexed list")

    def test_one_of_each_song_with_the_earliest_year(self):
        found = [s for s in self.g.SONGS.values() if "Queen" in s["artist"]]
        self.assertEqual([(s["title"], s["year"]) for s in found], [("Bohemian Rhapsody", 1974)])

    def test_a_later_version_does_not_change_the_year(self):
        self.assertEqual(self.g.SONGS["Late - Known"]["year"], 1980)
        self.assertEqual(self.g.SONGS["Bach - Toccata"]["year"], 1708)

    def test_finnish_songs_know_their_region(self):
        self.assertEqual({s["artist"] for s in self.g.SONGS.values()
                          if s["region"] == "FI" and not s["kids"]},
                         {"Nightwish"})

    def test_who_is_well_known(self):
        self.write("corrections.json", {})
        self.write("songs.json", index(
            song("Daft Punk", "One", 1997, "electronic"), song("Pan Sonic", "Two", 1997, "electronic"),
            song("Weather Report", "Three", 1977, "jazz")))
        self.write("extra_songs.json", [song("Autechre", "Four", 1994, "electronic")])
        known = {s["artist"]: s["known"] for s in self.g.load_songs()[0].values()}
        self.assertEqual([known[n] for n in ("Daft Punk", "Pan Sonic", "Weather Report", "Autechre")],
                         [True, False, True, True])    # Autechre: added by the players themselves

    def test_corrections(self):
        s = self.g.SONGS["Nightwish - Nemo"]
        self.assertEqual((s["year"], s["genre"], s["era"]), (2005, "rock", "2000s"))
        self.assertEqual((s["also_artists"], s["also_titles"]), (["Tarja"], ["Nobody"]))
        self.assertNotIn("Filler 7 - Tune 7", self.g.SONGS)
        self.assertIn("Filler 8 - Tune 8", self.g.SONGS)

    def test_fame_is_relative_within_genre_and_era(self):
        self.assertEqual(self.g.SONGS["Queen - Bohemian Rhapsody"]["fame"], 1)
        self.assertEqual(self.g.SONGS["Bach - Suite: Air"]["fame"], 0.7)

    def test_better_known_songs_have_more_fame(self):
        songs = index(song("Big", "Hit", 1981, listeners=5), song("Small", "Tune", 1982, listeners=0))
        self.write("songs.json", songs[::-1])
        self.write("corrections.json", {})
        found = self.g.load_songs()[0]
        self.assertGreater(found["Big - Hit"]["fame"], 0.99)
        self.assertLess(found["Small - Tune"]["fame"], 0.01)


class CorrectedYear(Case):
    """A corrected year wins over the earlier year of a duplicate."""
    files = {"songs.json": index(song("A", "Hit", 1990, listeners=900),
                                 song("A", "Hit (Remix)", 1970, listeners=5)),
             "corrections.json": {"A - Hit": {"year": 1985}}}

    def test_it_stays(self):
        self.assertEqual(self.g.SONGS["A - Hit"]["year"], 1985)


class SmallIndex(Case):
    files = {"songs.json": [song("A", "B", 1999)],
             "extra_songs.json": [song("Dirty Loops", "Hit Me", 2014, "jazz", "SE")]}

    def test_an_index_that_has_just_begun_is_not_used(self):
        self.assertEqual(self.g.SOURCE, "300 built-in songs")
        self.assertNotIn("A - B", self.g.SONGS)

    def test_added_artists_are_there(self):
        s = self.g.SONGS["Dirty Loops - Hit Me"]
        self.assertEqual((s["region"], s["era"], s["also_artists"]), ("INT", "2010s", []))


class Files(Case):
    def test_a_broken_file_counts_as_empty(self):
        with open(self.path("x.json"), "w") as f:
            f.write('{"half": ')
        self.assertEqual(self.g.read_json(self.path("x.json"), "none"), "none")
        self.assertEqual(self.g.read_json(self.path("gone.json"), 7), 7)

    def test_writing_keeps_letters_and_leaves_no_scraps(self):
        self.g.write_json(self.path("x.json"), {"a": "Käärijä"})
        self.assertIn("Käärijä", self.read("x.json")["a"])
        import os
        self.assertFalse(os.path.exists(self.path("x.json.tmp")))

    def test_the_phone_key_stays_the_same(self):
        key = self.g.phone_key()
        self.assertRegex(key, r"^[a-z2-9]{6}$")
        self.assertEqual(self.g.phone_key(), key)
        with open(self.path("phone_key.txt"), "w") as f:
            f.write("not a key")
        self.assertRegex(self.g.phone_key(), r"^[a-z2-9]{6}$")
