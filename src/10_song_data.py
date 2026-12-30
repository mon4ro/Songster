BUILT_IN = """
@@SONGS@@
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

BUILD = "@@BUILD@@"  # when this version was made
RELEASE = "@@RELEASE@@"  # from the VERSION file: major.minor.patch, raised by dev/release.py


def version_text():
    """"1.0.0 (2026-12-30 16:22)": the release, and when this songster.py was put together."""
    b = BUILD
    when = ("%s-%s-%s %s:%s" % (b[:4], b[4:6], b[6:8], b[9:11], b[11:13])
            if re.fullmatch(r"\d{8}-\d{6}", b) else b)
    return "%s (%s)" % (RELEASE, when)

