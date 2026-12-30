#!/usr/bin/env python3
"""
Collects Wikipedia articles about the songs in songs.json, for the song facts in Songster.

Run:   python3 dev/build_facts.py      (in the Songster folder, after build_songs.py)
Stop:  Ctrl + C  (run it again to continue where it stopped)

1. Looks for an article about each song: the English one, and for Finnish songs the Finnish one
   first. An article counts only if it is about a song and names the artist.
2. Reads the whole article for the best-known songs that have one.
3. Picks a sentence or two from each. Nothing is made up: every fact is Wikipedia's own text,
   with a link to the article.

Needs only Python 3.8 or newer. Nothing to install. It asks once a second at most.
Creates facts.json (for the game) and wiki_texts.json (the articles, for better facts later).
"""
import json
import os
import re
import ssl
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # Songster: this is in dev/
TEXTS_FILE = os.path.join(HERE, "dev", "wiki_texts.json")  # 12 MB, not in git
FACTS_FILE = os.path.join(HERE, "songs", "facts.json")
FULL = 1000   # whole articles for this many of the best-known songs
AGENT = "SongsterFacts/0.2 (personal hobby project)"
PAUSE = float(os.environ.get("SONGS_PAUSE", "1"))
ABOUT_A_SONG = re.compile(
    r"\b(song|single|composition|concerto|symphony|sonata|suite|opera|ballad|tune|"
    r"instrumental|composed)s?\b|\b(kappale|laulu|single|sävel|levyt|iskelmä|hitti|sinfonia|konsertto)",
    re.I)
LIST_PAGE = re.compile(r"(may|can) (also )?refer to|voi tarkoittaa", re.I)
TEXTS = {}


def ask(lang, titles, whole=False):
    """{asked title: page} from Wikipedia. Redirects into a part of another article don't count."""
    params = {"action": "query", "format": "json", "formatversion": "2", "redirects": "1",
              "prop": "extracts|info", "inprop": "url", "explaintext": "1",
              "exlimit": "1" if whole else "max", "titles": "|".join(titles)}
    if not whole:
        params["exintro"] = "1"
    pages, moved, more = {}, {}, {}
    while True:
        answer = call("https://%s.wikipedia.org/w/api.php?%s" % (
            lang, urllib.parse.urlencode(dict(params, **more))))
        query = answer.get("query") or {}
        for step in ("normalized", "redirects"):
            for m in query.get(step) or []:
                moved[m["from"]] = None if m.get("tofragment") else m["to"]
        for page in query.get("pages") or []:
            if not page.get("missing") and not page.get("invalid"):
                pages.setdefault(page["title"], {}).update(page)
        more = answer.get("continue")
        if not more:
            break
    found = {}
    for title in titles:
        at = title
        for _ in range(4):
            at = moved.get(at, at) if at is not None else None
        if at in pages and pages[at].get("extract"):
            found[title] = pages[at]
    return found


def plain(text):
    """Lower case, no accents, no bracketed parts, letters and digits only."""
    full = unicodedata.normalize("NFKD", text.replace("&", " and ")).casefold()
    full = "".join(c for c in full if not unicodedata.combining(c))
    short = re.sub(r"[(\[].*?[)\]]", " ", full)

    def squash(t):
        return "".join(c for c in t if c.isalnum())
    return squash(short) or squash(full)


def write_file(path, fill, **kw):
    with open(path + ".tmp", "w", **kw) as f:
        fill(f)
    os.replace(path + ".tmp", path)


def raw_request(url):
    """(code, answer, how long we are asked to wait)"""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": AGENT})
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, r.read(), None
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers.get("Retry-After")
    except urllib.error.URLError as e:
        # Some Mac Pythons lack certificates; the system's curl has them and
        # still checks the connection properly.
        if not isinstance(e.reason, ssl.SSLError):
            raise
    done = subprocess.run(["curl", "-sS", "--max-time", "40", "-w", "\n%{http_code}",
                           "-H", "User-Agent: " + AGENT, url], capture_output=True)
    if done.returncode:
        raise OSError(done.stderr.decode(errors="replace").strip())
    text, code = done.stdout.rsplit(b"\n", 1)
    return int(code), text, None


def call(url):
    for attempt in range(8):
        time.sleep(PAUSE)
        wait = 0
        try:
            code, text, wait = raw_request(url)
            if code == 200:
                answer = json.loads(text)
                if "error" not in answer:
                    return answer
                problem = answer["error"].get("info", "error")
            else:
                problem = "Wikipedia answered %d" % code
        except (OSError, ValueError) as e:
            problem = str(e) or type(e).__name__
        pause = max(int(wait) if str(wait or "").isdigit() else 0, 5 * 2 ** attempt)
        print("  %s; trying again in %d s" % (problem, pause), flush=True)
        time.sleep(min(pause, 300) * min(1, PAUSE))
    save()
    sys.exit("Wikipedia doesn't answer. Run this again later to continue.")


def save():
    write_file(TEXTS_FILE, lambda f: json.dump(TEXTS, f, ensure_ascii=False),
                     encoding="utf-8")


def names(song):
    """Titles that an article about this song may have, the surest first."""
    title = re.sub(r"\s*[(\[].*?[)\]]\s*$", "", song["title"]).replace("’", "'") or song["title"]
    artist = song["artist"].replace("’", "'").replace("‐", "-")
    out = []
    if song["country"] == "FI":
        out += [("fi", title + " (kappale)"), ("fi", title + " (laulu)"), ("fi", title)]
    if song["genre"] == "classical":
        work = title.split(": ")
        out += [("en", "%s (%s)" % (work[0], artist.split()[-1])), ("en", work[-1]), ("en", work[0])]
    else:
        out += [("en", "%s (%s song)" % (title, artist)), ("en", title + " (song)"), ("en", title)]
    return [(lang, t) for lang, t in out if t and not set(t) & set("#<>[]|{}_")]


def is_about(page, song):
    text = page["extract"]
    start = plain(text[:900])
    who = song["artist"].split()[-1] if song["genre"] == "classical" else song["artist"]
    who = plain(re.sub(r"^the ", "", who, flags=re.I))
    # The first sentence says what the article is about: a song, and not an album or a film.
    first = text[:900] if song["genre"] == "classical" else re.split(
        r"(?<=[a-zåäö0-9\")]{2})\. (?=[\"A-ZÅÄÖ])", text)[0]
    return bool(who in start and ABOUT_A_SONG.search(first) and not LIST_PAGE.search(text[:300]))


GOOD = re.compile(
    r"\b(inspired|originally|wrote|written (in|on|by|about|after)|recorded (in|at|on|with)|demo|"
    r"minutes|dream|refused|rejected|banned|controvers|accident|mistake|improvis|borrowed|sampled|"
    r"plagiar|lawsuit|about (his|her|their|a)|title (comes|refers|was)|first (song|single|time|record)|"
    r"Guinness|Grammy|Academy Award|Eurovision|best-selling|Hall of Fame|film|guitar|studio|"
    r"premiere|dedicated)\b|\b(säve(lsi|ltä)|sanoit|äänitet|levytet|alun perin|kert(oo|oi) |Euroviisu|"
    r"elokuva|listaykkö|myyd|ensimmäi|syntyi|kirjoitti|innoit)", re.I)
VAGUE = re.compile(r"^(He|She|They|This|That|These|It|In it|However|But|And|Also|Thus|His|Her|Their|"
                   r"According|Similarly|Additionally|Hän|Se|Sen|Tämä|Myös|Kuitenkin|Lisäksi|Siinä)\b")
DULL = re.compile(r"\b(chart|peaked|certified|track ?list|weeks|remix|music video|positions?|"
                  r"BPM|key of|vocal range|beats per minute|time signature|album version)\b", re.I)


def sentences(text):
    text = re.split(r"\n=+ *(See also|References|Charts?|Track listings?|Personnel|Certifications|"
                    r"External links|Lähteet|Aiheesta muualla|Katso myös)", text)[0]
    out = []
    for line in text.split("\n"):
        if line.startswith("=") or len(line) < 50:
            continue
        # not after initials and short forms such as "J. S." or "No."
        out += re.split(r"(?<=[a-zåäö0-9\")]{2}[.!?]) (?=[\"A-ZÅÄÖ])", line.strip())
    return out


def fact(texts, song):
    """The most telling sentences of the article, in the order they are there."""
    intro, body = sentences(texts["intro"]), sentences(texts.get("text") or "")
    seen, options = set(), []
    for n, s in enumerate(intro[1:] + body):  # the first only says what the song is
        s = re.sub(r"\s+", " ", re.sub(r"\((listen|\W*)\)", "", s)).strip()
        if s in seen or not 60 <= len(s) <= 260 or VAGUE.match(s) or s.count('"') % 2:
            continue
        seen.add(s)
        score = 2 * len(set(m.group(0).lower() for m in GOOD.finditer(s))) - 3 * bool(DULL.search(s))
        score += 1 if n < len(intro) else 0
        if score >= 2:
            options.append((score, -n, s))
    best = sorted(options, reverse=True)[:2]
    if not best:
        return None
    if len(best) == 2 and (best[1][0] < 4 or len(best[0][2]) + len(best[1][2]) > 340):
        best = best[:1]
    return " ".join(s for _, _, s in sorted(best, key=lambda o: -o[1]))


def write_facts(songs):
    facts = {}
    for s in songs:
        texts = TEXTS.get(key(s))
        if texts:
            text = fact(texts, s)
            if text:
                facts[key(s)] = {"text": text, "url": texts["url"], "source": "Wikipedia"}
    write_file(FACTS_FILE, lambda f: json.dump(facts, f, ensure_ascii=False, indent=0),
                     encoding="utf-8")
    return len(facts)


def key(s):
    return s["artist"] + " - " + s["title"]


def main():
    global TEXTS
    songs_file = os.path.join(HERE, "songs", "songs.json")
    if not os.path.exists(songs_file):
        sys.exit("songs.json isn't here yet. Run build_songs.py first.")
    with open(songs_file, encoding="utf-8") as f:
        songs = json.load(f)
    if os.path.exists(TEXTS_FILE):
        with open(TEXTS_FILE, encoding="utf-8") as f:
            TEXTS = json.load(f)
    if sys.platform == "darwin":
        subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
    print("Checking Wikipedia...", flush=True)
    test = ask("en", ["Billie Jean"]).get("Billie Jean")
    if not test or not is_about(test, {"artist": "Michael Jackson", "genre": "pop"}):
        sys.exit("Wikipedia answered, but I couldn't read the answer. "
                 "Please send this message to Claude.")
    print("Working.\n", flush=True)
    if not any(s["genre"] == "progressive" for s in songs):
        print("Note: songs.json has no progressive or reggae songs yet. Either build_songs.py is\n"
              "still running or it is an older version. Run this again after the new one.\n")

    # Best known first, each genre in turn, so that the first ones are a fair mix.
    ranks = {}
    order = []
    for s in sorted(songs, key=lambda s: -s["listeners"]):
        ranks[s["genre"]] = ranks.get(s["genre"], 0) + 1
        order.append((ranks[s["genre"]], s))
    songs = [s for _, s in sorted(order, key=lambda o: o[0])]
    todo = [s for s in songs if key(s) not in TEXTS]
    print("%d songs, %d looked up earlier" % (len(songs), len(songs) - len(todo)), flush=True)

    for start in range(0, len(todo), 60):
        group = todo[start:start + 60]
        left = {key(s): (s, names(s)) for s in group}
        while any(options for _, options in left.values()):
            for lang in ("fi", "en"):
                now = {k: options[0][1] for k, (s, options) in left.items()
                       if options and options[0][0] == lang}
                asked = sorted(set(now.values()))
                pages = {}
                for i in range(0, len(asked), 20):
                    pages.update(ask(lang, asked[i:i + 20]))
                for k, title in now.items():
                    song, options = left[k]
                    page = pages.get(title)
                    if page and is_about(page, song):
                        TEXTS[k] = {"title": page["title"], "lang": lang, "intro": page["extract"],
                                    "url": page.get("fullurl") or "https://%s.wikipedia.org/wiki/%s" % (
                                        lang, urllib.parse.quote(page["title"].replace(" ", "_")))}
                        left[k] = (song, [])
                    else:
                        options.pop(0)
        for k in left:
            TEXTS.setdefault(k, None)  # no article: don't ask again
        save()
        found = sum(bool(TEXTS.get(key(s))) for s in songs)
        print("%d of %d songs looked up, %d have an article" % (
            len(songs) - len(todo) + start + len(group), len(songs), found), flush=True)

    whole = [s for s in songs if TEXTS.get(key(s))][:FULL]
    todo = [s for s in whole if "text" not in TEXTS[key(s)]]
    for n, s in enumerate(todo, 1):
        t = TEXTS[key(s)]
        page = ask(t["lang"], [t["title"]], whole=True).get(t["title"])
        t["text"] = page["extract"][:60000] if page else ""
        if n % 25 == 0 or n == len(todo):
            save()
            print("%d of %d whole articles, %d facts" % (n, len(todo), write_facts(songs)), flush=True)
    print("\nDONE: %d songs have a fact in facts.json" % write_facts(songs))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        save()
        print("\nStopped. Run it again to continue.")
