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

def synthese(combats, bruts_moi, bruts_meta, joueur, tag):
    """Toutes les analyses d'amélioration, plus une liste de conseils prioritaires."""
    obs_moi = list(observations(bruts_moi, tag=tag))
    obs_meta = recentes(observations([b for b in bruts_meta if not _contient(b, tag)],
                                     types=TYPES_META, deux_cotes=True))
    collection = {c.get("name"): c for c in (joueur or {}).get("cards") or []}
    mes_menaces, base = menaces(obs_moi)
    principaux = decks_principaux(obs_moi)

    par_deck = []
    for deck in principaux:
        obs_deck = [o for o in obs_moi if o.deck == deck]
        m, b = menaces(obs_deck, min_parties=3)
        ref, var = variantes(deck, obs_meta)
        contres_deck = {}
        for menace in [l for l in m if l["ecart"] < -0.04][:3]:
            contres_deck[menace["carte"]] = contres(menace["carte"], obs_meta, collection, exclure=deck)
        v, n = bilan(o.victoire for o in obs_deck)
        par_deck.append({"deck": tuple(sorted(deck)), "nom": nom_deck(tuple(sorted(deck))),
                         "parties": n, "taux": v / n if n else None, "menaces": m[:6],
                         "reference": ref, "variantes": var, "contres": contres_deck})

    jeu = facon_de_jouer(combats, obs_moi)
    resultat = {
        "obs_moi": len(obs_moi), "obs_meta": len(obs_meta), "base": base,
        "menaces": mes_menaces[:12], "archetypes_adverses": archetypes_adverses(obs_moi)[:10],
        "meta_cartes": meta_cartes(obs_meta), "meta_archetypes": meta_archetypes(obs_meta)[:12],
        "meta_decks": meta_decks(obs_meta), "par_deck": par_deck, "jeu": jeu,
    }
    resultat["conseils"] = _conseils(resultat, combats, collection, principaux)
    return resultat


def _contient(brut, tag):
    return any(p.get("tag") == tag for cote in ("team", "opponent") for p in brut.get(cote) or [])


def _virgule(x):
    return f"{x:.1f}".replace(".", ",")


def _pct(t):
    return f"{round(t * 100)} %"


def _conseils(r, combats, collection, principaux):
    """Conseils prioritaires, du plus important au moins important. Texte brut (échappé à l'affichage)."""
    conseils = []
    if r["obs_moi"] < 60:
        conseils.append(("info", f"Seulement {r['obs_moi']} parties analysées : relance la collecte "
                                  "chaque jour pour des conclusions plus fiables."))
    if r["obs_meta"] < 300:
        conseils.append(("info", f"Méta encore peu fournie ({r['obs_meta']} decks observés) : lance "
                                  "« python -m crstats meta » pour l'enrichir."))

    for d in r["par_deck"][:2]:
        meilleure = next((v for v in d["variantes"] if v["gain"] >= 0.03 and v["parties"] >= 15), None)
        if meilleure:
            conseils.append(("deck", f"Deck {d['nom']} : dans la méta, la variante "
                             f"−{', '.join(meilleure['retire'])} +{', '.join(meilleure['ajoute'])} gagne "
                             f"{_pct(meilleure['taux'])} sur {meilleure['parties']} parties, soit environ "
                             f"+{round(meilleure['gain'] * 100)} points par rapport à ta version."))

    for rang, m in enumerate(r["menaces"][:2]):
        if m["ecart"] > -0.06 or m["parties"] < 5:
            continue
        avec = f" (souvent jouée avec {', '.join(m['avec'][:3])})" if m["avec"] else ""
        texte = (f"{m['carte']}{avec} est {'ta plus grosse' if rang == 0 else 'une autre'} menace : "
                 f"{m['victoires']} victoires sur "
                 f"{m['parties']} parties quand l'adversaire la joue ({_pct(m['taux'])}, contre "
                 f"{_pct(r['base'])} en moyenne).")
        for d in r["par_deck"]:
            c = (d["contres"].get(m["carte"]) or [])
            c = [x for x in c if x["gain"] > 0.02]
            if c:
                texte += (f" Avec ton deck {d['nom']}, les cartes qui s'en sortent le mieux face à elle dans "
                          f"la méta : {', '.join(x['carte'] for x in c[:3])}.")
                break
        conseils.append(("menace", texte))

    jeu = r["jeu"]
    serie = next((l for l in jeu["apres_defaites"] if l["nom"] == "2 défaites ou plus"), None)
    if serie and jeu["base"] and serie["parties"] >= 8 and serie["taux"] < jeu["base"] - 0.08:
        conseils.append(("jeu", f"Après 2 défaites d'affilée, tu ne gagnes plus que {_pct(serie['taux'])} "
                                f"(sur {serie['parties']} parties). Fais une pause après 2 défaites."))
    longue = next((l for l in jeu["session"] if l["nom"] == "7e partie et au-delà"), None)
    if longue and jeu["base"] and longue["parties"] >= 8 and longue["taux"] < jeu["base"] - 0.08:
        conseils.append(("jeu", f"À partir de la 7e partie d'une session, ton taux tombe à "
                                f"{_pct(longue['taux'])} : des sessions plus courtes te réussiraient mieux."))
    faible = next((l for l in jeu["niveaux"] if l["nom"].startswith("mes cartes plus faibles")), None)
    if faible and jeu["base"] and faible["parties"] >= 8 and faible["taux"] < jeu["base"] - 0.08:
        conseils.append(("jeu", f"Quand tes cartes ont un demi-niveau de moins que l'adversaire, tu gagnes "
                                f"{_pct(faible['taux'])} : monte en priorité les cartes de la section "
                                "« Cartes à monter »."))

    perdus = [c.elixir_gaspille for c in combats if c.victoire is False and c.elixir_gaspille is not None
              and c.type_code not in ("riverRaceDuel", "riverRaceDuelColosseum")]
    gagnes = [c.elixir_gaspille for c in combats if c.victoire is True and c.elixir_gaspille is not None
              and c.type_code not in ("riverRaceDuel", "riverRaceDuelColosseum")]
    if len(perdus) >= 5 and len(gagnes) >= 5:
        mp, mg = sum(perdus) / len(perdus), sum(gagnes) / len(gagnes)
        if mp > mg + 0.7:
            conseils.append(("jeu", f"Tu gaspilles {_virgule(mp)} élixir en moyenne quand tu perds, contre "
                                    f"{_virgule(mg)} quand tu gagnes : en défense, pose une carte avant que ta "
                                    "barre soit pleine (un cycle bon marché suffit)."))

    if principaux and r["meta_cartes"]:
        jouees = set().union(*principaux)
        fortes = [l for l in r["meta_cartes"] if l["usage"] >= 0.04 and l["taux_ajuste"] >= 0.52
                  and l["carte"] not in jouees and l["carte"] in collection
                  and niveau_jeu(collection[l["carte"]]) >= 15][:4]
        if fortes:
            conseils.append(("meta", "Cartes fortes de la méta que tu as déjà au niveau 15 ou 16 sans les jouer : "
                             + ", ".join(f"{l['carte']} ({_pct(l['taux'])})" for l in fortes) + "."))
    return conseils
