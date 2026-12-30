# ---------- choosing songs ----------

def deal(credits, weights):
    """Pick a key so that shares hold over a game, not only on average."""
    total = sum(weights.values())
    for k, w in weights.items():
        if k not in credits:
            credits[k] = RNG.uniform(-0.5, 0.5)
        credits[k] += w / total
    chosen = max(weights, key=lambda k: credits[k] + RNG.uniform(0, 0.3))
    credits[chosen] -= 1
    return chosen


class Picker:
    def __init__(self, settings, state=None):
        self.set = settings
        self.state = state if state is not None else {"credits": {}, "used": []}

    def allowed(self):
        songs = [s for i, s in SONGS.items() if i not in BAD]
        if self.set["sound"]:
            songs = [s for s in songs if PLAYER.can_play(s["id"])]
        if self.set.get("known"):  # from genres with many little known artists, only the big ones
            songs = [s for s in songs if s.get("known", True)]
        if self.set["level"] == "easy":
            songs = [s for s in songs if s["fame"] >= 0.5]
        return songs

    def genre(self, song):
        return KIDS if song["kids"] and self.set["genres"].get(KIDS) else song["genre"]

    def genre_weight(self, region, genre):
        chosen = self.set["genres"]
        if region == "INT" or genre == KIDS:
            return chosen.get(genre, 0)
        # Finnish songs have their own mix; the sliders scale it.
        key = "pop" if genre == "iskelmä" else genre
        return FINNISH.get(genre, 0) * chosen.get(key, 0) / GENRES[key]

    def unheard(self, pool):
        """Without songs from earlier games, as far as the settings say so."""
        order = sorted(HISTORY, key=HISTORY.get)
        latest, avoid = order[-100:], self.set.get("history", "never")
        if avoid == "never":
            heard = HISTORY
        elif avoid == "players":  # songs that someone playing now has heard before
            now = {n.casefold() for n in self.set["teams"]}
            heard = {i for i, names in HEARD.items() if now & set(names)} | set(latest[-30:])
        else:  # everything goes, except what was played just now
            heard = set(latest)
        titles = {title_key(SONGS[i]["title"]) for i in latest if i in SONGS}  # covers too
        return [s for s in pool if s["id"] not in heard
                and (title_key(s["title"]) not in titles or s["genre"] == "classical")]

    def shares(self):
        return {"FI": self.set["finnish"] / 100, "INT": 1 - self.set["finnish"] / 100}

    def pool(self, allowed=None):
        """The songs that these settings let through."""
        used, shares = set(self.state["used"]), self.shares()
        return [s for s in (allowed or self.allowed()) if s["id"] not in used
                and shares[s["region"]] > 0
                and self.genre_weight(s["region"], self.genre(s)) > 0
                and self.set["eras"].get(s["era"], 0) > 0]

    def era_weights(self, genre, pool):
        """Only eras in which the genre exists, and more of those in which there is much of it."""
        count = {}
        for s in pool:
            count[s["era"]] = count.get(s["era"], 0) + 1
        power = 1 if genre == "classical" else 0.5
        return {e: self.set["eras"][e] * n ** power for e, n in count.items()}

    def mix(self):
        """What share of the songs should be of each genre, era and region."""
        out, groups, pool = {"region": {}, "genre": {}, "era": {}}, {}, self.pool()
        for s in self.unheard(pool) or pool:
            groups.setdefault(s["region"], {}).setdefault(self.genre(s), []).append(s)
        whole = sum(w for r, w in self.shares().items() if r in groups)
        for region, genres in groups.items():
            of_region = self.shares()[region] / whole
            out["region"][region] = round(of_region, 4)
            weights = {g: self.genre_weight(region, g) for g in genres}
            for genre, songs in genres.items():
                part = of_region * weights[genre] / sum(weights.values())
                out["genre"][genre] = round(out["genre"].get(genre, 0) + part, 4)
                eras = self.era_weights(genre, songs)
                for era, w in eras.items():
                    out["era"][era] = round(
                        out["era"].get(era, 0) + part * w / sum(eras.values()), 4)
        return out

    def pick(self, allowed=None):
        shares, pool = self.shares(), self.pool(allowed)
        if not pool:
            return None
        fresh = self.unheard(pool)  # a small genre may run out: then others are played
        all_heard = not fresh
        pool = fresh or pool
        credits = self.state["credits"]
        region = deal(credits.setdefault("region", {}),
                      {r: w for r, w in shares.items() if any(s["region"] == r for s in pool)})
        pool = [s for s in pool if s["region"] == region]
        genre = deal(credits.setdefault("genre " + region, {}),
                     {g: self.genre_weight(region, g) for g in map(self.genre, pool)})
        pool = [s for s in pool if self.genre(s) == genre]
        if all_heard:  # then those heard longest ago come back first
            pool.sort(key=lambda s: HISTORY.get(s["id"], 0))
            pool = pool[:max(1, len(pool) // 3)]
        # Genre first, then an era in which that genre exists.
        era = deal(credits.setdefault("era %s %s" % (region, genre), {}),
                   self.era_weights(genre, pool))
        pool = [s for s in pool if s["era"] == era]
        # Prefer other artists than lately, then fame.
        recent = {SONGS[i]["artist"] for i in self.state["used"][-25:] if i in SONGS}
        fresh = [s for s in pool if s["artist"] not in recent] or pool
        lean = {"easy": lambda f: f * f, "normal": lambda f: 0.2 + f,
                "hard": lambda f: 1.0}[self.set["level"]]
        song = RNG.choices(fresh, [lean(s["fame"]) for s in fresh])[0]
        self.state["used"].append(song["id"])
        return song


