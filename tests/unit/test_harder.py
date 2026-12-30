"""Harder towards the end: the last songs land close to a card, not at either end."""
import random

from helpers import Case


def song(year):
    return {"id": "s%d" % year, "year": year}


class ChooseHarder(Case):
    TIMELINE = [1930, 1945, 1958, 1966, 1974, 1981, 1990]  # 7 of 8 tiles: one to go

    def test_your_example_the_last_tile_isnt_free(self):
        options = [song(1800), song(2025), song(1962), song(1700)]
        for seed in range(20):
            chosen = self.g.choose_harder(options, self.TIMELINE, 7 / 8, random.Random(seed))
            self.assertEqual(chosen["year"], 1962, seed)

    def test_early_on_any_song_can_come(self):
        options = [song(1800), song(2025), song(1962)]
        seen = {self.g.choose_harder(options, self.TIMELINE[:2], 1 / 8, random.Random(n))["year"]
                for n in range(60)}
        self.assertEqual(seen, {1800, 2025, 1962})

    def test_the_allowed_distance_shrinks(self):
        options = [song(1950), song(1985)]  # 5 and 4 years from a card
        at_half = {self.g.choose_harder(options, [1945, 1990], 0.5, random.Random(n))["year"]
                   for n in range(40)}
        self.assertEqual(at_half, {1950, 1985})          # both close enough halfway
        far = [song(2010), song(1900)]                   # 20 and 30 years away
        self.assertEqual(self.g.choose_harder(far, [1930, 1990], 1.0, random.Random(1))["year"], 2010)

    def test_with_no_cards_yet(self):
        self.assertIn(self.g.choose_harder([song(1980)], [], 0.9)["year"], (1980,))


class InAGame(Case):
    def test_the_last_songs_are_close_to_a_card(self):
        g = self.g
        game = g.Game.new(self.settings("Aino", "Mikko", goal=5, rising="grow"))
        self.assertEqual(game.d["settings"]["rising"], "grow")
        team = game.d["teams"][game.d["turn"]]
        team["cards"] = [{"year": y, "id": "x%d" % y} for y in (1960, 1972, 1984, 1995)]  # 4 of 5
        years = [c["year"] for c in team["cards"]]
        used_before = len(game.d["picker"]["used"])
        distances = []
        for _ in range(8):
            drawn = game.draw()
            distances.append(g.closeness(drawn["year"], years))
        self.assertLessEqual(max(distances), 10, distances)
        self.assertEqual(len(game.d["picker"]["used"]), used_before + 8)  # each counted once

    def test_off_by_default(self):
        game = self.g.Game.new(self.settings("Aino", "Mikko"))
        self.assertEqual(game.d["settings"]["rising"], "")
