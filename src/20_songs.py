ERAS = [("Before 1920", 0, 1919, 8), ("1920-49", 1920, 1949, 7), ("1950s", 1950, 1959, 7),
        ("1960s", 1960, 1969, 13), ("1970s", 1970, 1979, 15), ("1980s", 1980, 1989, 16),
        ("1990s", 1990, 1999, 14), ("2000s", 2000, 2009, 10), ("2010s", 2010, 2019, 7),
        ("2020s", 2020, 9999, 3)]
GENRES = {"pop": 25, "rock": 20, "indie": 8, "punk": 5, "metal": 10, "jazz": 10, "classical": 10,
          "hip-hop": 10, "soul/funk/disco": 10, "electronic": 5, "progressive": 5, "reggae/reggaeton": 5,
          "anime/J-pop": 0, "lastenlaulut": 0}  # 0: only for those who choose it
KIDS = "lastenlaulut"  # its own game, and a slider at 0 for those who want some in others
FILM = "film music"    # only in its own game: there you name the film and the composer
ANIME = "anime/J-pop"  # its own list, with the anime that each song is from
FINNISH = {"iskelmä": 25, "pop": 25, "rock": 20, "indie": 5, "punk": 4, "metal": 10, "hip-hop": 8,
           "electronic": 4, "classical": 3, "jazz": 3, "soul/funk/disco": 3,
           "progressive": 3, "reggae/reggaeton": 4}
MAX_TOKENS = 5


def era_of(year):
    return next(name for name, a, b, _ in ERAS if a <= year <= b)


def plain(text):
    """Lower case, no accents, no bracketed parts, letters and digits only."""
    full = unicodedata.normalize("NFKD", (text or "").replace("&", " and ")).casefold()
    full = "".join(c for c in full if not unicodedata.combining(c))
    short = re.sub(r"[(\[].*?[)\]]", " ", full)
    short = re.sub(r"\s[-–]\s.*(remaster|version|mono|stereo|single).*$", " ", short)

    def squash(t):
        return "".join(c for c in t if c.isalnum())
    return squash(short) or squash(full)


def short_name(name):
    """"The Animals" and "Animals" are the same."""
    p = plain(name)
    return p[3:] if p.startswith("the") and len(p) > 5 else p


def words(text):
    text = unicodedata.normalize("NFKD", text or "").casefold()
    text = "".join(c for c in text if not unicodedata.combining(c))
    return set(re.findall(r"[^\W_]+", re.sub(r"['’]", "", text)))


@functools.lru_cache(maxsize=None)
def title_key(title):
    """The same for "Song", "Song (Live)", "Song - 2006 Mix" and "Song, Pt. 2"."""
    if ": " in title:
        return plain(title)
    short = re.split(r"\s[-–/]\s", re.sub(r"\s*[(\[].*?[)\]]", "", title))[0]
    return plain(re.sub(r",?\s+(part|pt\.?)\s+\w+$", "", short, flags=re.I)) or plain(title)


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, value):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False)
    for left in range(20, -1, -1):  # Windows refuses while another program has the file open:
        try:                        # a virus scanner or a report, for a moment
            os.replace(tmp, path)
            return
        except PermissionError:
            if not left:
                raise
            time.sleep(0.05)


# ---------- songs ----------

def region_of(s):
    return "FI" if s["country"] == "FI" or s["genre"] == KIDS else "INT"


def load_songs():
    songs, source = [], "300 built-in songs"
    indexed = read_json(os.path.join(HERE, "songs", "songs.json"), [])
    if len(indexed) >= 200:
        source = "your indexed list"
        groups = {}
        for s in indexed:
            s = dict(s, region=region_of(s))
            groups.setdefault((s["region"], s["genre"], era_of(s["year"])), []).append(s)
        for group in groups.values():  # fame compared within genre and era
            group.sort(key=lambda s: -s["listeners"])
            for i, s in enumerate(group):
                s["fame"] = 0.7 if s["genre"] == "classical" else 1 - i / len(group)
                s["from"] = "list"  # where it comes from, for the menu's Songs and library
                songs.append(s)
    else:
        for line in BUILT_IN.strip().splitlines():
            region, genre, year, tier, artist, title = line.split("|")
            songs.append({"artist": artist, "title": title, "year": int(year), "genre": genre,
                          "region": region, "fame": {"1": 1.0, "2": 0.6, "3": 0.25}[tier], "from": "built"})
    for s in read_json(EXTRA_FILE, []):
        songs.append(dict(s, region=region_of(s), fame=0.8, known=True, **{"from": "added"}))  # the players' choice
    for line in KIDS_SONGS.strip().splitlines():
        artist, title, year = line.split("|")
        songs.append({"artist": artist, "title": title, "year": int(year), "genre": KIDS,
                      "region": "FI", "fame": 0.8})
    for line in ANIME_SONGS.strip().splitlines():
        artist, title, year, anime, titles, artists = line.split("|")
        songs.append({"artist": artist, "title": title, "year": int(year), "genre": ANIME,
                      "region": "INT", "fame": 0.8, "anime": anime,
                      "titles": [n for n in titles.split(";") if n],
                      "artists": [n for n in artists.split(";") if n]})
    for line in FILM_MUSIC.strip().splitlines():
        film, composer, year, piece, names, others = (line + "||").split("|")[:6]
        songs.append({"artist": composer, "title": film, "year": int(year), "genre": FILM,
                      "region": "INT", "fame": 0.8, "track": piece,
                      "titles": [n for n in names.split(";") if n],
                      "artists": [composer.split()[-1]] + [n for n in others.split(";") if n]})
    fixes = read_json(CORRECTIONS_FILE, {})
    known = {genre: {plain(n) for n in names} for genre, names in WELL_KNOWN.items()}
    for s in songs:
        s.setdefault("from", "built")  # the curated lists: kids', anime, film music
        s["id"] = s["artist"] + " - " + s["title"] + " (film)" * (s["genre"] == FILM)
        fix = fixes.get(s["id"], {})
        s["year"] = int(fix.get("year", s["year"]))
        s["genre"] = fix.get("genre", s["genre"])
        s["also_artists"] = s.pop("artists", []) + list(fix.get("artists", []))
        s["also_titles"] = s.pop("titles", []) + list(fix.get("titles", []))
        s["era"] = era_of(s["year"])
        s["kids"] = s["genre"] == KIDS
        s["known"] = s.get("known") or (s["genre"] not in WELL_KNOWN
                                        or plain(s["artist"]) in known[s["genre"]])
    # The same song can be listed under several names, like "Song" and "Song - 2006 Mix".
    # Keep the best known one, with the earliest year.
    kept = {}
    for s in sorted(songs, key=lambda s: (s["kids"], -s["fame"])):
        if fixes.get(s["id"], {}).get("remove"):
            continue
        same = kept.setdefault((s["genre"] == FILM, short_name(s["artist"]),
                                title_key(s["title"])), s)
        same["known"] |= s["known"]
        same["kids"] |= s["kids"]  # a grown-ups' song can be a children's song too
        if same is not s and s["genre"] != "classical" and s["year"] < same["year"]:
            if "year" not in fixes.get(same["id"], {}):
                same["year"], same["era"] = s["year"], s["era"]
    return {s["id"]: s for s in kept.values()}, source


