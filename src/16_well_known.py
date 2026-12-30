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
