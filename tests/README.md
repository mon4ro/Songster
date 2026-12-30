# Songster's tests

Keep this folder in the Songster folder, next to `songster.py`. Python 3.10 or newer.

| Command | What it runs | Time |
|---|---|---|
| `python3.13 tests/run.py` | unit + component | a few seconds |
| `python3.13 tests/run.py all` | also the pages and whole games in Chrome (needs `pip install playwright`) | under a minute |
| `python3.13 tests/run.py -k steal` | only tests with "steal" in the name | |
| `python3.13 tests/run.py --coverage` | shows lines that no test runs (needs `pip install coverage`) | |
| `python3.13 tests/plant_bugs.py` | plants 300 small bugs, lists those not noticed | about 2 minutes |
| `python3.13 tests/plant_page_bugs.py` | the same for the pages | about 9 minutes |
| `python3.13 mac_check.py --allow-clicking` | the real Music app, clicking and the cover | about a minute |

- `unit/`: one function at a time: answers, song list, song choice, settings, QR code, indexer.
- `component/`: rules, fair turns, points mode, playback, searching ahead, statistics, web server,
  restart, whole indexer, Wikipedia facts. Time is simulated.
- `pages/`: the TV and phone pages in a real browser, in every situation.
- `system/`: the real program as its own process, with a stand-in Mac, played by two phones.

The game is written in `src/` and put together into `songster.py` by `dev/assemble.py`; `tests/run.py`
does that by itself when something in `src/` has changed.

Only `mac_check.py` touches the real Music app. A fixed bug gets a test that fails without the fix.
