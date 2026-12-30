# ---------- checking typed answers ----------

LETTERS = str.maketrans({"ø": "o", "æ": "ae", "ß": "ss", "ł": "l", "đ": "d", "ð": "d",
                         "þ": "th", "$": "s", "&": " and ", "+": " and "})
FEATURING = re.compile(r"[\s(\[]+(feat|ft|featuring)\b.*$", re.I)


def answer_words(text):
    """Words without capitals, accents, punctuation, featured artists or a first "the"."""
    text = FEATURING.sub("", (text or "").replace("‐", "-")).casefold().translate(LETTERS)
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    found = re.findall(r"[^\W_]+", re.sub(r"['’`´.]", "", text))
    return found[1:] if len(found) > 1 and found[0] == "the" else found


def typos(a, b, limit):
    """Wrong, missing, extra or swapped letters between a and b, up to limit + 1."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    before, row = None, list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        now = [i]
        for j, y in enumerate(b, 1):
            cost = min(row[j] + 1, now[j - 1] + 1, row[j - 1] + (x != y))
            if before and j > 1 and x == b[j - 2] and a[i - 2] == y:
                cost = min(cost, before[j - 2] + 1)
            now.append(cost)
        before, row = row, now
    return min(row[-1], limit + 1)


def slack(length):
    """How many typos a name of this many letters may have."""
    return 0 if length < 4 else 1 if length < 8 else 2 if length < 13 else 3


def distance(a, b):
    """Typos if they are few enough, otherwise None. Numbers must be right."""
    if re.sub(r"\D", "", a) != re.sub(r"\D", "", b):
        return None
    limit = slack(min(len(a), len(b)))
    d = typos(a, b, limit)
    return d if d <= limit else None


def runs(name):
    """Every row of neighbouring words, joined: "new york city" -> "newyork"..."""
    return ["".join(name[i:j]) for i in range(len(name)) for j in range(i + 1, len(name) + 1)]


def best_run(answer, name):
    found = [d for d in (distance(answer, r) for r in runs(name)) if d is not None]
    return min(found) if found else None


def artist_words(name):
    found = answer_words(name)
    return found[:-1] if len(found) > 1 and found[-1] in ("i", "ii") else found  # Strauss II


def right_artist(answer, artist, lenient):
    a, name = artist_words(answer), artist_words(artist)
    typed, full = "".join(a), "".join(name)
    if not typed or typed == full:
        return bool(typed)
    if not lenient or typed in ARTISTS:  # in ARTISTS: that is somebody else's name
        return False
    if distance(typed, full) is not None or sorted(a) == sorted(name):
        return True
    if len(full) >= 4 and full in runs(a):  # "Mark Ronson and Bruno Mars"
        return True
    # A part, like "Springsteen", counts if it fits only this artist in the song list.
    if len(typed) < 4:
        return False
    mine = best_run(typed, name)
    if mine is None:
        return False
    for other, theirs in ARTISTS.items():
        if other != full:
            d = best_run(typed, theirs)
            if d is not None and d <= mine:
                return False
    return True


def any_artist(answer, song, lenient):
    return any(right_artist(answer, n, lenient) for n in [song["artist"]] + song["also_artists"])


def any_title(answer, song, lenient):
    return any(right_title(answer, n, lenient) for n in [song["title"]] + song["also_titles"])


def other_artists(song, name, credit):
    """Featured and joint artists, from how Music labels the song."""
    found = []
    for text in (name, credit):
        match = re.search(r"[\s(\[](?:feat|ft|featuring)\b\.?\s*([^)\]]+)", text, re.I)
        if match:
            found += re.split(r"\s*(?:,|&|\band\b)\s*", match[1])
    lead = FEATURING.sub("", credit)
    if song["genre"] == FILM:
        return []  # the orchestra isn't the composer
    if song["genre"] != "classical" and answer_words(lead) != answer_words(song["artist"]):
        found += re.split(r"\s*(?:,|&)\s*", lead)  # "Mark Ronson & Bruno Mars"
    own = answer_words(song["artist"])
    return [n for n in dict.fromkeys(x.strip() for x in found) if n and answer_words(n) != own]


def title_forms(title):
    """Ways to say the whole title: with or without brackets and "Part 2"."""
    bare = re.sub(r"\s*[(\[].*?[)\]]\s*", " ", title).strip() or title
    forms = [title, bare, re.sub(r",?\s+(part|pt\.?)\s+\w+$", "", bare, flags=re.I)]
    if ": " in bare:
        forms.append(bare.split(": ")[-1])  # the movement or aria
    return forms


def right_title(answer, title, lenient):
    a = answer_words(answer)
    typed = "".join(a)
    if not typed:
        return False
    whole = [answer_words(f) for f in title_forms(title)]
    if typed in ["".join(w) for w in whole]:
        return True
    if not lenient or typed in TITLES:
        return False
    if ": " in title:
        whole.append(answer_words(title.split(": ")[0]))  # "The Four Seasons"
    whole += [answer_words(n) for n in re.findall(r'"([^"]+)"', title)]  # "Moonlight"
    for w in whole:
        full = "".join(w)
        if distance(typed, full) is not None or (len(full) >= 4 and full in runs(a)):
            return True
        # Neighbouring words that make up at least half of the title.
        if len(typed) >= 4 and any(len(r) * 2 >= len(full) and distance(typed, r) is not None
                                   for r in runs(w)):
            return True
    return False


