
# ---------- the computers that Songster has been checked on ----------
# A line is added when mac_check.py passes on another macOS and Music: it prints the line.
TESTED = [("26.6", "1.6")]  # macOS, Music: 2026-12-30, all checks and all anime songs
TESTED_SPOTIFY = ["1.3"]  # on Windows, when spotify_check.py passes: 2026-12-30
TESTED_SPOTIFY_MAC = [("26.6", "1.3")]  # macOS, Spotify: mac_check.py --spotify, 2026-12-30
COMPAT = {"ok": True, "text": ""}  # this computer, found out when the game starts


TROUBLE = {"now": None}  # what the start page tells about the player app; kept up to date


def look_at_app():
    """Is the player app ready? Tells the pages when that changes."""
    was, now = TROUBLE["now"], PLAYER.app.trouble()
    if now == was:
        return
    TROUBLE["now"] = now
    if was and was["stops"] and not (now and now["stops"]):  # it opened: which version is it?
        COMPAT["ok"], COMPAT["text"] = compatibility(PLAYER.app)
    changed()


def watch_app():
    while True:
        time.sleep(2)
        try:
            look_at_app()
        except (RuntimeError, OSError) as e:
            log("couldn't look at the player app", e)
            return


def short_version(text):
    """"26.6.2" -> "26.6": small updates don't change how Music looks."""
    return ".".join(re.findall(r"\d+", text or "")[:2])


def compatibility(app):
    """(True, None or False, what to tell): tested, not tested yet, or won't work."""
    if sys.version_info < (3, 10):
        return False, "Songster needs Python 3.10 or newer. Run the setup wizard again."
    if sys.platform == "win32":
        if app.problem():
            return False, app.problem()
        try:
            spotify = short_version(app.version())
        except RuntimeError:
            return None, "Open Spotify and sign in before the game starts."
        if spotify in TESTED_SPOTIFY:
            return True, "Tested on Windows with Spotify %s." % spotify
        return None, ("Spotify %s hasn't been tested yet. If songs don't start, run "
                      "spotify_check.py and send spotify_check.txt to whoever gave you Songster."
                      % spotify)
    if sys.platform != "darwin":
        return False, "Sound needs a Mac with the Music app. Games with titles shown work."
    mac = short_version(platform.mac_ver()[0])
    if getattr(app, "name", "Music") == "Spotify":
        if app.problem():
            return False, app.problem()
        try:
            spotify = short_version(app.version())
        except RuntimeError:
            return None, "Open Spotify and sign in before the game starts."
        if (mac, spotify) in TESTED_SPOTIFY_MAC:
            return True, "Tested on macOS %s with Spotify %s." % (mac, spotify)
        return None, ("macOS %s with Spotify %s hasn't been tested yet. If songs don't start, "
                      "run mac_check.py --spotify and send mac_check.txt to whoever gave you "
                      "Songster." % (mac, spotify))
    try:
        music = short_version(app.version())
    except RuntimeError:
        return None, "The Music app didn't answer, so its version isn't known."
    if (mac, music) in TESTED:
        return True, "Tested on macOS %s with Music %s." % (mac, music)
    return None, ("macOS %s with Music %s hasn't been tested yet. If songs don't start, run "
                  "mac_check.py and send mac_check.txt to whoever gave you Songster."
                  % (mac, music))
