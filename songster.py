#!/usr/bin/env python3
"""
Songster: place songs on a timeline by year.

Run:   python3.13 songster.py --allow-clicking      (on Windows: Songster.bat)
Stop:  Ctrl + C   (an unfinished game is kept)

The game runs on this computer: show its page on the TV and join with phones by
scanning the QR code (same Wi-Fi).

On Windows, sound comes from the Spotify app (Premium), with the "lib" folder made by
setup_wizard.bat. On a Mac it comes from your own Music app and Apple Music subscription. With
--allow-clicking the game searches songs in Music and clicks Play for you, so
any song can play; Terminal needs the Accessibility permission for that, and the
"lib" folder made by setup_wizard.command (Python 3.10 or newer). Without it, only songs
already in your library play.

Uses songs.json from build_songs.py if it is in the same folder, otherwise a
built-in list of 300 songs.
"""
import contextlib
import copy
import csv
import functools
import hashlib
import io
import json
import os
import platform
import queue
import random
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")  # the players' own files: games, names, logs, settings
# What lived beside songster.py before 3.0.0, and moves into data/ when Songster starts.
DATA_NAMES = ("game_save.json", "game_history.json", "game_heard.json", "bad_songs.json",
              "not_found_songs.json", "extra_songs.json", "results.json", "players.json",
              "reports.json", "corrections.json", "played.json", "last_settings.json",
              "sound_app.json", "phone_key.txt", "game_log.txt", "games.csv", "songs_played.csv",
              "sound_test.txt", "update_result.json", "mac_check.txt", "spotify_check.txt",
              "setup_tests.txt", "update_tests.txt", "reports", "game_records", "language.json",
              "listening_history.json")


def move_to_data(here=HERE, data=DATA):
    """Moves the players' files from beside songster.py into data/, each once, with a copy in
    backups/ first. A file that is in both places stays where it is. Returns what moved."""
    moved = []
    os.makedirs(data, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for name in DATA_NAMES:
        old, new = os.path.join(here, name), os.path.join(data, name)
        if not os.path.exists(old) or os.path.exists(new):
            continue
        try:
            backup = os.path.join(data, "backups", "to-data-" + stamp, name)
            os.makedirs(os.path.dirname(backup), exist_ok=True)
            (shutil.copytree if os.path.isdir(old) else shutil.copy2)(old, backup)
            shutil.move(old, new)
            moved.append(name)
        except OSError:
            pass  # it stays where it was; the next start tries again
    return moved


# Files that moved out of the main folder in 3.1.0. An updater from before 3.1.0 leaves the
# old copy when it can't tell whether the player changed it: Songster tidies them once.
MOVED_OUT = {"start_songster.py": "tools", "update_songster.py": "tools",
             "update_songster.command": "tools", "update_songster.bat": "tools",
             "songster_report.py": "tools", "songster_report.command": "tools",
             "songster_report.bat": "tools", "mac_check.py": "tools", "spotify_check.py": "tools",
             "setup_wizard.bat": "tools", "setup_wizard.ps1": "tools", "VERSION": "tools",
             "CHANGELOG.md": "tools", "songster_files.json": "tools", "songs.json": "songs",
             "facts.json": "songs", "build_songs.py": "songs", "build_cache.json": "songs",
             "assemble.py": "dev", "release.py": "dev", "build_facts.py": "dev",
             "spotify_mac_probe.py": "dev", "spotify_probe.py": "dev", "play_test.py": "dev",
             "song_test.py": "dev", "CLAUDE.md": ".claude"}


def tidy_main_folder(here=HERE):
    """Moves the old copies of files that now live in a folder into backups/, so that the
    main folder has only what a player starts. Only those whose new place exists."""
    tidied = []
    if os.path.isdir(os.path.join(here, ".git")):
        return tidied  # a developer's copy: git keeps it tidy
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for name, folder in MOVED_OUT.items():
        old = os.path.join(here, name)
        if not os.path.isfile(old) or not os.path.exists(os.path.join(here, folder)):
            continue
        try:
            target = os.path.join(here, "data", "backups", "tidied-" + stamp, name)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.move(old, target)
            tidied.append(name)
        except OSError:
            pass
    for empty in ("docs",):  # left empty when an older updater took its files away
        try:
            os.rmdir(os.path.join(here, empty))
            tidied.append(empty)
        except OSError:
            pass
    old_backups = os.path.join(here, "backups")  # beside songster.py before 3.1.0
    pending = [os.path.join(here, p, "update_result.json") for p in ("", "data")]
    if os.path.isdir(old_backups) and not any(map(os.path.exists, pending)):
        try:
            for entry in os.listdir(old_backups):
                target = os.path.join(here, "data", "backups", entry)
                if not os.path.exists(target):
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    shutil.move(os.path.join(old_backups, entry), target)
            os.rmdir(old_backups)
            tidied.append("backups")
        except OSError:
            pass
    return tidied


MOVED = move_to_data()
TIDIED = tidy_main_folder()
PORT = int(os.environ.get("SONGSTER_PORT", "8766"))
SAVE_FILE = os.path.join(DATA, "game_save.json")       # the game in progress
HISTORY_FILE = os.path.join(DATA, "game_history.json")  # when each song was played
BAD_FILE = os.path.join(DATA, "bad_songs.json")         # songs you threw out
MISSING_FILE = os.path.join(DATA, "not_found_songs.json")  # not found in Apple Music
KEY_FILE = os.path.join(DATA, "phone_key.txt")          # lets phones rejoin after a restart
HEARD_FILE = os.path.join(DATA, "game_heard.json")      # which players have heard which song
EXTRA_FILE = os.path.join(DATA, "extra_songs.json")     # songs of the artists you added
RESULTS_FILE = os.path.join(DATA, "results.json")       # finished games, for the leaderboard
NAMES_FILE = os.path.join(DATA, "players.json")         # names merged or hidden on the leaderboard
REPORTS_FILE = os.path.join(DATA, "reports.json")       # problems reported during games
CORRECTIONS_FILE = os.path.join(DATA, "corrections.json")  # fixes made from the reports
PLAYED_FILE = os.path.join(DATA, "played.json")         # every song that was played to its answer
SETTINGS_FILE = os.path.join(DATA, "last_settings.json")  # to fill the start page
SOUND_FILE = os.path.join(DATA, "sound_app.json")
LANG_FILE = os.path.join(DATA, "language.json")      # the pages' language: en or fi        # Music or Spotify, on a Mac with both
FACTS_FILE = os.path.join(HERE, "songs", "facts.json")  # from dev/build_facts.py
LOG_FILE = os.path.join(DATA, "game_log.txt")           # what was drawn and when
SPEED = float(os.environ.get("SONGSTER_SPEED", "1"))    # for testing: makes time limits shorter
RNG = random.SystemRandom()

BUILT_IN = """
INT|classical|1725|1|Antonio Vivaldi|The Four Seasons: Spring
INT|classical|1721|2|Johann Sebastian Bach|Brandenburg Concerto No. 3
INT|classical|1787|1|Wolfgang Amadeus Mozart|Eine kleine Nachtmusik
INT|classical|1808|1|Ludwig van Beethoven|Symphony No. 5
INT|classical|1815|3|Franz Schubert|Erlkönig
INT|classical|1832|2|Frédéric Chopin|Nocturne in E-flat major, Op. 9 No. 2
INT|classical|1856|2|Richard Wagner|Ride of the Valkyries
INT|classical|1866|1|Johann Strauss II|The Blue Danube
INT|classical|1875|1|Georges Bizet|Carmen: Habanera
INT|classical|1875|1|Edvard Grieg|In the Hall of the Mountain King
INT|classical|1892|1|Pyotr Ilyich Tchaikovsky|Dance of the Sugar Plum Fairy
INT|classical|1893|2|Antonín Dvořák|Symphony No. 9 "From the New World"
INT|classical|1888|2|Erik Satie|Gymnopédie No. 1
INT|classical|1894|3|Claude Debussy|Prélude à l'après-midi d'un faune
INT|classical|1902|3|Gustav Mahler|Symphony No. 5: Adagietto
INT|classical|1913|3|Igor Stravinsky|The Rite of Spring
INT|classical|1914|2|Gustav Holst|The Planets: Mars
INT|classical|1924|2|George Gershwin|Rhapsody in Blue
INT|classical|1928|1|Maurice Ravel|Boléro
INT|classical|1935|2|Sergei Prokofiev|Romeo and Juliet: Dance of the Knights
INT|classical|1936|1|Carl Orff|Carmina Burana: O Fortuna
INT|jazz|1928|3|Louis Armstrong|West End Blues
INT|jazz|1929|3|Fats Waller|Ain't Misbehavin'
INT|jazz|1931|2|Cab Calloway|Minnie the Moocher
INT|jazz|1937|3|Django Reinhardt|Minor Swing
INT|jazz|1938|2|Ella Fitzgerald|A-Tisket, A-Tasket
INT|jazz|1939|1|Glenn Miller|In the Mood
INT|jazz|1939|2|Billie Holiday|Strange Fruit
INT|jazz|1939|3|Coleman Hawkins|Body and Soul
INT|jazz|1941|2|Duke Ellington|Take the "A" Train
INT|jazz|1956|2|Ella Fitzgerald|Cheek to Cheek
INT|jazz|1958|3|John Coltrane|Blue Train
INT|jazz|1959|3|Art Blakey|Moanin'
INT|jazz|1959|1|Dave Brubeck|Take Five
INT|jazz|1959|2|Miles Davis|So What
INT|jazz|1959|3|Charles Mingus|Goodbye Pork Pie Hat
INT|jazz|1964|1|Stan Getz|The Girl from Ipanema
INT|jazz|1964|2|Herbie Hancock|Cantaloupe Island
INT|jazz|1965|1|Nina Simone|Feeling Good
INT|jazz|1966|3|Wayne Shorter|Speak No Evil
INT|jazz|1977|3|Weather Report|Birdland
INT|jazz|2002|1|Norah Jones|Don't Know Why
INT|pop|1939|1|Judy Garland|Over the Rainbow
INT|pop|1942|1|Bing Crosby|White Christmas
INT|pop|1956|2|Harry Belafonte|Banana Boat (Day-O)
INT|pop|1956|2|Doris Day|Que Sera, Sera
INT|pop|1958|1|Domenico Modugno|Nel blu, dipinto di blu
INT|pop|1959|3|Édith Piaf|Milord
INT|pop|1963|2|The Ronettes|Be My Baby
INT|pop|1965|2|The Mamas & the Papas|California Dreamin'
INT|pop|1966|2|The Beach Boys|Good Vibrations
INT|pop|1966|3|Dusty Springfield|You Don't Have to Say You Love Me
INT|pop|1967|3|The Turtles|Happy Together
INT|pop|1968|1|The Beatles|Hey Jude
INT|pop|1969|1|Frank Sinatra|My Way
INT|pop|1971|1|John Lennon|Imagine
INT|pop|1973|1|Dolly Parton|Jolene
INT|pop|1973|3|Carly Simon|You're So Vain
INT|pop|1976|1|ABBA|Dancing Queen
INT|pop|1978|2|Boney M.|Rasputin
INT|pop|1981|2|Soft Cell|Tainted Love
INT|pop|1982|1|Michael Jackson|Billie Jean
INT|pop|1982|1|Toto|Africa
INT|pop|1983|1|Cyndi Lauper|Girls Just Want to Have Fun
INT|pop|1984|2|Alphaville|Forever Young
INT|pop|1984|1|Madonna|Like a Virgin
INT|pop|1985|1|a-ha|Take On Me
INT|pop|1985|2|Kate Bush|Running Up That Hill
INT|pop|1986|3|Bananarama|Venus
INT|pop|1987|1|Rick Astley|Never Gonna Give You Up
INT|pop|1987|3|Pet Shop Boys|It's a Sin
INT|pop|1993|2|Ace of Base|The Sign
INT|pop|1996|1|Spice Girls|Wannabe
INT|pop|1996|3|The Cardigans|Lovefool
INT|pop|1997|2|Natalie Imbruglia|Torn
INT|pop|1997|1|Aqua|Barbie Girl
INT|pop|1998|1|Britney Spears|...Baby One More Time
INT|pop|1998|2|Cher|Believe
INT|pop|1998|3|Des'ree|Life
INT|pop|2001|1|Kylie Minogue|Can't Get You Out of My Head
INT|pop|2003|1|Beyoncé|Crazy in Love
INT|pop|2004|3|Kelly Clarkson|Since U Been Gone
INT|pop|2006|2|Amy Winehouse|Rehab
INT|pop|2007|3|Robyn|With Every Heartbeat
INT|pop|2008|1|Lady Gaga|Poker Face
INT|pop|2008|2|Coldplay|Viva la Vida
INT|pop|2010|1|Adele|Rolling in the Deep
INT|pop|2011|2|Carly Rae Jepsen|Call Me Maybe
INT|pop|2012|1|PSY|Gangnam Style
INT|pop|2013|3|Lorde|Royals
INT|pop|2017|1|Ed Sheeran|Shape of You
INT|pop|2019|2|Billie Eilish|bad guy
INT|pop|2022|2|Harry Styles|As It Was
INT|pop|2023|1|Miley Cyrus|Flowers
INT|rock|1954|1|Bill Haley & His Comets|Rock Around the Clock
INT|rock|1955|2|Little Richard|Tutti Frutti
INT|rock|1957|1|Elvis Presley|Jailhouse Rock
INT|rock|1957|3|The Crickets|That'll Be the Day
INT|rock|1958|1|Chuck Berry|Johnny B. Goode
INT|rock|1964|2|The Animals|The House of the Rising Sun
INT|rock|1964|3|The Kinks|You Really Got Me
INT|rock|1965|1|The Rolling Stones|(I Can't Get No) Satisfaction
INT|rock|1965|2|Bob Dylan|Like a Rolling Stone
INT|rock|1967|2|The Doors|Light My Fire
INT|rock|1967|2|The Jimi Hendrix Experience|Purple Haze
INT|rock|1967|3|Cream|Sunshine of Your Love
INT|rock|1967|2|Procol Harum|A Whiter Shade of Pale
INT|rock|1968|1|Steppenwolf|Born to Be Wild
INT|rock|1969|2|Creedence Clearwater Revival|Fortunate Son
INT|rock|1971|1|Led Zeppelin|Stairway to Heaven
INT|rock|1972|2|David Bowie|Starman
INT|rock|1973|3|Lynyrd Skynyrd|Free Bird
INT|rock|1975|1|Queen|Bohemian Rhapsody
INT|rock|1975|2|Bruce Springsteen|Born to Run
INT|rock|1976|1|Eagles|Hotel California
INT|rock|1976|2|Ramones|Blitzkrieg Bop
INT|rock|1977|2|Fleetwood Mac|Dreams
INT|rock|1977|3|Television|Marquee Moon
INT|rock|1979|1|Pink Floyd|Another Brick in the Wall, Part 2
INT|rock|1978|3|The Undertones|Teenage Kicks
INT|rock|1980|1|AC/DC|Back in Black
INT|rock|1985|2|Dire Straits|Money for Nothing
INT|rock|1986|1|Bon Jovi|Livin' on a Prayer
INT|rock|1986|1|Europe|The Final Countdown
INT|rock|1987|2|U2|With or Without You
INT|indie|1988|3|Pixies|Where Is My Mind?
INT|rock|1991|1|Nirvana|Smells Like Teen Spirit
INT|rock|1991|2|R.E.M.|Losing My Religion
INT|rock|1994|3|Weezer|Buddy Holly
INT|indie|1995|1|Oasis|Wonderwall
INT|indie|2003|1|The White Stripes|Seven Nation Army
INT|indie|2003|2|The Killers|Mr. Brightside
INT|indie|2004|2|Franz Ferdinand|Take Me Out
INT|indie|2004|3|Arcade Fire|Rebellion (Lies)
INT|rock|2012|2|Imagine Dragons|Radioactive
INT|indie|2013|2|Arctic Monkeys|Do I Wanna Know?
INT|metal|1970|1|Black Sabbath|Paranoid
INT|metal|1978|3|Judas Priest|Exciter
INT|metal|1979|3|Motörhead|Overkill
INT|metal|1980|2|Ozzy Osbourne|Crazy Train
INT|metal|1982|1|Iron Maiden|The Number of the Beast
INT|metal|1982|3|Venom|Black Metal
INT|metal|1983|2|Dio|Holy Diver
INT|metal|1986|1|Metallica|Master of Puppets
INT|metal|1986|2|Slayer|Raining Blood
INT|metal|1986|3|Megadeth|Peace Sells
INT|metal|1987|3|Helloween|Future World
INT|metal|1991|1|Metallica|Enter Sandman
INT|metal|1992|2|Pantera|Walk
INT|metal|1992|1|Rage Against the Machine|Killing in the Name
INT|metal|1994|3|Emperor|I Am the Black Wizards
INT|metal|1996|2|Sepultura|Roots Bloody Roots
INT|metal|2000|1|Linkin Park|In the End
INT|metal|2001|1|System of a Down|Chop Suey!
INT|metal|2001|2|Rammstein|Sonne
INT|metal|2015|3|Ghost|Cirice
INT|metal|2023|3|Sleep Token|The Summoning
INT|soul/funk/disco|1961|1|Ben E. King|Stand by Me
INT|soul/funk/disco|1965|1|James Brown|I Got You (I Feel Good)
INT|soul/funk/disco|1966|2|The Supremes|You Can't Hurry Love
INT|soul/funk/disco|1967|1|Aretha Franklin|Respect
INT|soul/funk/disco|1968|2|Marvin Gaye|I Heard It Through the Grapevine
INT|soul/funk/disco|1968|2|Otis Redding|(Sittin' On) The Dock of the Bay
INT|soul/funk/disco|1971|2|Isaac Hayes|Theme From Shaft
INT|soul/funk/disco|1972|1|Stevie Wonder|Superstition
INT|soul/funk/disco|1972|2|Bill Withers|Lean on Me
INT|soul/funk/disco|1972|3|Curtis Mayfield|Superfly
INT|soul/funk/disco|1975|3|Parliament|Give Up the Funk (Tear the Roof Off the Sucker)
INT|soul/funk/disco|1977|1|Bee Gees|Stayin' Alive
INT|soul/funk/disco|1978|2|Chic|Le Freak
INT|soul/funk/disco|1978|1|Gloria Gaynor|I Will Survive
INT|soul/funk/disco|1980|2|Kool & the Gang|Celebration
INT|soul/funk/disco|1982|2|Marvin Gaye|Sexual Healing
INT|soul/funk/disco|1986|3|Cameo|Word Up!
INT|soul/funk/disco|1994|3|TLC|Waterfalls
INT|soul/funk/disco|1998|3|Lauryn Hill|Doo Wop (That Thing)
INT|soul/funk/disco|2014|1|Mark Ronson|Uptown Funk
INT|soul/funk/disco|2021|3|Silk Sonic|Leave the Door Open
INT|hip-hop|1979|2|The Sugarhill Gang|Rapper's Delight
INT|hip-hop|1982|3|Grandmaster Flash & The Furious Five|The Message
INT|hip-hop|1986|2|Run-D.M.C.|Walk This Way
INT|hip-hop|1988|2|N.W.A|Straight Outta Compton
INT|hip-hop|1989|3|Public Enemy|Fight the Power
INT|hip-hop|1990|1|MC Hammer|U Can't Touch This
INT|hip-hop|1992|2|Dr. Dre|Nuthin' but a "G" Thang
INT|hip-hop|1993|3|Wu-Tang Clan|C.R.E.A.M.
INT|hip-hop|1994|3|Nas|N.Y. State of Mind
INT|hip-hop|1995|1|Coolio|Gangsta's Paradise
INT|hip-hop|1995|2|2Pac|California Love
INT|hip-hop|1997|3|The Notorious B.I.G.|Hypnotize
INT|hip-hop|2002|1|Eminem|Lose Yourself
INT|hip-hop|2003|1|OutKast|Hey Ya!
INT|hip-hop|2003|2|50 Cent|In da Club
INT|hip-hop|2003|3|JAY-Z|99 Problems
INT|hip-hop|2004|3|Madvillain|All Caps
INT|hip-hop|2010|3|Kanye West|Runaway
INT|hip-hop|2015|2|Drake|Hotline Bling
INT|hip-hop|2017|2|Kendrick Lamar|HUMBLE.
INT|hip-hop|2021|2|Lil Nas X|INDUSTRY BABY
INT|electronic|1977|2|Donna Summer|I Feel Love
INT|electronic|1978|2|Kraftwerk|The Model
INT|electronic|1983|2|New Order|Blue Monday
INT|electronic|1989|3|Black Box|Ride on Time
INT|electronic|1993|1|Haddaway|What Is Love
INT|electronic|1996|2|The Prodigy|Firestarter
INT|electronic|1997|2|Daft Punk|Around the World
INT|electronic|2007|3|Justice|D.A.N.C.E.
INT|electronic|2011|1|Avicii|Levels
INT|electronic|2012|2|Swedish House Mafia|Don't You Worry Child
INT|electronic|2021|3|Fred again..|Marea (We've Lost Dancing)
FI|iskelmä|1929|3|Georg Malmstén|Särkynyt onni
FI|iskelmä|1939|2|Viljo Vesterinen|Säkkijärven polkka
FI|iskelmä|1951|2|Tapio Rautavaara|Isoisän olkihattu
FI|iskelmä|1953|3|Olavi Virta|Täysikuu
FI|iskelmä|1955|3|Annikki Tähti|Muistatko Monrepos'n
FI|iskelmä|1956|3|Brita Koivunen|Suklaasydän
FI|iskelmä|1960|2|Olavi Virta|Hopeinen kuu
FI|iskelmä|1961|3|Laila Kinnunen|Valoa ikkunassa
FI|iskelmä|1962|1|Reijo Taipale|Satumaa
FI|iskelmä|1964|2|Katri Helena|Puhelinlangat laulaa
FI|iskelmä|1966|1|Irwin Goodman|Ei tippa tapa
FI|iskelmä|1967|2|Kirka|Hetki lyö
FI|iskelmä|1973|3|Marion|Tom Tom Tom
FI|iskelmä|1978|1|Armi ja Danny|Tahdon olla sulle hellä
FI|iskelmä|1978|3|Vesa-Matti Loiri|Lapin kesä
FI|iskelmä|1982|2|Juha Vainio|Vanhojapoikia viiksekkäitä
FI|iskelmä|1982|1|Paula Koivuniemi|Aikuinen nainen
FI|iskelmä|1986|3|Topi Sorsakoski & Agents|Surujen kitara
FI|iskelmä|1988|1|Kirka|Surun pyyhit silmistäni
FI|iskelmä|1992|1|Katri Helena|Anna mulle tähtitaivas
FI|iskelmä|1995|2|Jari Sillanpää|Satulinna
FI|pop|1993|1|Kaija Koo|Kuka keksi rakkauden
FI|pop|1994|3|Taikapeili|Jos sulla on toinen
FI|pop|1995|2|Aikakone|Odota
FI|pop|1995|1|Movetron|Romeo ja Julia
FI|pop|1999|2|Nylon Beat|Viimeinen
FI|pop|1999|2|Maija Vilkkumaa|Satumaa-tango
FI|pop|2003|1|PMMP|Rusketusraidat
FI|pop|2005|2|PMMP|Matkalaulu
FI|pop|2007|2|Jenni Vartiainen|Ihmisten edessä
FI|pop|2009|3|Chisu|Baden-Baden
FI|pop|2009|2|Anna Puu|C'est la vie
FI|pop|2009|3|Samuli Putro|Elämä on juhla
FI|pop|2010|1|Jenni Vartiainen|Missä muruseni on
FI|pop|2010|1|Arttu Wiskari|Mökkitie
FI|pop|2014|2|Haloo Helsinki!|Beibi
FI|pop|2015|1|Antti Tuisku|Peto on irti
FI|pop|2015|2|Sanni|2080-luvulla
FI|pop|2016|3|Vesala|Tequila
FI|pop|2019|2|BEHM|Hei rakas
FI|pop|2020|2|Erika Vikman|Cicciolina
FI|pop|2023|1|Käärijä|Cha Cha Cha
FI|rock|1974|2|Hurriganes|Get On
FI|rock|1980|1|Juice Leskinen|Viidestoista yö
FI|rock|1980|2|Hassisen Kone|Rappiolla
FI|rock|1980|1|Pelle Miljoona|Moottoritie on kuuma
FI|rock|1981|3|Hanoi Rocks|Tragedy
FI|rock|1982|1|Eppu Normaali|Murheellisten laulujen maa
FI|rock|1984|1|Dingo|Autiotalo
FI|rock|1985|2|Eppu Normaali|Vuonna '85
FI|rock|1988|2|Leevi and the Leavings|Pohjois-Karjala
FI|rock|1989|2|Popeda|Pitkä kuuma kesä
FI|rock|1990|2|Neljä Ruusua|Juppihippipunkkari
FI|rock|1992|3|Kolmas Nainen|Valehtelisin jos väittäisin
FI|rock|1994|3|CMX|Ruoste
FI|rock|1997|2|Don Huonot|Hyvää yötä ja huomenta
FI|indie|1997|2|Ultra Bra|Minä suojelen sinua kaikelta
FI|rock|1998|2|Apulanta|Mitä kuuluu
FI|rock|1999|1|HIM|Join Me in Death
FI|indie|1999|2|Zen Café|Todella kaunis
FI|rock|2003|1|The Rasmus|In the Shadows
FI|rock|2003|1|Yö|Rakkaus on lumivalkoinen
FI|indie|2003|2|Egotrippi|Matkustaja
FI|rock|2004|3|Poets of the Fall|Late Goodbye
FI|rock|2005|3|Disco Ensemble|We Might Fall Apart
FI|rock|2006|2|Sunrise Avenue|Fairytale Gone Bad
FI|rock|2013|2|J. Karjalainen|Mennyt mies
FI|metal|1994|3|Amorphis|Black Winter Day
FI|metal|1995|3|Sentenced|Nepenthe
FI|metal|1999|3|Sonata Arctica|FullMoon
FI|metal|1999|2|Children of Bodom|Downfall
FI|metal|2000|2|Apocalyptica|Path
FI|metal|2000|2|Stratovarius|Hunting High and Low
FI|metal|2004|1|Nightwish|Nemo
FI|metal|2005|3|Stam1na|Edessäni
FI|metal|2006|1|Lordi|Hard Rock Hallelujah
FI|hip-hop|1990|2|Raptori|Oi Beibi
FI|hip-hop|2000|2|Fintelligens|Voittamaton
FI|hip-hop|2009|2|Petri Nygård|Selvä päivä
FI|hip-hop|2010|3|Paleface|Helsinki - Shangri-La
FI|hip-hop|2013|1|Cheek|Timantit on ikuisia
FI|hip-hop|2013|3|Elastinen|Eteen ja ylös
FI|hip-hop|2014|2|JVG|Tarkenee
FI|electronic|1998|3|JS16|Stomp to My Beat
FI|electronic|1999|1|Darude|Sandstorm
FI|electronic|1999|1|Bomfunk MC's|Freestyler
FI|classical|1899|1|Jean Sibelius|Finlandia
FI|classical|1903|2|Jean Sibelius|Valse triste
FI|classical|1904|2|Jean Sibelius|Violin Concerto
FI|classical|1972|3|Einojuhani Rautavaara|Cantus Arcticus
"""

# Lastenlaulut: the year when the song first came out, on a record or on television. Old
# singing games like Hämä-hämähäkki are left out: nobody knows a fair year for them.
KIDS_SONGS = """
Georg Malmstén|Jänöjussin mäenlasku|1952
Georg Malmstén|Lasten liikennelaulu|1955
Tapio Rautavaara|Päivänsäde ja menninkäinen|1949
Brita Koivunen|Saku Sammakko|1961
Eveliina Pokela|Mörri-Möykky|1965
Mörkö|Mörkö se lähti piiriin|1980
Rölli|Tässä tulee Rölli|1985
Rölli|Sammakoiden kuoro|1986
Rölli|Häläpäti-laulu|1986
Rölli|Rölli lentää|1986
Rölli|Omituisten otusten kerho|1987
Fröbelin Palikat|Huugi-guugi|1991
Fröbelin Palikat|Jumppalaulu|1991
Fröbelin Palikat|Leijonan metsästys|1991
Fröbelin Palikat|Hämähäkki-rock|1991
Fröbelin Palikat|Robotti-rock|1991
Fröbelin Palikat|Sutsisatsi|1993
Fröbelin Palikat|Autot vanhanaikaiset|1993
Fröbelin Palikat|Sätkyukko|1994
Fröbelin Palikat|Hedelmäsalaatti|1994
Fröbelin Palikat|Hippulat vinkumaan|1996
Fröbelin Palikat|Kapteeni käskee|1996
Fröbelin Palikat|Viisi ilmapalloa|1996
Fröbelin Palikat|Me merirosvot|1998
Fröbelin Palikat|Leikimme ja loikimme|1998
Benny Törnroos|Käy Muumilaaksoon|1991
Benny Törnroos|Hei Muumit|1991
Ella Lahtinen|Lounatuulen laulu|1992
Pentti Rasinkangas|Mennään hiljaa|1993
Smurffit|Smurffit on täällä taas|1996
Smurffit|Smurffijengi|1996
Smurffit|Tähdet yllä Smurffimaan|1996
Smurffit|Länkkärismurffi|1996
Ella ja Aleksi|Lenni Lokinpoikanen|2004
Ella ja Aleksi|MC Koppakuoriainen|2004
Ella ja Aleksi|Kolme muskettisopulia|2005
Ella ja Aleksi|Nuijapäät|2005
Ella ja Aleksi|Kakkaa lumella|2008
Risto Räppääjä|Hei, Nuudelipää|2008
Risto Räppääjä|Ei hassumpaa|2008
Risto Räppääjä|Oon hattarasi sun|2008
Samuel Shipway|Liukas Lennart|2013
Hevisaurus|Jurahevin kuninkaat|2009
Hevisaurus|Viimeinen mammutti|2009
Hevisaurus|Hirmuliskojen yö|2010
Hevisaurus|Kurajuhlat|2010
Hevisaurus|Räyh!|2011
Hevisaurus|Juranoid!|2015
Hevisaurus|100|2019
Pikku Papun Orkesteri|Höllää pöllö|2016
"""

BUILD = "20270102-154131"  # when this version was made
RELEASE = "3.17.0"  # from the VERSION file: major.minor.patch, raised by dev/release.py


def version_text():
    """"1.0.0 (2026-12-30 16:22)": the release, and when this songster.py was put together."""
    b = BUILD
    when = ("%s-%s-%s %s:%s" % (b[:4], b[4:6], b[6:8], b[9:11], b[11:13])
            if re.fullmatch(r"\d{8}-\d{6}", b) else b)
    return "%s (%s)" % (RELEASE, when)

# Film music: film | composer | premiere | what the piece is called | other names of the film |
# others who may be named as the composer. Only pieces with a name of their own are here: a
# search for "Main Title" would find the wrong film.
FILM_MUSIC = """
Modern Times|Charlie Chaplin|1936|Smile|Nykyaika
Gone with the Wind|Max Steiner|1939|Tara's Theme|Tuulen viemää
Laura|David Raksin|1944|Laura
Spellbound|Miklós Rózsa|1945|Spellbound|Noiduttu
The Third Man|Anton Karas|1949|Third Man Theme|Kolmas mies
High Noon|Dimitri Tiomkin|1952|High Noon|Sheriffi
Limelight|Charlie Chaplin|1952|Limelight|Parrasvalot
La Strada|Nino Rota|1954|La Strada|Tie
The Bridge on the River Kwai|Malcolm Arnold|1957|River Kwai March|Kwai-joen silta
Vertigo|Bernard Herrmann|1958|Vertigo Prelude|Punainen kyynel
The Big Country|Jerome Moross|1958|The Big Country
North by Northwest|Bernard Herrmann|1959|North by Northwest|Vaarallinen romanssi
Ben-Hur|Miklós Rózsa|1959|Parade of the Charioteers
Psycho|Bernard Herrmann|1960|The Murder|Psyko
The Magnificent Seven|Elmer Bernstein|1960|The Magnificent Seven|Seitsemän rohkeaa miestä
Exodus|Ernest Gold|1960|Exodus
La Dolce Vita|Nino Rota|1960|La Dolce Vita|Ihana elämä
Breakfast at Tiffany's|Henry Mancini|1961|Breakfast at Tiffany's|Aamiainen Tiffanylla
The Guns of Navarone|Dimitri Tiomkin|1961|The Guns of Navarone|Navaronen tykit
Lawrence of Arabia|Maurice Jarre|1962|Lawrence of Arabia|Arabian Lawrence
To Kill a Mockingbird|Elmer Bernstein|1962|To Kill a Mockingbird|Kuin surmaisi satakielen
The Great Escape|Elmer Bernstein|1963|The Great Escape|Suuri pakoretki
The Pink Panther|Henry Mancini|1963|The Pink Panther Theme|Vaaleanpunainen pantteri
A Fistful of Dollars|Ennio Morricone|1964|A Fistful of Dollars|Kourallinen dollareita
Zorba the Greek|Mikis Theodorakis|1964|Zorba's Dance|Kerro minulle Zorbas;Zorba
Doctor Zhivago|Maurice Jarre|1965|Lara's Theme|Tohtori Živago
For a Few Dollars More|Ennio Morricone|1965|For a Few Dollars More|Vain muutaman dollarin tähden
Born Free|John Barry|1966|Born Free
A Man and a Woman|Francis Lai|1966|Un homme et une femme|Mies ja nainen;Un homme et une femme
The Good, the Bad and the Ugly|Ennio Morricone|1966|The Good, the Bad and the Ugly|Hyvät, pahat ja rumat
Once Upon a Time in the West|Ennio Morricone|1968|Once Upon a Time in the West|Huuliharppukostaja
Bullitt|Lalo Schifrin|1968|Bullitt
Romeo and Juliet|Nino Rota|1968|Romeo Juliet|Romeo ja Julia
Where Eagles Dare|Ron Goodwin|1968|Where Eagles Dare
On Her Majesty's Secret Service|John Barry|1969|On Her Majesty's Secret Service|Hänen majesteettinsa salaisessa palveluksessa
Midnight Cowboy|John Barry|1969|Midnight Cowboy|Keskiyön cowboy
Love Story|Francis Lai|1970|Love Story
Shaft|Isaac Hayes|1971|Theme from Shaft
The Godfather|Nino Rota|1972|The Godfather Waltz|Kummisetä
Enter the Dragon|Lalo Schifrin|1973|Enter the Dragon
Papillon|Jerry Goldsmith|1973|Papillon|Vanki nimeltä Papillon
Amarcord|Nino Rota|1973|Amarcord
Chinatown|Jerry Goldsmith|1974|Love Theme from Chinatown
Jaws|John Williams|1975|Theme from Jaws|Tappajahai
Rocky|Bill Conti|1976|Gonna Fly Now
Taxi Driver|Bernard Herrmann|1976|Taxi Driver|Taksikuski
The Omen|Jerry Goldsmith|1976|Ave Satani|Ennustus
Star Wars|John Williams|1977|Star Wars|Tähtien sota;A New Hope;Uusi toivo
Close Encounters of the Third Kind|John Williams|1977|Close Encounters|Kolmannen asteen yhteys;Close Encounters
Superman|John Williams|1978|Superman|Teräsmies
Midnight Express|Giorgio Moroder|1978|Chase|Keskiyön pikajuna
Halloween|John Carpenter|1978|Halloween Theme
The Empire Strikes Back|John Williams|1980|Imperial March|Imperiumin vastaisku;Star Wars;Tähtien sota
Raiders of the Lost Ark|John Williams|1981|Raiders March|Kadonneen aarteen metsästäjät;Indiana Jones
Chariots of Fire|Vangelis|1981|Chariots of Fire|Tulivaunut
Das Boot|Klaus Doldinger|1981|Das Boot|Sukellusvene U-96
Escape from New York|John Carpenter|1981|Escape from New York|Pako New Yorkista
Blade Runner|Vangelis|1982|Blade Runner
E.T. the Extra-Terrestrial|John Williams|1982|Flying|E.T.
Conan the Barbarian|Basil Poledouris|1982|Anvil of Crom|Conan barbaari;Conan
Merry Christmas, Mr. Lawrence|Ryuichi Sakamoto|1983|Merry Christmas Mr. Lawrence
Local Hero|Mark Knopfler|1983|Going Home
Beverly Hills Cop|Harold Faltermeyer|1984|Axel F|Beverly Hills kyttä
Once Upon a Time in America|Ennio Morricone|1984|Deborah's Theme|Suuri gangsterisota
The Terminator|Brad Fiedel|1984|Terminator Theme|Terminator tuhoaja
Back to the Future|Alan Silvestri|1985|Back to the Future|Paluu tulevaisuuteen
Out of Africa|John Barry|1985|Out of Africa|Minun Afrikkani
The Mission|Ennio Morricone|1986|Gabriel's Oboe
Top Gun|Harold Faltermeyer|1986|Top Gun Anthem
The Last Emperor|Ryuichi Sakamoto|1987|The Last Emperor|Viimeinen keisari
The Big Blue|Éric Serra|1988|The Big Blue Overture|Suuri sininen;Le Grand Bleu
Cinema Paradiso|Ennio Morricone|1988|Cinema Paradiso
My Neighbor Totoro|Joe Hisaishi|1988|My Neighbor Totoro|Naapurini Totoro;Totoro
Batman|Danny Elfman|1989|The Batman Theme
Edward Scissorhands|Danny Elfman|1990|Ice Dance|Saksikäsi Edward
Dances with Wolves|John Barry|1990|The John Dunbar Theme|Tanssii susien kanssa
Home Alone|John Williams|1990|Somewhere in My Memory|Yksin kotona
The Last of the Mohicans|Trevor Jones|1992|Promentory|Viimeinen mohikaani
1492: Conquest of Paradise|Vangelis|1992|Conquest of Paradise|Paratiisin valloitus
Bram Stoker's Dracula|Wojciech Kilar|1992|Vampire Hunters|Dracula
Jurassic Park|John Williams|1993|Jurassic Park
Schindler's List|John Williams|1993|Schindler's List|Schindlerin lista
The Piano|Michael Nyman|1993|The Heart Asks Pleasure First
The Nightmare Before Christmas|Danny Elfman|1993|This Is Halloween|Painajainen ennen joulua
Forrest Gump|Alan Silvestri|1994|Forrest Gump
The Lion King|Hans Zimmer|1994|This Land|Leijonakuningas
The Shawshank Redemption|Thomas Newman|1994|Shawshank Redemption|Rita Hayworth - avain pakoon
Braveheart|James Horner|1995|For the Love of a Princess
Toy Story|Randy Newman|1995|You've Got a Friend in Me
Titanic|James Horner|1997|Hymn to the Sea
Princess Mononoke|Joe Hisaishi|1997|The Legend of Ashitaka|Prinsessa Mononoke
Life Is Beautiful|Nicola Piovani|1997|La vita è bella|Kaunis elämä;La vita è bella
Saving Private Ryan|John Williams|1998|Hymn to the Fallen|Pelastakaa sotamies Ryan
The Thin Red Line|Hans Zimmer|1998|Journey to the Line|Veteen piirretty viiva
American Beauty|Thomas Newman|1999|Any Other Name
Kikujiro|Joe Hisaishi|1999|Summer
Gladiator|Hans Zimmer|2000|Now We Are Free|Gladiaattori|Lisa Gerrard
Requiem for a Dream|Clint Mansell|2000|Lux Aeterna|Unelmien sielunmessu
Crouching Tiger, Hidden Dragon|Tan Dun|2000|Crouching Tiger Hidden Dragon|Hiipivä tiikeri, piilotettu lohikäärme
Amélie|Yann Tiersen|2001|Comptine d'un autre été
Harry Potter and the Philosopher's Stone|John Williams|2001|Hedwig's Theme|Harry Potter;Harry Potter ja viisasten kivi
The Lord of the Rings: The Fellowship of the Ring|Howard Shore|2001|Concerning Hobbits|The Lord of the Rings;Taru sormusten herrasta;Sormuksen ritarit
Spirited Away|Joe Hisaishi|2001|One Summer's Day|Henkien kätkemä
Monsters, Inc.|Randy Newman|2001|Monsters, Inc.|Monsterit Oy
Catch Me If You Can|John Williams|2002|Catch Me If You Can|Ota kiinni jos saat
Pirates of the Caribbean: The Curse of the Black Pearl|Klaus Badelt|2003|He's a Pirate|Pirates of the Caribbean;Mustan helmen kirous|Hans Zimmer
Howl's Moving Castle|Joe Hisaishi|2004|Merry-Go-Round of Life|Liikkuva linna
The Incredibles|Michael Giacchino|2004|The Incredits|Ihmeperhe
Pride & Prejudice|Dario Marianelli|2005|Dawn|Ylpeys ja ennakkoluulo
Brokeback Mountain|Gustavo Santaolalla|2005|The Wings
The Da Vinci Code|Hans Zimmer|2006|Chevaliers de Sangreal|Da Vinci -koodi
Casino Royale|David Arnold|2006|The Name's Bond
Atonement|Dario Marianelli|2007|Briony|Sovitus
Ratatouille|Michael Giacchino|2007|Ratatouille|Rottatouille
The Dark Knight|Hans Zimmer|2008|Why So Serious?|Yön ritari;Batman|James Newton Howard
Slumdog Millionaire|A.R. Rahman|2008|Jai Ho|Slummien miljonääri
WALL-E|Thomas Newman|2008|Define Dancing
Twilight|Carter Burwell|2008|Bella's Lullaby|Houkutus
Up|Michael Giacchino|2009|Married Life|Kohti korkeuksia
Avatar|James Horner|2009|Becoming One of the People
Inception|Hans Zimmer|2010|Time
How to Train Your Dragon|John Powell|2010|Test Drive|Näin koulutat lohikäärmeesi
The Social Network|Trent Reznor & Atticus Ross|2010|Hand Covers Bruise||Trent Reznor;Atticus Ross
The Avengers|Alan Silvestri|2012|The Avengers
Man of Steel|Hans Zimmer|2013|Flight|Superman
Interstellar|Hans Zimmer|2014|Cornfield Chase
The Grand Budapest Hotel|Alexandre Desplat|2014|Mr. Moustafa
The Theory of Everything|Jóhann Jóhannsson|2014|Cambridge, 1963|Kaiken teoria
Mad Max: Fury Road|Junkie XL|2015|Brothers in Arms|Mad Max|Tom Holkenborg
La La Land|Justin Hurwitz|2016|Mia & Sebastian's Theme
Black Panther|Ludwig Göransson|2018|Wakanda
Joker|Hildur Guðnadóttir|2019|Bathroom Dance
Dune|Hans Zimmer|2021|Paul's Dream|Dyyni
Oppenheimer|Ludwig Göransson|2023|Can You Hear the Music
"""


# Anime and J-pop: artist | title | year | the anime it is from | other titles | other artists.
# The other names are those that people type, and those that Apple Music uses in Finland,
# like "Where Our Blue Is" for Ao no Sumika. Checked in Apple Music's Finnish catalogue and
# with mac_check.py --anime; years are the first release, from MusicBrainz and Apple Music.
# Pegasus Fantasy is there only as covers: with sound, the game skips it and remembers that.
ANIME_SONGS = """
Ikimonogakari|Blue Bird|2008|Naruto Shippuden||いきものがかり
Masatoshi Ono|departure!|2011|Hunter × Hunter||
Yugo Kanno|Il vento d'oro|2018|JoJo's Bizarre Adventure: Golden Wind|Giorno's Theme;Golden Wind|
Coda|Fighting Gold|2018|JoJo's Bizarre Adventure: Golden Wind||
Hiroaki Tominaga|JoJo ~Sono Chi no Sadame~|2012|JoJo's Bizarre Adventure|Sono Chi no Sadame|Tommy Tominaga;Tominaga Tommy Hiroaki
TUYU|Compared Child|2020||Kuraberarekko|ツユ
TUYU|I'm Getting On the Bus to the Other World, See Ya!|2020||Ano Yo Iki no Bus ni Notte Saraba|ツユ
TUYU|Loser Girl|2020|||ツユ
Linked Horizon|Guren no Yumiya|2013|Attack on Titan|Crimson Bow and Arrow|
Linked Horizon|Shinzo wo Sasageyo!|2017|Attack on Titan|Shinzou wo Sasageyo!;Dedicate Your Hearts|
SiM|The Rumbling|2022|Attack on Titan||
Shinsei Kamattechan|Boku no Sensou|2020|Attack on Titan|My War|
TK from Ling tosite sigure|unravel|2014|Tokyo Ghoul||TK
LiSA|Gurenge|2019|Demon Slayer||
LiSA|homura|2020|Demon Slayer: Mugen Train||
LiSA|crossing field|2012|Sword Art Online||
Aimer|Zankyosanka|2021|Demon Slayer|Zankyōsanka|
Eir Aoi|IGNITE|2014|Sword Art Online II||
Eve|Kaikai Kitan|2020|Jujutsu Kaisen||
Tatsuya Kitani|Ao no Sumika|2023|Jujutsu Kaisen|Where Our Blue Is|
King Gnu|SPECIALZ|2023|Jujutsu Kaisen||
ALI|LOST IN PARADISE|2020|Jujutsu Kaisen||
YOASOBI|Idol|2023|Oshi no Ko|アイドル|
YOASOBI|Yoru ni Kakeru|2019||Racing into the Night|
Kenshi Yonezu|KICK BACK|2022|Chainsaw Man||
Kenshi Yonezu|Peace Sign|2017|My Hero Academia||
Kenshi Yonezu|Lemon|2018|||
DAOKO|Uchiage Hanabi|2017|Fireworks|Uchiagehanabi|Kenshi Yonezu
Official HIGE DANdism|Mixed Nuts|2022|Spy × Family||Higedan
Official HIGE DANdism|Pretender|2019|||Higedan
Creepy Nuts|Bling-Bang-Bang-Born|2024|Mashle||
Mrs. GREEN APPLE|Inferno|2019|Fire Force||
RADWIMPS|Zenzenzense|2016|Your Name|Zen Zen Zense|
RADWIMPS|Sparkle|2016|Your Name||
Yoko Takahashi|A Cruel Angel's Thesis|1995|Neon Genesis Evangelion|The Cruel Angel's Thesis;Zankoku na Tenshi no Teeze|
SEATBELTS|Tank!|1998|Cowboy Bebop||Yoko Kanno
YUI|again|2009|Fullmetal Alchemist: Brotherhood||
YUI|Rolling Star|2007|Bleach||
L'Arc~en~Ciel|READY STEADY GO|2004|Fullmetal Alchemist||
ASIAN KUNG-FU GENERATION|Rewrite|2004|Fullmetal Alchemist||AKFG
ASIAN KUNG-FU GENERATION|Haruka Kanata|2003|Naruto|Haruka Kanata 2024 version|AKFG
Porno Graffitti|Melissa|2003|Fullmetal Alchemist||
Sukima Switch|Golden Time Lover|2009|Fullmetal Alchemist: Brotherhood|Golden Time Rubber|Sukimaswitch
Goose house|Hikaru Nara|2014|Your Lie in April||
KANA-BOON|Silhouette|2014|Naruto Shippuden||
FLOW|GO!!!|2004|Naruto||
FLOW|Sign|2010|Naruto Shippuden||
little by little|Kanashimi wo Yasashisa ni|2003|Naruto|Kanashimi wo Yasashisani ni|
Hiroshi Kitadani|We Are!|1999|One Piece||Kitadani Hiroshi
Ado|New Genesis|2022|One Piece Film: Red|Shin Jidai|
Ado|Usseewa|2020|||
Hironobu Kageyama|CHA-LA HEAD-CHA-LA|1989|Dragon Ball Z||
JAM Project|THE HERO!!|2015|One-Punch Man|THE HERO!!: Ikareru Kobushi ni Hi o Tsukero|
Make-Up|Pegasus Fantasy|1986|Saint Seiya||
JUDY AND MARY|Sobakasu|1996|Rurouni Kenshin||
supercell|Kimi no Shiranai Monogatari|2009|Bakemonogatari|Kimino Shiranai Monogatari|
Aya Hirano|Hare Hare Yukai|2006|The Melancholy of Haruhi Suzumiya||Hirano Aya
Minami|Kawaki wo Ameku|2019|Domestic Girlfriend|Crying for Rain|
UNISON SQUARE GARDEN|Sugar Song to Bitter Step|2015|Blood Blockade Battlefront|Sugar Song and Bitter Step|
THE ORAL CIGARETTES|Kyouran Hey Kids!!|2015|Noragami Aragoto||
Kanako Ito|Hacking to the Gate|2011|Steins;Gate||Ito Kanako
fripSide|only my railgun|2009|A Certain Scientific Railgun||
ORANGE RANGE|Asterisk|2005|Bleach||
HIGH and MIGHTY COLOR|Ichirin no Hana|2006|Bleach||
Azumi Inoue|Tonari no Totoro|1988|My Neighbor Totoro|My Neighbor Totoro – Ending Theme Song;My Neighbor Totoro|Joe Hisaishi
Youmi Kimura|Itsumo Nando Demo|2001|Spirited Away|Always With Me|木村弓
Kyu Sakamoto|Ue o Muite Arukō|1961||Sukiyaki|
Mariya Takeuchi|Plastic Love|1984|||
Miki Matsubara|Mayonaka no Door ~Stay With Me|1979||Stay With Me|
Hikaru Utada|First Love|1999|||Utada Hikaru;Utada
Kyary Pamyu Pamyu|PONPONPON|2011|||
Fujii Kaze|Shinunoga E-Wa|2020|||
"""
# Artists that most people know, in the genres where the rest are for enthusiasts. With the
# setting "known" only these play from these genres. By region, since the two have their own.
WELL_KNOWN = {
"punk": """blink-182; Green Day; Ramones; Sex Pistols; Sum 41; The Clash; The Offspring; Billy Talent;
Pelle Miljoona; Klamydia""",
"electronic": """2 Unlimited; Alan Walker; Alice Deejay; Avicii; Basement Jaxx; Benny Benassi; Black Box;
Calvin Harris; Corona; Culture Beat; Daft Punk; David Guetta; deadmau5; Depeche Mode; Donna Summer; Eiffel 65;
Erasure; Eric Prydz; Faithless; Fatboy Slim; Gigi D'Agostino; Giorgio Moroder; Gorillaz; Haddaway; Inna;
Jean‐Michel Jarre; Kraftwerk; Kygo; La Bouche; Major Lazer; Moby; Mr. President; New Order;
Orchestral Manoeuvres in the Dark; Robert Miles; Scooter; Skrillex; Snap!; Stardust; Stromae;
Swedish House Mafia; Technotronic; The Chemical Brothers; The Human League; The Prodigy; Tiësto;
Bomfunk MC's; Darude; Yamboo""",
"hip-hop": """2Pac; 50 Cent; Beastie Boys; Black Eyed Peas; Busta Rhymes; Cardi B; Coolio; Cypress Hill;
Doja Cat; Dr. Dre; Drake; Eminem; Flo Rida; Fugees; Grandmaster Flash & The Furious Five; House of Pain;
JAY‐Z; Kanye West; Kendrick Lamar; Kris Kross; Lil Nas X; Lil Wayne; Macklemore & Ryan Lewis; MC Hammer;
Missy Elliott; Nelly; Nicki Minaj; OutKast; Run‐D.M.C.; Salt‐N‐Pepa; Shaggy; Sir Mix-a-Lot; Snoop Dogg;
The Notorious B.I.G.; The Sugarhill Gang; Travis Scott; Vanilla Ice; Warren G; Will Smith;
Brädi; Cheek; Elastinen; Fintelligens; Gasellit; Gettomasa; Isac Elliot; JVG; Mariska; Mikael Gabriel;
Paleface; Petri Nygård; Pyhimys; Raptori; Sexmane; Teflon Brothers; Uniikki; VilleGalle""",
"reggae/reggaeton": """Bad Bunny; Big Mountain; Bob Marley & The Wailers; Chaka Demus & Pliers; Daddy Yankee;
Desmond Dekker; Don Omar; Eddy Grant; Inner Circle; J Balvin; Jimmy Cliff; KAROL G; Luis Fonsi; Maxi Priest;
Peter Tosh; Sean Paul; Shaggy; UB40; Wayne Wonder;
Jukka Poika; Nopsajalka; Raappana; Soul Captain Band""",
}
WELL_KNOWN = {genre: {" ".join(n.split()) for n in names.split(";")}
              for genre, names in WELL_KNOWN.items()}
ERAS = [("Before 1920", 0, 1919, 8), ("1920-49", 1920, 1949, 7), ("1950s", 1950, 1959, 7),
        ("1960s", 1960, 1969, 13), ("1970s", 1970, 1979, 15), ("1980s", 1980, 1989, 16),
        ("1990s", 1990, 1999, 14), ("2000s", 2000, 2009, 10), ("2010s", 2010, 2019, 7),
        ("2020s", 2020, 9999, 3)]
GENRES = {"pop": 25, "rock": 20, "indie": 8, "punk": 5, "metal": 10, "jazz": 10, "classical": 10,
          "hip-hop": 10, "soul/funk/disco": 10, "electronic": 5, "progressive": 5, "reggae/reggaeton": 5,
          "anime/J-pop": 0, "lastenlaulut": 0}  # 0: only for those who choose it
KIDS = "lastenlaulut"  # its own game, and a slider at 0 for those who want some in others
FILM = "film music"    # only in its own game: there you name the film and the composer
ANIME = "anime/J-pop"  # its own list, with the anime that each song is from
FINNISH = {"iskelmä": 25, "pop": 25, "rock": 20, "indie": 5, "punk": 4, "metal": 10, "hip-hop": 8,
           "electronic": 4, "classical": 3, "jazz": 3, "soul/funk/disco": 3,
           "progressive": 3, "reggae/reggaeton": 4}
MAX_TOKENS = 5


def era_of(year):
    return next(name for name, a, b, _ in ERAS if a <= year <= b)


def plain(text):
    """Lower case, no accents, no bracketed parts, letters and digits only."""
    full = unicodedata.normalize("NFKD", (text or "").replace("&", " and ")).casefold()
    full = "".join(c for c in full if not unicodedata.combining(c))
    short = re.sub(r"[(\[].*?[)\]]", " ", full)
    short = re.sub(r"\s[-–]\s.*(remaster|version|mono|stereo|single).*$", " ", short)

    def squash(t):
        return "".join(c for c in t if c.isalnum())
    return squash(short) or squash(full)


def short_name(name):
    """"The Animals" and "Animals" are the same."""
    p = plain(name)
    return p[3:] if p.startswith("the") and len(p) > 5 else p


def words(text):
    text = unicodedata.normalize("NFKD", text or "").casefold()
    text = "".join(c for c in text if not unicodedata.combining(c))
    return set(re.findall(r"[^\W_]+", re.sub(r"['’]", "", text)))


@functools.lru_cache(maxsize=None)
def title_key(title):
    """The same for "Song", "Song (Live)", "Song - 2006 Mix" and "Song, Pt. 2"."""
    if ": " in title:
        return plain(title)
    short = re.split(r"\s[-–/]\s", re.sub(r"\s*[(\[].*?[)\]]", "", title))[0]
    return plain(re.sub(r",?\s+(part|pt\.?)\s+\w+$", "", short, flags=re.I)) or plain(title)


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, value):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False)
    for left in range(20, -1, -1):  # Windows refuses while another program has the file open:
        try:                        # a virus scanner or a report, for a moment
            os.replace(tmp, path)
            return
        except PermissionError:
            if not left:
                raise
            time.sleep(0.05)


# ---------- songs ----------

def region_of(s):
    return "FI" if s["country"] == "FI" or s["genre"] == KIDS else "INT"


def load_songs():
    songs, source = [], "300 built-in songs"
    indexed = read_json(os.path.join(HERE, "songs", "songs.json"), [])
    if len(indexed) >= 200:
        source = "your indexed list"
        groups = {}
        for s in indexed:
            s = dict(s, region=region_of(s))
            groups.setdefault((s["region"], s["genre"], era_of(s["year"])), []).append(s)
        for group in groups.values():  # fame compared within genre and era
            group.sort(key=lambda s: -s["listeners"])
            for i, s in enumerate(group):
                s["fame"] = 0.7 if s["genre"] == "classical" else 1 - i / len(group)
                s["from"] = "list"  # where it comes from, for the menu's Songs and library
                songs.append(s)
    else:
        for line in BUILT_IN.strip().splitlines():
            region, genre, year, tier, artist, title = line.split("|")
            songs.append({"artist": artist, "title": title, "year": int(year), "genre": genre,
                          "region": region, "fame": {"1": 1.0, "2": 0.6, "3": 0.25}[tier], "from": "built"})
    for s in read_json(EXTRA_FILE, []):
        songs.append(dict(s, region=region_of(s), fame=0.8, known=True, **{"from": "added"}))  # the players' choice
    for line in KIDS_SONGS.strip().splitlines():
        artist, title, year = line.split("|")
        songs.append({"artist": artist, "title": title, "year": int(year), "genre": KIDS,
                      "region": "FI", "fame": 0.8})
    for line in ANIME_SONGS.strip().splitlines():
        artist, title, year, anime, titles, artists = line.split("|")
        songs.append({"artist": artist, "title": title, "year": int(year), "genre": ANIME,
                      "region": "INT", "fame": 0.8, "anime": anime,
                      "titles": [n for n in titles.split(";") if n],
                      "artists": [n for n in artists.split(";") if n]})
    for line in FILM_MUSIC.strip().splitlines():
        film, composer, year, piece, names, others = (line + "||").split("|")[:6]
        songs.append({"artist": composer, "title": film, "year": int(year), "genre": FILM,
                      "region": "INT", "fame": 0.8, "track": piece,
                      "titles": [n for n in names.split(";") if n],
                      "artists": [composer.split()[-1]] + [n for n in others.split(";") if n]})
    fixes = read_json(CORRECTIONS_FILE, {})
    known = {genre: {plain(n) for n in names} for genre, names in WELL_KNOWN.items()}
    for s in songs:
        s.setdefault("from", "built")  # the curated lists: kids', anime, film music
        s["id"] = s["artist"] + " - " + s["title"] + " (film)" * (s["genre"] == FILM)
        fix = fixes.get(s["id"], {})
        s["year"] = int(fix.get("year", s["year"]))
        s["genre"] = fix.get("genre", s["genre"])
        s["also_artists"] = s.pop("artists", []) + list(fix.get("artists", []))
        s["also_titles"] = s.pop("titles", []) + list(fix.get("titles", []))
        s["era"] = era_of(s["year"])
        s["kids"] = s["genre"] == KIDS
        s["known"] = s.get("known") or (s["genre"] not in WELL_KNOWN
                                        or plain(s["artist"]) in known[s["genre"]])
    # The same song can be listed under several names, like "Song" and "Song - 2006 Mix".
    # Keep the best known one, with the earliest year.
    kept = {}
    for s in sorted(songs, key=lambda s: (s["kids"], -s["fame"])):
        if fixes.get(s["id"], {}).get("remove"):
            continue
        same = kept.setdefault((s["genre"] == FILM, short_name(s["artist"]),
                                title_key(s["title"])), s)
        same["known"] |= s["known"]
        same["kids"] |= s["kids"]  # a grown-ups' song can be a children's song too
        if same is not s and s["genre"] != "classical" and s["year"] < same["year"]:
            if "year" not in fixes.get(same["id"], {}):
                same["year"], same["era"] = s["year"], s["era"]
    return {s["id"]: s for s in kept.values()}, source


# ---------- the Music app ----------

SCAN = r"""
function run() {
  const music = Application('Music'), out = [], seen = {};
  function take(list, where) {
    const t = list.tracks, ids = t.persistentID();
    if (!ids.length) return;
    const n = t.name(), a = t.artist(), c = t.composer(), b = t.album(), d = t.duration();
    for (let i = 0; i < ids.length; i++) {
      if (seen[ids[i]]) continue;
      seen[ids[i]] = 1;
      out.push([ids[i], where, n[i], a[i], c[i], b[i], d[i]]);
    }
  }
  take(music.libraryPlaylists[0], '');
  const lists = music.userPlaylists();
  for (const p of lists) {
    try { if (!p.smart() && p.specialKind() === 'none') take(p, p.persistentID()); } catch (e) {}
  }
  return JSON.stringify(out);
}
"""

PLAY = """
on run argv
  set trackID to item 1 of argv
  set listID to item 2 of argv
  set startAt to (item 3 of argv) as integer
  tell application "Music"
    if listID is "" then
      set t to first track of library playlist 1 whose persistent ID is trackID
    else
      set t to first track of (first user playlist whose persistent ID is listID) whose persistent ID is trackID
    end if
    play t
    if startAt > 0 then
      try
        set player position to startAt
      end try
    end if
  end tell
end run
"""


class MusicApp:
    """The Music app on a Mac, by AppleScript. Every player app offers the same methods:
    version, problem, trouble, library, play_track, pause, resume, duration, position, seek,
    now_playing, is_playing, searcher and cover."""
    name = "Music"

    def script(self, code, *args, js=False, timeout=30):
        cmd = ["osascript"] + (["-l", "JavaScript"] if js else []) + ["-e", code] + list(args)
        try:
            done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise RuntimeError("The Music app didn't answer. Open it and try again.")
        if done.returncode:
            error = done.stderr.strip()
            if "-1743" in error or "not allowed" in error.lower():
                error = ("macOS blocked access to Music. Allow it in System Settings > "
                         "Privacy & Security > Automation, under Terminal.")
            raise RuntimeError(error)
        return done.stdout.strip()

    def tell(self, words):
        return self.script('tell application "Music" to ' + words)

    def number(self, words):
        try:
            return float(self.tell(words).replace(",", "."))  # Finnish decimal comma
        except (RuntimeError, ValueError):
            return None

    def version(self):
        return self.tell("get version")

    def problem(self):
        """Why sound can't work on this computer, or ""."""
        return "" if shutil.which("osascript") else "Sound needs a Mac with the Music app."

    def trouble(self):
        """What the players should do about the app before a game, or None."""
        return None  # Music comes with every Mac

    def library(self, songs):
        """{song id: (track, playlist, title, artist)} of the songs in your own library."""
        return match(songs, json.loads(self.script(SCAN, js=True, timeout=600)))

    def play_track(self, track, playlist):
        self.script(PLAY, track, playlist, "0")

    def pause(self):
        self.tell("pause")

    def resume(self):
        self.tell("play")

    def duration(self):
        return self.number("get duration of current track")

    def position(self):
        return self.number("get player position")

    def seek(self, seconds):
        self.tell("set player position to %d" % seconds)

    def now_playing(self):
        return self.tell("get name of current track")

    def is_playing(self):
        return "playing" in self.tell("get player state")

    def searcher(self):
        """What finds and starts songs that aren't in the library: here, clicking."""
        return Clicker()

    def cover(self, searcher, *text):
        """Hides the screen while the song is looked for, when everyone sees one screen."""
        return Curtain(searcher, *text)


class Player:
    """Plays songs in the Music app, one command at a time, in the background."""

    def __init__(self, app=None):
        self.app = app or MusicApp()  # the program that plays the music
        self.tracks = {}      # song id -> (track id, playlist id, title, artist): your library
        self.clicker = None   # finds and starts any other song, if you allow clicking
        self.setup_message = ""
        self.scanning = False
        self.state = "idle"   # idle, searching, playing, paused or error
        self.message = ""
        self.loaded = None    # the song that Music has ready
        self.wanted = None    # the song the game asked for last
        self.misses = []      # songs not found, in a row
        self.failures = 0     # songs that wouldn't start, in a row
        self.timer = None
        self.found = (None, [])  # the next song's search results, on Music's screen now
        self.asked = 0.0      # when the game asked for the song
        self.commands = queue.Queue()
        self.guard = threading.Lock()
        self.busy = threading.Lock()  # held while a command is carried out
        self.closing = False          # Songster is stopping: no more commands

    def can_play(self, song_id):
        return song_id in self.tracks or (self.clicker is not None and song_id not in MISSING)

    # The app's own commands, for mac_check.py and the tests.
    def script(self, code, *args, js=False, timeout=30):
        return self.app.script(code, *args, js=js, timeout=timeout)

    def tell(self, words):
        return self.app.tell(words)

    def number(self, words):
        return self.app.number(words)

    def scan(self, songs):
        """Which songs are in the library? Those start faster, without clicking."""
        if self.app.problem():
            self.setup_message = self.app.problem()
            return
        with self.guard:
            if self.scanning:
                return
            self.scanning = True
        try:
            self.tracks = self.app.library(songs)
            self.setup_message = ""
        except (RuntimeError, ValueError) as e:
            self.setup_message = str(e)
        self.scanning = False
        changed()

    # Called by the game; these return at once.

    def start(self, song, settings):
        self.wanted, self.asked = song["id"], time.time()
        self.set("searching")
        self.commands.put(("start", song, settings))

    def prepare(self, song, settings, answer):
        """Search for the next song while the players look at this answer."""
        if self.clicker and song["id"] not in self.tracks:
            self.commands.put(("prepare", song, settings, answer))

    def order(self, *command):
        self.commands.put(command)

    # Everything below runs in the background thread.

    def set(self, state, message=""):
        self.state, self.message = state, message
        changed()

    def work(self):
        while True:
            command = self.commands.get()
            with self.busy:
                self.obey(command)

    def obey(self, command):
        if self.closing:
            return
        try:
            getattr(self, "do_" + command[0])(*command[1:])
        except Exception as e:  # a failed song must never stop the game
            self.set("error", str(e) or repr(e))

    def do_start(self, song, settings):
        if song["id"] != self.wanted:  # the game has moved on already
            return self.moved_on()
        self.stop_timer()
        self.loaded = None
        ready = self.found[1] if self.found[0] == song["id"] else []
        self.found = (None, [])
        if song["id"] in self.tracks:
            track, playlist, *label = self.tracks[song["id"]]
            self.app.play_track(track, playlist)
        elif self.clicker:
            self.app.pause()
            one = settings["screens"] == 1
            with self.app.cover(self.clicker, next_player(song)) if one else contextlib.nullcontext():
                began = time.time()
                found, problem = self.clicker.play_found(ready), ""
                if not found:
                    ready = []
                    found, problem = self.clicker.play(song, began + 15)
                if found and problem and time.time() - began < 13:  # one more try
                    found, problem = self.clicker.play(song, began + 15)
            if song["id"] != self.wanted:
                self.app.pause()
                return self.moved_on()
            if not found:
                self.app.pause()
                self.misses.append(song["id"])
                if len(self.misses) < 5:
                    return replace_missing(song["id"], problem)
                self.forgive()
                raise RuntimeError("Five songs in a row weren't found. Check that %s is "
                                   "signed in and online, then try again." % self.app.name)
            if problem:  # it is in Apple Music, but wouldn't start: play something else
                self.app.pause()
                self.failures += 1
                if self.failures < 3:
                    return replace_missing(song["id"], problem, remember=False)
                self.failures = 0
                raise RuntimeError("Three songs in a row wouldn't start. " + problem)
            label = self.clicker.label
        else:
            raise RuntimeError("This song isn't in your %s library." % self.app.name)
        self.misses, self.failures = [], 0
        self.loaded = song["id"]
        if settings["start"] == "middle":
            self.app.seek((self.app.duration() or 180) * 0.35)
        log("playing", song["id"], "%.1f s" % (time.time() - self.asked),
            "found in advance" if ready else "")
        song_started(song["id"], self.playing(), *label)

    def do_prepare(self, song, settings, answer):
        for _ in range(3):
            if not is_queued(song["id"]) or song["id"] in self.tracks:
                return
            if settings["screens"] == 1:  # let everyone see the answer first
                until = time.time() + 5 * SPEED
                while time.time() < until:
                    time.sleep(0.2)
                    if not is_queued(song["id"]):
                        return
                with self.app.cover(self.clicker, *answer):
                    options, problem = self.clicker.find(song)
            else:
                options, problem = self.clicker.find(song)
            if options:
                self.misses, self.found = [], (song["id"], options)
                return
            if problem != "not found":
                return  # the search failed: it is tried again when the song's turn comes
            self.misses.append(song["id"])
            if len(self.misses) >= 5:
                return self.forgive()
            song = replace_queued(song["id"], problem)
            if not song:
                return

    def forgive(self):
        """So many missing songs in a row can't be true: don't blame the songs."""
        for i in self.misses:
            MISSING.pop(i, None)
        write_json(MISSING_FILE, MISSING)
        self.misses = []

    def moved_on(self):
        if self.wanted is None:
            self.set("idle")

    def playing(self):
        """Stop just before the end, or Music would go on to another song."""
        length = self.app.duration() or 180
        left = max(1, length - (self.app.position() or 0) - 2)
        self.stop_timer()
        self.timer = threading.Timer(left, self.order, ("pause",))
        self.timer.daemon = True
        self.timer.start()
        self.set("playing")
        return left

    def close(self):
        """Ctrl + C: the music stops, and no command still waiting starts it again."""
        self.closing = True
        self.stop_timer()
        self.busy.acquire(timeout=5)  # one under way may finish first, but not for long
        self.app.pause()

    def stop_timer(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None

    def do_pause(self):
        self.stop_timer()
        self.app.pause()
        if self.state == "playing":
            self.set("paused")

    def do_resume(self):
        if self.loaded and self.loaded == self.wanted:
            self.app.resume()
            self.playing()

    def do_move(self, seconds):
        """Jump ahead, or back to the start when seconds is 0."""
        if not self.loaded or self.loaded != self.wanted:
            return
        length = self.app.duration() or 180
        now = self.app.position() or 0
        self.app.seek(0 if not seconds else (now + seconds) % max(1, length - 20))
        self.app.resume()
        self.playing()


# ---------- songs outside the library: search and click in Music ----------

SONG_WORDS = {"song", "kappale", "låt"}  # Music's label in English, Finnish, Swedish
OTHER_VERSION = re.compile(r"\b(live|mix|remix|edit|edition|karaoke|instrumental|acoustic|demo|"
                           r"cover|tribute|rerecorded|re-recorded|unreleased|update|sped|slowed|"
                           r"tv size|version|ver|orchestra)\b|\(\d{4}\)", re.I)

# Whole numbers only: with Finnish settings macOS writes 512.5 as "512,5".
CENTER = """
                            set {x, y} to position of %s
                            set {w, h} to size of %s
                            set cx to (x + w / 2) div 1
                            set cy to (y + h / 2) div 1
                            return (cx as text) & "|" & (cy as text) & "|" & d"""


FRONT = 'tell application "System Events" to name of first process whose frontmost is true'

CURTAIN = r"""
ObjC.import('AppKit');
function run(argv) {
  const app = $.NSApplication.sharedApplication;
  app.setActivationPolicy(1);  // no Dock icon, and it never takes the focus
  const colour = (r, g, b) => $.NSColor.colorWithSRGBRedGreenBlueAlpha(r / 255, g / 255, b / 255, 1);
  const windows = [], screens = $.NSScreen.screens;
  for (let i = 0; i < screens.count; i++) {
    const f = screens.objectAtIndex(i).frame;
    const w = $.NSWindow.alloc.initWithContentRectStyleMaskBackingDefer(f, 0, 2, false);
    w.level = 1000;               // above every other window
    w.ignoresMouseEvents = true;  // clicks go through to Music underneath
    w.collectionBehavior = 1 | 16 | 256;  // on every desktop, also over full screen
    w.backgroundColor = colour(34, 28, 43);
    const add = (text, size, y, c, bold) => {
      const t = $.NSTextField.labelWithString(text);
      t.font = bold ? $.NSFont.boldSystemFontOfSize(size) : $.NSFont.systemFontOfSize(size);
      t.textColor = c;
      t.alignment = 1;  // centred
      t.frame = $.NSMakeRect(0, f.size.height * y, f.size.width, size * 1.5);
      w.contentView.addSubview(t);
    };
    add(argv[0], 54, 0.52, colour(246, 240, 230), true);
    add(argv[1], 26, 0.44, colour(191, 178, 198), false);
    w.orderFrontRegardless;
    windows.push(w);
  }
  $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(30));
}
"""


class Curtain:
    """One screen only: hides Music, and so the song's title, while the game searches."""

    def __init__(self, clicker, title, text="Finding the next song..."):
        self.clicker, self.texts = clicker, [title, text]

    def __enter__(self):
        ok, front = self.clicker.app.run_applescript(FRONT)
        self.front = front.strip() if ok and '"' not in front else ""
        self.process = subprocess.Popen(
            ["osascript", "-l", "JavaScript", "-e", CURTAIN] + self.texts,
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        time.sleep(0.6)
        if self.process.poll() is not None:
            log("curtain failed", self.process.stderr.read().decode(errors="replace").strip())
        return self

    def __exit__(self, *error):
        self.clicker.hide()
        if self.front and self.front != "Music":
            self.clicker.app.run_applescript('tell application "System Events" to set frontmost '
                                             'of process "%s" to true' % self.front)
        time.sleep(0.4)
        self.process.terminate()  # lift the curtain when the game is in front again


class Clicker:
    """Uses the click functions of applemusic-mcp (MIT licence), Music app only."""

    def __init__(self):
        if sys.version_info < (3, 10):
            raise RuntimeError("Clicking needs Python 3.10 or newer. Start the game with "
                               "python3.13, like the playback test.")
        os.environ["APPLEMUSIC_LEVEL"] = "music"  # no logins, no network
        os.environ["APPLEMUSIC_ALLOW_UI"] = "1"   # you allowed it with --allow-clicking
        sys.path.insert(0, os.path.join(HERE, "lib"))
        try:
            from applemusic_mcp import applescript, macperms
        except ImportError:
            raise RuntimeError("The lib folder is missing. Run ./setup_wizard.command in the "
                               "game's folder once.")
        self.app = applescript
        self.label = ("", "")  # how Music names the song that was clicked
        if macperms.accessibility() is False:
            raise RuntimeError("Terminal isn't allowed to click. Turn it on in System Settings > "
                               "Privacy & Security > %s, then restart the game."
                               % macperms.ui_permission())

    def look_up(self, query):
        """(did the search work?, results, what went wrong)"""
        ok, results, why = self.app.ui_search_catalog(self.typeable(query))
        return ok, self.settled(results) if ok else [], why

    def find(self, song):
        """(the results that are this song, best first; what went wrong or "")"""
        title, options, results = plain_title(song["title"]), [], []
        queries = [song["artist"] + " " + title]
        if song["genre"] == FILM:
            film = title.split(": ")[0]
            queries = ["%s %s" % (song["artist"], song["track"])
                       + (" " + film) * (not words(film) <= words(song["track"]))]
        if song["genre"] == KIDS and " " in title:  # not on Apple Music? Then by anyone.
            queries.append(title + " lastenlaulu")
        if song["genre"] == ANIME and song["also_titles"]:  # by the name Music gives it
            queries.append(song["artist"] + " " + plain_title(song["also_titles"][0]))
        for n, query in enumerate(queries):
            ok, results, why = self.look_up(query)
            if not ok:
                log("search failed", song["id"], why)
                return [], "Couldn't search in %s: %s" % (PLAYER.app.name, why)
            options = self.matches(results, song, any_artist=n > 0)
            if options:
                break
        if not options:
            log("not found", song["id"], "results: " + "; ".join(
                "%s [%s]" % (r["name"], " / ".join(self.kind_and_artist(r))) for r in results[:8]))
        return options, "" if options else "not found"

    def play(self, song, until=float("inf")):
        """(found in Apple Music?, what went wrong or "")"""
        options, problem = self.find(song)
        if not options:
            return problem != "not found", problem
        until = min(until, time.time() + 12)  # the curtain lasts only 30 s
        for target in options[:3]:  # often the same song on several albums
            if time.time() > until:
                break
            problem = self.click(target)
            if not problem:
                break
            log("click failed", song["id"], "row %d: %s" % (target["index"], target["name"]), problem)
        return True, problem

    def play_found(self, options):
        """Click a song that was searched for in advance, if it is still on the screen."""
        return bool(options) and not self.click(options[0])

    def settled(self, results):
        """Wait until Music has stopped adding and moving search results."""
        for _ in range(5):
            time.sleep(0.35)
            ok, raw = self.app._wait_for_top_results()
            latest = self.app._parse_top_results(raw) if ok and raw else results
            if [r["name"] for r in latest] == [r["name"] for r in results]:
                return latest
            results = latest
        return results

    @staticmethod
    def typeable(text):
        """Keep Finnish letters; drop accents that the keyboard may lack."""
        out = []
        for c in text.replace("’", "'").replace("‐", "-"):
            if c.lower() not in "åäö":
                c = "".join(x for x in unicodedata.normalize("NFKD", c)
                            if not unicodedata.combining(x))
            out.append(c)
        return "".join(out)

    @staticmethod
    def kind_and_artist(result):
        """Music labels a row like "Song · Rick Astley", with varying spaces."""
        label = "%s · %s" % (result["type"], result.get("artist", ""))
        label = "".join(c for c in label if unicodedata.category(c) != "Cf")
        # Music 1.7 adds the lyrics that matched: "Bon Jovi, Lyrics: “It's my life”".
        label = re.sub(r",\s*[^,]*:\s*[“\"].*$", "", label)
        parts = [p.strip(" ,\ufffc") for p in re.split(r"\s*[·•∙‧・]\s*", label)]
        parts = [p for p in parts if p] + ["", ""]
        return parts[0], parts[1]

    def matches(self, results, song, any_artist=False):
        """The results that are this song, best first."""
        options = []
        for order, r in enumerate(results):
            kind, theirs = self.kind_and_artist(r)
            if kind.casefold() not in SONG_WORDS or not theirs:
                continue
            if song["genre"] == "classical":  # listed under the performer
                if not work_words(song)[1] <= words(r["name"]):
                    continue
            elif song["genre"] == FILM:
                if not is_film_piece(song, r["name"], theirs):
                    continue
            elif song["genre"] == ANIME:  # Music names many of them its own way
                titles = {plain(n) for n in [song["title"]] + song["also_titles"]}
                artists = [a for a in map(short_name, [song["artist"]] + song["also_artists"]) if a]
                b = short_name(theirs)
                if plain(r["name"]) not in titles or not any(a in b or b in a for a in artists):
                    continue
            else:
                a, b = short_name(song["artist"]), short_name(theirs)
                if (plain(r["name"]) != plain(song["title"])
                        or not (a in b or b in a
                                or any_artist and not OTHER_VERSION.search(theirs))):
                    continue
            other = bool(OTHER_VERSION.search(r["name"])) and not OTHER_VERSION.search(song["title"])
            name = song.get("track") or song["title"]
            options.append((other, r["name"].casefold() != name.casefold(), order, r))
        options.sort(key=lambda o: o[:3])  # a live version only if there is nothing better
        return [o[3] for o in options if o[0] == options[0][0]]

    def ask_row(self, number, body):
        ok, text = self.app.run_applescript("""
tell application "System Events"
    tell process "Music"
        set topResults to list 1 of list 1 of %s
        set idx to 0
        repeat with e in (every UI element of topResults)
            try
                if (class of e as text) is "UI element" then
                    set d to description of e
                    if d is not "Top Results" and d is not "group" then
                        set idx to idx + 1
                        if idx is %d then
%s
                        end if
                    end if
                end if
            end try
        end repeat
        return "NOT_FOUND"
    end tell
end tell""" % (self.app._SCROLL_AREA, number, body))
        spot = re.fullmatch(r"\s*(-?\d+)\|(-?\d+)\|(.*)", text or "", re.S)
        return (int(spot[1]), int(spot[2]), spot[3]) if ok and spot else None

    def click(self, target):
        """Point at the result, wait for its Play button, click. "" when it plays."""
        app, number = self.app, target["index"]
        self.label = (target["name"], self.kind_and_artist(target)[1])
        if target.get("id"):  # macOS 27 shows cards: press the card by its Apple Music id
            pressed, why = app._play_search_card(target)
            if self.started(target["name"]):
                return ""
            return "The song didn't start (%s; Music showed %s)." % (why, self.seen)
        ok, front = app.run_applescript(FRONT)
        if not ok or front.strip() != "Music":  # it takes a second, so only when needed
            app._ensure_music_frontmost()
        row = self.ask_row(number, CENTER % ("e", "e"))
        if not row:
            return "Couldn't find the song's place on the screen."
        if not plain(row[2]).startswith(plain(target["name"])):  # may go on "..., Song · Artist"
            return "The search results moved."
        button = None
        for _ in range(3):
            app._hover_with_nudge(*row[:2])
            until = time.time() + 1.2
            while not button and time.time() < until:
                time.sleep(0.1)
                button = self.ask_row(number, CENTER % ("checkbox 1 of e", "checkbox 1 of e"))
            if button:
                break
        if button:
            sent = app._jxa_mouse_click(*button[:2])
        else:  # some rows show no Play button, but a double-click plays them
            sent = app._jxa_mouse_double_click(*row[:2])
        if not sent:
            return "The click didn't go through."
        if self.started(target["name"]):
            return ""
        if not button:
            return "Music didn't show a Play button."
        return "The song didn't start (Music showed %s)." % self.seen

    def started(self, name):
        """Is this song playing, and moving forward? A track that Apple Music can't stream
        here stays at 0:00, though Music says that it plays."""
        until, first = time.time() + 6, None
        self.seen = "nothing"  # what Music showed, for the log when it didn't start
        while time.time() < until:
            time.sleep(0.25)
            try:
                now, on = PLAYER.app.now_playing(), PLAYER.app.is_playing()
                self.seen = "%r, %s" % (now, "playing" if on else "not playing")
                if plain(name) in plain(now) and on:
                    at = PLAYER.app.position()
                    self.seen += ", at %s s" % at
                    if at is None:
                        return True  # Music doesn't say: trust the state, as before
                    if first is not None and at > first:
                        return True
                    first = at if first is None else first
            except RuntimeError:
                pass  # nothing is loaded yet
        return False

    def hide(self):
        """One screen only: put Music away so that it doesn't show the title."""
        self.app.run_applescript('tell application "System Events" to '
                                 'set visible of process "Music" to false')


def plain_title(title):
    """Search text without "(2011 Remaster)" and the like."""
    return re.sub(r"\s[(\[].*$", "", title) or title


def next_player(song):
    with LOCK:
        return GAME.on_stage() if GAME and GAME.d["song"]["id"] == song["id"] else "Songster"


def queue_next():
    """The answer is on the screen: choose the next song now and look for it."""
    d = GAME.d if GAME else None
    if (not d or d["phase"] != "revealed" or d.get("queued") or not d["settings"]["sound"]
            or d["settings"]["screens"] == 1 and time.time() - PHONE_SEEN > 15):
        return  # one screen and no phones: a cover would only hide the buttons
    try:
        d["queued"] = GAME.draw()
    except Oops:
        return  # said when they ask for the next song
    song = d["song"]
    PLAYER.prepare(d["queued"], d["settings"], [
        "%d" % song["year"], "%s \u2013 %s" % (song["artist"], song["title"])])


def is_queued(song_id):
    with LOCK:
        return bool(GAME) and (GAME.d.get("queued") or {}).get("id") == song_id


def replace_queued(song_id, reason):
    """Apple Music doesn't have the next song: choose another before anyone notices."""
    with LOCK:
        MISSING[song_id] = reason
        write_json(MISSING_FILE, MISSING)
        if not is_queued(song_id):
            return None
        try:
            GAME.d["queued"] = GAME.draw()
        except Oops:
            GAME.d["queued"] = None
        write_json(SAVE_FILE, GAME.d)
        return GAME.d["queued"]


def replace_missing(song_id, reason, remember=True):
    """The song can't be played: draw another. Remember it if Apple Music doesn't have it."""
    global GAME
    with LOCK:
        if remember:
            MISSING[song_id] = reason
            write_json(MISSING_FILE, MISSING)
        if not GAME or GAME.d["phase"] != "guess" or GAME.d["song"]["id"] != song_id:
            return
        trial = open_game(copy.deepcopy(GAME.d))
        try:
            trial.next_song()
        except Oops as e:
            PLAYER.set("error", str(e))
            return
        trial.d["round"] = GAME.d["round"]  # same turn: nobody heard the other song
        trial.d["paused"] = GAME.d.get("paused")
        GAME = trial
        record("missing", GAME)
        write_json(SAVE_FILE, GAME.d)
        PLAYER.start(GAME.d["song"], GAME.d["settings"])


UNWANTED = re.compile(r"\b(live|karaoke|remix|tribute|cover|instrumental|demo|acoustic)\b", re.I)


def work_words(song):
    """What a recording of a classical work must mention."""
    name = song["artist"].split()
    surname = words(name[-2] if name[-1] in ("I", "II") else name[-1])
    return surname, words(song["title"].split(": ")[-1]) - {"the", "a", "in", "no", "of", "op"}


def is_film_piece(song, name, artist):
    """Is this the piece from the film, by its composer?"""
    need = words(song["track"]) - {"the", "a", "of", "from", "theme", "in"}
    composer = [words(n) for n in [song["artist"].split()[-1]] + song["also_artists"][1:]]
    return (need or words(song["track"])) <= words(name) and any(
        c <= words(artist) for c in composer)


def match(songs, rows):
    """Find each song among the library tracks."""
    by_title = {}
    for r in rows:
        by_title.setdefault(short_name(r[2]), []).append(r)
    found = {}

    for s in songs.values():
        options = []
        if s["genre"] == "classical":
            surname, need = work_words(s)
            for r in rows:
                if need <= words(r[2]) and surname & (words(r[4]) | words(r[3]) | words(r[2])):
                    options.append(r)
        elif s["genre"] == FILM:
            options = [r for r in rows if is_film_piece(s, r[2], r[3])]
        else:
            artist = short_name(s["artist"])
            for r in by_title.get(short_name(s["title"]), []):
                theirs = short_name(r[3])
                if theirs and (artist in theirs or theirs in artist):
                    options.append(r)
        if options:
            wanted = (s.get("track") or s["title"]).casefold()
            best = min(options, key=lambda r: (
                bool(UNWANTED.search("%s %s" % (r[2], r[5]))) and not UNWANTED.search(wanted),
                r[2].casefold() != wanted, len(r[2])))
            found[s["id"]] = (best[0], best[1], best[2], best[3])
    return found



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

# ---------- a Mac: the Spotify app ----------
# Spotify's Mac app takes script commands: play a track by its id, pause, jump, and say what
# plays. Its search results are read the way a screen reader reads them (macOS accessibility):
# a song is a "Play ..." button followed by a link to the track, as on Windows, so the same
# spotify_rows() chooses among them. The chosen song is played by its id, and checked by it.
# Checked with dev/spotify_mac_probe.py on macOS 26.6 with Spotify 1.3.

SPOTIFY_MAC = ("/Applications/Spotify.app", os.path.expanduser("~/Applications/Spotify.app"))
# Spotify shows its page to a reader only when started with Chrome's options: the first makes
# the page readable (asking a running Spotify is refused: dev/spotify_mac_probe.py --ask-test),
# the others keep it drawing its results under the game's cover, which hides it completely.
READABLE = ("--force-renderer-accessibility", "--disable-backgrounding-occluded-windows",
            "--disable-renderer-backgrounding", "--disable-background-timer-throttling")


class MacReader:
    """Reads an app's window with macOS's accessibility functions, called directly: thousands
    of elements in well under a second. The game's Terminal needs the Accessibility permission,
    the same one that clicking in Music needs."""

    def __init__(self):
        import ctypes
        import ctypes.util
        self.c = ctypes
        ax = ctypes.cdll.LoadLibrary(ctypes.util.find_library("ApplicationServices"))
        cf = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreFoundation"))
        P = ctypes.c_void_p
        for f, res, args in (
                (ax.AXUIElementCreateApplication, P, [ctypes.c_int]),
                (ax.AXUIElementCopyAttributeValue, ctypes.c_int, [P, P, ctypes.POINTER(P)]),
                (ax.AXUIElementSetAttributeValue, ctypes.c_int, [P, P, P]),
                (ax.AXIsProcessTrusted, ctypes.c_bool, []),
                (cf.CFStringCreateWithCString, P, [P, ctypes.c_char_p, ctypes.c_uint32]),
                (cf.CFStringGetCString, ctypes.c_bool, [P, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]),
                (cf.CFGetTypeID, ctypes.c_ulong, [P]), (cf.CFStringGetTypeID, ctypes.c_ulong, []),
                (cf.CFArrayGetTypeID, ctypes.c_ulong, []), (cf.CFURLGetTypeID, ctypes.c_ulong, []),
                (cf.CFArrayGetCount, ctypes.c_long, [P]),
                (cf.CFArrayGetValueAtIndex, P, [P, ctypes.c_long]),
                (cf.CFURLGetString, P, [P]), (cf.CFRelease, None, [P])):
            f.restype, f.argtypes = res, args
        self.ax, self.cf, self.names, self.asked = ax, cf, {}, set()

    def trusted(self):
        return bool(self.ax.AXIsProcessTrusted())

    def name(self, text):
        if text not in self.names:
            self.names[text] = self.cf.CFStringCreateWithCString(None, text.encode(), 0x08000100)
        return self.names[text]

    def text(self, ref):
        cf = self.cf
        if not ref:
            return ""
        kind = cf.CFGetTypeID(ref)
        if kind == cf.CFURLGetTypeID():
            ref, kind = cf.CFURLGetString(ref), cf.CFStringGetTypeID()
        if kind != cf.CFStringGetTypeID():
            return ""
        buf = self.c.create_string_buffer(2048)
        return buf.value.decode("utf-8", "replace") if cf.CFStringGetCString(
            ref, buf, 2048, 0x08000100) else ""

    def get(self, element, attribute):
        value = self.c.c_void_p()
        if self.ax.AXUIElementCopyAttributeValue(element, self.name(attribute),
                                                 self.c.byref(value)) != 0:
            return None
        return value.value

    def kids(self, ref):
        cf = self.cf
        if not ref or cf.CFGetTypeID(ref) != cf.CFArrayGetTypeID():
            return []
        return [cf.CFArrayGetValueAtIndex(ref, i) for i in range(cf.CFArrayGetCount(ref))]

    def ask_for_the_page(self, app, pid):
        """Chrome-based apps like Spotify show their page to a reader only when asked, once
        each time they start. Without it the window has no songs in it at all."""
        if pid in self.asked:
            return
        true = self.c.c_void_p.in_dll(self.cf, "kCFBooleanTrue")
        for name in ("AXManualAccessibility", "AXEnhancedUserInterface"):
            self.ax.AXUIElementSetAttributeValue(app, self.name(name), true)
        self.asked.add(pid)
        time.sleep(1.0)  # the page is built for the reader

    def items(self, pid, limit=6000, seconds=3.0):
        """[(kind, name, address, None)] of the windows, in reading order, as spotify_rows()
        reads them: BUTTON and LINK as on Windows, and 0 for everything else."""
        kinds = {"AXButton": BUTTON, "AXLink": LINK}
        app = self.ax.AXUIElementCreateApplication(pid)
        self.ask_for_the_page(app, pid)
        began, out = time.time(), []
        stack = [(w, 0) for w in self.kids(self.get(app, "AXWindows"))][::-1]
        while stack and len(out) < limit and time.time() - began < seconds:
            element, depth = stack.pop()
            name = (self.text(self.get(element, "AXDescription"))
                    or self.text(self.get(element, "AXTitle"))
                    or self.text(self.get(element, "AXValue")))
            out.append((kinds.get(self.text(self.get(element, "AXRole")), 0), name,
                        self.text(self.get(element, "AXURL")), None))
            if depth < 60:
                stack.extend((k, depth + 1) for k in self.kids(self.get(element, "AXChildren"))[::-1])
        return out


def osa(code, timeout=20):
    """Runs AppleScript; its answer, or RuntimeError."""
    try:
        done = subprocess.run(["osascript", "-e", code], capture_output=True, text=True,
                              timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Spotify didn't answer. Open it and try again.")
    if done.returncode:
        error = done.stderr.strip()
        if "-1743" in error or "not allowed" in error.lower():
            error = ("macOS blocked access to Spotify. Allow it in System Settings > Privacy & "
                     "Security > Automation, under Terminal.")
        raise RuntimeError(error)
    return done.stdout.strip()


def spotify_pid():
    """The running Spotify app's process number, or None."""
    try:
        done = subprocess.run(["pgrep", "-x", "Spotify"], capture_output=True, text=True,
                              timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return int(done.stdout.split()[0]) if done.stdout.split() else None


def started_with(pid):
    """How a process was started: its command line."""
    try:
        return subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True,
                              text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def start_spotify():
    subprocess.run(["open", "-a", "Spotify", "--args", *READABLE], capture_output=True, timeout=30)


def search_words(query):
    """What Spotify is asked to search for: letters, numbers and spaces. An apostrophe, as in
    "It's My Life", left the search unopened; Spotify's search ignores such marks anyway."""
    return " ".join(re.findall(r"[^\W_]+", re.sub(r"['’]", "", query)))


class MacSpotifyScreen:
    """Spotify's window: open a search, read what it shows, put it away."""

    def __init__(self, reader=None, run=None, pid=None, command=None, start=None):
        self.reader, self.run = reader, run or (lambda code, timeout=20: osa(code, timeout))
        self.pid = pid or (lambda: spotify_pid())
        self.command = command or (lambda pid: started_with(pid))
        self.start = start or (lambda: start_spotify())
        self.searched = False  # the first search of a game comes after a pause

    def readable(self):
        """Make sure that Spotify runs so that its search results can be read: started by
        Songster, or started again, once, if it runs without the option."""
        pid = self.pid()
        if pid and all(option in self.command(pid) for option in READABLE):
            return
        if pid:
            log("spotify", "started again, so that its results can be read")
            try:
                self.run('tell application "Spotify" to quit')
            except RuntimeError:
                pass
            until = time.time() + 10
            while self.pid() and time.time() < until:
                time.sleep(0.3)
        self.start()
        until = time.time() + 20
        while time.time() < until:  # running, and its window has more than a frame
            time.sleep(0.5)
            pid = self.pid()
            if pid and self.reader and len(self.reader.items(pid, limit=300, seconds=1.0)) >= 100:
                return
        raise RuntimeError("Spotify didn't start. Open it, sign in, and try again.")

    def open(self, query):
        self.readable()
        self.run('tell application "Spotify" to activate')
        if not self.searched:  # Spotify coming to the front dropped the first search's link
            time.sleep(1.5)
            self.searched = True
        self.run('open location "spotify:search:%s"' % urllib.parse.quote(search_words(query), safe=""))

    def items(self):
        pid = self.pid()
        return self.reader.items(pid) if pid and self.reader else []

    def hide(self):
        self.run('tell application "System Events" to set visible of process "Spotify" to false')


class MacScripts:
    """What Curtain asks of a searcher's app: AppleScript, answered as (ok, text)."""

    def __init__(self, run=None):
        self.run = run or (lambda code, timeout=20: osa(code, timeout))

    def run_applescript(self, code):
        try:
            return True, self.run(code)
        except RuntimeError as e:
            return False, str(e)


class MacSpotifySearcher(SpotifySearcher):
    """Reads Spotify's results like on Windows; plays the chosen one by its id."""

    def __init__(self, screen=None, scripts=None):
        super().__init__(screen or MacSpotifyScreen())
        self.app = scripts or MacScripts()

    def look_up(self, query):
        """(did the search work?, results, what went wrong). The page has no name to wait
        for on a Mac: the results are fresh when they stay the same and aren't the last ones."""
        old = set()
        if query != self.asked:
            old = self.ids | {r["id"] for r in spotify_rows(self.screen.items())}
        self.asked = query
        try:
            self.screen.open(query)
        except RuntimeError as e:
            return False, [], str(e)
        began, empty, last, seen, tries, again = time.time(), None, None, 0, [], False
        while time.time() - began < 20:
            time.sleep(0.3)
            items = self.screen.items()
            seen = len(items)
            rows = spotify_rows(items)
            ids = [r["id"] for r in rows]
            tries.append("%d/%d/%d%s" % (seen, len(ids), len(old & set(ids)),
                                         "=" if ids and ids == last else ""))
            if ids and ids == last and 2 * len(old & set(ids)) < len(ids):
                self.ids = set(ids)
                return True, rows, ""
            empty = None if ids else empty or time.time()
            if empty and time.time() - empty > 5 and not again:
                # The first search after Spotify starts can come up empty for a while: open
                # it once more before it counts, or a song would be thought missing for good.
                log("spotify results", query, "none yet in %d elements: searching again" % seen)
                again, empty = True, None
                try:
                    self.screen.open(query)
                except RuntimeError as e:
                    return False, [], str(e)
                continue
            if empty and time.time() - empty > 5:
                log("spotify results", query, "none in a window of %d elements" % seen)
                return True, [], ""
            last = ids
        # Each reading: elements / songs / songs shared with the last search, "=" if the same
        # songs as the reading before. Tells what never settled.
        log("spotify results", query, "never settled: " + " ".join(tries[-12:]),
            "first: " + "; ".join(r["name"] for r in spotify_rows(self.screen.items())[:3]))
        return False, [], "Spotify didn't show the results. Check that it is open and signed in."

    def click(self, target):
        """Play the song by its id. "" when that song plays and moves."""
        self.label = (target["name"], target["artist"])
        try:
            PLAYER.app.play_id(target["id"])
        except RuntimeError as e:
            return str(e)
        if not self.started(target["name"]):
            return "The song didn't start (Spotify showed %s)." % self.seen
        if PLAYER.app.track_id() != target["id"]:
            return "Another song started (Spotify played %s)." % PLAYER.app.track_id()
        if (PLAYER.app.position() or 0) > 5:  # it was already half played: from the beginning
            PLAYER.app.seek(0)
        return ""

    def hide(self):
        try:
            self.screen.hide()
        except RuntimeError:
            pass


class MacSpotifyApp:
    """The Spotify app on a Mac, by AppleScript. Offers the same methods as MusicApp."""
    name = "Spotify"

    def __init__(self, run=None, reader=None, installed=None, pid=None, command=None, start=None):
        self.run = run or (lambda code, timeout=20: osa(code, timeout))
        self.reader, self.pid = reader, pid or (lambda: spotify_pid())
        self.command, self.start = command, start
        self.installed = installed or (lambda: any(os.path.isdir(p) for p in SPOTIFY_MAC))

    def tell(self, words, timeout=20):
        return self.run('tell application "Spotify" to ' + words, timeout=timeout)

    def number(self, words):
        try:
            return float(self.tell(words).replace(",", "."))
        except (RuntimeError, ValueError):
            return None

    def problem(self):
        return "" if self.installed() else (
            "Spotify isn't installed on this Mac. Install it from spotify.com and sign in.")

    def trouble(self):
        """What the players should do about Spotify, or None. "stops": sound can't work."""
        if self.problem():
            return {"text": self.problem(), "stops": True,
                    "link": "https://www.spotify.com/download/mac/", "name": "Get Spotify"}
        if not self.pid():
            return {"text": "Spotify isn't open. Open it and sign in.", "stops": True,
                    "link": "spotify:", "name": "Open Spotify"}
        return None

    def version(self):
        return self.tell("get version")

    def library(self, songs):
        return {}  # Spotify's songs are all searched for

    def play_track(self, track, playlist):
        raise RuntimeError("Spotify's songs are searched for: there is no library to play from.")

    def play_id(self, track_id):
        self.tell('play track "spotify:track:%s"' % track_id)

    def track_id(self):
        try:
            return self.tell("get id of current track").rsplit(":", 1)[-1]
        except RuntimeError:
            return ""

    def pause(self):
        self.tell("pause")

    def resume(self):
        self.tell("play")

    def duration(self):
        ms = self.number("get duration of current track")
        return ms / 1000 if ms else None  # Spotify tells milliseconds

    def position(self):
        return self.number("get player position")

    def seek(self, seconds):
        self.tell("set player position to %d" % seconds)

    def now_playing(self):
        return self.tell("get name of current track")

    def is_playing(self):
        return self.tell("get player state as text") == "playing"

    def searcher(self):
        reader = self.reader or MacReader()
        if not reader.trusted():
            raise RuntimeError("Terminal isn't allowed to read Spotify's window. Turn it on in "
                               "System Settings > Privacy & Security > Accessibility, then "
                               "restart the game.")
        return MacSpotifySearcher(MacSpotifyScreen(reader, self.run, self.pid, self.command, self.start),
                                  MacScripts(self.run))

    def cover(self, searcher, *text):
        return Curtain(searcher, *text)
# ---------- choosing songs ----------

def deal(credits, weights):
    """Pick a key so that shares hold over a game, not only on average."""
    total = sum(weights.values())
    for k, w in weights.items():
        if k not in credits:
            credits[k] = RNG.uniform(-0.5, 0.5)
        credits[k] += w / total
    chosen = max(weights, key=lambda k: credits[k] + RNG.uniform(0, 0.3))
    credits[chosen] -= 1
    return chosen


class Picker:
    def __init__(self, settings, state=None):
        self.set = settings
        self.state = state if state is not None else {"credits": {}, "used": []}

    def allowed(self):
        songs = [s for i, s in SONGS.items() if i not in BAD]
        if self.set["sound"]:
            songs = [s for s in songs if PLAYER.can_play(s["id"])]
        if self.set.get("known"):  # from genres with many little known artists, only the big ones
            songs = [s for s in songs if s.get("known", True)]
        if self.set["level"] == "easy":
            songs = [s for s in songs if s["fame"] >= 0.5]
        return songs

    def genre(self, song):
        return KIDS if song["kids"] and self.set["genres"].get(KIDS) else song["genre"]

    def genre_weight(self, region, genre):
        chosen = self.set["genres"]
        if region == "INT" or genre == KIDS:
            return chosen.get(genre, 0)
        # Finnish songs have their own mix; the sliders scale it.
        key = "pop" if genre == "iskelmä" else genre
        return FINNISH.get(genre, 0) * chosen.get(key, 0) / GENRES[key]

    def unheard(self, pool):
        """Without songs from earlier games, as far as the settings say so."""
        order = sorted(HISTORY, key=HISTORY.get)
        latest, avoid = order[-100:], self.set.get("history", "never")
        if avoid == "never":
            heard = HISTORY
        elif avoid == "players":  # songs that someone playing now has heard before
            now = {n.casefold() for n in self.set["teams"]}
            heard = {i for i, names in HEARD.items() if now & set(names)} | set(latest[-30:])
        else:  # everything goes, except what was played just now
            heard = set(latest)
        titles = {title_key(SONGS[i]["title"]) for i in latest if i in SONGS}  # covers too
        return [s for s in pool if s["id"] not in heard
                and (title_key(s["title"]) not in titles or s["genre"] == "classical")]

    def shares(self):
        return {"FI": self.set["finnish"] / 100, "INT": 1 - self.set["finnish"] / 100}

    def pool(self, allowed=None):
        """The songs that these settings let through."""
        used, shares = set(self.state["used"]), self.shares()
        return [s for s in (allowed or self.allowed()) if s["id"] not in used
                and shares[s["region"]] > 0
                and self.genre_weight(s["region"], self.genre(s)) > 0
                and self.set["eras"].get(s["era"], 0) > 0]

    def era_weights(self, genre, pool):
        """Only eras in which the genre exists, and more of those in which there is much of it."""
        count = {}
        for s in pool:
            count[s["era"]] = count.get(s["era"], 0) + 1
        power = 1 if genre == "classical" else 0.5
        return {e: self.set["eras"][e] * n ** power for e, n in count.items()}

    def mix(self):
        """What share of the songs should be of each genre, era and region."""
        out, groups, pool = {"region": {}, "genre": {}, "era": {}}, {}, self.pool()
        for s in self.unheard(pool) or pool:
            groups.setdefault(s["region"], {}).setdefault(self.genre(s), []).append(s)
        whole = sum(w for r, w in self.shares().items() if r in groups)
        for region, genres in groups.items():
            of_region = self.shares()[region] / whole
            out["region"][region] = round(of_region, 4)
            weights = {g: self.genre_weight(region, g) for g in genres}
            for genre, songs in genres.items():
                part = of_region * weights[genre] / sum(weights.values())
                out["genre"][genre] = round(out["genre"].get(genre, 0) + part, 4)
                eras = self.era_weights(genre, songs)
                for era, w in eras.items():
                    out["era"][era] = round(
                        out["era"].get(era, 0) + part * w / sum(eras.values()), 4)
        return out

    def pick(self, allowed=None):
        shares, pool = self.shares(), self.pool(allowed)
        if not pool:
            return None
        fresh = self.unheard(pool)  # a small genre may run out: then others are played
        all_heard = not fresh
        pool = fresh or pool
        credits = self.state["credits"]
        region = deal(credits.setdefault("region", {}),
                      {r: w for r, w in shares.items() if any(s["region"] == r for s in pool)})
        pool = [s for s in pool if s["region"] == region]
        genre = deal(credits.setdefault("genre " + region, {}),
                     {g: self.genre_weight(region, g) for g in map(self.genre, pool)})
        pool = [s for s in pool if self.genre(s) == genre]
        if all_heard:  # then those heard longest ago come back first
            pool.sort(key=lambda s: HISTORY.get(s["id"], 0))
            pool = pool[:max(1, len(pool) // 3)]
        # Genre first, then an era in which that genre exists.
        era = deal(credits.setdefault("era %s %s" % (region, genre), {}),
                   self.era_weights(genre, pool))
        pool = [s for s in pool if s["era"] == era]
        # Prefer other artists than lately, then fame.
        recent = {SONGS[i]["artist"] for i in self.state["used"][-25:] if i in SONGS}
        fresh = [s for s in pool if s["artist"] not in recent] or pool
        lean = {"easy": lambda f: f * f, "normal": lambda f: 0.2 + f,
                "hard": lambda f: 1.0}[self.set["level"]]
        song = RNG.choices(fresh, [lean(s["fame"]) for s in fresh])[0]
        self.state["used"].append(song["id"])
        return song


# ---------- checking typed answers ----------

LETTERS = str.maketrans({"ø": "o", "æ": "ae", "ß": "ss", "ł": "l", "đ": "d", "ð": "d",
                         "þ": "th", "$": "s", "&": " and ", "+": " and "})
FEATURING = re.compile(r"[\s(\[]+(feat|ft|featuring)\b.*$", re.I)


def answer_words(text):
    """Words without capitals, accents, punctuation, featured artists or a first "the"."""
    text = FEATURING.sub("", (text or "").replace("‐", "-")).casefold().translate(LETTERS)
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    found = re.findall(r"[^\W_]+", re.sub(r"['’`´.]", "", text))
    return found[1:] if len(found) > 1 and found[0] == "the" else found


def typos(a, b, limit):
    """Wrong, missing, extra or swapped letters between a and b, up to limit + 1."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    before, row = None, list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        now = [i]
        for j, y in enumerate(b, 1):
            cost = min(row[j] + 1, now[j - 1] + 1, row[j - 1] + (x != y))
            if before and j > 1 and x == b[j - 2] and a[i - 2] == y:
                cost = min(cost, before[j - 2] + 1)
            now.append(cost)
        before, row = row, now
    return min(row[-1], limit + 1)


def slack(length):
    """How many typos a name of this many letters may have."""
    return 0 if length < 4 else 1 if length < 8 else 2 if length < 13 else 3


def distance(a, b):
    """Typos if they are few enough, otherwise None. Numbers must be right."""
    if re.sub(r"\D", "", a) != re.sub(r"\D", "", b):
        return None
    limit = slack(min(len(a), len(b)))
    d = typos(a, b, limit)
    return d if d <= limit else None


def runs(name):
    """Every row of neighbouring words, joined: "new york city" -> "newyork"..."""
    return ["".join(name[i:j]) for i in range(len(name)) for j in range(i + 1, len(name) + 1)]


def best_run(answer, name):
    found = [d for d in (distance(answer, r) for r in runs(name)) if d is not None]
    return min(found) if found else None


def artist_words(name):
    found = answer_words(name)
    return found[:-1] if len(found) > 1 and found[-1] in ("i", "ii") else found  # Strauss II


# Names written in other languages: Tšaikovski, Rahmaninov, Prokofjev, Stravinski. Folded the
# same way on both sides, only when the name itself didn't match.
FOLDS = [("tch", "c"), ("sch", "c"), ("ch", "c"), ("sh", "c"), ("kh", "h"), ("ck", "k"),
         ("ff", "v"), ("w", "v"), ("ph", "f"), ("y", "i"), ("j", "i"), ("ts", "c"), ("tz", "c"),
         ("cz", "c"), ("z", "s")]


def fold(word):
    for a, b in FOLDS:
        word = word.replace(a, b)
    return re.sub(r"(.)\1", r"\1", word)  # double letters once


def in_order(a, name):
    """Every typed word is a word of the name, in the same order, and the last one is the
    name's last word: "Pyotr Tchaikovsky" for Pyotr Ilyich Tchaikovsky."""
    if len(a) < 2 or len(a) >= len(name):
        return False
    rest = iter(name)
    found = all(any(distance(w, n) is not None for n in rest) for w in a)
    return found and distance(a[-1], name[-1]) is not None


def folded_artist(a, name):
    """The same checks, with the names folded (see FOLDS); a part must fit only this artist."""
    fa, fname = [fold(w) for w in a], [fold(w) for w in name]
    typed, own = "".join(fa), "".join(fname)
    if typed in FOLDED and typed != own:  # that is somebody else's name
        return False
    if distance(typed, own) is not None or in_order(fa, fname):
        return True
    if len(typed) < 5:
        return False
    mine = best_run(typed, fname)
    if mine is None:
        return False
    for other, words in FOLDED.items():
        if other != own:
            d = best_run(typed, words)
            if d is not None and d <= mine:  # it fits somebody else as well
                return False
    return True


def right_artist(answer, artist, lenient):
    a, name = artist_words(answer), artist_words(artist)
    typed, full = "".join(a), "".join(name)
    if not typed or typed == full:
        return bool(typed)
    if not lenient or typed in ARTISTS:  # in ARTISTS: that is somebody else's name
        return False
    if distance(typed, full) is not None or sorted(a) == sorted(name) or in_order(a, name):
        return True
    if folded_artist(a, name):
        return True
    if len(full) >= 4 and full in runs(a):  # "Mark Ronson and Bruno Mars"
        return True
    # A part, like "Springsteen", counts if it fits only this artist in the song list.
    if len(typed) < 4:
        return False
    mine = best_run(typed, name)
    if mine is None:
        return False
    for other, theirs in ARTISTS.items():
        if other != full:
            d = best_run(typed, theirs)
            if d is not None and d <= mine:
                return False
    return True


def any_artist(answer, song, lenient):
    return any(right_artist(answer, n, lenient) for n in [song["artist"]] + song["also_artists"])


def any_title(answer, song, lenient):
    return any(right_title(answer, n, lenient) for n in [song["title"]] + song["also_titles"])


def other_artists(song, name, credit):
    """Featured and joint artists, from how Music labels the song."""
    found = []
    for text in (name, credit):
        match = re.search(r"[\s(\[](?:feat|ft|featuring)\b\.?\s*([^)\]]+)", text, re.I)
        if match:
            found += re.split(r"\s*(?:,|&|\band\b)\s*", match[1])
    lead = FEATURING.sub("", credit)
    if song["genre"] == FILM:
        return []  # the orchestra isn't the composer
    if song["genre"] != "classical" and answer_words(lead) != answer_words(song["artist"]):
        found += re.split(r"\s*(?:,|&)\s*", lead)  # "Mark Ronson & Bruno Mars"
    own = answer_words(song["artist"])
    return [n for n in dict.fromkeys(x.strip() for x in found) if n and answer_words(n) != own]


def title_forms(title):
    """Ways to say the whole title: with or without brackets and "Part 2"."""
    bare = re.sub(r"\s*[(\[].*?[)\]]\s*", " ", title).strip() or title
    forms = [title, bare, re.sub(r",?\s+(part|pt\.?)\s+\w+$", "", bare, flags=re.I)]
    if ": " in bare:
        forms.append(bare.split(": ")[-1])  # the movement or aria
    return forms


def right_title(answer, title, lenient):
    a = answer_words(answer)
    typed = "".join(a)
    if not typed:
        return False
    whole = [answer_words(f) for f in title_forms(title)]
    if typed in ["".join(w) for w in whole]:
        return True
    if not lenient or typed in TITLES:
        return False
    if ": " in title:
        whole.append(answer_words(title.split(": ")[0]))  # "The Four Seasons"
    whole += [answer_words(n) for n in re.findall(r'"([^"]+)"', title)]  # "Moonlight"
    for w in whole:
        full = "".join(w)
        if distance(typed, full) is not None or (len(full) >= 4 and full in runs(a)):
            return True
        # Neighbouring words that make up at least half of the title.
        if len(typed) >= 4 and any(len(r) * 2 >= len(full) and distance(typed, r) is not None
                                   for r in runs(w)):
            return True
    return False


# ---------- the game ----------

class Oops(Exception):
    pass


def clean_settings(raw):
    def number(v, low, high):
        return max(low, min(high, int(v)))
    names = [str(n).strip()[:18] for n in raw["teams"] if str(n).strip()][:8]
    if not names:
        raise Oops("Add at least one player or team.")
    if len({n.casefold() for n in names}) < len(names):
        raise Oops("Two teams have the same name.")
    def choice(key, allowed, default):
        return raw.get(key) if raw.get(key) in allowed else default
    solo = raw.get("game") == "solo"  # a score run: points mode for one player, with speed
    trial = raw.get("game") == "trial"  # a time trial: N tiles for one player, against the clock
    if (solo or trial) and len(names) != 1:
        raise Oops("A %s is for one player: leave just one name."
                   % ("score run" if solo else "time trial"))
    s = {"teams": names, "goal": number(raw["goal"], 2, 20),
         "history": choice("history", ("players", "all"), "never"),
         "game": choice("game", ("lightning", "points"), "classic"),
         "order": choice("order", ("random", "listed"), "start"),  # start: a random first player
         "equal": raw.get("equal") is not False,      # every round is played to its end
         "everyone": raw.get("everyone") is True,     # others may name the song too
         "naming": choice("naming", ("strict", "aloud"), "lenient"),
         "turn": choice("turn", (0, 15, 30, 45, 60, 90, 120, 180), 90),   # seconds, 0 = full song
         "steal": choice("steal", (0, 10, 15, 20, 30), 15),          # seconds, 0 = no limit
         "tokens": choice("tokens", (0, 1), 2), "cards": choice("cards", (0,), 1),  # at the start
         "earn": choice("earn", ("all",), "names"),  # names: also when the place was wrong
         "partial": choice("partial", ("half",), ""),  # half: a half token for one of the names
         "finnish": number(raw["finnish"], 0, 100), "sound": bool(raw["sound"]),
         "level": raw["level"] if raw["level"] in ("easy", "normal", "hard") else "normal",
         "rising": choice("rising", ("grow",), ""),  # grow: the songs get harder to place
         "phones": choice("phones", ("passed",), "own"),  # own: each phone plays for one player
         "start": "middle" if raw.get("start") == "middle" else "beginning",
         "screens": 2 if raw.get("screens") == 2 else 1,  # 1: this computer's screen only
         "genres": {g: number(raw["genres"].get(g, 0), 0, 100) for g in GENRES},
         "eras": {e[0]: number(raw["eras"].get(e[0], 0), 0, 100) for e in ERAS}}
    if solo:
        s.update(game="points", solo=True)
    if trial:  # one tile to start with, no tokens or steals: only the places and the time
        s.update(game="lightning", trial=True, tokens=0, cards=1, steal=0, everyone=False)
    s["known"] = raw.get("known") is True  # see WELL_KNOWN
    s["kids"] = raw.get("kids") is True
    s["film"] = raw.get("film") is True and not s["kids"]
    if s["film"]:
        s.update(finnish=0, level="normal", genres=dict.fromkeys(GENRES, 0) | {FILM: 10},
                 eras={e[0]: 10 for e in ERAS})
    if s["game"] == "points" and s["naming"] == "aloud":
        s["naming"] = "lenient"  # everyone answers at the same time
    if s["kids"]:  # always a short game, with nothing but children's songs
        s.update(game="lightning", goal=3 if s["goal"] <= 3 else 5, finnish=100, level="normal",
                 genres=dict.fromkeys(GENRES, 0) | {KIDS: 10},
                 eras={e[0]: e[3] for e in ERAS})
    if not any(s["genres"].values()) or not any(s["eras"].values()):
        raise Oops("Leave at least one genre and one era above zero.")
    return s


def closeness(year, years):
    """Years between a song and the nearest card: small is hard to place."""
    return min(abs(year - y) for y in years) if years else 1000


def choose_harder(options, years, progress, rng=None):
    """The song for "Harder towards the end". Up to a third of the way any song; then the
    allowed distance to the nearest card shrinks from 30 years to 3 at the goal. If none is
    that close, the closest one."""
    rng = rng or RNG
    if not years or progress < 1 / 3:
        return rng.choice(options)
    allowed = 30 - (progress - 1 / 3) * 1.5 * 27
    close = [s for s in options if closeness(s["year"], years) <= allowed]
    return rng.choice(close) if close else min(options, key=lambda s: closeness(s["year"], years))


def card(song):
    """What a game keeps of a song."""
    return {k: copy.copy(song[k]) for k in
            ("id", "artist", "title", "year", "genre", "also_artists", "also_titles", "track",
             "anime")
            if k in song}


def fits(cards, gap, year):
    return ((gap == 0 or cards[gap - 1]["year"] <= year)
            and (gap == len(cards) or year <= cards[gap]["year"]))


def add_card(team, song):
    team["cards"].append(song)
    team["cards"].sort(key=lambda c: c["year"])


def blank_team(name, tokens=0):
    return {"name": name, "cards": [], "missed": [], "tokens": tokens, "half": 0, "points": 0,
            "stats": {"turns": 0, "placed": 0, "named": 0, "stolen": 0, "knew": 0}}


def open_game(data):
    """A saved game, or a copy to try a move on."""
    return (PointsGame if data["settings"].get("game") == "points" else Game)(data)


class Game:
    """One turn: guess (the team at turn), steal (the others), revealed."""
    SECRET = {"picker", "before", "before_rest", "before_places", "deadline", "queued", "mix",
              "phones_tied"}
    UNDO = ("places", "lap", "tied", "songs")  # besides the teams, for a song that was no good

    def __init__(self, data):
        self.d = data
        if "places" not in data:  # teams that have finished, the winner first
            data["places"] = [data["result"]["winner"]] if data.get("phase") == "won" else []
        if "lap" not in data:     # saved by an older version
            n = len(data["teams"])
            data.update(lap=[], tied=[], songs=0, first=(data["turn"] + 1) % n)

    @staticmethod
    def new(raw):
        settings = clean_settings(raw)
        names = list(settings["teams"])
        if settings["order"] == "random":
            RNG.shuffle(names)
        first = RNG.randrange(len(names)) if settings["order"] == "start" else 0
        game = open_game({
            "settings": settings, "picker": {"credits": {}, "used": []}, "places": [], "tied": [],
            "began": int(time.time()), "songs": 0, "mix": Picker(settings).mix(),
            "teams": [blank_team(n, settings["tokens"]) for n in names],
            "first": first, "turn": first, "lap": []})
        log("NEW GAME", ", ".join(names), settings["game"], settings["goal"], SOURCE)
        game.begin()
        return game

    def begin(self):
        self.d["lap"] = self.round_order()[1:]
        for team in self.d["teams"] * self.d["settings"]["cards"]:
            add_card(team, self.use(self.draw()))
        self.next_song()

    @property
    def active(self):
        return self.d["teams"][self.d["turn"]]

    @property
    def remaining(self):
        return [i for i in range(len(self.d["teams"])) if i not in self.d["places"]]

    def round_order(self):
        """Those still playing, from the player who started the game."""
        n = len(self.d["teams"])
        return sorted(self.remaining, key=lambda i: (i - self.d["first"]) % n)

    def can_go_on(self):
        return self.d["phase"] == "won" and len(self.remaining) > 1

    def draw(self):
        """Choose a song. It counts as used only when it is played, see use()."""
        if self.d["settings"].get("rising") == "grow":
            song = self.harder()
        else:
            song = Picker(self.d["settings"], self.d["picker"]).pick()
        if not song:
            raise Oops("No songs left for these settings. Add songs or loosen the settings.")
        return card(song)

    HOW_MANY = 12  # songs to choose from, each drawn from the mix as usual

    def harder(self):
        """Harder towards the end: of a few songs from the usual mix, one whose year is close
        to a card on the timeline of whoever's turn it is. Early on any of them can come;
        near the goal only one within a few years of a card, so that the last songs aren't
        free, like 1800 or 2025 beside a timeline from 1930 to 1990."""
        trial = copy.deepcopy(self.d["picker"])
        picker, options = Picker(self.d["settings"], trial), []
        for _ in range(self.HOW_MANY):
            song = picker.pick()
            if not song:
                break
            options.append(song)
        if not options:
            return None
        years = [c["year"] for c in self.turn_team().get("cards", [])]
        song = choose_harder(options, years, self.progress())
        self.d["picker"]["used"].append(song["id"])
        self.d["picker"]["credits"] = trial["credits"]  # the mix stays as it was meant to
        return song

    def turn_team(self):
        try:
            return self.active or {}
        except (TypeError, IndexError, KeyError):  # before the first turn
            return {}

    def progress(self):
        """How far the player whose turn it is has come: 0 at the start, 1 at the goal."""
        team = self.turn_team()
        return min(1.0, len(team.get("cards", [])) / max(1, self.d["settings"]["goal"]))

    def use(self, song):
        HISTORY[song["id"]] = time.time()  # from now on it counts as used, whatever happens
        write_json(HISTORY_FILE, HISTORY)
        HEARD[song["id"]] = sorted(set(HEARD.get(song["id"], []))
                                   | {t["name"].casefold() for t in self.d["teams"]})
        write_json(HEARD_FILE, HEARD)
        log("song", song["id"], song["year"], song["genre"])
        return song

    def freeze(self, r):
        """A break: the clock and the music stop until someone continues."""
        if self.d.get("paused"):
            return
        end = self.d["deadline"]
        self.d["paused"] = {"left": end and max(3, end - time.time()),
                            "music": PLAYER.state in ("playing", "searching")}
        self.d["deadline"] = None
        PLAYER.order("pause")

    def unfreeze(self, r):
        was, self.d["paused"] = self.d.get("paused"), None
        if not was:
            return
        if was["left"]:
            self.d["deadline"] = time.time() + was["left"]
        elif (self.d["phase"] == "guess" and self.d["settings"]["sound"]
                and PLAYER.loaded == self.d["song"]["id"]):
            self.start_clock(self.d.get("seconds") or 180)  # it was found during the break
        if was["music"]:
            PLAYER.order("resume")

    def next_song(self):
        self.d["round"] = self.d.get("round", 0) + 1
        song = self.d.pop("queued", None) or self.draw()  # queued: found during the last answer
        self.d.update(song=self.use(song), phase="guess", guesses={}, others=[], steals=[], stolen_by=[],
                      passed=[], result=None,
                      gap=None if self.active["cards"] else 0, naming=None,
                      bonus=False, before=None, deadline=None, paused=None)
        if not self.d["settings"]["sound"]:  # with sound, the clock starts with the song
            self.start_clock(60)

    def start_clock(self, song_seconds):
        seconds = self.d["settings"]["turn"] or song_seconds
        self.d["deadline"] = time.time() + seconds * SPEED
        self.d["clock"] = seconds * SPEED  # how long the turn is, to know how quick an answer was

    def need(self, *phases):
        if self.d.get("paused"):
            raise Oops("The game is paused.")
        if self.d["phase"] not in phases:
            raise Oops("That isn't possible right now.")

    # What the players can do:

    def place(self, r):
        gap, who = int(r["gap"]), r.get("team")
        if not 0 <= gap <= len(self.active["cards"]):
            raise Oops("No such place.")
        if who is None:
            self.need("guess")
            self.d["gap"] = gap
            return
        self.need("steal")
        who = int(who)
        if who not in self.thieves():
            raise Oops("This team can't steal now.")
        others = [s for s in self.d["steals"] if s["team"] != who]
        if gap == self.d["gap"] or gap in [s["gap"] for s in others]:
            raise Oops("That place is taken. Pick another.")
        self.d["steals"] = others + [{"team": who, "gap": gap}]
        self.d["passed"] = [i for i in self.d["passed"] if i != who]
        self.all_answered()

    def thieves(self):
        """Others who still play and have a token, if there is a tile to steal around."""
        if not self.active["cards"]:
            return []
        return [i for i in self.d["tied"] or self.remaining
                if i != self.d["turn"] and self.d["teams"][i]["tokens"] > 0]

    def all_answered(self):
        done = {s["team"] for s in self.d["steals"]} | set(self.d["passed"])
        free = len(self.active["cards"]) + 1 - len({s["gap"] for s in self.d["steals"]})
        if self.d["gap"] is not None:
            free -= 1
        if set(self.thieves()) <= done or not free:
            self.reveal({})

    def unsteal(self, r):
        self.need("steal")
        self.d["steals"] = [s for s in self.d["steals"] if s["team"] != int(r["team"])]

    def no_steal(self, r):
        self.need("steal")
        who = int(r["team"])
        self.unsteal(r)
        self.d["passed"] = sorted(set(self.d["passed"]) | {who})
        self.all_answered()

    def name(self, r):
        """Keep what a team has typed; it is checked at the reveal. Empty fields never replace
        an answer: another screen's untouched fields once wiped the player's typed names."""
        typed = {k: str(r.get(k) or "").strip()[:80] for k in ("artist", "title")}
        who = r.get("team")
        empty = not (typed["artist"] or typed["title"])
        if who is None or int(who) == self.d["turn"]:
            self.need("guess")
            if not (empty and self.d.get("naming")):
                self.d["naming"] = typed
            return
        self.need("guess", "steal")
        if not self.d["settings"].get("everyone") or not 0 <= int(who) < len(self.d["teams"]):
            raise Oops("Only the player whose turn it is can name this song.")
        if not (empty and self.d["guesses"].get(str(int(who)))):
            self.d["guesses"][str(int(who))] = typed

    def lock(self, r, time_up=False):
        """The team at turn is done. Nothing can be changed after this."""
        self.need("guess")
        if "artist" in r:
            self.name(r)
        if self.d["gap"] is None and not time_up:
            raise Oops("Choose a place first.")
        if self.d["settings"].get("trial"):  # seconds of play, without pauses or the search
            used = (self.d.get("clock", 0) - (self.d["deadline"] - time.time())
                    if self.d.get("deadline") else self.d.get("clock", 0))
            trial = self.d.setdefault("trial", {"seconds": 0.0, "wrong": 0})
            trial["seconds"] += max(0, used) / SPEED
        self.d["phase"], self.d["deadline"] = "steal", None
        if self.d["settings"]["steal"]:
            self.d["deadline"] = time.time() + self.d["settings"]["steal"] * SPEED
        self.all_answered()

    def checked(self, typed):
        """The typed artist and title, marked right or wrong. None if nothing was typed."""
        song, settings = self.d["song"], self.d["settings"]
        if (settings["naming"] == "aloud" or not settings["sound"]
                or not typed or not (typed["artist"] or typed["title"])):
            return None
        lenient = settings["naming"] == "lenient"
        return dict(typed, artist_ok=any_artist(typed["artist"], song, lenient),
                    title_ok=any_title(typed["title"], song, lenient))

    def check_others(self):
        """Those who weren't at turn: half a token for both the artist and the song."""
        self.d["others"] = []
        for i, typed in sorted(self.d.get("guesses", {}).items()):
            found = self.checked(typed)
            if found:
                self.d["others"].append(dict(found, team=int(i)))
                if found["artist_ok"] and found["title_ok"]:
                    team = self.d["teams"][int(i)]
                    team["stats"]["knew"] = team["stats"].get("knew", 0) + 1
                    self.give_half(team)

    @staticmethod
    def give_half(team):
        if team["tokens"] < MAX_TOKENS:
            team["half"] = team.get("half", 0) + 1
            if team["half"] == 2:
                team["tokens"], team["half"] = team["tokens"] + 1, 0

    def reveal(self, r):
        self.need("steal")
        self.d["naming"] = self.checked(self.d["naming"])
        self.remember()
        self.judge_turn()

    def award(self, r):
        """The players agree that the place was close enough (a release year can be argued
        about): the turn is judged again from how it stood before the reveal, as if the place
        were right, so steals, tokens, a finish and the records come out as they would have.
        Pressed again, it is judged as it really was. Only the main screen may (fair play)."""
        self.need("revealed", "won")
        d = self.d
        if d["result"].get("bought"):
            raise Oops("This tile was bought.")
        awarded = not d["result"].get("awarded")
        if awarded and d["result"]["right"]:
            raise Oops("The place was right already.")
        if d["settings"].get("trial") and d["result"]["winner"] is None:
            d["trial"]["wrong"] -= 1  # settle() counts it again if it stays wrong
        d["teams"] = copy.deepcopy(d["before"])
        d.update(copy.deepcopy(d.get("before_rest") or {"places": []}))
        self.judge_turn(counted_right=awarded)
        d["result"]["awarded"] = awarded
        log("award", d["song"]["id"], "place counted as right" if awarded else "back as it was")

    def judge_turn(self, counted_right=False):
        d, song, cards, winner = self.d, self.d["song"], list(self.active["cards"]), None
        for s in d["steals"]:
            d["teams"][s["team"]]["tokens"] -= 1
        if counted_right or d["gap"] is not None and fits(cards, d["gap"], song["year"]):
            winner = d["turn"]
        else:
            winner = next((s["team"] for s in d["steals"] if fits(cards, s["gap"], song["year"])),
                          None)
        if winner is not None:
            d["teams"][winner]["stats"]["placed" if winner == d["turn"] else "stolen"] += 1
        d["stolen_by"] = [{"team": s["team"], "right": fits(cards, s["gap"], song["year"])}
                          for s in d["steals"]]  # for the records: who tried, and how it went
        self.settle(winner)

    def remember(self):
        """So that a bad song can be undone."""
        self.d["before"] = copy.deepcopy(self.d["teams"])
        self.d["before_rest"] = {k: copy.deepcopy(self.d[k]) for k in self.UNDO}

    def buy(self, r):
        """The classic trade: 3 tokens for a tile, without guessing. It uses the turn."""
        self.need("guess")
        if self.active["tokens"] < 3:
            raise Oops("A tile costs 3 tokens.")
        self.remember()
        self.active["tokens"] -= 3
        cards, year = self.active["cards"], self.d["song"]["year"]
        self.d.update(naming=None, gap=next(i for i in range(len(cards) + 1)
                                            if fits(cards, i, year)))
        self.settle(self.d["turn"], bought=True)

    TRIAL_WRONG = 20  # seconds that a wrong place costs in a time trial

    def trial_time(self):
        trial = self.d.get("trial") or {"seconds": 0.0, "wrong": 0}
        return trial["seconds"] + self.TRIAL_WRONG * trial["wrong"]

    def settle(self, winner, bought=False):
        """Show the answer: this team, if any, gets the tile."""
        d, song = self.d, self.d["song"]
        if d["settings"].get("trial") and winner is None:
            d.setdefault("trial", {"seconds": 0.0, "wrong": 0})["wrong"] += 1
        d["songs"] = d.get("songs", 0) + 1
        self.check_others()
        if winner is not None:
            add_card(d["teams"][winner], song)
        self.active["stats"]["turns"] += 1
        if winner != d["turn"]:
            self.active.setdefault("missed", []).append(
                dict({k: song[k] for k in ("artist", "title", "year")},
                     stolen=None if winner is None else d["teams"][winner]["name"]))
        d["result"] = {"winner": winner, "right": winner == d["turn"], "bought": bought}
        # True: a token; "half": only one of the names was right, if the settings give for that
        known = [d["naming"][k] for k in ("artist_ok", "title_ok")] if d["naming"] else [False]
        d["bonus"] = self.may_earn() and (
            all(known) or ("half" if any(known) and d["settings"].get("partial") else False))
        d["phase"], d["deadline"] = "revealed", None
        before = len(d["places"])
        d["no_turn"] = []  # left out of this round: they can't reach the goal any more
        if d["settings"].get("equal"):
            self.drop_hopeless()
            if not d["lap"]:
                self.judge()
        elif winner is not None and len(d["teams"][winner]["cards"]) >= d["settings"]["goal"]:
            self.finish(winner)
        d["finished"] = d["places"][before:]  # by this song
        if d["places"] and len(self.remaining) == 1:  # nobody left to play against
            d["places"] += self.remaining
            d["tied"] = []
        if d["places"] and (not before or not self.remaining):
            d["phase"] = "won"
        log("reveal", song["id"], "winner:", "-" if winner is None else d["teams"][winner]["name"],
            *self.story())

    def story(self):
        """For the log: the name check, the steals and the tokens after this song."""
        d, names = self.d, [t["name"] for t in self.d["teams"]]
        n = d.get("naming")
        named = ("named: not typed" if not n else "named: artist %s, song %s" % (
            "right" if n["artist_ok"] else "wrong", "right" if n["title_ok"] else "wrong"))
        steals = ", ".join("%s %s" % (names[s["team"]], "right" if s["right"] else "wrong")
                           for s in d.get("stolen_by") or [])
        return [named + ("; token" if d.get("bonus") else ""),
                "steals: " + (steals or "none"),
                "tokens: " + " ".join("%s %s" % (t["name"], t["tokens"]) for t in d["teams"])]

    def finish(self, who):
        self.d["places"].append(who)
        self.d["lap"] = [i for i in self.d["lap"] if i != who]

    def drop_hopeless(self):
        """Once somebody has enough tiles, the rest of the round is played only by those
        who can still get there: a tile on their own turn, and a steal on each turn before."""
        d, goal = self.d, self.d["settings"]["goal"]
        if not any(len(d["teams"][i]["cards"]) >= goal for i in self.remaining):
            return
        keep = []
        for i in d["lap"]:
            if len(d["teams"][i]["cards"]) + len(keep) + 1 >= goal:
                keep.append(i)
            else:
                d["no_turn"].append(i)
                log("no turn", d["teams"][i]["name"], "can't reach %d tiles" % goal)
        d["lap"] = keep

    def judge(self):
        """Everyone has had the same number of turns. Has somebody finished?

        The most tiles win. If several have as many, only they play another round.
        """
        d = self.d
        d["tied"] = []
        while self.remaining:
            tiles = {i: len(d["teams"][i]["cards"]) for i in self.remaining}
            most = max(tiles.values())
            best = [i for i in self.remaining if tiles[i] == most]
            if most < d["settings"]["goal"]:
                break
            if len(best) > 1:
                d["tied"] = best
                break
            self.finish(best[0])

    def may_earn(self):
        """A token takes the artist and the song and, unless set otherwise, the place too."""
        result = self.d["result"]
        return not result["bought"] and (
            result["right"] or self.d["settings"].get("earn") == "names")

    def bonus(self, r):
        """The players overrule the answer check."""
        self.need("revealed", "won")
        if not self.may_earn():
            raise Oops("A token needs the right place too.")
        if r.get("half") and not self.d["settings"].get("partial"):
            raise Oops("Half tokens aren't in use in this game.")
        pressed = "half" if r.get("half") else True
        self.d["bonus"] = False if self.d["bonus"] == pressed else pressed

    def pay_bonus(self):
        if self.d["bonus"] == "half":
            self.give_half(self.active)
            self.d["bonus"] = False
        if self.d["bonus"]:
            self.active["tokens"] = min(MAX_TOKENS, self.active["tokens"] + 1)
            self.active["stats"]["named"] += 1
            self.d["bonus"] = False

    def next(self, r):
        self.need("revealed")
        self.pay_bonus()
        if not self.d["lap"]:  # a new round
            self.d["lap"] = [i for i in self.round_order()
                             if not self.d["tied"] or i in self.d["tied"]]
        self.d["turn"] = self.d["lap"].pop(0)
        self.next_song()

    def go_on(self, r):
        """There is a winner; the others play on for the next places."""
        self.need("won")
        if not self.can_go_on():
            raise Oops("There is nobody left to play on.")
        self.d["phase"] = "revealed"
        self.next(r)

    def skip(self, r):
        self.need("guess")
        if self.active["tokens"] < 1:
            raise Oops("Skipping costs a token, and there are none left.")
        self.next_song()
        self.active["tokens"] -= 1

    def swap(self, r):
        """Free replacement, for songs that don't play."""
        self.need("guess")
        self.next_song()

    def bad(self, r):
        """Throw the song out for good, undo this round and draw another."""
        self.need("revealed", "won")
        BAD[self.d["song"]["id"]] = str(r.get("reason") or "reported")[:40]
        write_json(BAD_FILE, BAD)
        self.d["teams"] = self.d["before"]
        self.d.update(self.d.get("before_rest") or {"places": []})
        self.next_song()

    ACTIONS = {"freeze", "unfreeze", "place", "name", "lock", "unsteal", "no_steal", "reveal",
               "bonus", "award", "next", "skip", "swap", "bad", "buy", "go_on"}
    NEW_SONG = {"new", "rematch", "next", "skip", "swap", "bad", "go_on"}  # these start a song

    def result(self):
        """This game for the leaderboard."""
        final = open_game(copy.deepcopy(self.d))
        final.pay_bonus()
        d, s = final.d, final.d["settings"]
        places = final.standings()
        return {"began": int(d.get("began") or 0), "time": int(time.time()), "game": s["game"],
                "goal": s["goal"], "kids": s.get("kids", False), "film": s.get("film", False),
                "solo": s.get("solo", False), "trial": s.get("trial", False),
                **({"seconds": round(final.trial_time(), 1)} if s.get("trial") else {}),
                "songs": d.get("songs", 0), "mix": d.get("mix"),
                "winner": " & ".join(d["teams"][i]["name"] for i, n in places.items() if n == 1),
                "players": [dict(t["stats"], name=t["name"], tiles=len(t["cards"]),
                                 points=t.get("points", 0), place=places.get(i))
                            for i, t in enumerate(d["teams"])]}

    def standings(self):
        """{team: place} of those who have one."""
        return {i: n for n, i in enumerate(self.d["places"], 1)}

    def on_stage(self):
        """Whose turn it is, for the cover on a single screen."""
        name = self.active["name"]
        return name + ("' turn" if name.endswith("s") else "'s turn")

    def view(self):
        d = {k: v for k, v in self.d.items() if k not in self.SECRET}
        names = [t["name"] for t in self.d["teams"]]
        d["with_phone"] = sorted({names.index(n) for n in tied(self).values() if n in names})
        d["standings"] = self.standings()
        d["can_go_on"] = self.can_go_on()
        if d["settings"].get("trial"):
            d["trial"] = dict(self.d.get("trial") or {"seconds": 0.0, "wrong": 0},
                              total=round(self.trial_time(), 1), cost=self.TRIAL_WRONG)
            d["best"] = solo_best(d["teams"][0]["name"], d["settings"]["goal"], trial=True)
        if d["phase"] in ("guess", "steal"):
            d["naming"] = None  # what they typed is theirs until the reveal
            d["guesses"] = {}
            # Keep the song secret, even from a curious browser console.
            d["song"] = None if d["settings"]["sound"] else dict(d["song"], year=None)
        else:
            d["fact"] = FACTS.get(d["song"]["id"])
        d["thieves"] = self.thieves() if d["phase"] == "steal" else []
        d["paused"] = bool(d.get("paused"))
        if self.d.get("paused") and self.d["paused"]["left"]:
            d["left"] = self.d["paused"]["left"]
        elif self.d["deadline"]:
            d["left"] = max(0, self.d["deadline"] - time.time())
        return d


class PointsGame(Game):
    """Pistemoodi: everyone places every song on one shared timeline, for points."""
    UNDO = ("places", "line", "songs")
    ACTIONS = {"freeze", "unfreeze", "place", "name", "lock", "unlock", "reveal", "next", "swap",
               "bad"}
    PLACE, NEAR, NAME = 3, 1, 1  # points for the right place, one place off, artist or song

    @property
    def active(self):
        """The shared timeline stands in for the team at turn."""
        return {"name": "Everyone", "cards": self.d["line"], "tokens": 0}

    def begin(self):
        self.d.update(line=[], turn=None, number=1)
        add_card({"cards": self.d["line"]}, self.use(self.draw()))  # something to compare with
        self.next_song()

    def next_song(self):
        super().next_song()
        self.d["answers"] = [{"gap": None, "artist": "", "title": "", "locked": False,
                              "seconds": None} for _ in self.d["teams"]]

    def answer(self, r):
        self.need("guess")
        who = int(r["team"])
        if not 0 <= who < len(self.d["teams"]):
            raise Oops("No such player.")
        return self.d["answers"][who]

    def open_answer(self, r):
        a = self.answer(r)
        if a["locked"]:
            raise Oops("Your answer is locked.")
        return a

    def place(self, r):
        a, gap = self.open_answer(r), int(r["gap"])
        if not 0 <= gap <= len(self.d["line"]):
            raise Oops("No such place.")
        a["gap"] = gap

    def name(self, r):
        self.open_answer(r).update({k: str(r.get(k) or "").strip()[:80]
                                    for k in ("artist", "title")})

    def lock(self, r, time_up=False):
        if time_up:
            return self.reveal(r)
        a = self.open_answer(r)
        if "artist" in r:
            self.name(r)
        if a["gap"] is None:
            raise Oops("Choose a place first.")
        a["locked"] = True
        if self.d.get("deadline"):  # seconds of play, without pauses or the search
            used = self.d.get("clock", 0) - (self.d["deadline"] - time.time())
            a["seconds"] = max(0, used) / SPEED
        if all(x["locked"] for x in self.d["answers"]):
            self.reveal({})

    def unlock(self, r):
        """Change an answer while others are still thinking."""
        self.answer(r).update(locked=False, seconds=None)

    def reveal(self, r):
        self.need("guess")
        self.remember()
        d, line, year = self.d, self.d["line"], self.d["song"]["year"]
        right = [g for g in range(len(line) + 1) if fits(line, g, year)]
        d["scores"], d["songs"] = [], d["songs"] + 1
        for team, a in zip(d["teams"], d["answers"]):
            named = self.checked(a) or {"artist_ok": False, "title_ok": False}
            off = None if a["gap"] is None else min(abs(a["gap"] - g) for g in right)
            score = {"gap": a["gap"], "artist": a["artist"], "title": a["title"],
                     "place": {0: self.PLACE, 1: self.NEAR}.get(off, 0),
                     "artist_ok": named["artist_ok"], "title_ok": named["title_ok"]}
            score["points"] = score["place"] + self.NAME * (score["artist_ok"] + score["title_ok"])
            if d["settings"].get("solo"):
                score.update(seconds=None if a.get("seconds") is None else round(a["seconds"]),
                             speed=self.speed(score, a.get("seconds")))
                score["points"] += score["speed"]
            d["scores"].append(score)
            team["points"] += score["points"]
            team["stats"]["turns"] += 1
            team["stats"]["placed"] += off == 0
            team["stats"]["named"] += score["artist_ok"] and score["title_ok"]
        add_card({"cards": line}, d["song"])
        d.update(phase="revealed", deadline=None,
                 result={"winner": None, "right": False, "bought": False})
        if d["number"] >= d["settings"]["goal"]:
            d["phase"] = "won"
            d["places"] = sorted(range(len(d["teams"])), key=lambda i: -d["teams"][i]["points"])
        log("reveal", d["song"]["id"], "points:", " ".join(str(x["points"]) for x in d["scores"]))

    QUICK = ((15, 2), (30, 1))  # a score run: all of it right within 15 s +2, within 30 s +1

    def speed(self, score, seconds):
        complete = score["place"] == self.PLACE and score["artist_ok"] and score["title_ok"]
        if not complete or seconds is None:
            return 0
        return next((bonus for limit, bonus in self.QUICK if seconds <= limit), 0)

    def next(self, r):
        self.need("revealed")
        self.d["number"] += 1
        self.next_song()

    def pay_bonus(self):
        pass

    def thieves(self):
        return []

    def can_go_on(self):
        return False

    def standings(self):
        """Players with as many points share a place."""
        points = [t["points"] for t in self.d["teams"]]
        return {i: 1 + sum(p > points[i] for p in points) for i in self.d["places"]}

    def on_stage(self):
        return "Song %d of %d" % (self.d["number"], self.d["settings"]["goal"])

    def most(self):
        """The highest score this game allows."""
        bonus = self.QUICK[0][1] if self.d["settings"].get("solo") else 0
        return self.d["settings"]["goal"] * (self.PLACE + 2 * self.NAME + bonus)

    def view(self):
        d = super().view()
        d["locked"] = [a["locked"] for a in self.d["answers"]]
        d["answers"] = None  # the others can look only after the reveal
        if self.d["settings"].get("solo"):
            name = self.d["teams"][0]["name"]
            d["best"] = solo_best(name, self.d["settings"]["goal"])
            d["most"] = self.most()
        return d


# ---------- a record of every action, so that a game can be played again exactly ----------
# data/game_records/ has a file for each game: first the game as it began, then a line for
# every action that changed it: when, what, its fields, whose phone, the song that was drawn
# and how the game stood after it. dev/replay_record.py plays a record again with the real
# rules and says where it goes differently. The report takes the newest ones in, with the
# players' names replaced. Never in it: the phones' ids and the key.

RECORDS, RECORDS_KEPT = os.path.join(DATA, "game_records"), 10
RECORD = {"file": None}  # the record of the game being played
RECORD_FIELDS = {"gap": None, "team": 80, "artist": 80, "title": 80, "half": None, "reason": 40}
NOT_RECORDED = ("picker", "queued", "phones_tied")  # who heard what, what comes next, phone ids


def stands(d):
    """How the game stands, short enough to read and to compare with a replay."""
    return {"round": d["round"], "phase": d["phase"], "turn": d["turn"], "song": d["song"]["id"],
            "gap": d.get("gap"), "bonus": d.get("bonus"), "places": list(d["places"]),
            "teams": [[len(t["cards"]), t["tokens"], t.get("half", 0), t["points"]]
                      for t in d["teams"]]}


def record_begins(game, what="new"):
    """A new game gets a new file. "open": a saved game goes on in its own file, after a
    restart; the whole game is written again, because a restart may change it."""
    RECORD["file"] = os.path.join(RECORDS, "game-%d.jsonl" % int(game.d.get("began") or 0))
    try:
        os.makedirs(RECORDS, exist_ok=True)
        if what != "open":
            with open(RECORD["file"], "w", encoding="utf-8"):
                pass
            kept = sorted((n for n in os.listdir(RECORDS) if n.startswith("game-")),
                          key=lambda n: os.path.getmtime(os.path.join(RECORDS, n)))
            for old in kept[:-RECORDS_KEPT]:
                os.remove(os.path.join(RECORDS, old))
    except OSError:
        pass  # the game matters more than its record
    write_record({"do": what, "version": version_text(),
                  "game": {k: v for k, v in game.d.items() if k not in NOT_RECORDED}})


def record(what, game=None, fields=None, by=None, **more):
    """One line: this changed the game. by: "screen", "phone" or the number of its player."""
    line = {"do": what}
    if by is not None:
        line["by"] = by
    if isinstance(fields, dict):
        line["with"] = {k: v.strip()[:RECORD_FIELDS[k] or 80] if isinstance(v, str) else v
                        for k, v in fields.items()
                        if k in RECORD_FIELDS and isinstance(v, (str, int, float, type(None)))}
    line.update(more)
    if game:
        if what in Game.NEW_SONG or what == "missing":
            line["song"] = game.d["song"]
        line.update(deadline=game.d.get("deadline"), after=stands(game.d))
    write_record(line)


def write_record(line):
    if not RECORD["file"]:
        return
    try:
        with open(RECORD["file"], "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(dict({"t": time.time()}, **line), ensure_ascii=False) + "\n")
    except (OSError, TypeError, ValueError):
        pass


def record_action(action, r, game, phone):
    """What do() in the server carried out. phone: its id, or None on the main screen."""
    if action in ("new", "rematch"):
        record_begins(game, action)
    elif action == "continue_game":  # saved for later: it goes on in its own file
        record_begins(game, "open")
    elif action in ("quit", "save_game", "discard_game"):
        record({"save_game": "saved", "discard_game": "thrown away"}.get(action, action))
        RECORD["file"] = None
    elif game and action in game.ACTIONS | {"join", "free_phone"}:
        player = None if phone is None else phone_player(game, phone)
        more = {"music": bool((game.d.get("paused") or {}).get("music"))} if action == "freeze" else {}
        record(action, game, r, "screen" if phone is None else "phone" if player is None else player,
               **more)


# ---------- the clock, reports, results and the log ----------

def log(*what):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + " | ".join(str(w) for w in what) + "\n")
    except OSError:
        pass


def song_started(song_id, seconds, name="", credit=""):
    """The song can be heard now, so the turn begins."""
    with LOCK:
        if not GAME or GAME.d["song"]["id"] != song_id:
            return
        song = GAME.d["song"]
        for n in other_artists(song, name, credit):
            if n not in song["also_artists"]:
                song["also_artists"].append(n)
        GAME.d["seconds"] = max(20, seconds)
        song["wait"] = round(time.time() - PLAYER.asked, 1)
        if GAME.d.get("paused"):
            PLAYER.order("pause")
        elif GAME.d["phase"] == "guess" and GAME.d["deadline"] is None:
            GAME.start_clock(max(20, seconds))
        record("heard", GAME, seconds=GAME.d["seconds"], wait=song["wait"], also=song["also_artists"])
        write_json(SAVE_FILE, GAME.d)
        changed()


def clock():
    while True:
        time.sleep(0.2)
        check_time()


def check_time():
    """End the turn, or the stealing, when the time is up."""
    global GAME
    with LOCK:
        d = GAME.d if GAME else None
        # A moment's grace, so that a phone can send the last letters typed.
        if not d or not d["deadline"] or time.time() < d["deadline"] + 0.8 * min(1, SPEED * 5):
            return
        trial = open_game(copy.deepcopy(d))
        if d["phase"] == "guess":
            trial.lock({}, time_up=True)
        elif d["phase"] == "steal":
            trial.reveal({})
        GAME = trial
        record("time up", GAME)
        queue_next()
        write_json(SAVE_FILE, GAME.d)
        changed()


KINDS = {"year": "wrong year", "artist": "another artist should be accepted",
         "title": "another title should be accepted", "recording": "wrong song or version played",
         "unknown": "nobody knows it", "other": "other"}
ABOUT = ("Problems reported by players of Songster. To fix them, write corrections.json in the "
         "same folder: {song id: {\"year\": 1984, \"genre\": \"pop\", \"artists\": [\"other accepted "
         "artist\"], \"titles\": [\"other accepted title\"], \"remove\": true}}, with only the keys "
         "that change. Check reported years against a reliable source first. A song listed in "
         "bad_songs.json stays out until it is deleted from there.")


def report(r):
    song = SONGS[r["id"]]
    kind = r["kind"] if r["kind"] in KINDS else "other"
    saved = read_json(REPORTS_FILE, None) or {"about": ABOUT, "reports": []}
    entry = {"time": time.strftime("%Y-%m-%d %H:%M"), "problem": KINDS[kind],
             "details": str(r.get("text") or "").strip()[:300], "by": str(r.get("by") or "")[:30],
             "song": {k: song[k] for k in ("id", "artist", "title", "year", "genre", "region")},
             "fixed": False}
    if GAME and GAME.d["song"]["id"] == song["id"]:
        entry["typed"] = GAME.d["naming"] or GAME.d.get("scores")
        entry["also_accepted"] = GAME.d["song"]["also_artists"]
    if PLAYER.clicker and PLAYER.loaded == song["id"]:
        entry["music_app_label"] = " / ".join(PLAYER.clicker.label)
    saved["reports"].append(entry)
    write_json(REPORTS_FILE, saved)


ADDED = {"message": "", "busy": False}


def add_artist(name, genre, title):
    """Look up an artist like build_songs.py does, and add their best-known songs."""
    ADDED.update(message="Looking up %s. This can take a minute..." % name, busy=True)
    changed()
    try:
        message = find_songs(name, genre, title)
    except (Exception, SystemExit) as e:  # whatever happens, it must be possible to try again
        message = "Couldn't look up %s: %s" % (name, e)
    ADDED.update(message=message, busy=False)
    changed()


def find_songs(name, genre, title):
    if os.path.join(HERE, "songs") not in sys.path:
        sys.path.insert(0, os.path.join(HERE, "songs"))
    try:
        import build_songs as index
    except ImportError:
        return "songs/build_songs.py is missing. Update Songster, or set it up again."
    index.save_cache = lambda: None  # leave the indexer's own files alone
    ask, until = getattr(index, "_ask", index.raw_request), time.time() + 180
    index._ask = ask

    def ask_in_time(url, body):
        if time.time() > until:
            raise RuntimeError("the music database is too busy, try again later.")
        return ask(url, body)
    index.raw_request = ask_in_time
    artist = index.find_artist(name, False)
    if not artist:
        return "MusicBrainz doesn't know %s. Check the spelling." % name
    rows = [[title, 0]] if title else index.top_songs(artist)[:12]
    if not rows:  # ListenBrainz gives the best-known songs; since 2027 it may ask for a login
        return ("Couldn't get %s's best-known songs: ListenBrainz didn't answer. Name a song in the "
                "second box to add just that one." % name)
    years = index.first_years(artist, [t for t, _ in rows]) if rows else []
    if genre == "iskelmä" and artist["country"] != "FI":
        genre = "pop"
    found = [{"artist": name, "title": t, "year": y, "genre": genre,
              "country": artist["country"], "listeners": n}
             for (t, n), y in zip(rows, years) if y]
    with LOCK:
        have = {(short_name(s["artist"]), title_key(s["title"])) for s in SONGS.values()}
        new = [s for s in found if (short_name(name), title_key(s["title"])) not in have]
        write_json(EXTRA_FILE, read_json(EXTRA_FILE, []) + new)
        for s in new:
            s = dict(s, id=s["artist"] + " - " + s["title"], era=era_of(s["year"]), fame=0.8,
                     region=region_of(s), kids=genre == KIDS, also_artists=[], also_titles=[],
                     **{"from": "added"})
            SONGS[s["id"]] = s
            TITLES.update("".join(answer_words(f)) for f in title_forms(s["title"])[:2])
        ARTISTS["".join(artist_words(name))] = artist_words(name)
    log("added", name, genre, len(new))
    if not new:
        return "No new songs found for %s." % name + (" The list already has them." if found else "")
    return "Added %d song%s by %s: %s. They can come up from the next game on." % (
        len(new), "s" * (len(new) > 1), name, ", ".join("%s (%d)" % (s["title"], s["year"]) for s in new))


def is_winner(p, g):
    return p.get("place") == 1 or p["name"] == g["winner"]


def board_name(name):
    """The name that a player is counted under: a merged name goes where it was merged."""
    merged, seen = {k.casefold(): v for k, v in NAMES["merged"].items()}, set()
    while name.casefold() in merged and name.casefold() not in seen:
        seen.add(name.casefold())
        name = merged[name.casefold()]
    return name


def hidden(name):
    return board_name(name).casefold() in {n.casefold() for n in NAMES["hidden"]}


def leaderboard():
    """The players of all games, with merged names together and hidden ones left out.
    The games themselves stay as they were played, so all of it can be undone."""
    games = RESULTS + ([GAME.result()] if GAME and GAME.d["places"] else [])
    counted = ("turns", "placed", "named", "stolen", "knew")
    table, shown, stopped = {}, 0, 0
    for g in games:
        if g.get("solo") or g.get("trial"):  # solo games have their own table: one player
            continue                         # always "wins" them
        won = {}  # the names in this game, and whether they won it
        for p in g["players"]:
            if hidden(p["name"]):
                continue
            name = board_name(p["name"])
            row = table.setdefault(name.casefold(), dict.fromkeys(
                ("games", "wins", "stopped") + counted, 0))
            row["name"] = name
            if name.casefold() not in won:  # two aliases in one game count once
                row["stopped" if g.get("stopped") else "games"] += 1
            if is_winner(p, g) and not won.get(name.casefold()):
                row["wins"] += 1
            won[name.casefold()] = won.get(name.casefold()) or is_winner(p, g)
            for k in counted:
                row[k] += p.get(k, 0)
        shown += bool(won)
        stopped += bool(won) and bool(g.get("stopped"))
    rows = sorted(table.values(), key=lambda x: (-x["wins"], -x["wins"] / max(1, x["games"]),
                                                 -x["placed"] / max(1, x["turns"])))
    return {"rows": rows, "games": shown, "stopped": stopped, "solo": solo_table(),
            "hidden": sorted(NAMES["hidden"], key=str.casefold),
            "merged": sorted([[old, new] for old, new in NAMES["merged"].items()],
                             key=lambda m: m[0].casefold())}


def forget(name):
    """Undo what was done to this name: it counts on its own again."""
    NAMES["merged"] = {k: v for k, v in NAMES["merged"].items() if k.casefold() != name.casefold()}
    NAMES["hidden"] = [n for n in NAMES["hidden"] if n.casefold() != name.casefold()]


def spelled(name):
    """The name as the games have it, for a name typed in another case."""
    for g in RESULTS[::-1]:
        for p in g["players"]:
            if board_name(p["name"]).casefold() == name.casefold():
                return board_name(p["name"])
    return name


def solo_runs(trial=False):
    """(player's name, length, score, when) of every finished score run, or time trial (its
    seconds), with merged names joined."""
    for g in RESULTS:
        if (g.get("trial") if trial else g.get("solo")) and not g.get("stopped") and g["players"]:
            p = g["players"][0]
            if not hidden(p["name"]):
                yield (board_name(p["name"]), g["goal"],
                       g.get("seconds", 0) if trial else p.get("points", 0), g.get("time", 0))


def solo_best(name, goal, trial=False):
    """This player's best earlier run of this length: {points or seconds, date} or None.
    A score run's best is the most points, a time trial's the fewest seconds."""
    mine = [(score, when) for who, length, score, when in solo_runs(trial)
            if who.casefold() == board_name(name).casefold() and length == goal]
    if not mine:
        return None
    score, when = min(mine, key=lambda m: (m[0] if trial else -m[0], m[1]))  # first reached
    return {"seconds" if trial else "points": score,
            "date": time.strftime("%Y-%m-%d", time.localtime(when))}


def solo_table():
    """[{name, best: {songs: {points, runs}}, trial: {tiles: {seconds, runs}}}]."""
    table = {}
    for trial, key, better in ((False, "best", max), (True, "trial", min)):
        for who, length, score, when in solo_runs(trial):
            row = table.setdefault(who.casefold(), {"name": who, "best": {}, "trial": {}})
            unit = "seconds" if trial else "points"
            best = row[key].setdefault(str(length), {unit: score, "runs": 0})
            best[unit], best["runs"] = better(best[unit], score), best["runs"] + 1
    return sorted(table.values(), key=lambda r: r["name"].casefold())


def change_names(r):
    """Merge two names of one player, rename one, hide one, or undo any of it."""
    if "rename" in r:
        old, new = str(r["rename"]).strip()[:40], " ".join(str(r["to"]).split())[:40]
        if not old or not new or old == new:
            raise Oops("Choose a name and type the new one.")
        if new.casefold() != old.casefold():
            if board_name(new).casefold() == old.casefold():
                forget(new)  # an alias of this player becomes the name
            new = spelled(board_name(new))
        forget(old)
        NAMES["merged"][old] = new
    elif "merge" in r:
        old, new = str(r["merge"]).strip()[:40], str(r["into"]).strip()[:40]
        if not old or not new or old.casefold() == new.casefold():
            raise Oops("Choose two different names.")
        if board_name(new).casefold() == old.casefold():
            raise Oops("%s is already merged into %s." % (new, old))
        new = spelled(board_name(new))
        forget(old)
        NAMES["merged"][old] = new
    elif "hide" in r:
        name = spelled(board_name(str(r["hide"]).strip()[:40]))
        if not name:
            raise Oops("Choose a name.")
        if not hidden(name):
            NAMES["hidden"].append(name)
    elif "restore" in r:
        forget(str(r["restore"]))
    else:
        raise Oops("Not found")
    write_json(NAMES_FILE, NAMES)


def store_result():
    """The game ends now, also when the others play on and stop halfway."""
    leave(played_song(GAME) if GAME else None)
    if GAME and (GAME.d["places"] or GAME.d.get("songs")):  # stopped early: kept, but marked
        RESULTS.append(dict(GAME.result(), **{"stopped": True} if not GAME.d["places"] else {}))
        write_json(RESULTS_FILE, RESULTS)
    if GAME and GAME.d.get("songs"):
        write_tables()


# Every song that was played to its answer, and what became of it.

def played_song(game):
    """What to remember of the song on the screen. None before its answer."""
    d = game.d
    if d["phase"] not in ("revealed", "won") or not d.get("result"):
        return None
    song, result, names = d["song"], d["result"], [t["name"] for t in d["teams"]]
    entry = {"game": d.get("began", 0), "time": int(time.time()), "round": d["round"],
             "wait": song.get("wait"), "region": SONGS.get(song["id"], {}).get("region", ""),
             "era": era_of(song["year"])}
    entry.update({k: song[k] for k in ("id", "artist", "title", "year", "genre")})
    if d["turn"] is None:
        entry["points"] = {n: x["points"] for n, x in zip(names, d["scores"])}
        entry["placed"] = {n: x["place"] == game.PLACE for n, x in zip(names, d["scores"])}
        entry["names"] = {n: [bool(x["artist"] or x["title"]), x["artist_ok"], x["title_ok"]]
                          for n, x in zip(names, d["scores"])}  # typed, artist right, song right
    else:
        entry.update(player=names[d["turn"]], right=result["right"], bought=result["bought"],
                     counted=bool(result.get("awarded")),  # the players counted the place as right
                     winner="" if result["winner"] is None else names[result["winner"]],
                     named=d["bonus"] is True, knew=[names[x["team"]] for x in d.get("others", [])
                                             if x["artist_ok"] and x["title_ok"]])
        naming = d.get("naming")
        entry.update(typed=bool(naming), artist_ok=bool(naming and naming["artist_ok"]),
                     title_ok=bool(naming and naming["title_ok"]),
                     steals=[{"player": names[s["team"]], "right": s["right"]}
                             for s in d.get("stolen_by") or []],
                     tokens={t["name"]: t["tokens"] for t in d["teams"]})
    return entry


def leave(entry):
    """The game goes on to something else: this song's story is over."""
    if entry and (entry["game"], entry["round"]) not in {
            (p["game"], p["round"]) for p in PLAYED[-3:]}:
        PLAYED.append(entry)
        write_json(PLAYED_FILE, PLAYED)


def forget_songs(d):
    """A game that was thrown away isn't counted: its songs go from the statistics too. (They
    still count as heard, which is kept elsewhere.)"""
    began = d.get("began")
    left = [p for p in PLAYED if not began or p.get("game") != began]
    if len(left) < len(PLAYED):
        PLAYED[:] = left
        write_json(PLAYED_FILE, PLAYED)


def read_old_log():
    """Games from before there was a list of songs: the log has most of it."""
    games, played, drawn = [], [], {}
    try:
        with open(LOG_FILE, encoding="utf-8") as f:
            lines = [x.rstrip("\n") for x in f]
    except OSError:
        return games, played
    for line in lines:
        try:
            when = int(time.mktime(time.strptime(line[:19], "%Y-%m-%d %H:%M:%S")))
        except ValueError:
            continue
        what = line[20:].split(" | ")
        if what[0] == "NEW GAME" and len(what) > 3:
            games.append({"began": when, "names": sorted(what[1].split(", ")), "songs": 0})
        elif what[0] == "song" and len(what) == 4 and what[2].isdigit():
            artist, _, title = what[1].partition(" - ")
            year = int(what[2])
            drawn[what[1]] = {"id": what[1], "artist": artist, "title": title, "year": year,
                              "genre": what[3], "era": era_of(year), "region": SONGS.get(
                                  what[1], {}).get("region", "")}
        elif what[0] == "reveal" and len(what) > 1 and what[1] in drawn and games:
            games[-1]["songs"] += 1
            played.append(dict(drawn[what[1]], game=games[-1]["began"], time=when,
                               round=games[-1]["songs"],
                               winner="" if what[-1] == "-" else what[-1]))
    return games, played


def load_played():
    """All played songs. The first time, also fill in when the earlier games began."""
    if os.path.exists(PLAYED_FILE):
        return read_json(PLAYED_FILE, [])
    games, played = read_old_log()
    for r in RESULTS:
        mine = [g for g in games if g["began"] <= r["time"]
                and g["names"] == sorted(p["name"] for p in r["players"])]
        if mine and not r.get("began"):
            r.update(began=mine[-1]["began"], songs=mine[-1]["songs"])
    if played:
        write_json(PLAYED_FILE, played)
        write_json(RESULTS_FILE, RESULTS)
    return played


def kind_of(g):
    if g.get("solo"):
        name = "Score run, %d songs" % g["goal"]
    elif g.get("trial"):
        name = "Time trial, %d tiles" % g["goal"]
    elif g["game"] == "points":
        name = "Points, %d songs" % g["goal"]
    else:
        name = "%s, %d tiles" % (g["game"].capitalize(), g["goal"])
    return (name + " (children)" * bool(g.get("kids")) + " (film music)" * bool(g.get("film"))
            + " (stopped)" * bool(g.get("stopped")))


def games_list():
    """Finished games, the latest first."""
    out = []
    for g in RESULTS[::-1]:
        began = g.get("began")
        players = sorted(g["players"], key=lambda p: (
            p.get("place") or 99, -p.get("points", 0), -p.get("tiles", 0)))
        score = "points" if g["game"] == "points" else "tiles"
        out.append({"date": time.strftime("%Y-%m-%d", time.localtime(began or g["time"])),
                    "start": time.strftime("%H:%M", time.localtime(began)) if began else "",
                    "minutes": round((g["time"] - began) / 60) if began else None,
                    "kind": kind_of(g), "songs": g.get("songs") or None, "winner": g["winner"],
                    "stopped": bool(g.get("stopped")),
                    "players": [{"name": p["name"], "score": p.get(score, 0),
                                 "place": p.get("place")} for p in players]})
    return out


def played_mix():
    """What was chosen and what was played, in games where the settings are known."""
    known = [g for g in RESULTS if g.get("mix") and not g.get("kids") and not g.get("film")]
    if GAME and GAME.d.get("mix") and not (GAME.d["settings"]["kids"]
                                           or GAME.d["settings"].get("film")):
        known = known + [GAME.d]
    chosen, played = {}, {}
    began = {g.get("began"): g for g in known}
    songs = [p for p in PLAYED if p["game"] in began]
    for p in songs:
        for what in ("genre", "era", "region"):
            count = played.setdefault(what, {})
            count[p[what]] = count.get(p[what], 0) + 1
            for name, part in began[p["game"]]["mix"][what].items():
                total = chosen.setdefault(what, {})
                total[name] = total.get(name, 0) + part
    order = {"genre": list(dict.fromkeys(list(GENRES) + list(FINNISH))),
             "era": [e[0] for e in ERAS], "region": ["INT", "FI"]}
    return {"songs": len(songs), "all": len(PLAYED), "rows": {
        what: [[n, round(chosen[what].get(n, 0), 1), played[what].get(n, 0)] for n in names
               if n in chosen[what] or n in played[what]]
        for what, names in order.items() if songs}}


def statistics():
    waits = [p["wait"] for p in PLAYED[-100:] if p.get("wait") is not None]
    return {"board": leaderboard(), "games": games_list(), "mix": played_mix(),
            "players": player_statistics(),
            "wait": round(sum(waits) / len(waits), 1) if waits else None}


def table(rows):
    """For Excel with Finnish settings: semicolons, and a mark that says UTF-8."""
    out = io.StringIO()
    csv.writer(out, delimiter=";", lineterminator="\r\n").writerows(rows)
    return "\ufeff" + out.getvalue()


def games_table():
    rows = [["date", "start", "minutes", "game", "songs", "winner", "player", "place", "score",
             "turns", "right place", "songs named", "steals", "knew on others' turns"]]
    for g, shown in zip(RESULTS[::-1], games_list()):
        for p in g["players"]:
            score = p.get("points", 0) if g["game"] == "points" else p.get("tiles", 0)
            rows.append([shown["date"], shown["start"], shown["minutes"], shown["kind"],
                         shown["songs"], g["winner"], p["name"], p.get("place"), score,
                         p["turns"], p["placed"], p["named"], p["stolen"], p.get("knew", 0)])
    return table(rows)


def songs_table():
    rows = [["game", "round", "time", "artist", "song", "year", "era", "genre", "region", "player",
             "right place", "tile went to", "named", "knew too", "points", "seconds to start"]]
    for p in PLAYED:
        at = time.localtime(p["time"])
        rows.append([time.strftime("%Y-%m-%d %H:%M", time.localtime(p["game"])), p["round"],
                     time.strftime("%H:%M:%S", at), p["artist"], p["title"], p["year"], p["era"],
                     p["genre"], p["region"], p.get("player", ""),
                     {True: "yes", False: "no"}.get(p.get("right"), ""), p.get("winner", ""),
                     {True: "yes", False: "no"}.get(p.get("named"), ""),
                     ", ".join(p.get("knew", [])),
                     ", ".join("%s %d" % x for x in p.get("points", {}).items()),
                     "" if p.get("wait") is None else str(p["wait"]).replace(".", ",")])
    return table(rows)


TABLES = {"games.csv": games_table, "songs_played.csv": songs_table}


def write_tables():
    for name, make in TABLES.items():
        try:
            with open(os.path.join(DATA, name), "w", encoding="utf-8", newline="") as f:
                f.write(make())
        except OSError as e:  # Excel may have it open; the next game writes it again
            log("could not write", name, e)


def setup_info():
    stopped = TROUBLE["now"] and TROUBLE["now"]["stops"]  # told instead of an unknown version
    playable = [s for i, s in SONGS.items() if i not in BAD and PLAYER.can_play(i)]
    return {"source": SOURCE, "songs": len(SONGS), "playable": len(playable),
            "finnish": sum(s["region"] == "FI" for s in playable),
            "clicking": PLAYER.clicker is not None, "app": PLAYER.app.name, "apps": player_apps(), "message": PLAYER.setup_message,
            "scanning": PLAYER.scanning, "join": JOIN, "board": leaderboard(), "added": ADDED,
            "last": LAST,
            "build": BUILD, "version": version_text(), "help": help_info(), "history": history_info(), "lobby": lobby_for_screen(), "saved": saved_games(), "trouble": TROUBLE["now"],
            "compat": "" if COMPAT["ok"] or stopped else COMPAT["text"],
            "kids": sum(s["kids"] for s in SONGS.values()),
            "films": sum(s["genre"] == FILM for s in SONGS.values()), "facts": len(FACTS),
            "genres": GENRES, "eras": {e[0]: e[3] for e in ERAS}}


def shopping_list(raw):
    """A balanced list of songs that are not in the library yet."""
    settings = dict(clean_settings(dict(raw, teams=["x"])), sound=False)
    picker = Picker(settings)
    allowed = [s for s in picker.allowed() if s["id"] not in PLAYER.tracks]
    lines = []
    while len(lines) < 200:
        song = picker.pick(allowed) if allowed else None
        if not song:
            break
        lines.append(song["artist"] + " - " + song["title"])
    return "\n".join(lines)


# ---------- statistics for each player: decades, genres, streaks and head to head ----------
# From PLAYED (every song that was played to its answer) and RESULTS (the games). Names are
# counted as on the leaderboard: merged names together, hidden ones left out. Nothing new is
# saved, except that points mode's songs tell since 2027-01-01 who placed them right ("placed")
# and who named them ("names").

ENOUGH = 5  # guesses of a decade or a genre before it can be somebody's strongest or weakest


def guesses(song):
    """[(player's name, was the place right)] for a played song. A bought tile isn't a guess."""
    if isinstance(song.get("placed"), dict):  # points mode: everybody places every song
        return list(song["placed"].items())
    if song.get("player") and song.get("right") is not None and not song.get("bought"):
        return [(song["player"], song["right"])]
    return []


def namings(song):
    """[(player's name, [typed something, artist right, song right])] for a played song."""
    if isinstance(song.get("names"), dict):  # points mode
        return list(song["names"].items())
    if song.get("player") and "typed" in song and not song.get("bought"):
        return [(song["player"], [song["typed"], song.get("artist_ok"), song.get("title_ok")])]
    return []


def longest_run(hits):
    """(the longest run of right ones, the run that is still on)"""
    best = run = 0
    for hit in hits:
        run = run + 1 if hit else 0
        best = max(best, run)
    return best, run


def extremes(rows):
    """The strongest and the weakest of [name, right, guesses], if there is a difference."""
    known = [r for r in rows if r[2] >= ENOUGH]
    if not known:
        return None, None
    strong = max(known, key=lambda r: (r[1] / r[2], r[2]))
    weak = min(known, key=lambda r: (r[1] / r[2], -r[2]))
    return (strong, weak) if strong[1] / strong[2] > weak[1] / weak[2] else (None, None)


def ranks(g):
    """{name as on the leaderboard: how they did} in a finished game; smaller is better."""
    score, found = "points" if g["game"] == "points" else "tiles", {}
    for p in g["players"]:
        if not hidden(p["name"]):
            name = board_name(p["name"])
            rank = (p.get("place") or (1 if is_winner(p, g) else 99), -p.get(score, 0))
            found[name] = min(rank, found.get(name, rank))  # two names of one player
    return found


def player_statistics():
    """[{name, turns, placed, best_run, run, best_wins, wins_run, eras, genres, strong, weak,
    naming: [songs, artist right, song right], steals: [tried, right], against}] of everybody who has guessed or finished a game, the most guesses first."""
    people = {}

    def person(name):
        return people.setdefault(name.casefold(), {"name": name, "hits": [], "won": [], "era": {},
                                                   "genre": {}, "against": {},
                                                   "naming": [0, 0, 0], "steals": [0, 0]})
    # Names are typed in most games, but not when they are said aloud or shown: those songs
    # would count as not known. A game where nobody typed anything is left out of the naming.
    with_names = {song.get("game") for song in PLAYED if any(n[0] for _, n in namings(song))}
    for song in PLAYED:
        for name, (_, artist, title) in namings(song) if song.get("game") in with_names else ():
            if not hidden(name):
                count = person(board_name(name))["naming"]
                count[:] = [count[0] + 1, count[1] + bool(artist), count[2] + bool(title)]
        for steal in song.get("steals") or []:
            if not hidden(steal["player"]):
                count = person(board_name(steal["player"]))["steals"]
                count[:] = [count[0] + 1, count[1] + bool(steal["right"])]
        for name, right in guesses(song):
            if hidden(name):
                continue
            who = person(board_name(name))
            who["hits"].append(bool(right))
            for what in ("era", "genre"):
                count = who[what].setdefault(song.get(what) or "?", [0, 0])
                count[0] += bool(right)
                count[1] += 1
    for g in RESULTS:
        if g.get("stopped") or g.get("solo") or g.get("trial"):
            continue
        found = ranks(g)
        if len(found) < 2:
            continue
        for name, rank in found.items():
            who = person(name)
            who["won"].append(rank[0] == 1)
            for other, theirs in found.items():
                if other != name:
                    row = who["against"].setdefault(other.casefold(), [other, 0, 0, 0, 0])
                    row[1] += 1
                    row[2 if rank < theirs else 3 if rank > theirs else 4] += 1
    order = {"era": [e[0] for e in ERAS], "genre": list(dict.fromkeys(list(GENRES) + list(FINNISH)))}
    out = []
    for who in people.values():
        rows = {what: [[n, *who[what][n]] for n in names + sorted(set(who[what]) - set(names))
                       if n in who[what]] for what, names in order.items()}
        rows["genre"].sort(key=lambda r: -r[2])
        best, run = longest_run(who["hits"])
        wins, wins_run = longest_run(who["won"])
        strong, weak = zip(*(extremes(rows[what]) for what in ("era", "genre")))
        out.append({"name": who["name"], "turns": len(who["hits"]), "placed": sum(who["hits"]),
                    "best_run": best, "run": run, "games": len(who["won"]), "wins": sum(who["won"]),
                    "best_wins": wins, "wins_run": wins_run, "eras": rows["era"],
                    "genres": rows["genre"], "strong": [s for s in strong if s],
                    "weak": [w for w in weak if w], "naming": who["naming"], "steals": who["steals"],
                    "against": sorted(who["against"].values(), key=lambda a: (-a[1], a[0].casefold()))})
    return sorted(out, key=lambda p: (-p["turns"], p["name"].casefold()))



# ---------- the start page's "Help and updates" ----------
# On the computer only, never on phones (ON_MAC_ONLY). Slow jobs run in threads of their own:
# do() holds LOCK, so a job under it would stop the game for everybody.

REPORT_TO = ""  # the address for reports, an alias that the user gives: only here, nowhere else
HELP = {"report": {"busy": False, "zip": "", "error": ""},
        "update": {"checking": False, "newest": "", "news": [], "error": "", "checked": False,
                   "result": None, "updating": False}}
UPDATE_CODE = 75  # songster.py's exit code for start_songster.py: "update me, then start me again"


def stop_songster(code):
    """Stops Songster with this exit code. Replaced in the tests."""
    try:
        PLAYER.close()
    except (RuntimeError, OSError):
        pass
    os._exit(code)


EXIT = {"it": stop_songster}


def last_update():
    """How the update before this start went, from update_result.json: shown once."""
    for path in (os.path.join(DATA, "update_result.json"),  # an updater from before 3.0.0
                 os.path.join(HERE, "update_result.json")):  # wrote it here
        try:
            with open(path, encoding="utf-8") as f:
                result = json.load(f)
            os.remove(path)
            break
        except (OSError, ValueError):
            continue
    else:
        return None
    if not isinstance(result, dict):
        return None
    if result.get("ok") and result.get("before") == result.get("after"):
        return None
    news = result.get("news") if result.get("ok") else None  # of every version it brought
    return {"ok": bool(result.get("ok")), "version": RELEASE,
            "news": [str(line) for line in news] if isinstance(news, list) else [],
            "crashed": bool(result.get("crashed"))}


def helper_script(name):
    """One of Songster's own scripts beside songster.py, loaded as a module."""
    import importlib.util
    path = os.path.join(HERE, "tools", name + ".py")
    if not os.path.exists(path):
        raise Oops("%s.py is missing in Songster's folder. Update Songster, or set it up again."
                   % name)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def opener(target, reveal=False):
    """Opens a file, folder or link the way a double-click would; reveal: shows a file in
    its folder. Replaced in the tests, so that nothing opens on the computer that tests."""
    if sys.platform == "darwin":
        subprocess.run(["open"] + (["-R"] if reveal else []) + [target], capture_output=True,
                       timeout=30)
    elif sys.platform == "win32":
        if reveal:
            subprocess.run(["explorer", "/select,", target], capture_output=True, timeout=30)
        else:
            os.startfile(target)
    else:
        subprocess.run(["xdg-open", os.path.dirname(target) if reveal else target],
                       capture_output=True, timeout=30)


OPEN = {"it": opener}


def start_report(said):
    """Makes a report in a thread: the page shows when it's ready."""
    state = HELP["report"]
    if state["busy"]:
        raise Oops("A report is being made already.")
    module = helper_script("songster_report")
    state.update(busy=True, zip="", error="")
    said = str(said or "")[:4000]

    def work():
        try:
            _, packed = module.make_report(HERE, said=said)
            state["zip"] = packed
            log("report made", os.path.basename(packed))
        except Exception as e:  # the page tells; the game goes on
            state["error"] = "The report couldn't be made: %s" % (str(e) or repr(e))
            log("report failed", repr(e))
        finally:
            state["busy"] = False
            changed()
    threading.Thread(target=work, daemon=True).start()


def report_file():
    path = HELP["report"]["zip"]
    if not path or not os.path.exists(path):
        raise Oops("Make a report first.")
    return path


def show_report():
    OPEN["it"](report_file(), reveal=True)


def mail_app_handles_links(run=None):
    """Is Apple Mail the Mac's app for email links (also when none was chosen)?"""
    done = (run or subprocess.run)(["defaults", "read", "com.apple.LaunchServices/"
                           "com.apple.launchservices.secure", "LSHandlers"],
                          capture_output=True, text=True, timeout=10)
    found = re.search(r'LSHandlerRoleAll = "([^"]+)";\s*LSHandlerURLScheme = mailto;',
                      done.stdout or "")
    return not found or found.group(1).lower() == "com.apple.mail"


def as_text(value):
    """A string for AppleScript."""
    return '"%s"' % value.replace("\\", "\\\\").replace('"', '\\"')


def mail_on_mac(path, subject, body, run=None):
    """A new message in Apple Mail with the file in it. False if Mail isn't the email app or
    has no account: then the link and the folder are used."""
    run = run or subprocess.run
    if not mail_app_handles_links(run):
        return False
    accounts = run(["osascript", "-e", 'tell application "Mail" to count of accounts'],
                              capture_output=True, text=True, timeout=60)
    if accounts.returncode or not accounts.stdout.strip().isdigit() or not int(accounts.stdout):
        return False
    to = ("\n    make new to recipient at end of to recipients with properties {address:%s}"
          % as_text(REPORT_TO)) if REPORT_TO else ""
    script = """tell application "Mail"
  set m to make new outgoing message with properties {subject:%s, content:%s, visible:true}
  tell m%s
    make new attachment with properties {file name:(POSIX file %s)} at after the last paragraph
  end tell
  activate
end tell""" % (as_text(subject), as_text(body), to, as_text(path))
    done = run(["osascript", "-e", script], capture_output=True, text=True, timeout=60)
    return done.returncode == 0


def windows_mail_ready(reg=None):
    """Is there an email program that can take the file? Outlook that was never set up (it
    comes with Office) and no program at all would only show a confusing message."""
    if reg is None:
        import winreg as reg
    client = ""
    for root in (reg.HKEY_CURRENT_USER, reg.HKEY_LOCAL_MACHINE):  # the user's choice first
        with contextlib.suppress(OSError):
            client = client or str(reg.QueryValue(root, r"Software\Clients\Mail") or "")
    if client != "Microsoft Outlook":
        return bool(client)
    for place in [r"Software\Microsoft\Office\%s\Outlook\Profiles" % v for v in ("16.0", "15.0")] + [
            r"Software\Microsoft\Windows NT\CurrentVersion\Windows Messaging Subsystem\Profiles"]:
        with contextlib.suppress(OSError):
            with reg.OpenKey(reg.HKEY_CURRENT_USER, place) as key:
                if reg.QueryInfoKey(key)[0]:  # the key can be there with no profile in it
                    return True
    return False


def mail_on_windows(path, subject, body):
    """Simple MAPI: classic Outlook or Thunderbird opens a new message with the file in it.
    False where no such email program is set up (new Outlook, email in a browser)."""
    import ctypes
    from ctypes import wintypes

    class Recipient(ctypes.Structure):
        _fields_ = [("reserved", wintypes.ULONG), ("kind", wintypes.ULONG),
                    ("name", ctypes.c_char_p), ("address", ctypes.c_char_p),
                    ("id_size", wintypes.ULONG), ("id", ctypes.c_void_p)]

    class Attachment(ctypes.Structure):
        _fields_ = [("reserved", wintypes.ULONG), ("flags", wintypes.ULONG),
                    ("position", wintypes.ULONG), ("path", ctypes.c_char_p),
                    ("name", ctypes.c_char_p), ("kind", ctypes.c_void_p)]

    class Message(ctypes.Structure):
        _fields_ = [("reserved", wintypes.ULONG), ("subject", ctypes.c_char_p),
                    ("text", ctypes.c_char_p), ("kind", ctypes.c_char_p),
                    ("date", ctypes.c_char_p), ("thread", ctypes.c_char_p),
                    ("flags", wintypes.ULONG), ("sender", ctypes.c_void_p),
                    ("recipient_count", wintypes.ULONG), ("recipients", ctypes.c_void_p),
                    ("file_count", wintypes.ULONG), ("files", ctypes.c_void_p)]

    code = "mbcs"
    try:
        mapi = ctypes.windll.LoadLibrary("mapi32.dll")
        attachment = Attachment(0, 0, 0xFFFFFFFF, path.encode(code), os.path.basename(path).encode(code), None)
        to = Recipient(0, 1, REPORT_TO.encode(code), ("SMTP:" + REPORT_TO).encode(code), 0, None)
        message = Message(0, subject.encode(code, "replace"), body.encode(code, "replace"), None,
                          None, None, 0, None, 1 if REPORT_TO else 0,
                          ctypes.cast(ctypes.pointer(to), ctypes.c_void_p) if REPORT_TO else None,
                          1, ctypes.cast(ctypes.pointer(attachment), ctypes.c_void_p))
        MAPI_LOGON_UI, MAPI_DIALOG = 0x1, 0x8
        result = mapi.MAPISendMail(0, 0, ctypes.byref(message), MAPI_LOGON_UI | MAPI_DIALOG, 0)
    except (OSError, AttributeError, ValueError):
        return False
    return result in (0, 1)  # 0 sent or saved, 1 the player closed it: either way it opened


def mail_with_file(path, subject, body):
    """Opens a new message with the file in it where the computer's email program allows."""
    try:
        if sys.platform == "darwin":
            return mail_on_mac(path, subject, body)
        if sys.platform == "win32":
            return windows_mail_ready() and mail_on_windows(path, subject, body)
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return False


MAIL = {"it": mail_with_file}


MAILING = {"open": False}


def email_report():
    """A new message with the report in it, where the email program lets Songster add it;
    otherwise with a subject and text, and the file shown beside it to drag in (an email
    link can't hold a file). Songster sends nothing: the player presses Send. In a thread:
    Outlook answers only when its window is closed, and the game goes on meanwhile."""
    path = report_file()
    if MAILING["open"]:
        raise Oops("The email is open already: look for its window behind the others.")
    MAILING["open"] = True

    def work():
        try:
            open_email(path)
        except Exception as e:  # the game goes on, and the button can be pressed again
            log("report email failed", repr(e))
        finally:
            MAILING["open"] = False
    threading.Thread(target=work, daemon=True).start()


def open_email(path):
    name = os.path.basename(path)
    subject = name[:-4]
    if MAIL["it"](path, subject, "Hello,\n\nHere is a report from Songster.\n\n"):
        log("report email", "opened with the file in it")
        return
    body = ("Hello,\n\nHere is a report from Songster. The file is %s: it is in the folder "
            "that opened beside this message. Please drag it into this message.\n\n" % name)
    OPEN["it"]("mailto:%s?subject=%s&body=%s" % (
        REPORT_TO, urllib.parse.quote(subject), urllib.parse.quote(body)))
    OPEN["it"](path, reveal=True)


def git_copy():
    """The developers' own copy: it is updated with git pull."""
    return os.path.isdir(os.path.join(HERE, ".git"))


def check_updates(pressed=False):
    """Asks GitHub for the newest release, in a thread. Without an answer it says nothing,
    unless "Check for updates" was pressed."""
    state = HELP["update"]
    if state["checking"]:
        return
    state.update(checking=True, error="")

    def work():
        try:
            u = helper_script("update_songster")
            have = u.installed(HERE)
            newest, tag = u.newest_release(u.TAGS, u.FEED)
            news = []
            if newest > have:
                try:
                    with urllib.request.urlopen(u.NOTES.format(tag=tag), timeout=30) as r:
                        news = u.news(r.read().decode("utf-8", "replace"), have, newest)
                except (OSError, ValueError):
                    news = ["(What's new couldn't be read from GitHub.)"]
            older = []
            if hasattr(u, "earlier_releases"):
                older = [u.shown(v) for v in u.earlier_releases(u.TAGS, u.FEED, have)]
            state.update(newest=u.shown(newest) if newest > have else "", news=news, checked=True,
                         have=u.shown(have) if have > (0, 0, 0) else "", older=older)
            log("update check", "newest %s, here %s" % (u.shown(newest), RELEASE))
        except (Oops, RuntimeError, OSError, ValueError) as e:
            state["error"] = "Couldn't check for updates." if pressed else ""
            log("update check failed", str(e))
        finally:
            state["checking"] = False
            changed()
    threading.Thread(target=work, daemon=True).start()


def go_back(version):
    """Back to an earlier release, chosen on the start page: as "Update now", but the
    updater is told which release to install (data/update_wanted.json)."""
    version = str(version or "")
    if version not in HELP["update"].get("older", []):
        raise Oops("Check for updates first, then choose the version to go back to.")
    if git_copy() or GAME and GAME.d["phase"] != "won" or os.environ.get("SONGSTER_STARTER") != "1":
        return update_now()  # says why not
    os.makedirs(DATA, exist_ok=True)
    write_json(os.path.join(DATA, "update_wanted.json"), {"version": version})
    log("update", "going back to %s" % version)
    update_now()


def update_now():
    """Under start_songster.py: Songster stops with UPDATE_CODE right after this answer, and
    the starter updates and starts it again. Started otherwise, it says how to update."""
    if git_copy():
        raise Oops("This is a git copy of Songster: update it with git pull.")
    if GAME and GAME.d["phase"] != "won":
        raise Oops("Finish or end the game first.")
    if os.environ.get("SONGSTER_STARTER") != "1":
        script = "update_songster.bat" if sys.platform == "win32" else "update_songster.command"
        raise Oops("To update: close Songster (Ctrl + C in its window), then double-click %s "
                   "in Songster's tools folder." % script)
    HELP["update"]["updating"] = True
    log("update", "Update now pressed: stopping for start_songster.py")

    def go():
        time.sleep(0.5)  # the answer reaches the page first
        history_back_on()
        EXIT["it"](UPDATE_CODE)
    threading.Thread(target=go, daemon=True).start()


def close_songster():
    """"Close Songster" at the bottom of the start page: the music stops, a game that is on
    stays saved for next time, and Songster ends as with Ctrl + C."""
    log("closed", "from the start page")
    if GAME:
        write_json(SAVE_FILE, GAME.d)

    def go():
        time.sleep(0.5)  # the answer reaches the page first
        history_back_on()
        EXIT["it"](0)
    threading.Thread(target=go, daemon=True).start()


def help_info():
    """What the start page shows: never whole paths, which hold the user's name."""
    r, u = HELP["report"], HELP["update"]
    return {"report": {"busy": r["busy"], "error": r["error"],
                       "zip": os.path.basename(r["zip"]) if r["zip"] else ""},
            "update": {"checking": u["checking"], "error": u["error"], "checked": u["checked"],
                       "older": u.get("older", []),
                       "newest": u["newest"], "news": u["news"],
                       "have": u.get("have") or RELEASE,  # the installed one, as updates see it
                       "git": git_copy(), "result": u["result"], "updating": u["updating"]},
            "sound": HELP.get("sound")}

# ---------- "Test the sound": the start page's, mac_check.py's and spotify_check.py's ----------
# One list of songs and one way of judging. The page's test plays them with the running
# Songster's own PLAYER, the way a game does (a second program would control the same app at
# the same time), between games only; the two checks are for the developers.

SOUND_SONGS = [("a-ha", "Take On Me", 1985, "pop"), ("Bon Jovi", "It's My Life", 2000, "rock"),
               ("Käärijä", "Cha Cha Cha", 2023, "pop"),
               ("Antonio Vivaldi", "The Four Seasons: Spring", 1725, "classical")]
SOUND_FILE_NAME = "sound_test.txt"  # the last result, for the report
HELP["sound"] = {"busy": False, "results": [], "done": "", "error": ""}


def sound_song(artist, title, year, genre):
    return {"id": artist + " - " + title, "artist": artist, "title": title, "year": year,
            "genre": genre, "also_artists": [], "also_titles": [], "kids": False,
            "region": "FI" if artist == "Käärijä" else "INT"}


def judge(first, second):
    """Did the song really play from its start? Two positions a little apart."""
    return None not in (first, second) and second > first and first < 10


def try_song(song, screens, wait=None, playing=None):
    """(played, what happened, the name the app shows) for one song, played like a game's
    would be. playing(name): a check's own look at what plays, before it is paused."""
    wait = wait or time.sleep
    app = PLAYER.app
    PLAYER.misses, PLAYER.failures = [], 0  # each song on its own
    PLAYER.wanted = song["id"]
    PLAYER.do_start(dict(song), {"screens": screens, "start": "beginning"})
    if PLAYER.loaded != song["id"]:
        return False, PLAYER.message or "it didn't start", ""
    PLAYER.stop_timer()
    first = app.position()
    wait(2)
    second = app.position()
    name = app.now_playing() or ""
    if playing:
        playing(name)
    app.pause()
    if not judge(first, second):
        return False, "it started but doesn't play from the start (%s s, then %s s)" % (
            first, second), name
    return True, "plays: %s" % (name or song["title"]), name


def start_sound_test(wait=None):
    state = HELP["sound"]
    if state["busy"]:
        raise Oops("The sound is being tested already.")
    if GAME and GAME.d["phase"] != "won":
        raise Oops("Finish or end the game first.")
    if COMPAT.get("ok") is False or PLAYER.app.problem():
        raise Oops(PLAYER.app.problem() or COMPAT.get("text") or "Sound doesn't work here.")
    if PLAYER.clicker is None:
        raise Oops("Songster was started without --allow-clicking, so only songs in your "
                   "library can play. Start it with Songster.command or Songster.bat.")
    if PLAYER.app.is_playing():
        raise Oops("Something is playing in the music app. Pause it first, then test.")
    state.update(busy=True, results=[], done="", error="")
    changed()

    def work():
        lines = ["Sound test, Songster %s, %s, %s" % (version_text(), PLAYER.app.name,
                                                     time.strftime("%Y-%m-%d %H:%M"))]
        try:
            for n, row in enumerate(SOUND_SONGS):
                song = sound_song(*row)
                ours = song["id"] not in SONGS  # only for the test: not one of the game's
                SONGS.setdefault(song["id"], song)
                try:
                    ok, said, _ = try_song(song, 1 if n % 2 == 0 else 2, wait)
                except Exception as e:  # one song's trouble is that song's result
                    ok, said = False, "error: %s" % (str(e) or repr(e))
                finally:
                    if ours:
                        SONGS.pop(song["id"], None)
                state["results"].append({"song": "%s - %s" % (row[0], row[1]), "ok": ok,
                                         "said": said})
                lines.append("%s  %s - %s: %s" % ("OK    " if ok else "FAILED", row[0], row[1], said))
                changed()
            good = sum(r["ok"] for r in state["results"])
            state["done"] = ("The sound works: all %d songs played." % good
                             if good == len(SOUND_SONGS) else
                             "%d of %d songs played. Make a report, so that it can be fixed."
                             % (good, len(SOUND_SONGS)))
        finally:
            lines.append(state["done"] or "stopped")
            try:
                with open(os.path.join(DATA, SOUND_FILE_NAME), "w", encoding="utf-8") as f:
                    f.write("\n".join(lines) + "\n")
            except OSError:
                pass
            state["busy"] = False
            changed()
    threading.Thread(target=work, daemon=True).start()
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
# ---------- the menu's Songs and library: every song the game can draw, searched ----------
# Only the main screen may read it (a phone would see every year). "Leave out" keeps a song
# out of games, as "Report this song" does (BAD); songs added with "Add an artist" can be
# removed again. Decided with the user on 2027-01-02, from dev/docs/mockups/library.html.

LEFT_OUT = "left out"   # BAD's reason for a song left out in Songs and library


def song_list():
    """What the search shows: one short row per song, and the counts."""
    rows = []
    for s in SONGS.values():
        state = "out" if s["id"] in BAD else "missing" if s["id"] in MISSING else ""
        rows.append([s["id"], s["year"], s["title"], s["artist"], s["genre"], s["region"],
                     s.get("from", "built"), int(HISTORY.get(s["id"], 0)), state,
                     BAD.get(s["id"], "") if state == "out" else ""])
    used = [s for s in SONGS.values() if s["id"] not in BAD]
    return {"rows": rows, "songs": len(used), "finnish": sum(s["region"] == "FI" for s in used),
            "added": sum(s.get("from") == "added" for s in SONGS.values()), "now": int(time.time())}


def leave_out(song_id, out):
    """Keeps a song out of games, or puts it back (also one reported during a game)."""
    if song_id not in SONGS:
        raise Oops("That song isn't in the list any more. Reload the page.")
    if out:
        BAD.setdefault(song_id, LEFT_OUT)
    else:
        BAD.pop(song_id, None)
    write_json(BAD_FILE, BAD)
    log("library", "left out" if out else "put back", song_id)


def remove_added(song_id):
    """A song added with "Add an artist" goes away again, from this computer's list."""
    song = SONGS.get(song_id)
    if not song or song.get("from") != "added":
        raise Oops("Only songs added with Add an artist can be removed.")
    if GAME and GAME.d.get("song", {}).get("id") == song_id and GAME.d["phase"] != "won":
        raise Oops("This song is playing in the game now. Remove it after it.")
    kept = [s for s in read_json(EXTRA_FILE, []) if s["artist"] + " - " + s["title"] != song_id]
    write_json(EXTRA_FILE, kept)
    SONGS.pop(song_id, None)
    BAD.pop(song_id, None)
    write_json(BAD_FILE, BAD)
    log("library", "removed", song_id)


def ask_for_songs(artist, title, genre):
    """Add an artist's "Ask for these songs": an email to the developers, with the songs typed
    in the panel and those added on this computer, so that they can come into everyone's
    Songster with a new version. Songster sends nothing: the player presses Send."""
    artist, title = " ".join(artist.split())[:80], " ".join(title.split())[:80]
    added = [s for s in SONGS.values() if s.get("from") == "added"]
    if not artist and not added:
        raise Oops("Type an artist, and a song if you like, then ask.")
    lines = ["Hello,", "", "Please add these to Songster:", ""]
    if artist:
        lines.append("- %s%s (%s)" % (artist, " - " + title if title else ", the best-known songs", genre))
    if added:
        lines += ["", "Added with Add an artist on this computer:"]
        lines += ["- %s - %s (%d, %s)" % (s["artist"], s["title"], s["year"], s["genre"])
                  for s in sorted(added, key=lambda s: (s["artist"], s["year"]))[:60]]
    lines += ["", "From Songster %s" % version_text()]
    OPEN["it"]("mailto:%s?subject=%s&body=%s" % (REPORT_TO, urllib.parse.quote("Songster: songs to add"),
                                                 urllib.parse.quote("\n".join(lines) + "\n")))
    log("library", "asked for songs", artist or "-", len(added))
# ---------- phones ----------

def qr_svg(text):
    """A QR code (version 3, level L, up to 53 characters) as SVG."""
    data = text.encode()
    if len(data) > 53:
        return ""
    bits = "0100" + format(len(data), "08b") + "".join(format(b, "08b") for b in data)
    bits += "0" * min(4, 440 - len(bits))
    bits += "0" * (-len(bits) % 8)
    code = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    code += [236, 17] * 55
    code = code[:55]
    exp, log, x = [0] * 512, [0] * 256, 1  # arithmetic for the error correction
    for i in range(255):
        exp[i] = exp[i + 255] = x
        log[x] = i
        x = x << 1 ^ (285 if x > 127 else 0)
    gen = [1]
    for i in range(15):
        gen = [(exp[log[a] + i] if a else 0) ^ b for a, b in zip([0] + gen, gen + [0])]
    rest = code + [0] * 15
    for i in range(55):
        if rest[i]:
            f = log[rest[i]]
            for j, g in enumerate(gen):
                if g:
                    rest[i + j] ^= exp[log[g] + f]
    stream = "".join(format(b, "08b") for b in code + rest[55:]) + "0" * 7

    n = 29
    grid = [[None] * n for _ in range(n)]

    def square(row, col, size, dark):
        for r in range(row, row + size):
            for c in range(col, col + size):
                if 0 <= r < n and 0 <= c < n:
                    grid[r][c] = dark
    for r, c in ((0, 0), (0, n - 7), (n - 7, 0)):
        square(r - 1, c - 1, 9, 0)
        square(r, c, 7, 1)
        square(r + 1, c + 1, 5, 0)
        square(r + 2, c + 2, 3, 1)
    square(20, 20, 5, 1)
    square(21, 21, 3, 0)
    square(22, 22, 1, 1)
    for i in range(8, n - 8):
        grid[6][i] = grid[i][6] = 1 - i % 2
    grid[n - 8][8] = 1
    form = "111011111000100"  # level L, mask 0
    near = [(8, i) for i in (0, 1, 2, 3, 4, 5, 7, 8)] + [(i, 8) for i in (7, 5, 4, 3, 2, 1, 0)]
    far = [(n - 1 - i, 8) for i in range(7)] + [(8, n - 8 + i) for i in range(8)]
    for spots in (near, far):
        for (r, c), bit in zip(spots, form):
            grid[r][c] = int(bit)
    k, up = 0, True
    for right in (28, 26, 24, 22, 20, 18, 16, 14, 12, 10, 8, 5, 3, 1):
        for r in (range(n - 1, -1, -1) if up else range(n)):
            for c in (right, right - 1):
                if grid[r][c] is None:
                    grid[r][c] = int(stream[k]) ^ ((r + c) % 2 == 0)
                    k += 1
        up = not up
    path = "".join("M%d %dh1v1h-1z" % (c + 4, r + 4)
                   for r in range(n) for c in range(n) if grid[r][c])
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 37 37" role="img" '
            'aria-label="QR code for joining"><path fill="#fff" d="M0 0h37v37H0z"/>'
            '<path fill="#000" d="%s"/></svg>' % path)


def lan_address():
    """This computer's address on the home network."""
    for port in ("en0", "en1") if sys.platform == "darwin" else ():
        try:
            found = subprocess.run(["ipconfig", "getifaddr", port], capture_output=True,
                                   text=True, timeout=5).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            break
        if re.fullmatch(r"[\d.]+", found):
            return found
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # sends nothing
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def refresh_join(address=None):
    """The QR code follows this computer's address: it changes when the computer joins a
    Wi-Fi after Songster was started (it was 127.0.0.1 then, which no phone can reach).
    True if it changed."""
    address = address or lan_address()
    offline = address.startswith("127.")
    url = "http://%s:%d/p?k=%s" % (address, PORT, KEY)
    if url == JOIN.get("url") and offline == JOIN.get("offline"):
        return False
    JOIN.update(url=url, qr=qr_svg(url), offline=offline)
    log("network", "phones join at %s" % ("nothing: not on a network" if offline else address))
    return True


def watch_network(every=5):
    """Every few seconds: has the computer joined or changed a network?"""
    while True:
        time.sleep(every)
        try:
            with LOCK:
                if refresh_join():
                    changed()
        except Exception as e:  # the game goes on; the address is tried again
            log("network check failed", repr(e))


def phone_key():
    try:
        with open(KEY_FILE, encoding="utf-8") as f:
            key = f.read().strip()
        if re.fullmatch(r"[a-z2-9]{6}", key):
            return key
    except OSError:
        pass
    key = "".join(RNG.choices("abcdefghjkmnpqrstuvwxyz23456789", k=6))
    with open(KEY_FILE, "w", encoding="utf-8") as f:
        f.write(key)
    return key



# ---------- the lobby: phones join before the game starts ----------
# A phone that scans the QR code before "Start game" chooses its name: one of the recent
# players, or someone new. The name appears in "Who's playing?" on the main screen, and when
# the game starts the phone is already tied to that player (see src/85_fair_play.py).

LANG = {"now": (read_json(LANG_FILE, {}) or {}).get("lang", "en")}  # the pages' language
LOBBY = {"phones": {}}  # phone id -> name, in the order they joined; only before a game
RECENT = 8              # how many recent players a phone is offered


def recent_players():
    """The players of the newest games, newest first, as the leaderboard names them;
    never a name hidden on the leaderboard."""
    found = []
    for game in reversed(RESULTS):
        for p in game.get("players", []):
            name = board_name(p["name"])
            if not hidden(name) and name.casefold() not in {f.casefold() for f in found}:
                found.append(name)
    return found[:RECENT]


def lobby_open():
    return GAME is None


def lobby_join(phone, name):
    if not lobby_open():
        raise Oops("The game has started: choose your name in the game.")
    if not phone:
        raise Oops("This phone couldn't be told apart from the others. Reload the page.")
    name = " ".join(str(name or "").split())[:18]
    if not name:
        raise Oops("Write your name first.")
    for other, taken in LOBBY["phones"].items():
        if other != phone and taken.casefold() == name.casefold():
            raise Oops("Another phone is %s already." % taken)
    LOBBY["phones"][phone] = name
    log("lobby", "a phone joined")


def lobby_leave(phone):
    LOBBY["phones"].pop(phone or "", None)


def lobby_remove(name):
    """The main screen takes a name away: its phone chooses again."""
    for phone in [p for p, n in LOBBY["phones"].items() if n.casefold() == str(name).casefold()]:
        del LOBBY["phones"][phone]


def lobby_to_game(game):
    """At "Start game": the phones that joined are tied to their players."""
    names = {t["name"].casefold(): t["name"] for t in game.d["teams"]}
    for phone, name in LOBBY["phones"].items():
        if name.casefold() in names:
            tied(game)[phone] = names[name.casefold()]
    LOBBY["phones"].clear()


def game_to_lobby(game):
    """When a game ends, its phones stay in as their players for the next one."""
    if game:
        for phone, name in tied(game).items():
            LOBBY["phones"][phone] = name


def lobby_for_phone(phone):
    taken = [n for p, n in LOBBY["phones"].items() if p != phone]
    return {"me": LOBBY["phones"].get(phone or ""), "taken": taken,
            "recent": [n for n in recent_players()
                       if n.casefold() not in {t.casefold() for t in taken}]}


def lobby_for_screen():
    return {"joined": list(LOBBY["phones"].values())}

# ---------- fair play: each phone plays for one player ----------
# Every phone has the same key from the QR code, so a request alone doesn't say who sent it.
# Each phone makes a random id once and sends it as X-Phone; "join" ties it to a player. In a
# game where each player has their own phone (settings "phones" = "own", the default), the
# server lets a phone do only what its own player may. The main screen may do everything.
# Developer mode (start with --dev) lets phones do everything, as before.

DEV = {"on": False}

# Who may do each game action from a phone. Every action of Game.ACTIONS and
# PointsGame.ACTIONS is here (a test checks it):
#   "turn"   only the player whose turn it is
#   "self"   only for oneself (the action's "team")
#   "any"    anybody: it gives nobody anything
#   "screen" only the main screen
PHONE_RULES = {
    "classic": {"place": "turn or self", "name": "turn or self", "lock": "turn", "skip": "turn",
                "buy": "turn", "swap": "turn", "unsteal": "self", "no_steal": "self",
                "bonus": "screen", "award": "screen", "freeze": "any", "unfreeze": "any", "reveal": "any",
                "next": "any", "go_on": "any", "bad": "any"},
    "points": {"place": "self", "name": "self", "lock": "self", "unlock": "self",
               "swap": "any", "freeze": "any", "unfreeze": "any", "reveal": "any",
               "next": "any", "bad": "any"},
}


def tied(game):
    return game.d.setdefault("phones_tied", {})  # phone id -> player name; in Game.SECRET


def phone_player(game, phone):
    """The index of the player this phone is tied to, or None."""
    name = tied(game).get(phone or "")
    names = [t["name"] for t in game.d["teams"]]
    return names.index(name) if name in names else None


def locked_phones(game):
    return not DEV["on"] and game.d["settings"].get("phones", "own") == "own"


def may_change_player(game):
    """A wrong tap can be put right until the first song of the game is over."""
    return game.d.get("round", 1) <= 1 and game.d["phase"] in ("guess", "steal")


def join(game, phone, r):
    """A phone says which player holds it."""
    if not locked_phones(game):
        return
    if not phone:
        raise Oops("This phone couldn't be told apart from the others. Reload the page.")
    names = [t["name"] for t in game.d["teams"]]
    name = str(r.get("team") or "")
    if name not in names:
        raise Oops("No such player.")
    ties = tied(game)
    mine = ties.get(phone)
    if mine == name:
        return
    if mine in names and not may_change_player(game):
        raise Oops("This phone plays as %s in this game." % mine)
    if name in ties.values():
        raise Oops("Another phone plays as %s already." % name)
    ties[phone] = name


def check_phone(game, phone, action, r):
    """Refuses what this phone's player may not do. Only for requests from phones."""
    rules = PHONE_RULES["points" if isinstance(game, PointsGame) else "classic"]
    rule = rules.get(action)
    if rule == "screen" and not DEV["on"]:
        raise Oops("That is done on the main screen.")
    if not locked_phones(game) or rule in (None, "any", "screen"):
        return
    me = phone_player(game, phone)
    if me is None:
        raise Oops("Choose your name on this phone first.")
    who = r.get("team")
    for part in rule.split(" or "):
        if part == "turn" and who is None and me == game.d["turn"]:
            return
        if part == "turn" and who is not None and int(who) == me == game.d["turn"]:
            return
        if part == "self" and who is not None and int(who) == me:
            return
    raise Oops("That is for %s's phone." % (
        game.d["teams"][game.d["turn"]]["name"]
        if "turn" in rule and who is None and game.d.get("turn") is not None
        else "another player"))


def free_player(game, name):
    """The main screen frees a player whose phone is lost (its browser forgot its id, or the
    battery ran out): another phone can then join as them."""
    ties = tied(game)
    if name not in ties.values():
        raise Oops("%s has no phone to free." % name)
    for phone in [p for p, n in ties.items() if n == name]:
        del ties[phone]
    log("phone freed", name)


def keep_ties(old, new):
    """A rematch or a new game with the same names keeps the phones as they were."""
    if old and new:
        names = {t["name"] for t in new.d["teams"]}
        tied(new).update({p: n for p, n in tied(old).items() if n in names})

# ---------- games saved for later ----------
# "End game" on the main screen offers "Save it for later": the game is put aside in
# data/saved_games/ and isn't counted on the leaderboard. The start page lists the saved games
# with Continue and Delete; the newest KEEP_SAVED stay. On Continue the phones choose their
# names again (a day later they may be other phones).

SAVED_DIR = os.path.join(DATA, "saved_games")
KEEP_SAVED = 10


def saved_path(name):
    name = os.path.basename(str(name or ""))
    if not re.fullmatch(r"[0-9-]+\.json", name):
        raise Oops("No such saved game.")
    return os.path.join(SAVED_DIR, name)


def save_for_later():
    """The game in progress goes aside; nothing is counted yet."""
    if not GAME or GAME.d["phase"] == "won":
        raise Oops("There is no game in progress to save.")
    os.makedirs(SAVED_DIR, exist_ok=True)
    name = time.strftime("%Y%m%d-%H%M%S") + ".json"
    d = copy.deepcopy(GAME.d)
    d["deadline"], d["paused"] = None, None
    write_json(os.path.join(SAVED_DIR, name), {"saved": int(time.time()), "game": d})
    log("saved for later", ", ".join(t["name"] for t in d["teams"]))
    for old in sorted(f for f in os.listdir(SAVED_DIR) if f.endswith(".json"))[:-KEEP_SAVED]:
        os.remove(os.path.join(SAVED_DIR, old))


def saved_games():
    """For the start page: the saved games, newest first."""
    found = []
    if os.path.isdir(SAVED_DIR):
        for name in sorted(os.listdir(SAVED_DIR), reverse=True):
            entry = read_json(os.path.join(SAVED_DIR, name), None) if name.endswith(".json") else None
            if not entry or "game" not in entry:
                continue
            d, s = entry["game"], entry["game"]["settings"]
            if s.get("game") == "points":
                how_far = "song %d of %d" % (d.get("number", 1), s["goal"])
            else:
                how_far = "%d of %d tiles" % (max((len(t["cards"]) for t in d["teams"]), default=0),
                                              s["goal"])
            found.append({"id": name, "players": [t["name"] for t in d["teams"]],
                          "how_far": how_far, "saved": entry.get("saved", 0)})
    return found


def continue_saved(name):
    """A saved game is the game again, where it was left."""
    global GAME
    if GAME and GAME.d["phase"] != "won":
        raise Oops("Finish or end the game first.")
    path = saved_path(name)
    entry = read_json(path, None)
    if not entry or "game" not in entry:
        raise Oops("No such saved game.")
    store_result()  # a finished game on the screen goes on the leaderboard first
    game = open_game(entry["game"])
    game.d["phones_tied"] = {}  # the phones choose their names again
    lobby_to_game(game)
    GAME = game
    os.remove(path)
    log("continued", ", ".join(t["name"] for t in game.d["teams"]))


def delete_saved(name):
    path = saved_path(name)
    if os.path.exists(path):
        forget_songs((read_json(path, None) or {}).get("game") or {})
        os.remove(path)
# ---------- the pages and the server ----------

PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Songster</title><link rel="icon" href="data:,">
<style>
:root{--bg:#221c2b;--panel:#2f2739;--line:#50445e;--ink:#f6f0e6;--soft:#bfb2c6;--key:#ffcf5c;--good:#8fdcae;--bad:#ff9d8a;
--year:"Avenir Next Condensed","Roboto Condensed","Arial Narrow",sans-serif;--text:"Avenir Next",Avenir,Roboto,"Segoe UI",system-ui,sans-serif}
*{box-sizing:border-box}
[hidden]{display:none!important}
.good{color:var(--good)}.near{color:var(--key)}.no{color:var(--bad)}
.tok{color:var(--key);font-size:15px;white-space:nowrap}.tok i{color:var(--line);font-style:normal;letter-spacing:2px}.tok u{text-decoration:none;letter-spacing:2px}.tok b{color:var(--ink);font-weight:600;margin-right:6px}
.clock{font:700 1em/1 var(--year);font-variant-numeric:tabular-nums}.clock.low{color:var(--bad)}
.fact{color:var(--ink);font-size:16px;line-height:1.4;max-width:64ch}.fact small{color:var(--soft);display:block;font-size:13px}.fact a{color:inherit}
.scores{border-collapse:collapse}.scores td,.scores th{padding:5px 14px 5px 0;text-align:left;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums}.scores th{color:var(--soft);font-weight:500;font-size:14px}.scores td.sum{font:700 22px/1 var(--year);text-align:right}.scores th.sum{text-align:right}.scores tr.me td{color:var(--key)}
#paused{position:fixed;inset:0;background:rgba(18,13,24,.95);display:grid;place-items:center;text-align:center;z-index:3;padding:20px}#paused h2{font:700 54px/1.1 var(--year);margin:0 0 8px}#paused p{color:var(--soft);margin:0 0 22px}#paused .row{justify-content:center}
#report{position:fixed;inset:0;background:rgba(18,13,24,.94);display:grid;place-items:center;padding:16px;z-index:4;overflow:auto}
#report form{width:min(560px,100%)}#report h2{margin:0 0 4px;font-size:24px}#report p{color:var(--soft);margin:0 0 14px}#report input{width:100%}#report .row{margin-top:12px}
#kinds{display:grid;gap:8px;margin-bottom:12px}#kinds button{text-align:left;width:100%}#kinds .on{border-color:var(--key);box-shadow:inset 0 0 0 1px var(--key)}
body{margin:0;min-height:100vh;background:var(--bg);color:var(--ink);font:18px/1.45 var(--text)}
button,select,input,textarea{font:inherit;color:inherit}
button{cursor:pointer;border:1px solid var(--line);background:var(--panel);border-radius:10px;padding:10px 18px}
button:hover:not(:disabled){border-color:var(--ink)}
button:disabled{opacity:.45;cursor:default}
button.key{background:var(--key);border-color:var(--key);color:#2a2008;font-weight:700}
button.quiet{background:none;border-color:transparent;color:var(--soft);padding:8px 10px}
:focus-visible{outline:3px solid var(--key);outline-offset:3px}
#oops{position:fixed;left:50%;bottom:26px;transform:translateX(-50%);max-width:90vw;background:var(--bad);color:#33100a;padding:12px 20px;border-radius:10px;font-weight:600;z-index:9}
/* setup */
#setup{max-width:860px;margin:0 auto;padding:44px 24px 70px}
h1{font:700 52px/1 var(--year);margin:0 0 10px}
h2{font-size:20px;margin:34px 0 10px}
.lead{color:var(--soft);margin:0 0 6px;max-width:60ch}.askBox{margin-top:20px;padding-top:14px;border-top:1px solid var(--line)}.askBox #askInfo{margin-left:12px;color:var(--soft)}
#libPanel .panel{width:min(1240px,100%)}#libQ{width:100%;font-size:19px;padding:12px 16px;margin:6px 0 4px;background:var(--panel);color:var(--ink);border:1px solid var(--line);border-radius:10px;-webkit-appearance:none;appearance:none}#libQ:focus{outline:2px solid var(--key);outline-offset:1px}
.libFilters{display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;margin:10px 0 0}.libFilters label{display:flex;gap:8px;align-items:center;color:var(--soft);font-size:14px}
.libFilters select{width:auto}.libLabel{color:var(--soft);font-size:14px}.libChips{display:flex;flex-wrap:wrap;gap:6px}
.libChips button{border-radius:999px;padding:4px 12px;font-size:14px;color:var(--soft)}.libChips button[aria-pressed=true]{border-color:var(--key);color:var(--key)}
#libFound{margin:14px 0 6px}.board.libTable td,.board.libTable th{text-align:left;padding:7px 12px 7px 0}.libTable th{cursor:pointer;white-space:nowrap}.libTable th:last-child{cursor:default}
.libTable td.y{font:700 20px/1 var(--year);width:64px}.libTable td.s{font-weight:600}.libTable td.g,.libTable td.w,.libTable td.h{color:var(--soft);font-size:14px;white-space:nowrap}
.libTable .who{background:none;border:0;padding:0;border-bottom:1px dotted var(--soft);border-radius:0;color:inherit;text-align:left}
.libTable .src{border:1px solid var(--line);border-radius:999px;padding:2px 9px;font-size:13px}.libTable .src.added{border-color:var(--good);color:var(--good)}
.libTable .src.out,.libTable .src.missing{border-color:var(--hot,#ff7a59);color:var(--hot,#ff7a59)}
.libTable tr.out td.y,.libTable tr.out td.s,.libTable tr.out td.a{opacity:.45}.board.libTable td.act{text-align:right;white-space:nowrap}.libTable td.act button{font-size:13px;padding:4px 10px}
.libFoot{margin-top:18px;padding-top:12px;border-top:1px solid var(--line)}.libTable th.on{color:var(--ink)}.libTable th[aria-sort=ascending]::after{content:" ▲"}.libTable th[aria-sort=descending]::after{content:" ▼"}.fewTurns{display:inline-flex;gap:8px;align-items:center;margin:0 0 8px;cursor:pointer}.fewTurns input{width:auto}#soundLine{margin:2px 0 6px}.setting{display:flex;align-items:center;gap:8px;flex-wrap:wrap;border:1px solid var(--line);border-radius:12px;padding:6px 8px 6px 14px;background:var(--panel)}
.setting b{font-weight:600}.setting button.quiet{padding:6px 8px}
.switch{position:relative;flex:none;width:80px;height:30px;padding:0;border-radius:999px;border:1px solid var(--line);background:#4a4055;transition:background .2s,border-color .2s}
.switch .knob{position:absolute;top:2px;left:27px;width:24px;height:24px;border-radius:50%;background:#fff;box-shadow:0 1px 3px #0006;transition:left .2s}
.switch[aria-checked=true]{background:#d9573f;border-color:#d9573f}.switch[aria-checked=true] .knob{left:51px}
.switch[aria-checked=false]{background:#3c9a66;border-color:#3c9a66}.switch[aria-checked=false] .knob{left:3px}
.switch .swText{position:absolute;top:50%;transform:translateY(-50%);font-size:12px;font-weight:700;color:#fff}
.switch[aria-checked=true] .swText{left:10px}.switch[aria-checked=false] .swText{right:10px}
.switch:disabled{cursor:default;opacity:.55}.switch.busy{opacity:1}.switch.busy .knob{animation:knob 0.9s ease-in-out infinite alternate}
@keyframes knob{to{transform:scale(.7)}}
.switch:focus-visible{outline:2px solid var(--key);outline-offset:2px}
.setting #historyText{color:var(--soft);font-size:14px;white-space:nowrap}.setting #historyText:empty{display:none}
#historyText.warn{color:var(--hot,#ff7a59)}.warn{color:var(--hot,#ff7a59)}#helpBox textarea{width:min(640px,100%);font:inherit;color:inherit;background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:10px 12px}#reportInfo,#updateInfo,#soundTestInfo{color:var(--soft)}.verNotes li.head{list-style:none;margin:8px 0 2px -18px;font-weight:700}#soundPick{width:auto;min-height:36px;padding:4px 8px;font-size:15px}#soundState{color:var(--soft)}#soundLine.warn #soundState{color:var(--key)}
#names{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:10px}
input[type=text],select,textarea{width:100%;background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:10px 12px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:16px}#settingsPanel .grid{grid-template-columns:repeat(auto-fit,minmax(290px,1fr))}
label{display:block}label>span{display:block;color:var(--soft);font-size:15px;margin-bottom:4px}
details{margin-top:22px;border-top:1px solid var(--line);padding-top:14px}
summary{cursor:pointer;color:var(--soft)}#fixNames select{width:auto;min-width:190px;flex:0 1 auto}#fixNames .lead{margin:8px 0 12px}#fixList{padding-left:20px}
.sliders{display:grid;grid-template-columns:repeat(auto-fit,minmax(330px,1fr));gap:6px 44px;margin-top:6px}.sliders h3{font-size:16px;margin:14px 0 8px;color:var(--soft);font-weight:500}#era{margin-bottom:6px}
.sl{display:grid;grid-template-columns:168px 1fr 44px;gap:12px;align-items:center;font-size:16px;min-height:30px}
.sl label{display:flex;gap:9px;align-items:center;cursor:pointer}.sl label>span{margin:0;color:inherit;font-size:16px}.sl input[type=checkbox]{width:18px;height:18px;accent-color:var(--key);flex:none}
.sl b{text-align:right;font-variant-numeric:tabular-nums;font-weight:500}.sl:has(input:disabled){color:var(--soft)}.sl input:disabled{opacity:.35}
input[type=range]{accent-color:var(--key);width:100%}
a{color:var(--key)}#mixInfo{max-width:none}
/* the start page: one screen; the rest in the menu and the panels */
#setup{max-width:1400px}
#setup .top{display:flex;align-items:center;gap:14px 20px;flex-wrap:wrap;margin-bottom:22px}#setup .top h1{margin:0 6px 0 0;line-height:1}
#setup .top #soundLine{margin:0;flex:0 1 auto;display:flex;flex-direction:column;gap:5px}
#soundLine>label,#soundApp{display:flex;align-items:center;gap:8px}#soundLine select{margin:0}
#soundState{font-size:14px;color:var(--soft);padding-left:1px}#soundState::before{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--good);margin-right:7px;vertical-align:1px}
#soundLine.warn #soundState{color:var(--hot,#ff7a59)}#soundLine.warn #soundState::before{background:var(--hot,#ff7a59)}
.flags{display:inline-flex;gap:6px;align-items:center}.flag{padding:3px;border-radius:6px;border:2px solid transparent;background:none;line-height:0;opacity:.55}
.flag svg{width:34px;height:20px;display:block;border-radius:2px}.flag.on{border-color:var(--key);opacity:1}.flag:hover{opacity:1}
#setup .top .flags{margin-left:auto}
#menuBtn{font-size:26px;padding:4px 14px;position:relative;color:var(--ink)}#menuDot{position:absolute;top:6px;right:8px;width:9px;height:9px;border-radius:50%;background:var(--key)}
.menu{position:absolute;right:max(24px,calc(50% - 680px));top:78px;background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:6px;min-width:300px;z-index:5;box-shadow:0 10px 40px rgba(0,0,0,.45)}
.menu button{display:block;width:100%;text-align:left;border:0;background:none;padding:10px 14px;border-radius:8px}.menu button:hover{background:#3a3146}
.menu small{color:var(--key);margin-left:8px}.menu hr{border:0;border-top:1px solid var(--line);margin:6px 0}
.menuCheck{display:flex;align-items:center;gap:10px;padding:10px 14px;border-radius:8px;cursor:pointer;color:var(--soft);font-size:15px}.menuCheck:hover{background:#3a3146}.menuCheck input{width:auto;margin:0;accent-color:var(--good)}.menu #build{margin:6px 14px 4px!important;font-size:13px!important}
.cols{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(300px,1fr);gap:44px;margin-top:10px}
@media (max-width:900px){.cols{grid-template-columns:1fr}}
.main3{grid-template-columns:repeat(3,1fr)!important;margin-top:18px}
.summary{display:flex;align-items:center;gap:12px;background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 16px;margin:16px 0}
.summary p{margin:0;flex:1;font-size:16px;color:var(--soft)}.summary p b{color:var(--ink);font-weight:600}
#begin{font-size:24px;padding:14px 40px;border-radius:14px}
.right h2:first-child{margin-top:0}.right .phones{flex-direction:column;text-align:center;gap:10px}.right .phones .qr{width:230px}.right .phones>div:last-child{flex:none}
#mixShort{font-size:15px;margin-top:14px}
.stackEnd{display:grid;gap:10px}.stackEnd button{text-align:left;padding:14px 18px}.stackEnd small{display:block;font-weight:400;font-size:15px;opacity:.8;margin-top:2px}
#savedBox h2{margin:18px 0 8px}.saved{display:flex;align-items:center;gap:10px;margin-bottom:8px}.saved span{flex:1;color:var(--soft);font-size:16px}.saved button{padding:6px 14px}
.chips{display:flex;flex-wrap:wrap;gap:8px;justify-content:center;margin-top:12px}.chip{border:1px solid var(--line);border-radius:999px;padding:3px 6px 3px 12px;font-size:15px;color:var(--soft);display:inline-flex;align-items:center;gap:2px}.chip:not(.on){padding-right:12px}.chip.on{border-color:var(--good);color:var(--good)}.chip button{padding:0 6px;font-size:14px;color:inherit}
#boardMini h2{margin:22px 0 8px}#boardMini table{width:100%;border-collapse:collapse;font-size:16px}#boardMini td{padding:5px 0;border-bottom:1px solid var(--line)}#boardMini td+td{text-align:right}
#boardMini button{margin-top:8px}
.shade{position:fixed;inset:0;background:rgba(18,13,24,.82);z-index:6;display:grid;place-items:center;padding:20px}
.panel{background:var(--bg);border:1px solid var(--line);border-radius:18px;width:min(1100px,100%);max-height:90vh;overflow:auto;padding:20px 26px}
.ptop{display:flex;align-items:center;gap:10px;margin-bottom:12px;position:sticky;top:-20px;background:var(--bg);padding:6px 0;z-index:1}.ptop h3{margin:0;font-size:24px;flex:1}
.tabs{display:flex;gap:6px;margin-bottom:16px;flex-wrap:wrap}.tabs button{border-radius:999px;padding:6px 16px;font-size:16px}.tabs .on{background:var(--key);color:#2a2008;border-color:var(--key);font-weight:700}
.pair{display:grid;grid-template-columns:140px 1fr 70px;gap:12px;align-items:center;font-size:15px;margin:7px 0}.pair b{font-weight:500;text-align:right;font-variant-numeric:tabular-nums}.bars{display:grid;gap:2px}.bars i{display:block;height:8px;border-radius:0 4px 4px 0;min-width:1px}.did{background:var(--key)}.aim{background:#8c7f9a}
.sound{background:var(--panel);border-radius:14px;padding:18px 20px}
.sound p{margin:0 0 12px}.sound p:last-child{margin:0}
.row{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
#begin{font-size:22px;padding:14px 34px;margin-top:30px}
#time{font-size:58px;height:58px;margin:0 0 8px}
.board{overflow-x:auto}.board table{border-collapse:collapse;width:100%}.board th,.board td{padding:7px 14px 7px 0;text-align:right;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums}.board th{color:var(--soft);font-weight:500;font-size:15px}.board th:first-child,.board td:first-child{text-align:left}
.board th button{all:unset;cursor:pointer;color:inherit}.board th button:hover,.board th[aria-sort] button{color:var(--ink)}.board th button:focus-visible{outline:2px solid var(--key);outline-offset:3px;border-radius:3px}
#statWho{width:auto;min-width:220px}.facts{display:flex;flex-wrap:wrap;gap:12px;margin:16px 0}.facts div{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:10px 16px;color:var(--soft);font-size:15px}.facts b{display:block;color:var(--ink);font-size:24px}#statBox .pair{grid-template-columns:140px 1fr 110px}#statBox h2{margin:20px 0 8px}
#stage .board{margin:0 auto 18px;max-width:640px}
/* table */
#table{min-height:100vh;display:flex;flex-direction:column;padding:18px 28px 24px}
#teams{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:10px}
.team{flex:1 1 170px;border:1px solid var(--line);border-radius:12px;padding:9px 14px;min-width:0;container-type:inline-size}
@container (max-width:200px){.team .tok u,.team .tok i{display:none}}
.team.on{background:var(--panel);border-color:var(--key)}
.team .n{display:flex;justify-content:space-between;gap:10px;font-weight:600}
.team .n span:first-child{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.team .n b{font:700 24px/1.1 var(--year);white-space:nowrap}.team .n small{color:var(--soft);font-size:15px}
#goOnAsk{font-size:21px;font-weight:600;margin:14px 0 0}#places{font-size:19px;margin:12px 0 0}
.yrs{color:var(--soft);font:500 16px/1.3 var(--year);font-variant-numeric:tabular-nums;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
@media (max-height:780px){.team{padding:6px 10px}#table h2,#table .big{margin-top:0}}
#stage{flex:1;display:grid;place-items:center;text-align:center;padding:8px 0;min-height:300px}
#turn{font-size:22px;color:var(--soft);margin:0}
#ask{font:700 46px/1.1 var(--year);margin:2px 0 10px}
#disc{width:112px;height:112px;border-radius:50%;padding:0;border:0;background:radial-gradient(circle,var(--bg) 0 7px,var(--key) 8px 34px,#120e18 35px 46px,#2b2435 47px 48px,#120e18 49px 55px,#2b2435 56px 57px,#120e18 58px);position:relative;display:block;margin:0 auto 16px}
#disc::after{content:"";position:absolute;inset:0;margin:auto;width:0;height:0;border:solid transparent;border-width:13px 0 13px 21px;border-left-color:#2a2008;left:5px}
#disc.wait{animation:beat 1.1s ease-in-out infinite}#disc.wait::after{display:none}
@keyframes beat{50%{opacity:.45}}
#join{position:fixed;inset:0;background:rgba(18,13,24,.93);display:grid;place-items:center;text-align:center;z-index:5}
.qr svg{display:block;width:100%;height:auto;border-radius:12px}
#join .qr{width:min(56vh,70vw);margin:0 auto 18px}#join p{font-size:24px;margin:0 0 6px}#join small{color:var(--soft);font-size:18px;overflow-wrap:anywhere}#join button{margin-top:18px}
.phones{display:flex;gap:22px;align-items:center;flex-wrap:wrap}.phones .qr{width:170px;flex:none}.phones>div:last-child{flex:1 1 280px}
#note{min-height:27px;color:var(--soft);margin:0 0 12px}#note.bad{color:var(--bad)}
#disc.go{animation:spin 1.8s linear infinite}#disc.go::after{border:solid #2a2008;border-width:0 6px;width:18px;height:22px;left:0}
@keyframes spin{to{transform:rotate(1turn)}}
@media(prefers-reduced-motion:reduce){#disc.go,#disc.wait{animation:none}}
.big{font:700 96px/1 var(--year);font-variant-numeric:tabular-nums;margin-bottom:.24em}
.name{font-size:32px;font-weight:650;line-height:1.2;max-width:24ch;margin:6px auto 0;overflow-wrap:anywhere}
.by{font-size:21px;color:var(--soft);margin:2px 0 14px}
.say{font-size:24px;font-weight:650;margin:0 0 16px}
#stage .row{justify-content:center}
#name{width:min(620px,100%);margin:0 auto 18px;text-align:center}#name p{color:var(--soft);margin:0 0 8px}#name .row{flex-wrap:nowrap}#name input{min-width:0}
.naming p{margin:0 0 4px;font-size:19px}.naming{margin-bottom:16px}
#lineName{color:var(--soft);margin:0 0 8px;text-align:center}
.news{color:var(--key);margin:8px 0;font-size:18px}.say+.news{margin-top:-8px}#stage .fact{margin:16px auto 0}
@media(min-width:1001px){#stage .fact{position:absolute;left:0;bottom:0;width:min(290px,24vw);text-align:left;margin:0;font-size:15px}}.scores{margin:0 auto 16px;font-size:18px}
#line.many{gap:4px}#line.many .card{min-width:58px;padding:8px 6px 10px}#line.many .card b{font-size:25px}#line.many .card span{font-size:12px}#line.many .card small{font-size:11px}#line.many .gap{flex:0 1 26px;min-width:14px}#line.many .gap.me,#line.many .gap.st{flex:0 0 66px}
#stage{position:relative}#missed{position:absolute;right:0;bottom:0;width:min(290px,24vw);text-align:left;color:var(--soft);opacity:.9;font-size:17px;line-height:1.4}
@media(max-width:1000px){#missed{position:static;width:auto;margin-top:16px}}
#missed b{display:block;font-weight:600;margin-bottom:3px}#missed div{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}#missed i{font:600 16px/1.3 var(--year);margin-right:7px}
#line{display:flex;align-items:stretch;justify-content:safe center;gap:6px;overflow-x:auto;padding:4px 4px 12px}
.card{flex:0 1 132px;min-width:92px;border-radius:10px;padding:10px 10px 12px;color:#1f1826;background:var(--c);min-height:136px;display:flex;flex-direction:column}
.card b{font:700 36px/1 var(--year);font-variant-numeric:tabular-nums;margin-bottom:auto}
.card span{font-size:14px;line-height:1.25;font-weight:650;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.card small{font-size:13px;line-height:1.3;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.card.new{box-shadow:0 0 0 4px var(--ink)}
@keyframes flipIn{from{transform:perspective(800px) rotateX(-90deg);opacity:.15}to{transform:none;opacity:1}}
@keyframes riseIn{from{transform:translateY(10px);opacity:0}to{transform:none;opacity:1}}
@keyframes arrive{0%{transform:perspective(600px) translateY(-70px) rotateY(90deg) scale(1.12);opacity:0}60%{transform:perspective(600px) translateY(6px) rotateY(0) scale(1.03);opacity:1}100%{transform:none}}
@keyframes miss{0%,100%{transform:none}20%{transform:translateX(-7px)}40%{transform:translateX(6px)}60%{transform:translateX(-4px)}80%{transform:translateX(2px)}}
@keyframes bump{0%,100%{transform:none}45%{transform:scale(1.3)}}
.big.flip{animation:flipIn .6s cubic-bezier(.2,.7,.3,1) both;transform-origin:50% 60%}
.rise{animation:riseIn .4s .3s ease-out both}
.card.arrive{animation:arrive .75s .4s cubic-bezier(.2,.8,.3,1) both}
.gap.miss{animation:miss .45s .45s both}
.bump{display:inline-block;animation:bump .5s .95s ease-out both}
@media (prefers-reduced-motion:reduce){.big.flip,.rise,.card.arrive,.gap.miss,.bump{animation:none!important}}
.gap{flex:0 0 44px;min-height:136px;padding:0;border:2px dashed var(--line);background:none;color:var(--soft);font-size:24px;display:grid;place-items:center;align-content:center;gap:4px}
.gap.me{flex-basis:104px;border:2px solid var(--key);background:var(--key);color:#2a2008}
.gap.st{flex-basis:92px;border:2px solid var(--ink);color:var(--ink)}
.gap em{font:600 14px/1.15 var(--text);overflow-wrap:anywhere;padding:0 4px}
.gap.right{border-color:var(--good);background:var(--good);color:#0e2a19}
#steal{min-height:46px;margin-top:4px;justify-content:center}
#steal .on{border-color:var(--key);box-shadow:inset 0 0 0 1px var(--key)}
#foot{display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-top:10px}
/* a laptop's window: everything still fits without scrolling */
@media(max-height:900px) and (min-width:701px){#table{padding-top:12px;padding-bottom:8px}#turn{font-size:19px}#ask{font-size:36px}#disc{width:80px;height:80px;margin-bottom:6px;background:radial-gradient(circle,var(--bg) 0 5px,var(--key) 6px 25px,#120e18 26px 33px,#2b2435 34px 35px,#120e18 36px)}
#stage>div:first-child{position:relative}#time:has(+#disc){position:absolute;right:calc(50% + 62px);top:92px;margin:0}#note{margin-bottom:6px}#name{margin-bottom:8px}#name p{margin-bottom:4px}#lineName{margin-bottom:4px}
.big{font-size:80px}#wonBoard{max-height:220px;overflow:auto}.card,.gap{min-height:118px}#steal{min-height:0}#foot{margin-top:2px}}
@media(max-width:700px){#table{padding:12px}#ask{font-size:34px}.big{font-size:72px}.name{font-size:25px}h1{font-size:42px}.sliders{grid-template-columns:1fr}#line{justify-content:flex-start}}
</style></head><body>
<p id="devMode" hidden style="margin:0;padding:6px 12px;background:var(--hot,#c33);color:#fff;font-weight:700">Developer mode: phones may do everything, also for other players.</p>
<main id="setup" hidden>
<header class="top"><h1>Songster</h1><p id="soundLine" role="status"><b id="soundApp"></b><label id="soundPickBox" hidden><b>Sound: </b><select id="soundPick" aria-label="Where the sound comes from"></select></label><span id="soundState"></span></p><div id="historyLine" class="setting" hidden><b id="historyLabel">Listening history</b><button class="switch" id="historySwitch" role="switch" aria-checked="mixed" aria-labelledby="historyLabel"><span class="knob"></span><span class="swText"></span></button><span id="historyText"></span><button class="quiet" id="historyCheck">Check</button></div><span class="flags" translate="no"><button class="flag" data-lang="en" aria-label="English" title="English"><svg viewBox="0 0 60 30" aria-hidden="true"><path d="M0 0v30h60V0z" fill="#012169"/><path d="M0 0l60 30M60 0L0 30" stroke="#fff" stroke-width="6"/><path d="M0 0l60 30M60 0L0 30" stroke="#C8102E" stroke-width="2"/><path d="M30 0v30M0 15h60" stroke="#fff" stroke-width="10"/><path d="M30 0v30M0 15h60" stroke="#C8102E" stroke-width="6"/></svg></button><button class="flag" data-lang="fi" aria-label="Suomi" title="Suomi"><svg viewBox="0 0 18 11" aria-hidden="true"><path d="M0 0h18v11H0z" fill="#fff"/><path d="M5 0h3v11H5zM0 4h18v3H0z" fill="#003580"/></svg></button></span><button class="quiet" id="menuBtn" aria-label="Menu" aria-expanded="false">☰<span id="menuDot" hidden></span></button></header>
<nav class="menu" id="menu" hidden><button data-open="boardPanel">Leaderboard and games</button><button data-open="statsPanel">Statistics</button><button data-open="addPanel">Add an artist</button><button data-open="libPanel">Songs and library</button><hr><button data-open="helpPanel" id="menuHelp">Help and updates<small id="menuNew" hidden></small></button><button data-open="soundTestPanel">Test the sound</button><button data-open="reportPanel">Report a problem</button><hr><label class="menuCheck" id="listenCloseBox" hidden title="When Songster is closed here, or updates: Apple Music's listening history is turned back on first, if it's off. Closing the Terminal window can't do it."><input type="checkbox" id="listenClose"> Turn listening history back on when closing</label><div id="closeBox"><button id="closeSongster">Close Songster</button><span id="closeInfo" role="status"></span></div><p id="build" style="color:var(--soft);font-size:14px;margin-top:12px"></p></nav>
<div class="cols"><section class="left">
<h2>Who's playing?</h2><div id="names"></div>
<div class="row" id="soloHint" hidden style="margin-top:10px"><span>Playing alone?</span><button type="button" id="soloRun">Score run: 10 songs</button><button type="button" id="soloTrial">Time trial: 7 tiles</button></div>
<div class="grid main3"><label><span>Game</span><select id="goal"><optgroup label="Lightning"><option value="lightning,3">Lightning: 3 tiles</option><option value="lightning,5">Lightning: 5 tiles</option></optgroup><optgroup label="Classic"><option value="classic,7">Classic: 7 tiles</option><option value="classic,10" selected>Classic: 10 tiles</option><option value="classic,15">Classic: 15 tiles</option></optgroup><optgroup label="Pistemoodi: everyone guesses every song"><option value="points,10">Points: 10 songs</option><option value="points,15">Points: 15 songs</option><option value="points,20">Points: 20 songs</option></optgroup><optgroup label="Playing alone"><option value="solo,10">Score run: 10 songs</option><option value="solo,15">Score run: 15 songs</option><option value="solo,20">Score run: 20 songs</option><option value="trial,5">Time trial: 5 tiles</option><option value="trial,7">Time trial: 7 tiles</option><option value="trial,10">Time trial: 10 tiles</option></optgroup></select></label><label><span>Music</span><select id="mode"><option value="">Full ensemble</option><option value="party">Party mix</option><option value="all">A bit of everything</option><option value="metal,4">Metalhead</option><option value="progressive,6">Prog head</option><option value="classical,4">Classicist</option><option value="jazz,4">Jazz club</option><option value="rock,2.5">Rocker</option><option value="indie,6">Indie kid</option><option value="punk,6">Punk</option><option value="pop,2.5">Pop fan</option><option value="hip-hop,4">Hip-hop head</option><option value="reggae/reggaeton,6">Reggae and reggaeton</option><option value="anime/J-pop,6">Anime and J-pop</option><option value="own">Own mix (below)</option><optgroup label="Games of their own"><option value="film">Film music: name the film and the composer</option><option value="kids">Lastenlaulut: children's songs</option></optgroup></select></label><label><span>Region</span><select id="region"><option value="30">Finnish (30%)</option><option value="5">General (5% Finnish)</option><option value="60">Very Finnish (60%)</option><option value="0">No Finnish songs</option></select></label></div>
<p id="modeInfo" class="lead" style="margin-top:16px" hidden></p>
<div id="savedBox" hidden><h2>Saved games</h2><div id="savedList"></div></div>
<div class="summary"><p id="summary"></p><div class="row"><button id="changeSettings">Change</button><button class="quiet" id="defaults" title="The classic rules, the full music mix and every other setting as it was when Songster was new">Defaults</button></div></div>
<p class="lead" id="appInfo" role="status" hidden></p>
<button class="key" id="begin">Start game</button>
<p class="lead" id="mixShort"></p>
</section><aside class="right">
<h2>Join with a phone</h2><div class="sound phones"><div class="qr" id="qr1"></div><p id="offline1" class="warn" hidden><b>This computer isn't on a network, so phones can't join.</b> Connect it to the same Wi-Fi as the phones: the QR code changes by itself.</p><div><p>Scan with the phone's camera. The phone must be on <b>the same Wi-Fi</b> as this computer. Or play on this screen only.</p><p id="link" style="color:var(--soft);overflow-wrap:anywhere;font-size:15px"></p></div></div><div id="joinedChips" class="chips" aria-live="polite"></div>
<div id="boardMini"></div>
</aside></div>
<div class="shade" id="settingsPanel" hidden><div class="panel" role="dialog" aria-label="Game settings"><div class="ptop"><h3>Game settings</h3><button class="key" data-close>Done</button></div><div class="tabs" role="tablist"><button data-tab="0" class="on">Rules</button><button data-tab="1">Music mix</button><button data-tab="2">Phones and screens</button></div><div class="tab"><div class="grid"><label><span>First player</span><select id="order"><option value="start">Drawn, then as listed</option><option value="random">Whole order drawn</option><option value="listed">As listed</option></select></label><label><span>End of the game</span><select id="equal"><option value="1">Everyone gets equal turns</option><option value="">First to the goal wins (classic rules)</option></select></label><label><span>Time per turn</span><select id="turnTime"><option value="15">15 seconds</option><option value="30">30 seconds</option><option value="45">45 seconds</option><option value="60">1 minute</option><option value="90" selected>1.5 minutes</option><option value="120">2 minutes</option><option value="180">3 minutes</option><option value="0">The whole song</option></select></label><label><span>Time to steal</span><select id="stealTime"><option value="10">10 seconds</option><option value="15" selected>15 seconds</option><option value="20">20 seconds</option><option value="30">30 seconds</option><option value="0">No limit</option></select></label><label><span>Cards at the start</span><select id="cards"><option value="1">1 (classic rules)</option><option value="0">None</option></select></label><label><span>Tokens at the start</span><select id="tokens"><option value="2">2 (classic rules)</option><option value="1">1</option><option value="0">None</option></select></label><label><span>A token is earned for</span><select id="earn"><option value="names">Artist and song (classic rules)</option><option value="all">Place, artist and song</option></select></label><label><span>Only the artist or the song right</span><select id="partial"><option value="">Nothing (classic rules)</option><option value="half">Half a token</option></select></label><label><span>Naming the song</span><select id="naming"><option value="lenient">Typed, lenient</option><option value="strict">Typed, strict</option><option value="aloud">Said aloud</option></select></label><label><span>On others' turns</span><select id="everyone"><option value="">Only stealing</option><option value="1">Pätemismode: others name it too</option></select></label></div><details id="rules" style="margin-top:16px"><summary id="rulesNow"></summary>
<p class="lead" style="margin-top:10px"><b>The classic rules:</b> everyone starts with 1 card and 2 tokens. Place each song on your timeline by its year: in the right place, you keep the card. Name the artist and the song, and you get a token, even if the place was wrong. A token skips a song, or steals a card that somebody else put in the wrong place. 3 tokens buy a card. The first to have 10 cards wins.</p>
<button id="useClassic">Use the classic rules</button></details></div><div class="tab" hidden><div class="grid"><label><span>Songs</span><select id="level"><option value="easy">Big hits</option><option value="normal" selected>Mixed</option><option value="hard">Deep cuts too</option></select></label><label><span>Years</span><select id="rising"><option value="">Any order</option><option value="grow">Harder towards the end</option></select></label></div><div id="fine">
<p class="lead" id="mixInfo" role="status"></p>
<div class="sliders"><div><h3>Genres</h3><div id="gs"></div><label style="margin-top:14px"><span>Punk, hip-hop, electronic and reggae</span><select id="known"><option value="1">Well-known artists</option><option value="">All artists</option></select></label></div>
<div><h3>Eras</h3><select id="era" aria-label="Eras"><option value="all">Everything</option><option value="oldies">Oldies: before the 1970s</option><option value="60s70s">60s and 70s</option><option value="80s">80s lover (80-luvun fani)</option><option value="90s">90s kid (90-luvun lapsi)</option><option value="2000s">2000s</option><option value="new">New music</option><option value="own">Own mix</option></select><div id="es"></div></div></div></div>
</div><div class="tab" hidden><div class="grid"><label><span>Phones</span><select id="phones"><option value="own">Each player has their own</option><option value="passed">One is passed around</option></select></label><label><span>Screens</span><select id="screens"><option value="1" selected>This computer only</option><option value="2">A TV and this computer</option></select></label><label><span>Play with</span><select id="sound"><option value="1">Sound</option><option value="">Titles shown, no sound</option></select></label><label><span>Start songs from</span><select id="start"><option value="beginning">The beginning</option><option value="middle">The middle</option></select></label><label><span>Songs played before</span><select id="history"><option value="never">Avoid all of them</option><option value="players">Avoid if a player has heard it</option><option value="all">Include all (new group)</option></select></label></div></div></div></div>
<div class="shade" id="statsPanel" hidden><div class="panel" role="dialog" aria-label="Statistics"><div class="ptop"><h3>Statistics</h3><button class="key" data-close>Done</button></div><p class="lead" id="statNone" hidden>Nothing yet: play a game, and each player's decades, genres and streaks come here.</p><select id="statWho" translate="no" aria-label="Player"></select><div id="statBox"></div></div></div>
<div class="shade" id="boardPanel" hidden><div class="panel" role="dialog" aria-label="Leaderboard and games"><div class="ptop"><h3>Leaderboard and games</h3><button class="key" data-close>Done</button></div><section id="boardBox" hidden><p class="lead">Press a heading to sort by it.</p><label class="fewTurns"><input type="checkbox" id="fewTurns"> Hide players with fewer than 10 turns</label><p class="lead" id="fewHidden" hidden></p><div class="board" id="board"></div>
<div id="soloBox" hidden><h2>Solo bests</h2><p class="lead">Each player's best score run (points) and time trial (time), and how many they have played.</p><div class="board" id="soloBoard"></div></div>
<details id="fixNames"><summary>Fix names: merge a typo or an alias, hide test players</summary>
<p class="lead">The games stay saved as they were played, so every change can be undone.</p>
<div class="row"><select id="fixFrom" translate="no" aria-label="Name to merge"></select><span>is the same player as</span><select id="fixInto" translate="no" aria-label="Name to keep"></select><button id="fixMerge">Merge</button></div>
<div class="row" style="margin-top:10px"><select id="fixRename" translate="no" aria-label="Name to change"></select><span>is now called</span><input type="text" id="fixTo" maxlength="40" placeholder="New name" aria-label="New name" style="width:190px"><button id="fixRenameBtn">Rename</button></div>
<div class="row" style="margin-top:10px"><select id="fixHide" translate="no" aria-label="Name to hide"></select><button id="fixHideBtn">Hide from the leaderboard</button></div>
<ul id="fixList"></ul></details>
<h2>Games</h2><div class="board" id="games"></div><button class="quiet" id="allGames" hidden>Show all games</button>
<div id="mixBox" hidden><h2>Chosen and played</h2><p class="lead" id="playedInfo"></p><div class="sliders" id="played"></div></div>
<p class="lead" style="margin-top:20px">For Excel: <a href="/games.csv" download>games.csv</a> and <a href="/songs_played.csv" download>songs_played.csv</a>. The same files are in the game's folder.<span id="waitInfo"></span></p></section>
</div></div>
<div class="shade" id="addPanel" hidden><div class="panel" role="dialog" aria-label="Add an artist"><div class="ptop"><h3>Add an artist</h3><button class="key" data-close>Done</button></div><form class="sound" id="addForm" autocomplete="off"><p>Looks the artist up in MusicBrainz, a free music database, and adds up to 12 of their best-known songs with their years to the songs on this computer. Name a song to add only that one.</p><p class="lead">The songs then come up in games like the others, and play from the music app. Only the artist's name is sent, to MusicBrainz; the songs stay on this computer, also through updates.</p><div class="grid"><input type="text" id="addArtist" maxlength="80" placeholder="Artist" aria-label="Artist to add"><input type="text" id="addTitle" maxlength="80" placeholder="Song (optional)" aria-label="Song to add"><select id="addGenre" aria-label="Genre"></select><button id="addGo">Add</button></div><p id="addInfo" role="status" style="margin-top:12px" hidden></p>
<div class="askBox"><p class="lead">Songs added here are only on this computer, and their years aren't checked. To get songs into everyone's Songster, ask for them: they come with a new version.</p>
<button type="button" id="askSongs">Ask for these songs</button><span id="askInfo" role="status"></span></div></form>
</div></div>
<div class="shade" id="libPanel" hidden><div class="panel" role="dialog" aria-label="Songs and library"><div class="ptop"><h3>Songs and library</h3><button class="key" data-close>Done</button></div>
<p class="lead" id="libCounts"></p>
<input type="search" id="libQ" autocomplete="off" placeholder="Search artists and songs: Queen, Bohemian, 1985…" aria-label="Search artists and songs">
<div class="libFilters"><span class="libLabel">Era</span><span class="libChips" id="libEras"></span></div>
<div class="libFilters"><label>Genre <select id="libGenre"><option value="">All genres</option></select></label><label>Region <select id="libRegion"><option value="">Finnish and international</option><option value="FI">Finnish only</option><option value="INT">International only</option></select></label><label>From <select id="libFrom"><option value="">Everywhere</option><option value="list">The big list</option><option value="built">Built in</option><option value="added">Added by you</option><option value="out">Left out</option></select></label><button class="quiet" id="libClear">Clear</button></div>
<p id="libFound" class="lead"></p>
<div class="board libTable"><table><thead><tr><th data-k="1">Year</th><th data-k="2">Song</th><th data-k="3">Artist</th><th data-k="4">Genre</th><th data-k="6">From</th><th data-k="7">Last heard</th><th></th></tr></thead><tbody id="libRows"></tbody></table></div>
<div class="row" id="libMoreRow"><button id="libMore">Show 50 more</button></div>
<div class="sound libFoot"><p id="soundInfo" role="status"></p>
<div class="row" id="libRow"><button id="rescan">Check my library again</button><button id="copy">Copy 200 songs to add</button></div>
<p id="copyInfo" hidden style="margin-top:12px"></p><textarea id="listBox" rows="5" hidden aria-label="Songs to add"></textarea></div>
</div></div>
<div class="shade" id="helpPanel" hidden><div class="panel" role="dialog" aria-label="Help and updates"><div class="ptop"><h3>Help and updates</h3><button class="key" data-close>Done</button></div><section id="helpBox"><div class="row" id="updateResult" hidden><b id="updateResultText"></b><button id="updateReport">Make a report</button><button id="updateResultOk">OK</button></div>
<p class="row"><span id="updateInfo" role="status"></span><button id="checkUpdates">Check for updates</button><button id="seeNews" class="key" hidden>See what's new</button></p>
<div id="newsBox" hidden><h3 id="newsTitle"></h3>
<div class="row"><button id="updateNow" class="key">Update now</button><button id="notNow">Not now</button></div><p id="updateSays" role="status"></p><ul class="verNotes" id="newsList"></ul></div>
<p class="row" id="backBox" hidden><span>Trouble with this version?</span><select id="backTo" aria-label="Earlier version"></select><button id="goBack">Go back to it</button><span id="backSays" role="status"></span></p>
<div id="resultNews" hidden><h3>What the update brought</h3><ul class="verNotes" id="resultNewsList"></ul></div>
</section></div></div>
<div class="shade" id="soundTestPanel" hidden><div class="panel" role="dialog" aria-label="Test the sound"><div class="ptop"><h3>Test the sound</h3><button class="key" data-close>Done</button></div>
<p class="lead">Plays 4 songs in the music app, a few seconds each: about a minute. Don't touch the mouse or keyboard meanwhile.</p>
<div class="row"><button id="soundTest">Test the sound</button><span id="soundTestInfo" role="status"></span></div>
<ul id="soundList"></ul>
</div></div>
<div class="shade" id="reportPanel" hidden><div class="panel" role="dialog" aria-label="Report a problem"><div class="ptop"><h3>Report a problem</h3><button class="key" data-close>Done</button></div>
<p class="lead">Write what you did and what happened, then make a report: a file to send to whoever helps you with Songster. Players' names are left out of it. Songster stays open, and sends nothing by itself.</p>
<textarea id="said" rows="3" maxlength="4000" placeholder="What went wrong?" aria-label="What went wrong?"></textarea>
<div class="row" style="margin-top:10px"><button id="makeReport">Make a report</button><span id="reportInfo" role="status"></span></div>
<div class="row" id="reportDone" hidden style="margin-top:10px"><button id="emailReport" class="key">Write an email</button><button id="showReport">Show the file</button></div>
</div></div>
</main>
<main id="table" hidden>
<div id="teams"></div>
<div id="stage"></div><div id="missed" hidden></div>
<form id="name" autocomplete="off" hidden><p id="nameWhy"></p><div class="row"><input id="nA" type="text" maxlength="80" placeholder="Artist" aria-label="Artist" autocomplete="off" autocorrect="off" autocapitalize="words" spellcheck="false" enterkeyhint="next"><input id="nT" type="text" maxlength="80" placeholder="Song" aria-label="Song" autocomplete="off" autocorrect="off" autocapitalize="sentences" spellcheck="false" enterkeyhint="done"></div><button hidden></button></form>
<p id="lineName"></p><div id="line"></div><div id="steal" class="row"></div>
<div class="shade" id="endPanel" hidden><div class="panel" role="dialog" aria-label="End the game" style="width:min(560px,100%)">
<div class="ptop"><h3>End the game?</h3></div>
<div class="stackEnd">
<button class="key" id="endCount">End and count it<small>On the leaderboard as unfinished, with the tiles so far</small></button>
<button id="endSave">Save it for later<small>Put aside, not counted yet: continue it from the start page</small></button>
<button id="endDiscard">Throw it away<small>Not counted and not saved: for a test, or a game that never got going</small></button>
<button class="quiet" data-close>Keep playing</button></div></div></div>
<div id="foot"><div class="row" id="fl"></div><div class="row"><span class="flags" translate="no"><button class="flag" data-lang="en" aria-label="English" title="English"><svg viewBox="0 0 60 30" aria-hidden="true"><path d="M0 0v30h60V0z" fill="#012169"/><path d="M0 0l60 30M60 0L0 30" stroke="#fff" stroke-width="6"/><path d="M0 0l60 30M60 0L0 30" stroke="#C8102E" stroke-width="2"/><path d="M30 0v30M0 15h60" stroke="#fff" stroke-width="10"/><path d="M30 0v30M0 15h60" stroke="#C8102E" stroke-width="6"/></svg></button><button class="flag" data-lang="fi" aria-label="Suomi" title="Suomi"><svg viewBox="0 0 18 11" aria-hidden="true"><path d="M0 0h18v11H0z" fill="#fff"/><path d="M5 0h3v11H5zM0 4h18v3H0z" fill="#003580"/></svg></button></span><span id="build2" style="color:var(--soft);font-size:13px"></span><button class="quiet" id="quit">End game</button></div></div>
</main>
<div id="paused" hidden><div><h2>Paused</h2><p id="pInfo"></p><div class="row"><button class="key" id="goOn">Continue</button><button id="stop">End game</button></div></div></div>
<div id="report" hidden><form><h2>Report a song</h2><p id="repSong"></p><div id="kinds" role="radiogroup" aria-label="What's wrong?"></div><input id="repText" type="text" maxlength="300" autocomplete="off" aria-label="Details"><div class="row"><button type="submit" class="key" id="repSend">Save report</button><button type="button" id="repReplay">Save and play another song instead</button><button type="button" class="quiet" id="repClose">Cancel</button></div></form></div>
<div id="oops" role="alert" hidden></div>
<div id="join" hidden><div><div class="qr" id="qr2"></div><p>Scan to join with a phone</p><div id="phoneList"></div><p id="offline2" class="warn" hidden>This computer isn't on a network: connect it to the phones' Wi-Fi, and the code changes by itself.</p><small id="link2"></small><br><button id="closeJoin">Close</button></div></div>

<script>
let S, G, N = {state: "idle"}, rev = -1, lost = false, stealer = null, busy = false, phones = false, oopsTimer;
const SPEAKER = () => isPoints() ? 0 : null, BY = () => "TV page";
/* ---- used by both pages ---- */
const $ = id => document.getElementById(id);
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}
const withId = (e, id) => Object.assign(e, {id});
function btn(text, press, cls) { const b = el("button", cls, text); b.onclick = press; return b }
const noTranslate = e => { e.setAttribute("translate", "no"); return e };  // a name: never translated
const ord = n => n + (["st", "nd", "rd"][n - 1] || "th");
const own = n => n + (n.endsWith("s") ? "'" : "'s");
const listed = names => names.length < 2 ? names.join("") : names.slice(0, -1).join(", ") + " and " + names[names.length - 1];

/* what the game looks like now */
const isPoints = () => G.settings.game === "points";
const open_ = () => G.phase === "guess" || G.phase === "steal";
const asked = () => G.settings.film ? ["Composer", "Film"] : ["Artist", "Song"];
const nextPlace = () => ord(G.places.length + 1);
const minutes = s => Math.floor(s / 60) + ":" + String(Math.floor(s % 60)).padStart(2, "0");
function trialTime() {  // a time trial's clock so far, with what the wrong places cost
  const t = G.trial || {total: 0, wrong: 0, cost: 20};
  return "Time " + minutes(t.total) + (t.wrong ? " (" + t.wrong + " wrong, +" + t.wrong * t.cost + " s)" : "");
}
function trialDone() {
  const t = G.trial, b = G.best, n = G.settings.goal;
  const said = n + " tiles in " + minutes(t.total) + (t.wrong ? ", with " + t.wrong + " wrong " + (t.wrong === 1 ? "place" : "places") + " (+" + t.wrong * t.cost + " s). " : ". ");
  if (!b) return said + "Your first time trial of " + n + " tiles.";
  if (t.total < b.seconds) return said + "New best! The old one was " + minutes(b.seconds) + ".";
  if (t.total === b.seconds) return said + "That equals your best.";
  return said + "Your best for " + n + " tiles is " + minutes(b.seconds) + " (" + b.date + ").";
}
function ends() {  // who got a place with this song?
  if (G.settings.trial) return G.phase === "won" ? trialDone() : "";
  const now = G.finished || (G.phase === "won" ? G.places.slice(0, 1) : []);
  return now.map(i => { const n = G.places.indexOf(i);
    return G.teams[i].name + (n ? " finishes " + ord(n + 1) + "!" : " wins the game!") }).join(" ");
}
const order = () => G.places.map((i, n) => ord(n + 1) + " " + G.teams[i].name).join("  ·  ");
const earns = () => G.settings.sound && !G.result.bought && (G.result.right || G.settings.earn === "names");
const bonusText = () => G.settings.naming === "aloud" ? (G.bonus === true ? "✓ " : "") + "Named title and artist: +1 token"
  : G.bonus === true ? "✓ +1 token (tap to undo)" : "Count it as right: +1 token";
const halfText = () => G.settings.naming === "aloud" ? (G.bonus === "half" ? "✓ " : "") + "Named one of them: +½ token"
  : G.bonus === "half" ? "✓ +½ token (tap to undo)" : "Count one as right: +½ token";
const bonuses = () => !earns() ? [] : [[bonusText(), {}, G.bonus === true],  // text, what to send, chosen?
  ...(G.settings.partial ? [[halfText(), {half: true}, G.bonus === "half"]] : [])];
function verdict(good) {
  const w = G.result.winner, T = G.teams[G.turn];
  return ends() || (G.result.bought ? T.name + " bought this tile." : G.result.right ? good
    : w != null ? "Stolen by " + G.teams[w].name + "!" : G.settings.trial ? "Not there: +" + G.trial.cost + " seconds." : "Not there. The card is gone.");
}
function roundNews() {  // the last round, and extra songs when several are level
  if (!G.settings.equal || isPoints()) return "";
  const out = (G.no_turn || []).filter(i => !G.places.includes(i)).map(i => G.teams[i].name);
  const skipped = out.length && !open_() ? "No turn for " + listed(out) + ": " + G.settings.goal + " tiles are out of reach." : "";
  if (G.phase === "won") return skipped;
  return [skipped, roundState()].filter(Boolean).join(" ");
}
function roundState() {
  if (G.tied && G.tied.length) {
    const names = listed(G.tied.map(i => G.teams[i].name));
    return open_() ? "Extra song: " + names + " were level." : names + " are level: they play extra songs until one leads.";
  }
  const full = G.teams.filter((t, i) => !G.places.includes(i) && t.cards.length >= G.settings.goal);
  if (!full.length || !open_() && !G.lap.length) return "";
  return listed(full.map(t => t.name)) + (full.length > 1 ? " have " : " has ") + G.settings.goal + " tiles. Those who can still reach it finish the round.";
}
/* a token earned on this turn is paid when the next song starts: shown at once as (+1) */
function pending(t) {
  if (!G || !G.bonus || !["revealed", "won"].includes(G.phase) || G.turn == null || G.teams[G.turn] !== t) return "";
  return G.bonus === "half" ? " (+½)" : t.tokens < 5 ? " (+1)" : "";
}
function tokens(t) {
  const k = el("span", "tok"), n = (t.half ? (t.tokens || "") + "½" : t.tokens) + pending(t);
  k.append(el("b", "", "Tokens: " + n), el("u", "", "●".repeat(t.tokens)),
    el("i", "", "●".repeat(Math.max(0, 5 - t.tokens))));
  k.setAttribute("aria-label", n + " tokens");
  return k;
}
const COL = ["#c9b8a4", "#d3b98a", "#e9a779", "#f0a0a0", "#c7d27c", "#e58fc0", "#9cc7ee", "#94d6b8", "#b9b3f0", "#e4e0ea"];
const col = y => COL[y < 1920 ? 0 : y < 1950 ? 1 : Math.min(9, Math.floor((y - 1950) / 10) + 2)];

/* after the answer */
function marks(n) { return asked().map((what, i) => { const k = ["artist", "title"][i];
  return [n[k + "_ok"], what + ": " + (n[k] || "no answer")] }) }
function namingResult() {
  const b = el("div", "naming");
  if (G.naming) for (const [ok, text] of marks(G.naming)) b.append(el("p", ok ? "good" : "no", (ok ? "✓ " : "✗ ") + text));
  const knew = (G.others || []).filter(o => o.artist_ok && o.title_ok).map(o => G.teams[o.team].name);
  if (knew.length) b.append(el("p", "good", listed(knew) + " knew it too: +½ token"));
  return b;
}
function factBox() {
  if (!G.fact) return "";
  const b = el("p", "fact", G.fact.text), s = el("small"), a = el("a", "", G.fact.source);
  a.href = G.fact.url; a.target = "_blank"; a.rel = "noopener";
  s.append("Source: ", a); b.append(s);
  return b;
}
function scoreTable(mine) {  // points mode: this song, or the whole game when it is over
  const t = el("table", "scores"), over = G.phase === "won", what = asked();
  const row = (cells, tag, cls) => { const r = el("tr", cls); cells.forEach((c, i) =>
    r.append(el(tag, i === cells.length - 1 ? "sum" : "", c))); t.append(r) };
  const solo = !!G.settings.solo, quick = s => s.speed ? "+" + s.speed + " (" + s.seconds + " s)" : s.seconds != null ? s.seconds + " s" : "–";
  row([over ? "" : "", "Name", "Place", ...what, ...solo ? ["Speed"] : [], "This song", "Total"].slice(over ? 0 : 1), "th");
  const by = G.teams.map((x, i) => i).sort((a, b) => G.teams[b].points - G.teams[a].points);
  for (const i of by) { const s = G.scores[i], x = G.teams[i];
    row([ord(G.standings[i] || 0), x.name, "+" + s.place, s.artist_ok ? "✓" : "–", s.title_ok ? "✓" : "–",
      ...solo ? [quick(s)] : [], "+" + s.points, x.points].slice(over ? 0 : 1), "td", i === mine ? "me" : "") }
  return t;
}
function winners() {
  if (G.settings.solo) {  // a score run: the score, against the player's own best
    const now = G.teams[0].points, b = G.best, n = G.settings.goal;
    const said = "Score " + now + " of " + G.most + ". ";
    if (!b) return said + "Your first score run of " + n + " songs.";
    if (now > b.points) return said + "New best! The old one was " + b.points + ".";
    if (now === b.points) return said + "That equals your best.";
    return said + "Your best for " + n + " songs is " + b.points + " (" + b.date + ").";
  }
  const best = G.places.filter(i => G.standings[i] === 1).map(i => G.teams[i].name);
  return listed(best) + (best.length > 1 ? " share the win!" : " wins the game!");
}

/* typed artist and song: these fields are never redrawn, so typing isn't interrupted */
let nameId = null, nameTimer;
const canName = () => open_() && !G.settings.trial && G.settings.sound && G.settings.naming !== "aloud" && (G.phase === "guess" || SPEAKER() != null);
const typing = () => G && !$("name").hidden && canName();
let nameTyped = false;  // typed into on this screen, for this song? Untouched fields are never sent
function typed() {
  if (!typing() || !nameTyped) return {};
  const who = SPEAKER(), t = {artist: $("nA").value, title: $("nT").value};
  return who == null ? t : {team: who, ...t};
}
const TYPED = {};  // for a phone that is passed around
function nameForm(show) {
  const id = G ? [G.began, G.round, G.turn, SPEAKER()].join("/") : null;
  if (id !== nameId) {
    if (nameId) TYPED[nameId] = [$("nA").value, $("nT").value];
    nameId = id; clearTimeout(nameTimer); nameTyped = false;
    [$("nA").value, $("nT").value] = TYPED[id] || ["", ""];
    nameTyped = !!TYPED[id];
  }
  $("name").hidden = !(show && G && canName());
  if ($("name").hidden) return;
  const what = asked();
  $("nA").placeholder = what[0]; $("nT").placeholder = what[1];
  $("nameWhy").textContent = isPoints() ? what[0] + " and " + what[1].toLowerCase() + ": 1 point each"
    : SPEAKER() != null ? "Do you know it? Both right: half a token"
    : G.settings.partial ? "Both right: a token. Only one: half a token"
    : "Name the " + what[1].toLowerCase() + " for a token";
}
const saveTyped = () => { if (typing()) keep({round: G.round, ...typed()}) };
$("name").oninput = () => { nameTyped = true; clearTimeout(nameTimer); const id = nameId;
  nameTimer = setTimeout(() => { if (nameId === id) saveTyped() }, 350) };
$("name").addEventListener("focusout", () => { clearTimeout(nameTimer); saveTyped() });
$("name").onsubmit = e => { e.preventDefault();
  if (document.activeElement === $("nA")) $("nT").focus(); else document.activeElement.blur() };

/* countdown, shown on every display */
let endAt = 0, sentAt = null;
const gotTime = () => { endAt = G && G.left != null ? Date.now() + G.left * 1000 : 0 };
const secs = () => G && G.paused ? Math.ceil(G.left || 0) || null
  : endAt ? Math.max(0, Math.ceil((endAt - Date.now()) / 1000)) : null;
function tick() {
  const n = secs();
  document.querySelectorAll(".clock").forEach(c => {
    c.textContent = n == null ? "" : Math.floor(n / 60) + ":" + String(n % 60).padStart(2, "0");
    c.classList.toggle("low", n != null && n <= 10) });
  const now = G && (G.phase === "guess" ? G.round : G.round + "/steal");
  if (n === 0 && typing() && sentAt !== now) { sentAt = now; clearTimeout(nameTimer); saveTyped() }
}
setInterval(tick, 200);

/* buttons that need two presses, and breaks */
function twice(id, text, press) {
  let timer = null;
  const calm = () => { clearTimeout(timer); timer = null; $(id).textContent = text };
  $(id).onclick = () => { if (timer) { calm(); press() }
    else { $(id).textContent = "Press again to end"; timer = setTimeout(calm, 4000) } };
  return calm;
}
const stopCalm = twice("stop", "End game", () => act("quit"));
$("goOn").onclick = () => act("unfreeze");
function pausedBox() {
  const on = !!(G && G.paused);
  if (!on && !$("paused").hidden) stopCalm();
  $("paused").hidden = !on;
  if (on) $("pInfo").textContent = "The clock and the music are stopped." + (!open_() || isPoints() ? ""
    : " " + G.teams[G.turn].name + (G.phase === "guess" ? " is guessing." : "'s guess is locked."));
}

/* reports */
const KINDS = {year: ["The year is wrong", "Right year, if you know it"],
  artist: ["Another artist should be accepted", "Artist, for example the featured one"],
  title: ["Another title should be accepted", "Title"],
  recording: ["Wrong song or version played", "What played instead?"],
  unknown: ["Nobody knows it", "Comment (optional)"], other: ["Something else", "What's wrong?"]};
let rep = null, repKind = "year", repRound = null;
function pickKind(k) {
  repKind = k;
  for (const b of $("kinds").children) { b.classList.toggle("on", b.dataset.k === k); b.setAttribute("aria-checked", b.dataset.k === k) }
  $("repText").placeholder = KINDS[k][1];
}
for (const k in KINDS) { const b = btn(KINDS[k][0], () => pickKind(k)); b.type = "button"; b.dataset.k = k; b.setAttribute("role", "radio"); $("kinds").append(b) }
function openReport() {
  rep = G.song; repRound = G.round; $("repText").value = ""; pickKind("year");
  $("repSong").textContent = rep.artist + " – " + rep.title + " (" + rep.year + ")"; $("report").hidden = false;
}
async function sendReport(replay) {
  if (await REPORT({id: rep.id, kind: repKind, text: $("repText").value, by: BY(), replay: !!(replay && G && G.round === repRound)}))
    $("report").hidden = true;
}
$("report").firstChild.onsubmit = e => { e.preventDefault(); sendReport(false) };
$("repReplay").onclick = () => sendReport(true);
$("repClose").onclick = () => $("report").hidden = true;
/* ---- Finnish: every text players see, translated as the page draws it ----
   The pages are written in English. In Finnish, each text (and placeholder, aria-label,
   title) is looked up in FI, then tried against FI_PATTERNS; texts with " · " are translated
   part by part. Names of songs, artists and players are never translated: their elements have
   translate="no" or are in SKIP_FI. Player names aren't inflected: the texts are worded so
   that a name stands alone ("Vuorossa: Aino"), since Finnish inflects names irregularly. */
let LANG = "en";
const SKIP_FI = "[translate=no], .card, .name, .by, .fact, #missed li, .yrs, script, style, svg";  // inputs: only their labels are text
const FI = {
  // the start page
  "Songster": "Songster", "Who's playing?": "Ketkä pelaavat?", "Add another": "Lisää pelaaja", "Player or team 1": "Pelaaja tai joukkue 1",
  "Player or team 2": "Pelaaja tai joukkue 2", "From start": "Alusta", "Ask for these songs": "Pyydä näitä kappaleita",
  "Songs added here are only on this computer, and their years aren't checked. To get songs into everyone's Songster, ask for them: they come with a new version.": "Tässä lisätyt kappaleet ovat vain tällä tietokoneella, eikä niiden vuosia tarkisteta. Jos haluat kappaleet kaikkien Songsteriin, pyydä niitä: ne tulevat uudessa versiossa.",
  "An email opened with the songs in it: add the address if it's empty, and press Send.": "Sähköposti avautui kappaleineen: lisää osoite, jos se puuttuu, ja paina Lähetä.",
  "Type an artist, and a song if you like, then ask.": "Kirjoita artisti ja halutessasi kappale, ja pyydä sitten.", "Era": "Aikakausi", "From": "Lähde", "Clear": "Tyhjennä", "All genres": "Kaikki tyylit",
  "Finnish and international": "Suomalaiset ja kansainväliset", "Finnish only": "Vain suomalaiset", "International only": "Vain kansainväliset",
  "Everywhere": "Kaikki lähteet", "The big list": "Iso lista", "Built in": "Sisäänrakennetut", "Added by you": "Itse lisätyt", "Left out": "Jätetty pois",
  "Year": "Vuosi", "Last heard": "Viimeksi kuultu", "Show 50 more": "Näytä 50 lisää", "Older": "Vanhemmat", "never": "ei koskaan",
  "today": "tänään", "yesterday": "eilen", "Remove": "Poista", "Put back": "Palauta", "Leave out": "Jätä pois", "Finnish": "suomalainen",
  "built in": "sisäänrakennettu", "the big list": "iso lista", "added by you": "itse lisätty", "left out": "jätetty pois",
  "not found in Music": "ei löydy Musiikista", "1 song": "1 kappale",
  "Search artists and songs: Queen, Bohemian, 1985…": "Hae artisteja ja kappaleita: Queen, Bohemian, 1985…", "Search artists and songs": "Hae artisteja ja kappaleita",
  "That song isn't in the list any more. Reload the page.": "Kappaletta ei ole enää listalla. Lataa sivu uudelleen.",
  "Only songs added with Add an artist can be removed.": "Vain Lisää artisti -toiminnolla lisätyt kappaleet voi poistaa.",
  "This song is playing in the game now. Remove it after it.": "Tämä kappale soi nyt pelissä. Poista se sen jälkeen.", "Count the place as right": "Laske paikka oikeaksi", "Undo: the place was wrong": "Peru: paikka oli väärä",
  "The players counted the place as right.": "Pelaajat laskivat paikan oikeaksi.", "This tile was bought.": "Tämä kortti ostettiin.",
  "The place was right already.": "Paikka oli jo oikein.", "Turn listening history back on when closing": "Laita kuunteluhistoria takaisin päälle suljettaessa",
  "When Songster is closed here, or updates: Apple Music's listening history is turned back on first, if it's off. Closing the Terminal window can't do it.": "Kun Songster suljetaan tästä tai se päivittyy, Apple Musicin kuunteluhistoria laitetaan ensin takaisin päälle, jos se on pois. Pääteikkunan sulkeminen ei tee sitä.",
  "Songster turns Apple Music's listening history back on, then closes: hands off the keyboard for a few seconds. You can then close this page.": "Songster laittaa Apple Musicin kuunteluhistorian takaisin päälle ja sulkeutuu sitten: älä koske näppäimistöön muutamaan sekuntiin. Sen jälkeen voit sulkea tämän sivun.", "Listening history": "Kuunteluhistoria", "in Spotify": "Spotifyssa", "changing…": "muutetaan…", "couldn't read": "ei voitu lukea",
  "not checked": "ei tarkistettu", "On": "Päällä", "Off": "Pois",
  "in Spotify: use a Private session": "Spotifyssa: käytä yksityistä istuntoa", "hands off the keyboard…": "älä koske näppäimistöön…",
  "Music > Settings": "Musiikki > Asetukset", "couldn't read · Music > Settings": "ei voitu lukea · Musiikki > Asetukset",
  "only songs in your Music library": "vain Musiikki-kirjastosi kappaleet", "not tested on this computer yet: see below": "ei vielä testattu tällä tietokoneella: katso alta",
  "Change it in Music > Settings > General.": "Vaihda se kohdassa Musiikki > Asetukset > Yleiset.",
  "Change it by hand in Music > Settings > General.": "Vaihda se itse kohdassa Musiikki > Asetukset > Yleiset.",
  "Music didn't keep the change: do it in Music > Settings > General.": "Musiikki ei säilyttänyt muutosta: tee se kohdassa Musiikki > Asetukset > Yleiset.",
  "Songster can't change Spotify's listening history. A Private session keeps what you play out of it: your profile picture in Spotify > Private session.": "Songster ei voi muuttaa Spotifyn kuunteluhistoriaa. Yksityinen istunto pitää soittamasi sen ulkopuolella: profiilikuvasi Spotifyssa > Yksityinen istunto.",
  "When it's off, the songs Songster plays stay out of Recently Played and your recommendations in Apple Music. Changing it opens Music's settings for a few seconds.": "Kun se on pois, Songsterin soittamat kappaleet eivät näy Apple Musicin Viimeksi soitetuissa eivätkä vaikuta suosituksiisi. Muuttaminen avaa Musiikin asetukset muutamaksi sekunniksi.", "Any song can play: the game finds it in your Music app and clicks Play. Leave the mouse and keyboard alone while it does that.": "Mikä tahansa kappale voi soida: peli etsii sen Musiikki-sovelluksesta ja painaa Toista. Älä koske hiireen tai näppäimistöön sillä aikaa.",
  "Any song can play: the game finds it in the Spotify app and starts it. Keep Spotify open and signed in.": "Mikä tahansa kappale voi soida: peli etsii sen Spotify-sovelluksesta ja käynnistää sen. Pidä Spotify auki ja kirjautuneena.", "Close Songster? The game is saved, and it continues when Songster starts again.": "Suljetaanko Songster? Peli tallentuu, ja se jatkuu, kun Songster käynnistetään uudelleen.",
  "Delete this saved game? It won't be counted.": "Poistetaanko tämä tallennettu peli? Sitä ei lasketa.", "Check": "Tarkista", "Turn off": "Laita pois", "Turn back on": "Laita takaisin päälle",
  "Listening history in Apple Music is still off, so your own listening isn't counted either. Close Songster anyway? (Turn back on is on the start page.)": "Apple Musicin kuunteluhistoria on yhä pois, joten omaakaan kuunteluasi ei lasketa. Suljetaanko Songster silti? (Laita takaisin päälle löytyy aloitussivulta.)",
  "This is only for Apple Music on a Mac.": "Tämä on vain Macin Apple Musicille.", "Music's settings are being changed already.": "Musiikin asetuksia muutetaan jo.",
  "Wait for the sound test to finish.": "Odota, että äänitesti on valmis.", "Decades": "Vuosikymmenet", "Head to head": "Kaksinkamppailut", "Against": "Vastaan",
  "Ahead": "Edellä", "Behind": "Jäljessä", "Level": "Tasan", "games won": "voitettua peliä", "artists named right": "artisteista nimetty oikein",
  "steals right": "varkauksista onnistui", "Throw this game away? It won't be counted, and it can't be continued.": "Heitetäänkö tämä peli pois? Sitä ei lasketa, eikä sitä voi jatkaa.", "mixed": "sekalaisia", "big hits": "isot hitit", "deep cuts too": "myös harvinaisempia", "any order": "missä järjestyksessä tahansa",
  "harder towards the end": "vaikeutuu loppua kohti", "each player has their own phone": "jokaisella oma puhelin", "one phone passed around": "yksi puhelin kiertää",
  "titles shown, no sound": "nimet näkyvissä, ei ääntä", "· plays here": "· pelaa täällä", "Everyone ▾": "Kaikki ▾", "Choose a name": "Valitse nimi", "Game": "Peli", "Music": "Musiikki", "Region": "Alue",
  "Start game": "Aloita peli", "Change": "Muuta", "Defaults": "Oletukset", "Menu": "Valikko", "Rules:": "Säännöt:", "Songs:": "Kappaleet:",
  "Sound:": "Ääni:", "Playing alone?": "Pelaatko yksin?", "Join with a phone": "Liity puhelimella",
  "Scan with the phone's camera. The phone must be on": "Skannaa puhelimen kameralla. Puhelimen pitää olla",
  "the same Wi-Fi": "samassa Wi-Fi-verkossa", "as this computer. Or play on this screen only.": "kuin tämä tietokone. Tai pelaa pelkällä tällä näytöllä.",
  "This computer isn't on a network, so phones can't join.": "Tämä tietokone ei ole verkossa, joten puhelimet eivät voi liittyä.",
  "Connect it to the same Wi-Fi as the phones: the QR code changes by itself.": "Yhdistä se samaan Wi-Fi-verkkoon kuin puhelimet: QR-koodi vaihtuu itsestään.",
  "This computer isn't on a network: connect it to the phones' Wi-Fi, and the code changes by itself.": "Tämä tietokone ei ole verkossa: yhdistä se puhelinten Wi-Fi-verkkoon, niin koodi vaihtuu itsestään.",
  "Leaderboard": "Tulostaulu", "All games, tokens and hits": "Kaikki pelit, merkit ja osumat", "Saved games": "Tallennetut pelit",
  "Continue": "Jatka", "Delete": "Poista", "Where the sound comes from": "Mistä ääni tulee",
  "Apple Music (the Music app)": "Apple Music (Musiikki-sovellus)", "Spotify (the Spotify app)": "Spotify (Spotify-sovellus)",
  "· only songs in your Music library": "· vain Musiikki-kirjastosi kappaleet", "ready": "valmis",
  "The classic rules, the full music mix and every other setting as it was when Songster was new": "Klassiset säännöt, koko musiikkimix ja kaikki muut asetukset sellaisina kuin Songster tuli",
  // the games
  "Lightning: 3 tiles": "Salama: 3 korttia", "Lightning: 5 tiles": "Salama: 5 korttia", "Classic: 7 tiles": "Klassinen: 7 korttia",
  "Classic: 10 tiles": "Klassinen: 10 korttia", "Classic: 15 tiles": "Klassinen: 15 korttia", "Points: 10 songs": "Pisteet: 10 kappaletta",
  "Points: 15 songs": "Pisteet: 15 kappaletta", "Points: 20 songs": "Pisteet: 20 kappaletta", "Score run: 10 songs": "Pistejahti: 10 kappaletta",
  "Score run: 15 songs": "Pistejahti: 15 kappaletta", "Score run: 20 songs": "Pistejahti: 20 kappaletta", "Time trial: 5 tiles": "Aika-ajo: 5 korttia",
  "Time trial: 7 tiles": "Aika-ajo: 7 korttia", "Time trial: 10 tiles": "Aika-ajo: 10 korttia", "Lightning": "Salama", "Classic": "Klassinen",
  "Points": "Pisteet", "Playing alone": "Yksin", "Games of their own": "Omat pelinsä",
  // the music
  "Full ensemble": "Koko kattaus", "Party mix": "Bilemix", "A bit of everything": "Vähän kaikkea", "Metalhead": "Metallipää",
  "Prog head": "Progefani", "Classicist": "Klassisen ystävä", "Jazz club": "Jazzklubi", "Rocker": "Rokkari", "Pop fan": "Popin ystävä",
  "Indie kid": "Indiefani", "Hip-hop head": "Hip-hop-fani", "Freestyler": "Elektronisen ystävä", "Punk": "Punk", "Own mix": "Oma mix",
  "Own mix (below)": "Oma mix (alla)", "Anime and J-pop": "Anime ja J-pop", "Reggae and reggaeton": "Reggae ja reggaeton",
  "New music": "Uutta musiikkia", "Film music: name the film and the composer": "Elokuvamusiikki: nimeä elokuva ja säveltäjä",
  "Lastenlaulut: children's songs": "Lastenlaulut",
  "Finnish (30%)": "Suomalainen (30 %)", "General (5% Finnish)": "Yleinen (5 % suomalaisia)", "Very Finnish (60%)": "Hyvin suomalainen (60 %)",
  "No Finnish songs": "Ei suomalaisia kappaleita",
  "pop": "pop", "rock": "rock", "indie": "indie", "punk": "punk", "metal": "metalli", "jazz": "jazz", "classical": "klassinen",
  "hip-hop": "hip-hop", "soul/funk/disco": "soul/funk/disco", "electronic": "elektroninen", "progressive": "progressiivinen",
  "reggae/reggaeton": "reggae/reggaeton", "anime/J-pop": "anime/J-pop", "iskelmä": "iskelmä", "lastenlaulut": "lastenlaulut",
  "Genres": "Lajityypit", "Eras": "Aikakaudet", "Everything": "Kaikki", "Oldies: before the 1970s": "Vanhat: ennen 1970-lukua",
  "60s and 70s": "60- ja 70-luku", "80s lover (80-luvun fani)": "80-luvun fani", "90s kid (90-luvun lapsi)": "90-luvun lapsi",
  "2000s": "2000-luku", "2010s": "2010-luku", "2020s": "2020-luku", "1950s": "1950-luku", "1960s": "1960-luku", "1970s": "1970-luku",
  "1980s": "1980-luku", "1990s": "1990-luku", "1920-49": "1920–49", "Before 1920": "Ennen 1920",
  "Punk, hip-hop, electronic and reggae": "Punk, hip-hop, elektroninen ja reggae", "Well-known artists": "Tunnetut artistit",
  "All artists": "Kaikki artistit",
  // the settings
  "Settings": "Asetukset", "Done": "Valmis", "Rules": "Säännöt", "Music mix": "Musiikkimix", "Phones and screens": "Puhelimet ja näytöt",
  "Songs": "Kappaleet", "Big hits": "Isot hitit", "Mixed": "Sekalaisia", "Deep cuts too": "Myös harvinaisempia", "Years": "Vuodet",
  "Any order": "Missä järjestyksessä tahansa", "Harder towards the end": "Vaikeutuu loppua kohti", "On others' turns": "Muiden vuorolla",
  "Only stealing": "Vain varastaminen", "Pätemismode: others name it too": "Pätemismoodi: muutkin nimeävät",
  "Phones": "Puhelimet", "Each player has their own": "Jokaisella oma", "One is passed around": "Yksi kiertää kädestä käteen",
  "Screens": "Näytöt", "This computer only": "Vain tämä tietokone", "Game settings": "Peliasetukset",
  "A TV and this computer": "Televisio ja tämä tietokone", "First player": "Ensimmäinen pelaaja", "Drawn, then as listed": "Arvotaan, sitten listan mukaan",
  "Whole order drawn": "Koko järjestys arvotaan", "As listed": "Listan mukaan", "End of the game": "Pelin loppu",
  "Everyone gets equal turns": "Kaikki saavat yhtä monta vuoroa", "First to the goal wins (classic rules)": "Ensin maaliin voittaa (klassinen)",
  "Time per turn": "Aikaa vuoroon", "15 seconds": "15 sekuntia", "30 seconds": "30 sekuntia", "45 seconds": "45 sekuntia", "10 seconds": "10 sekuntia",
  "20 seconds": "20 sekuntia", "1 minute": "1 minuutti", "1.5 minutes": "1,5 minuuttia", "2 minutes": "2 minuuttia", "3 minutes": "3 minuuttia",
  "The whole song": "Koko kappale", "Time to steal": "Aikaa varastaa", "No limit": "Ei rajaa", "Cards at the start": "Kortit alussa",
  "1 (classic rules)": "1 (klassiset säännöt)", "2 (classic rules)": "2 (klassiset säännöt)", "None": "Ei yhtään", "Tokens at the start": "Merkit alussa",
  "A token is earned for": "Merkin saa", "Artist and song (classic rules)": "Artisti ja kappale (klassiset säännöt)",
  "Place, artist and song": "Paikka, artisti ja kappale", "Only the artist or the song right": "Vain artisti tai kappale oikein",
  "Nothing (classic rules)": "Ei mitään (klassiset säännöt)", "Half a token": "Puolikas merkki", "Naming the song": "Kappaleen nimeäminen",
  "Typed, lenient": "Kirjoitettuna, lempeästi", "Typed, strict": "Kirjoitettuna, tarkasti", "Said aloud": "Ääneen sanottuna",
  "Songs played before": "Aiemmin soitetut", "Avoid all of them": "Vältä kaikkia", "Avoid if a player has heard it": "Vältä pelaajien kuulemia",
  "Include all (new group)": "Kaikki mukaan (uusi porukka)", "Play with": "Pelataan", "Sound": "Äänellä", "Titles shown, no sound": "Nimet näkyvissä, ei ääntä",
  "Start songs from": "Kappale alkaa", "The beginning": "Alusta", "The middle": "Keskeltä",
  "The classic rules:": "Klassiset säännöt:", "Use the classic rules": "Käytä klassisia sääntöjä", "Rules: classic": "Säännöt: klassiset",
  "everyone starts with 1 card and 2 tokens. Place each song on your timeline by its year: in the right place, you keep the card. Name the artist and the song, and you get a token, even if the place was wrong. A token skips a song, or steals a card that somebody else put in the wrong place. 3 tokens buy a card. The first to have 10 cards wins.":
    "jokainen aloittaa yhdellä kortilla ja kahdella merkillä. Aseta jokainen kappale aikajanallesi vuoden mukaan: oikeassa paikassa saat pitää kortin. Nimeä artisti ja kappale, niin saat merkin, vaikka paikka olisi väärin. Merkillä voi ohittaa kappaleen tai varastaa kortin, jonka joku muu asetti väärin. Kolmella merkillä saa kortin. Ensimmäinen, jolla on 10 korttia, voittaa.",
  // the menu and its panels
  "Leaderboard and games": "Tulostaulu ja pelit", "Add an artist": "Lisää artisti", "Songs and library": "Kappaleet ja kirjasto",
  "Help and updates": "Ohjeet ja päivitykset", "Test the sound": "Testaa ääni", "Report a problem": "Ilmoita ongelmasta",
  "Close Songster": "Sulje Songster", "Statistics": "Tilastot", "Suomeksi": "Suomeksi", "In English": "In English",
  "Check for updates": "Tarkista päivitykset", "See what's new": "Katso, mitä uutta", "Update now": "Päivitä nyt", "Not now": "Ei nyt",
  "Trouble with this version?": "Ongelmia tämän version kanssa?", "Earlier version": "Aiempi versio", "Go back to it": "Palaa siihen",
  "What the update brought": "Mitä päivitys toi", "What's new": "Mitä uutta", "Make a report": "Tee raportti", "OK": "OK",
  "Plays 4 songs in the music app, a few seconds each: about a minute. Don't touch the mouse or keyboard meanwhile.":
    "Soittaa neljä kappaletta musiikkisovelluksessa, kutakin muutaman sekunnin: noin minuutin. Älä koske hiireen tai näppäimistöön sillä aikaa.",
  "Write what you did and what happened, then make a report: a file to send to whoever helps you with Songster. Players' names are left out of it. Songster stays open, and sends nothing by itself.":
    "Kirjoita, mitä teit ja mitä tapahtui, ja tee sitten raportti: tiedosto, jonka voit lähettää Songsterin kanssa auttavalle. Pelaajien nimet jätetään pois. Songster pysyy auki eikä lähetä mitään itse.",
  "What went wrong?": "Mikä meni vikaan?", "Write an email": "Kirjoita sähköposti", "Show the file": "Näytä tiedosto",
  "Looks the artist up in MusicBrainz, a free music database, and adds up to 12 of their best-known songs with their years to the songs on this computer. Name a song to add only that one.": "Hakee artistin MusicBrainzista, ilmaisesta musiikkitietokannasta, ja lisää enintään 12 sen tunnetuinta kappaletta vuosineen tämän tietokoneen kappaleisiin. Kirjoita kappaleen nimi, jos haluat lisätä vain sen.",
  "The songs then come up in games like the others, and play from the music app. Only the artist's name is sent, to MusicBrainz; the songs stay on this computer, also through updates.": "Kappaleet tulevat sitten peleissä vastaan kuten muutkin ja soivat musiikkisovelluksesta. Vain artistin nimi lähetetään MusicBrainziin; kappaleet pysyvät tällä tietokoneella, myös päivityksissä.",
  "Artist": "Artisti", "Song": "Kappale", "Song (optional)": "Kappale (vapaaehtoinen)", "Add": "Lisää", "Artist to add": "Lisättävä artisti",
  "Song to add": "Lisättävä kappale", "Genre": "Lajityyppi", "Check my library again": "Tarkista kirjastoni uudelleen",
  "Copy 200 songs to add": "Kopioi 200 lisättävää kappaletta", "Songs to add": "Lisättävät kappaleet",
  "Name": "Nimi", "Wins": "Voitot", "Games": "Pelit", "Unfinished": "Kesken jääneet", "Right place": "Oikea paikka", "Turns": "Vuorot", "Hide players with fewer than 10 turns": "Piilota pelaajat, joilla on alle 10 vuoroa",
  "1 player is hidden.": "1 pelaaja on piilotettu.", "Songs named": "Nimetyt kappaleet",
  "Steals": "Varkaudet", "Knew on others' turns": "Tiesi muiden vuorolla", "Solo bests": "Yksinpelin ennätykset",
  "Each player's best score run (points) and time trial (time), and how many they have played.": "Jokaisen pelaajan paras pistejahti (pisteet) ja aika-ajo (aika), ja kuinka monta he ovat pelanneet.",
  "Fix names: merge a typo or an alias, hide test players": "Korjaa nimiä: yhdistä kirjoitusvirhe tai lempinimi, piilota testipelaajat",
  "The games stay saved as they were played, so every change can be undone.": "Pelit pysyvät tallessa sellaisina kuin ne pelattiin, joten jokaisen muutoksen voi perua.",
  "Name to merge": "Yhdistettävä nimi", "is the same player as": "on sama pelaaja kuin", "Name to keep": "Säilytettävä nimi", "Merge": "Yhdistä",
  "Name to change": "Muutettava nimi", "is now called": "on nyt nimeltään", "New name": "Uusi nimi", "Rename": "Nimeä uudelleen",
  "Name to hide": "Piilotettava nimi", "Hide from the leaderboard": "Piilota tulostaululta", "Show all games": "Näytä kaikki pelit",
  "Chosen and played": "Valittu ja soitettu", "For Excel:": "Exceliin:", "and": "ja", ". The same files are in the game's folder.": ". Samat tiedostot ovat pelin kansiossa.",
  "Press a heading to sort by it.": "Lajittele painamalla otsikkoa.", "Player": "Pelaaja", "Total": "Yhteensä", "Details": "Tiedot",
  "Nothing yet: play a game, and each player's decades, genres and streaks come here.": "Ei vielä mitään: pelatkaa peli, niin jokaisen pelaajan vuosikymmenet, lajityypit ja putket tulevat tähän.",
  // during a game
  "Where does this song go?": "Mihin tämä kappale kuuluu?", "Your first tile": "Ensimmäinen korttisi", "Lock in": "Lukitse",
  "Reveal now": "Paljasta nyt", "Next song": "Seuraava kappale", "From the start": "Alusta", "Jump ahead 30 s": "Hyppää 30 s eteenpäin",
  "Play": "Soita", "Pause": "Tauko", "Pause the game": "Pidä tauko", "Paused": "Tauolla", "End game": "Lopeta peli",
  "Skip song (1 token)": "Ohita kappale (1 merkki)", "Skip (1 token)": "Ohita (1 merkki)", "Doesn't play: swap it": "Ei soi: vaihda",
  "Doesn't play: swap": "Ei soi: vaihda", "Buy this tile (3 tokens)": "Osta tämä kortti (3 merkkiä)", "Report this song": "Ilmoita kappaleesta",
  "Name the song for a token": "Nimeä kappale, niin saat merkin", "Time's up! Anyone stealing?": "Aika loppui! Varastaako joku?",
  "Anyone stealing?": "Varastaako joku?", "The others can steal now.": "Muut voivat nyt varastaa.", "Not there. The card is gone.": "Ei siellä. Kortti meni.",
  "The timeline": "Aikajana", "Missed": "Ohi menneet", "Rematch": "Uusintaottelu", "End here": "Lopeta tähän", "New game": "Uusi peli",
  "Do you want to continue with the remaining players?": "Haluatteko jatkaa jäljellä olevien pelaajien kanssa?",
  "Rematch: same players and settings": "Uusintaottelu: samat pelaajat ja asetukset", "Scan to join with a phone": "Skannaa, niin liityt puhelimella",
  "Close": "Sulje", "End the game?": "Lopetetaanko peli?", "End the game": "Lopeta peli", "End and count it": "Lopeta ja laske",
  "On the leaderboard as unfinished, with the tiles so far": "Tulostaululle keskeneräisenä, tähänastisin kortein",
  "Save it for later": "Tallenna myöhemmäksi", "Put aside, not counted yet: continue it from the start page": "Siirretään sivuun, ei vielä lasketa: jatka aloitussivulta",
  "Throw it away": "Heitä pois", "Not counted and not saved: for a test, or a game that never got going": "Ei lasketa eikä tallenneta: testiin tai peliin, joka ei päässyt vauhtiin",
  "Keep playing": "Jatka pelaamista", "Developer mode: phones may do everything, also for other players.": "Kehittäjätila: puhelimet saavat tehdä kaiken, myös muiden puolesta.",
  "Count it as right: +1 token": "Laske oikeaksi: +1 merkki", "Count one as right: +½ token": "Laske yksi oikeaksi: +½ merkki",
  "✓ +1 token (tap to undo)": "✓ +1 merkki (peru napauttamalla)", "✓ +½ token (tap to undo)": "✓ +½ merkki (peru napauttamalla)",
  "≈ One place off": "≈ Yhden paikan päässä", "✗ Wrong place": "✗ Väärä paikka", "✓ Right place": "✓ Oikea paikka",
  "Artist and song: 1 point each": "Artisti ja kappale: 1 piste kumpikin", "Thinking...": "Miettii...", "✓ Ready": "✓ Valmis",
  "Locked in": "Lukittu", "Change my answer": "Muuta vastaustani", "Your turn": "Sinun vuorosi", "Steal it?": "Varastatko?",
  "No steal": "En varasta", "Where does it go?": "Mihin se kuuluu?", "This song": "Tämä kappale",
  "Tap the place where the song belongs, then lock it in.": "Napauta paikkaa, johon kappale kuuluu, ja lukitse se.",
  "Was the check wrong? Fix it on the main screen.": "Menikö tarkistus väärin? Korjaa se pääruudulla.",
  "Everyone answers with a phone: press Phones and scan the code.": "Kaikki vastaavat puhelimella: paina Puhelimet ja skannaa koodi.",
  "Who steals? 1 token each:": "Kuka varastaa? 1 merkki kukin:", "Phone lost? Free the name": "Puhelin kadonnut? Vapauta nimi",
  // reports of a song
  "Report a song": "Ilmoita kappaleesta", "What's wrong?": "Mikä on vialla?", "The year is wrong": "Vuosi on väärin",
  "Wrong song or version played": "Väärä kappale tai versio soi", "Another artist should be accepted": "Toinen artisti pitäisi hyväksyä",
  "Another title should be accepted": "Toinen nimi pitäisi hyväksyä", "Nobody knows it": "Kukaan ei tunne sitä", "Something else": "Jotain muuta",
  "Save report": "Tallenna ilmoitus", "Cancel": "Peru", "Save and play another song instead": "Tallenna ja soita toinen kappale tilalle",
  // the phone
  "Who are you?": "Kuka olet?", "Choose your name, and it appears on the main screen.": "Valitse nimesi, niin se näkyy pääruudulla.",
  "Someone new: your name": "Joku uusi: nimesi", "Your name": "Nimesi", "Join": "Liity", "Not you? Change": "Etkö ole? Vaihda",
  "Waiting for the game to start on the main screen.": "Odotetaan, että peli alkaa pääruudulla.", "Who's holding this phone?": "Kenellä tämä puhelin on?",
  "One phone for everyone": "Yksi puhelin kaikille", "You can change this at any time.": "Tämän voi vaihtaa milloin tahansa.",
  "Each player plays with their own phone. You can change this only until the first song is over.": "Jokainen pelaa omalla puhelimellaan. Tämän voi vaihtaa vain ensimmäisen kappaleen loppuun asti.",
  "Connecting...": "Yhdistetään...", "No contact with the game. Same Wi-Fi as the computer?": "Ei yhteyttä peliin. Sama Wi-Fi kuin tietokoneessa?",
  "Developer mode": "Kehittäjätila", "Or start a new game on the TV.": "Tai aloita uusi peli televisiossa.",
  // the server's messages
  "That isn't possible right now.": "Se ei onnistu juuri nyt.", "Choose a place first.": "Valitse ensin paikka.",
  "Finish or end the game first.": "Pelaa peli loppuun tai lopeta se ensin.", "The game is paused.": "Peli on tauolla.",
  "No such place.": "Sellaista paikkaa ei ole.", "No such player.": "Sellaista pelaajaa ei ole.", "That place is taken. Pick another.": "Paikka on jo varattu. Valitse toinen.",
  "This team can't steal now.": "Tämä joukkue ei voi varastaa nyt.", "Your answer is locked.": "Vastauksesi on lukittu.",
  "A tile costs 3 tokens.": "Kortti maksaa 3 merkkiä.", "A token needs the right place too.": "Merkki vaatii myös oikean paikan.",
  "Skipping costs a token, and there are none left.": "Ohittaminen maksaa merkin, eikä niitä ole jäljellä.",
  "Half tokens aren't in use in this game.": "Puolikkaat merkit eivät ole käytössä tässä pelissä.", "This game isn't over yet.": "Tämä peli ei ole vielä ohi.",
  "There is nobody left to play on.": "Jatkamaan ei ole enää ketään.", "Add at least one player or team.": "Lisää vähintään yksi pelaaja tai joukkue.",
  "Two teams have the same name.": "Kahdella joukkueella on sama nimi.", "Leave at least one genre and one era above zero.": "Jätä ainakin yksi lajityyppi ja yksi aikakausi nollaa suuremmaksi.",
  "No songs left for these settings. Add songs or loosen the settings.": "Näillä asetuksilla ei ole kappaleita jäljellä. Lisää kappaleita tai väljennä asetuksia.",
  "That is done on the main screen.": "Se tehdään pääruudulla.", "Choose your name on this phone first.": "Valitse ensin nimesi tässä puhelimessa.",
  "This phone couldn't be told apart from the others. Reload the page.": "Tätä puhelinta ei voitu erottaa muista. Lataa sivu uudelleen.",
  "Write your name first.": "Kirjoita ensin nimesi.", "The game has started: choose your name in the game.": "Peli on alkanut: valitse nimesi pelissä.",
  "There is no game in progress to save.": "Tallennettavaa peliä ei ole käynnissä.", "There is no game to throw away.": "Pois heitettävää peliä ei ole.",
  "No such saved game.": "Sellaista tallennettua peliä ei ole.", "Make a report first.": "Tee ensin raportti.", "A report is being made already.": "Raporttia tehdään jo.",
  "The sound is being tested already.": "Ääntä testataan jo.", "Something is playing in the music app. Pause it first, then test.": "Musiikkisovelluksessa soi jotain. Pysäytä se ensin ja testaa sitten.",
  "Check for updates first, then choose the version to go back to.": "Tarkista ensin päivitykset ja valitse sitten versio, johon palataan.",
  "This is a git copy of Songster: update it with git pull.": "Tämä on Songsterin git-kopio: päivitä se komennolla git pull.",
  "That didn't work. Reload the page and try again.": "Se ei onnistunut. Lataa sivu uudelleen ja yritä uudestaan.",
  "Only the player whose turn it is can name this song.": "Vain vuorossa oleva pelaaja voi nimetä tämän kappaleen.", "This game is played without sound.": "Tätä peliä pelataan ilman ääntä.",
  "Type the artist's name.": "Kirjoita artistin nimi.", "Still looking up the previous artist.": "Edellistä artistia haetaan vielä.",
  "Choose a name.": "Valitse nimi.", "Choose two different names.": "Valitse kaksi eri nimeä.", "Choose a name and type the new one.": "Valitse nimi ja kirjoita uusi.",
  "Lost contact with the game. Is Songster still running on the computer?": "Yhteys peliin katkesi. Onko Songster yhä käynnissä tietokoneessa?",
};
const ORD = n => n + ".";
const FI_PATTERNS = [
  [/^(.+)'s? turn$/, (m, n) => "Vuorossa: " + n],
  [/^(.+)'s? timeline$/, (m, n) => "Aikajana: " + n],
  [/^Your timeline \((\d+) of (\d+)\)$/, (m, a, b) => "Aikajanasi (" + a + "/" + b + ")"],
  [/^(.+) wins the game!$/, (m, n) => n + " voittaa pelin!"],
  [/^(.+) steals \(1 token\)$/, (m, n) => n + " varastaa (1 merkki)"],
  [/^Cancel (.+?)'s? steal$/, (m, n) => "Peru varkaus: " + n],
  [/^(.+): click a place$/, (m, n) => n + ": valitse paikka"],
  [/^(.+) doesn't steal$/, (m, n) => n + " ei varasta"],
  [/^(.+): where does it really go\?$/, (m, n) => n + ": mihin se oikeasti kuuluu?"],
  [/^(.+) starts the next song\.$/, (m, n) => n + " aloittaa seuraavan kappaleen."],
  [/^(.+) is choosing\. You can steal after that\.$/, (m, n) => n + " valitsee. Sen jälkeen voit varastaa."],
  [/^(.+) ran out of time\. Tap a free place to steal for 1 token\.$/, (m, n) => "Aika loppui: " + n + ". Napauta vapaata paikkaa, niin varastat (1 merkki)."],
  [/^Still thinking: (.+)\.$/, (m, n) => "Vielä miettii: " + n + "."],
  [/^You're in as (.+)$/, (m, n) => "Olet mukana: " + n],
  [/^Tokens: (.+)$/, (m, n) => "Merkit: " + n],
  [/^Sound: (.+)$/, (m, a) => "Ääni: " + (fiText(a, true) || a)],
  [/^(.+) ▾$/, (m, n) => n + " ▾"],
  [/^Points: (\d+)$/, (m, n) => "Pisteet: " + n],
  [/^\+(\d+) points?$/, (m, n) => "+" + n + (n === "1" ? " piste" : " pistettä")],
  [/^(\d+) tokens$/, (m, n) => n + " merkkiä"],
  [/^(\d+) tiles$/, (m, n) => n + " korttia"],
  [/^(\d+) wins?$/, (m, n) => n + (n === "1" ? " voitto" : " voittoa")],
  [/^(\d+) games?$/, (m, n) => n + (n === "1" ? " peli" : " peliä")],
  [/^Missed \((\d+)\)$/, (m, n) => "Ohi menneet (" + n + ")"],
  [/^(\d+)(st|nd|rd|th) place$/, (m, n) => n + ". sija"],
  [/^(\d+)(st|nd|rd|th)$/, (m, n) => n + "."],
  [/^Continue for (\d+)(st|nd|rd|th) place$/, (m, n) => "Jatka " + n + ". sijasta"],
  [/^Continue: play for (\d+)(st|nd|rd|th) place$/, (m, n) => "Jatka: pelaa " + n + ". sijasta"],
  [/^Song (\d+) of (\d+)$/, (m, a, b) => "Kappale " + a + "/" + b],
  [/^Song (\d+) of (\d+)\. Tap the right place: 3 points, one place off: 1 point\.$/, (m, a, b) => "Kappale " + a + "/" + b + ". Napauta oikeaa paikkaa: 3 pistettä, yhden paikan päässä: 1 piste."],
  [/^Between (\d+) and (\d+)$/, (m, a, b) => a + " ja " + b + " välissä"],
  [/^Before (\d+)$/, (m, a) => "Ennen vuotta " + a],
  [/^After (\d+)$/, (m, a) => "Vuoden " + a + " jälkeen"],
  [/^([✓✗]) Artist: (.+)$/, (m, s, a) => s + " Artisti: " + a],
  [/^([✓✗]) Song: (.+)$/, (m, s, a) => s + " Kappale: " + a],
  [/^(.+): how much$/, (m, k) => fiText(k, true) + ": kuinka paljon"],
  [/^Songster (\S+) is available \(you have (\S+)\)\.$/, (m, a, b) => "Songster " + a + " on saatavilla (sinulla on " + b + ")."],
  [/^Songster (\S+) is the newest version\.$/, (m, a) => "Songster " + a + " on uusin versio."],
  [/^Songster is now (\S+)\.$/, (m, a) => "Songster on nyt " + a + "."],
  [/^● (\S+) is out$/, (m, a) => "● " + a + " on julkaistu"],
  [/^What's new in Songster (\S+)$/, (m, a) => "Mitä uutta Songster " + a + " tuo"],
  [/^The update didn't work, so you still have (\S+)\. Nothing was lost\.(.*)$/, (m, a) => "Päivitys ei onnistunut, joten sinulla on yhä " + a + ". Mitään ei menetetty."],
  [/^Rules: classic, except (.+)$/, (m, rest) => "Säännöt: klassiset, paitsi " + fiList(rest)],
  [/^classic, except (.+)$/, (m, rest) => "klassiset, paitsi " + fiList(rest)],
  [/^(\d+) tiles?$/, (m, n) => n + " korttia"],
  [/^(.+) per turn$/, (m, t) => (fiText(t, true) || t) + " vuoroa kohti"],
  [/^steals (.+)$/, (m, t) => "varastaminen " + (fiText(t, true) || t)],
  [/^(\d+) songs are in your Music library and can play \((\d+) Finnish\)\. Using (.+)\.$/, (m, a, b, c) =>
    a + " kappaletta on Musiikki-kirjastossasi ja voi soida (" + b + " suomalaista). Käytössä " + c.replace("your indexed list of", "oma lista,").replace("built-in songs", "sisäänrakennettua kappaletta") + "."],
  [/^(Any song can play: .+?) Using (.+?)\.(?: (\d+) songs have a fact from Wikipedia\.)?$/, (m, a, c, f) =>
    (fiText(a, true) || a) + " Käytössä " + c.replace("your indexed list of", "oma lista,").replace(/ songs$/, " kappaletta").replace("built-in songs", "sisäänrakennettua kappaletta") + "." +
    (f ? " " + f + " kappaleella on fakta Wikipediasta." : "")],
  [/^Of 20 songs, about (.+)$/, (m, rest) => fiMix(rest)],
  [/^Songster (\S+) \((.+)\)$/, (m, a, b) => "Songster " + a + " (" + b + ")"],
  [/^(.+) has no phone to free\.$/, (m, n) => n + ": ei vapautettavaa puhelinta."],
  [/^Another phone is (.+) already\.$/, (m, n) => "Toinen puhelin on jo " + n + "."],
  [/^Another phone plays as (.+) already\.$/, (m, n) => "Toinen puhelin pelaa jo nimellä " + n + "."],
  [/^This phone plays as (.+) in this game\.$/, (m, n) => "Tämä puhelin pelaa tässä pelissä nimellä " + n + "."],
  [/^That is for (.+)'s? phone\.$/, (m, n) => n === "another player" ? "Se kuuluu toisen pelaajan puhelimelle." : "Se kuuluu pelaajan " + n + " puhelimelle."],
  [/^Player or team (\d+)$/, (m, n) => "Pelaaja tai joukkue " + n],
  [/^(\d+) songs can come up in games$/, (m, n) => n + " kappaletta voi tulla peleissä"],
  [/^(\d+) Finnish$/, (m, n) => n + " suomalaista"], [/^(\d+) added by you$/, (m, n) => n + " itse lisättyä"],
  [/^(\d+) songs, the first (\d+) shown$/, (m, n, k) => n + " kappaletta, ensimmäiset " + k + " näkyvissä"],
  [/^(\d+) songs$/, (m, n) => n + " kappaletta"], [/^(\d+) days ago$/, (m, n) => n + " päivää sitten"],
  [/^Remove (.+) by (.+) from this computer's songs\?$/, (m, t, a) => "Poistetaanko " + t + " (" + a + ") tämän tietokoneen kappaleista?"],
  [/^Right! (.+) keeps the card\.$/, (m, n) => "Oikein! Kortti jää: " + n + "."],
  [/^(.+) got it right\.$/, (m, n) => "Oikein: " + n + "."],
  [/^Stolen by (.+)!$/, (m, n) => "Varasti: " + n + "!"],
  [/^(.+) bought this tile\.$/, (m, n) => "Kortin osti: " + n + "."],
  [/^Looking up (.+)\. This can take a minute\.\.\.$/, (m, a) => "Haetaan: " + a + ". Tämä voi kestää minuutin..."],
  [/^Added (\d+) songs? by (.+?): (.+)\. They can come up from the next game on\.$/s, (m, n, a, t) =>
    "Lisätty " + n + (n === "1" ? " kappale" : " kappaletta") + ", artisti " + a + ": " + t + ". Ne voivat tulla vastaan seuraavasta pelistä alkaen."],
  [/^No new songs found for (.+?)\.( The list already has them\.)?$/, (m, a, have) => "Uusia kappaleita ei löytynyt: " + a + "." + (have ? " Ne ovat jo listalla." : "")],
  [/^Couldn't get (.+)'s best-known songs: ListenBrainz didn't answer\. Name a song in the second box to add just that one\.$/, (m, a) =>
    "Artistin " + a + " tunnetuimpia kappaleita ei saatu: ListenBrainz ei vastannut. Kirjoita kappaleen nimi toiseen kenttään, niin lisätään vain se."],
  [/^MusicBrainz doesn't know (.+)\. Check the spelling\.$/, (m, a) => "MusicBrainz ei tunne nimeä " + a + ". Tarkista kirjoitusasu."],
  [/^Couldn't look up (.+?): (.+)$/, (m, a, why) => "Haku epäonnistui (" + a + "): " + why],
  [/^((?:Change it by hand|Music didn't keep).+?) (When it's off, .+)$/, (m, a, b) => (fiText(a, true) || a) + " " + (fiText(b, true) || b)],
  [/^Go back to Songster (\S+)\? Your games, names and settings stay, and you can update again later\.$/, (m, v) =>
    "Palataanko Songsterin versioon " + v + "? Pelit, nimet ja asetukset säilyvät, ja voit päivittää myöhemmin uudelleen."],
  [/^(\d+) players are hidden\.$/, (m, n) => n + " pelaajaa on piilotettu."],
  [/^right places, (\d+) of (\d+)$/, (m, a, b) => "oikeita paikkoja, " + a + "/" + b],
  [/^right in a row at best(?:, (\d+) now)?$/, (m, n) => "oikein peräkkäin parhaimmillaan" + (n ? ", nyt " + n : "")],
  [/^wins in a row at best(?:, (\d+) now)?$/, (m, n) => "voittoa peräkkäin parhaimmillaan" + (n ? ", nyt " + n : "")],
  [/^songs named right, of (\d+)$/, (m, n) => "kappaleista nimetty oikein (" + n + " kappaletta)"],
  [/^(\d+) of (\d+)$/, (m, a, b) => a + "/" + b],
  [/^(\d+%) \((\d+) turns?\)$/, (m, p, n) => p + " (" + n + (n === "1" ? " vuoro)" : " vuoroa)")],
  [/^(Lightning|Classic|Points|Score run|Time trial), (\d+) (tiles|songs)((?: \((?:children|film music|stopped)\))*)$/, (m, k, n, u, extra) =>
    ({"Lightning": "Salama", "Classic": "Klassinen", "Points": "Pisteet", "Score run": "Pistejahti", "Time trial": "Aika-ajo"})[k] + ", " + n +
    (u === "tiles" ? " korttia" : " kappaletta") + extra.replace("(children)", "(lapset)").replace("(film music)", "(elokuvamusiikki)").replace("(stopped)", "(keskeytetty)")],
  [/^Strongest: (.+)\. Weakest: (.+)\.$/, (m, a, b) => "Vahvimmat: " + fiPcts(a) + ". Heikoimmat: " + fiPcts(b) + "."],
  [/^(\d+) of (\d+) tiles$/, (m, a, b) => a + "/" + b + " korttia"],
  [/^song (\d+) of (\d+)$/, (m, a, b) => "kappale " + a + "/" + b],
];
/* the rules' differences, "5 tiles and everyone gets equal turns", part by part */
const FI_DIFFERS = {"everyone gets equal turns": "kaikki saavat yhtä monta vuoroa", "others can name the song too": "muutkin voivat nimetä kappaleen",
  "no card at the start": "ei korttia alussa", "1 token at the start": "1 merkki alussa", "no tokens at the start": "ei merkkejä alussa",
  "a token needs the right place too": "merkki vaatii myös oikean paikan", "half a token for one right name": "puolikas merkki yhdestä oikeasta nimestä"};
function fiPcts(text) {  // "1980s (80%) and pop (70%)"
  return text.split(" and ").map(x => x.replace(/^(.+) \((.+)\)$/, (m, k, v) => (fiText(k, true) || k) + " (" + v + ")")).join(" ja ");
}
function fiList(text) {
  return text.split(/, | and /).map(p => FI_DIFFERS[p] || fiText(p, true) || p).reduce((a, p, i, all) => a + (i ? (i === all.length - 1 ? " ja " : ", ") : "") + p, "");
}
/* "Of 20 songs, about 5 pop, 4 rock; by era about 4 from the 1990s ... 6 Finnish." */
function fiMix(rest) {
  const [genres, tail = ""] = rest.split("; by era about ");
  const word = w => w.replace(/^(\d+) (.+)$/, (m, n, k) => n + " " + (fiText(k, true) || k));
  const part = t => t.split(/, | and /).map(word).join(", ");
  let eras = tail, extra = "";
  const cut = tail.indexOf(".");
  if (cut >= 0) { eras = tail.slice(0, cut); extra = tail.slice(cut + 1).trim() }
  eras = eras.split(/, | and /).map(e => e.replace(/^(\d+) from the (\d{4})s$/, "$1 $2-luvulta").replace(/^(\d+) from before (\d+)$/, "$1 ennen vuotta $2")
    .replace(/^(\d+) from (\d{4})-(\d+)$/, "$1 vuosilta $2–$3")).join(", ");
  extra = extra.replace(/(\d+|Hardly any) Finnish\./, (m, n) => (n === "Hardly any" ? "Tuskin yhtään" : n) + " suomalaista.")
    .replace(/No songs in these eras or in your list: (.+)\./, (m, l) => "Näiltä aikakausilta tai listaltasi ei ole kappaleita: " + l.split(/, | and /).map(k => fiText(k, true) || k).join(", ") + ".");
  return "20 kappaleesta noin " + part(genres) + "; aikakausittain noin " + eras + "." + (extra ? " " + extra : "");
}
/* one text in Finnish, or null if there is none */
function fiText(text, inner) {
  const key = text.replace(/\s+/g, " ").trim();
  if (!key) return null;
  if (Object.prototype.hasOwnProperty.call(FI, key)) return FI[key];
  if (!inner && key.includes(" · ")) {  // part by part first: a pattern mustn't swallow the rest
    const parts = key.split(" · "), done = parts.map(p => fiText(p, true));
    return done.some(Boolean) ? parts.map((p, i) => done[i] || p).join(" · ") : null;
  }
  for (const [re, f] of FI_PATTERNS) { const m = key.match(re); if (m) return f(...m) }
  return null;
}
function fiNode(node) {
  if (node.nodeType === 3) {
    const p = node.parentElement;
    if (!p || p.closest(SKIP_FI)) return;
    const t = fiText(node.nodeValue);
    if (t != null && t !== node.nodeValue.trim()) {
      const lead = node.nodeValue.match(/^\s*/)[0], trail = node.nodeValue.match(/\s*$/)[0];
      node.nodeValue = lead + t + trail;
    }
    return;
  }
  if (node.nodeType !== 1 || node.closest(SKIP_FI)) return;
  for (const a of ["placeholder", "aria-label", "title"]) {
    const v = node.getAttribute(a), t = v && fiText(v);
    if (t != null && t !== v) node.setAttribute(a, t);
  }
  const walk = document.createTreeWalker(node, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) fiNode.one(n);
}
fiNode.one = n => {
  if (n.nodeType === 3) return fiNode(n);
  if (n.closest(SKIP_FI)) return;
  for (const a of ["placeholder", "aria-label", "title"]) {
    const v = n.getAttribute(a), t = v && fiText(v);
    if (t != null && t !== v) n.setAttribute(a, t);
  }
};
const fiWatch = new MutationObserver(list => {
  if (LANG !== "fi") return;
  for (const m of list) {
    if (m.type === "characterData") fiNode(m.target);
    else if (m.type === "attributes") fiNode.one(m.target);
    else m.addedNodes.forEach(fiNode);
  }
});
/* the language the main screen chose: the phones follow it */
// the dialogs' texts, which the page translator never sees
const fiConfirm = window.confirm.bind(window);
window.confirm = text => fiConfirm(LANG === "fi" ? fiText(String(text)) || text : text);
function setLang(lang) {
  lang = lang === "fi" ? "fi" : "en";
  if (lang === LANG) return;
  if (LANG === "fi") { location.reload(); return }  // back to English: the page as it was written
  LANG = lang;
  document.documentElement.lang = "fi";
  fiNode(document.body);
  fiWatch.observe(document.body, {subtree: true, childList: true, characterData: true, attributes: true,
                                  attributeFilter: ["placeholder", "aria-label", "title"]});
}

/* ---- talking with the game ---- */
function oops(m) { $("oops").textContent = m; $("oops").hidden = false; clearTimeout(oopsTimer); oopsTimer = setTimeout(() => $("oops").hidden = true, 6000) }
const post = (action, body) => fetch("/api/" + action, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
const keep = b => post("name", b).catch(() => {});
async function REPORT(b) { const d = await send("report", b); if (d) draw(); return d }
async function send(action, body = {}) {
  if (busy) return;
  busy = true;
  try {
    const r = await post(action, G && !["new", "quit"].includes(action) ? {round: G.round, ...body} : body), d = await r.json();
    if (!r.ok) { oops(d.error); return }
    $("oops").hidden = true; take(d); return d;
  } catch (e) { oops("Lost contact with the game. Is Songster still running on the computer?") }
  finally { busy = false }
}
async function act(action, body) { const d = await send(action, body); if (d) draw(); return d }
function take(d) {
  if (d.version !== "@VERSION@") { location.reload(); return }
  S = d.setup; G = d.game; N = d.sound; rev = d.rev; phones = d.phones; gotTime();
  $("devMode").hidden = !d.dev;
  setLang(d.lang);
  document.querySelectorAll(".flag").forEach(f => f.classList.toggle("on", f.dataset.lang === (d.lang || "en")));
}
async function refresh() {
  if (busy) return;
  try {
    const d = await (await fetch("/api/state?rev=" + rev)).json();
    if (updating && lost) {  // back, with the same version: the update didn't happen
      updating = false; newsOpen = false; $("updateNow").disabled = $("notNow").disabled = false;
    }
    lost = false;
    if (busy) return;
    if (!("game" in d)) { if (d.phones !== phones) { phones = d.phones; draw() } return }
    const first = !S;
    take(d);
    if (first) fillSetup();
    draw();
  } catch (e) { if (!lost && !updating && !closed) oops("Lost contact with the game. Is Songster still running on the computer?"); lost = true }
}

/* ---- the start page: names ---- */
for (let i = 0; i < 8; i++) {
  const n = el("input");
  n.type = "text"; n.maxLength = 18; n.placeholder = i < 2 ? "Player or team " + (i + 1) : "Add another";
  n.setAttribute("aria-label", "Player or team " + (i + 1)); $("names").append(n);
}
function trimNames() {
  const all = [...$("names").children];
  let last = 1;
  all.forEach((n, i) => { if (n.value.trim()) last = i + 1 });
  all.forEach((n, i) => n.hidden = i > Math.max(1, last));
}
$("names").oninput = () => { trimNames(); soloHint(); joinedChips() };
/* the lobby: names chosen on phones come into "Who's playing?", and go when the phone leaves */
const fromPhones = new Map();  // name (folded) -> the name box it was put in
function lobbyNames() {
  const joined = ((S.lobby || {}).joined || []), boxes = [...$("names").children], fold = n => n.trim().toLowerCase();
  const now = new Set(joined.map(fold));
  for (const [key, box] of [...fromPhones]) if (!now.has(key)) { if (fold(box.value) === key) box.value = ""; fromPhones.delete(key) }
  for (const name of joined) {
    if (fromPhones.has(fold(name)) || boxes.some(b => fold(b.value) === fold(name))) { fromPhones.set(fold(name), boxes.find(b => fold(b.value) === fold(name)) || fromPhones.get(fold(name))); continue }
    const free = boxes.find(b => !b.value.trim());
    if (free) { free.value = name; fromPhones.set(fold(name), free) }
  }
  trimNames(); soloHint(); joinedChips();
}
function joinedChips() {
  const joined = new Set(((S && S.lobby || {}).joined || []).map(n => n.toLowerCase()));
  const names = [...$("names").children].map(b => b.value.trim()).filter(Boolean);
  $("joinedChips").replaceChildren(...names.map(n => {
    const phone = joined.has(n.toLowerCase()), chip = el("span", "chip" + (phone ? " on" : ""));
    chip.append(noTranslate(el("span", "", n)), el("span", "", phone ? " ✓" : " · plays here"));
    if (phone) chip.append(btn("✕", () => act("lobby_remove", {name: n}), "quiet"));
    return chip;
  }));
}
function soloHint() {  // one name typed: point to the games for one player
  const one = [...$("names").children].filter(n => n.value.trim()).length === 1;
  $("soloHint").hidden = !one || /^(solo|trial),/.test($("goal").value);
}
for (const [id, value] of [["soloRun", "solo,10"], ["soloTrial", "trial,7"]])
  $(id).onclick = () => { $("goal").value = value; modeChanged(); soloHint(); $("goal").focus() };

/* ---- genres and eras: a tick box, a slider and the share it leads to ---- */
const ERA_MIXES = {oldies: [10, 12, 20, 30, 8, 0, 0, 0, 0, 0], "60s70s": [0, 0, 8, 40, 40, 10, 0, 0, 0, 0],
  "80s": [0, 0, 0, 5, 15, 50, 15, 5, 0, 0], "90s": [0, 0, 0, 0, 5, 15, 50, 18, 5, 0],
  "2000s": [0, 0, 0, 0, 0, 5, 18, 50, 18, 5], new: [0, 0, 0, 0, 0, 0, 3, 15, 45, 45]};
function sliders(box, values) {
  box.replaceChildren(...Object.entries(values).map(([k, v]) => {
    const row = el("div", "sl"), tick = el("input"), slide = el("input"), name = el("label");
    tick.type = "checkbox"; tick.checked = v > 0;
    slide.type = "range"; slide.min = 1; slide.max = 60; slide.value = v || S.genres[k] || S.eras[k] || 10; slide.dataset.k = k;
    slide.setAttribute("aria-label", k + ": how much"); slide.disabled = !v;
    name.append(tick, el("span", "", k));
    row.append(name, slide, el("b"));
    return row }));
}
const vals = box => Object.fromEntries([...box.children].map(r =>
  [r.children[1].dataset.k, r.querySelector("[type=checkbox]").checked ? +r.children[1].value : 0]));
let drag = null;  // the values when the slider was grabbed
function moved(box, select, sticky) {
  box.addEventListener("input", e => {
    const row = e.target.closest(".sl"), rows = [...box.children], at = rows.indexOf(row), slide = row.children[1];
    if (e.target.type === "checkbox") slide.disabled = !e.target.checked;
    else if (sticky) {  // the neighbouring eras come along: by half, and those next to them by a quarter
      if (!drag || drag.at !== at) drag = {at, was: rows.map(r => +(r.was ?? r.children[1].value))};
      const step = +slide.value - drag.was[at];
      for (const [far, part] of [[1, .5], [2, .25]]) for (const n of [at - far, at + far])
        if (rows[n] && !rows[n].children[1].disabled)
          rows[n].children[1].value = Math.round(drag.was[n] + step * part);
    }
    $(select).value = "own"; preview();
  });
  box.addEventListener("change", () => { drag = null; remember(box) });
}
const remember = box => { for (const r of box.children) r.was = +r.children[1].value };
moved($("gs"), "mode", false); moved($("es"), "era", true);

const PARTY = {pop: 30, rock: 20, indie: 8, metal: 10, "hip-hop": 8, "soul/funk/disco": 12, electronic: 5, "reggae/reggaeton": 4};
const ANIME = "anime/J-pop";  // not in the default, only in "A bit of everything" and its own mix
const LESS_KNOWN = ["punk", "hip-hop", "electronic", "reggae/reggaeton"];  // genres that #known is about
function setGenres() {
  const [name, times] = $("mode").value.split(","), g = {...S.genres};
  if (name === "all") g[ANIME] = 5;
  if (name === "party") for (const k in g) g[k] = PARTY[k] || 0;
  $("known").value = name === "all" || LESS_KNOWN.includes(name) ? "" : "1";
  if (times) g[name] = Math.min(60, (g[name] || 5) * times);
  sliders($("gs"), g);
}
function setEras() {
  const mix = ERA_MIXES[$("era").value];
  sliders($("es"), Object.fromEntries(Object.entries(S.eras).map(([k, v], i) => [k, mix ? mix[i] : v])));
  remember($("es"));
}
$("era").onchange = () => { if ($("era").value !== "own") setEras(); preview() };

/* what the choices lead to, asked from the game itself */
let previewTimer;
function preview() { clearTimeout(previewTimer); previewTimer = setTimeout(showMix, 200) }
async function showMix() {
  if (special() || G) return;
  let mix;
  try { const r = await post("mix", settings()), d = await r.json(); if (!r.ok) { $("mixInfo").textContent = d.error; return } mix = d.mix } catch (e) { return }
  const share = (part, k) => mix[part][k] || 0;
  for (const [box, part] of [["gs", "genre"], ["es", "era"]]) for (const r of $(box).children)
    r.children[2].textContent = Math.round(100 * share(part, r.children[1].dataset.k)) + "%";
  const none = Object.entries(vals($("gs"))).filter(([k, v]) => v && !share("genre", k)).map(([k]) => k);
  const most = (part, n) => Object.entries(mix[part]).sort((a, b) => b[1] - a[1]).map(([k, v]) => [k, Math.round(20 * v)]).filter(x => x[1]).slice(0, n);
  const says = list => listed(list.map(([k, n]) => n + " " + k));
  $("mixInfo").textContent = !most("genre", 1).length ? "No songs can play with these choices."
    : "Of 20 songs, about " + says(most("genre", 4)) + "; by era about " + says(most("era", 4).map(([k, n]) => [/^\d{4}s$/.test(k) ? "from the " + k : "from " + k.replace("B", "b"), n]))
      + (mix.region.FI ? ". " + (Math.round(20 * mix.region.FI) || "Hardly any") + " Finnish." : ".")
      + (none.length ? " No songs in these eras or in your list: " + listed(none) + "." : "");
  $("mixShort").textContent = $("mixInfo").textContent;
}

/* ---- modes that decide some settings by themselves ---- */
const special = () => ["kids", "film"].includes($("mode").value) ? $("mode").value : "";
const pointsMode = () => /^(points|solo),/.test($("goal").value), soloMode = () => $("goal").value.startsWith("solo,"), trialMode = () => $("goal").value.startsWith("trial,");
let before = null;  // the length and the way of naming, before the children's game changed them
function modeChanged() {
  const m = special(), kids = m === "kids", points = pointsMode();
  const show = (id, on) => $(id).closest("label").hidden = !on;
  if (kids && !before) {
    before = [$("goal").value, $("naming").value];
    if (!before[0].startsWith("lightning")) $("goal").value = "lightning,5";
    $("naming").value = "aloud";
  } else if (!kids && before) { [$("goal").value, $("naming").value] = before; before = null }
  for (const o of $("goal").options) o.disabled = kids && !o.value.startsWith("lightning");
  for (const id of ["region", "level"]) show(id, !m);
  $("fine").hidden = !!m;
  const p = pointsMode();
  const t = trialMode();
  for (const id of ["everyone", "order", "equal", "stealTime", "cards", "tokens", "earn", "partial"]) show(id, !p && !t);
  show("naming", !t);
  for (const o of $("naming").options) o.disabled = p && o.value === "aloud";
  if (p && $("naming").value === "aloud") $("naming").value = "lenient";
  const info = [];
  if (kids) info.push(S.kids + " Finnish children's songs. This game is always Lightning, with 3 or 5 tiles.");
  if (m === "film") info.push("Music from " + S.films + " films. Name the film and its composer; the year is the film's premiere.");
  if (t) info.push("One player against the clock: build a timeline of " + $("goal").value.split(",")[1] + " tiles as fast as you can. Only the place counts; a wrong one costs 20 seconds. The time runs while a song plays, not while it is looked for. Your best times are kept.");
  if (p && soloMode()) info.push("One player: right place 3 points, one place off 1, artist 1, song 1, and for all three right within 15 seconds 2 more (within 30 seconds 1). Answer on this screen or with a phone. Your best scores are kept.");
  else if (p) info.push("Everyone guesses every song at the same time, each with a phone: right place 3 points, one place off 1, artist 1, song 1.");
  $("modeInfo").textContent = info.join(" "); $("modeInfo").hidden = !info.length;
  rulesInfo();
}
/* the rules: what differs from the classic ones, always said in words */
const CLASSIC = {goal: "classic,10", equal: "", everyone: "", cards: "1", tokens: "2", earn: "names", partial: ""};
const DIFFERS = {goal: v => v.split(",")[1] + " tiles", equal: () => "everyone gets equal turns",
  everyone: () => "others can name the song too", cards: () => "no card at the start",
  tokens: v => v === "1" ? "1 token at the start" : "no tokens at the start",
  earn: () => "a token needs the right place too", partial: () => "half a token for one right name"};
document.querySelectorAll("option").forEach(o => o.dataset.en = o.textContent);  // in English, before any translation
let rulesSaid = "Rules: classic";  // in English: summary() builds on it, and the page translates both
function rulesInfo() {
  $("rules").hidden = pointsMode() || trialMode() || special() === "kids";
  const other = Object.keys(CLASSIC).filter(k => $(k).value !== CLASSIC[k]).map(k => DIFFERS[k]($(k).value));
  rulesSaid = other.length ? "Rules: classic, except " + listed(other) : "Rules: classic";
  $("rulesNow").textContent = rulesSaid;
  $("useClassic").disabled = !other.length;
}
/* every setting back to how Songster comes, the classic rules with them: the names stay */
$("defaults").onclick = () => {
  for (const s of document.querySelectorAll("#setup select")) {
    if (["soundPick", "backTo", "fixFrom", "fixInto", "fixRename", "fixHide", "addGenre"].includes(s.id)) continue;
    const first = [...s.options].find(o => o.defaultSelected) || s.options[0];
    if (first) s.value = first.value;
  }
  setGenres(); setEras(); modeChanged(); soloHint(); preview(); summary();
};
$("useClassic").onclick = () => { for (const k in CLASSIC) $(k).value = CLASSIC[k]; modeChanged(); soloHint() };
$("setup").addEventListener("change", rulesInfo);

$("mode").onchange = () => { modeChanged(); if (!special() && $("mode").value !== "own") setGenres(); preview() };
$("goal").onchange = () => { modeChanged(); soloHint() };
$("region").onchange = $("level").onchange = $("known").onchange = $("history").onchange = preview;

const NUMBERS = {turn: "turnTime", steal: "stealTime", tokens: "tokens", cards: "cards", finnish: "region", screens: "screens"};
const TEXTS = ["naming", "earn", "partial", "history", "level", "start", "order", "rising", "phones"];
function settings() {
  const [game, goal] = $("goal").value.split(","), s = {game, goal: +goal, kids: special() === "kids", film: special() === "film",
    teams: [...$("names").children].filter(n => !n.hidden).map(n => n.value), sound: !!$("sound").value,
    equal: !!$("equal").value, everyone: !!$("everyone").value, known: !!$("known").value, genres: vals($("gs")), eras: vals($("es"))};
  for (const k in NUMBERS) s[k] = +$(NUMBERS[k]).value;
  for (const k of TEXTS) s[k] = $(k).value;
  return s;
}
/* the start page as it was in the last game */
function fillSetup() {
  const last = S.last || {}, set = (id, v) => { if ([...$(id).options].some(o => o.value === String(v))) $(id).value = v };
  let teams = last.teams;
  if (!teams) try { teams = JSON.parse(localStorage.songster || localStorage.songGame || "{}").teams } catch (e) {}
  (teams || []).forEach((n, i) => $("names").children[i].value = n);
  setGenres(); setEras();
  if (last.game) {
    for (const k in NUMBERS) set(NUMBERS[k], last[k]);
    for (const k of TEXTS) set(k, last[k]);
    set("goal", last.game + "," + last.goal);
    $("equal").value = last.equal === false ? "" : "1"; $("everyone").value = last.everyone ? "1" : "";
    if (last.kids || last.film) { $("mode").value = last.kids ? "kids" : "film"; if (last.kids) before = ["lightning,5", "lenient"] }
    else {
      const same = (a, b) => Object.keys(b).every(k => (a[k] || 0) === b[k]);
      const was = {...last.genres}, old = !("indie" in was);  // from before indie: it was in rock, and nothing was left out
      const untouched = old && Object.keys(was).every(k => was[k] === (k === ANIME ? 5 : S.genres[k]));  // then the default, as it is now
      if (old) was.indie = Math.round((was.rock || 0) * S.genres.indie / S.genres.rock);
      const mode = untouched ? "" : [...$("mode").options].map(o => o.value).find(v => { if (["own", "kids", "film"].includes(v)) return false;
        $("mode").value = v; setGenres(); return same(was, vals($("gs"))) && !!last.known === !!$("known").value });
      $("mode").value = mode ?? "own";
      if (mode !== undefined) setGenres();
      else { sliders($("gs"), Object.fromEntries(Object.keys(S.genres).map(k => [k, was[k] || 0]))); $("known").value = last.known ? "1" : "" }
      if (!same(last.eras, vals($("es")))) { sliders($("es"), last.eras); remember($("es")); $("era").value = "own" }
    }
  }
  modeChanged(); preview();
}

/* ---- sound, adding artists ---- */
let touched = false;
$("sound").onchange = () => { touched = true; appInfo() };
function appInfo() {  // only when it matters: a game with titles shown needs no player app
  const t = S.trouble, box = $("appInfo");
  box.hidden = !t || !$("sound").value;
  if (box.hidden || box.dataset.t === t.text) return;
  box.dataset.t = t.text; box.replaceChildren(t.text);
  if (t.link) { const a = el("a", "", t.name); a.href = t.link; if (t.link.startsWith("http")) { a.target = "_blank"; a.rel = "noopener" } box.append(" ", a) }
}
const APP_NAMES = {Music: "Apple Music (the Music app)", Spotify: "Spotify (the Spotify app)"};
function soundLine() {  // which music service this computer uses, and whether it's ready
  const apps = S.apps || [S.app], pick = $("soundPick");
  $("soundApp").textContent = "Sound: " + APP_NAMES[S.app];
  $("soundApp").hidden = apps.length > 1;
  $("soundPickBox").hidden = apps.length < 2;
  if (apps.length > 1 && pick.dataset.apps !== apps.join() + S.app) {  // a choice on a Mac with both
    pick.dataset.apps = apps.join() + S.app;
    pick.replaceChildren(...apps.map(a => { const o = el("option", "", APP_NAMES[a]); o.value = a; return o }));
    pick.value = S.app;
  }
  const state = S.message ? S.message : S.trouble ? S.trouble.text
    : S.compat ? "not tested on this computer yet: see below" : !S.clicking ? "only songs in your Music library" : "ready";
  $("soundState").textContent = state;
  $("soundLine").classList.toggle("warn", state !== "ready");
}
function historyLine() {  // Apple Music's listening history: a switch, changed only when pressed
  const h = S.history, line = $("historyLine"), sw = $("historySwitch");
  line.hidden = !h;
  $("listenCloseBox").hidden = !h || h.app !== "Music";   // this computer's choice, in Settings
  if (h && h.app === "Music") $("listenClose").checked = !!h.on_close;
  if (!h) return;
  const spotify = h.app === "Spotify", known = h.state === "on" || h.state === "off";
  sw.hidden = spotify || (!known && !h.busy);   // a switch only when Music's setting is known
  sw.setAttribute("aria-checked", known ? String(h.state === "on") : "mixed");
  sw.querySelector(".swText").textContent = known ? (h.state === "on" ? "On" : "Off") : "";
  sw.disabled = !!h.busy || !h.clicking || !known;
  sw.classList.toggle("busy", !!h.busy);
  $("historyText").textContent = spotify ? "in Spotify: use a Private session" : h.busy ? "hands off the keyboard…"
    : h.error ? "couldn't read · Music > Settings" : !h.clicking ? "Music > Settings" : !known ? "not checked" : "";
  $("historyText").classList.toggle("warn", !!h.error);
  line.title = spotify ? "Songster can't change Spotify's listening history. A Private session keeps what you play out of it: your profile picture in Spotify > Private session."
    : (h.error ? h.error + " " : "") + "When it's off, the songs Songster plays stay out of Recently Played and your recommendations in Apple Music. Changing it opens Music's settings for a few seconds.";
  $("historyCheck").hidden = spotify || !!h.busy || !h.clicking;
}
$("listenClose").onchange = async () => {
  if (!await act("history_close", {on: $("listenClose").checked})) $("listenClose").checked = !!(S.history && S.history.on_close);
};
$("historySwitch").onclick = () => act("history", {do: S.history.state === "on" ? "off" : "on"});
$("askSongs").onclick = async () => {
  $("askInfo").textContent = "";
  if (await act("ask_songs", {artist: $("addArtist").value, title: $("addTitle").value, genre: $("addGenre").value}))
    $("askInfo").textContent = "An email opened with the songs in it: add the address if it's empty, and press Send.";
};
$("historyCheck").onclick = () => act("history", {do: "check"});
$("soundPick").onchange = async () => { if (!await act("sound_app", {app: $("soundPick").value})) $("soundPick").value = S.app };
function helpInfo() {  // the start page's "Help and updates"
  const r = (S.help || {}).report || {};
  $("makeReport").disabled = !!r.busy;
  $("reportInfo").textContent = r.busy ? "Making the report: about 30 seconds." : r.error ? r.error
    : r.zip ? "Your report is ready: " + r.zip : "";
  $("reportDone").hidden = !r.zip || r.busy;
}
let newsOpen = false, updating = false, resultSeen = false, closed = false;
function updateInfo() {
  const u = (S.help || {}).update || {};
  $("checkUpdates").disabled = !!u.checking;
  const older = u.older || [];
  $("backBox").hidden = !older.length || !!u.git;
  if (older.join() !== [...$("backTo").options].map(o => o.value).join())
    $("backTo").replaceChildren(...older.map(v => { const o = document.createElement("option"); o.value = v; o.textContent = "Songster " + v; return o }));
  const res = u.result;
  $("updateResult").hidden = !res || resultSeen;
  $("resultNews").hidden = !res || resultSeen || !(res.news || []).length;
  if (res) {
    $("updateResultText").textContent = res.ok ? "Songster is now " + res.version + "."
      : "The update didn't work, so you still have " + res.version + ". Nothing was lost."
        + (res.crashed ? " (The new version stopped right away.)" : "");
    $("updateReport").hidden = !!res.ok;
    newsLines($("resultNewsList"), res.news);
  }
  $("updateInfo").textContent = u.checking ? "Checking for updates..." : u.error ? u.error
    : u.newest ? "Songster " + u.newest + " is available (you have " + u.have + ")."
    : u.checked ? "Songster " + u.have + " is the newest version." : "";
  $("seeNews").hidden = !u.newest || newsOpen;
  $("newsBox").hidden = !u.newest || !newsOpen;
  if (u.newest) {
    $("newsTitle").textContent = "What's new in Songster " + u.newest;
    newsLines($("newsList"), u.news);
  }
}
function newsLines(list, lines) {  // a changelog's lines: a heading for each version, and its changes
  list.replaceChildren(...(lines || []).map(line => {
    const li = document.createElement("li");
    if (line.startsWith("## ")) { li.className = "head"; li.textContent = line.slice(3) }
    else li.textContent = line.replace(/^- /, "");
    return li;
  }));
}
$("checkUpdates").onclick = () => act("check_updates");
$("updateResultOk").onclick = () => { resultSeen = true; updateInfo() };
$("updateReport").onclick = () => { $("said").value = $("said").value || "The update didn't work."; act("make_report", {said: $("said").value}) };
$("seeNews").onclick = () => { newsOpen = true; $("updateSays").textContent = ""; updateInfo() };
$("notNow").onclick = () => { newsOpen = false; updateInfo() };
$("goBack").onclick = async () => {
  const v = $("backTo").value;
  if (!v || !confirm("Go back to Songster " + v + "? Your games, names and settings stay, and you can update again later.")) return;
  const r = await post("go_back", {version: v}), j = await r.json().catch(() => ({}));
  if (!r.ok) { $("backSays").textContent = j.error || ""; return }
  updating = true;
  $("backSays").textContent = "Going back to " + v + ". This takes about a minute: this page comes back by itself.";
  $("goBack").disabled = true;
};
$("updateNow").onclick = async () => {
  const r = await post("update_now", {}), j = await r.json().catch(() => ({}));
  if (!r.ok) { $("updateSays").textContent = j.error || ""; return }
  updating = true;
  $("updateSays").textContent = "Updating. This takes about a minute: this page comes back by itself.";
  $("updateNow").disabled = $("notNow").disabled = true;
};
function soundTestInfo() {
  const t = (S.help || {}).sound || {};
  $("soundTest").disabled = !!t.busy || !!(G && G.phase !== "won");
  $("soundTestInfo").textContent = t.busy ? "Testing: don't touch the mouse or keyboard." : t.done || t.error || "";
  $("soundList").replaceChildren(...(t.results || []).map(r => {
    const li = document.createElement("li");
    li.textContent = (r.ok ? "✓ " : "✗ ") + r.song + ": " + r.said;
    return li;
  }));
}
$("soundTest").onclick = () => act("sound_test");
$("closeSongster").onclick = async () => {
  if (G && G.phase !== "won" && !confirm("Close Songster? The game is saved, and it continues when Songster starts again.")) return;
  const backOn = S.history && S.history.state === "off" && S.history.on_close && S.history.clicking;
  if (S.history && S.history.state === "off" && !backOn && !confirm("Listening history in Apple Music is still off, so your own listening isn't counted either. Close Songster anyway? (Turn back on is on the start page.)")) return;
  const r = await post("close", {});
  if (!r.ok) { $("closeInfo").textContent = ((await r.json().catch(() => ({}))).error) || ""; return }
  closed = true;
  $("closeSongster").disabled = true;
  $("closeInfo").textContent = backOn ? "Songster turns Apple Music's listening history back on, then closes: hands off the keyboard for a few seconds. You can then close this page."
    : "Songster is closed. You can close this page.";
};
$("makeReport").onclick = () => act("make_report", {said: $("said").value});
$("showReport").onclick = () => act("show_report");
$("emailReport").onclick = () => act("email_report");
function soundInfo() {
  soundLine(); historyLine();
  helpInfo();
  updateInfo();
  soundTestInfo();
  $("build").textContent = $("build2").textContent = "Songster " + S.version;
  $("addInfo").hidden = !S.added.message; $("addInfo").textContent = S.added.message; $("addGo").disabled = S.added.busy;
  let t = S.message;
  if (!t && S.clicking) t = S.app === "Spotify" ? "Any song can play: the game finds it in the Spotify app and starts it. Keep Spotify open and signed in." : "Any song can play: the game finds it in your Music app and clicks Play. Leave the mouse and keyboard alone while it does that.";
  else if (!t) t = S.playable ? S.playable + " songs are in your Music library and can play (" + S.finnish + " Finnish)." : "None of the songs are in your Music library. Start the game with --allow-clicking to play any song, or play with titles shown.";
  $("soundInfo").textContent = (S.compat && S.compat !== t ? S.compat + " " : "") + t + " Using " + S.source + (S.source.startsWith("your") ? " of " + S.songs + " songs." : ".") + (S.facts ? " " + S.facts + " songs have a fact from Wikipedia." : "");
  $("rescan").disabled = S.scanning; $("libRow").hidden = S.clicking;
  joinInfo();
  if (!touched) $("sound").value = S.playable >= 20 ? "1" : "";
  appInfo();
}
$("addGenre").append(...["pop", "rock", "indie", "punk", "metal", "progressive", "jazz", "classical", "hip-hop", "soul/funk/disco", "electronic", "reggae/reggaeton", "anime/J-pop", "iskelmä", "lastenlaulut"].map(g => { const o = el("option", "", g); o.value = g; return o }));
$("addForm").onsubmit = async e => { e.preventDefault();
  if (await act("add", {artist: $("addArtist").value, title: $("addTitle").value, genre: $("addGenre").value})) $("addArtist").value = $("addTitle").value = "" };
$("rescan").onclick = () => act("scan");
$("copy").onclick = async () => {
  const d = await send("list", {...settings(), teams: ["x"]});
  if (!d) return;
  const b = $("listBox"), c = $("copyInfo"), a = el("a", "", "Tune My Music");
  let ok = true;
  b.value = d.list; c.hidden = false;
  try { await navigator.clipboard.writeText(d.list) } catch (e) { ok = false; b.hidden = false }
  a.href = "https://www.tunemymusic.com/transfer/freetext-to-apple-music"; a.target = "_blank"; a.rel = "noopener";
  c.replaceChildren(ok ? d.list.split("\n").length + " songs copied. Paste them into " : "Copy the list below and paste it into ", a, ", which makes an Apple Music playlist from it. Then check your library again.");
};
$("begin").onclick = () => act("new", settings());

/* ---- leaderboard, games and what was played ---- */
function rows(head, lines) {
  const t = el("table");
  for (const [cells, tag] of [[head, "th"], ...lines.map(l => [l, "td"])]) {
    const r = el("tr");
    cells.forEach((c, i) => { const e = el(tag, "", c); r.append(tag === "td" && i === 0 ? noTranslate(e) : e) });  // the first column: names
    t.append(r) }
  return t;
}
const percent = (a, b) => b ? Math.round(100 * a / b) + "%" : "–";
/* A table that is sorted by the heading pressed: the best first, and the other way round when
   pressed again. cols: [heading, value, text?]; a value of null goes last either way. */
const sorts = {};  // table -> {by: heading, down}
function sortable(name, cols, lines, redraw) {
  const s = sorts[name], col = s && cols.find(c => c[0] === s.by);
  if (col) lines = [...lines].sort((x, y) => {
    const a = col[1](x), b = col[1](y);
    if (a == null || b == null) return (a == null) - (b == null);
    return (typeof a === "string" ? a.localeCompare(b) : a - b) * (s.down ? -1 : 1);
  });
  const t = rows(cols.map(() => ""), lines.map(l => cols.map(c => (c[2] || c[1])(l))));
  t.querySelectorAll("th").forEach((th, i) => {
    const [head, value] = cols[i], on = col === cols[i];
    if (on) th.setAttribute("aria-sort", s.down ? "descending" : "ascending");
    th.append(btn(head + (on ? s.down ? " ▼" : " ▲" : ""), () => {
      sorts[name] = {by: head, down: on ? !s.down : !lines.some(l => typeof value(l) === "string")};
      const box = t.parentNode;
      redraw();
      const again = box && box.querySelectorAll("th button")[i];
      if (again) again.focus();
    }));
  });
  return t;
}
// the hit rate sorts by its percentage; an equal one puts more turns first. The turns have their own column
const rate = p => p.turns ? p.placed / p.turns + p.turns * 1e-9 : null;
const rateText = p => percent(p.placed, p.turns);
const boardColumns = () => [["Name", p => p.name], ["Wins", p => p.wins], ["Games", p => p.games],
  ...S.board.stopped ? [["Unfinished", p => p.stopped, p => p.stopped || ""]] : [], ["Turns", p => p.turns], ["Right place", rate, rateText],
  ["Songs named", p => p.named], ["Steals", p => p.stolen], ["Knew on others' turns", p => p.knew]];
const board = () => rows(boardColumns().map(c => c[0]), S.board.rows.map(p => boardColumns().map(c => (c[2] || c[1])(p))));
const FEW = 10;  // turns: with fewer, a hit rate says little; the leaderboard can leave those players out
const fewOff = () => { try { return localStorage.songsterFewTurns === "1" } catch (e) { return false } };
function sortedBoard() {
  const all = S.board.rows, shown = fewOff() ? all.filter(p => p.turns >= FEW) : all, gone = all.length - shown.length;
  $("fewTurns").checked = fewOff();
  $("fewHidden").hidden = !gone;
  $("fewHidden").textContent = gone === 1 ? "1 player is hidden." : gone + " players are hidden.";
  $("board").replaceChildren(sortable("board", boardColumns(), shown, sortedBoard));
}
$("fewTurns").onchange = () => { try { localStorage.songsterFewTurns = $("fewTurns").checked ? "1" : "" } catch (e) {} sortedBoard() };
let shownFor = null, everyGame = false, namesFor = null, soloGap = {round: null, gap: null};
function showNames() {
  const b = S.board, names = b.rows.map(p => p.name).sort((x, y) => x.localeCompare(y));
  const now = JSON.stringify([names, b.hidden, b.merged]);
  if (namesFor === now) return;  // a choice being made stays
  namesFor = now;
  for (const id of ["fixFrom", "fixInto", "fixRename", "fixHide"]) {
    const none = el("option", "", "Choose a name"); none.value = "";
    $(id).replaceChildren(none, ...names.map(n => { const o = el("option", "", n); o.value = n; return o }));
  }
  const undo = (text, name, label) => { const li = el("li", "", text + " "); li.append(btn(label, () => act("names", {restore: name}), "quiet")); return li };
  $("fixList").replaceChildren(...b.merged.map(([old, now]) => undo(old + " is shown as " + now + ".", old, "Undo")),
    ...b.hidden.map(n => undo(n + " is hidden.", n, "Show again")));
}
$("fixMerge").onclick = () => act("names", {merge: $("fixFrom").value, into: $("fixInto").value});
$("fixHideBtn").onclick = () => act("names", {hide: $("fixHide").value});
$("fixRenameBtn").onclick = async () => { if (await act("names", {rename: $("fixRename").value, to: $("fixTo").value})) $("fixTo").value = "" };
async function showStatistics() {
  $("boardBox").hidden = !S.board.games && !S.board.solo.length && !S.board.hidden.length && !S.board.merged.length;
  showNames();
  const lengths = [...new Set(S.board.solo.flatMap(r => Object.keys(r.best)))].sort((a, b) => a - b);
  $("soloBox").hidden = !S.board.solo.length;
  const tiles = [...new Set(S.board.solo.flatMap(r => Object.keys(r.trial || {})))].sort((a, b) => a - b);
  const runs = n => " (" + n + (n === 1 ? " run)" : " runs)");
  $("soloBoard").replaceChildren(rows(["Name", ...lengths.map(n => n + " songs"), ...tiles.map(n => n + " tiles")], S.board.solo.map(r => [r.name,
    ...lengths.map(n => r.best[n] ? r.best[n].points + runs(r.best[n].runs) : ""),
    ...tiles.map(n => r.trial && r.trial[n] ? minutes(r.trial[n].seconds) + runs(r.trial[n].runs) : "")])));
  $("board").hidden = !S.board.games;
  if (!S.board.games) return;
  sortedBoard();
  const now = S.board.games + "/" + everyGame;
  if (shownFor === now) return;
  shownFor = now;
  let d;
  try { d = await (await fetch("/api/statistics")).json() } catch (e) { shownFor = null; return }
  $("games").replaceChildren(rows(["Date", "Start", "Length", "Game", "Songs", "Result"], d.games.slice(0, everyGame ? 1e4 : 8).map(g =>
    [g.date, g.start, g.minutes == null ? "" : g.minutes + " min", g.kind, g.songs || "", (g.stopped ? "Not finished: " : "") + g.players.map(p => p.name + " " + p.score).join(", ")])));
  $("allGames").hidden = everyGame || d.games.length <= 8;
  $("waitInfo").textContent = d.wait == null ? "" : " Songs have started in " + d.wait + " s on average.";
  $("mixBox").hidden = !d.mix.songs;
  if (d.mix.songs) {
    $("playedInfo").textContent = d.mix.songs + " songs in games with known settings. Yellow: played. Grey: what the settings aimed at.";
    $("played").replaceChildren(...["genre", "era"].map(part => bars(d.mix.rows[part], d.mix.songs)));
  }
}
function bars(list, songs) {
  const box = el("div"), most = Math.max(1, ...list.flatMap(r => [r[1], r[2]]));
  for (const [name, chosen, played] of list) {
    const r = el("div", "pair"), b = el("div", "bars");
    for (const [n, cls] of [[played, "did"], [chosen, "aim"]]) { const x = el("i", cls); x.style.width = 100 * n / most + "%"; b.append(x) }
    r.append(el("span", "", name), b, el("b", "", played + " / " + Math.round(chosen)));
    r.title = name + ": " + played + " played, " + chosen + " expected of " + songs;
    box.append(r);
  }
  return box;
}
$("allGames").onclick = () => { everyGame = true; showStatistics() };

/* ---- each player's statistics ---- */
let people = [];
async function showPlayers() {
  try { people = (await (await fetch("/api/statistics")).json()).players || [] } catch (e) { return }
  const before = $("statWho").value;
  $("statWho").replaceChildren(...people.map(p => { const o = el("option", "", p.name); o.value = p.name; return o }));
  if (people.some(p => p.name === before)) $("statWho").value = before;
  $("statNone").hidden = !!people.length;
  $("statWho").hidden = !people.length;
  drawPlayer();
}
function drawPlayer() {
  const p = people.find(x => x.name === $("statWho").value), box = $("statBox");
  if (!p) return box.replaceChildren();
  const fact = (big, text) => { const d = el("div"); d.append(el("b", "", big), text); return d };
  const facts = el("div", "facts"), part = (title, list) => {
    const d = el("div");
    d.append(el("h2", "", title), ...list.map(([name, right, of]) => {
      const r = el("div", "pair"), b = el("div", "bars"), x = el("i", "did");
      x.style.width = 100 * right / of + "%"; b.append(x);
      r.append(el("span", "", name), b, el("b", "", right + " / " + of + " · " + percent(right, of)));
      return r;
    }));
    return d;
  };
  if (p.turns) facts.append(fact(percent(p.placed, p.turns), "right places, " + p.placed + " of " + p.turns),
    fact(p.best_run, "right in a row at best" + (p.run > 1 ? ", " + p.run + " now" : "")));
  if (p.games) facts.append(fact(p.wins + " of " + p.games, "games won"),
    fact(p.best_wins, "wins in a row at best" + (p.wins_run > 1 ? ", " + p.wins_run + " now" : "")));
  const [songs, artists, titles] = p.naming, [tried, stolen] = p.steals;
  if (songs) facts.append(fact(percent(artists, songs), "artists named right"), fact(percent(titles, songs), "songs named right, of " + songs));
  if (tried) facts.append(fact(stolen + " of " + tried, "steals right"));
  const names = list => list.map(r => r[0] + " (" + percent(r[1], r[2]) + ")").join(" and ");
  box.replaceChildren(facts);
  if (p.strong.length) box.append(el("p", "", "Strongest: " + names(p.strong) + ". Weakest: " + names(p.weak) + "."));
  if (p.turns) { const two = el("div", "sliders"); two.append(part("Decades", p.eras), part("Genres", p.genres)); box.append(two) }
  if (p.against.length) {
    const t = el("div", "board");
    const draw = () => t.replaceChildren(sortable("against", [["Against", a => a[0]], ["Games", a => a[1]], ["Ahead", a => a[2]], ["Behind", a => a[3]], ["Level", a => a[4]]], p.against, draw));
    draw();
    box.append(el("h2", "", "Head to head"), t);
  }
}
$("statWho").onchange = drawPlayer;

/* ---- the table ---- */
const sound = what => act("sound", {do: what});
function play() { if (G && G.settings.sound) sound(N.state === "playing" ? "pause" : "play") }
$("closeJoin").onclick = () => $("join").hidden = true;
function phoneList() {  /* who plays with a phone; a lost phone's name can be freed here */
  const list = $("phoneList"), own = G && (G.settings.phones || "own") === "own";
  list.hidden = !own;
  if (!own) return;
  list.replaceChildren(...G.teams.map((t, i) => {
    const has = (G.with_phone || []).includes(i), row = el("p", "", t.name + ": " + (has ? "plays with a phone " : "no phone, plays here "));
    if (has) row.append(btn("Phone lost? Free the name", () => act("free_phone", {team: t.name}), "quiet"));
    return row;
  }));
}
const missedBox = $("missed");
function cardEl(c, isNew) {
  const e = el("div", "card" + (isNew ? " new" : ""));
  e.style.setProperty("--c", col(c.year)); e.append(el("b", "", c.year), el("span", "", c.title), el("small", "", c.artist));
  e.title = c.artist + " – " + c.title;
  return e;
}
/* the main screen is the phone of whoever has none: on their turn it asks for the names */
const hostPlays = () => !!G && !isPoints() && (G.settings.phones || "own") === "own" && G.turn != null
  && !(G.with_phone || []).includes(G.turn);
/* ---- the start page's menu and panels ---- */
function openPanel(id) { closeMenu(); $(id).hidden = false; if (id === "boardPanel") showStatistics(); if (id === "statsPanel") showPlayers(); if (id === "libPanel") loadLibrary() }
/* ---- Songs and library: every song the game can draw, searched (only the main screen reads it) ---- */
const LIB = {rows: [], shown: 50, sort: [1, 1], eras: new Set(), now: 0};
const LIB_FROM = {list: "the big list", built: "built in", added: "added by you"};
const libEra = y => y < 1950 ? "Older" : Math.floor(y / 10) * 10 + "s";
const libFold = t => String(t).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
async function loadLibrary() {
  let d;
  try { d = await (await fetch("/api/songs")).json() } catch (e) { return }
  LIB.rows = d.rows; LIB.now = d.now;
  $("libCounts").textContent = d.songs + " songs can come up in games · " + d.finnish + " Finnish · " + d.added + " added by you";
  const genres = [...new Set(d.rows.map(r => r[4]))].sort(), pick = $("libGenre"), was = pick.value;
  pick.replaceChildren(pick.options[0], ...genres.map(g => { const o = el("option", "", g); o.value = g; return o }));
  pick.value = was;
  if (!$("libEras").children.length) $("libEras").append(...["Older", "1950s", "1960s", "1970s", "1980s", "1990s", "2000s", "2010s", "2020s"].map(e => {
    const b = btn(e, () => { LIB.eras.has(e) ? LIB.eras.delete(e) : LIB.eras.add(e); b.setAttribute("aria-pressed", LIB.eras.has(e)); LIB.shown = 50; libDraw() });
    b.setAttribute("aria-pressed", "false"); return b }));
  libDraw();
}
function libHeard(t) {
  if (!t) return "never";
  const days = Math.floor((LIB.now - t) / 86400);
  return days < 1 ? "today" : days < 2 ? "yesterday" : days < 14 ? days + " days ago" : new Date(t * 1000).toLocaleDateString();
}
function libMatches(r) {
  const words = libFold($("libQ").value.trim()).split(/\s+/).filter(Boolean), from = $("libFrom").value;
  if (words.length && !words.every(w => libFold(r[1] + " " + r[2] + " " + r[3]).includes(w))) return false;
  if (LIB.eras.size && !LIB.eras.has(libEra(r[1]))) return false;
  if ($("libGenre").value && r[4] !== $("libGenre").value) return false;
  if ($("libRegion").value && r[5] !== $("libRegion").value) return false;
  if (from === "out") return r[8] === "out";
  return !from || r[6] === from;
}
function libDraw() {
  const [k, dir] = LIB.sort, list = LIB.rows.filter(libMatches).sort((a, b) =>
    (typeof a[k] === "number" ? a[k] - b[k] : String(a[k]).localeCompare(String(b[k]))) * dir || a[1] - b[1]);
  $("libFound").textContent = list.length === 1 ? "1 song" : list.length + " songs" + (list.length > LIB.shown ? ", the first " + LIB.shown + " shown" : "");
  $("libRows").replaceChildren(...list.slice(0, LIB.shown).map(r => {
    const tr = el("tr", r[8] === "out" ? "out" : ""), cell = (cls, ...kids) => { const td = el("td", cls); td.append(...kids); return td };
    const who = noTranslate(btn(r[3], () => { $("libQ").value = r[3]; LIB.shown = 50; libDraw() }, "who"));
    const tag = el("span", "src " + (r[8] || r[6]), r[8] === "out" ? "left out" : r[8] === "missing" ? "not found in Music" : LIB_FROM[r[6]] || r[6]);
    if (r[9]) tag.title = r[9];
    const act_ = r[6] === "added" ? btn("Remove", async () => { if (confirm("Remove " + r[2] + " by " + r[3] + " from this computer's songs?") && await act("remove_song", {id: r[0]})) loadLibrary() }, "quiet")
      : btn(r[8] === "out" ? "Put back" : "Leave out", async () => { if (await act("leave_out", {id: r[0], out: r[8] !== "out"})) loadLibrary() }, "quiet");
    tr.append(cell("y", String(r[1])), noTranslate(cell("s", r[2])), noTranslate(cell("a", who)), cell("g", r[4] + (r[5] === "FI" ? " · Finnish" : "")),
      cell("w", tag), cell("h", libHeard(r[7])), cell("act", act_));
    return tr;
  }));
  $("libMoreRow").hidden = list.length <= LIB.shown;
  document.querySelectorAll("#libPanel th[data-k]").forEach(th => {
    th.setAttribute("aria-sort", +th.dataset.k === k ? (dir > 0 ? "ascending" : "descending") : "none");
    th.classList.toggle("on", +th.dataset.k === k);
  });
}
document.querySelectorAll("#libPanel th[data-k]").forEach(th => th.onclick = () => { const k = +th.dataset.k; LIB.sort = [k, LIB.sort[0] === k ? -LIB.sort[1] : 1]; libDraw() });
$("libQ").oninput = $("libGenre").onchange = $("libRegion").onchange = $("libFrom").onchange = () => { LIB.shown = 50; libDraw() };
$("libMore").onclick = () => { LIB.shown += 50; libDraw() };
$("libClear").onclick = () => { $("libQ").value = ""; $("libGenre").value = $("libRegion").value = $("libFrom").value = ""; LIB.eras.clear();
  document.querySelectorAll("#libEras button").forEach(b => b.setAttribute("aria-pressed", "false")); LIB.shown = 50; libDraw() };
function closeMenu() { $("menu").hidden = true; $("menuBtn").setAttribute("aria-expanded", "false") }
$("menuBtn").onclick = e => { e.stopPropagation(); const open = $("menu").hidden; $("menu").hidden = !open; $("menuBtn").setAttribute("aria-expanded", String(open)) };
document.addEventListener("click", e => { if (!$("menu").hidden && !$("menu").contains(e.target)) closeMenu() });
document.querySelectorAll("[data-open]").forEach(b => b.onclick = () => openPanel(b.dataset.open));
$("menuHelp").addEventListener("click", () => { newsOpen = true; $("updateSays").textContent = ""; updateInfo() });  // a new version's notes are open right away
document.querySelectorAll(".shade").forEach(s => {
  s.addEventListener("click", e => { if (e.target === s || e.target.hasAttribute("data-close")) { s.hidden = true; if (s.id === "settingsPanel") summary() } });
});
document.addEventListener("keydown", e => { if (e.key === "Escape") { closeMenu(); document.querySelectorAll(".shade").forEach(s => { if (!s.hidden) { s.hidden = true; summary() } }) } });
$("changeSettings").onclick = () => openPanel("settingsPanel");
/* the language: the flags on the start page and in the game; the phones follow */
document.querySelectorAll(".flag").forEach(f => f.onclick = () => { if (f.dataset.lang !== LANG) act("language", {lang: f.dataset.lang}) });
document.querySelectorAll("[data-tab]").forEach(b => b.onclick = () => {
  document.querySelectorAll("#settingsPanel .tab").forEach((t, i) => t.hidden = i !== +b.dataset.tab);
  document.querySelectorAll("[data-tab]").forEach(x => x.classList.toggle("on", x === b));
});
/* the rules and songs in one line: what "Change" opens */
function summary() {
  const text = id => { const o = $(id).selectedOptions[0]; return o ? (o.dataset.en || o.textContent).replace(/ \(classic rules\)/, "") : "" };
  const rules = [rulesSaid.replace(/^Rules: /, ""), text("tokens") + " tokens", text("turnTime") + " per turn",
    $("stealTime").value === "0" ? "steals without a time limit" : "steals " + text("stealTime")];
  const songs = [text("level").toLowerCase(), text("rising").toLowerCase(), text("phones").toLowerCase() === "each player has their own" ? "each player has their own phone" : "one phone passed around",
    $("sound").value ? "" : "titles shown, no sound"].filter(Boolean);
  $("summary").replaceChildren(el("b", "", "Rules: "), rules.join(" · "), el("br"), el("b", "", "Songs: "), songs.join(" · "));
  $("mixShort").textContent = $("mixInfo").textContent;
}
function savedList() {  /* games put aside with "Save it for later" */
  const saved = S.saved || [];
  $("savedBox").hidden = !saved.length;
  $("savedList").replaceChildren(...saved.map(g => {
    const row = el("div", "saved"), when = new Date(g.saved * 1000);
    row.append(el("span", "", g.players.join(", ") + " · " + g.how_far + " · " + when.toLocaleDateString() + " " + when.toTimeString().slice(0, 5)),
      btn("Continue", () => act("continue_game", {id: g.id}), "key"),
      btn("Delete", () => { if (confirm("Delete this saved game? It won't be counted.")) act("delete_saved", {id: g.id}) }, "quiet"));
    return row;
  }));
}
function boardMini() {  /* the leaderboard, short: the full tables open from it */
  const rows = (S.board && S.board.rows || []).slice(0, 5), box = $("boardMini");
  if (!rows.length) return box.replaceChildren();
  const t = el("table");
  for (const p of rows) { const r = el("tr"); r.append(noTranslate(el("td", "", p.name)), el("td", "", p.wins + (p.wins === 1 ? " win" : " wins") + " · " + p.games + " games")); t.append(r) }
  box.replaceChildren(el("h2", "", "Leaderboard"), t, btn("All games, tokens and hits", () => openPanel("boardPanel"), "quiet"));
}
let resultShown = false;
function menuDot() {
  const res = ((S.help || {}).update || {}).result;
  if (res && !resultShown) { resultShown = true; openPanel("helpPanel") }  // how the last update went: shown once
  const u = (S.help || {}).update || {};
  $("menuDot").hidden = $("menuNew").hidden = !u.newest;
  $("menuNew").textContent = u.newest ? "● " + u.newest + " is out" : "";
}
let shownJoin = null;
function joinInfo() {  /* the QR code follows the computer's address, e.g. after joining a Wi-Fi */
  if (!S || !S.join || S.join.url === shownJoin) return;
  shownJoin = S.join.url;
  $("qr1").innerHTML = $("qr2").innerHTML = S.join.qr; $("link").textContent = $("link2").textContent = S.join.url;
  for (const id of ["offline1", "offline2"]) $(id).hidden = !S.join.offline;
}
function draw() {
  joinInfo();
  if (G && !$("join").hidden) phoneList();
  $("setup").hidden = !!G; $("table").hidden = !G;
  $("build2").textContent = "Songster " + S.version;
  if (G) { if (open_() || !stealer) stealer = isPoints() || G.phase !== "steal" || !G.thieves.includes(stealer) ? null : stealer; $("missed").hidden = true }
  nameForm((!phones || hostPlays()) && (!G || !isPoints() || (G.settings.solo && G.phase === "guess"))); pausedBox();
  if (!G) { lobbyNames(); soundInfo(); showStatistics(); boardMini(); savedList(); menuDot(); summary(); return }
  if (isPoints()) drawPoints(); else drawTurn();
  tick();
}
function stageSound(box, buttons) {  // the record, its state and the buttons beside the main one
  const on = N.state === "playing", wait = N.state === "searching", bad = N.state === "error", d = withId(btn("", play, on ? "go" : wait ? "wait" : ""), "disc");
  d.setAttribute("aria-label", on ? "Pause" : "Play");
  box.append(d, withId(el("p", bad ? "bad" : "", wait ? "Finding the next song..." : bad ? N.message + " Press play to try again." : ""), "note"));
  const sides = [btn("From the start", () => sound("restart")), btn("Jump ahead 30 s", () => sound("ahead"))];
  if (wait || G.phase === "steal") sides.forEach(b => b.style.visibility = "hidden");
  buttons.unshift(sides[0]); buttons.push(sides[1]);
}
function rowOf(buttons, id) { const r = el("div", "row"); r.append(...buttons); if (id) r.id = id; return r }
const endButtons = () => [btn("Rematch", () => act("rematch"), "key"), btn("New game", () => act("quit"))];
function answerHead(box) { const s = G.song, m = flipNow ? " rise" : "";
  box.append(el("div", "big" + (flipNow ? " flip" : ""), s.year), el("div", "name" + m, s.title), el("div", "by" + m, s.artist + " · " + s.genre + (s.anime ? " · " + s.anime : ""))) }
/* the reveal moves once: the year turns over, a right card lands, a wrong place shakes, counts bump */
let flipNow = false, flipShown = "", countsWere = {};
function revealMoves() {
  const key = G.phase === "revealed" || G.phase === "won" ? [G.began, G.round, G.song && G.song.id, !!(G.result && G.result.awarded)].join(":") : "";
  flipNow = !!key && key !== flipShown;
  if (key) flipShown = key;
  const before = countsWere;
  countsWere = {key, teams: G.teams.map(t => [t.cards.length, t.tokens, t.half || 0])};
  return i => flipNow && before.teams && before.teams[i] ? before.teams[i] : null;  // a team's counts before this reveal
}
function footer(...buttons) {
  $("fl").replaceChildren(btn("Phones", () => { $("join").hidden = false; phoneList() }, "quiet"),
    ...(G.phase === "won" ? [] : [btn("Pause", () => act("freeze"), "quiet")]), ...buttons,
    ...(open_() ? [] : [btn("Report this song", openReport, "quiet")]));
}
const swapButton = () => btn("Doesn't play: swap it", () => act("swap"), "quiet");

function drawTurn() {
  const T = G.teams[G.turn], guess = G.phase === "guess", steal = G.phase === "steal", s = G.song, box = el("div"), was = revealMoves();
  $("teams").replaceChildren(...G.teams.map((t, i) => {
    const e = el("div", "team" + (i === G.turn ? " on" : "")), n = el("div", "n"), b = el("b", "", t.cards.length), at = G.places.indexOf(i), w = was(i);
    b.append(el("small", "", "/" + G.settings.goal)); n.append(noTranslate(el("span", "", t.name)), b);
    if (w && w[0] !== t.cards.length) b.classList.add("bump");
    const tok = G.settings.trial ? el("div", "tok", trialTime()) : at >= 0 ? el("div", "tok", ord(at + 1) + " place") : tokens(t);
    if (w && (w[1] !== t.tokens || w[2] !== (t.half || 0)) && tok.firstChild) tok.firstChild.classList.add("bump");
    e.append(n, tok);
    if (G.teams.length > 1) e.append(el("div", "yrs", t.cards.map(c => c.year).join("  ")));
    return e }));
  if (guess || steal) {
    box.append(withId(el("p", "", own(T.name) + " turn"), "turn"));
    if (!G.settings.sound) box.append(el("div", "name", s.title), el("div", "by", s.artist));
    box.append(withId(el("p", "", stealer != null ? G.teams[stealer].name + ": where does it really go?" : steal ? G.gap == null ? "Time's up! Anyone stealing?" : "Anyone stealing?"
      : T.cards.length ? "Where does this song go?" : "Your first tile"), "ask"), withId(el("div", "clock"), "time"));
    const main = steal ? btn("Reveal now", () => act("reveal"), "key") : btn("Lock in", () => act("lock", typed()), "key"), buttons = [main];
    main.disabled = guess && G.gap == null;
    if (G.settings.sound) stageSound(box, buttons);
    box.append(rowOf(buttons));
    if (roundNews()) box.append(el("p", "news", roundNews()));
  } else {
    const w = G.result.winner, won = G.phase === "won";
    answerHead(box);
    box.append(el("p", "say " + (w != null ? "good" : "no"), verdict("Right! " + T.name + " keeps the card.")));
    if (G.result.awarded) box.append(withId(el("p", "news", "The players counted the place as right."), "awarded"));
    const award = !G.result.bought && (!G.result.right || G.result.awarded)  // the players agree it was close enough
      ? [withId(btn(G.result.awarded ? "Undo: the place was wrong" : "Count the place as right", () => act("award")), "award")] : [];
    if (roundNews()) box.append(el("p", "news", roundNews()));
    box.append(namingResult());
    if (won && G.can_go_on) box.append(withId(el("p", "", "Do you want to continue with the remaining players?"), "goOnAsk"),
      rowOf([btn("Continue: play for " + nextPlace() + " place", () => act("go_on"), "key"), btn("Rematch", () => act("rematch")), btn("End here", () => act("quit")), ...award]));
    else if (won) {
      if (G.teams.length > 2) box.append(withId(el("p", "", order()), "places"));
      const b = withId(el("div", "board"), "wonBoard"); b.append(board());
      box.append(b, rowOf([...endButtons(), ...award]));
    } else {
      const extra = bonuses().map(([text, body, on]) => { const b = btn(text, () => act("bonus", body));
        b.setAttribute("aria-pressed", on); if (on) b.style.borderColor = "var(--good)"; return b });
      box.append(rowOf([...extra, ...award, btn("Next song", () => act("next"), "key")]));
    }
  }
  $("stage").replaceChildren(box, open_() ? "" : factBox(), missedBox);
  drawLine(T);
  drawMissed(T);
  const many = steal && G.thieves.length > 4;  // then the price is said once, and the buttons fit one row
  $("steal").replaceChildren(...many ? [el("span", "", "Who steals? 1 token each:")] : [], ...(steal ? G.thieves : []).map(i => { const t = G.teams[i];
    return G.steals.some(x => x.team === i) ? btn("Cancel " + own(t.name) + " steal", () => act("unsteal", {team: i}))
      : btn(stealer === i ? t.name + ": click a place" : G.passed.includes(i) ? t.name + " doesn't steal" : many ? t.name : t.name + " steals (1 token)", () => { stealer = stealer === i ? null : i; draw() }, stealer === i ? "on" : "") }));
  const skip = btn("Skip song (1 token)", () => act("skip"), "quiet");
  skip.disabled = T.tokens < 1;
  footer(...(guess ? [...G.settings.trial ? [] : [skip], swapButton(), ...(T.tokens > 2 ? [btn("Buy this tile (3 tokens)", () => act("buy"), "quiet")] : [])] : []));
}
function drawLine(T) {
  const items = [], open = open_(), steal = G.phase === "steal", s = G.song, cards = open ? T.cards : T.cards.filter(c => c.id !== s.id || !G.result.right);
  $("lineName").textContent = own(T.name) + " timeline";
  for (let i = 0; i <= cards.length; i++) {
    const mine = G.gap === i, thief = G.steals.find(x => x.gap === i), wins = thief && G.result && G.result.winner === thief.team;
    if (open) {
      const g = btn("", () => act("place", stealer != null ? {gap: i, team: stealer} : {gap: i}).then(d => { if (d && stealer != null) { stealer = null; draw() } }), "gap" + (mine ? " me" : thief ? " st" : ""));
      g.setAttribute("aria-label", !cards.length ? "First tile" : i === 0 ? "Before " + cards[0].year : i === cards.length ? "After " + cards[i - 1].year : "Between " + cards[i - 1].year + " and " + cards[i].year);
      if (mine || thief) g.append("?", el("em", "", mine ? cards.length ? T.name : "First tile" : G.teams[thief.team].name)); else g.append("+");
      g.disabled = steal && (mine || stealer == null || !!(thief && thief.team !== stealer));
      if (mine || thief) g.style.opacity = 1;
      items.push(g);
    } else if (mine && G.result.right) { const c = cardEl(s, true); if (flipNow) c.classList.add("arrive"); items.push(c) }
    else if (mine || thief) {
      const g = el("div", "gap " + (mine ? "me" : "st") + (wins ? " right" : "") + (flipNow && !wins ? " miss" : ""));
      g.style.borderRadius = "10px"; g.append(wins ? "✓" : "✕", el("em", "", mine ? T.name : G.teams[thief.team].name));
      items.push(g);
    }
    if (i < cards.length) items.push(cardEl(cards[i]));
  }
  $("line").replaceChildren(...items);
  $("line").classList.toggle("many", cards.length > 7);
}
function drawMissed(T) {
  const all = T.missed || [];
  missedBox.hidden = !all.length;
  missedBox.replaceChildren(el("b", "", "Missed (" + all.length + ")"), ...all.slice(-8).reverse().map(m => {
    const r = el("div"); r.append(el("i", "", m.year), m.title + " – " + m.artist);
    r.title = m.artist + " – " + m.title + (m.stolen ? " (stolen by " + m.stolen + ")" : "");
    return r }));
}

/* points mode: one shared timeline, answers from the phones */
function drawPoints() {
  const open = G.phase === "guess", s = G.song, box = el("div");
  $("teams").replaceChildren(...G.teams.map((t, i) => {
    const e = el("div", "team" + (open && G.locked[i] ? " on" : "")), n = el("div", "n");
    n.append(noTranslate(el("span", "", t.name)), el("b", "", t.points));
    e.append(n, el("div", "tok", open ? G.locked[i] ? "✓ Ready" : "Thinking..." : "+" + G.scores[i].points));
    return e }));
  if (open) {
    box.append(withId(el("p", "", "Song " + G.number + " of " + G.settings.goal), "turn"));
    if (!G.settings.sound) box.append(el("div", "name", s.title), el("div", "by", s.artist));
    box.append(withId(el("p", "", "Where does this song go?"), "ask"), withId(el("div", "clock"), "time"));
    const here = G.settings.solo && !phones, mine = soloGap.round === G.round ? soloGap.gap : null;
    const buttons = here ? [G.locked[0] ? btn("Change my answer", () => act("unlock", {team: 0}))
      : btn("Lock in", () => act("lock", {team: 0, ...typed()}), "key")] : [btn("Reveal now", () => act("reveal"), "key")];
    if (here && !G.locked[0]) buttons[0].disabled = mine == null;
    if (G.settings.sound) stageSound(box, buttons);
    box.append(rowOf(buttons));
    if (here) box.append(el("p", "news", "Tap a place on the timeline, type the artist and the song, and lock in. All three right within 15 seconds: 2 more points, within 30: 1."));
    else if (!phones) box.append(el("p", "news", "Everyone answers with a phone: press Phones and scan the code."));
  } else {
    answerHead(box);
    if (G.phase === "won") box.append(el("p", "say good", winners()));
    box.append(scoreTable(), rowOf(G.phase === "won" ? endButtons() : [btn("Next song", () => act("next"), "key")]));
  }
  $("stage").replaceChildren(box, open ? "" : factBox());
  $("lineName").textContent = "The timeline";
  const here = open && G.settings.solo && !phones, at = soloGap.round === G.round ? soloGap.gap : null;
  const spot = i => {  // a solo player on this screen places the song here
    const g = btn(at === i ? "?" : "+", () => act("place", {team: 0, gap: i}).then(d => { if (d) { soloGap = {round: G.round, gap: i}; draw() } }), "gap" + (at === i ? " me" : ""));
    g.setAttribute("aria-label", !G.line.length ? "First tile" : i === 0 ? "Before " + G.line[0].year : i === G.line.length ? "After " + G.line[i - 1].year : "Between " + G.line[i - 1].year + " and " + G.line[i].year);
    g.disabled = !!G.locked[0]; if (at === i) g.style.opacity = 1;
    return g;
  };
  const items = [];
  G.line.forEach((c, i) => { if (here) items.push(spot(i)); items.push(cardEl(c, !open && c.id === s.id)) });
  if (here) items.push(spot(G.line.length));
  $("line").replaceChildren(...items);
  $("line").classList.toggle("many", G.line.length > 7);
  $("steal").replaceChildren();
  footer(...(open ? [swapButton()] : []));
}

$("quit").onclick = () => { $("endPanel").hidden = false };
$("endCount").onclick = () => { $("endPanel").hidden = true; act("quit") };
$("endSave").onclick = () => { $("endPanel").hidden = true; act("save_game") };
$("endDiscard").onclick = () => {
  if (!confirm("Throw this game away? It won't be counted, and it can't be continued.")) return;
  $("endPanel").hidden = true; act("discard_game");
};
addEventListener("keydown", e => {
  if (!G || G.paused || !$("report").hidden || /^(INPUT|SELECT)$/.test(document.activeElement.tagName) || e.metaKey || e.ctrlKey || e.altKey || e.repeat) return;
  const guess = G.phase === "guess" && !isPoints(), idle = document.activeElement === document.body || !document.activeElement;
  if (e.key === " ") { e.preventDefault(); play() }
  else if (guess && (e.key === "ArrowLeft" || e.key === "ArrowRight")) {
    e.preventDefault();
    const n = G.teams[G.turn].cards.length, d = e.key === "ArrowLeft" ? -1 : 1;
    act("place", {gap: G.gap == null ? d < 0 ? 0 : n : Math.max(0, Math.min(n, G.gap + d))});
  } else if (e.key === "Enter" && idle) {
    if (guess && G.gap != null) act("lock", typed());
    else if (G.phase === "revealed") act("next");
  } else if (e.key === "Escape") $("join").hidden = true;
});
refresh(); setInterval(refresh, 1000);
</script></body></html>"""

PHONE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Songster</title><link rel="icon" href="data:,">
<style>
:root{--bg:#221c2b;--panel:#2f2739;--line:#50445e;--ink:#f6f0e6;--soft:#bfb2c6;--key:#ffcf5c;--good:#8fdcae;--bad:#ff9d8a;
--year:"Avenir Next Condensed","Roboto Condensed","Arial Narrow",sans-serif;--text:"Avenir Next",Avenir,Roboto,"Segoe UI",system-ui,sans-serif}
*{box-sizing:border-box}
[hidden]{display:none!important}
.good{color:var(--good)}.near{color:var(--key)}.no{color:var(--bad)}
.tok{color:var(--key);font-size:15px;white-space:nowrap}.tok i{color:var(--line);font-style:normal;letter-spacing:2px}.tok u{text-decoration:none;letter-spacing:2px}.tok b{color:var(--ink);font-weight:600;margin-right:6px}
.clock{font:700 1em/1 var(--year);font-variant-numeric:tabular-nums}.clock.low{color:var(--bad)}
.fact{color:var(--ink);font-size:16px;line-height:1.4;max-width:64ch}.fact small{color:var(--soft);display:block;font-size:13px}.fact a{color:inherit}
.scores{border-collapse:collapse}.scores td,.scores th{padding:5px 14px 5px 0;text-align:left;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums}.scores th{color:var(--soft);font-weight:500;font-size:14px}.scores td.sum{font:700 22px/1 var(--year);text-align:right}.scores th.sum{text-align:right}.scores tr.me td{color:var(--key)}
#paused{position:fixed;inset:0;background:rgba(18,13,24,.95);display:grid;place-items:center;text-align:center;z-index:3;padding:20px}#paused h2{font:700 54px/1.1 var(--year);margin:0 0 8px}#paused p{color:var(--soft);margin:0 0 22px}#paused .row{justify-content:center}
#report{position:fixed;inset:0;background:rgba(18,13,24,.94);display:grid;place-items:center;padding:16px;z-index:4;overflow:auto}
#report form{width:min(560px,100%)}#report h2{margin:0 0 4px;font-size:24px}#report p{color:var(--soft);margin:0 0 14px}#report input{width:100%}#report .row{margin-top:12px}
#kinds{display:grid;gap:8px;margin-bottom:12px}#kinds button{text-align:left;width:100%}#kinds .on{border-color:var(--key);box-shadow:inset 0 0 0 1px var(--key)}
body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.4 "Avenir Next",Avenir,Roboto,system-ui,sans-serif;min-height:100vh;min-height:100dvh;padding:0 16px 120px;touch-action:manipulation}
button{font:inherit;color:inherit;border:1px solid var(--line);background:var(--panel);border-radius:12px;padding:12px 16px;min-height:48px}
button:disabled{opacity:.45}button.key{background:var(--key);border-color:var(--key);color:#2a2008;font-weight:700}
button.quiet{background:none;border-color:transparent;color:var(--soft);font-size:15px}
:focus-visible{outline:3px solid var(--key);outline-offset:2px}
header{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:10px 0}
header button{padding:6px 12px;min-height:40px;font-size:15px}header>*{flex:none}header>button:first-child{flex:0 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}@media(max-width:380px){header .tok u,header .tok i{display:none}}
h1{font:700 34px/1.1 var(--year);margin:8px 0 4px;overflow-wrap:anywhere}
.sub{color:var(--soft);margin:0 0 14px}.sub.bad{color:var(--bad)}
.row{display:flex;gap:10px;flex-wrap:wrap}.row>*{flex:1 1 auto}
.stack{display:grid;gap:10px}
.news{color:var(--key);margin:0 0 14px}.fact{margin:18px 0 0}.scores{width:100%;font-size:15px}.scores td,.scores th{padding-right:8px}
#line{display:grid;gap:7px;margin-top:16px}
.card{display:flex;align-items:center;gap:14px;background:var(--c);color:#1f1826;border-radius:12px;padding:8px 14px;min-height:54px}
.card b{font:700 30px/1 var(--year);font-variant-numeric:tabular-nums;flex:none}
.card span{font-size:15px;line-height:1.2;min-width:0;overflow-wrap:anywhere}.card small{display:block;font-size:14px}
.card.new{box-shadow:0 0 0 3px var(--ink)}
.gap{width:100%;border:2px dashed var(--line);background:none;color:var(--soft);min-height:46px;padding:6px}
.gap.me{border:2px solid var(--key);background:var(--key);color:#2a2008;font-weight:700}
.gap.st{border:2px solid var(--ink);color:var(--ink);font-weight:600}
.gap.off{min-height:0;height:8px;padding:0;border:0}
#name{margin-top:20px}#name p{color:var(--soft);margin:0 0 8px}#name .row{display:grid;gap:8px}
input{width:100%;font:inherit;font-size:18px;color:inherit;background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px;min-height:50px}
.naming{margin:0 0 14px}.naming p{margin:0 0 4px;overflow-wrap:anywhere}
.big{font:700 84px/1 var(--year);font-variant-numeric:tabular-nums;margin-top:10px}
.name{font-size:25px;font-weight:650;line-height:1.2;overflow-wrap:anywhere}
.say{font-size:20px;font-weight:650;margin:10px 0 16px}
.on{border-color:var(--good)!important}
#bar button+button{margin-top:10px}
#bar{position:fixed;left:0;right:0;bottom:0;background:var(--bg);border-top:1px solid var(--line);padding:12px 16px calc(12px + env(safe-area-inset-bottom))}
#bar button{width:100%;font-size:20px;min-height:58px}
#oops{position:fixed;left:16px;right:16px;bottom:100px;background:var(--bad);color:#33100a;padding:12px 16px;border-radius:12px;font-weight:600;z-index:3}
#report .row{display:grid}header .clock{font-size:34px}
.missed{color:var(--soft);opacity:.7;font-size:14px;margin-top:16px}.missed b{font-weight:600}.missed p{margin:3px 0 0;overflow-wrap:anywhere}
details{margin-top:22px;color:var(--soft)}summary{padding:8px 0}
*{-webkit-tap-highlight-color:transparent}
</style></head><body>
<header id="head"></header><main id="main"></main><form id="name" autocomplete="off" hidden><p id="nameWhy"></p><div class="row"><input id="nA" type="text" maxlength="80" placeholder="Artist" aria-label="Artist" autocomplete="off" autocorrect="off" autocapitalize="words" spellcheck="false" enterkeyhint="next"><input id="nT" type="text" maxlength="80" placeholder="Song" aria-label="Song" autocomplete="off" autocorrect="off" autocapitalize="sentences" spellcheck="false" enterkeyhint="done"></div><button hidden></button></form><div id="after"></div><div id="bar" hidden></div><div id="paused" hidden><div><h2>Paused</h2><p id="pInfo"></p><div class="row"><button class="key" id="goOn">Continue</button><button id="stop">End game</button></div></div></div>
<div id="report" hidden><form><h2>Report a song</h2><p id="repSong"></p><div id="kinds" role="radiogroup" aria-label="What's wrong?"></div><input id="repText" type="text" maxlength="300" autocomplete="off" aria-label="Details"><div class="row"><button type="submit" class="key" id="repSend">Save report</button><button type="button" id="repReplay">Save and play another song instead</button><button type="button" class="quiet" id="repClose">Cancel</button></div></form></div>
<div id="oops" role="alert" hidden></div>
<script>
let G, N = {state: "idle"}, rev = -1, busy = false, stealer = null, started = false, who = null, ownOpen = false, oopsTimer;
let dev = false, me_ = null, mayChange = true, joinTried = "";  /* from the game: developer mode, this phone's player, may it change? */
/* this phone's own id, made once: the game ties it to one player (fair play) */
let PHONE_ID = "";
try { PHONE_ID = localStorage.songsterPhone || "" } catch (e) {}
if (!PHONE_ID) { PHONE_ID = Math.random().toString(36).slice(2) + Date.now().toString(36); try { localStorage.songsterPhone = PHONE_ID } catch (e) {} }
const ownPhones = () => G && (G.settings.phones || "own") === "own" && !dev;
const KEY = new URLSearchParams(location.search).get("k") || "";
const NO_CONTACT = "No contact with the game. Same Wi-Fi as the computer?";
/* ---- used by both pages ---- */
const $ = id => document.getElementById(id);
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}
const withId = (e, id) => Object.assign(e, {id});
function btn(text, press, cls) { const b = el("button", cls, text); b.onclick = press; return b }
const noTranslate = e => { e.setAttribute("translate", "no"); return e };  // a name: never translated
const ord = n => n + (["st", "nd", "rd"][n - 1] || "th");
const own = n => n + (n.endsWith("s") ? "'" : "'s");
const listed = names => names.length < 2 ? names.join("") : names.slice(0, -1).join(", ") + " and " + names[names.length - 1];

/* what the game looks like now */
const isPoints = () => G.settings.game === "points";
const open_ = () => G.phase === "guess" || G.phase === "steal";
const asked = () => G.settings.film ? ["Composer", "Film"] : ["Artist", "Song"];
const nextPlace = () => ord(G.places.length + 1);
const minutes = s => Math.floor(s / 60) + ":" + String(Math.floor(s % 60)).padStart(2, "0");
function trialTime() {  // a time trial's clock so far, with what the wrong places cost
  const t = G.trial || {total: 0, wrong: 0, cost: 20};
  return "Time " + minutes(t.total) + (t.wrong ? " (" + t.wrong + " wrong, +" + t.wrong * t.cost + " s)" : "");
}
function trialDone() {
  const t = G.trial, b = G.best, n = G.settings.goal;
  const said = n + " tiles in " + minutes(t.total) + (t.wrong ? ", with " + t.wrong + " wrong " + (t.wrong === 1 ? "place" : "places") + " (+" + t.wrong * t.cost + " s). " : ". ");
  if (!b) return said + "Your first time trial of " + n + " tiles.";
  if (t.total < b.seconds) return said + "New best! The old one was " + minutes(b.seconds) + ".";
  if (t.total === b.seconds) return said + "That equals your best.";
  return said + "Your best for " + n + " tiles is " + minutes(b.seconds) + " (" + b.date + ").";
}
function ends() {  // who got a place with this song?
  if (G.settings.trial) return G.phase === "won" ? trialDone() : "";
  const now = G.finished || (G.phase === "won" ? G.places.slice(0, 1) : []);
  return now.map(i => { const n = G.places.indexOf(i);
    return G.teams[i].name + (n ? " finishes " + ord(n + 1) + "!" : " wins the game!") }).join(" ");
}
const order = () => G.places.map((i, n) => ord(n + 1) + " " + G.teams[i].name).join("  ·  ");
const earns = () => G.settings.sound && !G.result.bought && (G.result.right || G.settings.earn === "names");
const bonusText = () => G.settings.naming === "aloud" ? (G.bonus === true ? "✓ " : "") + "Named title and artist: +1 token"
  : G.bonus === true ? "✓ +1 token (tap to undo)" : "Count it as right: +1 token";
const halfText = () => G.settings.naming === "aloud" ? (G.bonus === "half" ? "✓ " : "") + "Named one of them: +½ token"
  : G.bonus === "half" ? "✓ +½ token (tap to undo)" : "Count one as right: +½ token";
const bonuses = () => !earns() ? [] : [[bonusText(), {}, G.bonus === true],  // text, what to send, chosen?
  ...(G.settings.partial ? [[halfText(), {half: true}, G.bonus === "half"]] : [])];
function verdict(good) {
  const w = G.result.winner, T = G.teams[G.turn];
  return ends() || (G.result.bought ? T.name + " bought this tile." : G.result.right ? good
    : w != null ? "Stolen by " + G.teams[w].name + "!" : G.settings.trial ? "Not there: +" + G.trial.cost + " seconds." : "Not there. The card is gone.");
}
function roundNews() {  // the last round, and extra songs when several are level
  if (!G.settings.equal || isPoints()) return "";
  const out = (G.no_turn || []).filter(i => !G.places.includes(i)).map(i => G.teams[i].name);
  const skipped = out.length && !open_() ? "No turn for " + listed(out) + ": " + G.settings.goal + " tiles are out of reach." : "";
  if (G.phase === "won") return skipped;
  return [skipped, roundState()].filter(Boolean).join(" ");
}
function roundState() {
  if (G.tied && G.tied.length) {
    const names = listed(G.tied.map(i => G.teams[i].name));
    return open_() ? "Extra song: " + names + " were level." : names + " are level: they play extra songs until one leads.";
  }
  const full = G.teams.filter((t, i) => !G.places.includes(i) && t.cards.length >= G.settings.goal);
  if (!full.length || !open_() && !G.lap.length) return "";
  return listed(full.map(t => t.name)) + (full.length > 1 ? " have " : " has ") + G.settings.goal + " tiles. Those who can still reach it finish the round.";
}
/* a token earned on this turn is paid when the next song starts: shown at once as (+1) */
function pending(t) {
  if (!G || !G.bonus || !["revealed", "won"].includes(G.phase) || G.turn == null || G.teams[G.turn] !== t) return "";
  return G.bonus === "half" ? " (+½)" : t.tokens < 5 ? " (+1)" : "";
}
function tokens(t) {
  const k = el("span", "tok"), n = (t.half ? (t.tokens || "") + "½" : t.tokens) + pending(t);
  k.append(el("b", "", "Tokens: " + n), el("u", "", "●".repeat(t.tokens)),
    el("i", "", "●".repeat(Math.max(0, 5 - t.tokens))));
  k.setAttribute("aria-label", n + " tokens");
  return k;
}
const COL = ["#c9b8a4", "#d3b98a", "#e9a779", "#f0a0a0", "#c7d27c", "#e58fc0", "#9cc7ee", "#94d6b8", "#b9b3f0", "#e4e0ea"];
const col = y => COL[y < 1920 ? 0 : y < 1950 ? 1 : Math.min(9, Math.floor((y - 1950) / 10) + 2)];

/* after the answer */
function marks(n) { return asked().map((what, i) => { const k = ["artist", "title"][i];
  return [n[k + "_ok"], what + ": " + (n[k] || "no answer")] }) }
function namingResult() {
  const b = el("div", "naming");
  if (G.naming) for (const [ok, text] of marks(G.naming)) b.append(el("p", ok ? "good" : "no", (ok ? "✓ " : "✗ ") + text));
  const knew = (G.others || []).filter(o => o.artist_ok && o.title_ok).map(o => G.teams[o.team].name);
  if (knew.length) b.append(el("p", "good", listed(knew) + " knew it too: +½ token"));
  return b;
}
function factBox() {
  if (!G.fact) return "";
  const b = el("p", "fact", G.fact.text), s = el("small"), a = el("a", "", G.fact.source);
  a.href = G.fact.url; a.target = "_blank"; a.rel = "noopener";
  s.append("Source: ", a); b.append(s);
  return b;
}
function scoreTable(mine) {  // points mode: this song, or the whole game when it is over
  const t = el("table", "scores"), over = G.phase === "won", what = asked();
  const row = (cells, tag, cls) => { const r = el("tr", cls); cells.forEach((c, i) =>
    r.append(el(tag, i === cells.length - 1 ? "sum" : "", c))); t.append(r) };
  const solo = !!G.settings.solo, quick = s => s.speed ? "+" + s.speed + " (" + s.seconds + " s)" : s.seconds != null ? s.seconds + " s" : "–";
  row([over ? "" : "", "Name", "Place", ...what, ...solo ? ["Speed"] : [], "This song", "Total"].slice(over ? 0 : 1), "th");
  const by = G.teams.map((x, i) => i).sort((a, b) => G.teams[b].points - G.teams[a].points);
  for (const i of by) { const s = G.scores[i], x = G.teams[i];
    row([ord(G.standings[i] || 0), x.name, "+" + s.place, s.artist_ok ? "✓" : "–", s.title_ok ? "✓" : "–",
      ...solo ? [quick(s)] : [], "+" + s.points, x.points].slice(over ? 0 : 1), "td", i === mine ? "me" : "") }
  return t;
}
function winners() {
  if (G.settings.solo) {  // a score run: the score, against the player's own best
    const now = G.teams[0].points, b = G.best, n = G.settings.goal;
    const said = "Score " + now + " of " + G.most + ". ";
    if (!b) return said + "Your first score run of " + n + " songs.";
    if (now > b.points) return said + "New best! The old one was " + b.points + ".";
    if (now === b.points) return said + "That equals your best.";
    return said + "Your best for " + n + " songs is " + b.points + " (" + b.date + ").";
  }
  const best = G.places.filter(i => G.standings[i] === 1).map(i => G.teams[i].name);
  return listed(best) + (best.length > 1 ? " share the win!" : " wins the game!");
}

/* typed artist and song: these fields are never redrawn, so typing isn't interrupted */
let nameId = null, nameTimer;
const canName = () => open_() && !G.settings.trial && G.settings.sound && G.settings.naming !== "aloud" && (G.phase === "guess" || SPEAKER() != null);
const typing = () => G && !$("name").hidden && canName();
let nameTyped = false;  // typed into on this screen, for this song? Untouched fields are never sent
function typed() {
  if (!typing() || !nameTyped) return {};
  const who = SPEAKER(), t = {artist: $("nA").value, title: $("nT").value};
  return who == null ? t : {team: who, ...t};
}
const TYPED = {};  // for a phone that is passed around
function nameForm(show) {
  const id = G ? [G.began, G.round, G.turn, SPEAKER()].join("/") : null;
  if (id !== nameId) {
    if (nameId) TYPED[nameId] = [$("nA").value, $("nT").value];
    nameId = id; clearTimeout(nameTimer); nameTyped = false;
    [$("nA").value, $("nT").value] = TYPED[id] || ["", ""];
    nameTyped = !!TYPED[id];
  }
  $("name").hidden = !(show && G && canName());
  if ($("name").hidden) return;
  const what = asked();
  $("nA").placeholder = what[0]; $("nT").placeholder = what[1];
  $("nameWhy").textContent = isPoints() ? what[0] + " and " + what[1].toLowerCase() + ": 1 point each"
    : SPEAKER() != null ? "Do you know it? Both right: half a token"
    : G.settings.partial ? "Both right: a token. Only one: half a token"
    : "Name the " + what[1].toLowerCase() + " for a token";
}
const saveTyped = () => { if (typing()) keep({round: G.round, ...typed()}) };
$("name").oninput = () => { nameTyped = true; clearTimeout(nameTimer); const id = nameId;
  nameTimer = setTimeout(() => { if (nameId === id) saveTyped() }, 350) };
$("name").addEventListener("focusout", () => { clearTimeout(nameTimer); saveTyped() });
$("name").onsubmit = e => { e.preventDefault();
  if (document.activeElement === $("nA")) $("nT").focus(); else document.activeElement.blur() };

/* countdown, shown on every display */
let endAt = 0, sentAt = null;
const gotTime = () => { endAt = G && G.left != null ? Date.now() + G.left * 1000 : 0 };
const secs = () => G && G.paused ? Math.ceil(G.left || 0) || null
  : endAt ? Math.max(0, Math.ceil((endAt - Date.now()) / 1000)) : null;
function tick() {
  const n = secs();
  document.querySelectorAll(".clock").forEach(c => {
    c.textContent = n == null ? "" : Math.floor(n / 60) + ":" + String(n % 60).padStart(2, "0");
    c.classList.toggle("low", n != null && n <= 10) });
  const now = G && (G.phase === "guess" ? G.round : G.round + "/steal");
  if (n === 0 && typing() && sentAt !== now) { sentAt = now; clearTimeout(nameTimer); saveTyped() }
}
setInterval(tick, 200);

/* buttons that need two presses, and breaks */
function twice(id, text, press) {
  let timer = null;
  const calm = () => { clearTimeout(timer); timer = null; $(id).textContent = text };
  $(id).onclick = () => { if (timer) { calm(); press() }
    else { $(id).textContent = "Press again to end"; timer = setTimeout(calm, 4000) } };
  return calm;
}
const stopCalm = twice("stop", "End game", () => act("quit"));
$("goOn").onclick = () => act("unfreeze");
function pausedBox() {
  const on = !!(G && G.paused);
  if (!on && !$("paused").hidden) stopCalm();
  $("paused").hidden = !on;
  if (on) $("pInfo").textContent = "The clock and the music are stopped." + (!open_() || isPoints() ? ""
    : " " + G.teams[G.turn].name + (G.phase === "guess" ? " is guessing." : "'s guess is locked."));
}

/* reports */
const KINDS = {year: ["The year is wrong", "Right year, if you know it"],
  artist: ["Another artist should be accepted", "Artist, for example the featured one"],
  title: ["Another title should be accepted", "Title"],
  recording: ["Wrong song or version played", "What played instead?"],
  unknown: ["Nobody knows it", "Comment (optional)"], other: ["Something else", "What's wrong?"]};
let rep = null, repKind = "year", repRound = null;
function pickKind(k) {
  repKind = k;
  for (const b of $("kinds").children) { b.classList.toggle("on", b.dataset.k === k); b.setAttribute("aria-checked", b.dataset.k === k) }
  $("repText").placeholder = KINDS[k][1];
}
for (const k in KINDS) { const b = btn(KINDS[k][0], () => pickKind(k)); b.type = "button"; b.dataset.k = k; b.setAttribute("role", "radio"); $("kinds").append(b) }
function openReport() {
  rep = G.song; repRound = G.round; $("repText").value = ""; pickKind("year");
  $("repSong").textContent = rep.artist + " – " + rep.title + " (" + rep.year + ")"; $("report").hidden = false;
}
async function sendReport(replay) {
  if (await REPORT({id: rep.id, kind: repKind, text: $("repText").value, by: BY(), replay: !!(replay && G && G.round === repRound)}))
    $("report").hidden = true;
}
$("report").firstChild.onsubmit = e => { e.preventDefault(); sendReport(false) };
$("repReplay").onclick = () => sendReport(true);
$("repClose").onclick = () => $("report").hidden = true;
/* ---- Finnish: every text players see, translated as the page draws it ----
   The pages are written in English. In Finnish, each text (and placeholder, aria-label,
   title) is looked up in FI, then tried against FI_PATTERNS; texts with " · " are translated
   part by part. Names of songs, artists and players are never translated: their elements have
   translate="no" or are in SKIP_FI. Player names aren't inflected: the texts are worded so
   that a name stands alone ("Vuorossa: Aino"), since Finnish inflects names irregularly. */
let LANG = "en";
const SKIP_FI = "[translate=no], .card, .name, .by, .fact, #missed li, .yrs, script, style, svg";  // inputs: only their labels are text
const FI = {
  // the start page
  "Songster": "Songster", "Who's playing?": "Ketkä pelaavat?", "Add another": "Lisää pelaaja", "Player or team 1": "Pelaaja tai joukkue 1",
  "Player or team 2": "Pelaaja tai joukkue 2", "From start": "Alusta", "Ask for these songs": "Pyydä näitä kappaleita",
  "Songs added here are only on this computer, and their years aren't checked. To get songs into everyone's Songster, ask for them: they come with a new version.": "Tässä lisätyt kappaleet ovat vain tällä tietokoneella, eikä niiden vuosia tarkisteta. Jos haluat kappaleet kaikkien Songsteriin, pyydä niitä: ne tulevat uudessa versiossa.",
  "An email opened with the songs in it: add the address if it's empty, and press Send.": "Sähköposti avautui kappaleineen: lisää osoite, jos se puuttuu, ja paina Lähetä.",
  "Type an artist, and a song if you like, then ask.": "Kirjoita artisti ja halutessasi kappale, ja pyydä sitten.", "Era": "Aikakausi", "From": "Lähde", "Clear": "Tyhjennä", "All genres": "Kaikki tyylit",
  "Finnish and international": "Suomalaiset ja kansainväliset", "Finnish only": "Vain suomalaiset", "International only": "Vain kansainväliset",
  "Everywhere": "Kaikki lähteet", "The big list": "Iso lista", "Built in": "Sisäänrakennetut", "Added by you": "Itse lisätyt", "Left out": "Jätetty pois",
  "Year": "Vuosi", "Last heard": "Viimeksi kuultu", "Show 50 more": "Näytä 50 lisää", "Older": "Vanhemmat", "never": "ei koskaan",
  "today": "tänään", "yesterday": "eilen", "Remove": "Poista", "Put back": "Palauta", "Leave out": "Jätä pois", "Finnish": "suomalainen",
  "built in": "sisäänrakennettu", "the big list": "iso lista", "added by you": "itse lisätty", "left out": "jätetty pois",
  "not found in Music": "ei löydy Musiikista", "1 song": "1 kappale",
  "Search artists and songs: Queen, Bohemian, 1985…": "Hae artisteja ja kappaleita: Queen, Bohemian, 1985…", "Search artists and songs": "Hae artisteja ja kappaleita",
  "That song isn't in the list any more. Reload the page.": "Kappaletta ei ole enää listalla. Lataa sivu uudelleen.",
  "Only songs added with Add an artist can be removed.": "Vain Lisää artisti -toiminnolla lisätyt kappaleet voi poistaa.",
  "This song is playing in the game now. Remove it after it.": "Tämä kappale soi nyt pelissä. Poista se sen jälkeen.", "Count the place as right": "Laske paikka oikeaksi", "Undo: the place was wrong": "Peru: paikka oli väärä",
  "The players counted the place as right.": "Pelaajat laskivat paikan oikeaksi.", "This tile was bought.": "Tämä kortti ostettiin.",
  "The place was right already.": "Paikka oli jo oikein.", "Turn listening history back on when closing": "Laita kuunteluhistoria takaisin päälle suljettaessa",
  "When Songster is closed here, or updates: Apple Music's listening history is turned back on first, if it's off. Closing the Terminal window can't do it.": "Kun Songster suljetaan tästä tai se päivittyy, Apple Musicin kuunteluhistoria laitetaan ensin takaisin päälle, jos se on pois. Pääteikkunan sulkeminen ei tee sitä.",
  "Songster turns Apple Music's listening history back on, then closes: hands off the keyboard for a few seconds. You can then close this page.": "Songster laittaa Apple Musicin kuunteluhistorian takaisin päälle ja sulkeutuu sitten: älä koske näppäimistöön muutamaan sekuntiin. Sen jälkeen voit sulkea tämän sivun.", "Listening history": "Kuunteluhistoria", "in Spotify": "Spotifyssa", "changing…": "muutetaan…", "couldn't read": "ei voitu lukea",
  "not checked": "ei tarkistettu", "On": "Päällä", "Off": "Pois",
  "in Spotify: use a Private session": "Spotifyssa: käytä yksityistä istuntoa", "hands off the keyboard…": "älä koske näppäimistöön…",
  "Music > Settings": "Musiikki > Asetukset", "couldn't read · Music > Settings": "ei voitu lukea · Musiikki > Asetukset",
  "only songs in your Music library": "vain Musiikki-kirjastosi kappaleet", "not tested on this computer yet: see below": "ei vielä testattu tällä tietokoneella: katso alta",
  "Change it in Music > Settings > General.": "Vaihda se kohdassa Musiikki > Asetukset > Yleiset.",
  "Change it by hand in Music > Settings > General.": "Vaihda se itse kohdassa Musiikki > Asetukset > Yleiset.",
  "Music didn't keep the change: do it in Music > Settings > General.": "Musiikki ei säilyttänyt muutosta: tee se kohdassa Musiikki > Asetukset > Yleiset.",
  "Songster can't change Spotify's listening history. A Private session keeps what you play out of it: your profile picture in Spotify > Private session.": "Songster ei voi muuttaa Spotifyn kuunteluhistoriaa. Yksityinen istunto pitää soittamasi sen ulkopuolella: profiilikuvasi Spotifyssa > Yksityinen istunto.",
  "When it's off, the songs Songster plays stay out of Recently Played and your recommendations in Apple Music. Changing it opens Music's settings for a few seconds.": "Kun se on pois, Songsterin soittamat kappaleet eivät näy Apple Musicin Viimeksi soitetuissa eivätkä vaikuta suosituksiisi. Muuttaminen avaa Musiikin asetukset muutamaksi sekunniksi.", "Any song can play: the game finds it in your Music app and clicks Play. Leave the mouse and keyboard alone while it does that.": "Mikä tahansa kappale voi soida: peli etsii sen Musiikki-sovelluksesta ja painaa Toista. Älä koske hiireen tai näppäimistöön sillä aikaa.",
  "Any song can play: the game finds it in the Spotify app and starts it. Keep Spotify open and signed in.": "Mikä tahansa kappale voi soida: peli etsii sen Spotify-sovelluksesta ja käynnistää sen. Pidä Spotify auki ja kirjautuneena.", "Close Songster? The game is saved, and it continues when Songster starts again.": "Suljetaanko Songster? Peli tallentuu, ja se jatkuu, kun Songster käynnistetään uudelleen.",
  "Delete this saved game? It won't be counted.": "Poistetaanko tämä tallennettu peli? Sitä ei lasketa.", "Check": "Tarkista", "Turn off": "Laita pois", "Turn back on": "Laita takaisin päälle",
  "Listening history in Apple Music is still off, so your own listening isn't counted either. Close Songster anyway? (Turn back on is on the start page.)": "Apple Musicin kuunteluhistoria on yhä pois, joten omaakaan kuunteluasi ei lasketa. Suljetaanko Songster silti? (Laita takaisin päälle löytyy aloitussivulta.)",
  "This is only for Apple Music on a Mac.": "Tämä on vain Macin Apple Musicille.", "Music's settings are being changed already.": "Musiikin asetuksia muutetaan jo.",
  "Wait for the sound test to finish.": "Odota, että äänitesti on valmis.", "Decades": "Vuosikymmenet", "Head to head": "Kaksinkamppailut", "Against": "Vastaan",
  "Ahead": "Edellä", "Behind": "Jäljessä", "Level": "Tasan", "games won": "voitettua peliä", "artists named right": "artisteista nimetty oikein",
  "steals right": "varkauksista onnistui", "Throw this game away? It won't be counted, and it can't be continued.": "Heitetäänkö tämä peli pois? Sitä ei lasketa, eikä sitä voi jatkaa.", "mixed": "sekalaisia", "big hits": "isot hitit", "deep cuts too": "myös harvinaisempia", "any order": "missä järjestyksessä tahansa",
  "harder towards the end": "vaikeutuu loppua kohti", "each player has their own phone": "jokaisella oma puhelin", "one phone passed around": "yksi puhelin kiertää",
  "titles shown, no sound": "nimet näkyvissä, ei ääntä", "· plays here": "· pelaa täällä", "Everyone ▾": "Kaikki ▾", "Choose a name": "Valitse nimi", "Game": "Peli", "Music": "Musiikki", "Region": "Alue",
  "Start game": "Aloita peli", "Change": "Muuta", "Defaults": "Oletukset", "Menu": "Valikko", "Rules:": "Säännöt:", "Songs:": "Kappaleet:",
  "Sound:": "Ääni:", "Playing alone?": "Pelaatko yksin?", "Join with a phone": "Liity puhelimella",
  "Scan with the phone's camera. The phone must be on": "Skannaa puhelimen kameralla. Puhelimen pitää olla",
  "the same Wi-Fi": "samassa Wi-Fi-verkossa", "as this computer. Or play on this screen only.": "kuin tämä tietokone. Tai pelaa pelkällä tällä näytöllä.",
  "This computer isn't on a network, so phones can't join.": "Tämä tietokone ei ole verkossa, joten puhelimet eivät voi liittyä.",
  "Connect it to the same Wi-Fi as the phones: the QR code changes by itself.": "Yhdistä se samaan Wi-Fi-verkkoon kuin puhelimet: QR-koodi vaihtuu itsestään.",
  "This computer isn't on a network: connect it to the phones' Wi-Fi, and the code changes by itself.": "Tämä tietokone ei ole verkossa: yhdistä se puhelinten Wi-Fi-verkkoon, niin koodi vaihtuu itsestään.",
  "Leaderboard": "Tulostaulu", "All games, tokens and hits": "Kaikki pelit, merkit ja osumat", "Saved games": "Tallennetut pelit",
  "Continue": "Jatka", "Delete": "Poista", "Where the sound comes from": "Mistä ääni tulee",
  "Apple Music (the Music app)": "Apple Music (Musiikki-sovellus)", "Spotify (the Spotify app)": "Spotify (Spotify-sovellus)",
  "· only songs in your Music library": "· vain Musiikki-kirjastosi kappaleet", "ready": "valmis",
  "The classic rules, the full music mix and every other setting as it was when Songster was new": "Klassiset säännöt, koko musiikkimix ja kaikki muut asetukset sellaisina kuin Songster tuli",
  // the games
  "Lightning: 3 tiles": "Salama: 3 korttia", "Lightning: 5 tiles": "Salama: 5 korttia", "Classic: 7 tiles": "Klassinen: 7 korttia",
  "Classic: 10 tiles": "Klassinen: 10 korttia", "Classic: 15 tiles": "Klassinen: 15 korttia", "Points: 10 songs": "Pisteet: 10 kappaletta",
  "Points: 15 songs": "Pisteet: 15 kappaletta", "Points: 20 songs": "Pisteet: 20 kappaletta", "Score run: 10 songs": "Pistejahti: 10 kappaletta",
  "Score run: 15 songs": "Pistejahti: 15 kappaletta", "Score run: 20 songs": "Pistejahti: 20 kappaletta", "Time trial: 5 tiles": "Aika-ajo: 5 korttia",
  "Time trial: 7 tiles": "Aika-ajo: 7 korttia", "Time trial: 10 tiles": "Aika-ajo: 10 korttia", "Lightning": "Salama", "Classic": "Klassinen",
  "Points": "Pisteet", "Playing alone": "Yksin", "Games of their own": "Omat pelinsä",
  // the music
  "Full ensemble": "Koko kattaus", "Party mix": "Bilemix", "A bit of everything": "Vähän kaikkea", "Metalhead": "Metallipää",
  "Prog head": "Progefani", "Classicist": "Klassisen ystävä", "Jazz club": "Jazzklubi", "Rocker": "Rokkari", "Pop fan": "Popin ystävä",
  "Indie kid": "Indiefani", "Hip-hop head": "Hip-hop-fani", "Freestyler": "Elektronisen ystävä", "Punk": "Punk", "Own mix": "Oma mix",
  "Own mix (below)": "Oma mix (alla)", "Anime and J-pop": "Anime ja J-pop", "Reggae and reggaeton": "Reggae ja reggaeton",
  "New music": "Uutta musiikkia", "Film music: name the film and the composer": "Elokuvamusiikki: nimeä elokuva ja säveltäjä",
  "Lastenlaulut: children's songs": "Lastenlaulut",
  "Finnish (30%)": "Suomalainen (30 %)", "General (5% Finnish)": "Yleinen (5 % suomalaisia)", "Very Finnish (60%)": "Hyvin suomalainen (60 %)",
  "No Finnish songs": "Ei suomalaisia kappaleita",
  "pop": "pop", "rock": "rock", "indie": "indie", "punk": "punk", "metal": "metalli", "jazz": "jazz", "classical": "klassinen",
  "hip-hop": "hip-hop", "soul/funk/disco": "soul/funk/disco", "electronic": "elektroninen", "progressive": "progressiivinen",
  "reggae/reggaeton": "reggae/reggaeton", "anime/J-pop": "anime/J-pop", "iskelmä": "iskelmä", "lastenlaulut": "lastenlaulut",
  "Genres": "Lajityypit", "Eras": "Aikakaudet", "Everything": "Kaikki", "Oldies: before the 1970s": "Vanhat: ennen 1970-lukua",
  "60s and 70s": "60- ja 70-luku", "80s lover (80-luvun fani)": "80-luvun fani", "90s kid (90-luvun lapsi)": "90-luvun lapsi",
  "2000s": "2000-luku", "2010s": "2010-luku", "2020s": "2020-luku", "1950s": "1950-luku", "1960s": "1960-luku", "1970s": "1970-luku",
  "1980s": "1980-luku", "1990s": "1990-luku", "1920-49": "1920–49", "Before 1920": "Ennen 1920",
  "Punk, hip-hop, electronic and reggae": "Punk, hip-hop, elektroninen ja reggae", "Well-known artists": "Tunnetut artistit",
  "All artists": "Kaikki artistit",
  // the settings
  "Settings": "Asetukset", "Done": "Valmis", "Rules": "Säännöt", "Music mix": "Musiikkimix", "Phones and screens": "Puhelimet ja näytöt",
  "Songs": "Kappaleet", "Big hits": "Isot hitit", "Mixed": "Sekalaisia", "Deep cuts too": "Myös harvinaisempia", "Years": "Vuodet",
  "Any order": "Missä järjestyksessä tahansa", "Harder towards the end": "Vaikeutuu loppua kohti", "On others' turns": "Muiden vuorolla",
  "Only stealing": "Vain varastaminen", "Pätemismode: others name it too": "Pätemismoodi: muutkin nimeävät",
  "Phones": "Puhelimet", "Each player has their own": "Jokaisella oma", "One is passed around": "Yksi kiertää kädestä käteen",
  "Screens": "Näytöt", "This computer only": "Vain tämä tietokone", "Game settings": "Peliasetukset",
  "A TV and this computer": "Televisio ja tämä tietokone", "First player": "Ensimmäinen pelaaja", "Drawn, then as listed": "Arvotaan, sitten listan mukaan",
  "Whole order drawn": "Koko järjestys arvotaan", "As listed": "Listan mukaan", "End of the game": "Pelin loppu",
  "Everyone gets equal turns": "Kaikki saavat yhtä monta vuoroa", "First to the goal wins (classic rules)": "Ensin maaliin voittaa (klassinen)",
  "Time per turn": "Aikaa vuoroon", "15 seconds": "15 sekuntia", "30 seconds": "30 sekuntia", "45 seconds": "45 sekuntia", "10 seconds": "10 sekuntia",
  "20 seconds": "20 sekuntia", "1 minute": "1 minuutti", "1.5 minutes": "1,5 minuuttia", "2 minutes": "2 minuuttia", "3 minutes": "3 minuuttia",
  "The whole song": "Koko kappale", "Time to steal": "Aikaa varastaa", "No limit": "Ei rajaa", "Cards at the start": "Kortit alussa",
  "1 (classic rules)": "1 (klassiset säännöt)", "2 (classic rules)": "2 (klassiset säännöt)", "None": "Ei yhtään", "Tokens at the start": "Merkit alussa",
  "A token is earned for": "Merkin saa", "Artist and song (classic rules)": "Artisti ja kappale (klassiset säännöt)",
  "Place, artist and song": "Paikka, artisti ja kappale", "Only the artist or the song right": "Vain artisti tai kappale oikein",
  "Nothing (classic rules)": "Ei mitään (klassiset säännöt)", "Half a token": "Puolikas merkki", "Naming the song": "Kappaleen nimeäminen",
  "Typed, lenient": "Kirjoitettuna, lempeästi", "Typed, strict": "Kirjoitettuna, tarkasti", "Said aloud": "Ääneen sanottuna",
  "Songs played before": "Aiemmin soitetut", "Avoid all of them": "Vältä kaikkia", "Avoid if a player has heard it": "Vältä pelaajien kuulemia",
  "Include all (new group)": "Kaikki mukaan (uusi porukka)", "Play with": "Pelataan", "Sound": "Äänellä", "Titles shown, no sound": "Nimet näkyvissä, ei ääntä",
  "Start songs from": "Kappale alkaa", "The beginning": "Alusta", "The middle": "Keskeltä",
  "The classic rules:": "Klassiset säännöt:", "Use the classic rules": "Käytä klassisia sääntöjä", "Rules: classic": "Säännöt: klassiset",
  "everyone starts with 1 card and 2 tokens. Place each song on your timeline by its year: in the right place, you keep the card. Name the artist and the song, and you get a token, even if the place was wrong. A token skips a song, or steals a card that somebody else put in the wrong place. 3 tokens buy a card. The first to have 10 cards wins.":
    "jokainen aloittaa yhdellä kortilla ja kahdella merkillä. Aseta jokainen kappale aikajanallesi vuoden mukaan: oikeassa paikassa saat pitää kortin. Nimeä artisti ja kappale, niin saat merkin, vaikka paikka olisi väärin. Merkillä voi ohittaa kappaleen tai varastaa kortin, jonka joku muu asetti väärin. Kolmella merkillä saa kortin. Ensimmäinen, jolla on 10 korttia, voittaa.",
  // the menu and its panels
  "Leaderboard and games": "Tulostaulu ja pelit", "Add an artist": "Lisää artisti", "Songs and library": "Kappaleet ja kirjasto",
  "Help and updates": "Ohjeet ja päivitykset", "Test the sound": "Testaa ääni", "Report a problem": "Ilmoita ongelmasta",
  "Close Songster": "Sulje Songster", "Statistics": "Tilastot", "Suomeksi": "Suomeksi", "In English": "In English",
  "Check for updates": "Tarkista päivitykset", "See what's new": "Katso, mitä uutta", "Update now": "Päivitä nyt", "Not now": "Ei nyt",
  "Trouble with this version?": "Ongelmia tämän version kanssa?", "Earlier version": "Aiempi versio", "Go back to it": "Palaa siihen",
  "What the update brought": "Mitä päivitys toi", "What's new": "Mitä uutta", "Make a report": "Tee raportti", "OK": "OK",
  "Plays 4 songs in the music app, a few seconds each: about a minute. Don't touch the mouse or keyboard meanwhile.":
    "Soittaa neljä kappaletta musiikkisovelluksessa, kutakin muutaman sekunnin: noin minuutin. Älä koske hiireen tai näppäimistöön sillä aikaa.",
  "Write what you did and what happened, then make a report: a file to send to whoever helps you with Songster. Players' names are left out of it. Songster stays open, and sends nothing by itself.":
    "Kirjoita, mitä teit ja mitä tapahtui, ja tee sitten raportti: tiedosto, jonka voit lähettää Songsterin kanssa auttavalle. Pelaajien nimet jätetään pois. Songster pysyy auki eikä lähetä mitään itse.",
  "What went wrong?": "Mikä meni vikaan?", "Write an email": "Kirjoita sähköposti", "Show the file": "Näytä tiedosto",
  "Looks the artist up in MusicBrainz, a free music database, and adds up to 12 of their best-known songs with their years to the songs on this computer. Name a song to add only that one.": "Hakee artistin MusicBrainzista, ilmaisesta musiikkitietokannasta, ja lisää enintään 12 sen tunnetuinta kappaletta vuosineen tämän tietokoneen kappaleisiin. Kirjoita kappaleen nimi, jos haluat lisätä vain sen.",
  "The songs then come up in games like the others, and play from the music app. Only the artist's name is sent, to MusicBrainz; the songs stay on this computer, also through updates.": "Kappaleet tulevat sitten peleissä vastaan kuten muutkin ja soivat musiikkisovelluksesta. Vain artistin nimi lähetetään MusicBrainziin; kappaleet pysyvät tällä tietokoneella, myös päivityksissä.",
  "Artist": "Artisti", "Song": "Kappale", "Song (optional)": "Kappale (vapaaehtoinen)", "Add": "Lisää", "Artist to add": "Lisättävä artisti",
  "Song to add": "Lisättävä kappale", "Genre": "Lajityyppi", "Check my library again": "Tarkista kirjastoni uudelleen",
  "Copy 200 songs to add": "Kopioi 200 lisättävää kappaletta", "Songs to add": "Lisättävät kappaleet",
  "Name": "Nimi", "Wins": "Voitot", "Games": "Pelit", "Unfinished": "Kesken jääneet", "Right place": "Oikea paikka", "Turns": "Vuorot", "Hide players with fewer than 10 turns": "Piilota pelaajat, joilla on alle 10 vuoroa",
  "1 player is hidden.": "1 pelaaja on piilotettu.", "Songs named": "Nimetyt kappaleet",
  "Steals": "Varkaudet", "Knew on others' turns": "Tiesi muiden vuorolla", "Solo bests": "Yksinpelin ennätykset",
  "Each player's best score run (points) and time trial (time), and how many they have played.": "Jokaisen pelaajan paras pistejahti (pisteet) ja aika-ajo (aika), ja kuinka monta he ovat pelanneet.",
  "Fix names: merge a typo or an alias, hide test players": "Korjaa nimiä: yhdistä kirjoitusvirhe tai lempinimi, piilota testipelaajat",
  "The games stay saved as they were played, so every change can be undone.": "Pelit pysyvät tallessa sellaisina kuin ne pelattiin, joten jokaisen muutoksen voi perua.",
  "Name to merge": "Yhdistettävä nimi", "is the same player as": "on sama pelaaja kuin", "Name to keep": "Säilytettävä nimi", "Merge": "Yhdistä",
  "Name to change": "Muutettava nimi", "is now called": "on nyt nimeltään", "New name": "Uusi nimi", "Rename": "Nimeä uudelleen",
  "Name to hide": "Piilotettava nimi", "Hide from the leaderboard": "Piilota tulostaululta", "Show all games": "Näytä kaikki pelit",
  "Chosen and played": "Valittu ja soitettu", "For Excel:": "Exceliin:", "and": "ja", ". The same files are in the game's folder.": ". Samat tiedostot ovat pelin kansiossa.",
  "Press a heading to sort by it.": "Lajittele painamalla otsikkoa.", "Player": "Pelaaja", "Total": "Yhteensä", "Details": "Tiedot",
  "Nothing yet: play a game, and each player's decades, genres and streaks come here.": "Ei vielä mitään: pelatkaa peli, niin jokaisen pelaajan vuosikymmenet, lajityypit ja putket tulevat tähän.",
  // during a game
  "Where does this song go?": "Mihin tämä kappale kuuluu?", "Your first tile": "Ensimmäinen korttisi", "Lock in": "Lukitse",
  "Reveal now": "Paljasta nyt", "Next song": "Seuraava kappale", "From the start": "Alusta", "Jump ahead 30 s": "Hyppää 30 s eteenpäin",
  "Play": "Soita", "Pause": "Tauko", "Pause the game": "Pidä tauko", "Paused": "Tauolla", "End game": "Lopeta peli",
  "Skip song (1 token)": "Ohita kappale (1 merkki)", "Skip (1 token)": "Ohita (1 merkki)", "Doesn't play: swap it": "Ei soi: vaihda",
  "Doesn't play: swap": "Ei soi: vaihda", "Buy this tile (3 tokens)": "Osta tämä kortti (3 merkkiä)", "Report this song": "Ilmoita kappaleesta",
  "Name the song for a token": "Nimeä kappale, niin saat merkin", "Time's up! Anyone stealing?": "Aika loppui! Varastaako joku?",
  "Anyone stealing?": "Varastaako joku?", "The others can steal now.": "Muut voivat nyt varastaa.", "Not there. The card is gone.": "Ei siellä. Kortti meni.",
  "The timeline": "Aikajana", "Missed": "Ohi menneet", "Rematch": "Uusintaottelu", "End here": "Lopeta tähän", "New game": "Uusi peli",
  "Do you want to continue with the remaining players?": "Haluatteko jatkaa jäljellä olevien pelaajien kanssa?",
  "Rematch: same players and settings": "Uusintaottelu: samat pelaajat ja asetukset", "Scan to join with a phone": "Skannaa, niin liityt puhelimella",
  "Close": "Sulje", "End the game?": "Lopetetaanko peli?", "End the game": "Lopeta peli", "End and count it": "Lopeta ja laske",
  "On the leaderboard as unfinished, with the tiles so far": "Tulostaululle keskeneräisenä, tähänastisin kortein",
  "Save it for later": "Tallenna myöhemmäksi", "Put aside, not counted yet: continue it from the start page": "Siirretään sivuun, ei vielä lasketa: jatka aloitussivulta",
  "Throw it away": "Heitä pois", "Not counted and not saved: for a test, or a game that never got going": "Ei lasketa eikä tallenneta: testiin tai peliin, joka ei päässyt vauhtiin",
  "Keep playing": "Jatka pelaamista", "Developer mode: phones may do everything, also for other players.": "Kehittäjätila: puhelimet saavat tehdä kaiken, myös muiden puolesta.",
  "Count it as right: +1 token": "Laske oikeaksi: +1 merkki", "Count one as right: +½ token": "Laske yksi oikeaksi: +½ merkki",
  "✓ +1 token (tap to undo)": "✓ +1 merkki (peru napauttamalla)", "✓ +½ token (tap to undo)": "✓ +½ merkki (peru napauttamalla)",
  "≈ One place off": "≈ Yhden paikan päässä", "✗ Wrong place": "✗ Väärä paikka", "✓ Right place": "✓ Oikea paikka",
  "Artist and song: 1 point each": "Artisti ja kappale: 1 piste kumpikin", "Thinking...": "Miettii...", "✓ Ready": "✓ Valmis",
  "Locked in": "Lukittu", "Change my answer": "Muuta vastaustani", "Your turn": "Sinun vuorosi", "Steal it?": "Varastatko?",
  "No steal": "En varasta", "Where does it go?": "Mihin se kuuluu?", "This song": "Tämä kappale",
  "Tap the place where the song belongs, then lock it in.": "Napauta paikkaa, johon kappale kuuluu, ja lukitse se.",
  "Was the check wrong? Fix it on the main screen.": "Menikö tarkistus väärin? Korjaa se pääruudulla.",
  "Everyone answers with a phone: press Phones and scan the code.": "Kaikki vastaavat puhelimella: paina Puhelimet ja skannaa koodi.",
  "Who steals? 1 token each:": "Kuka varastaa? 1 merkki kukin:", "Phone lost? Free the name": "Puhelin kadonnut? Vapauta nimi",
  // reports of a song
  "Report a song": "Ilmoita kappaleesta", "What's wrong?": "Mikä on vialla?", "The year is wrong": "Vuosi on väärin",
  "Wrong song or version played": "Väärä kappale tai versio soi", "Another artist should be accepted": "Toinen artisti pitäisi hyväksyä",
  "Another title should be accepted": "Toinen nimi pitäisi hyväksyä", "Nobody knows it": "Kukaan ei tunne sitä", "Something else": "Jotain muuta",
  "Save report": "Tallenna ilmoitus", "Cancel": "Peru", "Save and play another song instead": "Tallenna ja soita toinen kappale tilalle",
  // the phone
  "Who are you?": "Kuka olet?", "Choose your name, and it appears on the main screen.": "Valitse nimesi, niin se näkyy pääruudulla.",
  "Someone new: your name": "Joku uusi: nimesi", "Your name": "Nimesi", "Join": "Liity", "Not you? Change": "Etkö ole? Vaihda",
  "Waiting for the game to start on the main screen.": "Odotetaan, että peli alkaa pääruudulla.", "Who's holding this phone?": "Kenellä tämä puhelin on?",
  "One phone for everyone": "Yksi puhelin kaikille", "You can change this at any time.": "Tämän voi vaihtaa milloin tahansa.",
  "Each player plays with their own phone. You can change this only until the first song is over.": "Jokainen pelaa omalla puhelimellaan. Tämän voi vaihtaa vain ensimmäisen kappaleen loppuun asti.",
  "Connecting...": "Yhdistetään...", "No contact with the game. Same Wi-Fi as the computer?": "Ei yhteyttä peliin. Sama Wi-Fi kuin tietokoneessa?",
  "Developer mode": "Kehittäjätila", "Or start a new game on the TV.": "Tai aloita uusi peli televisiossa.",
  // the server's messages
  "That isn't possible right now.": "Se ei onnistu juuri nyt.", "Choose a place first.": "Valitse ensin paikka.",
  "Finish or end the game first.": "Pelaa peli loppuun tai lopeta se ensin.", "The game is paused.": "Peli on tauolla.",
  "No such place.": "Sellaista paikkaa ei ole.", "No such player.": "Sellaista pelaajaa ei ole.", "That place is taken. Pick another.": "Paikka on jo varattu. Valitse toinen.",
  "This team can't steal now.": "Tämä joukkue ei voi varastaa nyt.", "Your answer is locked.": "Vastauksesi on lukittu.",
  "A tile costs 3 tokens.": "Kortti maksaa 3 merkkiä.", "A token needs the right place too.": "Merkki vaatii myös oikean paikan.",
  "Skipping costs a token, and there are none left.": "Ohittaminen maksaa merkin, eikä niitä ole jäljellä.",
  "Half tokens aren't in use in this game.": "Puolikkaat merkit eivät ole käytössä tässä pelissä.", "This game isn't over yet.": "Tämä peli ei ole vielä ohi.",
  "There is nobody left to play on.": "Jatkamaan ei ole enää ketään.", "Add at least one player or team.": "Lisää vähintään yksi pelaaja tai joukkue.",
  "Two teams have the same name.": "Kahdella joukkueella on sama nimi.", "Leave at least one genre and one era above zero.": "Jätä ainakin yksi lajityyppi ja yksi aikakausi nollaa suuremmaksi.",
  "No songs left for these settings. Add songs or loosen the settings.": "Näillä asetuksilla ei ole kappaleita jäljellä. Lisää kappaleita tai väljennä asetuksia.",
  "That is done on the main screen.": "Se tehdään pääruudulla.", "Choose your name on this phone first.": "Valitse ensin nimesi tässä puhelimessa.",
  "This phone couldn't be told apart from the others. Reload the page.": "Tätä puhelinta ei voitu erottaa muista. Lataa sivu uudelleen.",
  "Write your name first.": "Kirjoita ensin nimesi.", "The game has started: choose your name in the game.": "Peli on alkanut: valitse nimesi pelissä.",
  "There is no game in progress to save.": "Tallennettavaa peliä ei ole käynnissä.", "There is no game to throw away.": "Pois heitettävää peliä ei ole.",
  "No such saved game.": "Sellaista tallennettua peliä ei ole.", "Make a report first.": "Tee ensin raportti.", "A report is being made already.": "Raporttia tehdään jo.",
  "The sound is being tested already.": "Ääntä testataan jo.", "Something is playing in the music app. Pause it first, then test.": "Musiikkisovelluksessa soi jotain. Pysäytä se ensin ja testaa sitten.",
  "Check for updates first, then choose the version to go back to.": "Tarkista ensin päivitykset ja valitse sitten versio, johon palataan.",
  "This is a git copy of Songster: update it with git pull.": "Tämä on Songsterin git-kopio: päivitä se komennolla git pull.",
  "That didn't work. Reload the page and try again.": "Se ei onnistunut. Lataa sivu uudelleen ja yritä uudestaan.",
  "Only the player whose turn it is can name this song.": "Vain vuorossa oleva pelaaja voi nimetä tämän kappaleen.", "This game is played without sound.": "Tätä peliä pelataan ilman ääntä.",
  "Type the artist's name.": "Kirjoita artistin nimi.", "Still looking up the previous artist.": "Edellistä artistia haetaan vielä.",
  "Choose a name.": "Valitse nimi.", "Choose two different names.": "Valitse kaksi eri nimeä.", "Choose a name and type the new one.": "Valitse nimi ja kirjoita uusi.",
  "Lost contact with the game. Is Songster still running on the computer?": "Yhteys peliin katkesi. Onko Songster yhä käynnissä tietokoneessa?",
};
const ORD = n => n + ".";
const FI_PATTERNS = [
  [/^(.+)'s? turn$/, (m, n) => "Vuorossa: " + n],
  [/^(.+)'s? timeline$/, (m, n) => "Aikajana: " + n],
  [/^Your timeline \((\d+) of (\d+)\)$/, (m, a, b) => "Aikajanasi (" + a + "/" + b + ")"],
  [/^(.+) wins the game!$/, (m, n) => n + " voittaa pelin!"],
  [/^(.+) steals \(1 token\)$/, (m, n) => n + " varastaa (1 merkki)"],
  [/^Cancel (.+?)'s? steal$/, (m, n) => "Peru varkaus: " + n],
  [/^(.+): click a place$/, (m, n) => n + ": valitse paikka"],
  [/^(.+) doesn't steal$/, (m, n) => n + " ei varasta"],
  [/^(.+): where does it really go\?$/, (m, n) => n + ": mihin se oikeasti kuuluu?"],
  [/^(.+) starts the next song\.$/, (m, n) => n + " aloittaa seuraavan kappaleen."],
  [/^(.+) is choosing\. You can steal after that\.$/, (m, n) => n + " valitsee. Sen jälkeen voit varastaa."],
  [/^(.+) ran out of time\. Tap a free place to steal for 1 token\.$/, (m, n) => "Aika loppui: " + n + ". Napauta vapaata paikkaa, niin varastat (1 merkki)."],
  [/^Still thinking: (.+)\.$/, (m, n) => "Vielä miettii: " + n + "."],
  [/^You're in as (.+)$/, (m, n) => "Olet mukana: " + n],
  [/^Tokens: (.+)$/, (m, n) => "Merkit: " + n],
  [/^Sound: (.+)$/, (m, a) => "Ääni: " + (fiText(a, true) || a)],
  [/^(.+) ▾$/, (m, n) => n + " ▾"],
  [/^Points: (\d+)$/, (m, n) => "Pisteet: " + n],
  [/^\+(\d+) points?$/, (m, n) => "+" + n + (n === "1" ? " piste" : " pistettä")],
  [/^(\d+) tokens$/, (m, n) => n + " merkkiä"],
  [/^(\d+) tiles$/, (m, n) => n + " korttia"],
  [/^(\d+) wins?$/, (m, n) => n + (n === "1" ? " voitto" : " voittoa")],
  [/^(\d+) games?$/, (m, n) => n + (n === "1" ? " peli" : " peliä")],
  [/^Missed \((\d+)\)$/, (m, n) => "Ohi menneet (" + n + ")"],
  [/^(\d+)(st|nd|rd|th) place$/, (m, n) => n + ". sija"],
  [/^(\d+)(st|nd|rd|th)$/, (m, n) => n + "."],
  [/^Continue for (\d+)(st|nd|rd|th) place$/, (m, n) => "Jatka " + n + ". sijasta"],
  [/^Continue: play for (\d+)(st|nd|rd|th) place$/, (m, n) => "Jatka: pelaa " + n + ". sijasta"],
  [/^Song (\d+) of (\d+)$/, (m, a, b) => "Kappale " + a + "/" + b],
  [/^Song (\d+) of (\d+)\. Tap the right place: 3 points, one place off: 1 point\.$/, (m, a, b) => "Kappale " + a + "/" + b + ". Napauta oikeaa paikkaa: 3 pistettä, yhden paikan päässä: 1 piste."],
  [/^Between (\d+) and (\d+)$/, (m, a, b) => a + " ja " + b + " välissä"],
  [/^Before (\d+)$/, (m, a) => "Ennen vuotta " + a],
  [/^After (\d+)$/, (m, a) => "Vuoden " + a + " jälkeen"],
  [/^([✓✗]) Artist: (.+)$/, (m, s, a) => s + " Artisti: " + a],
  [/^([✓✗]) Song: (.+)$/, (m, s, a) => s + " Kappale: " + a],
  [/^(.+): how much$/, (m, k) => fiText(k, true) + ": kuinka paljon"],
  [/^Songster (\S+) is available \(you have (\S+)\)\.$/, (m, a, b) => "Songster " + a + " on saatavilla (sinulla on " + b + ")."],
  [/^Songster (\S+) is the newest version\.$/, (m, a) => "Songster " + a + " on uusin versio."],
  [/^Songster is now (\S+)\.$/, (m, a) => "Songster on nyt " + a + "."],
  [/^● (\S+) is out$/, (m, a) => "● " + a + " on julkaistu"],
  [/^What's new in Songster (\S+)$/, (m, a) => "Mitä uutta Songster " + a + " tuo"],
  [/^The update didn't work, so you still have (\S+)\. Nothing was lost\.(.*)$/, (m, a) => "Päivitys ei onnistunut, joten sinulla on yhä " + a + ". Mitään ei menetetty."],
  [/^Rules: classic, except (.+)$/, (m, rest) => "Säännöt: klassiset, paitsi " + fiList(rest)],
  [/^classic, except (.+)$/, (m, rest) => "klassiset, paitsi " + fiList(rest)],
  [/^(\d+) tiles?$/, (m, n) => n + " korttia"],
  [/^(.+) per turn$/, (m, t) => (fiText(t, true) || t) + " vuoroa kohti"],
  [/^steals (.+)$/, (m, t) => "varastaminen " + (fiText(t, true) || t)],
  [/^(\d+) songs are in your Music library and can play \((\d+) Finnish\)\. Using (.+)\.$/, (m, a, b, c) =>
    a + " kappaletta on Musiikki-kirjastossasi ja voi soida (" + b + " suomalaista). Käytössä " + c.replace("your indexed list of", "oma lista,").replace("built-in songs", "sisäänrakennettua kappaletta") + "."],
  [/^(Any song can play: .+?) Using (.+?)\.(?: (\d+) songs have a fact from Wikipedia\.)?$/, (m, a, c, f) =>
    (fiText(a, true) || a) + " Käytössä " + c.replace("your indexed list of", "oma lista,").replace(/ songs$/, " kappaletta").replace("built-in songs", "sisäänrakennettua kappaletta") + "." +
    (f ? " " + f + " kappaleella on fakta Wikipediasta." : "")],
  [/^Of 20 songs, about (.+)$/, (m, rest) => fiMix(rest)],
  [/^Songster (\S+) \((.+)\)$/, (m, a, b) => "Songster " + a + " (" + b + ")"],
  [/^(.+) has no phone to free\.$/, (m, n) => n + ": ei vapautettavaa puhelinta."],
  [/^Another phone is (.+) already\.$/, (m, n) => "Toinen puhelin on jo " + n + "."],
  [/^Another phone plays as (.+) already\.$/, (m, n) => "Toinen puhelin pelaa jo nimellä " + n + "."],
  [/^This phone plays as (.+) in this game\.$/, (m, n) => "Tämä puhelin pelaa tässä pelissä nimellä " + n + "."],
  [/^That is for (.+)'s? phone\.$/, (m, n) => n === "another player" ? "Se kuuluu toisen pelaajan puhelimelle." : "Se kuuluu pelaajan " + n + " puhelimelle."],
  [/^Player or team (\d+)$/, (m, n) => "Pelaaja tai joukkue " + n],
  [/^(\d+) songs can come up in games$/, (m, n) => n + " kappaletta voi tulla peleissä"],
  [/^(\d+) Finnish$/, (m, n) => n + " suomalaista"], [/^(\d+) added by you$/, (m, n) => n + " itse lisättyä"],
  [/^(\d+) songs, the first (\d+) shown$/, (m, n, k) => n + " kappaletta, ensimmäiset " + k + " näkyvissä"],
  [/^(\d+) songs$/, (m, n) => n + " kappaletta"], [/^(\d+) days ago$/, (m, n) => n + " päivää sitten"],
  [/^Remove (.+) by (.+) from this computer's songs\?$/, (m, t, a) => "Poistetaanko " + t + " (" + a + ") tämän tietokoneen kappaleista?"],
  [/^Right! (.+) keeps the card\.$/, (m, n) => "Oikein! Kortti jää: " + n + "."],
  [/^(.+) got it right\.$/, (m, n) => "Oikein: " + n + "."],
  [/^Stolen by (.+)!$/, (m, n) => "Varasti: " + n + "!"],
  [/^(.+) bought this tile\.$/, (m, n) => "Kortin osti: " + n + "."],
  [/^Looking up (.+)\. This can take a minute\.\.\.$/, (m, a) => "Haetaan: " + a + ". Tämä voi kestää minuutin..."],
  [/^Added (\d+) songs? by (.+?): (.+)\. They can come up from the next game on\.$/s, (m, n, a, t) =>
    "Lisätty " + n + (n === "1" ? " kappale" : " kappaletta") + ", artisti " + a + ": " + t + ". Ne voivat tulla vastaan seuraavasta pelistä alkaen."],
  [/^No new songs found for (.+?)\.( The list already has them\.)?$/, (m, a, have) => "Uusia kappaleita ei löytynyt: " + a + "." + (have ? " Ne ovat jo listalla." : "")],
  [/^Couldn't get (.+)'s best-known songs: ListenBrainz didn't answer\. Name a song in the second box to add just that one\.$/, (m, a) =>
    "Artistin " + a + " tunnetuimpia kappaleita ei saatu: ListenBrainz ei vastannut. Kirjoita kappaleen nimi toiseen kenttään, niin lisätään vain se."],
  [/^MusicBrainz doesn't know (.+)\. Check the spelling\.$/, (m, a) => "MusicBrainz ei tunne nimeä " + a + ". Tarkista kirjoitusasu."],
  [/^Couldn't look up (.+?): (.+)$/, (m, a, why) => "Haku epäonnistui (" + a + "): " + why],
  [/^((?:Change it by hand|Music didn't keep).+?) (When it's off, .+)$/, (m, a, b) => (fiText(a, true) || a) + " " + (fiText(b, true) || b)],
  [/^Go back to Songster (\S+)\? Your games, names and settings stay, and you can update again later\.$/, (m, v) =>
    "Palataanko Songsterin versioon " + v + "? Pelit, nimet ja asetukset säilyvät, ja voit päivittää myöhemmin uudelleen."],
  [/^(\d+) players are hidden\.$/, (m, n) => n + " pelaajaa on piilotettu."],
  [/^right places, (\d+) of (\d+)$/, (m, a, b) => "oikeita paikkoja, " + a + "/" + b],
  [/^right in a row at best(?:, (\d+) now)?$/, (m, n) => "oikein peräkkäin parhaimmillaan" + (n ? ", nyt " + n : "")],
  [/^wins in a row at best(?:, (\d+) now)?$/, (m, n) => "voittoa peräkkäin parhaimmillaan" + (n ? ", nyt " + n : "")],
  [/^songs named right, of (\d+)$/, (m, n) => "kappaleista nimetty oikein (" + n + " kappaletta)"],
  [/^(\d+) of (\d+)$/, (m, a, b) => a + "/" + b],
  [/^(\d+%) \((\d+) turns?\)$/, (m, p, n) => p + " (" + n + (n === "1" ? " vuoro)" : " vuoroa)")],
  [/^(Lightning|Classic|Points|Score run|Time trial), (\d+) (tiles|songs)((?: \((?:children|film music|stopped)\))*)$/, (m, k, n, u, extra) =>
    ({"Lightning": "Salama", "Classic": "Klassinen", "Points": "Pisteet", "Score run": "Pistejahti", "Time trial": "Aika-ajo"})[k] + ", " + n +
    (u === "tiles" ? " korttia" : " kappaletta") + extra.replace("(children)", "(lapset)").replace("(film music)", "(elokuvamusiikki)").replace("(stopped)", "(keskeytetty)")],
  [/^Strongest: (.+)\. Weakest: (.+)\.$/, (m, a, b) => "Vahvimmat: " + fiPcts(a) + ". Heikoimmat: " + fiPcts(b) + "."],
  [/^(\d+) of (\d+) tiles$/, (m, a, b) => a + "/" + b + " korttia"],
  [/^song (\d+) of (\d+)$/, (m, a, b) => "kappale " + a + "/" + b],
];
/* the rules' differences, "5 tiles and everyone gets equal turns", part by part */
const FI_DIFFERS = {"everyone gets equal turns": "kaikki saavat yhtä monta vuoroa", "others can name the song too": "muutkin voivat nimetä kappaleen",
  "no card at the start": "ei korttia alussa", "1 token at the start": "1 merkki alussa", "no tokens at the start": "ei merkkejä alussa",
  "a token needs the right place too": "merkki vaatii myös oikean paikan", "half a token for one right name": "puolikas merkki yhdestä oikeasta nimestä"};
function fiPcts(text) {  // "1980s (80%) and pop (70%)"
  return text.split(" and ").map(x => x.replace(/^(.+) \((.+)\)$/, (m, k, v) => (fiText(k, true) || k) + " (" + v + ")")).join(" ja ");
}
function fiList(text) {
  return text.split(/, | and /).map(p => FI_DIFFERS[p] || fiText(p, true) || p).reduce((a, p, i, all) => a + (i ? (i === all.length - 1 ? " ja " : ", ") : "") + p, "");
}
/* "Of 20 songs, about 5 pop, 4 rock; by era about 4 from the 1990s ... 6 Finnish." */
function fiMix(rest) {
  const [genres, tail = ""] = rest.split("; by era about ");
  const word = w => w.replace(/^(\d+) (.+)$/, (m, n, k) => n + " " + (fiText(k, true) || k));
  const part = t => t.split(/, | and /).map(word).join(", ");
  let eras = tail, extra = "";
  const cut = tail.indexOf(".");
  if (cut >= 0) { eras = tail.slice(0, cut); extra = tail.slice(cut + 1).trim() }
  eras = eras.split(/, | and /).map(e => e.replace(/^(\d+) from the (\d{4})s$/, "$1 $2-luvulta").replace(/^(\d+) from before (\d+)$/, "$1 ennen vuotta $2")
    .replace(/^(\d+) from (\d{4})-(\d+)$/, "$1 vuosilta $2–$3")).join(", ");
  extra = extra.replace(/(\d+|Hardly any) Finnish\./, (m, n) => (n === "Hardly any" ? "Tuskin yhtään" : n) + " suomalaista.")
    .replace(/No songs in these eras or in your list: (.+)\./, (m, l) => "Näiltä aikakausilta tai listaltasi ei ole kappaleita: " + l.split(/, | and /).map(k => fiText(k, true) || k).join(", ") + ".");
  return "20 kappaleesta noin " + part(genres) + "; aikakausittain noin " + eras + "." + (extra ? " " + extra : "");
}
/* one text in Finnish, or null if there is none */
function fiText(text, inner) {
  const key = text.replace(/\s+/g, " ").trim();
  if (!key) return null;
  if (Object.prototype.hasOwnProperty.call(FI, key)) return FI[key];
  if (!inner && key.includes(" · ")) {  // part by part first: a pattern mustn't swallow the rest
    const parts = key.split(" · "), done = parts.map(p => fiText(p, true));
    return done.some(Boolean) ? parts.map((p, i) => done[i] || p).join(" · ") : null;
  }
  for (const [re, f] of FI_PATTERNS) { const m = key.match(re); if (m) return f(...m) }
  return null;
}
function fiNode(node) {
  if (node.nodeType === 3) {
    const p = node.parentElement;
    if (!p || p.closest(SKIP_FI)) return;
    const t = fiText(node.nodeValue);
    if (t != null && t !== node.nodeValue.trim()) {
      const lead = node.nodeValue.match(/^\s*/)[0], trail = node.nodeValue.match(/\s*$/)[0];
      node.nodeValue = lead + t + trail;
    }
    return;
  }
  if (node.nodeType !== 1 || node.closest(SKIP_FI)) return;
  for (const a of ["placeholder", "aria-label", "title"]) {
    const v = node.getAttribute(a), t = v && fiText(v);
    if (t != null && t !== v) node.setAttribute(a, t);
  }
  const walk = document.createTreeWalker(node, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) fiNode.one(n);
}
fiNode.one = n => {
  if (n.nodeType === 3) return fiNode(n);
  if (n.closest(SKIP_FI)) return;
  for (const a of ["placeholder", "aria-label", "title"]) {
    const v = n.getAttribute(a), t = v && fiText(v);
    if (t != null && t !== v) n.setAttribute(a, t);
  }
};
const fiWatch = new MutationObserver(list => {
  if (LANG !== "fi") return;
  for (const m of list) {
    if (m.type === "characterData") fiNode(m.target);
    else if (m.type === "attributes") fiNode.one(m.target);
    else m.addedNodes.forEach(fiNode);
  }
});
/* the language the main screen chose: the phones follow it */
// the dialogs' texts, which the page translator never sees
const fiConfirm = window.confirm.bind(window);
window.confirm = text => fiConfirm(LANG === "fi" ? fiText(String(text)) || text : text);
function setLang(lang) {
  lang = lang === "fi" ? "fi" : "en";
  if (lang === LANG) return;
  if (LANG === "fi") { location.reload(); return }  // back to English: the page as it was written
  LANG = lang;
  document.documentElement.lang = "fi";
  fiNode(document.body);
  fiWatch.observe(document.body, {subtree: true, childList: true, characterData: true, attributes: true,
                                  attributeFilter: ["placeholder", "aria-label", "title"]});
}

/* ---- this phone ---- */
try { who = JSON.parse(localStorage.songsterWho || localStorage.songWho || "null") } catch (e) {}
function setWho(w) {
  if (w && w.team && ownPhones() && w.team !== me_) {  /* the game ties this phone to the player */
    act("join", {team: w.team}).then(ok => { if (ok) setWho2(w) });
    return;
  }
  setWho2(w);
}
function setWho2(w) {
  who = w; stealer = null;
  try { localStorage.songsterWho = JSON.stringify(w) } catch (e) {}
  draw(); scrollTo(0, 0);
}
/* null: not chosen; {all: 1}: one phone for everyone; {i: 2}: the third player */
function holder() {
  if (!who || !G) return null;
  if (who.all) return {all: 1};
  const i = G.teams.findIndex(t => t.name === who.team);
  return i < 0 ? null : {i};
}
/* in points mode: whose answer is given with this phone now? */
function answering() {
  const me = holder();
  if (!me) return null;
  if (!me.all) return me.i;
  if (stealer == null || G.locked && G.locked[stealer]) { const i = (G.locked || []).indexOf(false); stealer = i < 0 ? null : i }
  return stealer;
}
/* who names the song with this phone, if it isn't simply the player at turn */
function SPEAKER() {
  if (isPoints()) return answering();
  const me = holder();
  return me && !me.all && me.i !== G.turn && G.settings.everyone ? me.i : null;
}
const BY = () => who ? who.all ? "shared phone" : who.team : "phone";
async function REPORT(b) {
  try { take(await call("/api/report", b)); draw(); return true }
  catch (e) { oops(e.said ? e.message : NO_CONTACT) }
}
const keep = b => call("/api/name", b).catch(() => {});

/* the game's messages */
function oops(m) { $("oops").textContent = m; $("oops").hidden = false; clearTimeout(oopsTimer); oopsTimer = setTimeout(() => $("oops").hidden = true, 5000) }
function take(d) {
  if (d.version !== "@VERSION@") { location.reload(); return }
  const round = G && G.round, phase = G && G.phase;
  G = d.game; N = d.sound; rev = d.rev; started = true; gotTime();
  dev = !!d.dev; me_ = d.me || null; mayChange = d.may_change !== false;
  if (d.lobby) lobbyData = d.lobby;
  setLang(d.lang);
  if (G && ownPhones()) {  /* the game says who this phone is; a name chosen earlier joins once */
    const want = who;
    who = me_ ? {team: me_} : null;
    if (!me_ && want && want.team && mayChange && joinTried !== want.team + G.began) {
      joinTried = want.team + G.began;
      setTimeout(() => setWho(want));
    }
  }
  if (!G || G.round !== round) stealer = null;
  if (G && (G.round !== round || G.phase !== phase)) setTimeout(() => scrollTo(0, 0));
}
async function call(path, body) {
  const o = {headers: {"X-Key": KEY, "X-Phone": PHONE_ID}};
  if (body) { o.method = "POST"; o.headers["Content-Type"] = "application/json"; o.body = JSON.stringify(body) }
  const r = await fetch(path, o), d = await r.json();
  if (!r.ok) throw Object.assign(new Error(d.error), {said: 1});
  return d;
}
async function act(action, b = {}) {
  if (busy) return;
  busy = true;
  try { take(await call("/api/" + action, {round: G.round, ...b})); $("oops").hidden = true; draw(); return true }
  catch (e) { oops(e.said ? e.message : NO_CONTACT) }
  finally { busy = false }
}
let quietErr = 0;
async function poll() {
  if (busy || document.hidden) return;
  try { const d = await call("/api/state?rev=" + rev); quietErr = 0; if (!busy && "game" in d) { take(d); draw() } }
  catch (e) { if (e.said || ++quietErr === 3) oops(e.said ? e.message : NO_CONTACT) }
}

/* ---- drawing ---- */
let form = false;  // does this screen have the fields for artist and song?
function draw() { form = false; render(); nameForm(form); tick(); pausedBox() }
function card(c, isNew) {
  const e = el("div", "card" + (isNew ? " new" : "")), s = el("span", "", c.title);
  e.style.setProperty("--c", col(c.year)); s.append(el("small", "", c.artist)); e.append(el("b", "", c.year), s);
  return e;
}
function missed(t) {
  const b = el("div", "missed");
  if (!(t.missed || []).length) return b;
  b.append(el("b", "", "Missed"));
  for (const m of t.missed.slice().reverse())
    b.append(el("p", "", m.year + "  " + m.title + " – " + m.artist + (m.stolen ? " (stolen by " + m.stolen + ")" : "")));
  return b;
}
const between = (cards, i) => !cards.length ? "First tile" : i === 0 ? "Before " + cards[0].year
  : i === cards.length ? "After " + cards[i - 1].year : "Between " + cards[i - 1].year + " and " + cards[i].year;
const bottom = (...buttons) => { $("bar").append(...buttons); $("bar").hidden = false };

/* before the game: choose your name here, and it appears on the main screen */
let lobbyData = null, lobbyTyped = "";
async function lobbyDo(action, body) {
  if (busy) return;
  busy = true;
  try { take(await call("/api/" + action, body || {})); $("oops").hidden = true; draw() }
  catch (e) { oops(e.said ? e.message : NO_CONTACT) }
  finally { busy = false }
}
function lobby(main) {
  const L = lobbyData || {recent: [], taken: []};
  if (L.me) return main.replaceChildren(el("h1", "", "You're in as " + L.me),
    el("p", "sub", "Waiting for the game to start on the main screen."), btn("Not you? Change", () => lobbyDo("lobby_leave")));
  const s = el("div", "stack");
  L.recent.forEach(n => s.append(noTranslate(btn(n, () => lobbyDo("lobby_join", {name: n})))));
  const f = el("form", "stack"), input = el("input");
  const typing = document.activeElement && document.activeElement.id === "newName";
  input.placeholder = "Someone new: your name"; input.maxLength = 18; input.id = "newName"; input.setAttribute("aria-label", "Your name");
  input.value = lobbyTyped; input.oninput = () => lobbyTyped = input.value;  /* kept while others join */
  f.append(input, btn("Join", () => {}, "key"));
  f.onsubmit = e => { e.preventDefault(); if (input.value.trim()) lobbyDo("lobby_join", {name: input.value}) };
  main.replaceChildren(el("h1", "", "Who are you?"), el("p", "sub", "Choose your name, and it appears on the main screen."), s, f);
  if (typing) { input.focus(); input.setSelectionRange(input.value.length, input.value.length) }
}
function render() {
  const head = $("head"), main = $("main");
  $("bar").hidden = true; $("bar").replaceChildren(); head.replaceChildren(); $("after").replaceChildren();
  if (!started) return main.replaceChildren(el("h1", "", "Connecting..."));
  if (!G) return lobby(main);
  const me = holder();
  if (!me) {
    const s = el("div", "stack");
    G.teams.forEach(t => s.append(noTranslate(btn(t.name, () => setWho({team: t.name})))));
    if (G.teams.length > 1 && !ownPhones()) s.append(btn("One phone for everyone", () => setWho({all: 1}), "key"));
    return main.replaceChildren(el("h1", "", "Who's holding this phone?"),
      el("p", "sub", ownPhones() ? "Each player plays with their own phone. You can change this only until the first song is over." : "You can change this at any time."), s);
  }
  if (!ownPhones() || mayChange) head.append(me.all ? btn("Everyone ▾", () => setWho(null)) : noTranslate(btn(G.teams[me.i].name + " ▾", () => setWho(null))));
  else head.append(noTranslate(el("b", "", G.teams[me.i].name)));
  if (dev) head.append(el("span", "sub", "Developer mode"));
  if (open_()) head.append(el("span", "clock"));
  if (isPoints()) head.append(el("b", "", me.all ? G.number + " / " + G.settings.goal : "Points: " + G.teams[me.i].points));
  else if (G.settings.trial) head.append(el("b", "", trialTime()));
  else head.append(tokens(me.all ? G.teams[G.turn] : G.teams[me.i]));
  if (G.phase !== "won") { const b = btn("Ⅱ", () => act("freeze")); b.setAttribute("aria-label", "Pause the game"); head.append(b) }
  const out = [];
  if (isPoints()) open_() ? pointsGuess(me, out) : pointsAnswer(me, out);
  else { open_() ? turn(me, out) : answer(me, out); ownTimeline(me, out) }
  main.replaceChildren(...out);
}

function soundRow() {
  const r = el("div", "row"), on = N.state === "playing";
  r.append(btn(on ? "Pause" : "Play", () => act("sound", {do: on ? "pause" : "play"})),
    btn("From start", () => act("sound", {do: "restart"})), btn("+30 s", () => act("sound", {do: "ahead"})));
  if (N.state === "searching") for (const b of r.children) b.disabled = true;
  return r;
}
const songState = () => !G.settings.sound ? "" : N.state === "error" ? N.message : N.state === "searching" ? "Finding the next song..." : "";
function titles(out) { if (!G.settings.sound) out.push(el("div", "name", G.song.title), el("p", "sub", G.song.artist)) }

/* somebody's turn: the guess, and stealing */
function turn(me, out) {
  const T = G.teams[G.turn], guess = G.phase === "guess", steal = !guess, mine = me.all || me.i === G.turn, snd = G.settings.sound;
  if (!steal || stealer != null && !G.thieves.includes(stealer)) stealer = null;
  const could = !me.all && steal && G.thieves.includes(me.i), passed = could && G.passed.includes(me.i);
  const thief = me.all ? stealer : could ? me.i : null, inn = could && G.steals.some(x => x.team === me.i);
  const finished = !me.all && G.places.includes(me.i) ? "You finished " + ord(G.places.indexOf(me.i) + 1) + ". The others play on." : "";
  let head, sub;
  if (guess) {
    head = me.all ? G.teams.length > 1 ? "Phone to " + T.name : "Where does it go?" : mine ? "Your turn" : own(T.name) + " turn";
    sub = finished || songState() || (!T.cards.length ? mine ? "Your first tile: any song fits." : T.name + " gets a first tile."
      : mine ? "Tap the place where the song belongs, then lock it in." : T.name + " is choosing. You can steal after that.");
  } else {
    const names = G.steals.map(x => G.teams[x.team].name);
    head = me.all ? stealer != null ? G.teams[stealer].name + ": where does it go?" : "Anyone stealing?" : mine ? "Locked in" : could ? "Steal it?" : own(T.name) + " turn";
    sub = me.all ? stealer != null ? "Tap a free place." : "Others can steal for 1 token."
      : mine ? names.length ? "Stealing: " + names.join(", ") : "The others can steal now."
      : inn ? "Your steal is in. Tap another free place to move it."
      : passed ? "You're not stealing. Tap a free place if you change your mind."
      : could ? (G.gap == null ? T.name + " ran out of time. " : "") + "Tap a free place to steal for 1 token."
      : finished || "No tokens, so you can't steal this time.";
  }
  out.push(el("h1", "", head), el("p", "sub" + (N.state === "error" && snd && guess ? " bad" : ""), sub));
  if (roundNews()) out.push(el("p", "news", roundNews()));
  titles(out);
  if (mine && snd && guess) out.push(soundRow());
  if (me.all && steal) {
    const r = el("div", "row");
    for (const i of G.thieves) { const t = G.teams[i];
      r.append(G.steals.some(x => x.team === i) ? btn("Cancel " + own(t.name) + " steal", () => act("unsteal", {team: i}))
        : btn(t.name + " steals", () => { stealer = stealer === i ? null : i; draw() }, stealer === i ? "on" : "")) }
    out.push(r);
  }
  const line = withId(el("div"), "line");
  for (let i = 0; i <= T.cards.length; i++) {
    const at = G.gap === i, s = G.steals.find(x => x.gap === i), mySteal = s && s.team === thief;
    const text = at ? (T.cards.length ? T.name : "First tile") + (steal ? " (locked)" : mine ? " ✓" : "")
      : s ? G.teams[s.team].name + " steals" : between(T.cards, i);
    const g = btn(text, () => guess ? act("place", {gap: i}) : mySteal ? act("unsteal", {team: thief})
      : act("place", {gap: i, team: thief}).then(() => { if (me.all) { stealer = null; draw() } }), "gap" + (at ? " me" : s ? " st" : ""));
    g.disabled = !(guess ? mine : thief != null && !at && (!s || mySteal));
    if (at || s) g.style.opacity = 1;
    line.append(g);
    if (i < T.cards.length) line.append(card(T.cards[i]));
  }
  form = mine ? guess : SPEAKER() != null;
  if (form && !mine) $("after").append(line); else out.push(line);  // the fields come before a long timeline
  $("after").append(missed(T));
  if (mine && guess) {
    const x = el("div", "row"), skip = btn("Skip (1 token)", () => act("skip"), "quiet");
    x.style.marginTop = "18px"; skip.disabled = T.tokens < 1;
    x.append(...G.settings.trial ? [] : [skip], btn("Doesn't play: swap", () => act("swap"), "quiet"));
    if (T.tokens > 2) x.append(btn("Buy this tile (3 tokens)", () => act("buy"), "quiet"));
    $("after").append(x);
    const b = btn("Lock in", () => act("lock", typed()), "key");
    b.disabled = G.gap == null; bottom(b);
  }
  if (steal && me.all) bottom(btn("Reveal", () => act("reveal"), "key"));
  if (could && !passed && !inn) bottom(btn("No steal", () => act("no_steal", {team: me.i})));
}

function theSong(out) {
  const s = G.song;
  out.push(el("div", "big", s.year), el("div", "name", s.title), el("p", "sub", s.artist + " · " + s.genre + (s.anime ? " · " + s.anime : "")));
}
function reportButton() { const b = btn("Report this song", openReport, "quiet"); b.style.marginTop = "12px"; return b }
const again = () => btn("Rematch: same players and settings", () => act("rematch"), "key");

function answer(me, out) {
  const w = G.result.winner, T = G.teams[G.turn], mine = me.all || me.i === G.turn;
  theSong(out);
  out.push(el("p", "say " + (w == null ? "no" : me.all || w === me.i ? "good" : ""), verdict(T.name + " got it right.")));
  if (roundNews()) out.push(el("p", "news", roundNews()));
  out.push(namingResult());
  if (G.phase === "won" && G.can_go_on) {
    out.push(el("p", "sub", "Do you want to continue with the remaining players?"));
    bottom(btn("Continue for " + nextPlace() + " place", () => act("go_on"), "key"), btn("End here", () => act("quit")));
  } else if (G.phase === "won") {
    if (G.teams.length > 2) out.push(el("p", "sub", order()));
    out.push(el("p", "sub", "Or start a new game on the TV.")); bottom(again());
  } else if (mine) {
    if (dev) for (const [text, body, on] of bonuses()) { const b = btn(text, () => act("bonus", body), on ? "on" : ""); b.style.width = "100%"; out.push(b) }
    else if (bonuses().length) out.push(el("p", "sub", "Was the check wrong? Fix it on the main screen."));
    bottom(btn("Next song", () => act("next"), "key"));
  } else out.push(el("p", "sub", T.name + " starts the next song."));
  out.push(factBox(), reportButton());
}

function ownTimeline(me, out) {
  if (me.all || open_() && me.i === G.turn && G.phase === "guess" || G.phase === "steal" && me.i === G.turn) return;
  const t = G.teams[me.i], d = el("details"), l = withId(el("div", "stack"), "own");
  d.open = ownOpen; d.ontoggle = () => ownOpen = d.open;
  if (!t.cards.length && !(t.missed || []).length) d.hidden = true;
  d.append(el("summary", "", "Your timeline (" + t.cards.length + " of " + G.settings.goal + ")"), l);
  t.cards.forEach(c => l.append(card(c))); l.append(missed(t));
  out.push(d);
}

/* points mode: everyone answers every song */
let mineId = null, places = {};  // what was chosen with this phone; the game keeps it secret from others
function chosen(i, gap) {
  const id = G.began + "/" + G.round;
  if (id !== mineId) { mineId = id; places = {};
    try { const old = JSON.parse(localStorage.songsterPlaces || "{}"); if (old.id === id) places = old.places } catch (e) {} }
  if (gap === undefined) return places[i];
  places[i] = gap;
  try { localStorage.songsterPlaces = JSON.stringify({id, places}) } catch (e) {}
}
function pointsGuess(me, out) {
  const i = answering(), waiting = G.teams.filter((t, n) => !G.locked[n]).map(t => t.name), locked = i == null || G.locked[i];
  const name = i == null ? "" : G.teams[i].name;
  out.push(el("h1", "", locked ? "Locked in" : me.all && G.teams.length > 1 ? "Phone to " + name : "Where does it go?"));
  out.push(el("p", "sub" + (N.state === "error" ? " bad" : ""), songState()
    || (locked ? "Still thinking: " + listed(waiting) + "." : "Song " + G.number + " of " + G.settings.goal + ". Tap the right place: 3 points, one place off: 1 point.")));
  titles(out);
  if (G.settings.sound) out.push(soundRow());
  const line = withId(el("div"), "line"), at = i == null ? null : chosen(i);
  G.line.forEach((c, n) => line.append(gap(n), card(c)));
  line.append(gap(G.line.length));
  function gap(n) {
    const g = btn(at === n ? name + " ✓" : between(G.line, n),
      () => act("place", {team: i, gap: n}).then(ok => { if (ok) { chosen(i, n); draw() } }), "gap" + (at === n ? " me" : ""));
    g.disabled = locked; if (at === n) g.style.opacity = 1;
    return g;
  }
  $("after").append(line);
  form = !locked;
  const x = el("div", "row"); x.style.marginTop = "18px";
  if (!me.all && locked) x.append(btn("Change my answer", () => act("unlock", {team: i})));
  x.append(btn("Doesn't play: swap", () => act("swap"), "quiet")); $("after").append(x);
  if (!locked) { const b = btn("Lock in", () => act("lock", {team: i, ...typed()}), "key"); b.disabled = at == null; bottom(b) }
}
function pointsAnswer(me, out) {
  theSong(out);
  const won = G.phase === "won", s = me.all ? null : G.scores[me.i];
  if (won) out.push(el("p", "say good", winners()));
  if (s) {
    out.push(el("p", "say " + (s.points ? "good" : "no"), "+" + s.points + (s.points === 1 ? " point" : " points")));
    const b = el("div", "naming");
    if (s.place === 1) b.append(el("p", "near", "≈ One place off"));
    for (const [ok, text] of [...(s.place === 1 ? [] : [[s.place, s.place ? "Right place" : s.gap == null ? "No place chosen" : "Wrong place"]]), ...marks(s)])
      b.append(el("p", ok ? "good" : "no", (ok ? "✓ " : "✗ ") + text));
    out.push(b);
  }
  out.push(scoreTable(me.all ? null : me.i), factBox(), reportButton());
  if (won) bottom(again()); else bottom(btn("Next song", () => act("next"), "key"));
}

document.addEventListener("visibilitychange", poll);
draw(); poll(); setInterval(poll, 1000);
</script></body></html>"""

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
