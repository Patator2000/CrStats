"""Analyses pour améliorer ses decks : méta, menaces, variantes, contres, façon de jouer.

Toutes les analyses travaillent sur des « observations » : un deck de 8 cartes
contre un deck adverse de 8 cartes, avec le résultat. Un combat 1c1 donne une
observation (deux pour la méta : une par joueur), une manche de duel aussi.

Les petits échantillons sont « tirés » vers la moyenne (estimation bayésienne
simple) : 2 défaites sur 2 ne font pas d'une carte une menace.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .analyse import CONDITIONS_VICTOIRE, date_api, niveau_jeu, nom_deck

TYPES_1C1 = {"PvP", "pathOfLegend", "riverRacePvP", "riverRaceDuel",
             "riverRaceDuelColosseum", "challenge", "tournament"}
TYPES_META = {"PvP", "pathOfLegend", "riverRacePvP", "riverRaceDuel", "riverRaceDuelColosseum"}
POIDS_A_PRIORI = 12  # nombre de parties « fictives » à la moyenne ajoutées à chaque estimation


@dataclass(frozen=True)
class Obs:
    date: datetime
    type_code: str
    deck: frozenset
    deck_adv: frozenset
    victoire: object  # True, False, None
    niveau: object
    niveau_adv: object


def _noms(cartes):
    return frozenset(c.get("name", "?") for c in cartes)


def _niveau_moyen(cartes):
    niv = [niveau_jeu(c) for c in cartes if c.get("level")]
    return sum(niv) / len(niv) if niv else None


def _resultat(a, b):
    return True if a > b else False if a < b else None


def observations(bruts, tag=None, types=TYPES_1C1, deux_cotes=False):
    """Observations tirées de combats bruts. Avec tag : du point de vue de ce joueur."""
    for b in bruts:
        if types and b.get("type") not in types:
            continue
        equipe, adverses = b.get("team") or [], b.get("opponent") or []
        if len(equipe) != 1 or len(adverses) != 1:
            continue
        a, o = equipe[0], adverses[0]
        if tag:
            if a.get("tag") != tag:
                if o.get("tag") != tag:
                    continue
                a, o = o, a
        date = date_api(b.get("battleTime")) or datetime.min.replace(tzinfo=timezone.utc)
        paires = []
        if a.get("rounds") and o.get("rounds"):
            for ra, ro in zip(a["rounds"], o["rounds"]):
                paires.append((ra.get("cards") or [], ro.get("cards") or [],
                               _resultat(ra.get("crowns", 0), ro.get("crowns", 0))))
        else:
            paires.append((a.get("cards") or [], o.get("cards") or [],
                           _resultat(a.get("crowns", 0), o.get("crowns", 0))))
        for ca, co, v in paires:
            if len(ca) != 8 or len(co) != 8:
                continue
            obs = Obs(date, b.get("type"), _noms(ca), _noms(co), v, _niveau_moyen(ca), _niveau_moyen(co))
            yield obs
            if deux_cotes:
                inverse = None if v is None else not v
                yield Obs(date, obs.type_code, obs.deck_adv, obs.deck, inverse, obs.niveau_adv, obs.niveau)


def recentes(obs, jours=28):
    """Garde les observations des derniers jours (la méta change à chaque équilibrage)."""
    obs = list(obs)
    if not obs:
        return obs
    limite = max(o.date for o in obs) - timedelta(days=jours)
    return [o for o in obs if o.date >= limite]


# --------------------------------------------------------------------------- outils statistiques

def bilan(resultats):
    v = d = 0
    for r in resultats:
        if r is True:
            v += 1
        elif r is False:
            d += 1
    return v, v + d


def ajuste(v, n, base, k=POIDS_A_PRIORI):
    """Taux de victoire « prudent » : tiré vers la moyenne quand l'échantillon est petit."""
    return (v + k * base) / (n + k) if n + k else base


def taux_base(obs):
    v, n = bilan(o.victoire for o in obs)
    return v / n if n else 0.5


# --------------------------------------------------------------------------- méta

def meta_cartes(obs_meta):
    total = len(obs_meta)
    compte = defaultdict(lambda: [0, 0])
    for o in obs_meta:
        if o.victoire is None:
            continue
        for c in o.deck:
            compte[c][1] += 1
            compte[c][0] += o.victoire
    lignes = []
    for carte, (v, n) in compte.items():
        lignes.append({"carte": carte, "parties": n, "usage": n / total if total else 0,
                       "taux": v / n if n else None, "taux_ajuste": ajuste(v, n, 0.5)})
    lignes.sort(key=lambda l: l["parties"], reverse=True)
    return lignes


def meta_archetypes(obs_meta, min_parties=10):
    groupes = defaultdict(list)
    for o in obs_meta:
        groupes[nom_deck(tuple(sorted(o.deck)))].append(o.victoire)
    total = len(obs_meta)
    lignes = []
    for nom, res in groupes.items():
        v, n = bilan(res)
        if n >= min_parties:
            lignes.append({"nom": nom, "parties": n, "usage": n / total, "taux": v / n,
                           "taux_ajuste": ajuste(v, n, 0.5)})
    lignes.sort(key=lambda l: l["parties"], reverse=True)
    return lignes


def meta_decks(obs_meta, min_parties=6, nb=12):
    groupes = defaultdict(list)
    for o in obs_meta:
        groupes[o.deck].append(o.victoire)
    lignes = []
    for deck, res in groupes.items():
        v, n = bilan(res)
        if n >= min_parties:
            lignes.append({"deck": tuple(sorted(deck)), "nom": nom_deck(tuple(sorted(deck))),
                           "parties": n, "taux": v / n, "taux_ajuste": ajuste(v, n, 0.5)})
    lignes.sort(key=lambda l: l["taux_ajuste"], reverse=True)
    return lignes[:nb]


# --------------------------------------------------------------------------- mes faiblesses

def menaces(obs_moi, min_parties=3, cle=lambda o: o.deck_adv, recouvrement=0.8):
    """Cartes adverses contre lesquelles je gagne moins que d'habitude.

    Les cartes presque toujours vues ensemble (même deck adverse) sont regroupées
    sous la plus menaçante, dans « avec ».
    """
    base = taux_base(obs_moi)
    groupes = defaultdict(list)
    vues = defaultdict(set)
    for i, o in enumerate(obs_moi):
        for c in cle(o):
            groupes[c].append(o.victoire)
            vues[c].add(i)
    lignes = []
    for carte, res in groupes.items():
        v, n = bilan(res)
        if n >= min_parties:
            t = ajuste(v, n, base)
            lignes.append({"carte": carte, "parties": n, "victoires": v, "taux": v / n,
                           "taux_ajuste": t, "ecart": t - base, "avec": []})
    lignes.sort(key=lambda l: (l["ecart"], -l["parties"], l["carte"]))
    gardees = []
    for l in lignes:
        mes_parties = vues[l["carte"]]
        for g in gardees:
            autres = vues[g["carte"]]
            if len(mes_parties & autres) >= recouvrement * max(len(mes_parties), len(autres)):
                g["avec"].append(l["carte"])
                break
        else:
            gardees.append(l)
    for g in gardees:  # nommer le groupe par sa condition de victoire (Mega Knight plutôt qu'Arrows)
        if g["carte"] not in CONDITIONS_VICTOIRE:
            principale = next((c for c in g["avec"] if c in CONDITIONS_VICTOIRE), None)
            if principale:
                g["avec"] = [g["carte"]] + [c for c in g["avec"] if c != principale]
                g["carte"] = principale
    return gardees, base


def archetypes_adverses(obs_moi, min_parties=3):
    base = taux_base(obs_moi)
    groupes = defaultdict(list)
    for o in obs_moi:
        groupes[nom_deck(tuple(sorted(o.deck_adv)))].append(o.victoire)
    lignes = []
    for nom, res in groupes.items():
        v, n = bilan(res)
        if n >= min_parties:
            t = ajuste(v, n, base)
            lignes.append({"nom": nom, "parties": n, "victoires": v, "taux": v / n,
                           "taux_ajuste": t, "ecart": t - base})
    lignes.sort(key=lambda l: (l["ecart"], -l["parties"]))
    return lignes


def decks_principaux(obs_moi, nb=3, min_parties=5):
    compte = Counter(o.deck for o in obs_moi)
    return [d for d, n in compte.most_common(nb) if n >= min_parties]


# --------------------------------------------------------------------------- améliorer un deck

def variantes(deck, obs_meta, min_communes=6, min_parties=8, nb=8):
    """Decks de la méta à 1 ou 2 cartes près du mien, avec leur taux de victoire."""
    deck = frozenset(deck)
    proches = [o for o in obs_meta if len(o.deck & deck) >= min_communes]
    if not proches:
        return None, []
    v_ref, n_ref = bilan(o.victoire for o in proches if o.deck == deck)
    v_tous, n_tous = bilan(o.victoire for o in proches)
    base = v_tous / n_tous if n_tous else 0.5
    reference = {"parties": n_ref, "taux": v_ref / n_ref if n_ref else None,
                 "taux_ajuste": ajuste(v_ref, n_ref, base), "proches": n_tous, "base": base}
    groupes = defaultdict(list)
    for o in proches:
        if o.deck != deck:
            groupes[(frozenset(deck - o.deck), frozenset(o.deck - deck))].append(o.victoire)
    lignes = []
    for (retire, ajoute), res in groupes.items():
        v, n = bilan(res)
        if n >= min_parties:
            t = ajuste(v, n, base)
            lignes.append({"retire": sorted(retire), "ajoute": sorted(ajoute), "parties": n,
                           "taux": v / n, "taux_ajuste": t, "gain": t - reference["taux_ajuste"]})
    lignes.sort(key=lambda l: l["gain"], reverse=True)
    return reference, lignes[:nb]


def contres(carte_menace, obs_meta, collection=None, min_parties=8, nb=6, exclure=()):
    """Cartes qui gagnent le plus souvent face à une carte donnée, dans la méta."""
    globales = {l["carte"]: l for l in meta_cartes(obs_meta)}
    face = [o for o in obs_meta if carte_menace in o.deck_adv]
    base = taux_base(face) if face else 0.5
    groupes = defaultdict(list)
    for o in face:
        for c in o.deck:
            groupes[c].append(o.victoire)
    lignes = []
    for carte, res in groupes.items():
        if carte == carte_menace or carte in exclure:
            continue
        v, n = bilan(res)
        if n < min_parties:
            continue
        t = ajuste(v, n, base)
        gen = globales.get(carte, {}).get("taux_ajuste", 0.5)
        niveau = None
        if collection is not None:
            if carte not in collection:
                continue
            niveau = niveau_jeu(collection[carte])
        lignes.append({"carte": carte, "parties": n, "taux": v / n, "taux_ajuste": t,
                       "gain": t - gen, "niveau": niveau})
    lignes.sort(key=lambda l: l["gain"], reverse=True)
    return lignes[:nb]


# --------------------------------------------------------------------------- façon de jouer

def _fuseau():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo("Europe/Paris")
    except Exception:
        return timezone.utc


def facon_de_jouer(combats, obs_moi, ecart_session=timedelta(minutes=45)):
    """Défaites en série, longueur des sessions, heures, niveau des cartes."""
    chrono = sorted((c for c in combats if c.victoire is not None), key=lambda c: c.date)
    apres = defaultdict(list)    # nombre de défaites d'affilée avant la partie
    rang = defaultdict(list)     # rang de la partie dans la session
    serie, numero, precedent = 0, 0, None
    for c in chrono:
        if precedent is None or c.date - precedent > ecart_session:
            serie, numero = 0, 0
        numero += 1
        apres["2 défaites ou plus" if serie >= 2 else "1 défaite" if serie == 1
              else "après une victoire ou en début de session"].append(c.victoire)
        rang["1re à 3e partie" if numero <= 3 else "4e à 6e partie" if numero <= 6
             else "7e partie et au-delà"].append(c.victoire)
        serie = 0 if c.victoire else serie + 1
        precedent = c.date

    fuseau = _fuseau()
    heures = defaultdict(list)
    for c in chrono:
        h = c.date.astimezone(fuseau).hour
        tranche = ("matin (6 h - 12 h)" if 6 <= h < 12 else "après-midi (12 h - 18 h)" if h < 18 and h >= 12
                   else "soirée (18 h - 23 h)" if 18 <= h < 23 else "nuit (23 h - 6 h)")
        heures[tranche].append(c.victoire)

    niveaux = defaultdict(list)
    for o in obs_moi:
        if o.niveau is None or o.niveau_adv is None:
            continue
        d = o.niveau - o.niveau_adv
        niveaux["mes cartes plus faibles (−0,5 niveau ou plus)" if d <= -0.5
                else "mes cartes plus fortes (+0,5 niveau ou plus)" if d >= 0.5
                else "niveaux équivalents"].append(o.victoire)

    def _taux(res):
        v, n = bilan(res)
        return v / n if n else None

    def tableau(groupes, ordre):
        lignes = []
        for nom in ordre:
            if nom in groupes:
                v, n = bilan(groupes[nom])
                lignes.append({"nom": nom, "parties": n, "victoires": v, "taux": v / n if n else None})
        return lignes

    return {
        "base": _taux([c.victoire for c in chrono]),
        "apres_defaites": tableau(apres, ["après une victoire ou en début de session", "1 défaite",
                                          "2 défaites ou plus"]),
        "session": tableau(rang, ["1re à 3e partie", "4e à 6e partie", "7e partie et au-delà"]),
        "heures": tableau(heures, ["matin (6 h - 12 h)", "après-midi (12 h - 18 h)",
                                   "soirée (18 h - 23 h)", "nuit (23 h - 6 h)"]),
        "niveaux": tableau(niveaux, ["mes cartes plus faibles (−0,5 niveau ou plus)", "niveaux équivalents",
                                     "mes cartes plus fortes (+0,5 niveau ou plus)"]),
    }


# --------------------------------------------------------------------------- synthèse

TYPES_DUEL = ("riverRaceDuel", "riverRaceDuelColosseum")


def _contient(brut, tag):
    return any(p.get("tag") == tag for cote in ("team", "opponent") for p in brut.get(cote) or [])


def _pct(t):
    return f"{round(t * 100)} %"


def _virgule(x):
    return f"{x:.1f}".replace(".", ",")


def condition_victoire(deck):
    """La carte qui définit un deck adverse (Mega Knight, Golem…)."""
    for w in CONDITIONS_VICTOIRE:
        if w in deck:
            return w
    return None


def matchups(obs_deck, min_parties=3):
    """Mes résultats par condition de victoire adverse, classés en facile / équilibré / difficile."""
    base = taux_base(obs_deck)
    groupes = defaultdict(list)
    for o in obs_deck:
        groupes[condition_victoire(o.deck_adv) or "Autres decks"].append(o.victoire)
    sortie = {"facile": [], "equilibre": [], "difficile": []}
    for nom, res in groupes.items():
        v, n = bilan(res)
        if n < min_parties:
            continue
        t = ajuste(v, n, 0.5, k=6)
        cat = "facile" if t >= 0.58 else "difficile" if t < 0.45 else "equilibre"
        sortie[cat].append({"nom": nom, "victoires": v, "parties": n, "taux": v / n})
    for liste in sortie.values():
        liste.sort(key=lambda l: l["parties"], reverse=True)
    return sortie, base


def habitudes(combats, obs_moi):
    """Constats sur ta façon de jouer : (ok, titre, constat, action). Les alertes d'abord."""
    jeu = facon_de_jouer(combats, obs_moi)
    base = jeu["base"]
    constats = []
    if base is None:
        return constats, jeu

    def ligne(groupe, nom):
        return next((l for l in jeu[groupe] if l["nom"] == nom), None)

    serie = ligne("apres_defaites", "2 défaites ou plus")
    if serie and serie["parties"] >= 8:
        mauvais = serie["taux"] < base - 0.08
        constats.append((not mauvais, "Après 2 défaites d'affilée",
                         f"tu gagnes {_pct(serie['taux'])} des parties suivantes (moyenne {_pct(base)}).",
                         "Arrête-toi après 2 défaites d'affilée : reviens plus tard, à tête reposée."
                         if mauvais else "Tu ne t'énerves pas après une défaite : continue comme ça."))

    longue = ligne("session", "7e partie et au-delà")
    if longue and longue["parties"] >= 8:
        mauvais = longue["taux"] < base - 0.08
        constats.append((not mauvais, "Longues sessions",
                         f"à partir de la 7e partie d'affilée, tu gagnes {_pct(longue['taux'])}.",
                         "Joue par sessions de 5 ou 6 parties maximum." if mauvais
                         else "Ta concentration tient sur les longues sessions."))

    hors_duel = [c for c in combats if c.type_code not in TYPES_DUEL and c.elixir_gaspille is not None]
    perdus = [c.elixir_gaspille for c in hors_duel if c.victoire is False]
    gagnes = [c.elixir_gaspille for c in hors_duel if c.victoire is True]
    if len(perdus) >= 5 and len(gagnes) >= 5:
        mp, mg = sum(perdus) / len(perdus), sum(gagnes) / len(gagnes)
        mauvais = mp > mg + 0.7 or mp > 3
        constats.append((not mauvais, "Élixir gaspillé",
                         f"{_virgule(mp)} en moyenne quand tu perds, {_virgule(mg)} quand tu gagnes.",
                         "Quand ta barre est presque pleine, pose quelque chose (une carte pas chère au fond "
                         "suffit) : de l'élixir perdu, c'est une carte en moins." if mauvais
                         else "Tu gères bien ton élixir."))

    decides = [c for c in combats if c.victoire is False and c.type_code not in TYPES_DUEL
               and c.type_code != "boatBattle"]
    if len(decides) >= 8:
        serrees = sum(1 for c in decides if c.couronnes_adverses - c.couronnes <= 1)
        ecrasees = sum(1 for c in decides if c.couronnes_adverses >= 3)
        if ecrasees / len(decides) >= 0.35:
            constats.append((False, "Défaites écrasantes",
                             f"{_pct(ecrasees / len(decides))} de tes défaites finissent à 3 couronnes.",
                             "Quand tu perds une tour, arrête d'attaquer à tout prix : défends près de ta tour "
                             "du roi et contre-attaque seulement avec ce qui a survécu."))
        elif serrees / len(decides) >= 0.6:
            constats.append((False, "Défaites serrées",
                             f"{_pct(serrees / len(decides))} de tes défaites se jouent à une couronne près.",
                             "Tu n'es pas loin : en double élixir, garde ton sort pour finir une tour abîmée "
                             "et ne lance pas d'attaque à l'aveugle en prolongation."))

    faible = ligne("niveaux", "mes cartes plus faibles (−0,5 niveau ou plus)")
    if faible and faible["parties"] >= 8 and faible["taux"] < base - 0.08:
        constats.append((False, "Niveau des cartes",
                         f"face à des cartes plus fortes que les tiennes, tu gagnes {_pct(faible['taux'])}.",
                         "Ce n'est pas ton jeu : monte d'abord les cartes de la liste « Cartes à monter »."))

    heures = [l for l in jeu["heures"] if l["parties"] >= 8]
    if len(heures) >= 2:
        moments = {"matin": "le matin", "après-midi": "l'après-midi", "soirée": "en soirée", "nuit": "la nuit"}
        meilleure = max(heures, key=lambda l: l["taux"])
        pire = min(heures, key=lambda l: l["taux"])
        if meilleure["taux"] - pire["taux"] >= 0.12:
            m1, m2 = (moments[l["nom"].split(" (")[0]] for l in (meilleure, pire))
            constats.append((False, "Moment de la journée",
                             f"tu gagnes {_pct(meilleure['taux'])} {m1} mais {_pct(pire['taux'])} {m2}.",
                             f"Garde tes parties importantes (classé, guerre) pour {m1}."))

    constats.sort(key=lambda c: c[0])  # alertes (False) d'abord
    return constats, jeu


def forme(combats, jours=7):
    """Taux de victoire des derniers jours comparé à avant."""
    dates = [c.date for c in combats if c.victoire is not None]
    if not dates:
        return None
    limite = max(dates) - timedelta(days=jours)
    recent = bilan(c.victoire for c in combats if c.date >= limite)
    avant = bilan(c.victoire for c in combats if c.date < limite)
    return {"recent": recent[0] / recent[1] if recent[1] else None, "parties_recent": recent[1],
            "avant": avant[0] / avant[1] if avant[1] else None, "parties_avant": avant[1], "jours": jours}


def synthese(combats, bruts_moi, bruts_meta, joueur, tag):
    """Toutes les analyses, du plus important au plus détaillé."""
    from .textes import JOUER_CONTRE  # import local : évite une dépendance circulaire

    obs_moi = list(observations(bruts_moi, tag=tag))
    obs_meta = recentes(observations([b for b in bruts_meta if not _contient(b, tag)],
                                     types=TYPES_META, deux_cotes=True))
    collection = {c.get("name"): c for c in (joueur or {}).get("cards") or []}
    mes_menaces, base = menaces(obs_moi)
    principaux = decks_principaux(obs_moi)

    par_deck = []
    for deck in principaux:
        obs_deck = [o for o in obs_moi if o.deck == deck]
        ref, var = variantes(deck, obs_meta)
        v, n = bilan(o.victoire for o in obs_deck)
        mu, _ = matchups(obs_deck)
        par_deck.append({"deck": tuple(sorted(deck)), "nom": nom_deck(tuple(sorted(deck))),
                         "parties": n, "taux": v / n if n else None, "matchups": mu,
                         "reference": ref, "variantes": var,
                         "conseil_variante": next((x for x in var if x["gain"] >= 0.03 and x["parties"] >= 15), None)})

    deck_principal = principaux[0] if principaux else frozenset()
    pires = []
    for m in mes_menaces:
        if m["ecart"] > -0.04 or m["parties"] < 4 or len(pires) >= 3:
            continue
        c = [x for x in contres(m["carte"], obs_meta, collection, exclure=deck_principal) if x["gain"] > 0.02]
        pires.append({**m, "conseil": JOUER_CONTRE.get(m["carte"]), "contres": c[:3]})

    constats, jeu = habitudes(combats, obs_moi)
    r = {"obs_moi": len(obs_moi), "obs_meta": len(obs_meta), "base": base,
         "menaces": mes_menaces[:12], "pires": pires, "archetypes_adverses": archetypes_adverses(obs_moi)[:10],
         "meta_cartes": meta_cartes(obs_meta), "meta_archetypes": meta_archetypes(obs_meta)[:12],
         "meta_decks": meta_decks(obs_meta), "par_deck": par_deck, "jeu": jeu, "habitudes": constats,
         "forme": forme(combats)}
    r["priorites"] = priorites(r)
    return r


def priorites(r, nb=3):
    """Les actions qui devraient te faire gagner le plus, en langage simple."""
    from .textes import fr

    candidats = []  # (importance, titre, pourquoi, action)
    for d in r["par_deck"][:2]:
        x = d["conseil_variante"]
        if x:
            candidats.append((x["gain"] * 1.5,
                              f"Remplace {', '.join(map(fr, x['retire']))} par {', '.join(map(fr, x['ajoute']))}",
                              f"Dans ton deck {fr(d['nom'].split(' + ')[0])}, les joueurs de ton niveau qui font ce "
                              f"changement gagnent {_pct(x['taux'])} de leurs parties ({x['parties']} parties "
                              f"observées), environ {round(x['gain'] * 100)} points de plus que ta version.",
                              "Essaie la nouvelle version sur une vingtaine de parties, puis regarde le prochain rapport."))
    for m in r["pires"][:2]:
        action = m["conseil"] or "Regarde des replays de parties perdues contre cette carte pour repérer ce qui coince."
        if m["contres"]:
            action += f" Dans ta collection, ce qui marche le mieux contre : {', '.join(fr(c['carte']) for c in m['contres'])}."
        candidats.append((-m["ecart"] * min(m["parties"], 30) / 15,
                          f"Apprends à jouer contre {fr(m['carte'])}",
                          f"Quand ton adversaire la joue, tu ne gagnes que {_pct(m['taux'])} ({m['victoires']} sur {m['parties']}), "
                          f"contre {_pct(r['base'])} en moyenne.", action))
    for ok, titre, constat, action in r["habitudes"]:
        if not ok:
            candidats.append((0.08, titre, constat[0].upper() + constat[1:], action))
    if r["obs_moi"] < 60:
        candidats.append((0.01, "Collecte tous les jours",
                          f"Seulement {r['obs_moi']} parties analysées pour l'instant.",
                          "Lance « py -m crstats tout » chaque jour : l'API ne garde que tes 25 derniers combats."))
    candidats.sort(key=lambda c: c[0], reverse=True)
    vus, sortie = set(), []
    for _, titre, pourquoi, action in candidats:
        if titre not in vus:
            vus.add(titre)
            sortie.append({"titre": titre, "pourquoi": pourquoi, "action": action})
    return sortie[:nb]
