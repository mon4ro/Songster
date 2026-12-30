
# ---------- the computers that Songster has been checked on ----------
# A line is added when mac_check.py passes on another macOS and Music: it prints the line.
TESTED = [("26.6", "1.6")]  # macOS, Music: 2026-12-30, all checks and all anime songs
TESTED_SPOTIFY = ["1.3"]  # on Windows, when spotify_check.py passes: 2026-12-30
COMPAT = {"ok": True, "text": ""}  # this computer, found out when the game starts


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
    try:
        music = short_version(app.version())
    except RuntimeError:
        return None, "The Music app didn't answer, so its version isn't known."
    if (mac, music) in TESTED:
        return True, "Tested on macOS %s with Music %s." % (mac, music)
    return None, ("macOS %s with Music %s hasn't been tested yet. If songs don't start, run "
                  "mac_check.py and send mac_check.txt to whoever gave you Songster."
                  % (mac, music))
