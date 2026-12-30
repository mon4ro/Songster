
# ---------- Windows: the Spotify app ----------
# Songster uses the Spotify app the way a person would: it opens a search, looks at the
# results and presses the Play button of the right one. The button is pressed through
# Windows' accessibility functions (UI Automation), so the mouse and keyboard stay free.
# Pausing, jumping and what is playing go through Windows' own media controls.

NO_SOUND = ("Until then, play with titles shown: More settings > Play with > "
            "Titles shown, no sound.")
BUTTON, LINK = 50000, 50005  # what UI Automation calls them


def use_lib():
    """The packages that the setup wizard put in the lib folder."""
    path = os.path.join(HERE, "lib")
    if path not in sys.path:
        sys.path.insert(0, path)


def spotify_windows():
    """[(window, title, is it shown?)] of the desktop app. A web player isn't among them."""
    import ctypes
    from ctypes import wintypes
    user, kernel = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    found, programs = [], {}

    def program(pid):
        process = kernel.OpenProcess(0x1000, False, pid)  # only its name may be asked
        if not process:
            return ""
        path, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        ok = kernel.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size))
        kernel.CloseHandle(process)
        return path.value.lower() if ok else ""

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        window, pid = wintypes.HWND(hwnd), wintypes.DWORD()
        user.GetWindowThreadProcessId(window, ctypes.byref(pid))
        if pid.value not in programs:
            programs[pid.value] = program(pid.value)
        if programs[pid.value].endswith("\\spotify.exe"):
            title = ctypes.create_unicode_buffer(512)
            user.GetWindowTextW(window, title, 512)
            found.append((hwnd, title.value, bool(user.IsWindowVisible(window))))
        return True
    user.EnumWindows(each, 0)
    return found


def spotify_installed():
    """From spotify.com or from the Microsoft Store."""
    places = (("APPDATA", "Spotify"), ("LOCALAPPDATA", "Microsoft", "WindowsApps"))
    # lexists: the Store's Spotify.exe is a special link that exists() can't follow.
    return any(os.path.lexists(os.path.join(os.environ.get(place, ""), *folders, "Spotify.exe"))
               for place, *folders in places)


class SpotifyMedia:
    """Windows' media controls for Spotify: what plays, where it is, pause and jump."""

    async def session(self):
        from winrt.windows.media.control import \
            GlobalSystemMediaTransportControlsSessionManager as Manager
        manager = await Manager.request_async()
        for s in manager.get_sessions():
            if "spotify" in s.source_app_user_model_id.lower():
                return s
        return None

    def run(self, work):
        use_lib()
        import asyncio

        async def limited():
            return await asyncio.wait_for(work(), 5)
        try:
            return asyncio.run(limited())
        except ImportError:
            raise RuntimeError("Sound needs a part that isn't installed. Run setup_wizard.bat.")
        except (OSError, asyncio.TimeoutError) as e:
            raise RuntimeError("Windows couldn't reach Spotify (%s). Open Spotify and try again."
                               % (str(e) or "no answer"))

    def state(self):
        """What Spotify has ready, or None. "age": how old Windows' position is, in seconds."""
        async def work():
            s = await self.session()
            if s is None:
                return None
            info, line = await s.try_get_media_properties_async(), s.get_timeline_properties()
            return {"title": info.title or "", "artist": info.artist or "",
                    "playing": int(s.get_playback_info().playback_status) == 4,
                    "position": line.position.total_seconds(),
                    "length": line.end_time.total_seconds(),
                    "age": time.time() - line.last_updated_time.timestamp()}
        return self.run(work)

    def command(self, name, *args):
        """pause, play or change_playback_position. Did Spotify take it?"""
        async def work():
            s = await self.session()
            return bool(s and await getattr(s, "try_%s_async" % name)(*args))
        return self.run(work)


class SpotifyScreen:
    """Spotify's window, read and pressed through UI Automation. Used by one thread only."""

    def __init__(self):
        self.uia, self.broken = None, (OSError, ValueError)

    def connect(self):
        use_lib()
        import comtypes
        import comtypes.client
        comtypes.CoInitialize()
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as U
        self.U, self.broken = U, (comtypes.COMError, OSError, ValueError)
        self.uia = comtypes.CoCreateInstance(U.CUIAutomation._reg_clsid_,
                                             interface=U.IUIAutomation)
        kinds = [self.uia.CreatePropertyCondition(30003, k)  # the type of a control:
                 for k in (BUTTON, LINK, 50026, 50020, 50029)]  # also group, text, data item
        self.wanted = functools.reduce(self.uia.CreateOrCondition, kinds)
        self.details = self.uia.CreateCacheRequest()
        for p in (30003, 30005, 30045):  # its type, its name and its value (a link's address)
            self.details.AddProperty(p)

    def window(self):
        """Spotify's main window, or None."""
        return next((w for w, title, shown in spotify_windows() if shown and title), None)

    def open(self, query):
        """Show the search results for this. Opens Spotify too, if it is closed."""
        os.startfile("spotify:search:" + urllib.parse.quote(query, safe=""))

    def items(self):
        """[(type, name, address, the thing itself)] in the order of the page."""
        if self.uia is None:
            self.connect()
        window = self.window()
        if not window:
            return []
        try:
            found = self.uia.ElementFromHandle(window).FindAllBuildCache(
                4, self.wanted, self.details)  # 4: everything inside
            things = [found.GetElement(i) for i in range(found.Length)]
            return [(t.CachedControlType, t.CachedName or "",
                     t.GetCachedPropertyValue(30045) or "", t) for t in things]
        except self.broken:  # the page changed while it was read
            return []

    def press(self, thing):
        try:
            thing.GetCurrentPattern(10000).QueryInterface(
                self.U.IUIAutomationInvokePattern).Invoke()
        except self.broken:  # it has gone
            raise RuntimeError("The search results changed.")

    def hide(self):
        import ctypes
        window = self.window()
        if window:
            ctypes.windll.user32.ShowWindow(ctypes.c_void_p(window), 6)  # minimise

    def front(self):
        """The window that is in front now."""
        import ctypes
        ctypes.windll.user32.GetForegroundWindow.restype = ctypes.c_void_p
        return ctypes.windll.user32.GetForegroundWindow()

    def bring(self, window):
        import ctypes
        ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(window))


VERSION_END = re.compile(OTHER_VERSION.pattern + r"|\b(remaster(ed)?|from|feat|mono|stereo|single)\b",
                         re.I)


def as_in_music(name):
    """Spotify's "Levels - Radio Edit" the way Music writes it: "Levels (Radio Edit)"."""
    start, dash, end = name.partition(" - ")
    return "%s (%s)" % (start, end) if dash and VERSION_END.search(end) else name


def spotify_rows(items):
    """The songs among the search results. Told apart by their links and the order of things,
    never by words, because Spotify may be in any language: a row has a Play button named
    after the song, a link to the song and links to its artists."""
    rows, button, row = [], None, None
    for kind, name, address, thing in items:
        if kind == BUTTON:
            button, row = (name, thing), None
        elif kind == LINK and "/track/" in address:
            row = None
            if button and name and name in button[0]:
                row = {"name": name, "type": "Song", "artists": [], "video": False,
                       "id": address.split("/track/")[1].split("?")[0], "press": button[1],
                       "before": button[0].split(name)[0]}  # "Play ", or "More options for "
                rows.append(row)
            button = None
        elif kind == LINK and "/artist/" in address and row:
            row["artists"].append(name)
        elif kind != LINK and row and row["artists"]:  # "Song", "Music video"
            row["video"] |= "video" in name.replace(row["name"], "").casefold()
    before = [r["before"] for r in rows]
    rows = [r for r in rows if r["before"] == max(before, key=before.count)]
    rows.sort(key=lambda r: r["video"])  # a video only if there is nothing better
    for n, r in enumerate(rows, 1):
        r.update(index=n, name=as_in_music(r["name"]), artist=", ".join(r["artists"]))
    return rows


class SpotifySearcher(Clicker):
    """Chooses among the results by the same rules as in Music; only the hands differ."""

    def __init__(self, screen=None):
        self.screen, self.label = screen or SpotifyScreen(), ("", "")
        self.asked, self.ids = None, set()  # the last search and the songs it gave

    def look_up(self, query):
        """(did the search work?, results, what went wrong)"""
        # The last search's songs stay for seconds after the page has its new name. What is on
        # the page now may be read only in part (its window is just being hidden), so both
        # that and what the last search gave are old. New pages share a few songs at most.
        old = set()
        if query != self.asked:
            old = self.ids | {r["id"] for r in spotify_rows(self.screen.items())}
        self.asked = query
        try:
            self.screen.open(query)
        except OSError:
            return False, [], "Spotify didn't open. Install the desktop app and sign in."
        want = " ".join(re.findall(r"\w+", query.casefold()))
        began, empty, last = time.time(), None, None
        while time.time() - began < 9:
            time.sleep(0.2)
            items = self.screen.items()
            if not any(want in " ".join(re.findall(r"\w+", name.casefold()))
                       for kind, name, *_ in items if kind == 50026):  # the page's own name
                continue
            rows = spotify_rows(items)
            ids = [r["id"] for r in rows]
            if ids and ids == last and 2 * len(old & set(ids)) < len(ids):  # they have settled
                self.ids = set(ids)
                return True, rows, ""
            empty = None if ids else empty or time.time()  # it is empty for a moment first
            if empty and time.time() - empty > 3:
                return True, [], ""
            last = ids
        return False, [], "Spotify didn't show the results. Check that it is open and signed in."

    def click(self, target):
        """Press the song's own Play button. "" when it plays."""
        self.label = (target["name"], target["artist"])
        try:
            self.screen.press(target["press"])
        except RuntimeError as e:
            return str(e)
        if not self.started(target["name"]):
            return "The song didn't start (Spotify showed %s)." % self.seen
        if (PLAYER.app.position() or 0) > 5:  # it was already half played: from the beginning
            PLAYER.app.seek(0)
        return ""

    def hide(self):
        self.screen.hide()


# A window over every screen, in a Python of its own. It closes by itself after 30 seconds.
COVER = r"""
import ctypes, sys, tkinter
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except (AttributeError, OSError):
    pass
size = ctypes.windll.user32.GetSystemMetrics
x, y, w, h, main_w, main_h = map(size, (76, 77, 78, 79, 0, 1))
root = tkinter.Tk()
root.overrideredirect(True)
root.attributes("-topmost", True)
root.configure(bg="#221c2b")
root.geometry("%dx%d+%d+%d" % (w, h, x, y))
for text, high, colour, place in ((sys.argv[1], main_h // 14, "#f6f0e6", 0.44),
                                  (sys.argv[2], main_h // 32, "#bfb2c6", 0.55)):
    tkinter.Label(root, text=text, bg="#221c2b", fg=colour, wraplength=main_w * 9 // 10,
                  font=("Segoe UI", -high)).place(x=main_w // 2 - x, y=int(main_h * place) - y,
                                                  anchor="center")
root.update()
print("up", flush=True)
root.after(30000, root.destroy)
root.mainloop()
"""


class SpotifyCover:
    """One screen only: hides Spotify, and so the song's title, while the game searches."""

    def __init__(self, searcher, title, text="Finding the next song..."):
        self.searcher, self.texts = searcher, [title, text]

    def __enter__(self):
        self.front = self.searcher.screen.front()
        self.process = subprocess.Popen(
            [sys.executable, "-c", COVER] + self.texts, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, creationflags=0x08000000)  # no console window
        if not self.process.stdout.readline():  # it says when it is up
            log("cover failed")
        return self

    def __exit__(self, *error):
        self.searcher.hide()
        if self.front:
            self.searcher.screen.bring(self.front)
        time.sleep(0.4)
        self.process.terminate()  # lift the cover when the game is in front again


class SpotifyApp:
    """The Spotify app on Windows. Offers the same methods as MusicApp."""
    name = "Spotify"

    def __init__(self, media=None, windows=None, installed=None):
        self.media = media or SpotifyMedia()
        self.windows, self.installed = windows or spotify_windows, installed or spotify_installed
        self.free = False  # a free account, as Spotify last told

    def problem(self):
        if sys.platform != "win32":
            return "Sound with Spotify works on Windows only."
        for part in (("comtypes",), ("winrt", "windows", "media", "control"),
                     ("winrt", "windows", "foundation", "collections")):
            if not os.path.isdir(os.path.join(HERE, "lib", *part)):
                return "Sound needs a part that isn't installed. Run setup_wizard.bat. " + NO_SOUND
        return ""

    def trouble(self):
        """What the players should do about Spotify, or None. "stops": sound can't work."""
        if self.problem():
            return None  # that is told already
        windows = self.windows()
        if not windows:
            if not self.installed():
                return {"text": "Spotify isn't installed. Install the desktop app and sign in. "
                                "The web player won't work.", "stops": True,
                        "link": "https://www.spotify.com/download/windows/",
                        "name": "Get Spotify"}
            return {"text": "Spotify isn't open. Open the desktop app and sign in. "
                            "The web player won't work.", "stops": True,
                    "link": "spotify:", "name": "Open Spotify"}
        # The window's title tells the account, but only while no song plays.
        titles = {title for _, title, _ in windows}
        if titles & {"Spotify Free", "Spotify Premium"}:
            self.free = "Spotify Free" in titles
        if self.free:
            return {"text": "This Spotify account is a free one. Songster needs Spotify Premium: "
                            "adverts would interrupt the game.", "stops": False}
        return None

    def version(self):
        """The Spotify program's own version, like "1.3.14.3042"."""
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "(Get-Process Spotify | Where-Object Path | Select-Object -First 1).FileVersion"],
                capture_output=True, text=True, timeout=15).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            out = ""
        if not out:
            raise RuntimeError("Spotify isn't open.")
        return out

    def library(self, songs):
        return {}  # Spotify's songs are all searched for

    def searcher(self):
        return None if self.problem() else SpotifySearcher()

    def cover(self, searcher, *text):
        return SpotifyCover(searcher, *text)

    def play_track(self, track, playlist):
        raise RuntimeError("Songs in Spotify are found by searching.")

    def pause(self):
        self.media.command("pause")

    def resume(self):
        if not self.media.command("play"):
            raise RuntimeError("Spotify didn't go on playing. Check that it is open.")

    def duration(self):
        now = self.media.state()
        return now["length"] or None if now else None

    def position(self):
        """Windows tells the position now and then: count on from there."""
        now = self.media.state()
        if not now:
            return None
        gone = now["age"] if now["playing"] and 0 < now["age"] < 3600 else 0
        return min(now["position"] + gone, now["length"] or float("inf"))

    def seek(self, seconds):
        """Returns when Windows tells the new position: the game's clock is set from it."""
        self.media.command("change_playback_position", int(seconds * 10_000_000))
        until = time.time() + 2
        while time.time() < until:
            time.sleep(0.1)
            at = self.position()
            if at is not None and abs(at - seconds) < 3:
                break

    def now_playing(self):
        now = self.media.state()
        if not now:
            raise RuntimeError("Spotify isn't playing anything.")
        return now["title"]

    def is_playing(self):
        now = self.media.state()
        return bool(now and now["playing"])
