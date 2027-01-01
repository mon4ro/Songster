# ---------- the Music app ----------

SCAN = r"""
function run() {
  const music = Application('Music'), out = [], seen = {};
  function take(list, where) {
    const t = list.tracks, ids = t.persistentID();
    if (!ids.length) return;
    const n = t.name(), a = t.artist(), c = t.composer(), b = t.album(), d = t.duration();
    for (let i = 0; i < ids.length; i++) {
      if (seen[ids[i]]) continue;
      seen[ids[i]] = 1;
      out.push([ids[i], where, n[i], a[i], c[i], b[i], d[i]]);
    }
  }
  take(music.libraryPlaylists[0], '');
  const lists = music.userPlaylists();
  for (const p of lists) {
    try { if (!p.smart() && p.specialKind() === 'none') take(p, p.persistentID()); } catch (e) {}
  }
  return JSON.stringify(out);
}
"""

PLAY = """
on run argv
  set trackID to item 1 of argv
  set listID to item 2 of argv
  set startAt to (item 3 of argv) as integer
  tell application "Music"
    if listID is "" then
      set t to first track of library playlist 1 whose persistent ID is trackID
    else
      set t to first track of (first user playlist whose persistent ID is listID) whose persistent ID is trackID
    end if
    play t
    if startAt > 0 then
      try
        set player position to startAt
      end try
    end if
  end tell
end run
"""


class MusicApp:
    """The Music app on a Mac, by AppleScript. Every player app offers the same methods:
    version, problem, trouble, library, play_track, pause, resume, duration, position, seek,
    now_playing, is_playing, searcher and cover."""
    name = "Music"

    def script(self, code, *args, js=False, timeout=30):
        cmd = ["osascript"] + (["-l", "JavaScript"] if js else []) + ["-e", code] + list(args)
        try:
            done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise RuntimeError("The Music app didn't answer. Open it and try again.")
        if done.returncode:
            error = done.stderr.strip()
            if "-1743" in error or "not allowed" in error.lower():
                error = ("macOS blocked access to Music. Allow it in System Settings > "
                         "Privacy & Security > Automation, under Terminal.")
            raise RuntimeError(error)
        return done.stdout.strip()

    def tell(self, words):
        return self.script('tell application "Music" to ' + words)

    def number(self, words):
        try:
            return float(self.tell(words).replace(",", "."))  # Finnish decimal comma
        except (RuntimeError, ValueError):
            return None

    def version(self):
        return self.tell("get version")

    def problem(self):
        """Why sound can't work on this computer, or ""."""
        return "" if shutil.which("osascript") else "Sound needs a Mac with the Music app."

    def trouble(self):
        """What the players should do about the app before a game, or None."""
        return None  # Music comes with every Mac

    def library(self, songs):
        """{song id: (track, playlist, title, artist)} of the songs in your own library."""
        return match(songs, json.loads(self.script(SCAN, js=True, timeout=600)))

    def play_track(self, track, playlist):
        self.script(PLAY, track, playlist, "0")

    def pause(self):
        self.tell("pause")

    def resume(self):
        self.tell("play")

    def duration(self):
        return self.number("get duration of current track")

    def position(self):
        return self.number("get player position")

    def seek(self, seconds):
        self.tell("set player position to %d" % seconds)

    def now_playing(self):
        return self.tell("get name of current track")

    def is_playing(self):
        return "playing" in self.tell("get player state")

    def searcher(self):
        """What finds and starts songs that aren't in the library: here, clicking."""
        return Clicker()

    def cover(self, searcher, *text):
        """Hides the screen while the song is looked for, when everyone sees one screen."""
        return Curtain(searcher, *text)


class Player:
    """Plays songs in the Music app, one command at a time, in the background."""

    def __init__(self, app=None):
        self.app = app or MusicApp()  # the program that plays the music
        self.tracks = {}      # song id -> (track id, playlist id, title, artist): your library
        self.clicker = None   # finds and starts any other song, if you allow clicking
        self.setup_message = ""
        self.scanning = False
        self.state = "idle"   # idle, searching, playing, paused or error
        self.message = ""
        self.loaded = None    # the song that Music has ready
        self.wanted = None    # the song the game asked for last
        self.misses = []      # songs not found, in a row
        self.failures = 0     # songs that wouldn't start, in a row
        self.timer = None
        self.found = (None, [])  # the next song's search results, on Music's screen now
        self.asked = 0.0      # when the game asked for the song
        self.commands = queue.Queue()
        self.guard = threading.Lock()
        self.busy = threading.Lock()  # held while a command is carried out
        self.closing = False          # Songster is stopping: no more commands

    def can_play(self, song_id):
        return song_id in self.tracks or (self.clicker is not None and song_id not in MISSING)

    # The app's own commands, for mac_check.py and the tests.
    def script(self, code, *args, js=False, timeout=30):
        return self.app.script(code, *args, js=js, timeout=timeout)

    def tell(self, words):
        return self.app.tell(words)

    def number(self, words):
        return self.app.number(words)

    def scan(self, songs):
        """Which songs are in the library? Those start faster, without clicking."""
        if self.app.problem():
            self.setup_message = self.app.problem()
            return
        with self.guard:
            if self.scanning:
                return
            self.scanning = True
        try:
            self.tracks = self.app.library(songs)
            self.setup_message = ""
        except (RuntimeError, ValueError) as e:
            self.setup_message = str(e)
        self.scanning = False
        changed()

    # Called by the game; these return at once.

    def start(self, song, settings):
        self.wanted, self.asked = song["id"], time.time()
        self.set("searching")
        self.commands.put(("start", song, settings))

    def prepare(self, song, settings, answer):
        """Search for the next song while the players look at this answer."""
        if self.clicker and song["id"] not in self.tracks:
            self.commands.put(("prepare", song, settings, answer))

    def order(self, *command):
        self.commands.put(command)

    # Everything below runs in the background thread.

    def set(self, state, message=""):
        self.state, self.message = state, message
        changed()

    def work(self):
        while True:
            command = self.commands.get()
            with self.busy:
                self.obey(command)

    def obey(self, command):
        if self.closing:
            return
        try:
            getattr(self, "do_" + command[0])(*command[1:])
        except Exception as e:  # a failed song must never stop the game
            self.set("error", str(e) or repr(e))

    def do_start(self, song, settings):
        if song["id"] != self.wanted:  # the game has moved on already
            return self.moved_on()
        self.stop_timer()
        self.loaded = None
        ready = self.found[1] if self.found[0] == song["id"] else []
        self.found = (None, [])
        if song["id"] in self.tracks:
            track, playlist, *label = self.tracks[song["id"]]
            self.app.play_track(track, playlist)
        elif self.clicker:
            self.app.pause()
            one = settings["screens"] == 1
            with self.app.cover(self.clicker, next_player(song)) if one else contextlib.nullcontext():
                began = time.time()
                found, problem = self.clicker.play_found(ready), ""
                if not found:
                    ready = []
                    found, problem = self.clicker.play(song, began + 15)
                if found and problem and time.time() - began < 13:  # one more try
                    found, problem = self.clicker.play(song, began + 15)
            if song["id"] != self.wanted:
                self.app.pause()
                return self.moved_on()
            if not found:
                self.app.pause()
                self.misses.append(song["id"])
                if len(self.misses) < 5:
                    return replace_missing(song["id"], problem)
                self.forgive()
                raise RuntimeError("Five songs in a row weren't found. Check that %s is "
                                   "signed in and online, then try again." % self.app.name)
            if problem:  # it is in Apple Music, but wouldn't start: play something else
                self.app.pause()
                self.failures += 1
                if self.failures < 3:
                    return replace_missing(song["id"], problem, remember=False)
                self.failures = 0
                raise RuntimeError("Three songs in a row wouldn't start. " + problem)
            label = self.clicker.label
        else:
            raise RuntimeError("This song isn't in your %s library." % self.app.name)
        self.misses, self.failures = [], 0
        self.loaded = song["id"]
        if settings["start"] == "middle":
            self.app.seek((self.app.duration() or 180) * 0.35)
        log("playing", song["id"], "%.1f s" % (time.time() - self.asked),
            "found in advance" if ready else "")
        song_started(song["id"], self.playing(), *label)

    def do_prepare(self, song, settings, answer):
        for _ in range(3):
            if not is_queued(song["id"]) or song["id"] in self.tracks:
                return
            if settings["screens"] == 1:  # let everyone see the answer first
                until = time.time() + 5 * SPEED
                while time.time() < until:
                    time.sleep(0.2)
                    if not is_queued(song["id"]):
                        return
                with self.app.cover(self.clicker, *answer):
                    options, problem = self.clicker.find(song)
            else:
                options, problem = self.clicker.find(song)
            if options:
                self.misses, self.found = [], (song["id"], options)
                return
            if problem != "not found":
                return  # the search failed: it is tried again when the song's turn comes
            self.misses.append(song["id"])
            if len(self.misses) >= 5:
                return self.forgive()
            song = replace_queued(song["id"], problem)
            if not song:
                return

    def forgive(self):
        """So many missing songs in a row can't be true: don't blame the songs."""
        for i in self.misses:
            MISSING.pop(i, None)
        write_json(MISSING_FILE, MISSING)
        self.misses = []

    def moved_on(self):
        if self.wanted is None:
            self.set("idle")

    def playing(self):
        """Stop just before the end, or Music would go on to another song."""
        length = self.app.duration() or 180
        left = max(1, length - (self.app.position() or 0) - 2)
        self.stop_timer()
        self.timer = threading.Timer(left, self.order, ("pause",))
        self.timer.daemon = True
        self.timer.start()
        self.set("playing")
        return left

    def close(self):
        """Ctrl + C: the music stops, and no command still waiting starts it again."""
        self.closing = True
        self.stop_timer()
        self.busy.acquire(timeout=5)  # one under way may finish first, but not for long
        self.app.pause()

    def stop_timer(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None

    def do_pause(self):
        self.stop_timer()
        self.app.pause()
        if self.state == "playing":
            self.set("paused")

    def do_resume(self):
        if self.loaded and self.loaded == self.wanted:
            self.app.resume()
            self.playing()

    def do_move(self, seconds):
        """Jump ahead, or back to the start when seconds is 0."""
        if not self.loaded or self.loaded != self.wanted:
            return
        length = self.app.duration() or 180
        now = self.app.position() or 0
        self.app.seek(0 if not seconds else (now + seconds) % max(1, length - 20))
        self.app.resume()
        self.playing()


# ---------- songs outside the library: search and click in Music ----------

SONG_WORDS = {"song", "kappale", "låt"}  # Music's label in English, Finnish, Swedish
OTHER_VERSION = re.compile(r"\b(live|mix|remix|edit|edition|karaoke|instrumental|acoustic|demo|"
                           r"cover|tribute|rerecorded|re-recorded|unreleased|update|sped|slowed|"
                           r"tv size|version|ver|orchestra)\b|\(\d{4}\)", re.I)

# Whole numbers only: with Finnish settings macOS writes 512.5 as "512,5".
CENTER = """
                            set {x, y} to position of %s
                            set {w, h} to size of %s
                            set cx to (x + w / 2) div 1
                            set cy to (y + h / 2) div 1
                            return (cx as text) & "|" & (cy as text) & "|" & d"""


FRONT = 'tell application "System Events" to name of first process whose frontmost is true'

CURTAIN = r"""
ObjC.import('AppKit');
function run(argv) {
  const app = $.NSApplication.sharedApplication;
  app.setActivationPolicy(1);  // no Dock icon, and it never takes the focus
  const colour = (r, g, b) => $.NSColor.colorWithSRGBRedGreenBlueAlpha(r / 255, g / 255, b / 255, 1);
  const windows = [], screens = $.NSScreen.screens;
  for (let i = 0; i < screens.count; i++) {
    const f = screens.objectAtIndex(i).frame;
    const w = $.NSWindow.alloc.initWithContentRectStyleMaskBackingDefer(f, 0, 2, false);
    w.level = 1000;               // above every other window
    w.ignoresMouseEvents = true;  // clicks go through to Music underneath
    w.collectionBehavior = 1 | 16 | 256;  // on every desktop, also over full screen
    w.backgroundColor = colour(34, 28, 43);
    const add = (text, size, y, c, bold) => {
      const t = $.NSTextField.labelWithString(text);
      t.font = bold ? $.NSFont.boldSystemFontOfSize(size) : $.NSFont.systemFontOfSize(size);
      t.textColor = c;
      t.alignment = 1;  // centred
      t.frame = $.NSMakeRect(0, f.size.height * y, f.size.width, size * 1.5);
      w.contentView.addSubview(t);
    };
    add(argv[0], 54, 0.52, colour(246, 240, 230), true);
    add(argv[1], 26, 0.44, colour(191, 178, 198), false);
    w.orderFrontRegardless;
    windows.push(w);
  }
  $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(30));
}
"""


class Curtain:
    """One screen only: hides Music, and so the song's title, while the game searches."""

    def __init__(self, clicker, title, text="Finding the next song..."):
        self.clicker, self.texts = clicker, [title, text]

    def __enter__(self):
        ok, front = self.clicker.app.run_applescript(FRONT)
        self.front = front.strip() if ok and '"' not in front else ""
        self.process = subprocess.Popen(
            ["osascript", "-l", "JavaScript", "-e", CURTAIN] + self.texts,
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        time.sleep(0.6)
        if self.process.poll() is not None:
            log("curtain failed", self.process.stderr.read().decode(errors="replace").strip())
        return self

    def __exit__(self, *error):
        self.clicker.hide()
        if self.front and self.front != "Music":
            self.clicker.app.run_applescript('tell application "System Events" to set frontmost '
                                             'of process "%s" to true' % self.front)
        time.sleep(0.4)
        self.process.terminate()  # lift the curtain when the game is in front again


class Clicker:
    """Uses the click functions of applemusic-mcp (MIT licence), Music app only."""

    def __init__(self):
        if sys.version_info < (3, 10):
            raise RuntimeError("Clicking needs Python 3.10 or newer. Start the game with "
                               "python3.13, like the playback test.")
        os.environ["APPLEMUSIC_LEVEL"] = "music"  # no logins, no network
        os.environ["APPLEMUSIC_ALLOW_UI"] = "1"   # you allowed it with --allow-clicking
        sys.path.insert(0, os.path.join(HERE, "lib"))
        try:
            from applemusic_mcp import applescript, macperms
        except ImportError:
            raise RuntimeError("The lib folder is missing. Run ./setup_wizard.command in the "
                               "game's folder once.")
        self.app = applescript
        self.label = ("", "")  # how Music names the song that was clicked
        if macperms.accessibility() is False:
            raise RuntimeError("Terminal isn't allowed to click. Turn it on in System Settings > "
                               "Privacy & Security > %s, then restart the game."
                               % macperms.ui_permission())

    def look_up(self, query):
        """(did the search work?, results, what went wrong)"""
        ok, results, why = self.app.ui_search_catalog(self.typeable(query))
        return ok, self.settled(results) if ok else [], why

    def find(self, song):
        """(the results that are this song, best first; what went wrong or "")"""
        title, options, results = plain_title(song["title"]), [], []
        queries = [song["artist"] + " " + title]
        if song["genre"] == FILM:
            film = title.split(": ")[0]
            queries = ["%s %s" % (song["artist"], song["track"])
                       + (" " + film) * (not words(film) <= words(song["track"]))]
        if song["genre"] == KIDS and " " in title:  # not on Apple Music? Then by anyone.
            queries.append(title + " lastenlaulu")
        if song["genre"] == ANIME and song["also_titles"]:  # by the name Music gives it
            queries.append(song["artist"] + " " + plain_title(song["also_titles"][0]))
        for n, query in enumerate(queries):
            ok, results, why = self.look_up(query)
            if not ok:
                log("search failed", song["id"], why)
                return [], "Couldn't search in %s: %s" % (PLAYER.app.name, why)
            options = self.matches(results, song, any_artist=n > 0)
            if options:
                break
        if not options:
            log("not found", song["id"], "results: " + "; ".join(
                "%s [%s]" % (r["name"], " / ".join(self.kind_and_artist(r))) for r in results[:8]))
        return options, "" if options else "not found"

    def play(self, song, until=float("inf")):
        """(found in Apple Music?, what went wrong or "")"""
        options, problem = self.find(song)
        if not options:
            return problem != "not found", problem
        until = min(until, time.time() + 12)  # the curtain lasts only 30 s
        for target in options[:3]:  # often the same song on several albums
            if time.time() > until:
                break
            problem = self.click(target)
            if not problem:
                break
            log("click failed", song["id"], "row %d: %s" % (target["index"], target["name"]), problem)
        return True, problem

    def play_found(self, options):
        """Click a song that was searched for in advance, if it is still on the screen."""
        return bool(options) and not self.click(options[0])

    def settled(self, results):
        """Wait until Music has stopped adding and moving search results."""
        for _ in range(5):
            time.sleep(0.35)
            ok, raw = self.app._wait_for_top_results()
            latest = self.app._parse_top_results(raw) if ok and raw else results
            if [r["name"] for r in latest] == [r["name"] for r in results]:
                return latest
            results = latest
        return results

    @staticmethod
    def typeable(text):
        """Keep Finnish letters; drop accents that the keyboard may lack."""
        out = []
        for c in text.replace("’", "'").replace("‐", "-"):
            if c.lower() not in "åäö":
                c = "".join(x for x in unicodedata.normalize("NFKD", c)
                            if not unicodedata.combining(x))
            out.append(c)
        return "".join(out)

    @staticmethod
    def kind_and_artist(result):
        """Music labels a row like "Song · Rick Astley", with varying spaces."""
        label = "%s · %s" % (result["type"], result.get("artist", ""))
        label = "".join(c for c in label if unicodedata.category(c) != "Cf")
        # Music 1.7 adds the lyrics that matched: "Bon Jovi, Lyrics: “It's my life”".
        label = re.sub(r",\s*[^,]*:\s*[“\"].*$", "", label)
        parts = [p.strip(" ,\ufffc") for p in re.split(r"\s*[·•∙‧・]\s*", label)]
        parts = [p for p in parts if p] + ["", ""]
        return parts[0], parts[1]

    def matches(self, results, song, any_artist=False):
        """The results that are this song, best first."""
        options = []
        for order, r in enumerate(results):
            kind, theirs = self.kind_and_artist(r)
            if kind.casefold() not in SONG_WORDS or not theirs:
                continue
            if song["genre"] == "classical":  # listed under the performer
                if not work_words(song)[1] <= words(r["name"]):
                    continue
            elif song["genre"] == FILM:
                if not is_film_piece(song, r["name"], theirs):
                    continue
            elif song["genre"] == ANIME:  # Music names many of them its own way
                titles = {plain(n) for n in [song["title"]] + song["also_titles"]}
                artists = [a for a in map(short_name, [song["artist"]] + song["also_artists"]) if a]
                b = short_name(theirs)
                if plain(r["name"]) not in titles or not any(a in b or b in a for a in artists):
                    continue
            else:
                a, b = short_name(song["artist"]), short_name(theirs)
                if (plain(r["name"]) != plain(song["title"])
                        or not (a in b or b in a
                                or any_artist and not OTHER_VERSION.search(theirs))):
                    continue
            other = bool(OTHER_VERSION.search(r["name"])) and not OTHER_VERSION.search(song["title"])
            name = song.get("track") or song["title"]
            options.append((other, r["name"].casefold() != name.casefold(), order, r))
        options.sort(key=lambda o: o[:3])  # a live version only if there is nothing better
        return [o[3] for o in options if o[0] == options[0][0]]

    def ask_row(self, number, body):
        ok, text = self.app.run_applescript("""
tell application "System Events"
    tell process "Music"
        set topResults to list 1 of list 1 of %s
        set idx to 0
        repeat with e in (every UI element of topResults)
            try
                if (class of e as text) is "UI element" then
                    set d to description of e
                    if d is not "Top Results" and d is not "group" then
                        set idx to idx + 1
                        if idx is %d then
%s
                        end if
                    end if
                end if
            end try
        end repeat
        return "NOT_FOUND"
    end tell
end tell""" % (self.app._SCROLL_AREA, number, body))
        spot = re.fullmatch(r"\s*(-?\d+)\|(-?\d+)\|(.*)", text or "", re.S)
        return (int(spot[1]), int(spot[2]), spot[3]) if ok and spot else None

    def click(self, target):
        """Point at the result, wait for its Play button, click. "" when it plays."""
        app, number = self.app, target["index"]
        self.label = (target["name"], self.kind_and_artist(target)[1])
        if target.get("id"):  # macOS 27 shows cards: press the card by its Apple Music id
            pressed, why = app._play_search_card(target)
            if self.started(target["name"]):
                return ""
            return "The song didn't start (%s; Music showed %s)." % (why, self.seen)
        ok, front = app.run_applescript(FRONT)
        if not ok or front.strip() != "Music":  # it takes a second, so only when needed
            app._ensure_music_frontmost()
        row = self.ask_row(number, CENTER % ("e", "e"))
        if not row:
            return "Couldn't find the song's place on the screen."
        if not plain(row[2]).startswith(plain(target["name"])):  # may go on "..., Song · Artist"
            return "The search results moved."
        button = None
        for _ in range(3):
            app._hover_with_nudge(*row[:2])
            until = time.time() + 1.2
            while not button and time.time() < until:
                time.sleep(0.1)
                button = self.ask_row(number, CENTER % ("checkbox 1 of e", "checkbox 1 of e"))
            if button:
                break
        if button:
            sent = app._jxa_mouse_click(*button[:2])
        else:  # some rows show no Play button, but a double-click plays them
            sent = app._jxa_mouse_double_click(*row[:2])
        if not sent:
            return "The click didn't go through."
        if self.started(target["name"]):
            return ""
        if not button:
            return "Music didn't show a Play button."
        return "The song didn't start (Music showed %s)." % self.seen

    def started(self, name):
        """Is this song playing, and moving forward? A track that Apple Music can't stream
        here stays at 0:00, though Music says that it plays."""
        until, first = time.time() + 6, None
        self.seen = "nothing"  # what Music showed, for the log when it didn't start
        while time.time() < until:
            time.sleep(0.25)
            try:
                now, on = PLAYER.app.now_playing(), PLAYER.app.is_playing()
                self.seen = "%r, %s" % (now, "playing" if on else "not playing")
                if plain(name) in plain(now) and on:
                    at = PLAYER.app.position()
                    self.seen += ", at %s s" % at
                    if at is None:
                        return True  # Music doesn't say: trust the state, as before
                    if first is not None and at > first:
                        return True
                    first = at if first is None else first
            except RuntimeError:
                pass  # nothing is loaded yet
        return False

    def hide(self):
        """One screen only: put Music away so that it doesn't show the title."""
        self.app.run_applescript('tell application "System Events" to '
                                 'set visible of process "Music" to false')


def plain_title(title):
    """Search text without "(2011 Remaster)" and the like."""
    return re.sub(r"\s[(\[].*$", "", title) or title


def next_player(song):
    with LOCK:
        return GAME.on_stage() if GAME and GAME.d["song"]["id"] == song["id"] else "Songster"


def queue_next():
    """The answer is on the screen: choose the next song now and look for it."""
    d = GAME.d if GAME else None
    if (not d or d["phase"] != "revealed" or d.get("queued") or not d["settings"]["sound"]
            or d["settings"]["screens"] == 1 and time.time() - PHONE_SEEN > 15):
        return  # one screen and no phones: a cover would only hide the buttons
    try:
        d["queued"] = GAME.draw()
    except Oops:
        return  # said when they ask for the next song
    song = d["song"]
    PLAYER.prepare(d["queued"], d["settings"], [
        "%d" % song["year"], "%s \u2013 %s" % (song["artist"], song["title"])])


def is_queued(song_id):
    with LOCK:
        return bool(GAME) and (GAME.d.get("queued") or {}).get("id") == song_id


def replace_queued(song_id, reason):
    """Apple Music doesn't have the next song: choose another before anyone notices."""
    with LOCK:
        MISSING[song_id] = reason
        write_json(MISSING_FILE, MISSING)
        if not is_queued(song_id):
            return None
        try:
            GAME.d["queued"] = GAME.draw()
        except Oops:
            GAME.d["queued"] = None
        write_json(SAVE_FILE, GAME.d)
        return GAME.d["queued"]


def replace_missing(song_id, reason, remember=True):
    """The song can't be played: draw another. Remember it if Apple Music doesn't have it."""
    global GAME
    with LOCK:
        if remember:
            MISSING[song_id] = reason
            write_json(MISSING_FILE, MISSING)
        if not GAME or GAME.d["phase"] != "guess" or GAME.d["song"]["id"] != song_id:
            return
        trial = open_game(copy.deepcopy(GAME.d))
        try:
            trial.next_song()
        except Oops as e:
            PLAYER.set("error", str(e))
            return
        trial.d["round"] = GAME.d["round"]  # same turn: nobody heard the other song
        trial.d["paused"] = GAME.d.get("paused")
        GAME = trial
        record("missing", GAME)
        write_json(SAVE_FILE, GAME.d)
        PLAYER.start(GAME.d["song"], GAME.d["settings"])


UNWANTED = re.compile(r"\b(live|karaoke|remix|tribute|cover|instrumental|demo|acoustic)\b", re.I)


def work_words(song):
    """What a recording of a classical work must mention."""
    name = song["artist"].split()
    surname = words(name[-2] if name[-1] in ("I", "II") else name[-1])
    return surname, words(song["title"].split(": ")[-1]) - {"the", "a", "in", "no", "of", "op"}


def is_film_piece(song, name, artist):
    """Is this the piece from the film, by its composer?"""
    need = words(song["track"]) - {"the", "a", "of", "from", "theme", "in"}
    composer = [words(n) for n in [song["artist"].split()[-1]] + song["also_artists"][1:]]
    return (need or words(song["track"])) <= words(name) and any(
        c <= words(artist) for c in composer)


def match(songs, rows):
    """Find each song among the library tracks."""
    by_title = {}
    for r in rows:
        by_title.setdefault(short_name(r[2]), []).append(r)
    found = {}

    for s in songs.values():
        options = []
        if s["genre"] == "classical":
            surname, need = work_words(s)
            for r in rows:
                if need <= words(r[2]) and surname & (words(r[4]) | words(r[3]) | words(r[2])):
                    options.append(r)
        elif s["genre"] == FILM:
            options = [r for r in rows if is_film_piece(s, r[2], r[3])]
        else:
            artist = short_name(s["artist"])
            for r in by_title.get(short_name(s["title"]), []):
                theirs = short_name(r[3])
                if theirs and (artist in theirs or theirs in artist):
                    options.append(r)
        if options:
            wanted = (s.get("track") or s["title"]).casefold()
            best = min(options, key=lambda r: (
                bool(UNWANTED.search("%s %s" % (r[2], r[5]))) and not UNWANTED.search(wanted),
                r[2].casefold() != wanted, len(r[2])))
            found[s["id"]] = (best[0], best[1], best[2], best[3])
    return found


