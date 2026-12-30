
# ---------- a Mac: the Spotify app ----------
# Spotify's Mac app takes script commands: play a track by its id, pause, jump, and say what
# plays. Its search results are read the way a screen reader reads them (macOS accessibility):
# a song is a "Play ..." button followed by a link to the track, as on Windows, so the same
# spotify_rows() chooses among them. The chosen song is played by its id, and checked by it.
# Checked with spotify_mac_probe.py on macOS 26.6 with Spotify 1.3.

SPOTIFY_MAC = ("/Applications/Spotify.app", os.path.expanduser("~/Applications/Spotify.app"))
# Spotify shows its page to a reader only when started with this, a Chrome option: asking it
# while it runs is refused (tried in spotify_mac_probe.py --ask-test, 2026-12-30).
READABLE = "--force-renderer-accessibility"


class MacReader:
    """Reads an app's window with macOS's accessibility functions, called directly: thousands
    of elements in well under a second. The game's Terminal needs the Accessibility permission,
    the same one that clicking in Music needs."""

    def __init__(self):
        import ctypes
        import ctypes.util
        self.c = ctypes
        ax = ctypes.cdll.LoadLibrary(ctypes.util.find_library("ApplicationServices"))
        cf = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreFoundation"))
        P = ctypes.c_void_p
        for f, res, args in (
                (ax.AXUIElementCreateApplication, P, [ctypes.c_int]),
                (ax.AXUIElementCopyAttributeValue, ctypes.c_int, [P, P, ctypes.POINTER(P)]),
                (ax.AXUIElementSetAttributeValue, ctypes.c_int, [P, P, P]),
                (ax.AXIsProcessTrusted, ctypes.c_bool, []),
                (cf.CFStringCreateWithCString, P, [P, ctypes.c_char_p, ctypes.c_uint32]),
                (cf.CFStringGetCString, ctypes.c_bool, [P, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]),
                (cf.CFGetTypeID, ctypes.c_ulong, [P]), (cf.CFStringGetTypeID, ctypes.c_ulong, []),
                (cf.CFArrayGetTypeID, ctypes.c_ulong, []), (cf.CFURLGetTypeID, ctypes.c_ulong, []),
                (cf.CFArrayGetCount, ctypes.c_long, [P]),
                (cf.CFArrayGetValueAtIndex, P, [P, ctypes.c_long]),
                (cf.CFURLGetString, P, [P]), (cf.CFRelease, None, [P])):
            f.restype, f.argtypes = res, args
        self.ax, self.cf, self.names, self.asked = ax, cf, {}, set()

    def trusted(self):
        return bool(self.ax.AXIsProcessTrusted())

    def name(self, text):
        if text not in self.names:
            self.names[text] = self.cf.CFStringCreateWithCString(None, text.encode(), 0x08000100)
        return self.names[text]

    def text(self, ref):
        cf = self.cf
        if not ref:
            return ""
        kind = cf.CFGetTypeID(ref)
        if kind == cf.CFURLGetTypeID():
            ref, kind = cf.CFURLGetString(ref), cf.CFStringGetTypeID()
        if kind != cf.CFStringGetTypeID():
            return ""
        buf = self.c.create_string_buffer(2048)
        return buf.value.decode("utf-8", "replace") if cf.CFStringGetCString(
            ref, buf, 2048, 0x08000100) else ""

    def get(self, element, attribute):
        value = self.c.c_void_p()
        if self.ax.AXUIElementCopyAttributeValue(element, self.name(attribute),
                                                 self.c.byref(value)) != 0:
            return None
        return value.value

    def kids(self, ref):
        cf = self.cf
        if not ref or cf.CFGetTypeID(ref) != cf.CFArrayGetTypeID():
            return []
        return [cf.CFArrayGetValueAtIndex(ref, i) for i in range(cf.CFArrayGetCount(ref))]

    def ask_for_the_page(self, app, pid):
        """Chrome-based apps like Spotify show their page to a reader only when asked, once
        each time they start. Without it the window has no songs in it at all."""
        if pid in self.asked:
            return
        true = self.c.c_void_p.in_dll(self.cf, "kCFBooleanTrue")
        for name in ("AXManualAccessibility", "AXEnhancedUserInterface"):
            self.ax.AXUIElementSetAttributeValue(app, self.name(name), true)
        self.asked.add(pid)
        time.sleep(1.0)  # the page is built for the reader

    def items(self, pid, limit=6000, seconds=3.0):
        """[(kind, name, address, None)] of the windows, in reading order, as spotify_rows()
        reads them: BUTTON and LINK as on Windows, and 0 for everything else."""
        kinds = {"AXButton": BUTTON, "AXLink": LINK}
        app = self.ax.AXUIElementCreateApplication(pid)
        self.ask_for_the_page(app, pid)
        began, out = time.time(), []
        stack = [(w, 0) for w in self.kids(self.get(app, "AXWindows"))][::-1]
        while stack and len(out) < limit and time.time() - began < seconds:
            element, depth = stack.pop()
            name = (self.text(self.get(element, "AXDescription"))
                    or self.text(self.get(element, "AXTitle"))
                    or self.text(self.get(element, "AXValue")))
            out.append((kinds.get(self.text(self.get(element, "AXRole")), 0), name,
                        self.text(self.get(element, "AXURL")), None))
            if depth < 60:
                stack.extend((k, depth + 1) for k in self.kids(self.get(element, "AXChildren"))[::-1])
        return out


def osa(code, timeout=20):
    """Runs AppleScript; its answer, or RuntimeError."""
    try:
        done = subprocess.run(["osascript", "-e", code], capture_output=True, text=True,
                              timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Spotify didn't answer. Open it and try again.")
    if done.returncode:
        error = done.stderr.strip()
        if "-1743" in error or "not allowed" in error.lower():
            error = ("macOS blocked access to Spotify. Allow it in System Settings > Privacy & "
                     "Security > Automation, under Terminal.")
        raise RuntimeError(error)
    return done.stdout.strip()


def spotify_pid():
    """The running Spotify app's process number, or None."""
    try:
        done = subprocess.run(["pgrep", "-x", "Spotify"], capture_output=True, text=True,
                              timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return int(done.stdout.split()[0]) if done.stdout.split() else None


def started_with(pid):
    """How a process was started: its command line."""
    try:
        return subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True,
                              text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def start_spotify():
    subprocess.run(["open", "-a", "Spotify", "--args", READABLE], capture_output=True, timeout=30)


def search_words(query):
    """What Spotify is asked to search for: letters, numbers and spaces. An apostrophe, as in
    "It's My Life", left the search unopened; Spotify's search ignores such marks anyway."""
    return " ".join(re.findall(r"[^\W_]+", re.sub(r"['’]", "", query)))


def page_words(items, at_most=12):
    """The first texts on Spotify's page, to tell which page it shows."""
    words = []
    for kind, name, *_ in items:
        if name and name not in words and len(name) < 60:
            words.append(name)
        if len(words) >= at_most:
            break
    return " | ".join(words)


class MacSpotifyScreen:
    """Spotify's window: open a search, read what it shows, put it away."""

    def __init__(self, reader=None, run=None, pid=None, command=None, start=None):
        self.reader, self.run = reader, run or (lambda code, timeout=20: osa(code, timeout))
        self.pid = pid or (lambda: spotify_pid())
        self.command = command or (lambda pid: started_with(pid))
        self.start = start or (lambda: start_spotify())
        self.searched = False  # the first search of a game comes after a pause

    def readable(self):
        """Make sure that Spotify runs so that its search results can be read: started by
        Songster, or started again, once, if it runs without the option."""
        pid = self.pid()
        if pid and READABLE in self.command(pid):
            return
        if pid:
            log("spotify", "started again, so that its results can be read")
            try:
                self.run('tell application "Spotify" to quit')
            except RuntimeError:
                pass
            until = time.time() + 10
            while self.pid() and time.time() < until:
                time.sleep(0.3)
        self.start()
        until = time.time() + 20
        while time.time() < until:  # running, and its window has more than a frame
            time.sleep(0.5)
            pid = self.pid()
            if pid and self.reader and len(self.reader.items(pid, limit=300, seconds=1.0)) >= 100:
                return
        raise RuntimeError("Spotify didn't start. Open it, sign in, and try again.")

    def open(self, query):
        self.readable()
        self.run('tell application "Spotify" to activate')
        if not self.searched:  # Spotify coming to the front dropped the first search's link
            time.sleep(1.5)
            self.searched = True
        self.run('open location "spotify:search:%s"' % urllib.parse.quote(search_words(query), safe=""))

    def items(self):
        pid = self.pid()
        return self.reader.items(pid) if pid and self.reader else []

    def hide(self):
        self.run('tell application "System Events" to set visible of process "Spotify" to false')


class MacScripts:
    """What Curtain asks of a searcher's app: AppleScript, answered as (ok, text)."""

    def __init__(self, run=None):
        self.run = run or (lambda code, timeout=20: osa(code, timeout))

    def run_applescript(self, code):
        try:
            return True, self.run(code)
        except RuntimeError as e:
            return False, str(e)


class MacSpotifySearcher(SpotifySearcher):
    """Reads Spotify's results like on Windows; plays the chosen one by its id."""

    def __init__(self, screen=None, scripts=None):
        super().__init__(screen or MacSpotifyScreen())
        self.app = scripts or MacScripts()

    def look_up(self, query):
        """(did the search work?, results, what went wrong). The page has no name to wait
        for on a Mac: the results are fresh when they stay the same and aren't the last ones."""
        old = set()
        if query != self.asked:
            old = self.ids | {r["id"] for r in spotify_rows(self.screen.items())}
        self.asked = query
        try:
            self.screen.open(query)
        except RuntimeError as e:
            return False, [], str(e)
        began, empty, last, seen, tries, again = time.time(), None, None, 0, [], False
        while time.time() - began < 20:
            time.sleep(0.3)
            items = self.screen.items()
            seen = len(items)
            rows = spotify_rows(items)
            ids = [r["id"] for r in rows]
            tries.append("%d/%d/%d%s" % (seen, len(ids), len(old & set(ids)),
                                         "=" if ids and ids == last else ""))
            if ids and ids == last and 2 * len(old & set(ids)) < len(ids):
                self.ids = set(ids)
                return True, rows, ""
            empty = None if ids else empty or time.time()
            if empty and time.time() - empty > 5 and not again:
                # The first search after Spotify starts can come up empty for a while: open
                # it once more before it counts, or a song would be thought missing for good.
                log("spotify results", query, "none yet in %d elements: searching again" % seen,
                    "the page says: " + page_words(items))
                again, empty = True, None
                try:
                    self.screen.open(query)
                except RuntimeError as e:
                    return False, [], str(e)
                continue
            if empty and time.time() - empty > 5:
                log("spotify results", query, "none in a window of %d elements" % seen,
                    "the page says: " + page_words(items))
                return True, [], ""
            last = ids
        # Each reading: elements / songs / songs shared with the last search, "=" if the same
        # songs as the reading before. Tells what never settled.
        log("spotify results", query, "never settled: " + " ".join(tries[-12:]),
            "first: " + "; ".join(r["name"] for r in spotify_rows(self.screen.items())[:3]))
        return False, [], "Spotify didn't show the results. Check that it is open and signed in."

    def click(self, target):
        """Play the song by its id. "" when that song plays and moves."""
        self.label = (target["name"], target["artist"])
        try:
            PLAYER.app.play_id(target["id"])
        except RuntimeError as e:
            return str(e)
        if not self.started(target["name"]):
            return "The song didn't start (Spotify showed %s)." % self.seen
        if PLAYER.app.track_id() != target["id"]:
            return "Another song started (Spotify played %s)." % PLAYER.app.track_id()
        if (PLAYER.app.position() or 0) > 5:  # it was already half played: from the beginning
            PLAYER.app.seek(0)
        return ""

    def hide(self):
        try:
            self.screen.hide()
        except RuntimeError:
            pass


class MacSpotifyApp:
    """The Spotify app on a Mac, by AppleScript. Offers the same methods as MusicApp."""
    name = "Spotify"

    def __init__(self, run=None, reader=None, installed=None, pid=None, command=None, start=None):
        self.run = run or (lambda code, timeout=20: osa(code, timeout))
        self.reader, self.pid = reader, pid or (lambda: spotify_pid())
        self.command, self.start = command, start
        self.installed = installed or (lambda: any(os.path.isdir(p) for p in SPOTIFY_MAC))

    def tell(self, words, timeout=20):
        return self.run('tell application "Spotify" to ' + words, timeout=timeout)

    def number(self, words):
        try:
            return float(self.tell(words).replace(",", "."))
        except (RuntimeError, ValueError):
            return None

    def problem(self):
        return "" if self.installed() else (
            "Spotify isn't installed on this Mac. Install it from spotify.com and sign in.")

    def trouble(self):
        """What the players should do about Spotify, or None. "stops": sound can't work."""
        if self.problem():
            return {"text": self.problem(), "stops": True,
                    "link": "https://www.spotify.com/download/mac/", "name": "Get Spotify"}
        if not self.pid():
            return {"text": "Spotify isn't open. Open it and sign in.", "stops": True,
                    "link": "spotify:", "name": "Open Spotify"}
        return None

    def version(self):
        return self.tell("get version")

    def library(self, songs):
        return {}  # Spotify's songs are all searched for

    def play_track(self, track, playlist):
        raise RuntimeError("Spotify's songs are searched for: there is no library to play from.")

    def play_id(self, track_id):
        self.tell('play track "spotify:track:%s"' % track_id)

    def track_id(self):
        try:
            return self.tell("get id of current track").rsplit(":", 1)[-1]
        except RuntimeError:
            return ""

    def pause(self):
        self.tell("pause")

    def resume(self):
        self.tell("play")

    def duration(self):
        ms = self.number("get duration of current track")
        return ms / 1000 if ms else None  # Spotify tells milliseconds

    def position(self):
        return self.number("get player position")

    def seek(self, seconds):
        self.tell("set player position to %d" % seconds)

    def now_playing(self):
        return self.tell("get name of current track")

    def is_playing(self):
        return self.tell("get player state as text") == "playing"

    def searcher(self):
        reader = self.reader or MacReader()
        if not reader.trusted():
            raise RuntimeError("Terminal isn't allowed to read Spotify's window. Turn it on in "
                               "System Settings > Privacy & Security > Accessibility, then "
                               "restart the game.")
        return MacSpotifySearcher(MacSpotifyScreen(reader, self.run, self.pid, self.command, self.start),
                                  MacScripts(self.run))

    def cover(self, searcher, *text):
        return Curtain(searcher, *text)
