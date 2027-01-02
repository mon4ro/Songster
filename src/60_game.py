# ---------- the game ----------

class Oops(Exception):
    pass


def clean_settings(raw):
    def number(v, low, high):
        return max(low, min(high, int(v)))
    names = [str(n).strip()[:18] for n in raw["teams"] if str(n).strip()][:8]
    if not names:
        raise Oops("Add at least one player or team.")
    if len({n.casefold() for n in names}) < len(names):
        raise Oops("Two teams have the same name.")
    def choice(key, allowed, default):
        return raw.get(key) if raw.get(key) in allowed else default
    solo = raw.get("game") == "solo"  # a score run: points mode for one player, with speed
    trial = raw.get("game") == "trial"  # a time trial: N tiles for one player, against the clock
    if (solo or trial) and len(names) != 1:
        raise Oops("A %s is for one player: leave just one name."
                   % ("score run" if solo else "time trial"))
    s = {"teams": names, "goal": number(raw["goal"], 2, 20),
         "history": choice("history", ("players", "all"), "never"),
         "game": choice("game", ("lightning", "points"), "classic"),
         "order": choice("order", ("random", "listed"), "start"),  # start: a random first player
         "equal": raw.get("equal") is not False,      # every round is played to its end
         "everyone": raw.get("everyone") is True,     # others may name the song too
         "naming": choice("naming", ("strict", "aloud"), "lenient"),
         "turn": choice("turn", (0, 15, 30, 45, 60, 90, 120, 180), 90),   # seconds, 0 = full song
         "steal": choice("steal", (0, 10, 15, 20, 30), 15),          # seconds, 0 = no limit
         "tokens": choice("tokens", (0, 1), 2), "cards": choice("cards", (0,), 1),  # at the start
         "earn": choice("earn", ("all",), "names"),  # names: also when the place was wrong
         "partial": choice("partial", ("half",), ""),  # half: a half token for one of the names
         "finnish": number(raw["finnish"], 0, 100), "sound": bool(raw["sound"]),
         "level": raw["level"] if raw["level"] in ("easy", "normal", "hard") else "normal",
         "rising": choice("rising", ("grow",), ""),  # grow: the songs get harder to place
         "phones": choice("phones", ("passed",), "own"),  # own: each phone plays for one player
         "start": "middle" if raw.get("start") == "middle" else "beginning",
         "screens": 2 if raw.get("screens") == 2 else 1,  # 1: this computer's screen only
         "genres": {g: number(raw["genres"].get(g, 0), 0, 100) for g in GENRES},
         "eras": {e[0]: number(raw["eras"].get(e[0], 0), 0, 100) for e in ERAS}}
    if solo:
        s.update(game="points", solo=True)
    if trial:  # one tile to start with, no tokens or steals: only the places and the time
        s.update(game="lightning", trial=True, tokens=0, cards=1, steal=0, everyone=False)
    s["known"] = raw.get("known") is True  # see WELL_KNOWN
    s["kids"] = raw.get("kids") is True
    s["film"] = raw.get("film") is True and not s["kids"]
    if s["film"]:
        s.update(finnish=0, level="normal", genres=dict.fromkeys(GENRES, 0) | {FILM: 10},
                 eras={e[0]: 10 for e in ERAS})
    if s["game"] == "points" and s["naming"] == "aloud":
        s["naming"] = "lenient"  # everyone answers at the same time
    if s["kids"]:  # always a short game, with nothing but children's songs
        s.update(game="lightning", goal=3 if s["goal"] <= 3 else 5, finnish=100, level="normal",
                 genres=dict.fromkeys(GENRES, 0) | {KIDS: 10},
                 eras={e[0]: e[3] for e in ERAS})
    if not any(s["genres"].values()) or not any(s["eras"].values()):
        raise Oops("Leave at least one genre and one era above zero.")
    return s


def closeness(year, years):
    """Years between a song and the nearest card: small is hard to place."""
    return min(abs(year - y) for y in years) if years else 1000


def choose_harder(options, years, progress, rng=None):
    """The song for "Harder towards the end". Up to a third of the way any song; then the
    allowed distance to the nearest card shrinks from 30 years to 3 at the goal. If none is
    that close, the closest one."""
    rng = rng or RNG
    if not years or progress < 1 / 3:
        return rng.choice(options)
    allowed = 30 - (progress - 1 / 3) * 1.5 * 27
    close = [s for s in options if closeness(s["year"], years) <= allowed]
    return rng.choice(close) if close else min(options, key=lambda s: closeness(s["year"], years))


def card(song):
    """What a game keeps of a song."""
    return {k: copy.copy(song[k]) for k in
            ("id", "artist", "title", "year", "genre", "also_artists", "also_titles", "track",
             "anime")
            if k in song}


def fits(cards, gap, year):
    return ((gap == 0 or cards[gap - 1]["year"] <= year)
            and (gap == len(cards) or year <= cards[gap]["year"]))


def add_card(team, song):
    team["cards"].append(song)
    team["cards"].sort(key=lambda c: c["year"])


def blank_team(name, tokens=0):
    return {"name": name, "cards": [], "missed": [], "tokens": tokens, "half": 0, "points": 0,
            "stats": {"turns": 0, "placed": 0, "named": 0, "stolen": 0, "knew": 0}}


def open_game(data):
    """A saved game, or a copy to try a move on."""
    return (PointsGame if data["settings"].get("game") == "points" else Game)(data)


class Game:
    """One turn: guess (the team at turn), steal (the others), revealed."""
    SECRET = {"picker", "before", "before_rest", "before_places", "deadline", "queued", "mix",
              "phones_tied"}
    UNDO = ("places", "lap", "tied", "songs")  # besides the teams, for a song that was no good

    def __init__(self, data):
        self.d = data
        if "places" not in data:  # teams that have finished, the winner first
            data["places"] = [data["result"]["winner"]] if data.get("phase") == "won" else []
        if "lap" not in data:     # saved by an older version
            n = len(data["teams"])
            data.update(lap=[], tied=[], songs=0, first=(data["turn"] + 1) % n)

    @staticmethod
    def new(raw):
        settings = clean_settings(raw)
        names = list(settings["teams"])
        if settings["order"] == "random":
            RNG.shuffle(names)
        first = RNG.randrange(len(names)) if settings["order"] == "start" else 0
        game = open_game({
            "settings": settings, "picker": {"credits": {}, "used": []}, "places": [], "tied": [],
            "began": int(time.time()), "songs": 0, "mix": Picker(settings).mix(),
            "teams": [blank_team(n, settings["tokens"]) for n in names],
            "first": first, "turn": first, "lap": []})
        log("NEW GAME", ", ".join(names), settings["game"], settings["goal"], SOURCE)
        game.begin()
        return game

    def begin(self):
        self.d["lap"] = self.round_order()[1:]
        for team in self.d["teams"] * self.d["settings"]["cards"]:
            add_card(team, self.use(self.draw()))
        self.next_song()

    @property
    def active(self):
        return self.d["teams"][self.d["turn"]]

    @property
    def remaining(self):
        return [i for i in range(len(self.d["teams"])) if i not in self.d["places"]]

    def round_order(self):
        """Those still playing, from the player who started the game."""
        n = len(self.d["teams"])
        return sorted(self.remaining, key=lambda i: (i - self.d["first"]) % n)

    def can_go_on(self):
        return self.d["phase"] == "won" and len(self.remaining) > 1

    def draw(self):
        """Choose a song. It counts as used only when it is played, see use()."""
        if self.d["settings"].get("rising") == "grow":
            song = self.harder()
        else:
            song = Picker(self.d["settings"], self.d["picker"]).pick()
        if not song:
            raise Oops("No songs left for these settings. Add songs or loosen the settings.")
        return card(song)

    HOW_MANY = 12  # songs to choose from, each drawn from the mix as usual

    def harder(self):
        """Harder towards the end: of a few songs from the usual mix, one whose year is close
        to a card on the timeline of whoever's turn it is. Early on any of them can come;
        near the goal only one within a few years of a card, so that the last songs aren't
        free, like 1800 or 2025 beside a timeline from 1930 to 1990."""
        trial = copy.deepcopy(self.d["picker"])
        picker, options = Picker(self.d["settings"], trial), []
        for _ in range(self.HOW_MANY):
            song = picker.pick()
            if not song:
                break
            options.append(song)
        if not options:
            return None
        years = [c["year"] for c in self.turn_team().get("cards", [])]
        song = choose_harder(options, years, self.progress())
        self.d["picker"]["used"].append(song["id"])
        self.d["picker"]["credits"] = trial["credits"]  # the mix stays as it was meant to
        return song

    def turn_team(self):
        try:
            return self.active or {}
        except (TypeError, IndexError, KeyError):  # before the first turn
            return {}

    def progress(self):
        """How far the player whose turn it is has come: 0 at the start, 1 at the goal."""
        team = self.turn_team()
        return min(1.0, len(team.get("cards", [])) / max(1, self.d["settings"]["goal"]))

    def use(self, song):
        HISTORY[song["id"]] = time.time()  # from now on it counts as used, whatever happens
        write_json(HISTORY_FILE, HISTORY)
        HEARD[song["id"]] = sorted(set(HEARD.get(song["id"], []))
                                   | {t["name"].casefold() for t in self.d["teams"]})
        write_json(HEARD_FILE, HEARD)
        log("song", song["id"], song["year"], song["genre"])
        return song

    def freeze(self, r):
        """A break: the clock and the music stop until someone continues."""
        if self.d.get("paused"):
            return
        end = self.d["deadline"]
        self.d["paused"] = {"left": end and max(3, end - time.time()),
                            "music": PLAYER.state in ("playing", "searching")}
        self.d["deadline"] = None
        PLAYER.order("pause")

    def unfreeze(self, r):
        was, self.d["paused"] = self.d.get("paused"), None
        if not was:
            return
        if was["left"]:
            self.d["deadline"] = time.time() + was["left"]
        elif (self.d["phase"] == "guess" and self.d["settings"]["sound"]
                and PLAYER.loaded == self.d["song"]["id"]):
            self.start_clock(self.d.get("seconds") or 180)  # it was found during the break
        if was["music"]:
            PLAYER.order("resume")

    def next_song(self):
        self.d["round"] = self.d.get("round", 0) + 1
        song = self.d.pop("queued", None) or self.draw()  # queued: found during the last answer
        self.d.update(song=self.use(song), phase="guess", guesses={}, others=[], steals=[], stolen_by=[],
                      passed=[], result=None,
                      gap=None if self.active["cards"] else 0, naming=None,
                      bonus=False, before=None, deadline=None, paused=None)
        if not self.d["settings"]["sound"]:  # with sound, the clock starts with the song
            self.start_clock(60)

    def start_clock(self, song_seconds):
        seconds = self.d["settings"]["turn"] or song_seconds
        self.d["deadline"] = time.time() + seconds * SPEED
        self.d["clock"] = seconds * SPEED  # how long the turn is, to know how quick an answer was

    def need(self, *phases):
        if self.d.get("paused"):
            raise Oops("The game is paused.")
        if self.d["phase"] not in phases:
            raise Oops("That isn't possible right now.")

    # What the players can do:

    def place(self, r):
        gap, who = int(r["gap"]), r.get("team")
        if not 0 <= gap <= len(self.active["cards"]):
            raise Oops("No such place.")
        if who is None:
            self.need("guess")
            self.d["gap"] = gap
            return
        self.need("steal")
        who = int(who)
        if who not in self.thieves():
            raise Oops("This team can't steal now.")
        others = [s for s in self.d["steals"] if s["team"] != who]
        if gap == self.d["gap"] or gap in [s["gap"] for s in others]:
            raise Oops("That place is taken. Pick another.")
        self.d["steals"] = others + [{"team": who, "gap": gap}]
        self.d["passed"] = [i for i in self.d["passed"] if i != who]
        self.all_answered()

    def thieves(self):
        """Others who still play and have a token, if there is a tile to steal around."""
        if not self.active["cards"]:
            return []
        return [i for i in self.d["tied"] or self.remaining
                if i != self.d["turn"] and self.d["teams"][i]["tokens"] > 0]

    def all_answered(self):
        done = {s["team"] for s in self.d["steals"]} | set(self.d["passed"])
        free = len(self.active["cards"]) + 1 - len({s["gap"] for s in self.d["steals"]})
        if self.d["gap"] is not None:
            free -= 1
        if set(self.thieves()) <= done or not free:
            self.reveal({})

    def unsteal(self, r):
        self.need("steal")
        self.d["steals"] = [s for s in self.d["steals"] if s["team"] != int(r["team"])]

    def no_steal(self, r):
        self.need("steal")
        who = int(r["team"])
        self.unsteal(r)
        self.d["passed"] = sorted(set(self.d["passed"]) | {who})
        self.all_answered()

    def name(self, r):
        """Keep what a team has typed; it is checked at the reveal. Empty fields never replace
        an answer: another screen's untouched fields once wiped the player's typed names."""
        typed = {k: str(r.get(k) or "").strip()[:80] for k in ("artist", "title")}
        who = r.get("team")
        empty = not (typed["artist"] or typed["title"])
        if who is None or int(who) == self.d["turn"]:
            self.need("guess")
            if not (empty and self.d.get("naming")):
                self.d["naming"] = typed
            return
        self.need("guess", "steal")
        if not self.d["settings"].get("everyone") or not 0 <= int(who) < len(self.d["teams"]):
            raise Oops("Only the player whose turn it is can name this song.")
        if not (empty and self.d["guesses"].get(str(int(who)))):
            self.d["guesses"][str(int(who))] = typed

    def lock(self, r, time_up=False):
        """The team at turn is done. Nothing can be changed after this."""
        self.need("guess")
        if "artist" in r:
            self.name(r)
        if self.d["gap"] is None and not time_up:
            raise Oops("Choose a place first.")
        if self.d["settings"].get("trial"):  # seconds of play, without pauses or the search
            used = (self.d.get("clock", 0) - (self.d["deadline"] - time.time())
                    if self.d.get("deadline") else self.d.get("clock", 0))
            trial = self.d.setdefault("trial", {"seconds": 0.0, "wrong": 0})
            trial["seconds"] += max(0, used) / SPEED
        self.d["phase"], self.d["deadline"] = "steal", None
        if self.d["settings"]["steal"]:
            self.d["deadline"] = time.time() + self.d["settings"]["steal"] * SPEED
        self.all_answered()

    def checked(self, typed):
        """The typed artist and title, marked right or wrong. None if nothing was typed."""
        song, settings = self.d["song"], self.d["settings"]
        if (settings["naming"] == "aloud" or not settings["sound"]
                or not typed or not (typed["artist"] or typed["title"])):
            return None
        lenient = settings["naming"] == "lenient"
        return dict(typed, artist_ok=any_artist(typed["artist"], song, lenient),
                    title_ok=any_title(typed["title"], song, lenient))

    def check_others(self):
        """Those who weren't at turn: half a token for both the artist and the song."""
        self.d["others"] = []
        for i, typed in sorted(self.d.get("guesses", {}).items()):
            found = self.checked(typed)
            if found:
                self.d["others"].append(dict(found, team=int(i)))
                if found["artist_ok"] and found["title_ok"]:
                    team = self.d["teams"][int(i)]
                    team["stats"]["knew"] = team["stats"].get("knew", 0) + 1
                    self.give_half(team)

    @staticmethod
    def give_half(team):
        if team["tokens"] < MAX_TOKENS:
            team["half"] = team.get("half", 0) + 1
            if team["half"] == 2:
                team["tokens"], team["half"] = team["tokens"] + 1, 0

    def reveal(self, r):
        self.need("steal")
        self.d["naming"] = self.checked(self.d["naming"])
        self.remember()
        self.judge_turn()

    def award(self, r):
        """The players agree that the place was close enough (a release year can be argued
        about): the turn is judged again from how it stood before the reveal, as if the place
        were right, so steals, tokens, a finish and the records come out as they would have.
        Pressed again, it is judged as it really was. Only the main screen may (fair play)."""
        self.need("revealed", "won")
        d = self.d
        if d["result"].get("bought"):
            raise Oops("This tile was bought.")
        awarded = not d["result"].get("awarded")
        if awarded and d["result"]["right"]:
            raise Oops("The place was right already.")
        if d["settings"].get("trial") and d["result"]["winner"] is None:
            d["trial"]["wrong"] -= 1  # settle() counts it again if it stays wrong
        d["teams"] = copy.deepcopy(d["before"])
        d.update(copy.deepcopy(d.get("before_rest") or {"places": []}))
        self.judge_turn(counted_right=awarded)
        d["result"]["awarded"] = awarded
        log("award", d["song"]["id"], "place counted as right" if awarded else "back as it was")

    def judge_turn(self, counted_right=False):
        d, song, cards, winner = self.d, self.d["song"], list(self.active["cards"]), None
        for s in d["steals"]:
            d["teams"][s["team"]]["tokens"] -= 1
        if counted_right or d["gap"] is not None and fits(cards, d["gap"], song["year"]):
            winner = d["turn"]
        else:
            winner = next((s["team"] for s in d["steals"] if fits(cards, s["gap"], song["year"])),
                          None)
        if winner is not None:
            d["teams"][winner]["stats"]["placed" if winner == d["turn"] else "stolen"] += 1
        d["stolen_by"] = [{"team": s["team"], "right": fits(cards, s["gap"], song["year"])}
                          for s in d["steals"]]  # for the records: who tried, and how it went
        self.settle(winner)

    def remember(self):
        """So that a bad song can be undone."""
        self.d["before"] = copy.deepcopy(self.d["teams"])
        self.d["before_rest"] = {k: copy.deepcopy(self.d[k]) for k in self.UNDO}

    def buy(self, r):
        """The classic trade: 3 tokens for a tile, without guessing. It uses the turn."""
        self.need("guess")
        if self.active["tokens"] < 3:
            raise Oops("A tile costs 3 tokens.")
        self.remember()
        self.active["tokens"] -= 3
        cards, year = self.active["cards"], self.d["song"]["year"]
        self.d.update(naming=None, gap=next(i for i in range(len(cards) + 1)
                                            if fits(cards, i, year)))
        self.settle(self.d["turn"], bought=True)

    TRIAL_WRONG = 20  # seconds that a wrong place costs in a time trial

    def trial_time(self):
        trial = self.d.get("trial") or {"seconds": 0.0, "wrong": 0}
        return trial["seconds"] + self.TRIAL_WRONG * trial["wrong"]

    def settle(self, winner, bought=False):
        """Show the answer: this team, if any, gets the tile."""
        d, song = self.d, self.d["song"]
        if d["settings"].get("trial") and winner is None:
            d.setdefault("trial", {"seconds": 0.0, "wrong": 0})["wrong"] += 1
        d["songs"] = d.get("songs", 0) + 1
        self.check_others()
        if winner is not None:
            add_card(d["teams"][winner], song)
        self.active["stats"]["turns"] += 1
        if winner != d["turn"]:
            self.active.setdefault("missed", []).append(
                dict({k: song[k] for k in ("artist", "title", "year")},
                     stolen=None if winner is None else d["teams"][winner]["name"]))
        d["result"] = {"winner": winner, "right": winner == d["turn"], "bought": bought}
        # True: a token; "half": only one of the names was right, if the settings give for that
        known = [d["naming"][k] for k in ("artist_ok", "title_ok")] if d["naming"] else [False]
        d["bonus"] = self.may_earn() and (
            all(known) or ("half" if any(known) and d["settings"].get("partial") else False))
        d["phase"], d["deadline"] = "revealed", None
        before = len(d["places"])
        d["no_turn"] = []  # left out of this round: they can't reach the goal any more
        if d["settings"].get("equal"):
            self.drop_hopeless()
            if not d["lap"]:
                self.judge()
        elif winner is not None and len(d["teams"][winner]["cards"]) >= d["settings"]["goal"]:
            self.finish(winner)
        d["finished"] = d["places"][before:]  # by this song
        if d["places"] and len(self.remaining) == 1:  # nobody left to play against
            d["places"] += self.remaining
            d["tied"] = []
        if d["places"] and (not before or not self.remaining):
            d["phase"] = "won"
        log("reveal", song["id"], "winner:", "-" if winner is None else d["teams"][winner]["name"],
            *self.story())

    def story(self):
        """For the log: the name check, the steals and the tokens after this song."""
        d, names = self.d, [t["name"] for t in self.d["teams"]]
        n = d.get("naming")
        named = ("named: not typed" if not n else "named: artist %s, song %s" % (
            "right" if n["artist_ok"] else "wrong", "right" if n["title_ok"] else "wrong"))
        steals = ", ".join("%s %s" % (names[s["team"]], "right" if s["right"] else "wrong")
                           for s in d.get("stolen_by") or [])
        return [named + ("; token" if d.get("bonus") else ""),
                "steals: " + (steals or "none"),
                "tokens: " + " ".join("%s %s" % (t["name"], t["tokens"]) for t in d["teams"])]

    def finish(self, who):
        self.d["places"].append(who)
        self.d["lap"] = [i for i in self.d["lap"] if i != who]

    def drop_hopeless(self):
        """Once somebody has enough tiles, the rest of the round is played only by those
        who can still get there: a tile on their own turn, and a steal on each turn before."""
        d, goal = self.d, self.d["settings"]["goal"]
        if not any(len(d["teams"][i]["cards"]) >= goal for i in self.remaining):
            return
        keep = []
        for i in d["lap"]:
            if len(d["teams"][i]["cards"]) + len(keep) + 1 >= goal:
                keep.append(i)
            else:
                d["no_turn"].append(i)
                log("no turn", d["teams"][i]["name"], "can't reach %d tiles" % goal)
        d["lap"] = keep

    def judge(self):
        """Everyone has had the same number of turns. Has somebody finished?

        The most tiles win. If several have as many, only they play another round.
        """
        d = self.d
        d["tied"] = []
        while self.remaining:
            tiles = {i: len(d["teams"][i]["cards"]) for i in self.remaining}
            most = max(tiles.values())
            best = [i for i in self.remaining if tiles[i] == most]
            if most < d["settings"]["goal"]:
                break
            if len(best) > 1:
                d["tied"] = best
                break
            self.finish(best[0])

    def may_earn(self):
        """A token takes the artist and the song and, unless set otherwise, the place too."""
        result = self.d["result"]
        return not result["bought"] and (
            result["right"] or self.d["settings"].get("earn") == "names")

    def bonus(self, r):
        """The players overrule the answer check."""
        self.need("revealed", "won")
        if not self.may_earn():
            raise Oops("A token needs the right place too.")
        if r.get("half") and not self.d["settings"].get("partial"):
            raise Oops("Half tokens aren't in use in this game.")
        pressed = "half" if r.get("half") else True
        self.d["bonus"] = False if self.d["bonus"] == pressed else pressed

    def pay_bonus(self):
        if self.d["bonus"] == "half":
            self.give_half(self.active)
            self.d["bonus"] = False
        if self.d["bonus"]:
            self.active["tokens"] = min(MAX_TOKENS, self.active["tokens"] + 1)
            self.active["stats"]["named"] += 1
            self.d["bonus"] = False

    def next(self, r):
        self.need("revealed")
        self.pay_bonus()
        if not self.d["lap"]:  # a new round
            self.d["lap"] = [i for i in self.round_order()
                             if not self.d["tied"] or i in self.d["tied"]]
        self.d["turn"] = self.d["lap"].pop(0)
        self.next_song()

    def go_on(self, r):
        """There is a winner; the others play on for the next places."""
        self.need("won")
        if not self.can_go_on():
            raise Oops("There is nobody left to play on.")
        self.d["phase"] = "revealed"
        self.next(r)

    def skip(self, r):
        self.need("guess")
        if self.active["tokens"] < 1:
            raise Oops("Skipping costs a token, and there are none left.")
        self.next_song()
        self.active["tokens"] -= 1

    def swap(self, r):
        """Free replacement, for songs that don't play."""
        self.need("guess")
        self.next_song()

    def bad(self, r):
        """Throw the song out for good, undo this round and draw another."""
        self.need("revealed", "won")
        BAD[self.d["song"]["id"]] = str(r.get("reason") or "reported")[:40]
        write_json(BAD_FILE, BAD)
        self.d["teams"] = self.d["before"]
        self.d.update(self.d.get("before_rest") or {"places": []})
        self.next_song()

    ACTIONS = {"freeze", "unfreeze", "place", "name", "lock", "unsteal", "no_steal", "reveal",
               "bonus", "award", "next", "skip", "swap", "bad", "buy", "go_on"}
    NEW_SONG = {"new", "rematch", "next", "skip", "swap", "bad", "go_on"}  # these start a song

    def result(self):
        """This game for the leaderboard."""
        final = open_game(copy.deepcopy(self.d))
        final.pay_bonus()
        d, s = final.d, final.d["settings"]
        places = final.standings()
        return {"began": int(d.get("began") or 0), "time": int(time.time()), "game": s["game"],
                "goal": s["goal"], "kids": s.get("kids", False), "film": s.get("film", False),
                "solo": s.get("solo", False), "trial": s.get("trial", False),
                **({"seconds": round(final.trial_time(), 1)} if s.get("trial") else {}),
                "songs": d.get("songs", 0), "mix": d.get("mix"),
                "winner": " & ".join(d["teams"][i]["name"] for i, n in places.items() if n == 1),
                "players": [dict(t["stats"], name=t["name"], tiles=len(t["cards"]),
                                 points=t.get("points", 0), place=places.get(i))
                            for i, t in enumerate(d["teams"])]}

    def standings(self):
        """{team: place} of those who have one."""
        return {i: n for n, i in enumerate(self.d["places"], 1)}

    def on_stage(self):
        """Whose turn it is, for the cover on a single screen."""
        name = self.active["name"]
        return name + ("' turn" if name.endswith("s") else "'s turn")

    def view(self):
        d = {k: v for k, v in self.d.items() if k not in self.SECRET}
        names = [t["name"] for t in self.d["teams"]]
        d["with_phone"] = sorted({names.index(n) for n in tied(self).values() if n in names})
        d["standings"] = self.standings()
        d["can_go_on"] = self.can_go_on()
        if d["settings"].get("trial"):
            d["trial"] = dict(self.d.get("trial") or {"seconds": 0.0, "wrong": 0},
                              total=round(self.trial_time(), 1), cost=self.TRIAL_WRONG)
            d["best"] = solo_best(d["teams"][0]["name"], d["settings"]["goal"], trial=True)
        if d["phase"] in ("guess", "steal"):
            d["naming"] = None  # what they typed is theirs until the reveal
            d["guesses"] = {}
            # Keep the song secret, even from a curious browser console.
            d["song"] = None if d["settings"]["sound"] else dict(d["song"], year=None)
        else:
            d["fact"] = FACTS.get(d["song"]["id"])
        d["thieves"] = self.thieves() if d["phase"] == "steal" else []
        d["paused"] = bool(d.get("paused"))
        if self.d.get("paused") and self.d["paused"]["left"]:
            d["left"] = self.d["paused"]["left"]
        elif self.d["deadline"]:
            d["left"] = max(0, self.d["deadline"] - time.time())
        return d


class PointsGame(Game):
    """Pistemoodi: everyone places every song on one shared timeline, for points."""
    UNDO = ("places", "line", "songs")
    ACTIONS = {"freeze", "unfreeze", "place", "name", "lock", "unlock", "reveal", "next", "swap",
               "bad"}
    PLACE, NEAR, NAME = 3, 1, 1  # points for the right place, one place off, artist or song

    @property
    def active(self):
        """The shared timeline stands in for the team at turn."""
        return {"name": "Everyone", "cards": self.d["line"], "tokens": 0}

    def begin(self):
        self.d.update(line=[], turn=None, number=1)
        add_card({"cards": self.d["line"]}, self.use(self.draw()))  # something to compare with
        self.next_song()

    def next_song(self):
        super().next_song()
        self.d["answers"] = [{"gap": None, "artist": "", "title": "", "locked": False,
                              "seconds": None} for _ in self.d["teams"]]

    def answer(self, r):
        self.need("guess")
        who = int(r["team"])
        if not 0 <= who < len(self.d["teams"]):
            raise Oops("No such player.")
        return self.d["answers"][who]

    def open_answer(self, r):
        a = self.answer(r)
        if a["locked"]:
            raise Oops("Your answer is locked.")
        return a

    def place(self, r):
        a, gap = self.open_answer(r), int(r["gap"])
        if not 0 <= gap <= len(self.d["line"]):
            raise Oops("No such place.")
        a["gap"] = gap

    def name(self, r):
        self.open_answer(r).update({k: str(r.get(k) or "").strip()[:80]
                                    for k in ("artist", "title")})

    def lock(self, r, time_up=False):
        if time_up:
            return self.reveal(r)
        a = self.open_answer(r)
        if "artist" in r:
            self.name(r)
        if a["gap"] is None:
            raise Oops("Choose a place first.")
        a["locked"] = True
        if self.d.get("deadline"):  # seconds of play, without pauses or the search
            used = self.d.get("clock", 0) - (self.d["deadline"] - time.time())
            a["seconds"] = max(0, used) / SPEED
        if all(x["locked"] for x in self.d["answers"]):
            self.reveal({})

    def unlock(self, r):
        """Change an answer while others are still thinking."""
        self.answer(r).update(locked=False, seconds=None)

    def reveal(self, r):
        self.need("guess")
        self.remember()
        d, line, year = self.d, self.d["line"], self.d["song"]["year"]
        right = [g for g in range(len(line) + 1) if fits(line, g, year)]
        d["scores"], d["songs"] = [], d["songs"] + 1
        for team, a in zip(d["teams"], d["answers"]):
            named = self.checked(a) or {"artist_ok": False, "title_ok": False}
            off = None if a["gap"] is None else min(abs(a["gap"] - g) for g in right)
            score = {"gap": a["gap"], "artist": a["artist"], "title": a["title"],
                     "place": {0: self.PLACE, 1: self.NEAR}.get(off, 0),
                     "artist_ok": named["artist_ok"], "title_ok": named["title_ok"]}
            score["points"] = score["place"] + self.NAME * (score["artist_ok"] + score["title_ok"])
            if d["settings"].get("solo"):
                score.update(seconds=None if a.get("seconds") is None else round(a["seconds"]),
                             speed=self.speed(score, a.get("seconds")))
                score["points"] += score["speed"]
            d["scores"].append(score)
            team["points"] += score["points"]
            team["stats"]["turns"] += 1
            team["stats"]["placed"] += off == 0
            team["stats"]["named"] += score["artist_ok"] and score["title_ok"]
        add_card({"cards": line}, d["song"])
        d.update(phase="revealed", deadline=None,
                 result={"winner": None, "right": False, "bought": False})
        if d["number"] >= d["settings"]["goal"]:
            d["phase"] = "won"
            d["places"] = sorted(range(len(d["teams"])), key=lambda i: -d["teams"][i]["points"])
        log("reveal", d["song"]["id"], "points:", " ".join(str(x["points"]) for x in d["scores"]))

    QUICK = ((15, 2), (30, 1))  # a score run: all of it right within 15 s +2, within 30 s +1

    def speed(self, score, seconds):
        complete = score["place"] == self.PLACE and score["artist_ok"] and score["title_ok"]
        if not complete or seconds is None:
            return 0
        return next((bonus for limit, bonus in self.QUICK if seconds <= limit), 0)

    def next(self, r):
        self.need("revealed")
        self.d["number"] += 1
        self.next_song()

    def pay_bonus(self):
        pass

    def thieves(self):
        return []

    def can_go_on(self):
        return False

    def standings(self):
        """Players with as many points share a place."""
        points = [t["points"] for t in self.d["teams"]]
        return {i: 1 + sum(p > points[i] for p in points) for i in self.d["places"]}

    def on_stage(self):
        return "Song %d of %d" % (self.d["number"], self.d["settings"]["goal"])

    def most(self):
        """The highest score this game allows."""
        bonus = self.QUICK[0][1] if self.d["settings"].get("solo") else 0
        return self.d["settings"]["goal"] * (self.PLACE + 2 * self.NAME + bonus)

    def view(self):
        d = super().view()
        d["locked"] = [a["locked"] for a in self.d["answers"]]
        d["answers"] = None  # the others can look only after the reveal
        if self.d["settings"].get("solo"):
            name = self.d["teams"][0]["name"]
            d["best"] = solo_best(name, self.d["settings"]["goal"])
            d["most"] = self.most()
        return d


