# Songster

A music timeline game for a TV and phones. A song plays from Apple Music, and players
place it on their timeline by the year it came out. Get the place right and you keep
the card; name the artist and the song for a token. The first to the goal wins.

## What you need

- A Mac with the Music app, signed in to an **Apple Music** subscription
- A TV or a big screen for the game page (or just the Mac's own screen)
- Phones on the same Wi-Fi, for the players

## Setup (once, about 5 minutes)

In Terminal, in this folder:

```
./setup_wizard.command
```

Or double-click `setup_wizard.command` in Finder. It checks the Mac step by step and
says exactly what to do: install a newer Python if needed, allow Terminal to control
Music and to click in it, and finally plays a few songs as a test. Running it again is
always safe.

## Playing

Double-click `Songster.command`, or run `./Songster.command` in Terminal. The game page
opens in the browser: put it on the TV. Players scan the QR code with their phones.
Stop with Ctrl + C in Terminal; an unfinished game is kept for next time.

The first time, macOS may ask whether Python may accept incoming connections: choose
**Allow**, or the phones can't join.

## On Windows (in progress)

Songster runs on Windows too, playing the music in the **Spotify app** (Premium). Sound
with Spotify is still being made: until it's ready, play with the titles shown
(More settings > Play with > Titles shown, no sound). Setup: double-click `setup_wizard.bat`. It
installs Python and Spotify if needed and tests what works on the PC; then start the
game with `Songster.bat`.

## If something doesn't work

Run `./setup_wizard.command` again: it finds most problems. For problems with songs,
run the music check and send the file `mac_check.txt` it writes:

```
"$(cat .python_path)" mac_check.py --allow-clicking
```

## For developers

The game is written in `src/` and put together into `songster.py` by `assemble.py`.
Tests are in `tests/` (see `tests/README.md`). The song list `songs.json` comes from
`build_songs.py` (MusicBrainz and ListenBrainz), facts from `build_facts.py` (Wikipedia).
