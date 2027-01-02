# Songster: notes for Claude Code

A music timeline party game. The TV (or the computer's screen) shows the game page;
players join by scanning a QR code and answer on their phones: place the song on their
timeline by release year, name the artist and the title for tokens, steal others' cards.
Plain Python 3.10+ standard library and browser pages; no web framework.

## How the code is laid out

- **Edit `src/`, never `songster.py` directly.** `dev/assemble.py` joins `src/*.py` (in name
  order) and the pages (`tv.html`, `phone.html`, `shared.*`, `built_in_songs.txt`) into the
  single `songster.py`, which is what players run. `tests/run.py` rebuilds it by itself when
  something in `src/` is newer. Commit both `src/` and the rebuilt `songster.py`.
- `src/30_music_app.py`: `MusicApp` (the Mac's Music app by AppleScript), `Player` (the
  game's side: command queue, misses, timers, Ctrl + C), `Clicker` (finds songs that aren't
  in the library by searching and clicking in Music, with the package in `lib/`).
- `src/35_spotify_app.py`: `SpotifyApp` for Windows. It opens `spotify:search:...`, reads the
  results and presses the song's Play button by UI Automation (`comtypes`), and pauses, seeks
  and reads the position by Windows' media controls (`winrt`); both are in `lib/`. Rows are
  told apart by links (`/track/`) and order, never by words: Spotify's language varies.
  `SpotifySearcher` shares `Clicker`'s rules for choosing the song. **Decided with the user:** it controls the Spotify desktop app the way
  a person would (search, keys, what Windows shows as playing), like the Mac version does in
  Music; not Spotify's Web API. The game host has Spotify Premium. It must offer the same methods as `MusicApp`: `version, problem,
  library, play_track, pause, resume, duration, position, seek, now_playing, is_playing,
  searcher, cover, trouble` (a test checks this). `trouble()` is what the start page says
  about the app: not installed, closed (both stop a game with sound) or a free account (a warning). `player_app()` in `src/90_server.py` picks it on
  Windows.
- `src/37_spotify_mac.py`: `MacSpotifyApp` for a Mac. Spotify's Mac app takes AppleScript
  (play a track by id, pause, jump, what plays); its search results are read with macOS
  accessibility (`MacReader`, ctypes, fast) and chosen with the Windows `spotify_rows()`; the
  chosen song is played by its id and checked by it. On a Mac with Spotify installed, the
  start page's Sound line chooses Music or Spotify (`sound_app.json`, between games). Found
  with `dev/spotify_mac_probe.py`; check a Mac with `tools/mac_check.py --allow-clicking --spotify`.
  **Spotify must run with Chrome's options** (`READABLE` in that file): one makes its page
  readable, the others keep it drawing results while the game's cover hides it. Without them
  every covered search showed no songs. The Windows cover may hide it the same way.
- `src/36_compat.py`: `TESTED`, the macOS and Music versions that passed `tools/mac_check.py`.
  Add a line only after a real check passes; `mac_check.py` prints it.
- `src/16_well_known.py`: the artists that play from punk, hip-hop, electronic and reggae when
  the setting `known` is on (the default "Full ensemble" and "Party mix"); decided with the
  user: no obscure artists there by default, no subgenres. A new artist of these genres in
  `songs/build_songs.py` who everybody knows goes here too.
- `src/14_anime_songs.py`, `src/12_film_music.py`, kids' songs in `src/10_song_data.py`:
  curated lists, always loaded. The big list `songs/songs.json` comes from `songs/build_songs.py`.

## Folders (3.1.0 on)

- **Main folder: only what a player starts**: `README.md`, `Songster.command`,
  `Songster.bat` (both run the setup the first time, then `tools/start_songster.py`),
  `songster.py` (the game) and `setup_wizard.command`. The last two must stay here for good:
  every updater since 2.11.0 refuses a release without them. `src/` and `tests/` stay here
  too: older updaters run `tests/run.py` after updating. Keep everything else out.
- `tools/`: what players use besides the game: `start_songster.py`, `update_songster.py`,
  `songster_report.py` (with their `.command`/`.bat`), `mac_check.py`, `spotify_check.py`,
  the Windows setup (`setup_wizard.bat` → `.ps1`), and `VERSION`, `CHANGELOG.md`,
  `songster_files.json`. Each finds the Songster folder one level up.
- `songs/`: `songs.json`, `facts.json`, `build_songs.py` (the game imports it to add an
  artist) and `build_cache.json`. `dev/`: developer tools (`assemble.py`, `release.py`,
  `build_facts.py`, `spotify_mac_probe.py`, `docs/`). `data/`: the players' own files.
- When a file moves out of the main folder, add it to `MOVED_OUT` in `src/00_start.py`: a
  player's Songster then moves the old copy to `data/backups` when it starts.

## Fair play (src/85_fair_play.py)

- Phones all have the same key, so each phone makes a random id (`X-Phone`, in localStorage)
  and "join" ties it to a player (`phones_tied` in the game, in `Game.SECRET`, kept for a
  rematch). With the setting `phones` = "own" (the default) the server lets a phone do only
  what `PHONE_RULES` says: "turn", "self", "any", or "screen" (only the main screen: `bonus`,
  the overrule). **A new game action needs a line in `PHONE_RULES`** (a test checks it).
- A phone can change its player only until the first song of the game is over; decided
  with the user: no "use another phone" button for now. `phones` = "passed" (one phone passed
  around) lets a phone play for anybody, except the overrule.
- The main screen is the phone of every player who has none: on their turn it shows the name
  fields (`hostPlays()` in tv.html, from `with_phone` in the game's view); on a phone player's
  turn it leaves the names to the phone. A screen sends only name fields typed into.
- The lobby (`src/84_lobby.py`): before a game, a phone chooses its name (a recent player, never
  one hidden on the leaderboard, or someone new); the name comes into "Who's playing?" with a
  green chip under the QR code, and at "Start game" the phone is tied to that player. When a
  game ends, its phones stay in as their players for the next one. The main screen's ✕ on a
  chip takes a phone's name away.
- A lost phone (its browser forgot its id): the main screen's "Phones" box frees the name
  (`free_player()`), and a new phone can join as that player.
- The players' two overrules, both on the main screen only (`"screen"` in `PHONE_RULES`):
  "Count it as right" for the names (`bonus`, a token) and "Count the place as right" for the
  tile (`award`, asked by the user on 2027-01-02: a release year can be argued about). `award`
  judges the turn again from `d["before"]` with the place counted as right (`judge_turn()`), so
  steals (still paid for), tokens, a finish and the records come out as they would have; pressed
  again, as it really was. Not for bought tiles or points mode.
- Developer mode: start with `--dev`; phones may do everything, and both screens say so.
- Tests: the helpers' settings use `phones` = "passed", as the old tests were written; fair
  play has its own tests (`test_fair_play.py`, `OwnPhones` in the page tests).

## The record of a game (src/62_record.py)

- Every action that changes a game is a line in `data/game_records/game-<began>.jsonl` (the
  newest 10 games stay): its fields, whose phone, the song drawn and how the game stood after
  it. The report's zip takes in the newest 3, with names replaced. Never in it: phone ids, keys.
- `python dev/replay_record.py <file>` plays it again with the real rules and says where it goes
  differently. Use the Songster version that the record names.
- **A new way to change a game outside `do()`** (as `check_time()`, `song_started()` and
  `replace_missing()` do) needs its own `record(...)` line, and its part in `replay()`. A new
  field that an action reads goes in `RECORD_FIELDS`. An action that puts another game on (as
  `continue_game` does) needs `record_begins(game, "open")` in `record_action()`. `test_record.py` plays random games again.

## The start page (3.6.0)

- One screen: names, Game, Music, Region, a one-line summary with "Change", Start; on the
  right the QR code and a short leaderboard. Everything else is in panels (`.shade`): the
  Game settings panel (tabs Rules, Music mix, Phones and screens; "Change" opens it) and,
  from the ☰ menu,
  Leaderboard and games, Add an artist, Songs and library, Help and updates, Test the sound,
  Report a problem; Close Songster is in the menu. The menu and the panels close with a click
  beside them or Escape. Controls keep their ids; page tests reach them with
  `self.reach(page, selector)` and `self.choose(page, id, value)` (tests/browser.py).
- How the last update went opens the Help panel by itself, once, with the notes of every version
  it brought (`news` in update_result.json). When a new version is out, "Help and updates" in the
  menu opens with its notes. Updates always go to the newest; only going back has a choice.
- "Defaults" beside "Change" puts every setting back as Songster comes (the names stay). The
  defaults, decided with the user on 2027-01-01: this computer's screen only (`screens` 1),
  1.5 minutes a turn, the classic token rule; and on 2027-01-02: the classic rules (Classic, 10
  tiles) except that everyone gets equal turns.
- Ending early (`src/86_saved_games.py`): "End game" on the main screen asks End and count it
  (`quit`) / Save it for later (`save_game`: `data/saved_games/`, newest 10, not counted) /
  Throw it away (`discard_game`: not counted, not saved; asks once more) / Keep playing.
  The start page lists saved games with Continue (the phones choose their names
  again) and Delete. On a phone, "End game" on the pause screen still ends and counts.

## Apple Music's listening history (src/77_listening_history.py)

- Songster's songs go into the account's Recently Played (which shows albums and playlists, not songs) and recommendations unless Music >
  Settings > General > "Use Listening History" is off. Decided with the user on 2027-01-02:
  Songster changes it **only when the start page's switch is pressed** (a few seconds with
  hands off), never by itself at start, and at close only when chosen (below). Closing
  Songster while it is known to be off asks first. Between games, from the main screen only.
- `MusicSettings` opens Settings with Cmd + , and reads the window with the accessibility
  functions (`SettingsReader`, built on `MacReader`): System Events sees nothing in it. The
  tick box has no identifier, so it is known by its name (`LISTENING_NAMES`, English only so
  far; another language says "couldn't be read" with the way by hand). It is pressed with
  AXPress, saved with OK, and **read back before the page says off**. Never log the window's
  texts: it shows the account's e-mail address. Found with `dev/music_history_probe.py`;
  check a Mac with `tools/mac_check.py --history`. Tests: `FakeSettingsMac`.
- On the start page it is a setting box beside Sound: a switch (red, knob right: on; green, knob
  left: off; shown only when the state is known) and Check. Shown only
  with Music; with Spotify (Mac or Windows) it says to use Spotify's Private session, which
  Songster can't change. Tried by hand on 2027-01-02 with two albums: the setting works as
  Apple says. Keep the box's texts short: at 1280 pixels a longer one pushed the menu off its
  row (`test_the_menu_stays_in_its_row_in_every_state`).
- One thing it does by itself, when chosen (the ☰ menu's "Turn listening history back on when
  closing", above Close Songster: a computer's choice, not a game setting; decided with the
  user on 2027-01-02, off by default, in `listening_history.json`):
  "Close Songster", "Update now" and going back turn it back on first (`history_back_on()`),
  only when it is known to be off; the music is paused and no song search starts meanwhile.
  Closing the Terminal window, Ctrl + C or a crash can't. "Defaults" leaves this choice alone.
- Confirm dialogs are translated too (`window.confirm` in shared_fi.js).

## Songs and library (the menu; src/78_library.py)

- `/api/songs` (main screen only: a phone would see every year) gives one short row per song:
  id, year, title, artist, genre, region, where it comes from (`from`: "list" = songs.json,
  "built" = the curated lists, "added" = Add an artist; set in `load_songs()`), when it was last
  heard (HISTORY), and "out" (in BAD) or "missing" (not found in Music). The page searches,
  filters and sorts it itself (`LIB`, `libDraw()` in tv.html).
- "Leave out" puts a song in BAD ("left out"), as "Report this song" does; "Put back" takes any
  reason out. "Remove" is only for added songs: out of `extra_songs.json` and SONGS. Both are in
  `ON_MAC_ONLY`. No preview yet (decided with the user: it would search and click in Music).

## Add an artist (the menu; `add_artist()` in src/70_records.py)

- Looks the artist up in MusicBrainz and their best-known songs in ListenBrainz, takes up to
  12 with their first years, and adds them to
  `data/extra_songs.json`: this computer only, kept through updates, in games at once. Only the
  artist's name leaves the computer. There is no way to take them out on the page yet. The panel
  says all this in words: a player must not think they are adding to everyone's Songster.
- **ListenBrainz asks for a login since 2027-01-02** (a "Verifying your browser" page, then
  401): the game has no token, so an artist's best-known songs can't be had and the page says so;
  a named song still works (MusicBrainz only). `songs/build_songs.py` needs `--token` now.
- The panel says added songs are only on this computer, unchecked; "Ask for these songs"
  (`ask_for_songs()` in src/78_library.py) opens an email (mailto:, to `REPORT_TO`, still empty)
  with what is typed and every song added on this computer. Requests come in by email: add
  them to `songs/build_songs.py` (an artist list, or `SINGLES` for one song), check the years,
  and they reach everyone with the next release. Decided with the user on 2027-01-02.

## The reveal's motion (tv.html)

- `revealMoves()` marks the first draw of each reveal (`flipNow`; the key has the round, the
  song and whether the place was counted as right): the year gets `.flip`, a right card
  `.arrive`, a wrong place `.miss`, changed counts `.bump`. Later redraws are still. All of it is
  off under `prefers-reduced-motion`. Tests: `RevealMoves` in the page tests.

## Statistics and the leaderboard

- `src/72_player_stats.py`: each player's decades, genres, streaks and head to head, for the
  menu's Statistics panel, worked out from `played.json` and `results.json` when asked. Names are
  merged and hidden as on the leaderboard. Points mode's songs have `placed` and `names` from 2027-01-01 on;
  older ones aren't counted as guesses.
- `sortable()` in tv.html makes a table that is sorted by its headings (the leaderboard, head to
  head). The hit rate sorts by its percentage (equal ones: more turns first); the turns are a column of their own, and a checkbox (remembered in the browser) hides players with fewer than 10 turns.

## Finnish (src/shared_fi.js)

- The pages are written in English; in Finnish (the flags on the start page and in the game's
  bottom bar, also in the middle of a game; `data/language.json`;
  phones follow the main screen) each text is looked up in `FI`, then `FI_PATTERNS`; a text
  with " · " is translated part by part. A MutationObserver translates what the page draws.
- **A new text players see needs a line in `FI`** (or a pattern): `tests/pages/test_finnish.py`
  fails on English left on the main screens and phones.
- Names are never translated: player names get `noTranslate()` (shared.js), songs and artists
  are in `SKIP_FI` elements. Texts with a player's name are worded so that the name stands
  alone ("Vuorossa: Aino"): Finnish inflects names irregularly.
- Code that reads a shown text must use the English: options keep it in `data-en`, and the
  rules line in `rulesSaid`.

## Tests

- `python tests/run.py`: unit + component, a few seconds. `python tests/run.py all`: also
  the pages in Chrome (needs `pip install playwright`) and the system tests (Mac only:
  the real program with a stand-in Mac in `tests/system/fake_mac/`). `-k name` runs some.
- On the Mac the project uses `.venv/bin/python` (Homebrew Python blocks global installs).
- `tests/helpers.py` has `FakeMusic`, a stand-in Music app; tests never touch the real one.
- **A fixed bug gets a test that fails without the fix**: check that it does.
- **The players' own files are in `data/`** (3.0.0 on): games, names, logs, settings, saves,
  reports and the checks' results. `DATA_NAMES` in `src/00_start.py` lists them;
  `move_to_data()` moves old ones there when Songster starts (with a copy in `backups/`).
  Test helpers' `path()` puts those names in `data/` too. `.python_path`, `lib/` and
  `backups/` stay beside songster.py.
- Tests never read the players' own files in the project folder (results.json and so on):
  the updater runs them there, and undoes the update if they fail.
- Tests run on both computers: file addresses by `pathlib.Path(p).as_uri()`, not
  `"file://" + p`, and files that are compared are written with `newline="\n"`.
- On Windows the unit, component and page tests pass; the Windows wizard still only warns
  when they fail.

- **CI** (`.github/workflows/tests.yml`) runs on GitHub's Macs and Windows PCs, for now only
  when started by hand (runs after pushes never got a machine): the tests with Python 3.10 and 3.14, the pages and system tests, and
  `tests/ci_checks.py` (songster.py matches src/, plain-ASCII wizard, no home folder paths),
  plus bash and PowerShell syntax checks. Don't poll its status in a loop: GitHub's API
  allows 60 questions an hour without a login, and the update script needs some too.

## Checks on real machines

- `tools/mac_check.py --allow-clicking` plays 4 songs in the real Music app (`--anime`, with
  `--only "a,b"`, checks the anime list). It must run in the user's own Terminal: a process
  started by Claude Code isn't allowed to click.
- `tools/spotify_check.py --allow-playing` (Windows): plays 4 songs in the real Spotify and writes
  `spotify_check.txt`; it stops if somebody else's music plays. When it passes, add the
  version to `TESTED_SPOTIFY`. (`spotify_probe.py`, which typed keys, isn't needed any more.)
- `tools/songster_report.py` (`songster_report.command` / `.bat`) writes one text file for
  troubleshooting: versions, setup, tests, the end of game_log.txt and Songster's problem
  files, with players' names, the user name, the phone key and local addresses taken out.
  When a player sends one, read it first.
- Nothing that clicks, types or plays music runs without the user's go-ahead.

## Help and updates on the start page (dev/docs/plan_help_and_updates.md)

- `src/75_help.py`: the computer-only actions behind "Help and updates". Slow jobs run in a
  thread of their own (do() holds LOCK). `OPEN["it"]` opens files and links; tests replace it.
- Report: `make_report()` in songster_report.py writes `reports/<date time>/` with cleaned
  copies only, and a zip of it (the newest 10 stay). "Write an email" (`MAIL["it"]`; tests
  replace it) attaches the zip in Apple Mail when Mail is the email app and has an account,
  or by Simple MAPI on Windows (classic Outlook, Thunderbird; not yet tried on a real PC);
  otherwise a mailto: link with the subject and text, and the zip shown beside it.
  `REPORT_TO` is empty until the user gives the alias for reports.
- Update: Songster asks GitHub for the newest release once per start (in a thread) and with
  "Check for updates"; "What's new" comes from the new tag's CHANGELOG.md. **The starter**
  `start_songster.py` is what `Songster.command` / `Songster.bat` run: "Update now" makes
  songster.py exit with 75, the starter runs `update_songster.py` (which writes
  `update_result.json`) and starts Songster again with `--no-browser`; a new version that
  stops with an error in its first 15 s is undone from `backups/`. **Keep the starter small
  and the .bat files unchanged from now on**: Windows reads a .bat while it runs.
- Going back: after "Check for updates" the start page offers up to 5 earlier releases
  (`earlier_releases()` in `tools/update_songster.py`), none before 3.1.0, whose folders it
  wouldn't know. "Go back to it" writes `data/update_wanted.json` and stops as "Update now"
  does; the updater installs that release instead of the newest. Tested like an update.
- Sound test (`src/76_sound_test.py`): the running Songster plays `SOUND_SONGS` with its own
  `PLAYER` (between games, not while other music plays) and writes `sound_test.txt`, which
  goes in the report. `mac_check.py` and `spotify_check.py` use the same `SOUND_SONGS`,
  `try_song()` and `judge()` (plays from its start, and moves); they stay for the developers.
- Clean-up: `dev/release.py` writes `songster_files.json` (every committed file and its
  fingerprint, CRLF counted as LF). The next update takes away the files that list has and
  the new release doesn't, unless the player changed them, with a backup; game data, `lib/`
  and the like are never touched. Needed before the folders are reorganised (Release B).
- src/ is one file in the end: a name defined twice silently replaces the first
  (`tests/unit/test_one_name_once.py` checks).

## Setup and updates

- Mac: `setup_wizard.command` (bash), `Songster.command`, `tools/update_songster.command`.
- Windows: `Songster.bat`, `tools/setup_wizard.bat` → `tools/setup_wizard.ps1`, `tools/update_songster.bat`.
  `.ps1` must stay **plain ASCII** (Windows PowerShell 5 reads BOM-less files as ANSI);
  `.bat` and `.ps1` get CRLF line endings from `.gitattributes`.
- `update_songster.py` downloads `main.zip` from the public repository, replaces only
  Songster's own files, keeps backups, runs the tests and undoes the update if they fail.
  It refuses in a git copy: there, use `git pull`.

## Versions and releases

- `tools/VERSION` holds the release, like `1.0.0` (major.minor.patch); the game shows it as
  "Songster 1.0.0 (date time)". **Don't edit VERSION or tag by hand**: `python dev/release.py
  patch|minor|major` (with `--note "..."` for the changelog) raises it, adds the release to
  `tools/CHANGELOG.md` with its date and time (newest first, earlier ones stay), rebuilds, runs the tests, commits "Release X.Y.Z", tags `vX.Y.Z` and
  pushes both. Patch: fixes only. Minor: something new that needs nothing from players.
  Major: something old stops working (saved data, settings, setup must be run again).
- Players get **releases only**: `update_songster.py` downloads the newest tag. `main` may
  hold unfinished work; push it freely, release when it's done and tested.
- **Only the Mac makes releases** (decided with the user on 2027-01-01, after both computers
  had released at the same time twice), and only when the user asks for a release. The Windows
  PC pushes finished, tested work to `main` and never runs `dev/release.py`; what it pushed goes
  out with the Mac's next release; it also adds a line to "Waiting for the Mac's next
  release" in `dev/docs/plan_next.md`, which the Mac puts in the notes and then empties.
  Version numbers aren't planned ahead: each release gets its number when it is made. **First
  `git pull --rebase` and read `git log vLAST..HEAD`**: a release also carries what the
  other computer pushed. The notes must cover every commit, in words a player understands,
  and the version follows the biggest change in it (a new genre is minor, not patch).
  `dev/release.py` lists the commits before it does anything.
- `.claude/settings.json` has a hook that checks GitHub before each message and says when
  the other computer has pushed (and whether CLAUDE.md changed). When it says so: pull, and
  read CLAUDE.md again if told.

## Rules

- **Nothing personal in the repository**: no usernames, home folder paths, e-mail
  addresses, tokens, or real players' names. Tests use made-up names (Aino, Mikko, Liisa).
  Game data (results, players, logs, settings, phone key) is in `.gitignore` and stays on
  each computer. Scan before committing.
- The ListenBrainz token is given on the command line (`songs/build_songs.py --token ...`) and
  never written to a file.
- **Never name the board game that Songster's idea came from**, anywhere: code, tests,
  page text, README, commit messages. The settings say "classic rules".
- Commits are made as `mon4ro` with GitHub's noreply e-mail (set in each clone's own git
  config). `git pull --rebase` before working and before pushing: the project is worked on
  from a Mac and a Windows PC at the same time. Keep to your own area while both are busy.
- `songster.py` clashes whenever both machines changed `src/`: never fix it by hand. Take
  either side, run `python dev/assemble.py`, then the tests, and commit the rebuilt file.
- Text that players see is plain and short; error messages say what to do next.

## Open

- **Next work: `dev/docs/plan_next.md`**: who does what on each computer (the Mac: 3.5.3 and
  the screens; the Windows PC: W2 is built, of W1 the email and a whole game are left). Cooperative, Pro and Expert are on hold.
- `dev/docs/plan_modes_and_fair_play.md`: fair play is built; Cooperative, Pro and Expert
  there are on hold until the user asks.
- Windows, tried on 2026-12-31 with 3.3.0: `Songster.bat` with `start_songster.py`, "Update
  now", the move into `data/` and the report work. "Write an email" by Simple MAPI,
  tried on 2027-01-01: Outlook without a profile showed its own confusing dialog, so now
  `windows_mail_ready()` looks for one first. The email opens in a thread: MAPI answers only
  when its window is closed. Not tried: Outlook with an account.
  3.3.0's tests also pass on the Mac (all 719, 2026-12-31).
- Windows, 2027-01-01 with 3.5.2: `python tests/run.py all` was run with Playwright for the
  first time. No fault was found in the game: one page test read the game before the phone's
  "Lock in" had arrived (fixed), and the system tests on the stand-in Mac are now skipped.
- **To do on the Mac**: `tests/system/fake_mac/lib/` was never committed (`.gitignore`'s `lib/`
  hid it), so those tests fail in any other copy, also on GitHub's Macs. `.gitignore` now lets
  it in: look through it for anything personal and commit it.
- **Tests must pass on both computers before a release**: the updater runs them, and undoes the
  update where they fail. 2.12.0 to 3.2.0 couldn't be installed as updates on Windows because
  of tests that needed `osascript`.
- Windows: `setup_wizard.bat` ran for the first time on 2026-12-30; the 7 tests that failed
  are fixed, and the game runs with titles shown or in Spotify. Also seen: `.\setup_wizard.bat`
  doesn't work in Git Bash (use `./setup_wizard.bat` or PowerShell), and step 4's "press
  Enter" wait was easy to miss. `SpotifyApp`
  passed `spotify_check.py` with Spotify 1.3 (from the Microsoft Store, in Finnish); a whole
  evening's game with phones hasn't been played yet. After a new search Spotify keeps showing
  the last one's songs for 1-3 s under the new name: never trust them.
- macOS 27 with Music 1.7: search results are cards, pressed by their Apple Music id. The
  fix is waiting for a real `mac_check.py` there. A classical search returned no results.
- Solo mode, decided with the user: a **score run** is done (points mode for one player,
  `settings.solo`: +2 / +1 for a complete answer within 15 / 30 s of play, personal bests,
  kept out of the leaderboard), and so is a **time trial** (`settings.trial`: reach 5, 7 or
  10 tiles; the seconds of play plus 20 s for each wrong place; the fewest seconds are the
  best). Both are answered on the screen or a phone, and share the "Solo bests" table.
