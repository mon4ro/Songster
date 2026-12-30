# Songster

A music timeline game for a TV and phones. A song plays, and players place it on their
timeline by the year it came out. Get the place right and you keep the card; name the
artist and the song for a token. The first to the goal wins. Or play alone.

## To play

**Mac:** double-click **`Songster.command`**.
**Windows:** double-click **`Songster.bat`**.

That's all. The first time, it sets Songster up (about 5 minutes; it tells you exactly
what to do), then the game page opens in the browser: put it on the TV, and players scan
the QR code with their phones. If macOS asks whether Python may accept incoming
connections, choose **Allow**, or the phones can't join.

**Getting Songster onto a Mac:** paste this into Terminal. It downloads the newest
Songster into a new folder called Songster in the folder you are in (a new Terminal window
is in your home folder), and sets it up:

```
bash <(curl -fsSL https://raw.githubusercontent.com/mon4ro/Songster/main/setup_wizard.command)
```

You need a Mac with the Music app and an **Apple Music** subscription (or Spotify), or a
Windows PC with the **Spotify** app (Premium); a TV or the computer's own screen; and
phones on the same Wi-Fi.

## Everything else is on the game's start page

Under **Help and updates**: check for updates and update, test the sound, make a report
to send when something is wrong, and close Songster. Your games, names and settings are
in the `data` folder and are never touched by updates.

## What is in this folder

| | |
|---|---|
| `Songster.command`, `Songster.bat` | start the game |
| `songster.py` | the game itself |
| `setup_wizard.command` | the Mac setup again, if something about the setup is wrong |
| `data/` | your games, names, settings, logs and reports |
| `songs/` | the song lists and facts |
| `tools/` | updating, reports, the music checks, the Windows setup |
| `dev/`, `src/`, `tests/` | for developers |

## Tested on

| Computer | Music | Python | |
|---|---|---|---|
| macOS 26.6 | Music 1.6 | 3.13 | all checks, all songs |
| macOS 26.6 | Spotify 1.3 | 3.13 | music check, all songs |
| macOS 27.0 | Music 1.7 | 3.14 | fixed for Music 1.7's search results; waiting for a full check |
| Windows | Spotify 1.3 | 3.13 | music check; the newest versions not yet tried |

The game tells when a computer isn't in this list. What each version brought is in
[tools/CHANGELOG.md](tools/CHANGELOG.md).

## Credits

Song facts are from Wikipedia (CC BY-SA 4.0). Song years and popularity are from
MusicBrainz and ListenBrainz. Clicking in Music is done by
[applemusic-mcp](https://github.com/epheterson/applemusic-mcp) (MIT), which the setup
downloads.

## For developers

The game is written in `src/` and put together into `songster.py` by `dev/assemble.py`.
Tests are in `tests/` (see `tests/README.md`); notes for Claude Code are in
`.claude/CLAUDE.md`. The song list `songs/songs.json` comes from `songs/build_songs.py`
(MusicBrainz and ListenBrainz), facts from `dev/build_facts.py` (Wikipedia). Releases:
`python dev/release.py patch|minor|major`.
