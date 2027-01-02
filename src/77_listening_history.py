# ---------- Music's "Use Listening History", on request ----------
# Songs that Songster plays go into the Apple Music account's Recently Played, Replay and
# recommendations, unless Music > Settings > General > "Use Listening History" is off.
# Decided with the user on 2027-01-02: Songster changes it only when the start page's button is
# pressed (it opens Music's Settings for a few seconds), never by itself at start or close.
# Found with dev/music_history_probe.py: System Events sees nothing inside that window, so it
# is read with macOS's accessibility functions, as Spotify's window is. The tick box has no
# identifier: it is known by its name, in the Mac's language. Its texts are never logged: the
# same window shows the account's e-mail address.

LISTENING_FILE = os.path.join(DATA, "listening_history.json")   # what was last seen: on or off
LISTENING_NAMES = ("Use Listening History",)   # Music's words; other languages aren't known yet
SETTINGS_TABS = ("General",)
LISTENING = {"busy": "", "error": "", "state": (read_json(LISTENING_FILE, {}) or {}).get("state", ""),
             "on_close": bool((read_json(LISTENING_FILE, {}) or {}).get("on_close")),
             "here": sys.platform == "darwin"}


class MusicSettings:
    """Music's Settings window, read and pressed with the accessibility functions."""

    def __init__(self, reader=None, run=None, wait=time.sleep):
        self.reader, self.run, self.wait = reader, run or self.osa, wait

    @staticmethod
    def osa(code):
        done = subprocess.run(["osascript", "-e", code], capture_output=True, text=True, timeout=20)
        if done.returncode:
            raise RuntimeError(done.stderr.strip())
        return done.stdout.strip()

    def ax(self):
        if self.reader is None:
            self.reader = SettingsReader()
        return self.reader

    def windows(self):
        pid = self.ax().pid("Music")
        return self.ax().windows(pid) if pid else []

    def open(self):
        """The rows of Music's Settings window, on its General tab."""
        self.run('tell application "Music" to activate')
        self.wait(1.0)
        before = {t for _, t in self.windows()}
        self.run('tell application "System Events" to keystroke "," using command down')
        window = None
        for _ in range(20):
            self.wait(0.5)
            new = [w for w in self.windows() if w[1] not in before]
            if new:
                window = new[0]
                break
        if not window:
            raise RuntimeError("Music's Settings didn't open")
        rows = self.ax().rows(window[0])
        if not self.box(rows):
            tab = next((r for r in rows if r[1] == "AXButton" and r[2] in SETTINGS_TABS), None)
            if tab:
                self.ax().press(tab[0])
                self.wait(1.0)
                window = next((w for w in self.windows() if w[1] not in before), window)
                rows = self.ax().rows(window[0])
        return window, rows

    @staticmethod
    def box(rows):
        return next((r for r in rows if r[1] == "AXCheckBox" and r[2] in LISTENING_NAMES), None)

    def close(self, rows, save):
        button = next((r for r in rows if r[1] == "AXButton" and r[2] == ("OK" if save else "Cancel")), None)
        if button:
            self.ax().press(button[0])
        else:
            self.run('tell application "System Events" to keystroke "w" using command down')
        self.wait(0.8)

    def read(self):
        """True (on) or False (off); RuntimeError if it can't be read."""
        front = self.front()
        try:
            window, rows = self.open()
            box = self.box(rows)
            self.close(rows, save=False)
            if not box:
                raise RuntimeError("the Use Listening History tick box wasn't found")
            return box[3] == "1"
        finally:
            self.back(front)

    def change(self, on):
        """Turns it on or off and reads it back: what it is now."""
        front = self.front()
        try:
            window, rows = self.open()
            box = self.box(rows)
            if not box:
                self.close(rows, save=False)
                raise RuntimeError("the Use Listening History tick box wasn't found")
            if (box[3] == "1") != on:
                self.ax().press(box[0])
                self.wait(0.5)
                rows = self.ax().rows(window[0])
            self.close(rows, save=True)
            window, rows = self.open()   # read back what Music kept
            box = self.box(rows)
            self.close(rows, save=False)
            if not box:
                raise RuntimeError("the Use Listening History tick box wasn't found again")
            return box[3] == "1"
        finally:
            self.back(front)

    def front(self):
        try:
            return self.run('tell application "System Events" to name of first process whose frontmost is true')
        except RuntimeError:
            return ""

    def back(self, front):
        if front and front != "Music":
            try:
                self.run('tell application "System Events" to set frontmost of process "%s" to true'
                         % front.replace('"', ""))
            except RuntimeError:
                pass


class SettingsReader(MacReader):
    """MacReader, with numbers read and elements pressed."""

    def __init__(self):
        super().__init__()
        c, P = self.c, self.c.c_void_p
        for f, res, args in ((self.ax.AXUIElementPerformAction, c.c_int, [P, P]),
                             (self.cf.CFNumberGetTypeID, c.c_ulong, []),
                             (self.cf.CFBooleanGetTypeID, c.c_ulong, []),
                             (self.cf.CFBooleanGetValue, c.c_bool, [P]),
                             (self.cf.CFNumberGetValue, c.c_bool, [P, c.c_int, P])):
            f.restype, f.argtypes = res, args

    @staticmethod
    def pid(name):
        done = subprocess.run(["pgrep", "-x", name], capture_output=True, text=True, timeout=10)
        return int(done.stdout.split()[0]) if done.stdout.split() else None

    def value(self, ref):
        cf = self.cf
        if ref and cf.CFGetTypeID(ref) == cf.CFNumberGetTypeID():
            n = self.c.c_longlong()
            return str(n.value) if cf.CFNumberGetValue(ref, 4, self.c.byref(n)) else ""
        if ref and cf.CFGetTypeID(ref) == cf.CFBooleanGetTypeID():
            return "1" if cf.CFBooleanGetValue(ref) else "0"
        return self.text(ref)

    def windows(self, pid):
        app = self.ax.AXUIElementCreateApplication(pid)
        return [(w, self.text(self.get(w, "AXTitle"))) for w in self.kids(self.get(app, "AXWindows"))]

    def rows(self, window):
        """[(element, role, title, value)] of one window (never Music's big library window)."""
        out, stack = [], [(window, 0)]
        while stack and len(out) < 2000:
            e, depth = stack.pop()
            out.append((e, self.text(self.get(e, "AXRole")), self.text(self.get(e, "AXTitle")),
                        self.value(self.get(e, "AXValue"))))
            if depth < 30:
                stack.extend((k, depth + 1) for k in self.kids(self.get(e, "AXChildren"))[::-1])
        return out

    def press(self, element):
        return self.ax.AXUIElementPerformAction(element, self.name("AXPress"))


SETTINGS = {"it": None}   # tests put a stand-in here


def history_info():
    """What the start page shows, or None where it doesn't apply (Windows, Spotify)."""
    if PLAYER.app.name == "Spotify":   # no such setting: the page says how it's done in Spotify
        return {"app": "Spotify"}
    if not LISTENING["here"] or PLAYER.app.name != "Music":
        return None
    return {"app": "Music", "state": LISTENING["state"], "busy": LISTENING["busy"], "error": LISTENING["error"],
            "clicking": PLAYER.clicker is not None, "on_close": LISTENING["on_close"]}


def save_listening():
    try:
        write_json(LISTENING_FILE, {"state": LISTENING["state"], "time": int(time.time()),
                                    "on_close": LISTENING["on_close"]})
    except OSError:
        pass


def history_on_close(on):
    """The Settings panel's choice: turn it back on when Songster closes from its menu."""
    if (history_info() or {}).get("app") != "Music":
        raise Oops("This is only for Apple Music on a Mac.")
    LISTENING["on_close"] = bool(on)
    save_listening()
    changed()


def history_back_on():
    """Close Songster (and Update now, going back): listening history back on first, when
    chosen and known to be off. The music is paused and no song search starts meanwhile.
    Closing the Terminal window, Ctrl + C or a crash can't do this."""
    if not (LISTENING["on_close"] and LISTENING["state"] == "off" and not LISTENING["busy"]
            and (history_info() or {}).get("app") == "Music" and PLAYER.clicker is not None):
        return
    PLAYER.closing = True
    PLAYER.stop_timer()
    got = PLAYER.busy.acquire(timeout=5)
    try:
        try:
            PLAYER.app.pause()
        except (RuntimeError, OSError):
            pass
        LISTENING.update(busy="on", error="")
        changed()
        change_history("on")
    finally:
        if got:
            PLAYER.busy.release()


def start_history(what):
    """The start page's Check, Turn off and Turn back on: in a thread, as the sound test."""
    if what not in ("check", "off", "on"):
        raise Oops("That didn't work. Reload the page and try again.")
    if (history_info() or {}).get("app") != "Music":
        raise Oops("This is only for Apple Music on a Mac.")
    if LISTENING["busy"]:
        raise Oops("Music's settings are being changed already.")
    if GAME and GAME.d["phase"] != "won":
        raise Oops("Finish or end the game first.")
    if HELP.get("sound", {}).get("busy"):
        raise Oops("Wait for the sound test to finish.")
    if PLAYER.clicker is None:
        raise Oops("Songster was started without --allow-clicking, so it can't open Music's "
                   "settings. Start it with Songster.command, or change it in Music > Settings > General.")
    LISTENING.update(busy=what, error="")
    changed()
    threading.Thread(target=change_history, args=(what,), daemon=True).start()


def change_history(what):
    """Reads or changes it, and says how it went; never stops Songster."""
    settings = SETTINGS["it"] or MusicSettings()
    try:
        on = settings.read() if what == "check" else settings.change(what == "on")
        LISTENING["state"] = "on" if on else "off"
        log("listening history", what, "->", LISTENING["state"])
        if what != "check" and on != (what == "on"):
            LISTENING["error"] = "Music didn't keep the change: do it in Music > Settings > General."
    except Exception as e:  # the start page says what to do
        LISTENING["state"] = "unknown"
        LISTENING["error"] = "Change it by hand in Music > Settings > General."
        log("listening history", what, "failed:", type(e).__name__, str(e)[:120])
    finally:
        save_listening()
        LISTENING["busy"] = ""
        changed()
