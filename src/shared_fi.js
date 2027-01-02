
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
