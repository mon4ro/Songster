"""Settings from the start page are checked, and small helpers of the rules."""
from helpers import Case


class Settings(Case):
    def clean(self, *teams, **changes):
        return self.g.clean_settings(self.settings(*teams, **changes))

    def test_good_settings_pass_unchanged(self):
        given = self.settings(naming="strict", turn=30, steal=0, screens=1, start="middle",
                              level="hard", history="players", kids=False,
                              tokens=2, earn="names", partial="half", everyone=True, film=False, known=True)
        self.assertEqual({k: v for k, v in self.g.clean_settings(given).items()}, given)

    def test_names(self):
        self.assertEqual(self.clean(" Aino ", "", "  ", "Mikko")["teams"], ["Aino", "Mikko"])
        self.assertEqual(self.clean("x" * 40)["teams"], ["x" * 18])
        self.assertEqual(len(self.clean(*"abcdefghijkl")["teams"]), 8)
        self.refuses("at least one", self.g.clean_settings, dict(self.settings(), teams=[" "]))
        self.refuses("same name", self.clean, "Aino", "Aino")

    def test_names_that_differ_only_in_capitals_are_the_same(self):
        """The leaderboard and the heard songs would mix them up."""
        self.refuses("same name", self.clean, "Aino", "aino")

    def test_unknown_choices_get_the_default(self):
        s = self.clean(naming="x", turn=7, steal=99, level="x", start=None, screens="1",
                       history="x", game="x")
        self.assertEqual([s[k] for k in ("naming", "turn", "steal", "level", "start", "screens",
                                         "history", "game")],
                         ["lenient", 90, 15, "normal", "beginning", 1, "never", "classic"])  # 2027-01-01
        s = self.g.clean_settings({k: v for k, v in self.settings().items()
                                   if k not in ("order", "equal")})
        self.assertEqual([s["order"], s["equal"], s["everyone"]], ["start", True, False])

    def test_every_time_limit_on_the_page_is_known(self):
        for turn in (0, 15, 30, 45, 60, 90, 120, 180):
            self.assertEqual(self.clean(turn=turn)["turn"], turn)
        for steal in (0, 10, 15, 20, 30):
            self.assertEqual(self.clean(steal=steal)["steal"], steal)
        self.assertEqual(self.clean(finnish=100)["finnish"], 100)

    def test_tokens_at_the_start(self):
        for n in (0, 1, 2):
            self.assertEqual(self.clean(tokens=n)["tokens"], n)
        for n in (0, 1):
            self.assertEqual(self.clean(cards=n)["cards"], n)

    def test_without_a_choice_the_classic_start(self):
        for odd in (99, None, "x"):
            s = self.clean(tokens=odd, cards=odd, earn=odd)
            self.assertEqual((s["tokens"], s["cards"], s["earn"]), (2, 1, "names"))
            self.assertEqual(self.clean(partial=odd)["partial"], "")

    def test_the_childrens_game_is_always_short(self):
        for goal, wanted in ((3, 3), (5, 5), (10, 5), (15, 5), (2, 3)):
            s = self.clean(kids=True, goal=goal, game="classic", finnish=0, genres={}, eras={})
            self.assertEqual((s["game"], s["goal"], s["finnish"]), ("lightning", wanted, 100))
            self.assertEqual([g for g, w in s["genres"].items() if w], ["lastenlaulut"])
        self.assertFalse(self.clean(kids="yes")["kids"])

    def test_numbers_stay_in_range(self):
        s = self.clean(goal=99, finnish=-5, genres={"rock": 500, "polka": 5})
        self.assertEqual((s["goal"], s["finnish"], s["genres"]["rock"]), (20, 0, 100))
        self.assertNotIn("polka", s["genres"])
        self.assertEqual(self.clean(goal=0)["goal"], 2)

    def test_something_must_be_left_to_play(self):
        self.refuses("at least one genre", self.clean, genres={})
        self.refuses("at least one genre", self.clean, eras={})


class Places(Case):
    def test_fits(self):
        cards = [{"year": 1980}, {"year": 1990}]
        fits = lambda year: [self.g.fits(cards, gap, year) for gap in (0, 1, 2)]
        self.assertEqual(fits(1970), [True, False, False])
        self.assertEqual(fits(1985), [False, True, False])
        self.assertEqual(fits(1999), [False, False, True])
        self.assertEqual(fits(1980), [True, True, False])   # the same year: either side
        self.assertTrue(self.g.fits([], 0, 1800))

    def test_cards_stay_in_order(self):
        team = self.g.blank_team("A")
        for y in (1990, 1970, 1980):
            self.g.add_card(team, {"year": y})
        self.assertEqual([c["year"] for c in team["cards"]], [1970, 1980, 1990])


class QrCode(Case):
    def test_it_can_be_read_back(self):
        """Reads the drawing like a phone does, so a wrong square would show."""
        for text in ("http://192.168.1.5:8766/p?k=abc234", "x", "y" * 53):
            self.assertEqual(self.decode(self.g.qr_svg(text)), text)

    def test_the_same_as_from_another_qr_program(self):
        """These drawings were compared square by square with the ones from the qrcode package."""
        import hashlib
        for text, wanted in (('http://192.168.1.5:8766/p?k=abc234', '5247d412edab5908'),
                             ("x", 'c9a0dbb97f6f3a7e'), ("y" * 53, '5d3479ddd9db24e9')):
            found = hashlib.sha256(self.g.qr_svg(text).encode()).hexdigest()[:16]
            self.assertEqual(found, wanted, text)

    def test_too_long(self):
        self.assertEqual(self.g.qr_svg("x" * 54), "")

    def decode(self, svg):
        import re
        n, dark = 29, {(int(r) - 4, int(c) - 4) for c, r in re.findall(r"M(\d+) (\d+)h1", svg)}
        fixed = set()
        for r in range(n):
            for c in range(n):
                corner = (r < 9 and c < 9) or (r < 9 and c >= n - 8) or (r >= n - 8 and c < 9)
                if corner or r == 6 or c == 6 or (20 <= r < 25 and 20 <= c < 25):
                    fixed.add((r, c))
        for r, c in ((3, 3), (3, n - 4), (n - 4, 3), (22, 22)):   # the eyes
            self.assertIn((r, c), dark)
        bits, up, right = "", True, n - 1
        while right > 0:
            if right == 6:
                right -= 1
            for r in (range(n - 1, -1, -1) if up else range(n)):
                for c in (right, right - 1):
                    if (r, c) not in fixed:
                        bits += str(int(((r, c) in dark) != ((r + c) % 2 == 0)))
            up, right = not up, right - 2
        self.assertEqual(bits[:4], "0100")
        size = int(bits[4:12], 2)
        code = [int(bits[i:i + 8], 2) for i in range(0, 70 * 8, 8)]
        self.assertEqual(self.remainder(code), [0] * 15, "error correction")
        return bytes(int(bits[12 + 8 * i:20 + 8 * i], 2) for i in range(size)).decode()

    def remainder(self, code):
        """A right code word gives 0 at each power of 2 in the field QR codes use."""
        def times(a, b):
            out = 0
            while b:
                if b & 1:
                    out ^= a
                a, b = (a << 1) ^ (285 if a > 127 else 0), b >> 1
            return out
        found, power = [], 1
        for _ in range(15):
            value = 0
            for c in code:
                value = times(value, power) ^ c
            found.append(value)
            power = times(power, 2)
        return found
