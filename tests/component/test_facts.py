"""build_facts.py against a stand-in Wikipedia."""
import contextlib
import io
import json
import os
import shutil
import sys
from unittest import mock
from urllib.parse import parse_qs, urlparse

from helpers import ROOT, Case, Clock, load

JEAN = ('"Billie Jean" is a song by American singer Michael Jackson, released in 1983. '
        "Jackson wrote the song after being inspired by fans who claimed to know his brothers. "
        "It peaked at number one on many charts.")
PAGES = {
    "en": {"Billie Jean": (JEAN, JEAN + "\n\n== Recording ==\nQuincy Jones refused at first to "
                           "keep the long introduction that was recorded in the studio with a drum kit."
                           "\n\n== Charts ==\nIt was first in the first week, written in every studio."),
           "Hello (Adele song)": ('"Hello" is a song recorded by English singer Adele for her third '
                                  "album. She wrote it.",) * 2,
           "Hello": ("Hello may refer to: Hello (Adele song), a song",) * 2,
           "Thriller": ("Thriller is the sixth studio album by American singer and songwriter Michael "
                        "Jackson. Its first single was a song written in the studio.",) * 2,
           "Album": ("Album is a record by The Cure with the song Track.",) * 2,
           "The Four Seasons (Vivaldi)": ("The Four Seasons is a group of four violin concertos by "
                                          "Antonio Vivaldi. The concertos were first published with "
                                          "sonnets, perhaps written by Vivaldi himself.",) * 2},
    "fi": {"Nemo (kappale)": ("Nemo on suomalaisen Nightwish-yhtyeen kappale vuodelta 2004. "
                              "Kappaleen sävelsi ja sanoitti Tuomas Holopainen, ja se äänitettiin "
                              "alun perin Finnvox-studiolla Helsingissä.",) * 2}}
REDIRECTS = {"Track": ("Album", "Side one"), "Hello (song)": ("Hello (Adele song)", None)}


def song(artist, title, genre="pop", country="US", listeners=5):
    return dict(artist=artist, title=title, year=2000, genre=genre, country=country,
                listeners=listeners)


class Facts(Case):
    def setUp(self):
        super().setUp()
        self.ready()
        self.songs = [
            song("Michael Jackson", "Billie Jean (2012 Remaster)", listeners=90),
            song("Adele", "Hello"), song("Michael Jackson", "Thriller"), song("The Cure", "Track"),
            song("Nightwish", "Nemo", "metal", "FI"), song("Nobody", "Not There"),
            song("Antonio Vivaldi", "The Four Seasons: Spring", "classical", "IT", 0)]
        self.write("songs.json", self.songs)

    def ready(self):
        self.f = load("build_facts", self.folder)
        self.f.time, self.asked, self.busy = Clock(), [], []
        self.f.raw_request = self.answer

    def answer(self, url):
        q = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
        lang = urlparse(url).hostname.split(".")[0]
        self.asked.append((lang, q["titles"], "exintro" in q))
        if self.busy:
            return self.busy.pop(0), b"", "2"
        titles = q["titles"].split("|")
        self.assertLessEqual(len(titles), 20)
        moved = [dict({"from": t, "to": REDIRECTS[t][0]},
                      **({"tofragment": REDIRECTS[t][1]} if REDIRECTS[t][1] else {}))
                 for t in titles if t in REDIRECTS and lang == "en"]
        pages = []
        for t in dict.fromkeys(REDIRECTS.get(t, (t,))[0] for t in titles):
            if t in PAGES[lang]:
                pages.append({"title": t, "extract": PAGES[lang][t]["exintro" not in q],
                              "fullurl": "https://%s.wikipedia.org/wiki/%s" % (lang, t)})
            else:
                pages.append({"title": t, "missing": True})
        return 200, json.dumps({"query": {"redirects": moved, "pages": pages}}).encode(), None

    def run_it(self):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["build_facts.py"]), contextlib.redirect_stdout(out):
            self.f.main()
        return out.getvalue()

    def test_from_songs_to_facts(self):
        text = self.run_it()
        facts = self.read("facts.json")
        self.assertEqual(set(facts), {"Michael Jackson - Billie Jean (2012 Remaster)",
                                      "Nightwish - Nemo", "Antonio Vivaldi - The Four Seasons: Spring"})
        jean = facts["Michael Jackson - Billie Jean (2012 Remaster)"]
        self.assertIn("inspired by fans", jean["text"])
        self.assertNotIn("peaked", jean["text"])
        self.assertNotIn("first week", jean["text"])           # the list of charts
        self.assertEqual(jean["url"], "https://en.wikipedia.org/wiki/Billie Jean")
        self.assertIn("Finnvox", facts["Nightwish - Nemo"]["text"])
        self.assertIn("DONE: 3 songs", text)

    def test_every_word_is_from_the_article(self):
        self.run_it()
        texts = self.read("wiki_texts.json")
        for k, fact in self.read("facts.json").items():
            for s in self.f.sentences(fact["text"]):
                self.assertIn(s, texts[k]["intro"] + texts[k]["text"])

    def test_wrong_articles_are_left_out(self):
        self.run_it()
        texts = self.read("wiki_texts.json")
        self.assertIsNone(texts["Michael Jackson - Thriller"])   # the album, not the song
        self.assertIsNone(texts["The Cure - Track"])             # leads into an album's article
        self.assertIsNone(texts["Nobody - Not There"])
        self.assertEqual(texts["Adele - Hello"]["title"], "Hello (Adele song)")

    def test_a_second_run_asks_only_what_is_new(self):
        self.run_it()
        self.ready()
        self.run_it()
        self.assertEqual(len(self.asked), 1)                     # the check at the start
        self.write("songs.json", self.songs + [song("Adele", "New One")])
        self.ready()
        self.run_it()
        self.assertTrue(all("New One" in t for _, t, _ in self.asked[1:]))

    def test_a_busy_wikipedia_is_asked_again(self):
        self.busy = [429, 503]
        self.run_it()
        self.assertEqual(len(self.read("facts.json")), 3)

    def test_an_unreadable_wikipedia_stops_at_once(self):
        self.f.raw_request = lambda *a: (200, b'{"query": {"pages": []}}', None)
        with self.assertRaisesRegex(SystemExit, "couldn't read"):
            self.run_it()
        self.assertFalse(os.path.exists(self.path("facts.json")))

    def test_needs_no_other_script(self):
        """An older build_songs.py in the same folder stopped the first real run."""
        with open(os.path.join(self.folder, "build_songs.py"), "w", encoding="utf-8") as f:
            f.write("raise SystemExit('the old one was used')")
        self.ready()
        self.assertIn("DONE: 3 songs", self.run_it())
        with open(self.f.__file__, encoding="utf-8") as f:
            self.assertNotIn("import build_songs", f.read())

    def test_says_if_the_song_list_is_old(self):
        self.assertIn("older version", self.run_it())
        self.write("songs.json", self.songs + [song("Yes", "Roundabout", "progressive")])
        self.ready()
        self.assertNotIn("older version", self.run_it())

    def test_the_real_request(self):
        """The part that the stand-in replaces, against a small local server."""
        import http.server
        import threading

        class Local(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(429 if "busy" in self.path else 200)
                self.send_header("Retry-After", "7")
                self.end_headers()
                self.wfile.write(self.headers["User-Agent"].encode())

            def log_message(self, *a):
                pass
        server = http.server.HTTPServer(("127.0.0.1", 0), Local)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        fresh = load("build_facts", self.folder)
        at = "http://127.0.0.1:%d/" % server.server_port
        code, text, wait = fresh.raw_request(at)
        self.assertEqual((code, wait), (200, None))
        self.assertIn(b"SongsterFacts", text)
        self.assertEqual(fresh.raw_request(at + "busy")[::2], (429, "7"))
