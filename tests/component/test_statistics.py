"""The list of games, what was played, and the tables for Excel."""
import csv
import io
import os

from helpers import Case, ServerCase

LOG = """2026-12-28 18:00:00 NEW GAME | Aino, Mikko | lightning | 3 | your indexed list
2026-12-28 18:00:01 song | Queen - Bohemian Rhapsody | 1975 | rock
2026-12-28 18:02:00 reveal | Queen - Bohemian Rhapsody | winner: | Aino
2026-12-28 18:02:30 song | Gone - From - List | 1984 | pop
2026-12-28 18:03:00 reveal | Gone - From - List | winner: | -
not a line
2026-12-28 18:03:30 song | ABBA - Waterloo | 1974 | pop
2026-12-28 18:04:00 reveal | ABBA - Waterloo | winner: | -
2026-12-28 18:10:00 NEW GAME | Mikko, Lars | classic | 7 | your indexed list
"""


def rows(text):
    assert text.startswith("\ufeff")
    return list(csv.reader(io.StringIO(text[1:]), delimiter=";"))


class Statistics(ServerCase):
    def setUp(self):
        super().setUp()
        self.silent_player()

    def play(self, *teams, songs=3, **changes):
        self.ask("/api/new", self.settings(*teams, **dict({"goal": 20}, **changes)))
        for n in range(songs):
            self.answer()
            if n < songs - 1:
                self.assertEqual(self.phone("/api/next", {})[0], 200)

    def answer(self):
        d = self.g.GAME.d
        if d["turn"] is not None and not self.g.GAME.active["cards"]:
            self.phone("/api/lock", {})
        elif d["turn"] is None:
            self.phone("/api/reveal", {})
        else:
            self.phone("/api/place", {"gap": 0})
            self.phone("/api/lock", {})

    def test_every_answered_song_is_kept_once(self):
        self.play("A", "B", songs=4)
        self.phone("/api/swap", {})                       # not possible any more: no trace
        self.phone("/api/quit", {})
        played = self.read("played.json")
        self.assertEqual([p["player"] for p in played], ["A", "B", "A", "B"])
        self.assertEqual(len({p["id"] for p in played}), 4)
        self.assertEqual(len({p["game"] for p in played}), 1)

    def test_a_song_thrown_out_or_swapped_is_not_counted(self):
        self.play("A", songs=1)
        self.phone("/api/bad", {})
        self.phone("/api/swap", {})
        self.phone("/api/quit", {})
        self.assertFalse(os.path.exists(self.path("played.json")))

    def test_a_failed_next_song_does_not_count_twice(self):
        self.play("A", songs=1)
        can, self.player.can_play = self.player.can_play, lambda i: False
        self.g.GAME.d.pop("queued", None)
        self.g.GAME.d["settings"]["sound"] = True
        self.assertEqual(self.phone("/api/next", {})[0], 400)
        self.player.can_play = can
        self.g.GAME.d["settings"]["sound"] = False
        self.phone("/api/next", {})
        self.assertEqual(len(self.read("played.json")), 1)

    def win(self, *teams, **changes):
        self.play(*teams, songs=1, **changes)
        g = self.g.GAME
        g.d.update(phase="won", places=list(range(len(teams))))
        g.d["began"] -= 25 * 60

    def test_the_list_of_games(self):
        self.win("Aino", "Mikko")
        self.phone("/api/quit", {})
        self.win("Lars", "Aino", game="points", goal=10)
        self.phone("/api/quit", {})
        games = self.ask("/api/statistics")[1]["games"]
        self.assertEqual([g["kind"] for g in games], ["Points, 10 songs", "Lightning, 20 tiles"])
        self.assertEqual([g["minutes"] for g in games], [25, 25])
        self.assertRegex(games[0]["date"] + games[0]["start"], r"^\d{4}-\d\d-\d\d\d\d:\d\d$")
        self.assertEqual([p["name"] for p in games[1]["players"]], ["Aino", "Mikko"])

    def test_chosen_and_played(self):
        self.play("A", songs=12, finnish=0, genres={"rock": 1, "jazz": 1})
        self.phone("/api/quit", {})
        self.ask("/api/new", self.settings("A", kids=True))
        self.g.GAME.d["began"] += 1                                # games are told apart by it
        self.answer()
        self.phone("/api/quit", {})
        mix = self.ask("/api/statistics")[1]["mix"]
        self.assertEqual((mix["songs"], mix["all"]), (12, 13))     # stopped, but played
        self.win("A", finnish=0, genres={"rock": 1, "jazz": 1})
        self.phone("/api/quit", {})
        mix = self.ask("/api/statistics")[1]["mix"]
        self.assertEqual(mix["songs"], 13)
        self.assertEqual(mix["rows"]["region"], [["INT", 13, 13]])
        self.assertEqual({n: c for n, c, _ in mix["rows"]["genre"]}, {"rock": 6.5, "jazz": 6.5})

    def test_a_stopped_game_is_kept_and_marked(self):
        self.play("Aino", "Mikko", songs=3)
        self.phone("/api/quit", {})
        results = self.read("results.json")
        self.assertEqual((len(results), results[0]["stopped"], results[0]["winner"]), (1, True, ""))
        board = self.ask("/api/state")[1]["setup"]["board"]
        self.assertEqual((board["games"], board["stopped"]), (1, 1))
        self.assertEqual({r["name"]: (r["games"], r["stopped"], r["wins"]) for r in board["rows"]},
                         {"Aino": (0, 1, 0), "Mikko": (0, 1, 0)})
        game = self.ask("/api/statistics")[1]["games"][0]
        self.assertEqual((game["kind"], game["stopped"]), ("Lightning, 20 tiles (stopped)", True))

    def test_a_game_without_songs_leaves_nothing(self):
        self.ask("/api/new", self.settings("Aino", "Mikko"))
        self.phone("/api/quit", {})
        self.assertEqual(self.read("results.json") if os.path.exists(self.path("results.json"))
                         else [], [])

    def test_a_finished_game_is_not_marked(self):
        self.win("Aino", "Mikko")
        self.phone("/api/quit", {})
        self.assertNotIn("stopped", self.read("results.json")[0])

    def test_tables_for_excel(self):
        self.win("Ääni", "Lars; Oy")
        self.phone("/api/quit", {})
        games = rows(self.read_text("games.csv"))
        self.assertEqual(games[0][:4], ["date", "start", "minutes", "game"])
        self.assertEqual([r[6] for r in games[1:]], ["Ääni", "Lars; Oy"])
        songs = rows(self.read_text("songs_played.csv"))
        self.assertEqual(len(songs), 2)
        self.assertTrue(all(len(r) == len(songs[0]) for r in songs))
        self.assertEqual(self.ask("/songs_played.csv")[1], self.read_text("songs_played.csv"))
        first = dict(zip(*songs))
        self.assertEqual((first["player"], first["right place"], first["tile went to"], first["named"]),
                         ("Ääni", "yes", "Ääni", "no"))
        self.g.PLAYED[0].update(right=False, named=True, wait=3.5)
        first = dict(zip(*rows(self.ask("/songs_played.csv")[1])))
        self.assertEqual((first["right place"], first["named"], first["seconds to start"]),
                         ("no", "yes", "3,5"))
        self.assertEqual(self.phone("/games.csv")[0], 404)
        self.assertEqual(self.phone("/api/statistics")[0], 404)

    def read_text(self, name):
        with open(self.path(name), encoding="utf-8", newline="") as f:
            return f.read()

    def test_a_table_that_is_open_in_excel(self):
        os.mkdir(self.path("games.csv"))                   # can't be written
        self.win("A")
        self.assertEqual(self.phone("/api/quit", {})[0], 200)
        self.assertIn("could not write | games.csv", self.read("game_log.txt"))


class EarlierGames(Case):
    files = {"results.json": [
        {"time": 0, "game": "lightning", "goal": 3, "winner": "Aino", "players": [
            {"name": n, "tiles": t, "turns": 3, "placed": 2, "named": 1, "stolen": 0}
            for n, t in (("Mikko", 2), ("Aino", 3))]}]}

    def start_program(self, files=None):
        if files is None:
            import time
            self.end = int(time.mktime(time.strptime("2026-12-28 18:30", "%Y-%m-%d %H:%M")))
            self.files["results.json"][0]["time"] = self.end
            os.makedirs(os.path.dirname(self.path("game_log.txt")), exist_ok=True)
            with open(self.path("game_log.txt"), "w", encoding="utf-8") as f:
                f.write(LOG)
        super().start_program(files)

    def test_start_times_and_songs_come_from_the_log(self):
        g = self.g.games_list()[0]
        self.assertEqual((g["start"], g["minutes"], g["songs"]), ("18:00", 30, 3))
        self.assertEqual([p["name"] for p in g["players"]], ["Aino", "Mikko"])
        self.assertEqual([(p["artist"], p["winner"]) for p in self.g.PLAYED],
                         [("Queen", "Aino"), ("Gone", ""), ("ABBA", "")])
        self.g.statistics()
        self.assertEqual(self.read("played.json"), self.g.PLAYED)
        self.g.songs_table()

    def test_a_game_never_begins_after_it_ended(self):
        with open(self.path("game_log.txt"), "a", encoding="utf-8") as f:
            f.write("2026-12-28 21:00:00 NEW GAME | Aino, Mikko | classic | 7 | x\n")
        os.remove(self.path("played.json"))
        self.write("results.json", [{k: v for k, v in r.items() if k not in ("began", "songs")}
                                    for r in self.g.RESULTS])
        self.start_program({})
        self.assertEqual(self.g.games_list()[0]["start"], "18:00")

    def test_only_once(self):
        self.start_program({})
        self.assertEqual(len(self.g.PLAYED), 3)

    def test_old_results_are_still_counted(self):
        row = self.g.leaderboard()["rows"][0]
        self.assertEqual((row["name"], row["wins"], row["knew"]), ("Aino", 1, 0))


class Mix(Case):
    """The preview on the start page, and what is really drawn."""

    def expected(self, **changes):
        return self.g.Picker(self.g.clean_settings(self.settings(**changes))).mix()

    def test_shares_add_up(self):
        for changes in ({}, {"finnish": 0}, {"finnish": 100}, {"kids": True}, {"film": True}):
            for part in self.expected(**changes).values():
                self.assertAlmostEqual(sum(part.values()), 1, delta=0.01)

    def test_the_draw_follows_the_preview(self):
        settings = self.settings(finnish=30)
        mix = self.expected(finnish=30)
        picker, count = self.g.Picker(self.g.clean_settings(settings)), {}
        picker.unheard = lambda pool: pool
        for _ in range(1000):
            picker.state["used"].clear()
            s = picker.pick()
            for what in ("genre", "era", "region"):
                count[s[what]] = count.get(s[what], 0) + 1
        for part in mix.values():
            for name, share in part.items():
                self.assertAlmostEqual(count.get(name, 0) / 1000, share, delta=0.04, msg=name)

    def test_nothing_to_play(self):
        self.g.SONGS.clear()
        self.assertEqual(self.expected(), {"region": {}, "genre": {}, "era": {}})


class Again(ServerCase):
    """Rematch, and the start page as it was last time."""

    def test_rematch(self):
        self.ask("/api/new", self.settings("A", "B", goal=7, turn=30))
        self.assertEqual(self.phone("/api/rematch", {})[0], 400)
        self.g.GAME.d.update(phase="won", places=[0, 1])
        status, answer = self.phone("/api/rematch", {})
        self.assertEqual(status, 200)
        game = answer["game"]
        self.assertEqual((game["phase"], game["settings"]["goal"], game["settings"]["turn"]),
                         ("guess", 7, 30))
        self.assertEqual([len(t["cards"]) for t in game["teams"]], [0, 0])
        self.assertEqual(len(self.read("results.json")), 1)

    def test_settings_are_remembered_over_a_restart(self):
        self.ask("/api/new", self.settings("A", "B", goal=7, turn=30, finnish=60))
        self.start_program({})
        last = self.g.setup_info()["last"]
        self.assertEqual((last["teams"], last["goal"], last["finnish"]), (["A", "B"], 7, 60))

    def test_the_preview_changes_nothing(self):
        rev = self.g.REV
        status, answer = self.ask("/api/mix", self.settings())
        self.assertEqual((status, self.g.REV), (200, rev))
        self.assertIn("rock", answer["mix"]["genre"])
        self.assertEqual(self.phone("/api/mix", self.settings())[0], 403)
        self.assertEqual(self.ask("/api/mix", self.settings(genres={}))[0], 400)

    def test_facts_are_shown_only_with_the_answer(self):
        self.silent_player()
        self.ask("/api/new", self.settings("A", sound=True))
        fact = {"text": "It is true.", "url": "https://x", "source": "Wikipedia"}
        self.g.FACTS[self.g.GAME.d["song"]["id"]] = fact
        self.assertNotIn("It is true", str(self.phone("/api/state")[1]))
        self.assertEqual(self.phone("/api/lock", {})[1]["game"]["fact"], fact)


def game(winner, *names, when=1798470000):
    return {"time": when, "game": "lightning", "goal": 5, "winner": winner, "songs": 8,
            "players": [{"name": n, "turns": 4, "placed": 3, "named": 1, "stolen": 0, "tiles": 3}
                        for n in names]}


class FixingNames(ServerCase):
    """A typo, an alias and test players: the leaderboard can be fixed, and fixed back."""
    files = {"results.json": [game("test1", "test1", "test2"), game("Aino", "Aino", "Mikko"),
                              game("Ainoo", "Mikko", "Ainoo")]}

    def board(self):
        state = self.ask("/api/state")[1]["setup"]["board"]
        return state, {r["name"]: (r["games"], r["wins"]) for r in state["rows"]}

    def names(self, **change):
        return self.ask("/api/names", change)

    def test_test_players_can_be_hidden_and_shown_again(self):
        for name in ("test1", "TEST2"):
            self.assertEqual(self.names(hide=name)[0], 200)
        board, rows = self.board()
        self.assertEqual(set(rows), {"Aino", "Ainoo", "Mikko"})
        self.assertEqual((board["games"], board["hidden"]), (2, ["test1", "test2"]))
        self.assertEqual(len(self.read("results.json")), 3)            # the games stay
        self.names(restore="test1")
        self.assertIn("test1", self.board()[1])

    def test_a_typo_is_merged_and_can_be_undone(self):
        self.names(merge="Ainoo", into="Aino")
        board, rows = self.board()
        self.assertEqual(rows["Aino"], (2, 2))
        self.assertNotIn("Ainoo", rows)
        self.assertEqual(board["merged"], [["Ainoo", "Aino"]])
        self.names(restore="ainoo")
        self.assertEqual(self.board()[1]["Ainoo"], (1, 1))

    def test_two_aliases_in_one_game_count_once(self):
        self.names(merge="Mikko", into="Aino")
        self.assertEqual(self.board()[1]["Aino"], (2, 1))     # not 3 games: two were the same

    def test_merging_goes_along_and_never_round(self):
        self.names(merge="Ainoo", into="Aino")
        self.names(merge="Aino", into="Mikko")
        self.assertEqual(self.board()[1], {"Mikko": (2, 2), "test1": (1, 1), "test2": (1, 0)})
        self.assertEqual(self.names(merge="Mikko", into="Ainoo")[0], 400)
        self.assertEqual(self.names(merge="Aino", into="aino")[0], 400)
        self.assertEqual(self.names(hide="")[0], 400)

    def test_merging_a_hidden_name_counts_it_again(self):
        self.names(hide="Ainoo")
        self.names(merge="Ainoo", into="Aino")
        self.assertEqual(self.board()[1]["Aino"], (2, 2))
        self.assertEqual(self.board()[0]["hidden"], [])

    def test_a_player_can_be_renamed(self):
        self.names(merge="Ainoo", into="Aino")
        self.assertEqual(self.names(rename="Aino", to="  Aino  Koski ")[0], 200)
        rows = self.board()[1]
        self.assertEqual(rows["Aino Koski"], (2, 2))                  # with the merged games
        self.names(rename="Mikko", to="aino koski")                    # an existing name: merged
        self.assertEqual(set(self.board()[1]), {"Aino Koski", "test1", "test2"})
        self.names(restore="Mikko")
        self.names(rename="test1", to="Test1")                         # only the case
        self.assertIn("Test1", self.board()[1])
        self.assertEqual(self.names(rename="Mikko", to=" ")[0], 400)

    def test_a_wrong_merge_is_fixed_by_renaming_back(self):
        """A name went into the wrong player by mistake: the alias becomes the name again."""
        self.names(merge="Ainoo", into="Aino")
        self.names(rename="Aino", to="Ainoo")
        self.assertEqual(self.board()[0]["merged"], [["Aino", "Ainoo"]])
        self.assertEqual(self.board()[1]["Ainoo"], (2, 2))

    def test_only_on_the_mac(self):
        self.assertEqual(self.phone("/api/names", {"hide": "Aino"})[0], 403)
        self.assertIn("Aino", self.board()[1])

    def test_kept_after_a_restart(self):
        self.names(hide="test1")
        self.names(merge="Ainoo", into="Aino")
        self.assertEqual(self.read("players.json"),
                         {"merged": {"Ainoo": "Aino"}, "hidden": ["test1"]})
        self.start_program(files={})
        rows = {r["name"] for r in self.g.leaderboard()["rows"]}
        self.assertEqual(rows, {"Aino", "Mikko", "test2"})


class MovingToData(Case):
    """Before 3.0.0 the players' files were beside songster.py: they move into data/, once."""

    def test_old_files_move_with_a_backup(self):
        import shutil
        for name, text in (("results.json", "[]"), ("players.json", "{}"), ("game_log.txt", "log\n")):
            with open(os.path.join(self.folder, name), "w") as f:
                f.write(text)
        os.makedirs(os.path.join(self.folder, "reports", "2026-12-30 10.00"))
        with open(os.path.join(self.folder, "data", "phone_key.txt"), "w") as f:
            f.write("new")
        with open(os.path.join(self.folder, "phone_key.txt"), "w") as f:
            f.write("old")
        moved = self.g.move_to_data(self.folder, os.path.join(self.folder, "data"))
        self.assertEqual(sorted(moved), ["game_log.txt", "players.json", "reports", "results.json"])
        for name in moved:
            self.assertFalse(os.path.exists(os.path.join(self.folder, name)), name)
            self.assertTrue(os.path.exists(os.path.join(self.folder, "data", name)), name)
        with open(os.path.join(self.folder, "data", "game_log.txt")) as f:
            self.assertEqual(f.read(), "log\n")
        backups = os.listdir(os.path.join(self.folder, "data", "backups"))
        self.assertEqual(len(backups), 1)
        self.assertIn("results.json", os.listdir(os.path.join(self.folder, "data", "backups", backups[0])))
        with open(os.path.join(self.folder, "phone_key.txt")) as f:   # in both: left alone
            self.assertEqual(f.read(), "old")
        self.assertEqual(self.g.move_to_data(self.folder, os.path.join(self.folder, "data")), [])

    def test_an_old_game_is_read_after_the_move(self):
        game_dir = os.path.join(self.folder, "data")
        shutil_move = __import__("shutil").move
        shutil_move(os.path.join(game_dir, "results.json"), self.folder) if os.path.exists(
            os.path.join(game_dir, "results.json")) else None
        with open(os.path.join(self.folder, "results.json"), "w") as f:
            f.write('[{"time": 1, "players": [{"name": "Liisa"}], "winner": "Liisa", "goal": 5}]')
        self.start_program({})
        self.assertEqual(self.g.RESULTS[0]["winner"], "Liisa")
        self.assertFalse(os.path.exists(os.path.join(self.folder, "results.json")))


class TidyMainFolder(Case):
    """Old copies of files that moved into a folder (3.1.0) go to data/backups at the start."""

    def put(self, name, text="x"):
        path = os.path.join(self.folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def test_old_copies_go_and_new_ones_stay(self):
        for name in ("update_songster.py", "songs.json", "VERSION", "notes for me.txt"):
            self.put(name)
        for name in ("tools/update_songster.py", "songs/songs.json", "tools/VERSION"):
            self.put(name, "new")
        os.makedirs(os.path.join(self.folder, "docs"))
        tidied = self.g.tidy_main_folder(self.folder)
        self.assertEqual(sorted(tidied), ["VERSION", "docs", "songs.json", "update_songster.py"])
        left = os.listdir(self.folder)
        for name in ("update_songster.py", "songs.json", "VERSION", "docs"):
            self.assertNotIn(name, left)
        self.assertIn("notes for me.txt", left)                       # not ours: stays
        with open(os.path.join(self.folder, "tools", "VERSION")) as f:
            self.assertEqual(f.read(), "new")
        kept = os.listdir(os.path.join(self.folder, "data", "backups"))[0]
        self.assertIn("update_songster.py", os.listdir(os.path.join(self.folder, "data", "backups", kept)))

    def test_without_the_new_folder_nothing_moves(self):
        self.put("update_songster.py")
        self.assertEqual(self.g.tidy_main_folder(self.folder), [])
        self.assertTrue(os.path.exists(os.path.join(self.folder, "update_songster.py")))

    def test_old_backups_wait_until_the_update_has_been_told(self):
        self.put("backups/update-1/songster.py")
        self.put("data/update_result.json", "{}")
        self.assertNotIn("backups", self.g.tidy_main_folder(self.folder))
        os.remove(os.path.join(self.folder, "data", "update_result.json"))
        self.assertIn("backups", self.g.tidy_main_folder(self.folder))
        self.assertTrue(os.path.exists(os.path.join(self.folder, "data", "backups", "update-1", "songster.py")))
        self.assertFalse(os.path.exists(os.path.join(self.folder, "backups")))

    def test_a_developers_copy_is_left_to_git(self):
        self.put("update_songster.py")
        self.put("tools/update_songster.py")
        os.makedirs(os.path.join(self.folder, ".git"))
        self.assertEqual(self.g.tidy_main_folder(self.folder), [])
