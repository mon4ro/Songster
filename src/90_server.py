# ---------- the pages and the server ----------

PAGE = r"""@@PAGE@@"""

PHONE = r"""@@PHONE@@"""

ON_MAC_ONLY = {"new", "scan", "list", "add", "mix", "names", "sound_app", "make_report",
               "show_report", "email_report", "check_updates", "update_now",
               "sound_test", "close", "go_back", "free_phone", "lobby_remove",
               "save_game", "continue_game", "delete_saved", "discard_game", "language",
               "history", "history_close", "leave_out", "remove_song", "ask_songs"}


def changed():
    global REV
    REV += 1


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def reply(self, body, kind="application/json", code=200):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def on_mac(self):
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        return self.client_address[0] == "127.0.0.1" and host in ("localhost", "127.0.0.1")

    def allowed(self):
        """Phones need the key from the QR code."""
        global PHONE_SEEN
        if self.headers.get("X-Key") != KEY:
            return self.on_mac()
        if time.time() - PHONE_SEEN > 15:
            changed()
        PHONE_SEEN = time.time()
        return True

    def from_phone(self):
        """A request from a phone, not from the main screen (nor a test calling do())."""
        return getattr(self, "headers", None) is not None and not self.on_mac()

    def phone(self):
        """This phone's own id (see src/85_fair_play.py); None on the main screen."""
        if not self.from_phone():
            return None
        return (self.headers.get("X-Phone") or "")[:64] or ""

    def state(self):
        out = {"rev": REV, "version": VERSION, "game": GAME.view() if GAME else None,
               "sound": {"state": PLAYER.state, "message": PLAYER.message},
               "phones": time.time() - PHONE_SEEN < 15, "dev": DEV["on"], "lang": LANG["now"]}
        if not GAME and self.from_phone():
            out["lobby"] = lobby_for_phone(self.phone())
        if GAME and self.from_phone():
            me = phone_player(GAME, self.phone())
            out["me"] = GAME.d["teams"][me]["name"] if me is not None else None
            out["may_change"] = not locked_phones(GAME) or may_change_player(GAME)
        if self.on_mac():
            out["setup"] = setup_info()
        return out

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == "/" and self.on_mac():
            return self.reply(PAGE.replace("@VERSION@", VERSION).encode(), "text/html")
        if path == "/p":  # the page holds no secrets; its requests need the key
            return self.reply(PHONE.replace("@VERSION@", VERSION).encode(), "text/html")
        if path == "/api/state":
            if not self.allowed():
                return self.reply({"error": "Scan the QR code on the TV again."}, code=403)
            with LOCK:
                same = query == "rev=%d" % REV
                if not same:
                    return self.reply(self.state())
                return self.reply({"rev": REV, "phones": time.time() - PHONE_SEEN < 15})
        if self.on_mac() and path == "/api/songs":
            with LOCK:
                return self.reply(song_list())
        if self.on_mac() and path == "/api/statistics":
            with LOCK:
                return self.reply(statistics())
        if self.on_mac() and path[1:] in TABLES:
            with LOCK:
                return self.reply(TABLES[path[1:]]().encode(), "text/csv")
        self.reply({"error": "Not found"}, code=404)

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(min(size, 100000))
        action = self.path[len("/api/"):]
        if self.headers.get("Content-Type") != "application/json" or size > 100000:
            self.close_connection = True
            return self.reply({"error": "Not found"}, code=404)
        if not self.allowed() or (action in ON_MAC_ONLY and not self.on_mac()):
            return self.reply({"error": "Scan the QR code on the TV again."}, code=403)
        try:
            r = json.loads(body)
            with LOCK:
                self.reply(self.do(action, r))
        except Oops as e:
            self.reply({"error": str(e)}, code=400)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
            # A request with a missing or odd field (an old page, a bad tap): refused in plain
            # words; the details go to the log, for a report.
            log("refused", action, repr(e)[:200])
            self.reply({"error": "That didn't work. Reload the page and try again."}, code=400)


    def do(self, action, r):
        """Carry out what somebody pressed, and return the answer to the page."""
        global GAME
        if action == "mix":  # what the settings would lead to; nothing changes
            return {"mix": Picker(clean_settings(dict(r, teams=["x"]))).mix()}
        if action == "report":
            report(r)
            if not (r.get("replay") and GAME and GAME.d["song"]["id"] == r["id"]
                    and GAME.d["phase"] in ("revealed", "won")):
                return self.state()
            action, r = "bad", {"reason": KINDS.get(r["kind"], "reported")}
        # Two people pressing at once: the second press was for an older screen.
        if "round" in r and GAME and r["round"] != GAME.d["round"]:
            return self.state()
        extra = {}
        story = played_song(GAME) if GAME else None
        if action in ("new", "rematch"):
            old = GAME
            start_game(r if action == "new" else None)
            keep_ties(old, GAME)
            lobby_to_game(GAME)
        elif action == "save_game":
            save_for_later()
            game_to_lobby(GAME)  # the phones stay in, for whatever comes next
            GAME, PLAYER.wanted = None, None
            PLAYER.order("pause")
        elif action == "language":
            LANG["now"] = "fi" if r.get("lang") == "fi" else "en"
            write_json(LANG_FILE, {"lang": LANG["now"]})
        elif action == "discard_game":
            if not GAME:
                raise Oops("There is no game to throw away.")
            log("thrown away", ", ".join(t["name"] for t in GAME.d["teams"]))
            forget_songs(GAME.d)
            game_to_lobby(GAME)  # not counted, not saved; the phones stay in
            GAME, PLAYER.wanted = None, None
            PLAYER.order("pause")
        elif action == "continue_game":
            continue_saved(r.get("id"))
        elif action == "delete_saved":
            delete_saved(r.get("id"))
        elif action == "lobby_join":
            lobby_join(self.phone(), r.get("name"))
        elif action == "lobby_leave":
            lobby_leave(self.phone())
        elif action == "lobby_remove":
            lobby_remove(r.get("name"))
        elif action == "join" and GAME:
            join(GAME, self.phone(), r)
        elif action == "free_phone" and GAME:
            free_player(GAME, str(r.get("team") or ""))
        elif action == "quit":
            store_result()
            game_to_lobby(GAME)  # the phones stay in as their players, for the next game
            GAME, PLAYER.wanted = None, None
            PLAYER.order("pause")
        elif action == "list":
            extra = {"list": shopping_list(r)}
        elif action == "scan":
            threading.Thread(target=PLAYER.scan, args=(SONGS,), daemon=True).start()
        elif action == "add":
            begin_adding(r)
        elif action == "names":
            change_names(r)
        elif action == "sound_app":
            use_app(str(r.get("app")))
        elif action == "make_report":
            start_report(r.get("said"))
        elif action == "show_report":
            show_report()
        elif action == "email_report":
            email_report()
        elif action == "check_updates":
            check_updates(pressed=True)
        elif action == "update_now":
            update_now()
        elif action == "go_back":
            go_back(r.get("version"))
        elif action == "sound_test":
            start_sound_test()
        elif action == "history":
            start_history(str(r.get("do")))
        elif action == "leave_out":
            leave_out(str(r["id"]), r.get("out") is True)
        elif action == "remove_song":
            remove_added(str(r["id"]))
        elif action == "ask_songs":
            ask_for_songs(str(r.get("artist") or ""), str(r.get("title") or ""), str(r.get("genre") or ""))
        elif action == "history_close":
            history_on_close(r.get("on") is True)
        elif action == "close":
            close_songster()
        elif action == "sound" and GAME:
            control_sound(r["do"])
        elif GAME and action in GAME.ACTIONS:
            if self.from_phone():
                check_phone(GAME, self.phone(), action, r)
            trial = open_game(copy.deepcopy(GAME.d))  # a failed move changes nothing
            getattr(trial, action)(r)
            GAME = trial
        else:
            raise Oops("Not found")
        if action in ("next", "go_on"):
            leave(story)
        record_action(action, r, GAME, self.phone())
        if action in Game.NEW_SONG or action == "continue_game":
            if GAME.d["settings"]["sound"]:
                PLAYER.start(GAME.d["song"], GAME.d["settings"])
            else:
                PLAYER.set("idle")
        queue_next()
        write_json(SAVE_FILE, GAME.d if GAME else None)
        changed()
        return dict(self.state(), **extra)


def start_game(raw):
    """A new game; without settings, the same players and settings again."""
    global GAME
    if raw is None:
        if not GAME or GAME.d["phase"] != "won":
            raise Oops("This game isn't over yet.")
        raw = GAME.d["settings"]
    fresh = Game.new(raw)
    if fresh.d["settings"]["sound"]:
        look_at_app()  # it may have been closed a moment ago
        if TROUBLE["now"] and TROUBLE["now"]["stops"]:
            raise Oops(TROUBLE["now"]["text"] + " Or play without sound: More settings > "
                       "Play with > Titles shown, no sound.")
    store_result()
    GAME = fresh
    LAST.clear()
    LAST.update(GAME.d["settings"])
    write_json(SETTINGS_FILE, LAST)


def begin_adding(r):
    name = str(r["artist"]).strip()[:80]
    genre = r["genre"] if r["genre"] in GENRES or r["genre"] in FINNISH else "pop"
    if not name:
        raise Oops("Type the artist's name.")
    if ADDED["busy"]:
        raise Oops("Still looking up the previous artist.")
    ADDED["busy"] = True
    threading.Thread(target=add_artist, daemon=True, args=(
        name, genre, str(r.get("title") or "").strip()[:80])).start()


def control_sound(what):
    if GAME.d.get("paused"):
        raise Oops("The game is paused.")
    if not GAME.d["settings"]["sound"]:
        raise Oops("This game is played without sound.")
    ready = PLAYER.loaded == GAME.d["song"]["id"]
    if what == "pause":
        PLAYER.order("pause")
    elif PLAYER.state == "searching":
        pass  # already on its way
    elif not ready:
        PLAYER.start(GAME.d["song"], GAME.d["settings"])
    elif what == "play":
        PLAYER.order("resume")
    elif what in ("restart", "ahead"):
        PLAYER.order("move", 0 if what == "restart" else 30)
    else:
        raise Oops("Not found")


with open(os.path.abspath(__file__), "rb") as this_file:
    VERSION = hashlib.sha256(this_file.read()).hexdigest()[:12]
REV = int(time.time() * 1000)  # goes up whenever anything changes, and over restarts
PHONE_SEEN = 0.0           # when a phone last asked for news
LOCK = threading.RLock()
SONGS, SOURCE = load_songs()
ARTISTS = {"".join(artist_words(s["artist"])): artist_words(s["artist"]) for s in SONGS.values()
           if s["genre"] != FILM}
FOLDED = {"".join(fold(w) for w in words): [fold(w) for w in words] for words in ARTISTS.values()}
TITLES = {"".join(answer_words(f)) for s in SONGS.values() if s["genre"] != FILM
          for f in title_forms(s["title"])[:2]}
HISTORY = read_json(HISTORY_FILE, {})
HEARD = read_json(HEARD_FILE, {})
BAD = read_json(BAD_FILE, {})
RESULTS = read_json(RESULTS_FILE, [])
NAMES = read_json(NAMES_FILE, {})
NAMES = {"merged": dict(NAMES.get("merged") or {}), "hidden": list(NAMES.get("hidden") or [])}
MISSING = read_json(MISSING_FILE, {})
PLAYED = load_played()
LAST = read_json(SETTINGS_FILE, {})
FACTS = read_json(FACTS_FILE, {})
def player_apps():
    """The music services that this computer can use: on a Mac Music, and Spotify if it's
    installed; on Windows Spotify."""
    if sys.platform != "darwin":
        return ["Spotify"]
    return ["Music"] + (["Spotify"] if MacSpotifyApp().installed() else [])


def player_app(name=None):
    """The program that plays the music: the one chosen last, if it's still there."""
    if sys.platform != "darwin":
        return SpotifyApp()
    name = name or read_json(SOUND_FILE, {}).get("app")
    return MacSpotifyApp() if name == "Spotify" and "Spotify" in player_apps() else MusicApp()


CLICKING = {"on": False}  # started with --allow-clicking: songs outside the library play too


def use_app(name):
    """Switch between Music and Spotify on a Mac, between games."""
    if name not in player_apps():
        raise Oops("%s isn't available on this computer." % name)
    if GAME and GAME.d["phase"] != "won":
        raise Oops("Finish or end the game first, then change where the sound comes from.")
    app = player_app(name)
    clicker = None
    if CLICKING["on"]:
        try:
            clicker = app.searcher()
        except RuntimeError as e:
            raise Oops(str(e))
    PLAYER.app, PLAYER.clicker, PLAYER.tracks = app, clicker, {}
    PLAYER.found, PLAYER.loaded, PLAYER.setup_message = (None, []), None, ""
    write_json(SOUND_FILE, {"app": name})
    COMPAT["ok"], COMPAT["text"] = compatibility(app)
    TROUBLE["now"] = None
    threading.Thread(target=PLAYER.scan, args=(SONGS,), daemon=True).start()  # Music's library
    log("sound from", name)


PLAYER = Player(player_app())
GAME = None
KEY = ""
JOIN = {"url": "", "qr": ""}


class GameServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows, "reuse" would let a second Songster start on the same port.
    allow_reuse_address = sys.platform != "win32"


def main():
    global GAME, KEY
    if "--compat" in sys.argv[1:]:  # for the setup wizard: 0 tested, 1 not yet, 2 won't work
        ok, text = compatibility(PLAYER.app)
        print(text)
        sys.exit({True: 0, None: 1, False: 2}[ok])
    for stream in (sys.stdout, sys.stderr):  # a Windows console may lack letters like ä
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    saved = read_json(SAVE_FILE, None)
    if saved and "turn" in saved["settings"]:
        GAME = open_game(saved)
        GAME.d["deadline"] = None  # the clock starts again with the song
        if GAME.d["phase"] == "steal" and GAME.d["settings"]["steal"]:
            GAME.d["deadline"] = time.time() + GAME.d["settings"]["steal"] * SPEED
        record_begins(GAME, "open")
    try:
        server = GameServer(("0.0.0.0", PORT), Handler)
    except OSError:
        sys.exit("Port %d is in use. Is Songster already running?" % PORT)
    KEY = phone_key()
    refresh_join()
    threading.Thread(target=watch_network, daemon=True).start()
    if "--dev" in sys.argv[1:]:  # developer mode: phones may do everything, as before
        DEV["on"] = True
        print("Developer mode: phones may do everything, also for other players.")
    if "--allow-clicking" in sys.argv[1:]:
        CLICKING["on"] = True
        try:
            PLAYER.clicker = PLAYER.app.searcher()
        except RuntimeError as e:
            sys.exit(str(e))
    threading.Thread(target=PLAYER.work, daemon=True).start()
    threading.Thread(target=clock, daemon=True).start()
    threading.Thread(target=PLAYER.scan, args=(SONGS,), daemon=True).start()
    address = "http://localhost:%d" % PORT
    look_at_app()
    threading.Thread(target=watch_app, daemon=True).start()
    HELP["update"]["result"] = last_update()
    if "--no-update-check" not in sys.argv[1:]:
        check_updates()  # once per start, in its own thread
    ok, COMPAT["text"] = compatibility(PLAYER.app)
    COMPAT["ok"] = ok
    print("Songster %s" % version_text())
    if ok is not True:
        print(COMPAT["text"])
    asks = ("If Windows asks about the network, allow private networks, or phones can't join."
            if sys.platform == "win32" else
            "If macOS asks about Music or incoming connections, allow them.")
    print("Songster is running at %s (open it on this computer)\nPhones: scan the QR code on "
          "the page.\n%s\nPress Ctrl + C to stop." % (address, asks))
    if PLAYER.clicker is None and ok is not False:
        print("Only songs in your library can play. For all songs, start with --allow-clicking.")
    if "--no-browser" not in sys.argv:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        try:
            PLAYER.close()
        except (RuntimeError, OSError):
            pass
        print("\nStopped.")


if __name__ == "__main__":
    main()
