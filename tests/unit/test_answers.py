"""Is a typed artist or title right? Strict and lenient rules."""
from helpers import Case, load

YES, NO, EITHER = True, False, None

# typed, real name, right with strict rules, right with lenient rules
ARTISTS = [
    ('bruno mars', 'Bruno Mars', YES, YES),
    ('Bruno Marz', 'Bruno Mars', NO, YES),
    ('Springsteen', 'Bruce Springsteen', NO, YES),
    ('springstein', 'Bruce Springsteen', NO, YES),
    ('Bruce', 'Bruce Springsteen', NO, EITHER),
    ('beatles', 'The Beatles', YES, YES),
    ('The Beetles', 'The Beatles', NO, YES),
    ('Elvis', 'Elvis Presley', NO, YES),
    ('Hendrix', 'The Jimi Hendrix Experience', NO, YES),
    ('Jimi Hendrix', 'The Jimi Hendrix Experience', NO, YES),
    ('AC DC', 'AC/DC', YES, YES),
    ('acdc', 'AC/DC', YES, YES),
    ('guns n roses', "Guns N' Roses", YES, YES),
    ('Guns and Roses', "Guns N' Roses", NO, YES),
    ('Beyonce', 'Beyoncé', YES, YES),
    ('kaarija', 'Käärijä', YES, YES),
    ('Käärija', 'Käärijä', YES, YES),
    ('motorhead', 'Motörhead', YES, YES),
    ('Mark Ronson feat. Bruno Mars', 'Mark Ronson', YES, YES),
    ('Mark Ronson ft Bruno Mars', 'Mark Ronson', YES, YES),
    ('Mark Ronson & Bruno Mars', 'Mark Ronson', NO, YES),
    ('Jackson', 'Michael Jackson', NO, NO),
    ('Michael', 'Michael Jackson', NO, NO),
    ('Garfunkel', 'Simon & Garfunkel', NO, YES),
    ('Simon', 'Simon & Garfunkel', NO, NO),
    ('simon and garfunkel', 'Simon & Garfunkel', YES, YES),
    ('Bach', 'Johann Sebastian Bach', NO, YES),
    ('Johann Strauss', 'Johann Strauss II', YES, YES),
    ('Strauss', 'Johann Strauss II', NO, NO),
    ('Beethoven', 'Ludwig van Beethoven', NO, YES),
    ('tsaikovski', 'Pyotr Ilyich Tchaikovsky', NO, YES),
    ('Tchaikovski', 'Pyotr Ilyich Tchaikovsky', NO, YES),
    ('RUN DMC', 'Run-D.M.C.', YES, YES),
    ('U2', 'U2', YES, YES),
    ('U3', 'U2', NO, NO),
    ('Abba', 'ABBA', YES, YES),
    ('Queen', 'ABBA', NO, NO),
    ('Presley Elvis', 'Elvis Presley', NO, YES),
    ('', 'Queen', NO, NO),
    ('the', 'The Who', NO, NO),
    ('Eppu', 'Eppu Normaali', NO, YES),
    ('Vartiainen', 'Jenni Vartiainen', NO, YES),
    ('Black', 'Black Sabbath', NO, NO),
    ('Sabbath', 'Black Sabbath', NO, YES),
    ('50cent', '50 Cent', YES, YES),
]

TITLES = [
    ('satisfaction', "(I Can't Get No) Satisfaction", YES, YES),
    ('i cant get no satisfaction', "(I Can't Get No) Satisfaction", YES, YES),
    ('bohemian rapsody', 'Bohemian Rhapsody', NO, YES),
    ('Another brick in the wall', 'Another Brick in the Wall, Part 2', YES, YES),
    ('another brick', 'Another Brick in the Wall, Part 2', NO, YES),
    ('Smells like teen', 'Smells Like Teen Spirit', NO, YES),
    ('wake me up', 'Wake Me Up Before You Go‐Go', NO, NO),
    ('four seasons', 'The Four Seasons: Spring', NO, YES),
    ('Spring', 'The Four Seasons: Spring', YES, YES),
    ('Moonlight', 'Piano Sonata No. 14 "Moonlight"', NO, YES),
    ('take on me', 'Take On Me', YES, YES),
    ('tke on me', 'Take On Me', NO, YES),
    ('hotel', 'Hotel California', NO, NO),
    ('humble', 'HUMBLE.', YES, YES),
    ('baby one more time', '...Baby One More Time', YES, YES),
    ('One', 'One', YES, YES),
    ('two', 'One', NO, NO),
    ('99 problems', '99 Problems', YES, YES),
    ('Symphony no 5', 'Symphony No. 5', YES, YES),
    ('symphony no 7', 'Symphony No. 5', NO, EITHER),
    ('hey jude', 'Hey Jude', YES, YES),
    ('Imagine', 'Hey Jude', NO, NO),
    ('tahti taivas', 'Anna mulle tähtitaivas', NO, YES),
    ('99 red balloons', '99 Luftballons', NO, EITHER),
]


class Wide(Case):
    """Judged against a list as wide as the indexed one: 900 artists."""

    @classmethod
    def names(cls, folder):
        index = load("build_songs", folder)
        singles = [x.split("|") for x in index.SINGLES.strip().splitlines()]
        classical = [x.split("|") for x in index.CLASSICAL.strip().splitlines()]
        return ({p[2] for p in index.parse_plan()} | {x[1] for x in singles}
                | {x[0] for x in classical}, {x[2] for x in singles + classical})

    def setUp(self):
        super().setUp()
        g, (artists, titles) = self.g, self.names(self.folder)
        self.artists = sorted(artists | {s["artist"] for s in g.SONGS.values()})
        self.titles = sorted(titles | {s["title"] for s in g.SONGS.values()})
        g.ARTISTS = {"".join(g.artist_words(n)): g.artist_words(n) for n in self.artists}
        g.FOLDED = {"".join(g.fold(w) for w in ws): [g.fold(w) for w in ws] for ws in g.ARTISTS.values()}
        g.TITLES = {"".join(g.answer_words(f)) for t in self.titles for f in g.title_forms(t)[:2]}

    def table(self, judge, rows):
        for typed, real, strict, lenient in rows:
            for mode, wanted in ((False, strict), (True, lenient)):
                if wanted is not EITHER:
                    with self.subTest(typed=typed, real=real, lenient=mode):
                        self.assertEqual(judge(typed, real, mode), wanted)

    def test_artists(self):
        self.table(self.g.right_artist, ARTISTS)

    def test_titles(self):
        self.table(self.g.right_title, TITLES)

    def test_every_own_name_is_right(self):
        for lenient in (False, True):
            for n in self.artists:
                self.assertTrue(self.g.right_artist(n, n, lenient), n)
            for t in self.titles:
                self.assertTrue(self.g.right_title(t, t, lenient), t)

    def test_no_other_artist_is_right(self):
        """Only names that look alike are worth comparing: the rest can't match."""
        g = self.g
        key = {n: "".join(g.artist_words(n)) for n in self.artists}
        parts = {n: {r[:2] for r in g.runs(g.artist_words(n))} | {r[-2:] for r in
                 g.runs(g.artist_words(n))} for n in self.artists}
        wrong = [(a, b) for a in self.artists for b in self.artists
                 if key[a] != key[b] and key[a][:2] in parts[b] and g.right_artist(a, b, True)]
        self.assertEqual(wrong, [])


class Typos(Case):
    def test_counting(self):
        t = self.g.typos
        for a, b, n in [("abba", "abba", 0), ("abba", "aba", 1), ("abba", "abbba", 1),
                        ("abba", "abxa", 1), ("abba", "baba", 1), ("kitten", "sitting", 3),
                        ("", "ab", 2)]:
            self.assertEqual(t(a, b, 5), n, (a, b))
        self.assertEqual(t("abcdef", "uvwxyz", 2), 3)      # never more than limit + 1
        self.assertEqual(t("a", "abcdefgh", 2), 3)

    def test_longer_names_may_have_more_typos(self):
        self.assertEqual([self.g.slack(n) for n in (1, 3, 4, 7, 8, 12, 13, 40)],
                         [0, 0, 1, 1, 2, 2, 3, 3])

    def test_numbers_must_be_right(self):
        self.assertIsNone(self.g.distance("summerof69", "summerof68"))
        self.assertEqual(self.g.distance("sumerof69", "summerof69"), 1)

    def test_runs_are_neighbouring_words(self):
        self.assertEqual(set(self.g.runs(["new", "york", "city"])),
                         {"new", "newyork", "newyorkcity", "york", "yorkcity", "city"})


class Featured(Case):
    def others(self, artist, name, credit, genre="pop"):
        return self.g.other_artists({"artist": artist, "genre": genre}, name, credit)

    def test_read_from_musics_label(self):
        for args, wanted in [
                (("Jennifer Lopez", "On the Floor (feat. Pitbull)", "Jennifer Lopez"), ["Pitbull"]),
                (("David Guetta", "Titanium", "David Guetta & Sia"), ["Sia"]),
                (("Earth, Wind & Fire", "September", "Earth, Wind & Fire"), []),
                (("Jay", "X (feat. A, B & C) [Radio Edit]", "Jay"), ["A", "B", "C"]),
                (("Jay", "X [ft. A]", "Jay"), ["A"]),
                (("Billy Idol", "Dancing", "Billy Idol"), []),
                (("Beethoven", "Symphony", "Berliner Philharmoniker", "classical"), [])]:
            with self.subTest(args):
                self.assertEqual(self.others(*args), wanted)

    def test_either_artist_is_right(self):
        song = {"artist": "Jennifer Lopez", "also_artists": ["Pitbull"]}
        for typed, strict, lenient in [("Pitbull", 1, 1), ("jennifer lopez", 1, 1), ("pitbul", 0, 1),
                                       ("Jennifer Lopez feat Pitbull", 1, 1), ("Shakira", 0, 0),
                                       ("Jennifer Lopez & Pitbull", 0, 1)]:
            self.assertEqual([self.g.any_artist(typed, song, m) for m in (False, True)],
                             [bool(strict), bool(lenient)], typed)

    def test_corrected_titles_are_right(self):
        song = {"title": "Zombie", "also_titles": ["In Your Head"]}
        self.assertTrue(self.g.any_title("in your head", song, False))
        self.assertFalse(self.g.any_title("in your hand band", song, False))

    def test_short_names(self):
        """Three letters must be exact, and parts need at least four."""
        g = self.g
        self.assertTrue(g.right_artist("Cher and friends", "Cher", True))
        self.assertFalse(g.right_artist("ahb", "a-ha", True))
        self.assertFalse(g.right_artist("Elt", "Elton John", True))
        self.assertTrue(g.right_artist("Elton", "Elton John", True))

    def test_a_title_inside_a_longer_answer(self):
        self.assertTrue(self.g.right_title("Imagine by John", "Imagine", True))
        self.assertTrue(self.g.right_title("it is Help", "Help!", True))
        self.assertFalse(self.g.right_title("it is One", "One", True))     # too short to be sure

    def test_empty_answers_are_wrong(self):
        for text in ("", "  ", "...", "!?"):
            self.assertFalse(self.g.right_artist(text, "Queen", True))
            self.assertFalse(self.g.right_title(text, "Hello", True))
