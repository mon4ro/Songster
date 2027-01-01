"""A real browser for the page tests. One browser for each class of tests."""
import os
import shutil
import unittest

from helpers import ServerCase

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None
CHROME = next((p for p in (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    *(os.path.join(os.environ.get(k, ""), "Google", "Chrome", "Application", "chrome.exe")
      for k in ("ProgramFiles", "LOCALAPPDATA")),
    shutil.which("google-chrome"), shutil.which("chromium")) if p and os.path.exists(p)), None)


def open_browser(case):
    if not sync_playwright or not CHROME:
        raise unittest.SkipTest("needs Chrome, and: pip install playwright")
    tool = sync_playwright().start()
    case.addClassCleanup(tool.stop)
    browser = tool.chromium.launch(executable_path=CHROME,
                                   args=["--no-sandbox", "--no-proxy-server",
                                         "--host-resolver-rules=MAP phone.test 127.0.0.1"])
    case.addClassCleanup(browser.close)
    return browser


# What can go wrong with a layout, measured in the page itself.
LAYOUT = """() => {
  const bad = [], w = innerWidth, d = document.documentElement;
  if (d.scrollWidth > w + 1) bad.push("the page is wider than the screen: " + d.scrollWidth);
  const seen = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width && r.height && s.visibility !== "hidden" && s.display !== "none" };
  for (const b of document.querySelectorAll("button, input, select, h1, h2, p")) {
    if (!seen(b) || b.closest("#line")) continue;
    const r = b.getBoundingClientRect();
    if (r.left < -1 || r.right > w + 1) bad.push("outside the screen: " + b.textContent.slice(0, 40));
  }
  for (const box of document.querySelectorAll("#stage #missed, #stage .fact")) if (seen(box) && getComputedStyle(box).position === "absolute") for (const e of document.querySelectorAll("#stage button, #stage .name, #stage .big")) {
    if (!seen(e)) continue;
    const a = box.getBoundingClientRect(), range = document.createRange();
    range.selectNodeContents(e);
    const r = e.tagName === "BUTTON" ? e.getBoundingClientRect() : range.getBoundingClientRect();
    if (r.left < a.right - 1 && r.right > a.left + 1 && r.top < a.bottom - 1 && r.bottom > a.top + 1)
      bad.push("under the missed songs: " + e.textContent.slice(0, 40));
  }
  return bad }"""


# Parts of the board that lie on top of each other.
OVERLAPS = """() => {
  const parts = [...document.querySelectorAll("#turn, #ask, #time, #disc, #stage button, .big, " +
      "#stage .name, .by, .say, #name input, #lineName, #line, #steal button, #foot button")]
    .filter(e => e.offsetParent && getComputedStyle(e).visibility !== "hidden" && e.textContent + e.tagName !== "DIV");
  const box = e => { if (/BUTTON|INPUT/.test(e.tagName) || e.id === "line") return e.getBoundingClientRect();
    const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect() };
  const out = [];
  parts.forEach((a, i) => parts.slice(i + 1).forEach(b => {
    const p = box(a), q = box(b);
    if (a.contains(b) || b.contains(a) || !p.width || !q.width) return;
    if (p.left < q.right - 2 && p.right > q.left + 2 && p.top < q.bottom - 2 && p.bottom > q.top + 2)
      out.push((a.id || a.className || a.textContent) + " / " + (b.id || b.className || b.textContent));
  }));
  return out }"""


class PageCase(ServerCase):
    @classmethod
    def setUpClass(cls):
        cls.browser = open_browser(cls)

    def setUp(self):
        super().setUp()
        self.errors = []
        self.silent_player()
        self.addCleanup(lambda: self.assertEqual(self.errors, [], "errors in the page"))

    def open(self, path, width, height):
        context = self.browser.new_context(viewport={"width": width, "height": height})
        self.addCleanup(context.close)
        page = context.new_page()
        page.set_default_timeout(4000)
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        name = "localhost" if path == "/" else "phone.test"  # like from another device
        page.goto("http://%s:%d%s" % (name, self.server.server_port, path))
        return page

    def tv(self, width=1440, height=780):
        page = self.open("/", width, height)
        page.wait_for_function("S !== undefined")
        return page

    def reach(self, page, selector):
        """Open what holds this: the menu, a panel from the menu, or Settings and its tab."""
        where = page.evaluate("""s => { const e = document.querySelector(s), sh = e && e.closest('.shade');
            return {shade: sh ? sh.id : null, open: sh ? !sh.hidden : true, menu: !!(e && e.closest('#menu')),
                    tab: sh ? [...sh.querySelectorAll('.tab')].indexOf(e.closest('.tab')) : -1} }""", selector)
        if where["menu"] and page.is_hidden("#menu"):
            page.click("#menuBtn")
        elif where["shade"] and not where["open"]:
            if where["shade"] == "settingsPanel":
                page.click("#changeSettings")
            else:
                page.click("#menuBtn")
                page.click("[data-open='%s']" % where["shade"])
        if where["tab"] >= 0:
            page.click("[data-tab='%d']" % where["tab"])

    def choose(self, page, id_, value):
        """Choose a setting, in the Settings panel if it is there (3.6.0 on), and close it."""
        shade = page.evaluate("(e => e && e.id)(document.getElementById(%r).closest('.shade'))" % id_)
        self.reach(page, "#" + id_)
        page.select_option("#" + id_, value)
        if shade == "settingsPanel":
            page.keyboard.press("Escape")

    def phone_page(self, team=None, width=390, height=780):
        page = self.open("/p?k=abc234", width, height)
        page.wait_for_function("started")
        if team:
            page.click('text="%s"' % team)
        return page

    def show(self, game, *pages):
        """Put the game in this state and let the pages fetch it."""
        self.g.GAME = game
        self.g.changed()
        self.update(*pages)

    def update(self, *pages):
        for page in pages:
            page.evaluate("() => window.refresh ? refresh() : poll()")
            page.wait_for_function("rev === %d || !document.body" % self.g.REV)

    def a_game(self, *teams, cards=0, missed=0, phase="guess", long=False, **changes):
        """Any situation, put together by hand."""
        g = self.g
        game = g.Game.new(self.settings(*teams, **dict({"sound": True, "goal": 20}, **changes)))
        if changes.get("game") == "points":
            return self.a_points_game(game, cards, phase, long)
        for t in game.d["teams"]:
            t["tokens"] = 2                # so that others can steal
        songs = sorted((s for s in g.SONGS.values() if s["id"] != game.d["song"]["id"]),
                       key=lambda s: s["year"])
        text = "Näin pitkä nimi ei mahdu mihinkään riville edes televisiossa, valitettavasti "
        songs = [dict(g.card(s), **({"title": text, "artist": text} if long else {})) for s in songs]
        if long:
            game.d["song"].update(title=text, artist=text)
        game.active["cards"] = songs[::max(1, len(songs) // max(1, cards))][:cards]
        game.active["missed"] = [{k: s[k] for k in ("artist", "title", "year")} | {"stolen": None}
                                 for s in songs[:missed]]
        if cards:
            game.d["gap"] = None
        if phase != "guess":
            game.lock({"artist": "x", "title": "y"}, time_up=True)
        if phase in ("revealed", "won") and game.d["phase"] == "steal":
            game.reveal({})
        if phase == "won":
            game.d["phase"] = "won"
            game.d["result"] = {"winner": game.d["turn"], "right": True, "bought": False}
            game.d["places"] = game.d["finished"] = [game.d["turn"]]
        return game

    def a_points_game(self, game, cards, phase, long):
        g, d = self.g, game.d
        songs = sorted((s for s in g.SONGS.values() if s["id"] != d["song"]["id"]),
                       key=lambda s: s["year"])
        text = "Näin pitkä nimi ei mahdu mihinkään riville edes televisiossa, valitettavasti "
        d["line"] = [dict(g.card(s), **({"title": text} if long else {}))
                     for s in songs[::max(1, len(songs) // max(1, cards))][:max(1, cards)]]
        for i, a in enumerate(d["answers"]):
            a.update(gap=i % (len(d["line"]) + 1), artist=text[:80] if long else d["song"]["artist"],
                     title="x", locked=i % 2 == 0)
        if phase == "won":
            d["number"] = d["settings"]["goal"]
        if phase in ("revealed", "won"):
            game.lock({}, time_up=True)
        return game
