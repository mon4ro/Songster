#!/usr/bin/env python3
"""
Song test: do you know these 300 songs, and are the years right?

Run:   python3 song_test.py
Stop:  Ctrl + C  (progress is saved after every song)

While you rate songs in the browser, a background job looks up each song's
first release year in MusicBrainz and its listener count in ListenBrainz.
Needs only Python 3.8 or newer. Nothing to install.

Files it creates, next to this script:
  song_test_data.json    your ratings and the lookups so far
  song_test_results.csv  one row per song
"""
import csv
import json
import os
import re
import ssl
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from random import Random

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # Songster: this is in dev/
DATA_FILE = os.path.join(HERE, "song_test_data.json")
CSV_FILE = os.path.join(HERE, "song_test_results.csv")
PORT = int(os.environ.get("SONG_TEST_PORT", "8765"))
MB_URL = os.environ.get("SONG_TEST_MB", "https://musicbrainz.org")
LB_URL = os.environ.get("SONG_TEST_LB", "https://api.listenbrainz.org")
PAUSE = float(os.environ.get("SONG_TEST_PAUSE", "1.1"))  # MusicBrainz: max 1 call/s
USER_AGENT = "TimelineSongTest/0.1 (personal hobby project)"

# region | genre | year | fame tier | artist | title
# Tier: 1 = nearly everyone, 2 = known to many, 3 = deeper cut.
# Classical uses the year of composition; everything else the first release.
SONGS = """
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
INT|rock|1988|3|Pixies|Where Is My Mind?
INT|rock|1991|1|Nirvana|Smells Like Teen Spirit
INT|rock|1991|2|R.E.M.|Losing My Religion
INT|rock|1994|3|Weezer|Buddy Holly
INT|rock|1995|1|Oasis|Wonderwall
INT|rock|2003|1|The White Stripes|Seven Nation Army
INT|rock|2003|2|The Killers|Mr. Brightside
INT|rock|2004|2|Franz Ferdinand|Take Me Out
INT|rock|2004|3|Arcade Fire|Rebellion (Lies)
INT|rock|2012|2|Imagine Dragons|Radioactive
INT|rock|2013|2|Arctic Monkeys|Do I Wanna Know?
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
FI|rock|1997|2|Ultra Bra|Minä suojelen sinua kaikelta
FI|rock|1998|2|Apulanta|Mitä kuuluu
FI|rock|1999|1|HIM|Join Me in Death
FI|rock|1999|2|Zen Café|Todella kaunis
FI|rock|2003|1|The Rasmus|In the Shadows
FI|rock|2003|1|Yö|Rakkaus on lumivalkoinen
FI|rock|2003|2|Egotrippi|Matkustaja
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


def load_songs():
    songs = []
    for line in SONGS.strip().splitlines():
        region, genre, year, tier, artist, title = line.split("|")
        songs.append({
            "id": artist + " - " + title, "region": region, "genre": genre,
            "year": int(year), "tier": int(tier), "artist": artist, "title": title,
        })
    Random(2026).shuffle(songs)  # same order for everyone who rates
    return songs


# ---------- saved data ----------

LOCK = threading.RLock()
STATUS = {"done": 0, "total": 0, "message": "Starting"}


def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {"lookups": {}, "ratings": {}}


def write_atomically(path, write, **kwargs):
    tmp = path + ".tmp"
    with open(tmp, "w", **kwargs) as f:
        write(f)
    os.replace(tmp, path)


def save_data():
    with LOCK:
        write_atomically(
            DATA_FILE,
            lambda f: json.dump(DATA, f, ensure_ascii=False, indent=1),
            encoding="utf-8")
        try:
            write_atomically(CSV_FILE, write_csv, encoding="utf-8-sig", newline="")
        except OSError:
            pass  # e.g. the CSV is open in Excel; the JSON file has everything


def write_csv(f):
    people = sorted(DATA["ratings"])
    out = csv.writer(f, delimiter=";")
    header = ["artist", "title", "region", "genre", "tier", "list_year",
              "musicbrainz_year", "listeners"]
    for p in people:
        header += [p + ": knows", p + ": year wrong"]
    out.writerow(header)
    for s in SONG_LIST:
        found = DATA["lookups"].get(s["id"], {})
        row = [s["artist"], s["title"], s["region"], s["genre"], s["tier"], s["year"],
               found.get("year") or "", found.get("listeners") or ""]
        for p in people:
            r = DATA["ratings"][p].get(s["id"], {})
            row += [r.get("knows", ""), "yes" if r.get("bad_year") else ""]
        out.writerow(row)


# ---------- lookups ----------

def fetch_json(url, body=None):
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.URLError as e:
        # Python from python.org on a Mac may lack certificates. The system's
        # curl has them, and still checks the connection properly.
        if not isinstance(getattr(e, "reason", None), ssl.SSLError):
            raise
    cmd = ["curl", "-sSf", "--max-time", "30", "-A", USER_AGENT,
           "-H", "Accept: application/json"]
    if data is not None:
        cmd += ["-H", "Content-Type: application/json", "--data-binary", "@-"]
    done = subprocess.run(cmd + [url], input=data, capture_output=True)
    if done.returncode:
        raise OSError(done.stderr.decode(errors="replace").strip())
    return json.loads(done.stdout)


def fetch_with_retry(url, body=None):
    for attempt in range(4):
        time.sleep(PAUSE if attempt == 0 else 5 * attempt)
        try:
            return fetch_json(url, body)
        except (OSError, ValueError):  # URLError and timeouts are OSErrors
            if attempt == 3:
                raise


def plain(text):
    """Lower case, no accents, no (bracketed) parts, letters and digits only."""
    full = unicodedata.normalize("NFKD", text.replace("&", " and ")).casefold()
    full = "".join(c for c in full if not unicodedata.combining(c))
    short = re.sub(r"[(\[].*?[)\]]", " ", full)

    def squash(t):
        return "".join(c for c in t if c.isalnum())
    return squash(short) or squash(full)


def look_up(song):
    """First release year in MusicBrainz, and listeners in ListenBrainz."""
    def quoted(t):
        return '"' + t.replace("\\", "\\\\").replace('"', '\\"') + '"'
    query = "recording:%s AND artist:%s" % (quoted(song["title"]), quoted(song["artist"]))
    want_title, want_artist = plain(song["title"]), plain(song["artist"])
    years, ids = [], []
    for page in range(3):
        result = fetch_with_retry(MB_URL + "/ws/2/recording?" + urllib.parse.urlencode(
            {"query": query, "fmt": "json", "limit": 100, "offset": page * 100}))
        for rec in result.get("recordings", []):
            credit = plain(" ".join(a.get("name", "") for a in rec.get("artist-credit", [])))
            if plain(rec.get("title", "")) != want_title or want_artist not in credit:
                continue
            ids.append(rec["id"])
            year = (rec.get("first-release-date") or "")[:4]
            if year.isdigit():
                years.append(int(year))
        if result.get("count", 0) <= (page + 1) * 100:
            break
    listeners = None
    if ids:
        try:
            counts = fetch_with_retry(LB_URL + "/1/popularity/recording",
                                      {"recording_mbids": ids[:100]})
            listeners = max((c.get("total_user_count") or 0 for c in counts), default=0)
        except (OSError, ValueError, AttributeError, TypeError):
            pass  # nice to have; the year is what matters
    return {"year": min(years) if years else None, "listeners": listeners,
            "matches": len(ids)}


def lookup_worker():
    todo = [s for s in SONG_LIST if s["genre"] != "classical"]
    STATUS["total"] = len(todo)
    failed_in_a_row = 0
    for s in todo:
        if s["id"] not in DATA["lookups"]:
            STATUS["message"] = "Checking years"
            try:
                found = look_up(s)
            except (OSError, ValueError) as e:
                failed_in_a_row += 1
                print("Lookup failed for %s: %s" % (s["id"], e))
                if failed_in_a_row >= 3:
                    STATUS["message"] = ("Year checks stopped: can't reach MusicBrainz. "
                                         "Restart later to finish; rating still works.")
                    return
                continue
            failed_in_a_row = 0
            with LOCK:
                DATA["lookups"][s["id"]] = found
                save_data()
        STATUS["done"] = sum(1 for t in todo if t["id"] in DATA["lookups"])
    missing = STATUS["total"] - STATUS["done"]
    STATUS["message"] = ("Year checks finished" if not missing else
                         "%d year checks failed; restart to retry" % missing)


# ---------- web page ----------

PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Song test</title>
<style>
:root{--bg:#f4f5f2;--ink:#1d2420;--soft:#5d6862;--line:#cfd5d0;--card:#fff;--go:#1f6b4f;--warn:#9a4a00}
@media (prefers-color-scheme:dark){:root{--bg:#151a17;--ink:#eaf0ec;--soft:#a0aca5;--line:#38423c;--card:#1e2521;--go:#7fd1ae;--warn:#f0ab63}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.5 system-ui,sans-serif}
main{max-width:680px;margin:0 auto;padding:28px 20px 60px}
[hidden]{display:none!important}
h1{font-size:24px;margin:0 0 8px}h2{font-size:18px;margin:28px 0 8px}
p{margin:0 0 14px}
button,input,.listen{font:inherit;color:inherit;border:1px solid var(--line);border-radius:8px;background:var(--card);padding:11px 16px}
button{cursor:pointer}
button:focus-visible,input:focus-visible,a:focus-visible{outline:3px solid var(--go);outline-offset:2px}
.top{display:flex;justify-content:space-between;gap:16px;color:var(--soft);font-size:15px}
.bar{height:5px;background:var(--line);border-radius:3px;margin:8px 0 34px}
.bar i{display:block;height:100%;background:var(--go);border-radius:3px;width:0}
#title{font-size:34px;line-height:1.2;font-weight:650;overflow-wrap:anywhere}
#artist{font-size:21px;color:var(--soft);margin:4px 0 18px}
.year{display:flex;align-items:baseline;flex-wrap:wrap;gap:4px 14px;min-height:62px}
#year{font-size:28px;font-variant-numeric:tabular-nums}
#check{color:var(--soft);font-size:15px}#check.warn{color:var(--warn);font-weight:600}
.rate{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:14px 0 12px}
.rate button{padding:18px 8px}
.rate .on,#bad.on{border-color:var(--go);box-shadow:inset 0 0 0 2px var(--go)}
.row{display:flex;flex-wrap:wrap;gap:10px}
.listen{text-decoration:none;display:inline-block}
kbd{font:13px ui-monospace,monospace;color:var(--soft);margin-left:5px}
#status{margin-top:34px;color:var(--soft);font-size:15px}
table{border-collapse:collapse;width:100%;font-size:15px}
th,td{text-align:left;padding:7px 10px 7px 0;border-bottom:1px solid var(--line);vertical-align:top}
.n{text-align:right;font-variant-numeric:tabular-nums}
@media(max-width:480px){#title{font-size:27px}kbd{display:none}.rate button{padding:16px 4px}}
</style></head><body><main>
<section id="start">
<h1>Do you know these songs?</h1>
<p>300 songs, about 15 to 20 minutes. Answer for yourself, honestly: would you recognise the song if it played? You can stop at any time and continue later.</p>
<form id="who"><div class="row"><input id="name" placeholder="Your name" aria-label="Your name" maxlength="30" required autocomplete="off"><button>Start</button></div></form>
<p id="others" style="margin-top:14px;color:var(--soft)"></p>
</section>
<section id="quiz" hidden>
<div class="top"><span id="count"></span><button id="toResults" style="padding:3px 10px">Results</button></div>
<div class="bar"><i id="fill"></i></div>
<div id="title"></div><div id="artist"></div>
<div class="year"><span id="year"></span><span id="check"></span></div>
<div class="rate">
<button data-k="yes">Know it<kbd>1</kbd></button>
<button data-k="maybe">Rings a bell<kbd>2</kbd></button>
<button data-k="no">No idea<kbd>3</kbd></button></div>
<div class="row"><button id="bad" aria-pressed="false">Year is wrong<kbd>Y</kbd></button>
<a class="listen" id="listen" target="_blank" rel="noopener">Find in Apple Music</a>
<button id="back">Back<kbd>&larr;</kbd></button></div>
</section>
<section id="results" hidden>
<h1 id="rTitle"></h1><p id="rIntro"></p>
<div class="row"><button id="resume">Continue rating</button><button id="switch">Someone else's turn</button></div>
<div id="tables"></div></section>
<div id="status" role="status"></div>
</main><script>
const $=id=>document.getElementById(id);
let S,me="",pos=0,bad=false,view="start";
const mine=()=>S.ratings[me]||{};
async function load(){S=await(await fetch("/api/state")).json()}
function show(v){view=v;for(const x of["start","quiz","results"])$(x).hidden=x!==v}
function names(){const n=Object.keys(S.ratings);$("others").textContent=n.length?"Already started: "+n.join(", ")+". Type the same name to continue.":""}
function nextOpen(from){for(let i=0;i<S.songs.length;i++){const j=(from+i)%S.songs.length;if(!mine()[S.songs[j].id])return j}return -1}
function yearCheck(s){
 const c=$("check");c.className="";
 if(s.genre==="classical"){c.textContent="year composed";return}
 const f=S.lookups[s.id];
 if(!f){c.textContent="not checked yet";return}
 if(!f.year){c.textContent="not found in MusicBrainz";return}
 if(f.year===s.year){c.textContent="MusicBrainz agrees";return}
 c.textContent="MusicBrainz says "+f.year;if(Math.abs(f.year-s.year)>1)c.className="warn"}
function draw(){
 const s=S.songs[pos],r=mine()[s.id];bad=!!(r&&r.bad_year);
 const n=Object.keys(mine()).length;
 $("count").textContent=n+" of "+S.songs.length+" rated";
 $("fill").style.width=100*n/S.songs.length+"%";
 $("title").textContent=s.title;$("artist").textContent=s.artist;$("year").textContent=s.year;
 yearCheck(s);drawBad();
 document.querySelectorAll(".rate button").forEach(b=>b.classList.toggle("on",!!r&&r.knows===b.dataset.k));
 $("listen").href="https://music.apple.com/fi/search?term="+encodeURIComponent(s.artist+" "+s.title)}
function drawBad(){$("bad").classList.toggle("on",bad);$("bad").setAttribute("aria-pressed",bad)}
let busy=false;
async function rate(k){
 if(busy)return;busy=true;
 const s=S.songs[pos],r={knows:k,bad_year:bad};
 try{
  const a=await fetch("/api/rate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({person:me,id:s.id,...r})});
  if(!a.ok)throw 0;
  (S.ratings[me]=S.ratings[me]||{})[s.id]=r;
  const j=nextOpen(pos+1);if(j<0)results();else{pos=j;hist.push(s.id);draw()}
 }catch(e){$("status").textContent="Not saved: is the program still running in Terminal?"}
 busy=false}
let hist=[];
function back(){const id=hist.pop();if(id){pos=S.songs.findIndex(s=>s.id===id);draw()}}
function table(title,key,label){
 const g={};for(const s of S.songs){const r=mine()[s.id];if(!r)continue;const k=key(s);const o=g[k]=g[k]||{n:0,yes:0,maybe:0};o.n++;if(r.knows==="yes")o.yes++;if(r.knows==="maybe")o.maybe++}
 const rows=Object.keys(g).sort().map(k=>[k,g[k].n,Math.round(100*g[k].yes/g[k].n)+"%",Math.round(100*g[k].maybe/g[k].n)+"%"]);
 return make(title,[label,"Songs","Know it","Rings a bell"],rows)}
function make(title,head,rows){
 const d=document.createElement("div"),h=document.createElement("h2"),t=document.createElement("table");h.textContent=title;d.append(h,t);
 const add=(cells,tag)=>{const tr=t.insertRow();cells.forEach((c,i)=>{const e=document.createElement(tag);e.textContent=c;if(i&&/^\d+%?$/.test(rows[0]&&rows[0][i]))e.className="n";tr.append(e)})};
 add(head,"th");rows.forEach(r=>add(r,"td"));return d}
function results(){
 show("results");const all=Object.values(mine()),yes=all.filter(r=>r.knows==="yes").length;
 $("rTitle").textContent=me+": "+(all.length?Math.round(100*yes/all.length)+"% known":"nothing rated yet");
 $("rIntro").textContent=all.length+" of "+S.songs.length+" rated. Everything is saved in song_test_results.csv, next to the program.";
 $("resume").hidden=nextOpen(0)<0;
 const T=$("tables");T.replaceChildren();if(!all.length)return;
 T.append(table("By fame",s=>["","1 Nearly everyone","2 Known to many","3 Deeper cut"][s.tier],"Expected"),
  table("By genre",s=>(s.region==="FI"?"Finnish: ":"International: ")+s.genre,"Genre"),
  table("By decade",s=>s.year<1920?"Before 1920":Math.floor(s.year/10)*10+"s","Decade"));
 const off=S.songs.filter(s=>{const f=S.lookups[s.id];return(f&&f.year&&Math.abs(f.year-s.year)>1)||(mine()[s.id]||{}).bad_year});
 if(off.length)T.append(make("Years to settle",["Song","Listed","MusicBrainz","You"],off.map(s=>[s.artist+" – "+s.title,s.year,(S.lookups[s.id]||{}).year||"–",(mine()[s.id]||{}).bad_year?"wrong":""])))}
$("who").onsubmit=e=>{e.preventDefault();me=$("name").value.trim();if(!me)return;hist=[];$("name").blur();const j=nextOpen(0);if(j<0)results();else{pos=j;show("quiz");draw()}};
document.querySelectorAll(".rate button").forEach(b=>b.onclick=()=>rate(b.dataset.k));
$("bad").onclick=()=>{bad=!bad;drawBad()};$("back").onclick=back;$("toResults").onclick=results;
$("resume").onclick=()=>{pos=Math.max(0,nextOpen(pos));show("quiz");draw()};
$("switch").onclick=()=>{$("name").value="";names();show("start");$("name").focus()};
addEventListener("keydown",e=>{if(view!=="quiz"||e.metaKey||e.ctrlKey||e.altKey||e.repeat)return;
 const k={"1":"yes","2":"maybe","3":"no"}[e.key];if(k)rate(k);else if(e.key.toLowerCase()==="y"){bad=!bad;drawBad()}else if(e.key==="ArrowLeft")back()});
async function poll(){try{const p=await(await fetch("/api/progress")).json();S.lookups=p.lookups;
 $("status").textContent=p.status.message+" ("+p.status.done+" of "+p.status.total+" songs)";if(view==="quiz")yearCheck(S.songs[pos])}
 catch(e){$("status").textContent="Lost contact with the program. Is it still running in Terminal?"}}
load().then(()=>{names();$("name").focus();poll();setInterval(poll,4000)});
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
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

    def do_GET(self):
        with LOCK:
            if self.path == "/":
                self.reply(PAGE.encode(), "text/html")
            elif self.path == "/api/state":
                self.reply({"songs": SONG_LIST, **DATA})
            elif self.path == "/api/progress":
                self.reply({"lookups": DATA["lookups"], "status": STATUS})
            else:
                self.reply({"error": "not found"}, code=404)

    def do_POST(self):
        if (self.path != "/api/rate"
                or self.headers.get("Content-Type") != "application/json"):
            return self.reply({"error": "not found"}, code=404)
        try:
            r = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            person, song = r["person"].strip()[:30], r["id"]
            if not person or song not in SONG_IDS or r["knows"] not in ("yes", "maybe", "no"):
                raise ValueError
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.reply({"error": "bad request"}, code=400)
        with LOCK:
            DATA["ratings"].setdefault(person, {})[song] = {
                "knows": r["knows"], "bad_year": bool(r.get("bad_year"))}
            save_data()
        self.reply({"ok": True})


SONG_LIST = load_songs()
SONG_IDS = {s["id"] for s in SONG_LIST}
DATA = {"lookups": {}, "ratings": {}}


def main():
    global DATA
    DATA = load_data()
    address = "http://localhost:%d" % PORT
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        sys.exit("Port %d is in use. Is the test already running? Try %s" % (PORT, address))
    threading.Thread(target=lookup_worker, daemon=True).start()
    print("Song test is running at %s\nPress Ctrl + C to stop." % address)
    if "--no-browser" not in sys.argv:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        with LOCK:
            print("\nStopped. Your ratings are saved in %s" % CSV_FILE)


if __name__ == "__main__":
    main()
