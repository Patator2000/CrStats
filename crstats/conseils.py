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
    source: str = "niveau"  # « niveau » (adversaires de ton niveau) ou « top » (meilleurs joueurs)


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
            source = b.get("_source", "niveau")
            obs = Obs(date, b.get("type"), _noms(ca), _noms(co), v, _niveau_moyen(ca), _niveau_moyen(co), source)
            yield obs
            if deux_cotes:
                inverse = None if v is None else not v
                yield Obs(date, obs.type_code, obs.deck_adv, obs.deck, inverse, obs.niveau_adv, obs.niveau, source)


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


APRES = ["après une victoire (ou en début de session)", "après 1 défaite", "après 2 défaites d'affilée ou plus"]
RANGS = ["parties 1 à 3", "parties 4 à 6", "partie 7 et au-delà"]
NIVEAUX = ["tes cartes plus faibles (un demi-niveau ou plus)", "niveaux équivalents",
           "tes cartes plus fortes (un demi-niveau ou plus)"]


def facon_de_jouer(combats, obs_moi, ecart_session=timedelta(minutes=45)):
    """Défaites en série, longueur des sessions, heure par heure, niveau des cartes.

    Une session = des parties enchaînées sans pause de plus de 45 minutes.
    """
    chrono = sorted((c for c in combats if c.victoire is not None), key=lambda c: c.date)
    apres = defaultdict(list)    # résultat de la partie selon ce qui s'est passé juste avant
    rang = defaultdict(list)     # résultat selon le rang de la partie dans la session
    serie, numero, precedent = 0, 0, None
    for c in chrono:
        if precedent is None or c.date - precedent > ecart_session:
            serie, numero = 0, 0
        numero += 1
        apres[APRES[min(serie, 2)]].append(c.victoire)
        rang[RANGS[0 if numero <= 3 else 1 if numero <= 6 else 2]].append(c.victoire)
        serie = 0 if c.victoire else serie + 1
        precedent = c.date

    fuseau = _fuseau()
    par_heure = defaultdict(list)
    for c in chrono:
        par_heure[c.date.astimezone(fuseau).hour].append(c.victoire)

    niveaux = defaultdict(list)
    for o in obs_moi:
        if o.niveau is None or o.niveau_adv is None:
            continue
        d = o.niveau - o.niveau_adv
        niveaux[NIVEAUX[0] if d <= -0.5 else NIVEAUX[2] if d >= 0.5 else NIVEAUX[1]].append(o.victoire)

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

    heures = []
    for h in range(24):
        v, n = bilan(par_heure.get(h, []))
        heures.append({"heure": h, "parties": n, "victoires": v, "taux": v / n if n else None})

    return {
        "base": _taux([c.victoire for c in chrono]),
        "apres_defaites": tableau(apres, APRES),
        "session": tableau(rang, RANGS),
        "heures": heures,
        "niveaux": tableau(niveaux, NIVEAUX),
    }


def creneaux(heures, largeur=2):
    """Regroupe les heures par créneaux de `largeur` heures (0 h-2 h, 2 h-4 h…)."""
    sortie = []
    for debut in range(0, 24, largeur):
        bloc = heures[debut:debut + largeur]
        v = sum(h["victoires"] for h in bloc)
        n = sum(h["parties"] for h in bloc)
        sortie.append({"debut": debut, "fin": debut + largeur, "parties": n, "victoires": v,
                       "taux": v / n if n else None})
    return sortie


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

    serie = ligne("apres_defaites", APRES[2])
    if serie and serie["parties"] >= 8:
        mauvais = serie["taux"] < base - 0.08
        constats.append((not mauvais, "Après 2 défaites d'affilée",
                         f"tu gagnes {_pct(serie['taux'])} de la partie suivante, contre {_pct(base)} d'habitude.",
                         "Fais une pause après 2 défaites d'affilée et reviens à tête reposée."
                         if mauvais else "Tu ne t'énerves pas après une défaite : continue comme ça."))

    longue = ligne("session", RANGS[2])
    if longue and longue["parties"] >= 8:
        mauvais = longue["taux"] < base - 0.08
        constats.append((not mauvais, "Longues sessions",
                         f"à partir de la 7e partie enchaînée, tu gagnes {_pct(longue['taux'])}, contre {_pct(base)} d'habitude.",
                         "Joue par sessions de 5 ou 6 parties maximum." if mauvais
                         else "Ta concentration tient sur les longues sessions."))

    # Élixir gaspillé comparé à l'adversaire du même combat (les bons joueurs gaspillent
    # quand l'adversaire gaspille aussi : seul l'écart compte).
    hors_duel = [c for c in combats if c.type_code not in TYPES_DUEL
                 and c.elixir_gaspille is not None and c.elixir_gaspille_adverse is not None]
    perdus = [c.elixir_gaspille - c.elixir_gaspille_adverse for c in hors_duel if c.victoire is False]
    gagnes = [c.elixir_gaspille - c.elixir_gaspille_adverse for c in hors_duel if c.victoire is True]
    if len(perdus) >= 6 and len(gagnes) >= 6:
        ep, eg = sum(perdus) / len(perdus), sum(gagnes) / len(gagnes)
        mauvais = ep >= 1.0 and ep - eg >= 0.7

        def signe(x):
            return f"{_virgule(abs(x))} de {'plus' if x >= 0 else 'moins'}"
        constats.append((not mauvais, "Élixir gaspillé (comparé à ton adversaire)",
                         f"quand tu perds, tu gaspilles en moyenne {signe(ep)} que ton adversaire ; "
                         f"quand tu gagnes, {signe(eg)}.",
                         "Attendre le bon timing vaut parfois un peu d'élixir, mais un écart régulier dans tes "
                         "défaites veut souvent dire que tu attends trop en défense : revois quelques replays."
                         if mauvais else "Tu ne gaspilles pas plus que tes adversaires : rien à corriger."))

    faible = ligne("niveaux", NIVEAUX[0])
    if faible and faible["parties"] >= 8 and faible["taux"] < base - 0.08:
        constats.append((False, "Niveau des cartes",
                         f"face à des cartes plus fortes que les tiennes, tu gagnes {_pct(faible['taux'])}.",
                         "Ce n'est pas ton jeu : monte d'abord les cartes de la liste « Cartes à monter »."))

    blocs = [b for b in creneaux(jeu["heures"]) if b["parties"] >= 6]
    if len(blocs) >= 2:
        def score(b):
            return ajuste(b["victoires"], b["parties"], base, k=6)
        meilleur, pire = max(blocs, key=score), min(blocs, key=score)
        if score(meilleur) - score(pire) >= 0.10:
            m = f"entre {meilleur['debut']} h et {meilleur['fin']} h"
            constats.append((False, "Heure de jeu",
                             f"tu gagnes {_pct(meilleur['taux'])} {m}, mais {_pct(pire['taux'])} entre "
                             f"{pire['debut']} h et {pire['fin']} h.",
                             f"Garde tes parties importantes (classé, guerre) pour {m}."))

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


def versions_archetype(deck, obs_meta, collection, min_parties=8, nb=4):
    """Meilleures versions de la méta qui jouent la même carte principale que ton deck."""
    deck = frozenset(deck)
    principale = condition_victoire(deck)
    if not principale:
        return None, []
    v_moi, n_moi = bilan(o.victoire for o in obs_meta if o.deck == deck)
    ma_version = {"parties": n_moi, "taux": v_moi / n_moi if n_moi else None,
                  "taux_ajuste": ajuste(v_moi, n_moi, 0.5)}
    groupes = defaultdict(list)
    for o in obs_meta:
        if o.deck != deck and condition_victoire(o.deck) == principale:
            groupes[o.deck].append(o.victoire)
    lignes = []
    for d, res in groupes.items():
        v, n = bilan(res)
        if n < min_parties:
            continue
        t = ajuste(v, n, 0.5)
        ajouts = []
        for c in sorted(d - deck):
            carte = collection.get(c)
            ajouts.append({"carte": c, "niveau": niveau_jeu(carte) if carte else None})
        lignes.append({"deck": tuple(sorted(d)), "parties": n, "taux": v / n, "taux_ajuste": t,
                       "gain": t - ma_version["taux_ajuste"], "ajouts": ajouts, "retraits": sorted(deck - d)})
    lignes.sort(key=lambda l: l["taux_ajuste"], reverse=True)
    return ma_version, lignes[:nb]


def cartes_conseillees(par_deck):
    """Cartes à débloquer ou monter pour passer à une meilleure version de tes decks."""
    cartes = {}
    for d in par_deck:
        propositions = []
        if d["conseil_variante"]:
            x = d["conseil_variante"]
            propositions += [(c, x["gain"], x["parties"]) for c in x["ajoute"]]
        for v in d["versions"]:
            if v["gain"] >= 0.03 and v["parties"] >= 15:
                propositions += [(a["carte"], v["gain"], v["parties"]) for a in v["ajouts"]]
        for carte, gain, n in propositions:
            if carte not in cartes or gain > cartes[carte]["gain"]:
                cartes[carte] = {"carte": carte, "gain": gain, "parties": n, "deck": d["nom"]}
    return sorted(cartes.values(), key=lambda c: c["gain"], reverse=True)[:6]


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
        ma_version, versions = versions_archetype(deck, obs_meta, collection)
        v, n = bilan(o.victoire for o in obs_deck)
        mu, _ = matchups(obs_deck)
        par_deck.append({"deck": tuple(sorted(deck)), "nom": nom_deck(tuple(sorted(deck))),
                         "parties": n, "taux": v / n if n else None, "matchups": mu,
                         "reference": ref, "variantes": var, "ma_version": ma_version, "versions": versions,
                         "conseil_variante": next((x for x in var if x["gain"] >= 0.03 and x["parties"] >= 15), None)})

    deck_principal = principaux[0] if principaux else frozenset()
    pires = []
    for m in mes_menaces:
        if m["ecart"] > -0.04 or m["parties"] < 4 or len(pires) >= 3:
            continue
        c = [x for x in contres(m["carte"], obs_meta, collection, exclure=deck_principal) if x["gain"] > 0.02]
        pires.append({**m, "conseil": JOUER_CONTRE.get(m["carte"]), "contres": c[:3]})

    meta_par_source = {}
    for source in ("niveau", "top"):
        obs = [o for o in obs_meta if o.source == source]
        if obs:
            meta_par_source[source] = {"obs": len(obs), "cartes": meta_cartes(obs),
                                       "archetypes": meta_archetypes(obs), "decks": meta_decks(obs, nb=20)}

    constats, jeu = habitudes(combats, obs_moi)
    r = {"obs_moi": len(obs_moi), "obs_meta": len(obs_meta), "base": base,
         "menaces": mes_menaces[:15], "pires": pires, "archetypes_adverses": archetypes_adverses(obs_moi)[:10],
         "meta": meta_par_source, "par_deck": par_deck, "jeu": jeu, "habitudes": constats,
         "forme": forme(combats), "cartes_conseillees": cartes_conseillees(par_deck),
         "peu_de_donnees": len(obs_moi) < 60}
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
                              f"Dans ton deck {fr(d['nom'].split(' + ')[0])}, les joueurs qui font ce changement "
                              f"gagnent {_pct(x['taux'])} de leurs parties ({x['parties']} parties observées), "
                              f"environ {round(x['gain'] * 100)} points de plus que ta version.",
                              "Essaie la nouvelle version sur une vingtaine de parties, puis regarde le rapport."))
    for m in r["pires"][:2]:
        action = m["conseil"] or "Revois quelques replays de défaites contre cette carte pour repérer ce qui coince."
        if m["contres"]:
            action += f" Dans ta collection, ce qui marche le mieux contre : {', '.join(fr(c['carte']) for c in m['contres'])}."
        candidats.append((-m["ecart"] * min(m["parties"], 30) / 15,
                          f"Apprends à jouer contre {fr(m['carte'])}",
                          f"Quand ton adversaire la joue, tu ne gagnes que {_pct(m['taux'])} ({m['victoires']} sur "
                          f"{m['parties']}), contre {_pct(r['base'])} d'habitude.", action))
    for ok, titre, constat, action in r["habitudes"]:
        if not ok:
            candidats.append((0.08, titre, constat[0].upper() + constat[1:], action))
    candidats.sort(key=lambda c: c[0], reverse=True)
    vus, sortie = set(), []
    for _, titre, pourquoi, action in candidats:
        if titre not in vus:
            vus.add(titre)
            sortie.append({"titre": titre, "pourquoi": pourquoi, "action": action})
    return sortie[:nb]
