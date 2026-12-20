"""Génération du rapport HTML (autonome, en français)."""

from datetime import datetime, timezone
from html import escape

from . import analyse

try:
    from zoneinfo import ZoneInfo
    FUSEAU = ZoneInfo("Europe/Paris")
except Exception:  # Windows sans le paquet tzdata
    FUSEAU = timezone.utc

ROLES = {"leader": "Chef", "coLeader": "Adjoint", "elder": "Aîné", "member": "Membre"}


# --------------------------------------------------------------------------- formats

def _date(d, heure=True):
    if not d:
        return "–"
    d = d.astimezone(FUSEAU)
    return d.strftime("%d/%m/%Y %H:%M" if heure else "%d/%m/%Y")


def _nb(x, decimales=0):
    if x is None:
        return "–"
    texte = f"{x:,.{decimales}f}".replace(",", "\u202f").replace(".", ",")
    return texte


def _pct(t):
    if t is None:
        return '<span class="neutre">–</span>'
    classe = "bon" if t >= 0.55 else "mauvais" if t < 0.45 else "neutre"
    return f'<span class="{classe}">{_nb(t * 100)} %</span>'


def _bilan(b):
    eg = f" · {b['egalites']}\u00a0N" if b.get("egalites") else ""
    return f"{b['victoires']}\u00a0V · {b['defaites']}\u00a0D{eg}"


def _cartes(deck):
    morceaux = []
    for nom in deck:
        if nom.endswith("*"):
            morceaux.append(f'<span class="carte evo" title="évoluée">{escape(nom[:-1])}</span>')
        else:
            morceaux.append(f'<span class="carte">{escape(nom)}</span>')
    return '<div class="cartes">' + "".join(morceaux) + "</div>"


def _tableau(entetes, lignes, classe=""):
    if not lignes:
        return '<p class="vide">Pas encore de données.</p>'
    tete = "".join(f"<th>{h}</th>" for h in entetes)
    corps = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in l) + "</tr>" for l in lignes)
    return f'<div class="defile"><table class="{classe}"><thead><tr>{tete}</tr></thead><tbody>{corps}</tbody></table></div>'


def _section(ident, titre, contenu, intro=""):
    intro = f'<p class="intro">{intro}</p>' if intro else ""
    return f'<section id="{ident}"><h2>{titre}</h2>{intro}{contenu}</section>'


# --------------------------------------------------------------------------- sections

def _section_profil(profil, combats):
    if not profil:
        return _section("profil", "Profil", '<p class="vide">Profil non récupéré.</p>')
    tuiles = [
        ("Trophées", _nb(profil["trophees"]), f"record {_nb(profil['record'])}"),
        ("Victoires", _pct(profil["taux"]), f"{_nb(profil['victoires'])} V / {_nb(profil['defaites'])} D"),
        ("Trois couronnes", _pct(profil["taux_trois_couronnes"]), "des victoires"),
        ("Meilleure ligue classée", _nb(profil["meilleure_ligue"]), "Voie des légendes"),
        ("Évolutions", f"{profil['evolutions']}/{profil['evolutions_total']}", "débloquées"),
        ("Combats archivés", _nb(len(combats)),
         f"depuis le {_date(combats[-1].date, False)}" if combats else "aucun"),
    ]
    html = '<div class="tuiles">' + "".join(
        f'<div class="tuile"><div class="etiquette">{e}</div><div class="valeur">{v}</div>'
        f'<div class="detail">{d}</div></div>' for e, v, d in tuiles) + "</div>"
    niveaux = " · ".join(f"<b>{n}</b> × niv. {niv}" for niv, n in profil["niveaux"][:6])
    html += f'<p class="intro">Collection : {profil["nb_cartes"]} cartes. {niveaux}.</p>'
    titre = f"Profil de {escape(profil['nom'] or '')} <small>{escape(profil['tag'] or '')}</small>"
    return _section("profil", titre, html)


def _section_types(combats):
    lignes = [[escape(l["type"]), l["parties"], _bilan(l), _pct(l["taux"]),
               l["trois_couronnes"], _nb(l["elixir_gaspille"], 1)]
              for l in analyse.stats_par_type(combats)]
    return _section("types", "Par type de partie", _tableau(
        ["Type", "Combats", "Bilan", "Victoires", "3 couronnes", "Élixir gaspillé moyen"], lignes),
        "Calculé sur les combats archivés (un duel de guerre compte pour un combat).")


def _section_decks(combats):
    lignes = []
    for l in analyse.stats_par_deck(combats)[:20]:
        detail = "<br>".join(f"{escape(t)} : {b['victoires']}/{b['victoires'] + b['defaites']}"
                             for t, b in l["par_type"])
        lignes.append([f"<b>{escape(l['nom'])}</b>{_cartes(l['deck'])}",
                       l["parties"], _bilan(l), _pct(l["taux"]), detail,
                       _nb(l["elixir_moyen"], 1), _date(l["dernier"], False)])
    return _section("decks", "Mes decks", _tableau(
        ["Deck", "Parties", "Bilan", "Victoires", "Par mode (V / joués)", "Élixir moyen", "Dernière fois"],
        lignes, "decks"),
        "Une manche de duel compte comme une partie, avec le deck joué dans cette manche. "
        "Les cartes en orange sont jouées évoluées. Attention aux petits échantillons.")


def _section_adversaires(combats):
    frequents, problematiques = analyse.stats_adversaires(combats)
    cartes_freq, cartes_pb = analyse.stats_cartes_adverses(combats)

    def lignes_decks(liste):
        return [[f"<b>{escape(l['nom'])}</b>{_cartes(l['deck'])}", l["parties"], _bilan(l), _pct(l["taux"])]
                for l in liste[:10]]

    html = "<h3>Decks adverses les plus fréquents</h3>"
    html += _tableau(["Deck adverse", "Rencontres", "Mon bilan", "Mes victoires"], lignes_decks(frequents), "decks")
    html += "<h3>Decks adverses les plus problématiques</h3>"
    html += '<p class="intro">Au moins 2 rencontres, classés par mon taux de victoire le plus bas.</p>'
    html += _tableau(["Deck adverse", "Rencontres", "Mon bilan", "Mes victoires"], lignes_decks(problematiques), "decks")
    html += "<h3>Cartes adverses</h3>"
    html += ('<p class="intro">Les decks identiques sont rares : regarder les cartes en face est souvent '
             "plus parlant. Gauche : les plus vues. Droite : celles contre lesquelles je gagne le moins "
             "(au moins 3 rencontres).</p>")
    gauche = _tableau(["Carte", "Vue", "Mes victoires"],
                      [[escape(l["carte"]), l["parties"], _pct(l["taux"])] for l in cartes_freq[:12]])
    droite = _tableau(["Carte", "Vue", "Mes victoires"],
                      [[escape(l["carte"]), l["parties"], _pct(l["taux"])] for l in cartes_pb[:12]])
    html += f'<div class="deux">{gauche}{droite}</div>'
    return _section("adversaires", "Adversaires", html)


def _section_elixir(combats):
    e = analyse.stats_elixir(combats)
    tuiles = [("Moyenne", _nb(e["moyenne"], 2)), ("En victoire", _nb(e["en_victoire"], 2)),
              ("En défaite", _nb(e["en_defaite"], 2))]
    html = '<div class="tuiles">' + "".join(
        f'<div class="tuile"><div class="etiquette">{a}</div><div class="valeur">{b}</div></div>'
        for a, b in tuiles) + "</div>"
    html += "<h3>Combats où j'ai le plus gaspillé</h3>"
    html += _tableau(["Date", "Type", "Résultat", "Élixir gaspillé"], [
        [_date(c.date), escape(c.type_libelle),
         {True: "Victoire", False: "Défaite", None: "Égalité"}[c.victoire],
         f"<b>{_nb(c.elixir_gaspille, 1)}</b>"] for c in e["pires"]])
    return _section("elixir", "Élixir gaspillé", html,
                    "Élixir perdu parce que la barre était pleine. Pour un duel, l'API donne le total "
                    "de toutes les manches : c'est pour cela que les duels sortent souvent en tête.")


def _section_cartes(joueur, combats):
    lignes = []
    for l in analyse.cartes_a_monter(joueur, combats):
        evo = (f"{l['evolution']}/{l['evolution_max']}" if l["evolution_max"] else "–")
        lignes.append([escape(l["carte"]), l["niveau"], f"+{l['manque']}", l["parties"],
                       _nb(l["exemplaires"]), evo])
    return _section("cartes", "Cartes à monter en priorité", _tableau(
        ["Carte", "Niveau", "Jusqu'au max", "Parties jouées avec", "Exemplaires", "Évolution"], lignes),
        f"Cartes de mes decks joués, classées par (parties jouées avec la carte) × (niveaux manquants "
        f"jusqu'au niveau {analyse.NIVEAU_MAX}). Les cartes déjà au maximum ne sont pas listées.")


def _section_clan(instantane, verif):
    clan = analyse.stats_clan(instantane)
    if not clan["nb_membres"]:
        return _section("clan", "Clan", '<p class="vide">Données du clan non récupérées.</p>')
    s = clan["statuts"]
    tuiles = [("Membres", clan["nb_membres"]),
              ("Ont joué la course en cours", clan["participants_course"]),
              ("Inactifs (7 jours et plus)", s.get("Inactif", 0)),
              ("Ne font pas la guerre", s.get("Ne fait pas la guerre", 0))]
    html = '<div class="tuiles">' + "".join(
        f'<div class="tuile"><div class="etiquette">{a}</div><div class="valeur">{b}</div></div>'
        for a, b in tuiles) + "</div>"

    # Vérification demandée : « 0 deck en guerre » selon RoyaleAPI.
    if verif["present_course"]:
        api = f"{verif['decks_api']} deck(s) dans la course en cours, dont {verif['decks_api_aujourdhui']} aujourd'hui"
    else:
        api = "je n'apparais pas parmi les participants de la course en cours"
    html += (f'<div class="encadre"><b>Vérification guerre (mon compte)</b> : selon l\'API, {api}. '
             f"Dans l'archive : {verif['combats_guerre_archives']} combat(s) de guerre "
             f"({verif['parties_guerre_archivees']} partie(s) ou manche(s)), le dernier le "
             f"{_date(verif['dernier_combat_guerre'])}. Si l'archive montre des combats de guerre "
             "récents mais que l'API compte 0 deck, ces combats ont probablement été joués pendant "
             "une course précédente ou un jour d'entraînement.</div>")

    statuts = {"Actif": "bon", "Pas encore joué cette course": "neutre",
               "Ne fait pas la guerre": "mauvais", "Inactif": "mauvais"}
    lignes = []
    for m in clan["membres"]:
        absent = ("aujourd'hui" if m["jours_absent"] == 0 else
                  f"il y a {m['jours_absent']} j" if m["jours_absent"] is not None else "–")
        hist = f"{m['courses_jouees']}/{m['courses_total']}" if m["courses_total"] else "–"
        lignes.append([
            f"<b>{escape(m['nom'] or '')}</b>", ROLES.get(m["role"], escape(m["role"] or "")),
            _nb(m["trophees"]), absent, f"{_nb(m['dons'])} / {_nb(m['dons_recus'])}",
            f"{m['decks_course']} ({m['decks_aujourdhui']} auj.)", _nb(m["renommee_course"]),
            hist, _nb(m["renommee_moyenne"]),
            f'<span class="{statuts[m["statut"]]}">{m["statut"]}</span>'])
    html += _tableau(["Membre", "Rôle", "Trophées", "Vu", "Dons / reçus", "Decks course",
                      "Renommée course", "Courses jouées", "Renommée moy.", "Statut"], lignes)
    titre = f"Clan {escape(clan['nom'] or '')} <small>{escape(clan['tag'] or '')}</small>"
    return _section("clan", titre, html,
                    f"« Courses jouées » : courses où le membre a utilisé au moins un deck, parmi les "
                    f"{clan['nb_courses_historique']} dernières de l'historique. Inactif : pas vu depuis 7 jours.")


# --------------------------------------------------------------------------- page

CSS = """
:root{--fond:#f6f7f9;--carte:#fff;--texte:#1d2330;--doux:#5d6677;--ligne:#e3e6eb;
--bon:#17803d;--mauvais:#c0392b;--accent:#2457c5;--evo:#b85c00}
@media (prefers-color-scheme:dark){:root{--fond:#14171c;--carte:#1d2128;--texte:#e8ebf0;
--doux:#9aa3b2;--ligne:#2d323b;--bon:#4cc27a;--mauvais:#ff7b6b;--accent:#7aa2ff;--evo:#ffab4a}}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
background:var(--fond);color:var(--texte)}
header{padding:28px 24px 8px;max-width:1200px;margin:auto}h1{margin:0;font-size:26px}
header p{margin:4px 0 0;color:var(--doux)}
nav{position:sticky;top:0;background:var(--fond);border-bottom:1px solid var(--ligne);z-index:1}
nav div{max-width:1200px;margin:auto;padding:8px 24px;display:flex;gap:18px;flex-wrap:wrap}
nav a{color:var(--accent);text-decoration:none;font-weight:500}
main{max-width:1200px;margin:auto;padding:8px 24px 48px}
section{background:var(--carte);border:1px solid var(--ligne);border-radius:12px;padding:20px;margin:20px 0}
h2{margin:0 0 6px;font-size:20px}h2 small{color:var(--doux);font-weight:400;font-size:14px}
h3{margin:22px 0 6px;font-size:16px}.intro{color:var(--doux);margin:4px 0 12px;font-size:14px}
.defile{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}
th{text-align:left;color:var(--doux);font-weight:500;border-bottom:1px solid var(--ligne);padding:6px 10px;white-space:nowrap}
td{border-bottom:1px solid var(--ligne);padding:7px 10px;vertical-align:top;font-variant-numeric:tabular-nums}
tr:last-child td{border-bottom:0}
.cartes{display:flex;flex-wrap:wrap;gap:4px;margin-top:4px;max-width:520px}
.carte{font-size:12px;padding:1px 6px;border:1px solid var(--ligne);border-radius:5px;color:var(--doux);white-space:nowrap}
.carte.evo{color:var(--evo);border-color:var(--evo)}
.bon{color:var(--bon);font-weight:600}.mauvais{color:var(--mauvais);font-weight:600}.neutre{color:var(--doux)}
.tuiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:12px 0}
.tuile{border:1px solid var(--ligne);border-radius:10px;padding:12px 14px}
.etiquette{color:var(--doux);font-size:13px}.valeur{font-size:24px;font-weight:650;margin-top:2px}
.detail{color:var(--doux);font-size:13px}
.deux{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:20px}
.encadre{border-left:3px solid var(--accent);padding:10px 14px;margin:14px 0;background:var(--fond);border-radius:0 8px 8px 0;font-size:14px}
.vide{color:var(--doux);font-style:italic}
footer{color:var(--doux);font-size:13px;text-align:center;padding-bottom:30px}
"""


def generer(instantane, combats_bruts, tag_joueur, maintenant=None):
    maintenant = maintenant or datetime.now(timezone.utc)
    joueur = instantane.get("joueur")
    combats = analyse.lire_combats(combats_bruts, tag_joueur)
    profil = analyse.resume_profil(joueur)
    verif = analyse.verification_guerre(instantane, combats, tag_joueur)
    date_collecte = analyse.date_api(instantane.get("date")) if instantane.get("date") else None

    sections = [
        _section_profil(profil, combats),
        _section_types(combats),
        _section_decks(combats),
        _section_adversaires(combats),
        _section_elixir(combats),
        _section_cartes(joueur, combats),
        _section_clan(instantane, verif),
    ]
    erreurs = instantane.get("erreurs") or {}
    avertissement = ""
    if erreurs:
        avertissement = ('<div class="encadre">Données incomplètes lors de la dernière collecte : '
                         + "; ".join(f"{escape(k)} : {escape(v)}" for k, v in erreurs.items()) + "</div>")
    nom = escape((profil or {}).get("nom") or tag_joueur)
    liens = [("profil", "Profil"), ("types", "Types"), ("decks", "Decks"), ("adversaires", "Adversaires"),
             ("elixir", "Élixir"), ("cartes", "Cartes à monter"), ("clan", "Clan")]
    nav = "".join(f'<a href="#{i}">{t}</a>' for i, t in liens)
    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>CrStats : {nom}</title><style>{CSS}</style></head>
<body><header><h1>CrStats : {nom}</h1>
<p>Rapport généré le {_date(maintenant)} · dernière collecte : {_date(date_collecte)}</p></header>
<nav><div>{nav}</div></nav>
<main>{avertissement}{''.join(sections)}</main>
<footer>Données : API officielle Clash Royale. Ce rapport n'est ni produit ni approuvé par Supercell.</footer>
</body></html>
"""
