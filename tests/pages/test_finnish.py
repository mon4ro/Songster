"""Finnish: the main screen chooses it, the phones follow, and every text players see is in it."""
import re

from browser import PageCase, LAYOUT

VISIBLE = r"""() => {
  const out = new Set(), skip = e => e.closest && e.closest('[translate=no], .card, .name, .by, .fact, #missed li, .yrs, script, style, svg');
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n; (n = walk.nextNode());) { const t = n.nodeValue.replace(/\s+/g, ' ').trim(); if (t && !skip(n.parentElement)) out.add(t) }
  for (const e of document.querySelectorAll('[placeholder],[aria-label],[title]'))
    for (const a of ['placeholder', 'aria-label', 'title']) if (e.getAttribute(a) && !skip(e)) out.add(e.getAttribute(a));
  return [...out];
}"""
SAME = {"pop", "rock", "punk", "jazz", "indie", "hip-hop", "iskelmä", "anime/J-pop", "lastenlaulut",
        "soul/funk/disco", "reggae/reggaeton", "OK", "Songster", "Punk", "In English"}
ENGLISH = re.compile(r"\b(the|and|you|your|song|songs|player|players|tokens?|turns?|tiles?|game|steal|place|time|with|for|is|to|right|card|got|keeps|bought|stolen)\b", re.I)


class Finnish(PageCase):
    def setUp(self):
        super().setUp()
        self.g.LANG["now"] = "fi"

    def english(self, page, names=()):
        """Texts that are still in English (song titles and the names in the game don't count)."""
        left = []
        for t in page.evaluate(VISIBLE):
            if t in SAME or t in names or re.fullmatch(r"Songster .*|.* – .*|\S+\.csv|.+ ▾|[\d\s:./+()%–-]*|.+ · [A-Za-z/äJ-]+", t):
                continue
            if ENGLISH.search(t):
                left.append(t)
        return left

    def test_the_start_page_and_its_panels(self):
        tv = self.tv()
        tv.wait_for_selector("text=Aloita peli")
        self.assertEqual(self.english(tv), [])
        for panel in ("settingsPanel", "helpPanel", "reportPanel", "addPanel", "boardPanel"):
            with self.subTest(panel):
                tv.evaluate("openPanel(%r)" % panel)
                self.assertEqual(self.english(tv), [])
                self.assertEqual(tv.evaluate(LAYOUT), [])
                tv.keyboard.press("Escape")

    def test_a_game_on_the_main_screen_and_phones(self):
        names = ("Aino", "Mikko", "Liisa")
        for phase in ("guess", "steal", "revealed", "won"):
            with self.subTest(phase):
                self.show(self.a_game(*names, cards=3, phase=phase, tokens=2, steal=15))
                tv, phone = self.tv(), self.phone_page("Aino")
                for page in (tv, phone):
                    self.assertEqual(self.english(page, names), [], phase)
                    self.assertEqual(page.evaluate(LAYOUT), [], phase)

    def test_names_of_players_and_songs_stay_as_they_are(self):
        game = self.a_game("Pause", "Lock in", cards=2, phase="revealed")
        game.d["song"].update(title="Next song", artist="Settings")
        self.show(game)
        tv = self.tv()
        self.assertIn("Pause", tv.inner_text("#teams"))
        self.assertIn("Lock in", tv.inner_text("#teams"))
        self.assertIn("Next song", tv.inner_text("#stage"))           # the song, not "Seuraava kappale"
        self.assertIn("Seuraava kappale", tv.inner_text("#stage"))     # the button

    def test_the_phone_follows_and_english_comes_back(self):
        self.g.LANG["now"] = "en"
        tv, phone = self.tv(), self.phone_page()
        phone.wait_for_selector("text=Who are you?")
        tv.click("#setup .flag[data-lang=fi]")
        tv.wait_for_selector("text=Aloita peli")
        phone.wait_for_selector("text=Kuka olet?")
        self.assertEqual(self.g.LANG["now"], "fi")
        self.assertEqual(self.read("language.json"), {"lang": "fi"})
        tv.click("#setup .flag[data-lang=en]")
        tv.wait_for_selector("text=Start game")
        phone.wait_for_selector("text=Who are you?")

    def test_the_statistics(self):
        self.g.RESULTS[:] = [{"began": 1, "time": 2, "game": "lightning", "goal": 5, "kids": False, "film": False,
                              "winner": "Aino", "players": [
                                  {"name": n, "tiles": 5 if n == "Aino" else 3, "turns": 6, "placed": 4, "named": 1,
                                   "stolen": 1, "knew": 0, "points": 0, "place": 1 if n == "Aino" else None}
                                  for n in ("Aino", "Mikko")]}]
        self.g.PLAYED[:] = [{"game": 1, "time": 2, "round": r, "genre": "pop", "era": "1980s", "region": "INT",
                             "player": "Aino", "right": r % 2 == 0, "winner": "Aino" if r % 2 == 0 else "",
                             "named": False, "typed": True, "artist_ok": True, "title_ok": r % 3 == 0,
                             "steals": [{"player": "Mikko", "right": r == 3}], "knew": [], "id": "x%d" % r,
                             "artist": "x", "title": "y", "year": 1985} for r in range(1, 7)]
        tv = self.tv()
        tv.evaluate("openPanel('statsPanel')")
        tv.wait_for_timeout(300)
        self.assertEqual(self.english(tv, ("Aino", "Mikko")), [])
        self.assertEqual(tv.evaluate(LAYOUT), [])


    def test_switched_in_the_middle_of_a_game(self):
        self.g.LANG["now"] = "en"
        game = self.a_game("Aino", "Mikko", cards=2)
        self.show(game)
        tv, phone = self.tv(), self.phone_page("Aino")
        round_ = self.g.GAME.d["round"]
        tv.wait_for_selector("#foot .flag.on[data-lang=en]")
        tv.click("#foot .flag[data-lang=fi]")
        tv.wait_for_selector("text=Lopeta peli")
        phone.wait_for_selector("text=Lukitse")
        self.assertEqual((self.g.GAME.d["round"], self.g.GAME.d["phase"]), (round_, "guess"))   # the game goes on
        tv.click("#foot .flag[data-lang=en]")
        tv.wait_for_selector("text=End game")
        self.assertTrue(tv.is_visible("#table"))
        self.assertEqual(tv.evaluate(LAYOUT), [])

    def test_the_listening_history_line(self):
        self.g.LISTENING.update(here=True, state="on", busy="", error="")
        self.player.clicker = object()
        tv = self.tv()
        tv.wait_for_selector("#historyLine:not([hidden])")
        for state, error in (("on", ""), ("off", ""), ("", ""), ("unknown", "Change it by hand in Music > Settings > General.")):
            with self.subTest(state):
                self.g.LISTENING.update(state=state, error=error)
                self.g.changed()
                tv.wait_for_timeout(900)
                self.assertEqual(self.english(tv), [])
        self.assertEqual(tv.evaluate(LAYOUT), [])
        self.reach(tv, "#listenClose")                      # its choice in the Settings panel
        self.assertEqual(self.english(tv), [])

    def test_adding_an_artist_says_it_in_finnish(self):
        tv = self.tv()
        tv.evaluate("openPanel('addPanel')")
        for said in ("Looking up Aino Band. This can take a minute...",
                     "Added 2 songs by Aino Band: Kesä (2001), Talvi (2003). They can come up from the next game on.",
                     "No new songs found for Aino Band. The list already has them.",
                     "MusicBrainz doesn't know Aino Band. Check the spelling."):
            with self.subTest(said):
                self.g.ADDED.update(message=said, busy=False)
                self.g.changed()
                tv.wait_for_function("() => !document.getElementById('addInfo').hidden")
                tv.wait_for_timeout(900)
                self.assertEqual(self.english(tv), [])

    def test_counting_the_place_as_right(self):
        game = self.a_game("Aino", "Mikko", cards=2)
        for t in game.d["teams"]:
            t["tokens"] = 0                             # nobody can steal: straight to the answer
        game.d["song"]["year"] = max(c["year"] for c in game.d["teams"][0]["cards"]) + 5
        game.place({"gap": 0})
        game.lock({})
        self.show(game)
        tv = self.tv()
        tv.wait_for_selector("#award")
        self.assertEqual(self.english(tv, ("Aino", "Mikko")), [])
        tv.click("#award")
        tv.wait_for_selector("#awarded")
        tv.wait_for_timeout(500)
        self.assertEqual(self.english(tv, ("Aino", "Mikko")), [])


FITS = """() => { const c = document.createElement('canvas').getContext('2d'), out = [];
  const tabs = [...document.querySelectorAll('#settingsPanel .tab')], was = tabs.map(t => t.hidden);
  tabs.forEach(t => t.hidden = false);
  for (const s of document.querySelectorAll('#settingsPanel select')) {
    if (!s.offsetWidth) continue;
    const st = getComputedStyle(s), room = s.clientWidth - parseFloat(st.paddingLeft) - parseFloat(st.paddingRight) - 18;
    c.font = st.fontWeight + ' ' + st.fontSize + ' ' + st.fontFamily;
    for (const o of s.options) if (c.measureText(o.textContent).width > room) out.push(s.id + ': ' + o.textContent);
  }
  tabs.forEach((t, i) => t.hidden = was[i]);
  return out }"""


class ChoicesFit(PageCase):
    """Every choice in the game settings fits its box, in both languages (some were cut off)."""

    def test_in_english_and_finnish(self):
        for lang in ("en", "fi"):
            with self.subTest(lang):
                self.g.LANG["now"] = lang
                tv = self.tv(1440, 900)
                tv.evaluate("openPanel('settingsPanel')")
                tv.wait_for_timeout(700)
                self.assertEqual(tv.evaluate(FITS), [])
                tv.close()


class LibraryInFinnish(Finnish):
    def test_songs_and_library(self):
        import time as _t
        song = next(iter(self.g.SONGS.values()))
        self.g.HISTORY[song["id"]] = _t.time() - 3 * 86400
        self.g.BAD[next(iter(list(self.g.SONGS)[1:]))] = "left out"
        tv = self.tv()
        tv.evaluate("openPanel('libPanel')")
        tv.wait_for_selector("#libRows tr")
        tv.wait_for_timeout(700)
        names = tuple(t for s in self.g.SONGS.values() for t in (s["title"], s["artist"]))
        self.assertEqual(self.english(tv, names), [])
        tv.fill("#libQ", song["artist"])
        tv.wait_for_timeout(500)
        self.assertEqual(self.english(tv, names), [])
