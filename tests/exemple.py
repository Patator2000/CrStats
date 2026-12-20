"""Données fictives au format de l'API, pour les tests et l'aperçu du rapport."""

import random

MOI = "#YL9PU2LV0"
CLAN = "#2YJCG2G9"

HOG = [("Hog Rider", "rare", 4), ("Valkyrie", "rare", 4), ("Goblin Cage", "rare", 4),
       ("Executioner", "epic", 5), ("Tornado", "epic", 3), ("Ice Spirit", "common", 1),
       ("The Log", "legendary", 2), ("Cannon", "common", 3)]
PEKKA = [("P.E.K.K.A", "epic", 7), ("Battle Ram", "rare", 4), ("Bandit", "legendary", 3),
         ("Royal Ghost", "legendary", 3), ("Magic Archer", "legendary", 4), ("Electro Wizard", "legendary", 4),
         ("Zap", "common", 2), ("Poison", "epic", 4)]
GOLEM = [("Golem", "epic", 8), ("Night Witch", "legendary", 4), ("Baby Dragon", "epic", 4),
         ("Lumberjack", "legendary", 4), ("Tornado", "epic", 3), ("Lightning", "epic", 6),
         ("Barbarian Barrel", "epic", 2), ("Mega Minion", "rare", 3)]
LOG_BAIT = [("Goblin Barrel", "epic", 3), ("Princess", "legendary", 3), ("Goblin Gang", "common", 3),
            ("Knight", "common", 3), ("Inferno Tower", "rare", 5), ("Rocket", "rare", 6),
            ("Ice Spirit", "common", 1), ("The Log", "legendary", 2)]
MK = [("Mega Knight", "legendary", 7), ("Miner", "legendary", 3), ("Bats", "common", 2),
      ("Arrows", "common", 3), ("Wall Breakers", "epic", 2), ("Zap", "common", 2),
      ("Spear Goblins", "common", 2), ("Inferno Dragon", "legendary", 4)]
HOG_TESLA = [c if c[0] != "Cannon" else ("Tesla", "common", 4) for c in HOG]
DECALAGE = {"common": 0, "rare": 2, "epic": 5, "legendary": 8}


def cartes(deck, niveau=14, evos=()):
    sortie = []
    for nom, rarete, cout in deck:
        c = {"name": nom, "rarity": rarete, "elixirCost": cout,
             "level": niveau - DECALAGE[rarete], "maxLevel": 16 - DECALAGE[rarete]}
        if nom in evos:
            c["evolutionLevel"] = 1
        sortie.append(c)
    return sortie


def combat(heure, type_, deck, deck_adv, gagne, elixir=2.0, rounds=None, adv_tag="#ADV"):
    moi = {"tag": MOI, "name": "patator2000", "crowns": 1 if gagne else 0,
           "elixirLeaked": elixir, "cards": cartes(deck, evos=("Valkyrie", "Goblin Cage"))}
    adv = {"tag": adv_tag, "name": "Adversaire", "crowns": 0 if gagne else 1,
           "elixirLeaked": round(max(0, elixir - (1.5 if gagne else -1.2)), 1), "cards": cartes(deck_adv)}
    if rounds:
        moi["rounds"], adv["rounds"] = [], []
        moi["cards"], adv["cards"] = [], []
        for d, da, g in rounds:
            moi["rounds"].append({"crowns": 1 if g else 0, "cards": cartes(d)})
            adv["rounds"].append({"crowns": 0 if g else 1, "cards": cartes(da)})
        moi["crowns"] = sum(1 for *_, g in rounds if g)
        adv["crowns"] = len(rounds) - moi["crowns"]
    return {"type": type_, "battleTime": f"202612{heure}.000Z", "team": [moi], "opponent": [adv]}


def journal(n=60, graine=4):
    alea = random.Random(graine)
    sortie = []
    for i in range(n):
        jour = 1 + i // 4
        heure = f"{jour:02d}T{[9, 13, 18, 21][jour % 4]:02d}{i % 4 * 15:02d}00"
        adv = alea.choice([GOLEM, LOG_BAIT, MK, MK, HOG])
        if i % 7 == 3:
            r = [(PEKKA, adv, True), (HOG, GOLEM, alea.random() < .6)]
            if r[1][2] is False:
                r.append((GOLEM, LOG_BAIT, True))
            sortie.append(combat(heure, "riverRaceDuel", PEKKA, adv, True,
                                 round(alea.uniform(3, 9.4), 1), rounds=r, adv_tag=f"#D{i}"))
        else:
            type_ = "pathOfLegend" if i % 2 else "PvP"
            p = .62 if adv is not MK else .35
            sortie.append(combat(heure, type_, HOG, adv, alea.random() < p,
                                 round(alea.uniform(0, 5), 1), adv_tag=f"#A{i}"))
    return sortie


def joueur():
    coll = []
    for i, (nom, rarete, cout) in enumerate({c[0]: c for c in HOG + PEKKA + GOLEM}.values()):
        niv = [16, 15, 14, 13][i % 4]
        c = cartes([(nom, rarete, cout)], niveau=niv)[0]
        c["count"] = 120 + i * 7
        if nom in ("Valkyrie", "Goblin Cage", "P.E.K.K.A", "Battle Ram"):
            c["maxEvolutionLevel"] = 1
            c["evolutionLevel"] = 1 if nom != "Battle Ram" else 0
        coll.append(c)
    return {"tag": MOI, "name": "patator2000", "trophies": 14331, "bestTrophies": 14390,
            "wins": 3801, "losses": 2809, "battleCount": 6610, "threeCrownWins": 2243,
            "bestPathOfLegendSeasonResult": {"leagueNumber": 4},
            "clan": {"tag": CLAN, "name": "Carp Hunters"}, "cards": coll}


def instantane():
    membres, participants, passes = [], [], []
    alea = random.Random(7)
    for i in range(12):
        tag = MOI if i == 0 else f"#M{i}"
        absent = [0, 0, 1, 2, 3, 9, 15, 30, 0, 1, 40, 5][i]
        membres.append({"tag": tag, "name": "patator2000" if i == 0 else f"Membre {i}",
                        "role": ["leader", "coLeader", "elder"][i] if i < 3 else "member",
                        "trophies": 9000 + alea.randint(0, 5000),
                        "lastSeen": f"202612{20 - absent:02d}T120000.000Z" if absent < 20
                        else f"202611{30 - (absent - 20):02d}T120000.000Z",
                        "donations": alea.randint(0, 300), "donationsReceived": alea.randint(0, 200)})
        if i in (1, 2, 3, 8):
            participants.append({"tag": tag, "name": membres[-1]["name"], "fame": 400 * i,
                                 "decksUsed": i * 2, "decksUsedToday": 2})
        elif i == 0:
            participants.append({"tag": tag, "name": "patator2000", "fame": 0,
                                 "decksUsed": 0, "decksUsedToday": 0})
    for k in range(5):
        parts = [{"tag": m["tag"], "fame": alea.randint(500, 3000), "decksUsed": alea.randint(4, 16)}
                 for j, m in enumerate(membres) if j in (0, 1, 2, 3, 8) or (j == 4 and k < 2)]
        passes.append({"seasonId": 120, "sectionIndex": k,
                       "standings": [{"rank": 1, "clan": {"tag": CLAN, "participants": parts}},
                                     {"rank": 2, "clan": {"tag": "#AUTRE", "participants": []}}]})
    catalogue = {nom: {"elixir": cout, "rarete": rarete}
                 for nom, rarete, cout in HOG + HOG_TESLA + PEKKA + GOLEM + LOG_BAIT + MK}
    return {"date": "20261220T160000.000Z", "tag_joueur": MOI, "tag_clan": CLAN, "cartes": catalogue,
            "joueur": joueur(),
            "clan": {"tag": CLAN, "name": "Carp Hunters", "memberList": membres},
            "course": {"clan": {"tag": CLAN, "participants": participants}},
            "historique_courses": {"items": passes}, "erreurs": {}}


def meta(n=1500, graine=9):
    """Combats entre joueurs de même niveau. La variante Tesla du Hog gagne plus."""
    alea = random.Random(graine)
    decks = {"hog": HOG, "hog_tesla": HOG_TESLA, "mk": MK, "golem": GOLEM, "bait": LOG_BAIT, "pekka": PEKKA}
    force = {"hog": .45, "hog_tesla": .56, "mk": .53, "golem": .50, "bait": .50, "pekka": .49}
    noms = list(decks)
    sortie = []
    for i in range(n):
        a, b = alea.choice(noms), alea.choice(noms)
        gagne = alea.random() < .5 + force[a] - force[b]
        jour, minute = 1 + i % 20, i // 20
        sortie.append({"_source": "top" if i % 3 == 0 else "niveau", "type": "pathOfLegend", "battleTime": f"202612{jour:02d}T{minute // 60 % 24:02d}{minute % 60:02d}00.000Z",
                       "team": [{"tag": f"#J{i}", "crowns": 1 if gagne else 0, "cards": cartes(decks[a], 15)}],
                       "opponent": [{"tag": f"#K{i}", "crowns": 0 if gagne else 1, "cards": cartes(decks[b], 15)}]})
    return sortie
