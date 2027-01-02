#!/usr/bin/env python3
"""
Overnight indexer: builds the full song list for the timeline game.

Run:   python3 build_songs.py
Stop:  Ctrl + C  (run it again to continue where it stopped)

For each artist it
1. finds the artist in MusicBrainz (country, start year),
2. asks ListenBrainz which of their songs most people listen to,
3. asks MusicBrainz for the first release years, all songs in one request.

songs.json is updated every minute, so the game can use it before the end.
Earlier progress in build_cache.json is used, so keep it in the same folder.

Keeps a Mac awake while it runs (leave the lid open and the charger in).
Needs only Python 3.8 or newer. Nothing to install.
Creates songs.json (for the game), songs.csv and build_cache.json.
"""
import csv
import json
import os
import random
import re
import ssl
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_FILE = os.path.join(HERE, "build_cache.json")
JSON_FILE = os.path.join(HERE, "songs.json")
CSV_FILE = os.path.join(HERE, "songs.csv")
MB = os.environ.get("SONGS_MB", "https://musicbrainz.org")
LB = os.environ.get("SONGS_LB", "https://api.listenbrainz.org")
PAUSE = float(os.environ.get("SONGS_PAUSE", "1.1"))  # MusicBrainz: max 1 call/s
AGENT = "TimelineSongIndexer/0.1 (personal hobby project)"
THIS_YEAR = time.localtime().tm_year

# Artists by genre. * = big name, up to 12 songs. Others get up to 6.
ARTISTS = {
"INT": {
"pop": """*The Beatles; *ABBA; *Michael Jackson; *Madonna; *Elton John; The Beach Boys; Simon & Garfunkel; Carpenters; Bee Gees; Neil Diamond; Frank Sinatra; Dean Martin; Nat King Cole; Doris Day; The Everly Brothers; Roy Orbison; Nancy Sinatra; Dusty Springfield; Tom Jones; Cliff Richard; The Monkees; The Mamas & the Papas; Petula Clark; Édith Piaf; Paul Anka; Connie Francis; Harry Belafonte; Olivia Newton-John; Boney M.; Blondie; Billy Joel; Carly Simon; Rod Stewart; Paul Simon; Cyndi Lauper; Wham!; George Michael; Duran Duran; Culture Club; Eurythmics; a-ha; Pet Shop Boys; Tears for Fears; Kate Bush; Phil Collins; Whitney Houston; Tina Turner; Roxette; Alphaville; Modern Talking; Rick Astley; Kylie Minogue; Bananarama; Kim Wilde; Sandra; Spandau Ballet; Simply Red; Enya; Céline Dion; Mariah Carey; Shania Twain; Dolly Parton; Johnny Cash; Spice Girls; Backstreet Boys; *NSYNC; Take That; Boyzone; Ace of Base; Aqua; Robbie Williams; Britney Spears; Christina Aguilera; Jennifer Lopez; Ricky Martin; Shakira; Cher; Natalie Imbruglia; The Cardigans; Alanis Morissette; The Corrs; Dido; Avril Lavigne; Pink; Kelly Clarkson; Beyoncé; Rihanna; *Lady Gaga; Katy Perry; Justin Timberlake; Nelly Furtado; Gwen Stefani; Amy Winehouse; Adele; Coldplay; Maroon 5; Taylor Swift; Ed Sheeran; Bruno Mars; Justin Bieber; Ariana Grande; Miley Cyrus; Ellie Goulding; Lorde; Sia; Sam Smith; Lana Del Rey; Robyn; Dua Lipa; Harry Styles; The Weeknd; Billie Eilish; Olivia Rodrigo; Sabrina Carpenter; Chappell Roan; Post Malone; Shawn Mendes; Lewis Capaldi""",
"rock": """*Queen; *The Rolling Stones; *Led Zeppelin; *David Bowie; *U2; *AC/DC; *Guns N' Roses; *Nirvana; *Elvis Presley; Chuck Berry; Little Richard; Buddy Holly; Jerry Lee Lewis; Bill Haley & His Comets; Bob Dylan; The Who; The Kinks; The Animals; The Doors; The Jimi Hendrix Experience; Cream; Creedence Clearwater Revival; Janis Joplin; Jefferson Airplane; The Byrds; Santana; Deep Purple; The Velvet Underground; Neil Young; Eagles; Fleetwood Mac; Lynyrd Skynyrd; Aerosmith; KISS; T. Rex; Sweet; Slade; Electric Light Orchestra; Status Quo; ZZ Top; Bruce Springsteen; Tom Petty and the Heartbreakers; Boston; Foreigner; Journey; Toto; Heart; Thin Lizzy; Patti Smith; Iggy Pop; Talking Heads; The Police; Dire Straits; Bryan Adams; Bon Jovi; Europe; Van Halen; Def Leppard; Whitesnake; Billy Idol; INXS; Midnight Oil; R.E.M.; Red Hot Chili Peppers; Pearl Jam; Soundgarden; Alice in Chains; The Smashing Pumpkins; The Cranberries; Lenny Kravitz; Weezer; Foo Fighters; Muse; Garbage; Nickelback; Creed; 3 Doors Down; My Chemical Romance; Fall Out Boy; Paramore; Panic! at the Disco; Imagine Dragons; Twenty One Pilots; Hozier; Måneskin""",
"indie": """Oasis; Radiohead; The Cure; Joy Division; The Smiths; Pixies; Blur; Pulp; The Verve; Beck; Placebo; The White Stripes; The Strokes; The Killers; Franz Ferdinand; Arctic Monkeys; Kings of Leon; Snow Patrol; The Hives; Mando Diao; Arcade Fire; The Black Keys; Florence + the Machine; Tame Impala""",
"punk": """*Ramones; *The Clash; *Green Day; Sex Pistols; The Stooges; Buzzcocks; The Damned; The Undertones; Stiff Little Fingers; Dead Kennedys; Black Flag; Misfits; Bad Brains; Descendents; Social Distortion; Bad Religion; The Exploited; NOFX; The Offspring; Rancid; Pennywise; blink-182; Sum 41; Dropkick Murphys; Rise Against; Anti-Flag; Billy Talent""",
"metal": """*Metallica; *Iron Maiden; *Black Sabbath; Judas Priest; Motörhead; Ozzy Osbourne; Dio; Rainbow; Scorpions; Accept; W.A.S.P.; Mötley Crüe; Twisted Sister; Manowar; Saxon; Venom; Slayer; Megadeth; Anthrax; Testament; Pantera; Sepultura; Helloween; Blind Guardian; Mercyful Fate; King Diamond; Yngwie Malmsteen; Faith No More; Rage Against the Machine; Type O Negative; Paradise Lost; My Dying Bride; Death; Cannibal Corpse; Entombed; At the Gates; In Flames; Dark Tranquillity; Opeth; Meshuggah; Mayhem; Darkthrone; Emperor; Burzum; Immortal; Dimmu Borgir; Cradle of Filth; Satyricon; Korn; Limp Bizkit; Deftones; Marilyn Manson; Rammstein; System of a Down; Slipknot; Linkin Park; Disturbed; Evanescence; Within Temptation; HammerFall; Sabaton; Amon Amarth; Mastodon; Gojira; Lamb of God; Trivium; Bullet for My Valentine; Avenged Sevenfold; Killswitch Engage; Volbeat; Ghost; Bring Me the Horizon; Sleep Token; Spiritbox""",
"jazz": """*Louis Armstrong; *Miles Davis; *Ella Fitzgerald; Duke Ellington; Billie Holiday; Benny Goodman; Glenn Miller; Count Basie; Cab Calloway; Fats Waller; Django Reinhardt; Coleman Hawkins; Lester Young; Art Tatum; Charlie Parker; Dizzy Gillespie; Thelonious Monk; Bud Powell; The Dave Brubeck Quartet; John Coltrane; Charles Mingus; Sonny Rollins; Cannonball Adderley; Art Blakey & The Jazz Messengers; Horace Silver; Chet Baker; Bill Evans; Stan Getz; Nina Simone; Sarah Vaughan; Peggy Lee; Julie London; Wes Montgomery; Jimmy Smith; Lee Morgan; Herbie Hancock; Wayne Shorter; Oscar Peterson; Ornette Coleman; Vince Guaraldi Trio; Antônio Carlos Jobim; Weather Report; Chick Corea; Return to Forever; Mahavishnu Orchestra; Keith Jarrett; Pat Metheny Group; Jaco Pastorius; George Benson; Diana Krall; Norah Jones; Esbjörn Svensson Trio; Jamie Cullum; Gregory Porter; Esperanza Spalding; Kamasi Washington; Snarky Puppy""",
"hip-hop": """*Eminem; The Sugarhill Gang; Grandmaster Flash & The Furious Five; Afrika Bambaataa; Run‐D.M.C.; Beastie Boys; LL Cool J; Public Enemy; N.W.A; Ice‐T; Eric B. & Rakim; De La Soul; A Tribe Called Quest; Salt‐N‐Pepa; MC Hammer; Vanilla Ice; Cypress Hill; House of Pain; Ice Cube; Dr. Dre; Snoop Dogg; Warren G; 2Pac; The Notorious B.I.G.; Wu‐Tang Clan; Nas; Mobb Deep; JAY‐Z; Coolio; Will Smith; Fugees; Busta Rhymes; Missy Elliott; DMX; OutKast; Ludacris; Nelly; 50 Cent; The Game; Kanye West; Lil Wayne; T.I.; Flo Rida; Kid Cudi; Drake; Nicki Minaj; Macklemore & Ryan Lewis; Kendrick Lamar; J. Cole; A$AP Rocky; Travis Scott; Cardi B; Lil Nas X; Doja Cat; Tyler, the Creator; MF DOOM; The Roots; Black Eyed Peas; Stormzy; MC Solaar; Die Fantastischen Vier""",
"soul/funk/disco": """*Stevie Wonder; *Marvin Gaye; *Prince; Ray Charles; Sam Cooke; James Brown; Aretha Franklin; Otis Redding; The Supremes; The Temptations; Four Tops; Smokey Robinson & The Miracles; Ben E. King; Wilson Pickett; Etta James; The Jackson 5; Diana Ross; Al Green; Bill Withers; Curtis Mayfield; Isaac Hayes; Barry White; Sly & the Family Stone; Parliament; Funkadelic; Earth, Wind & Fire; Kool & the Gang; Commodores; Lionel Richie; Chic; Sister Sledge; Gloria Gaynor; Village People; KC and the Sunshine Band; The Trammps; Rose Royce; Wild Cherry; Rick James; Chaka Khan; Cameo; Hall & Oates; Sade; Terence Trent D'Arby; Boyz II Men; TLC; En Vogue; Destiny's Child; Lauryn Hill; Alicia Keys; D'Angelo; Erykah Badu; Jamiroquai; Usher; Mary J. Blige; John Legend; Frank Ocean; Mark Ronson; Silk Sonic""",
"electronic": """*Daft Punk; *Depeche Mode; Kraftwerk; Jean‐Michel Jarre; Giorgio Moroder; Donna Summer; Gary Numan; The Human League; New Order; Yazoo; Erasure; Orchestral Manoeuvres in the Dark; Yello; Snap!; 2 Unlimited; Technotronic; Culture Beat; Haddaway; Corona; Scooter; Robert Miles; Faithless; Underworld; The Chemical Brothers; The Prodigy; Fatboy Slim; Massive Attack; Portishead; Moby; Aphex Twin; Orbital; Röyksopp; Air; Basement Jaxx; Eiffel 65; Gigi D'Agostino; ATB; Tiësto; Gorillaz; Justice; LCD Soundsystem; deadmau5; David Guetta; Calvin Harris; Avicii; Swedish House Mafia; Skrillex; Kygo; Disclosure; Flume; Major Lazer; Fred again..""",
"progressive": """*Pink Floyd; *Genesis; Yes; King Crimson; Emerson, Lake & Palmer; Jethro Tull; Rush; Marillion; Camel; Gentle Giant; Van der Graaf Generator; Supertramp; Asia; The Alan Parsons Project; The Moody Blues; Mike Oldfield; Focus; Premiata Forneria Marconi; Renaissance; Caravan; Soft Machine; Dream Theater; Tool; Queensrÿche; Porcupine Tree; Steven Wilson; Symphony X; Pain of Salvation; Riverside; Haken; Leprous; Karnivool; The Mars Volta; Coheed and Cambria; Spock's Beard; Transatlantic; Ayreon; Anathema""",
"reggae/reggaeton": """*Bob Marley & The Wailers; Peter Tosh; Jimmy Cliff; Toots and the Maytals; Desmond Dekker; Burning Spear; Black Uhuru; Gregory Isaacs; Dennis Brown; UB40; Steel Pulse; Third World; Eddy Grant; Inner Circle; Maxi Priest; Aswad; Big Mountain; Ziggy Marley; Damian Marley; Shaggy; Shabba Ranks; Chaka Demus & Pliers; Buju Banton; Beenie Man; Sean Paul; Wayne Wonder; Matisyahu; Daddy Yankee; Don Omar; Wisin & Yandel; Tego Calderón; Luis Fonsi; J Balvin; Maluma; Ozuna; Nicky Jam; Bad Bunny; KAROL G; Rauw Alejandro; Becky G""",
},
"FI": {
"iskelmä": """*Olavi Virta; *Katri Helena; *Irwin Goodman; Georg Malmstén; Tapio Rautavaara; Annikki Tähti; Brita Koivunen; Laila Kinnunen; Reijo Taipale; Eino Grön; Esko Rahkonen; Eila Hellevaara; Tapani Kansa; Danny; Kirka; Marion; Fredi; Markku Aro; Carola; Vesa‐Matti Loiri; Juha Vainio; Hector; Pepe Willberg; Paula Koivuniemi; Matti ja Teppo; Topi Sorsakoski & Agents; Arja Koriseva; Jari Sillanpää; Kake Randelin; Joel Hallikainen; Kikka; Anneli Saaristo; Suvi Teräsniska; Lauri Tähkä; Juha Tapio; Anna Eriksson""",
"pop": """*PMMP; *Jenni Vartiainen; Kaija Koo; Aikakone; Movetron; Taikapeili; Nylon Beat; Tiktak; Maija Vilkkumaa; Chisu; Anna Puu; Anna Abreu; Antti Tuisku; Samuli Putro; Irina; Laura Närhi; Haloo Helsinki!; Vesala; Sanni; Evelina; BEHM; Erika Vikman; Käärijä; Ellinoora; Arttu Wiskari; Robin; Alma; Saara Aalto; KUUMAA; Mirella; Abreu; Olavi Uusivirta; Pepe & Paradise; XL5; Gimmel; Tarot; Scandinavian Music Group; Ressu Redford""",
"rock": """*Eppu Normaali; *J. Karjalainen; *Juice Leskinen; *HIM; *The Rasmus; Hurriganes; Hassisen Kone; Ismo Alanko; Sielun Veljet; Popeda; Dingo; Hanoi Rocks; Leevi and the Leavings; Yö; Neljä Ruusua; Kolmas Nainen; Leningrad Cowboys; CMX; Don Huonot; Apulanta; Miljoonasade; Tehosekoitin; The 69 Eyes; Negative; Lovex; Sunrise Avenue; Poets of the Fall; Disco Ensemble; Lapko; Happoradio; Teleks; Kauko Röyhkä; Tuomari Nurmio; Ne Luumäet; Eläkeläiset; Pate Mustajärvi; Tuure Kilpeläinen ja Kaihon Karavaani; Reckless Love; Santa Cruz; Temple Balls""",
"indie": """Ultra Bra; Egotrippi; Zen Café; Pariisin Kevät; Maustetytöt; 22-Pistepirkko""",
"punk": """*Pelle Miljoona; Ratsia; Lama; Terveet Kädet; Kollaa Kestää; Klamydia; Maukka Perusjätkä; Riistetyt""",
"metal": """*Nightwish; *Children of Bodom; *Stratovarius; *Sonata Arctica; *Amorphis; *Sentenced; *Apocalyptica; *Lordi; Stone; Tarot; Impaled Nazarene; Beherit; Finntroll; Ensiferum; Korpiklaani; Turisas; Moonsorrow; Kotiteollisuus; Mokoma; Stam1na; Teräsbetoni; Viikate; Timo Rautiainen & Trio Niskalaukaus; Insomnium; Swallow the Sun; Wintersun; To/Die/For; Battle Beast; Beast in Black; Oranssi Pazuzu; Lost Society; Blind Channel; Kalmah; Norther; Thunderstone; Omnium Gatherum; Amoral; Eternal Tears of Sorrow; Poisonblack; Ghost Brigade; Diablo""",
"hip-hop": """*Cheek; *JVG; Raptori; Fintelligens; Kapasiteettiyksikkö; Paleface; Tulenkantajat; Avain; Asa; Petri Nygård; Steen1; Ruger Hauer; Pyhimys; Elastinen; Uniikki; Mikael Gabriel; Brädi; Gettomasa; Gasellit; Teflon Brothers; Notkea Rotta; Mariska; Adikia; Sexmane; Isac Elliot; william; Costee; VilleGalle""",
"electronic": """Darude; Bomfunk MC's; JS16; Jori Hulkkonen; Pan Sonic; Jimi Tenor; Vladislav Delay; Slow; K‐System; Yamboo""",
"progressive": """Wigwam; Tasavallan Presidentti; Pekka Pohjola; Jukka Tolonen; Kingston Wall; Finnforest; Haikara; Von Hertzen Brothers""",
"reggae/reggaeton": """Jukka Poika; Raappana; Soul Captain Band; Nopsajalka; Kapteeni Ä-ni; Puppa J""",
}}

# Songs by one-hit wonders and other artists where one song is the point.
SINGLES = """
FI:metal|Nightwish|Storytime
FI:metal|Nightwish|Last Ride of the Day
FI:metal|Nightwish|Élan
FI:metal|Nightwish|Endless Forms Most Beautiful
FI:metal|Nightwish|Noise
FI:metal|Stratovarius|Survive
FI:metal|Stratovarius|Unbreakable
FI:metal|Stratovarius|Father Time
FI:metal|Sonata Arctica|Flag in the Ground
FI:metal|Sonata Arctica|Don't Say a Word
FI:metal|Sonata Arctica|Paid in Full
FI:metal|Sonata Arctica|I Have a Right
FI:metal|Amorphis|Alone
FI:metal|Amorphis|My Kantele
FI:metal|Amorphis|Silver Bride
FI:metal|Amorphis|The Bee
FI:metal|Amorphis|Death of a King
FI:metal|Sentenced|Noose
FI:metal|Apocalyptica|Not Strong Enough
FI:metal|Apocalyptica|I'm Not Jesus
metal|Gojira|Stranded
metal|Gojira|Silvera
metal|Gojira|Amazonia
metal|Opeth|Ghost of Perdition
progressive|Dream Theater|The Spirit Carries On
progressive|Dream Theater|Metropolis—Part I: “The Miracle and the Sleeper”
pop|Judy Garland|Over the Rainbow
pop|Bing Crosby|White Christmas
pop|Marlene Dietrich|Lili Marleen
pop|Domenico Modugno|Nel blu, dipinto di blu
pop|The Chordettes|Mr. Sandman
pop|Ritchie Valens|La Bamba
pop|The Ronettes|Be My Baby
pop|The Shangri-Las|Leader of the Pack
pop|The Turtles|Happy Together
pop|Scott McKenzie|San Francisco (Be Sure to Wear Flowers in Your Hair)
pop|Louis Armstrong|What a Wonderful World
pop|Frankie Valli|Can't Take My Eyes Off You
pop|Serge Gainsbourg|Je t'aime... moi non plus
pop|Don McLean|American Pie
pop|John Lennon|Imagine
pop|Mungo Jerry|In the Summertime
pop|Terry Jacks|Seasons in the Sun
pop|Carl Douglas|Kung Fu Fighting
pop|Baccara|Yes Sir, I Can Boogie
pop|The Buggles|Video Killed the Radio Star
pop|M|Pop Muzik
pop|Soft Cell|Tainted Love
pop|Kim Carnes|Bette Davis Eyes
pop|Dexys Midnight Runners|Come On Eileen
pop|Men at Work|Down Under
pop|Bonnie Tyler|Total Eclipse of the Heart
pop|Irene Cara|Flashdance... What a Feeling
pop|Nena|99 Luftballons
pop|F.R. David|Words
pop|Baltimora|Tarzan Boy
pop|Opus|Live Is Life
pop|Falco|Rock Me Amadeus
pop|Berlin|Take My Breath Away
pop|Bangles|Walk Like an Egyptian
pop|Jennifer Rush|The Power of Love
pop|Patrick Swayze|She's Like the Wind
pop|Bobby McFerrin|Don't Worry Be Happy
pop|Kaoma|Lambada
pop|Sinéad O'Connor|Nothing Compares 2 U
pop|Right Said Fred|I'm Too Sexy
pop|4 Non Blondes|What's Up?
pop|Los del Río|Macarena
pop|Seal|Kiss From a Rose
pop|Hanson|MMMBop
pop|Chumbawamba|Tubthumping
pop|Lou Bega|Mambo No. 5 (A Little Bit of...)
pop|Vengaboys|Boom, Boom, Boom, Boom!!
pop|Baha Men|Who Let the Dogs Out
pop|Las Ketchup|Aserejé
pop|O-Zone|Dragostea din tei
pop|t.A.T.u.|All the Things She Said
pop|Vanessa Carlton|A Thousand Miles
pop|Daniel Powter|Bad Day
pop|James Blunt|You're Beautiful
pop|Leona Lewis|Bleeding Love
pop|Duffy|Mercy
pop|Carly Rae Jepsen|Call Me Maybe
pop|Gotye|Somebody That I Used to Know
pop|PSY|Gangnam Style
pop|Pharrell Williams|Happy
pop|Luis Fonsi|Despacito
pop|Tones and I|Dance Monkey
pop|Loreen|Euphoria
pop|Alexander Rybak|Fairytale
rock|The Tornados|Telstar
rock|The Troggs|Wild Thing
rock|Steppenwolf|Born to Be Wild
rock|Procol Harum|A Whiter Shade of Pale
rock|Iron Butterfly|In-A-Gadda-Da-Vida
rock|Norman Greenbaum|Spirit in the Sky
rock|Free|All Right Now
rock|Shocking Blue|Venus
rock|Golden Earring|Radar Love
rock|Blue Öyster Cult|(Don't Fear) The Reaper
rock|Ram Jam|Black Betty
progressive|Kansas|Dust in the Wind
rock|Nazareth|Love Hurts
rock|The Knack|My Sharona
rock|Survivor|Eye of the Tiger
rock|Joan Jett & the Blackhearts|I Love Rock 'n' Roll
rock|Quiet Riot|Cum On Feel the Noize
rock|John Farnham|You're the Voice
rock|The Cult|She Sells Sanctuary
rock|Extreme|More Than Words
rock|Mr. Big|To Be With You
rock|Ugly Kid Joe|Everything About You
rock|Spin Doctors|Two Princes
rock|Joan Osborne|One of Us
rock|The Rembrandts|I'll Be There for You
rock|Semisonic|Closing Time
rock|The Calling|Wherever You Will Go
rock|Wheatus|Teenage Dirtbag
rock|Papa Roach|Last Resort
rock|Hoobastank|The Reason
rock|The Darkness|I Believe in a Thing Called Love
electronic|Black Box|Ride on Time
electronic|Mr. President|Coco Jamboo
electronic|La Bouche|Be My Lover
electronic|Alice Deejay|Better Off Alone
electronic|Stardust|Music Sounds Better With You
electronic|Darude|Sandstorm
electronic|Benny Benassi|Satisfaction
electronic|Eric Prydz|Call on Me
electronic|Stromae|Alors on danse
electronic|Inna|Hot
electronic|Alan Walker|Faded
soul/funk/disco|Percy Sledge|When a Man Loves a Woman
soul/funk/disco|Edwin Starr|War
soul/funk/disco|Boney M.|Ma Baker
soul/funk/disco|Patrick Hernandez|Born to Be Alive
soul/funk/disco|Lipps Inc.|Funkytown
soul/funk/disco|The Weather Girls|It's Raining Men
soul/funk/disco|Anita Ward|Ring My Bell
soul/funk/disco|Gnarls Barkley|Crazy
hip-hop|Kris Kross|Jump
hip-hop|Sir Mix-a-Lot|Baby Got Back
hip-hop|Skee-Lo|I Wish
hip-hop|Shaggy|Boombastic
hip-hop|Desiigner|Panda
FI:iskelmä|Viljo Vesterinen|Säkkijärven polkka
FI:iskelmä|Armi ja Danny|Tahdon olla sulle hellä
FI:iskelmä|Jamppa Tuominen|Aamu toi, ilta vei
FI:iskelmä|Frederik|Tsingis khan
FI:iskelmä|Rauli Badding Somerjoki|Paratiisi
FI:pop|Hausmylly|Se oli se
FI:pop|Bogart Co.|Princess
FI:pop|Samuli Edelmann|Peggy
FI:pop|Sir Elwoodin Hiljaiset Värit|Viimeisellä rannalla
FI:rock|Tumppi Varonen|Kotkan ruusu
FI:rock|Smack|Run Rabbit Run
FI:indie|The Crash|Lauren Caught My Eye
FI:indie|The Crash|Star
FI:indie|The Crash|Sugared
FI:indie|The Crash|New York
FI:indie|The Crash|Still Alive
FI:indie|The Crash|Big Ass Love
"""

# Classical: composer | country | work | year composed. Years are from general
# knowledge, checked only against each composer's lifespan.
CLASSICAL = """
Claudio Monteverdi|IT|L'Orfeo: Toccata|1607
Johann Pachelbel|DE|Canon in D|1694
Henry Purcell|GB|Dido and Aeneas: When I am laid in earth|1689
Antonio Vivaldi|IT|The Four Seasons: Spring|1725
Antonio Vivaldi|IT|The Four Seasons: Summer (Presto)|1725
Antonio Vivaldi|IT|The Four Seasons: Winter|1725
Antonio Vivaldi|IT|Gloria in D major|1715
Johann Sebastian Bach|DE|Toccata and Fugue in D minor|1707
Johann Sebastian Bach|DE|Brandenburg Concerto No. 3|1721
Johann Sebastian Bach|DE|Cello Suite No. 1: Prelude|1720
Johann Sebastian Bach|DE|The Well-Tempered Clavier: Prelude in C major|1722
Johann Sebastian Bach|DE|St Matthew Passion: Erbarme dich|1727
Johann Sebastian Bach|DE|Orchestral Suite No. 2: Badinerie|1739
Johann Sebastian Bach|DE|Goldberg Variations: Aria|1741
George Frideric Handel|GB|Water Music: Hornpipe|1717
George Frideric Handel|GB|Zadok the Priest|1727
George Frideric Handel|GB|Messiah: Hallelujah|1741
George Frideric Handel|GB|Music for the Royal Fireworks|1749
Joseph Haydn|AT|Trumpet Concerto in E-flat major|1796
Joseph Haydn|AT|Symphony No. 94 "Surprise"|1791
Wolfgang Amadeus Mozart|AT|Symphony No. 25|1773
Wolfgang Amadeus Mozart|AT|Rondo alla turca|1783
Wolfgang Amadeus Mozart|AT|The Marriage of Figaro: Overture|1786
Wolfgang Amadeus Mozart|AT|Eine kleine Nachtmusik|1787
Wolfgang Amadeus Mozart|AT|Symphony No. 40|1788
Wolfgang Amadeus Mozart|AT|The Magic Flute: Queen of the Night aria|1791
Wolfgang Amadeus Mozart|AT|Requiem: Lacrimosa|1791
Wolfgang Amadeus Mozart|AT|Clarinet Concerto: Adagio|1791
Ludwig van Beethoven|DE|Piano Sonata No. 8 "Pathétique"|1798
Ludwig van Beethoven|DE|Piano Sonata No. 14 "Moonlight"|1801
Ludwig van Beethoven|DE|Symphony No. 5|1808
Ludwig van Beethoven|DE|Symphony No. 6 "Pastoral"|1808
Ludwig van Beethoven|DE|Für Elise|1810
Ludwig van Beethoven|DE|Symphony No. 7: Allegretto|1812
Ludwig van Beethoven|DE|Symphony No. 9: Ode to Joy|1824
Franz Schubert|AT|Erlkönig|1815
Franz Schubert|AT|Trout Quintet|1819
Franz Schubert|AT|Symphony No. 8 "Unfinished"|1822
Franz Schubert|AT|Ave Maria|1825
Gioachino Rossini|IT|The Barber of Seville: Largo al factotum|1816
Gioachino Rossini|IT|William Tell: Overture|1829
Niccolò Paganini|IT|Caprice No. 24|1817
Hector Berlioz|FR|Symphonie fantastique: March to the Scaffold|1830
Felix Mendelssohn|DE|Wedding March|1842
Felix Mendelssohn|DE|Violin Concerto in E minor|1844
Frédéric Chopin|PL|Nocturne in E-flat major, Op. 9 No. 2|1832
Frédéric Chopin|PL|Prelude in E minor, Op. 28 No. 4|1839
Frédéric Chopin|PL|Funeral March|1839
Frédéric Chopin|PL|Minute Waltz|1847
Robert Schumann|DE|Träumerei|1838
Franz Liszt|HU|Hungarian Rhapsody No. 2|1847
Franz Liszt|HU|Liebestraum No. 3|1850
Richard Wagner|DE|Bridal Chorus|1848
Richard Wagner|DE|Ride of the Valkyries|1856
Richard Wagner|DE|Tristan und Isolde: Prelude|1859
Giuseppe Verdi|IT|Nabucco: Va, pensiero|1842
Giuseppe Verdi|IT|Rigoletto: La donna è mobile|1851
Giuseppe Verdi|IT|La traviata: Libiamo ne' lieti calici|1853
Giuseppe Verdi|IT|Aida: Triumphal March|1871
Giuseppe Verdi|IT|Requiem: Dies irae|1874
Johann Strauss I|AT|Radetzky March|1848
Johann Strauss II|AT|The Blue Danube|1866
Jacques Offenbach|FR|Orpheus in the Underworld: Can-can|1858
Johannes Brahms|DE|Lullaby|1868
Johannes Brahms|DE|Hungarian Dance No. 5|1868
Johannes Brahms|DE|Symphony No. 4|1885
Modest Mussorgsky|RU|Night on Bald Mountain|1867
Modest Mussorgsky|RU|Pictures at an Exhibition: Promenade|1874
Georges Bizet|FR|Carmen: Habanera|1875
Georges Bizet|FR|Carmen: Toreador Song|1875
Edvard Grieg|NO|Piano Concerto in A minor|1868
Edvard Grieg|NO|In the Hall of the Mountain King|1875
Edvard Grieg|NO|Morning Mood|1875
Bedřich Smetana|CZ|Vltava|1874
Camille Saint-Saëns|FR|Danse macabre|1874
Camille Saint-Saëns|FR|The Carnival of the Animals: The Swan|1886
Pyotr Ilyich Tchaikovsky|RU|Piano Concerto No. 1|1875
Pyotr Ilyich Tchaikovsky|RU|Swan Lake: Swan Theme|1876
Pyotr Ilyich Tchaikovsky|RU|1812 Overture|1880
Pyotr Ilyich Tchaikovsky|RU|Dance of the Sugar Plum Fairy|1892
Pyotr Ilyich Tchaikovsky|RU|Waltz of the Flowers|1892
Léo Delibes|FR|Lakmé: Flower Duet|1882
Gabriel Fauré|FR|Pavane|1887
Erik Satie|FR|Gymnopédie No. 1|1888
Nikolai Rimsky-Korsakov|RU|Scheherazade|1888
Nikolai Rimsky-Korsakov|RU|Flight of the Bumblebee|1900
Antonín Dvořák|CZ|Symphony No. 9 "From the New World"|1893
Claude Debussy|FR|Prélude à l'après-midi d'un faune|1894
Claude Debussy|FR|Clair de lune|1905
Richard Strauss|DE|Also sprach Zarathustra|1896
Paul Dukas|FR|The Sorcerer's Apprentice|1897
Edward Elgar|GB|Enigma Variations: Nimrod|1899
Edward Elgar|GB|Pomp and Circumstance March No. 1|1901
Giacomo Puccini|IT|La bohème: Che gelida manina|1895
Giacomo Puccini|IT|Gianni Schicchi: O mio babbino caro|1918
Giacomo Puccini|IT|Turandot: Nessun dorma|1924
Sergei Rachmaninoff|RU|Prelude in C-sharp minor|1892
Sergei Rachmaninoff|RU|Piano Concerto No. 2|1901
Sergei Rachmaninoff|RU|Rhapsody on a Theme of Paganini|1934
Gustav Mahler|AT|Symphony No. 5: Adagietto|1902
Gustav Holst|GB|The Planets: Mars|1914
Gustav Holst|GB|The Planets: Jupiter|1914
Igor Stravinsky|RU|The Firebird: Infernal Dance|1910
Igor Stravinsky|RU|The Rite of Spring|1913
Ralph Vaughan Williams|GB|The Lark Ascending|1914
George Gershwin|US|Rhapsody in Blue|1924
Maurice Ravel|FR|Boléro|1928
Aram Khachaturian|SU|Sabre Dance|1942
Joaquín Rodrigo|ES|Concierto de Aranjuez: Adagio|1939
Sergei Prokofiev|SU|Romeo and Juliet: Dance of the Knights|1935
Sergei Prokofiev|SU|Peter and the Wolf|1936
Carl Orff|DE|Carmina Burana: O Fortuna|1936
Samuel Barber|US|Adagio for Strings|1936
Dmitri Shostakovich|SU|Symphony No. 5|1937
Aaron Copland|US|Fanfare for the Common Man|1942
Philip Glass|US|Glassworks: Opening|1981
Arvo Pärt|EE|Spiegel im Spiegel|1978
Henryk Górecki|PL|Symphony No. 3|1976
Fredrik Pacius|FI|Maamme|1848
Jean Sibelius|FI|Finlandia|1899
Jean Sibelius|FI|Karelia Suite: Alla marcia|1893
Jean Sibelius|FI|The Swan of Tuonela|1895
Jean Sibelius|FI|Symphony No. 2|1902
Jean Sibelius|FI|Valse triste|1903
Jean Sibelius|FI|Violin Concerto|1904
Jean Sibelius|FI|Symphony No. 5|1915
Jean Sibelius|FI|Andante festivo|1922
Oskar Merikanto|FI|Kesäillan valssi|1885
Einojuhani Rautavaara|FI|Cantus Arcticus|1972
"""

SKIP = re.compile(r"\b(live|remix|mix|karaoke|instrumental|demo|interlude|intro|outro|"
                  r"skit|medley|acoustic|a cappella|rehearsal|commentary|reprise|"
                  r"session|interview|edit|version)\b", re.I)


def plain(text):
    """Lower case, no accents, no bracketed parts, letters and digits only."""
    full = unicodedata.normalize("NFKD", text.replace("&", " and ")).casefold()
    full = "".join(c for c in full if not unicodedata.combining(c))
    short = re.sub(r"[(\[].*?[)\]]", " ", full)
    short = re.sub(r"\s[-–]\s.*(remaster|version|mono|stereo).*$", " ", short)

    def squash(t):
        return "".join(c for c in t if c.isalnum())
    return squash(short) or squash(full)


# ---------- network ----------

class Refused(Exception):
    """The server answered, and the answer was no. Waiting won't help."""


TOKEN = ""
LAST_CALL = {}
STATS = {"calls": 0, "busy": 0}


def raw_request(url, body):
    headers = {"User-Agent": AGENT, "Accept": "application/json"}
    if TOKEN and url.startswith(LB):
        headers["Authorization"] = "Token " + TOKEN
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    try:
        req = urllib.request.Request(url, data=data, headers=headers)
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, r.read(), None
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers.get("Retry-After")
    except urllib.error.URLError as e:
        # Some Mac Pythons lack certificates; the system's curl has them and
        # still checks the connection properly.
        if not isinstance(e.reason, ssl.SSLError):
            raise
    cmd = ["curl", "-sS", "--max-time", "40", "-w", "\n%{http_code}"]
    for k, v in headers.items():
        cmd += ["-H", "%s: %s" % (k, v)]
    if data is not None:
        cmd += ["--data-binary", "@-"]
    done = subprocess.run(cmd + [url], input=data, capture_output=True)
    if done.returncode:
        raise OSError(done.stderr.decode(errors="replace").strip())
    text, code = done.stdout.rsplit(b"\n", 1)
    return int(code), text, None


def call(url, body=None):
    """One polite request: at most one a second per service, retried when busy."""
    host = MB if url.startswith(MB) else LB
    name = "MusicBrainz" if host == MB else "ListenBrainz"
    tries, began = 0, time.time()
    while True:
        time.sleep(max(0.0, LAST_CALL.get(host, 0) + PAUSE - time.time()))
        ask_wait = None
        try:
            code, text, ask_wait = raw_request(url, body)
            if code == 200:
                STATS["calls"] += 1
                return json.loads(text)
            if code in (400, 401, 403, 404):
                raise Refused("%d from %s" % (code, url.split("?")[0]))
            problem = "%s is busy (%d)" % (name, code)
        except (OSError, ValueError) as e:
            problem = "%s: %s" % (name, str(e) or type(e).__name__)
        finally:
            LAST_CALL[host] = time.time()
        tries += 1
        STATS["busy"] += 1
        if time.time() - began > 3600:
            save_cache()
            sys.exit("Gave up after an hour. %s\nRun again to continue." % problem)
        # MusicBrainz refuses in waves of about two seconds and asks for a one
        # second wait. A short, uneven wait misses the next wave; only a longer
        # outage gets longer pauses.
        wait = PAUSE * random.uniform(1.0, 1.6) if tries <= 8 else PAUSE * min(30, 3 * (tries - 7))
        if ask_wait and ask_wait.isdigit():
            wait = max(wait, min(int(ask_wait), 300) * min(1, PAUSE))
        if tries >= 8:
            print("  %s; trying again in %d s" % (problem, wait), flush=True)
        time.sleep(wait)


def mb_search(kind, query, limit=100, offset=0):
    return call(MB + "/ws/2/%s?" % kind + urllib.parse.urlencode(
        {"query": query, "fmt": "json", "limit": limit, "offset": offset}))


def quoted(t):
    return '"' + t.replace("\\", "\\\\").replace('"', '\\"') + '"'


# ---------- saved progress ----------

CACHE = {"artists": {}, "top": {}, "years": {}}


def write_file(path, fill, **kw):
    tmp = path + ".tmp"
    with open(tmp, "w", **kw) as f:
        fill(f)
    os.replace(tmp, path)


def save_cache():
    write_file(CACHE_FILE, lambda f: json.dump(CACHE, f, ensure_ascii=False),
               encoding="utf-8")


# ---------- the work ----------

def find_artist(name, finnish):
    key = ("FI:" if finnish else "") + name
    if key in CACHE["artists"]:
        return CACHE["artists"][key]
    want, options = plain(name), []
    for a in mb_search("artist", "artist:%s OR alias:%s" % (quoted(name), quoted(name)),
                       25).get("artists", []):
        names = [a.get("name", "")] + [x.get("name", "") for x in a.get("aliases") or []]
        if want in [plain(n) for n in names]:
            exact = plain(a.get("name", "")) == want
            options.append((exact, a))
    if finnish:
        options = [o for o in options if o[1].get("country") == "FI"] or options
    options = ([o for o in options if o[0]] or options)[:10]
    options = [a for _, a in options]
    best = options[0] if options else None
    if len(options) > 1:  # several artists share the name: take the best known
        try:
            counts = call(LB + "/1/popularity/artist",
                          {"artist_mbids": [a["id"] for a in options]})
            users = {c.get("artist_mbid"): c.get("total_user_count") or 0 for c in counts}
            best = max(options, key=lambda a: users.get(a["id"], 0))
        except Refused:
            pass
    found = None
    if best:
        begin = ((best.get("life-span") or {}).get("begin") or "")[:4]
        first = int(begin) if begin.isdigit() else 0
        if best.get("type") == "Person" and first:
            first += 8  # nobody records before that
        found = {"id": best["id"], "country": best.get("country") or "", "first": first}
    CACHE["artists"][key] = found
    save_cache()
    return found


def top_songs(artist):
    """[title, listeners] pairs, best known first."""
    if artist["id"] not in CACHE["top"]:
        try:
            rows = call(LB + "/1/popularity/top-recordings-for-artist/" + artist["id"])
        except Refused:
            return []  # not kept: a refusal (like a missing login) isn't "no songs"
        merged = {}
        for r in rows or []:
            title = r.get("recording_name") or ""
            if not title or SKIP.search(title):
                continue
            n = r.get("total_user_count") or 0
            old = merged.get(plain(title))
            if not old or n > old[1]:
                merged[plain(title)] = [title, n]
        ranked = sorted(merged.values(), key=lambda x: -x[1])
        CACHE["top"][artist["id"]] = ranked[:15]
        save_cache()
    return CACHE["top"][artist["id"]]


def first_years(artist, titles):
    """First release year of each title, or None. Many titles per request."""
    def key(t):
        return artist["id"] + "|" + plain(t)

    found = {}

    def search(group, extra):
        query = "arid:%s AND (%s)%s" % (
            artist["id"], " OR ".join("recording:" + quoted(t) for t in group), extra)
        res = mb_search("recording", query)
        for rec in res.get("recordings", []):
            y = (rec.get("first-release-date") or "")[:4]
            if y.isdigit() and max(artist["first"], 1890) <= int(y) <= THIS_YEAR:
                name = plain(rec.get("title", ""))
                found[name] = min(int(y), found.get(name, 9999))
        count = res.get("count", 0)
        if count > 100 and len(group) > 1:  # too many for one answer: split
            size = max(1, len(group) * 80 // count)
            for i in range(0, len(group), size):
                search(group[i:i + size], extra)

    todo = [t for t in titles if key(t) not in CACHE["years"]]
    if todo:
        search(todo, " AND status:official")
        missing = [t for t in todo if plain(t) not in found]
        if missing:
            search(missing, "")
        for t in todo:
            CACHE["years"][key(t)] = found.get(plain(t))
        save_cache()
    return [CACHE["years"][key(t)] for t in titles]


def parse_plan():
    plan = []
    for region, genres in ARTISTS.items():
        for genre, names in genres.items():
            for name in names.split(";"):
                name = " ".join(name.split())
                big = name.startswith("*") and name != "*NSYNC"
                plan.append((region, genre, name.lstrip("*") if big else name,
                             12 if big else 6))
    return plan


def write_results(songs):
    songs = sorted(songs, key=lambda s: (s["genre"], -s["listeners"]))
    write_file(JSON_FILE, lambda f: json.dump(songs, f, ensure_ascii=False, indent=0),
               encoding="utf-8")

    def fill(f):
        out = csv.writer(f, delimiter=";")
        cols = ["artist", "title", "year", "genre", "country", "listeners"]
        out.writerow(cols)
        for s in songs:
            out.writerow([s[c] for c in cols])
    try:
        write_file(CSV_FILE, fill, encoding="utf-8-sig", newline="")
    except OSError:
        pass  # the CSV is open in another program


def check_connections():
    print("Checking both services...", flush=True)
    try:
        abba = find_artist("ABBA", False)
        if not abba:
            sys.exit("MusicBrainz answered, but I couldn't read the answer. "
                     "Please send this message to Claude.")
        CACHE["top"].pop(abba["id"], None)  # really ask: a remembered answer proves nothing
        songs = top_songs(abba)
    except Refused as e:
        sys.exit("A service refused the request: %s" % e)
    if not songs:
        CACHE["top"].pop(abba["id"], None)
        save_cache()
        sys.exit("ListenBrainz gave no songs. It may now need a free login:\n"
                 "1. Sign up at https://listenbrainz.org\n"
                 "2. Copy your user token from its settings page\n"
                 "3. Run: python3 build_songs.py --token YOUR_TOKEN")
    year = first_years(abba, [songs[0][0]])[0]
    print("Working. Test song: ABBA - %s (%s)\n" % (songs[0][0], year))


def main():
    global CACHE, TOKEN
    if "--token" in sys.argv[:-1]:
        TOKEN = sys.argv[sys.argv.index("--token") + 1]
    if os.path.exists(CACHE_FILE):
        with open(CACHE_FILE, encoding="utf-8") as f:
            CACHE = json.load(f)
        # Empty lists were kept by an older version also when ListenBrainz refused: ask again.
        CACHE["top"] = {k: v for k, v in CACHE["top"].items() if v}
    if sys.platform == "darwin":
        subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
    check_connections()

    songs, taken = [], set()

    def add(artist, title, year, genre, country, listeners, named=False):
        key = (plain(artist), plain(title))
        if key not in taken:
            taken.add(key)
            songs.append({"artist": artist, "title": title, "year": year, "genre": genre,
                          "country": country, "listeners": listeners})
        elif named:  # a song listed by name in SINGLES keeps the genre it is listed under
            for s in songs:
                if (plain(s["artist"]), plain(s["title"])) == key:
                    s["genre"] = genre

    for line in CLASSICAL.strip().splitlines():
        composer, country, work, year = line.split("|")
        add(composer, work, int(year), "classical", country, 0)

    jobs = [(region, genre, name, cap, None) for region, genre, name, cap in parse_plan()]
    for line in SINGLES.strip().splitlines():
        genre, name, title = line.split("|")
        region = "FI" if genre.startswith("FI:") else "INT"
        jobs.append((region, genre.replace("FI:", ""), name, 1, title))
    random.Random(7).shuffle(jobs)  # so a partial list already has a fair mix
    # Those found earlier come first: they take no time, and the game keeps a full list.
    jobs.sort(key=lambda j: ("FI:" if j[0] == "FI" else "") + j[2] not in CACHE["artists"])
    try:
        with open(JSON_FILE, encoding="utf-8") as f:
            before = len(json.load(f))
    except (OSError, ValueError):
        before = 0

    print("ALL GOOD. Keep the lid open and the charger in.")
    print("%d artists already found earlier.\n" % len(CACHE["artists"]), flush=True)

    missing, no_year, started, written = [], 0, time.time(), 0.0
    for n, (region, genre, name, cap, only) in enumerate(jobs, 1):
        try:
            artist = find_artist(name, region == "FI")
            rows = top_songs(artist) if artist else []
            if only and artist:
                heard = next((c for t, c in rows if plain(t) == plain(only)), 0)
                rows = [[only, heard]]
            rows = rows[:cap]
            years = first_years(artist, [t for t, _ in rows]) if rows else []
        except Refused as e:
            print("  Skipped %s: %s" % (name, e), flush=True)
            rows = years = []
        if not rows:
            missing.append(name)
        for (title, listeners), year in zip(rows, years):
            if year:
                country = "FI" if region == "FI" else artist["country"]
                add(name, title, year, genre, country, listeners, named=bool(only))
            else:
                no_year += 1
        if n == len(jobs) or time.time() - written > 60 and len(songs) >= before * 0.95:
            written = time.time()
            write_results(songs)
        if n % 10 == 0 or n == len(jobs):
            left = (time.time() - started) / n * (len(jobs) - n) / 60
            busy = 100 * STATS["busy"] / max(1, STATS["busy"] + STATS["calls"])
            print("%d of %d done, %d songs ready, about %d min left (server busy %d%%)"
                  % (n, len(jobs), len(songs), left, busy), flush=True)

    print("\nDONE: %d songs in songs.json and songs.csv" % len(songs))
    print("%d songs dropped because no year was found" % no_year)
    if missing:
        print("No songs found for: " + ", ".join(missing))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        save_cache()
        print("\nStopped. Run it again to continue.")
