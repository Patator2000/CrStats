"""Calculs du rapport à partir de l'archive des combats et du dernier instantané."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone

NIVEAU_MAX = 16
# L'API donne le niveau dans l'échelle de la rareté ; on le ramène à l'échelle du jeu.
DECALAGE_RARETE = {"common": 0, "rare": 2, "epic": 5, "legendary": 8, "champion": 10}

LIBELLES_TYPES = {
    "PvP": "Échelle (trophées)",
    "pathOfLegend": "Classé",
    "riverRacePvP": "Guerre : combat",
    "riverRaceDuel": "Guerre : duel",
    "riverRaceDuelColosseum": "Guerre : duel (Colisée)",
    "boatBattle": "Guerre : bateau",
    "clanMate": "Amical (clan)",
    "friendly": "Amical",
    "challenge": "Défi",
    "tournament": "Tournoi",
    "trail": "Événement",
    "casual1v1": "Partie amicale",
    "casual2v2": "Partie amicale 2c2",
}
TYPES_GUERRE = {"riverRacePvP", "riverRaceDuel", "riverRaceDuelColosseum", "boatBattle"}

# Cartes « condition de victoire », pour donner un nom lisible aux decks.
CONDITIONS_VICTOIRE = [  # de la plus « structurante » à la moins : la première trouvée nomme le deck
    "Golem", "Lava Hound", "Electro Giant", "Mega Knight", "P.E.K.K.A", "Giant", "Royal Giant",
    "Goblin Giant", "Elixir Golem", "Hog Rider", "Balloon", "X-Bow", "Mortar", "Graveyard",
    "Three Musketeers", "Sparky", "Goblin Drill", "Ram Rider", "Battle Ram", "Royal Hogs",
    "Royal Recruits", "Giant Skeleton", "Goblin Barrel", "Miner", "Wall Breakers", "Skeleton Barrel",
    "Goblin Machine", "Rune Giant", "Boss Bandit",
]


# --------------------------------------------------------------------------- outils

def date_api(texte):
    """'20261220T155112.000Z' -> datetime UTC (None si illisible)."""
    if not texte:
        return None
    for fmt in ("%Y%m%dT%H%M%S.%fZ", "%Y%m%dT%H%M%SZ"):
        try:
            return datetime.strptime(texte, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def niveau_jeu(carte):
    """Niveau de la carte tel qu'affiché dans le jeu (1 à 16)."""
    niveau = carte.get("level") or 0
    rarete = (carte.get("rarity") or "").lower()
    if rarete in DECALAGE_RARETE:
        return niveau + DECALAGE_RARETE[rarete]
    maxi = carte.get("maxLevel")
    return niveau + (NIVEAU_MAX - maxi) if maxi else niveau


def libelle_type(code, nb_joueurs=1):
    libelle = LIBELLES_TYPES.get(code, code or "Inconnu")
    if nb_joueurs == 2 and "2c2" not in libelle:
        libelle += " 2c2"
    return libelle


def taux(victoires, total):
    return victoires / total if total else None


def cle_deck(cartes):
    """Deck identifié par ses 8 cartes triées ; '*' marque une carte évoluée."""
    noms = []
    for c in cartes:
        nom = c.get("name", "?")
        if c.get("evolutionLevel"):
            nom += "*"
        noms.append(nom)
    return tuple(sorted(noms))


def nom_deck(cle):
    bruts = [n.rstrip("*") for n in cle]
    trouves = [w for w in CONDITIONS_VICTOIRE if w in bruts]
    if trouves:
        return " + ".join(trouves[:2])
    return bruts[0] if bruts else "Deck vide"


def resultat(miens, adverses):
    if miens > adverses:
        return True
    if miens < adverses:
        return False
    return None  # égalité


# --------------------------------------------------------------------------- combats

@dataclass
class Partie:
    """Une partie jouée avec un deck : un combat, ou une manche de duel."""
    date: datetime
    type_code: str
    type_libelle: str
    victoire: object  # True, False ou None (égalité)
    deck: tuple
    elixir_moyen_deck: object
    deck_adverse: object  # tuple ou None (2c2, donnée absente)
    manche: bool = False


@dataclass
class Combat:
    date: datetime
    type_code: str
    type_libelle: str
    victoire: object
    couronnes: int
    couronnes_adverses: int
    elixir_gaspille: object
    elixir_gaspille_adverse: object = None
    parties: list = field(default_factory=list)


def _moi(combat, tag):
    equipe = combat.get("team") or []
    for p in equipe:
        if p.get("tag") == tag:
            return p
    return equipe[0] if equipe else {}


def _elixir_moyen(cartes):
    couts = [c.get("elixirCost") for c in cartes if isinstance(c.get("elixirCost"), (int, float))]
    return sum(couts) / len(couts) if couts else None


def _decoupe(cartes):
    return [cartes[i:i + 8] for i in range(0, len(cartes), 8)] if cartes else []


def lire_combat(brut, tag):
    """Transforme un combat brut de l'API en Combat (avec ses parties)."""
    moi = _moi(brut, tag)
    adversaires = brut.get("opponent") or []
    adv = adversaires[0] if adversaires else {}
    nb_joueurs = len(brut.get("team") or [])
    code = brut.get("type", "")
    libelle = libelle_type(code, nb_joueurs)
    date = date_api(brut.get("battleTime")) or datetime.min.replace(tzinfo=timezone.utc)

    couronnes = sum(p.get("crowns", 0) for p in brut.get("team") or []) // max(nb_joueurs, 1)
    couronnes_adv = sum(p.get("crowns", 0) for p in adversaires) // max(len(adversaires), 1)
    if "boatBattleWon" in brut:
        victoire = bool(brut["boatBattleWon"])
    else:
        victoire = resultat(couronnes, couronnes_adv)

    combat = Combat(date, code, libelle, victoire, couronnes, couronnes_adv,
                    moi.get("elixirLeaked"), adv.get("elixirLeaked") if len(adversaires) == 1 else None)

    deck_adv_possible = len(adversaires) == 1
    manches = moi.get("rounds") or []
    manches_adv = adv.get("rounds") or []
    if manches:
        # Duel : un deck par manche, avec son propre résultat.
        for i, m in enumerate(manches):
            cartes = m.get("cards") or []
            if not cartes:
                continue
            ma = manches_adv[i] if i < len(manches_adv) else {}
            v = resultat(m.get("crowns", 0), ma.get("crowns", 0)) if ma else victoire
            deck_adv = cle_deck(ma["cards"]) if deck_adv_possible and ma.get("cards") else None
            combat.parties.append(Partie(date, code, libelle, v, cle_deck(cartes),
                                         _elixir_moyen(cartes), deck_adv, manche=True))
    else:
        cartes = moi.get("cards") or []
        cartes_adv = adv.get("cards") or []
        decks = _decoupe(cartes)
        decks_adv = _decoupe(cartes_adv)
        for i, d in enumerate(decks):
            deck_adv = None
            if deck_adv_possible and i < len(decks_adv):
                deck_adv = cle_deck(decks_adv[i])
            combat.parties.append(Partie(date, code, libelle, victoire, cle_deck(d),
                                         _elixir_moyen(d), deck_adv, manche=len(decks) > 1))
    return combat


def lire_combats(bruts, tag):
    combats = [lire_combat(b, tag) for b in bruts]
    combats.sort(key=lambda c: c.date, reverse=True)
    return combats


# --------------------------------------------------------------------------- statistiques

def _bilan(resultats):
    resultats = list(resultats)
    v = sum(1 for r in resultats if r is True)
    d = sum(1 for r in resultats if r is False)
    return {"parties": len(resultats), "victoires": v, "defaites": d,
            "egalites": len(resultats) - v - d, "taux": taux(v, v + d)}


def stats_par_type(combats):
    groupes = defaultdict(list)
    for c in combats:
        groupes[c.type_libelle].append(c)
    lignes = []
    for libelle, liste in groupes.items():
        b = _bilan(c.victoire for c in liste)
        elixirs = [c.elixir_gaspille for c in liste if isinstance(c.elixir_gaspille, (int, float))]
        b.update({
            "type": libelle,
            "trois_couronnes": sum(1 for c in liste if c.victoire and c.couronnes >= 3),
            "elixir_gaspille": sum(elixirs) / len(elixirs) if elixirs else None,
        })
        lignes.append(b)
    lignes.sort(key=lambda l: l["parties"], reverse=True)
    return lignes


def stats_par_deck(combats):
    groupes = defaultdict(list)
    for c in combats:
        for p in c.parties:
            groupes[p.deck].append(p)
    lignes = []
    for deck, parties in groupes.items():
        b = _bilan(p.victoire for p in parties)
        par_type = defaultdict(list)
        for p in parties:
            par_type[p.type_libelle].append(p.victoire)
        b.update({
            "deck": deck,
            "nom": nom_deck(deck),
            "elixir_moyen": parties[0].elixir_moyen_deck,
            "dernier": max(p.date for p in parties),
            "par_type": sorted(((t, _bilan(r)) for t, r in par_type.items()),
                               key=lambda x: x[1]["parties"], reverse=True),
        })
        lignes.append(b)
    lignes.sort(key=lambda l: (l["parties"], l["dernier"]), reverse=True)
    return lignes


def stats_adversaires(combats, min_problematique=2):
    """Decks adverses les plus fréquents et ceux contre lesquels je perds le plus."""
    groupes = defaultdict(list)
    for c in combats:
        for p in c.parties:
            if p.deck_adverse:
                groupes[p.deck_adverse].append(p.victoire)
    lignes = []
    for deck, resultats in groupes.items():
        b = _bilan(resultats)
        b.update({"deck": deck, "nom": nom_deck(deck)})
        lignes.append(b)
    frequents = sorted(lignes, key=lambda l: l["parties"], reverse=True)
    problematiques = [l for l in lignes if l["parties"] >= min_problematique and l["defaites"]]
    problematiques.sort(key=lambda l: (l["taux"] if l["taux"] is not None else 1, -l["parties"]))
    return frequents, problematiques


def stats_cartes_adverses(combats, min_rencontres=3):
    """Taux de victoire quand l'adversaire joue une carte donnée."""
    groupes = defaultdict(list)
    for c in combats:
        for p in c.parties:
            if p.deck_adverse:
                for nom in set(n.rstrip("*") for n in p.deck_adverse):
                    groupes[nom].append(p.victoire)
    lignes = []
    for nom, resultats in groupes.items():
        b = _bilan(resultats)
        b["carte"] = nom
        lignes.append(b)
    frequentes = sorted(lignes, key=lambda l: l["parties"], reverse=True)
    problematiques = [l for l in lignes if l["parties"] >= min_rencontres and l["taux"] is not None]
    problematiques.sort(key=lambda l: (l["taux"], -l["parties"]))
    return frequentes, problematiques


def stats_elixir(combats, nb_pires=8):
    valeurs = [c for c in combats if isinstance(c.elixir_gaspille, (int, float))]
    moyenne = sum(c.elixir_gaspille for c in valeurs) / len(valeurs) if valeurs else None
    victoires = [c.elixir_gaspille for c in valeurs if c.victoire is True]
    defaites = [c.elixir_gaspille for c in valeurs if c.victoire is False]
    return {
        "moyenne": moyenne,
        "en_victoire": sum(victoires) / len(victoires) if victoires else None,
        "en_defaite": sum(defaites) / len(defaites) if defaites else None,
        "pires": sorted(valeurs, key=lambda c: c.elixir_gaspille, reverse=True)[:nb_pires],
    }


def cartes_a_monter(joueur, combats, nb=15):
    """Cartes de mes decks joués, classées par (parties jouées) x (niveaux manquants)."""
    utilisation = Counter()
    for c in combats:
        for p in c.parties:
            for nom in p.deck:
                utilisation[nom.rstrip("*")] += 1
    collection = {c.get("name"): c for c in (joueur or {}).get("cards") or []}
    lignes = []
    for nom, nb_parties in utilisation.items():
        carte = collection.get(nom)
        if not carte:
            continue
        niveau = niveau_jeu(carte)
        manque = NIVEAU_MAX - niveau
        if manque <= 0:
            continue
        lignes.append({
            "carte": nom,
            "niveau": niveau,
            "manque": manque,
            "parties": nb_parties,
            "score": nb_parties * manque,
            "evolution": carte.get("evolutionLevel") or 0,
            "evolution_max": carte.get("maxEvolutionLevel") or 0,
            "exemplaires": carte.get("count"),
        })
    lignes.sort(key=lambda l: (l["score"], l["parties"]), reverse=True)
    return lignes[:nb]


def resume_profil(joueur):
    if not joueur:
        return None
    cartes = joueur.get("cards") or []
    niveaux = Counter(niveau_jeu(c) for c in cartes)
    evolutives = [c for c in cartes if c.get("maxEvolutionLevel")]
    victoires, defaites = joueur.get("wins", 0), joueur.get("losses", 0)
    classe = joueur.get("bestPathOfLegendSeasonResult") or {}
    return {
        "nom": joueur.get("name"),
        "tag": joueur.get("tag"),
        "trophees": joueur.get("trophies"),
        "record": joueur.get("bestTrophies"),
        "parties": joueur.get("battleCount"),
        "victoires": victoires,
        "defaites": defaites,
        "taux": taux(victoires, victoires + defaites),
        "trois_couronnes": joueur.get("threeCrownWins"),
        "taux_trois_couronnes": taux(joueur.get("threeCrownWins", 0), victoires),
        "meilleure_ligue": classe.get("leagueNumber"),
        "clan": (joueur.get("clan") or {}).get("name"),
        "nb_cartes": len(cartes),
        "niveaux": sorted(niveaux.items(), reverse=True),
        "evolutions": sum(1 for c in evolutives if c.get("evolutionLevel")),
        "evolutions_total": len(evolutives),
    }


# --------------------------------------------------------------------------- clan

def _participants(course, tag_clan):
    """Participants de mon clan dans une course (en cours ou passée), par tag."""
    if not course:
        return {}
    clan = course.get("clan")
    if clan is None:
        for s in course.get("standings") or []:
            if (s.get("clan") or {}).get("tag") == tag_clan:
                clan = s["clan"]
                break
    return {p.get("tag"): p for p in (clan or {}).get("participants") or []}


def stats_clan(instantane, maintenant=None, jours_inactif=7):
    clan = instantane.get("clan") or {}
    tag_clan = clan.get("tag")
    membres = clan.get("memberList") or []
    maintenant = maintenant or datetime.now(timezone.utc)

    en_cours = _participants(instantane.get("course"), tag_clan)
    passees = [_participants(c, tag_clan)
               for c in (instantane.get("historique_courses") or {}).get("items") or []]

    lignes = []
    for m in membres:
        tag = m.get("tag")
        vu = date_api(m.get("lastSeen"))
        jours = (maintenant - vu).days if vu else None
        p = en_cours.get(tag) or {}
        historique = [c.get(tag) for c in passees]
        jouees = [h for h in historique if h and h.get("decksUsed")]
        decks_hist = sum(h.get("decksUsed", 0) for h in jouees)
        if jours is not None and jours >= jours_inactif:
            statut = "Inactif"
        elif not p.get("decksUsed") and passees and not jouees:
            statut = "Ne fait pas la guerre"
        elif not p.get("decksUsed"):
            statut = "Pas encore joué cette course"
        else:
            statut = "Actif"
        lignes.append({
            "nom": m.get("name"),
            "tag": tag,
            "role": m.get("role"),
            "trophees": m.get("trophies"),
            "jours_absent": jours,
            "dons": m.get("donations"),
            "dons_recus": m.get("donationsReceived"),
            "decks_course": p.get("decksUsed", 0),
            "decks_aujourdhui": p.get("decksUsedToday", 0),
            "renommee_course": p.get("fame", 0),
            "courses_jouees": len(jouees),
            "courses_total": len(passees),
            "decks_historique": decks_hist,
            "renommee_moyenne": (sum(h.get("fame", 0) for h in jouees) / len(jouees)) if jouees else None,
            "statut": statut,
        })
    ordre = {"Actif": 0, "Pas encore joué cette course": 1, "Ne fait pas la guerre": 2, "Inactif": 3}
    lignes.sort(key=lambda l: (ordre[l["statut"]], -(l["renommee_course"] or 0), -(l["trophees"] or 0)))
    return {
        "nom": clan.get("name"),
        "tag": tag_clan,
        "nb_membres": len(membres),
        "participants_course": sum(1 for l in lignes if l["decks_course"]),
        "nb_courses_historique": len(passees),
        "membres": lignes,
        "statuts": Counter(l["statut"] for l in lignes),
    }


def verification_guerre(instantane, combats, tag_joueur):
    """Compare les decks de guerre comptés par l'API et les combats de guerre archivés."""
    clan = instantane.get("clan") or {}
    p = _participants(instantane.get("course"), clan.get("tag")).get(tag_joueur)
    recents = [c for c in combats if c.type_code in TYPES_GUERRE]
    return {
        "decks_api": p.get("decksUsed") if p else None,
        "decks_api_aujourdhui": p.get("decksUsedToday") if p else None,
        "present_course": p is not None,
        "combats_guerre_archives": len(recents),
        "parties_guerre_archivees": sum(len(c.parties) for c in recents),
        "dernier_combat_guerre": recents[0].date if recents else None,
    }
