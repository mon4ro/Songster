
# ---------- Windows: the Spotify app ----------
# Songster plays in the Spotify app the way a person would. How to start a song there
# reliably is being found out with spotify_probe.py; until then this explains that sound
# isn't ready, and games are played with the titles shown.

class SpotifyApp:
    """The Spotify app on Windows. Offers the same methods as MusicApp."""
    name = "Spotify"

    def problem(self):
        if sys.platform != "win32":
            return "Sound with Spotify works on Windows only."
        return ("Sound with Spotify on Windows isn't ready yet. Play with titles shown: "
                "More settings > Play with > Titles shown, no sound.")

    def library(self, songs):
        return {}  # Spotify's songs are all searched for

    def searcher(self):
        return None  # nothing can search yet: the game starts, with titles shown

    def cover(self, searcher, *text):
        return contextlib.nullcontext()

    def _not_ready(self, *args):
        raise RuntimeError(self.problem())

    version = play_track = pause = resume = seek = _not_ready
    duration = position = now_playing = is_playing = _not_ready
