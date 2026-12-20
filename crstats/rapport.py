"""Génération du rapport HTML : l'essentiel d'abord, les détails repliés en bas."""

from datetime import datetime, timezone
from html import escape

from . import analyse, conseils
from .textes import fr

try:
    from zoneinfo import ZoneInfo
    FUSEAU = ZoneInfo("Europe/Paris")
except Exception:  # Windows sans le paquet tzdata
    FUSEAU = timezone.utc

ROLES = {"leader": "Chef", "coLeader": "Adjoint", "elder": "Aîné", "member": "Membre"}
NBSP = "\u00a0"


# --------------------------------------------------------------------------- petits outils

def _date(d, heure=True):
    if not d:
        return "–"
    return d.astimezone(FUSEAU).strftime("%d/%m/%Y %H:%M" if heure else "%d/%m/%Y")


def _nb(x, decimales=0):
    if x is None:
        return "–"
    return f"{x:,.{decimales}f}".replace(",", "\u202f").replace(".", ",")


def _pct(t):
    if t is None:
        return '<span class="neutre">–</span>'
    classe = "bon" if t >= 0.55 else "mauvais" if t < 0.45 else "neutre"
    return f'<span class="{classe}">{_nb(t * 100)}{NBSP}%</span>'


def _bilan(b):
    eg = f" · {b['egalites']}{NBSP}N" if b.get("egalites") else ""
    return f"{b['victoires']}{NBSP}V{NBSP}· {b['defaites']}{NBSP}D{eg}"


def _carte(nom):
    evo = nom.endswith("*")
    nom = nom.rstrip("*")
    if evo:
        return f'<span class="carte evo" title="évoluée">{escape(fr(nom))}</span>'
    return f'<span class="carte">{escape(fr(nom))}</span>'


def _cartes(deck):
    return '<div class="cartes">' + "".join(_carte(n) for n in deck) + "</div>"


def _tableau(entetes, lignes, classe=""):
    if not lignes:
        return '<p class="vide">Pas encore assez de données.</p>'
    tete = "".join(f"<th>{h}</th>" for h in entetes)
    corps = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in l) + "</tr>" for l in lignes)
    return f'<div class="defile"><table class="{classe}"><thead><tr>{tete}</tr></thead><tbody>{corps}</tbody></table></div>'


def _section(ident, titre, contenu, intro=""):
    intro = f'<p class="intro">{intro}</p>' if intro else ""
    return f'<section id="{ident}"><h2>{titre}</h2>{intro}{contenu}</section>'


def _plie(titre, contenu, ouvert=False):
    return f'<details{" open" if ouvert else ""}><summary>{titre}</summary><div class="plie">{contenu}</div></details>'


def _nom_deck(nom):
    return " + ".join(fr(n) for n in nom.split(" + "))


def _changement(x):
    return ("".join(f'<span class="carte moins">− {escape(fr(c))}</span>' for c in x["retire"])
            + "".join(f'<span class="carte plus">+ {escape(fr(c))}</span>' for c in x["ajoute"]))


# --------------------------------------------------------------------------- en-tête

def _entete(profil, syn, combats):
    tuiles = []
    f = syn["forme"]
    if f and f["recent"] is not None:
        tendance = ""
        if f["avant"] is not None and f["parties_avant"] >= 10:
            diff = round((f["recent"] - f["avant"]) * 100)
            fleche = "↗" if diff >= 3 else "↘" if diff <= -3 else "→"
            classe = "bon" if diff >= 3 else "mauvais" if diff <= -3 else "neutre"
            tendance = (f'<div class="detail"><span class="{classe}">{fleche} {"+" if diff > 0 else ""}{diff} pts</span>'
                        f" par rapport à avant ({_nb(f['avant'] * 100)}{NBSP}%)</div>")
        tuiles.append(f'<div class="tuile grande"><div class="etiquette">Ta forme ({f["jours"]} derniers jours)</div>'
                      f'<div class="valeur">{_pct(f["recent"])}</div>'
                      f'<div class="detail">de victoires sur {f["parties_recent"]} parties</div>{tendance}</div>')
    if profil:
        tuiles.append(f'<div class="tuile"><div class="etiquette">Trophées</div><div class="valeur">'
                      f'{_nb(profil["trophees"])}</div><div class="detail">record {_nb(profil["record"])}</div></div>')
        tuiles.append(f'<div class="tuile"><div class="etiquette">Depuis toujours</div><div class="valeur">'
                      f'{_pct(profil["taux"])}</div><div class="detail">{_nb(profil["parties"])} parties</div></div>')
    tuiles.append(f'<div class="tuile"><div class="etiquette">Analysé</div><div class="valeur">{len(combats)}</div>'
                  f'<div class="detail">combats archivés · {syn["obs_meta"]} decks de la méta</div></div>')
    return '<div class="tuiles">' + "".join(tuiles) + "</div>"


# --------------------------------------------------------------------------- l'essentiel

def _section_priorites(syn):
    if not syn["priorites"]:
        return _section("priorites", "Tes priorités",
                        '<p class="vide">Rien d\'alarmant : continue de collecter chaque jour pour affiner.</p>')
    cartes = "".join(
        f'<div class="priorite"><div class="numero">{i}</div><div><h3>{escape(p["titre"])}</h3>'
        f'<p>{escape(p["pourquoi"])}</p><p class="action">→ {escape(p["action"])}</p></div></div>'
        for i, p in enumerate(syn["priorites"], 1))
    return _section("priorites", "Tes priorités", cartes, "Ce qui devrait te faire gagner le plus, dans l'ordre.")


def _matchups(mu):
    colonnes = [("facile", "Faciles", "bon"), ("equilibre", "Équilibrés", "neutre"), ("difficile", "Difficiles", "mauvais")]
    html = '<div class="matchups">'
    for cle, titre, classe in colonnes:
        items = "".join(f'<li><span>{escape(fr(m["nom"]))}</span><span class="score">{m["victoires"]}/{m["parties"]}</span></li>'
                        for m in mu[cle]) or '<li class="vide">aucun</li>'
        html += f'<div class="colonne {classe}"><h4>{titre}</h4><ul>{items}</ul></div>'
    return html + "</div>"


def _section_deck(syn):
    if not syn["par_deck"]:
        return _section("deck", "Ton deck", '<p class="vide">Il faut au moins 5 parties avec un même deck.</p>')
    d = syn["par_deck"][0]
    html = (f'<div class="deck-tete"><div><h3>{escape(_nom_deck(d["nom"]))}</h3>{_cartes(d["deck"])}</div>'
            f'<div class="deck-score">{_pct(d["taux"])}<div class="detail">sur {d["parties"]} parties</div></div></div>')
    html += "<h4>Contre quels decks ?</h4>" + _matchups(d["matchups"])
    html += ('<p class="intro">Chaque deck adverse est nommé par sa carte principale. '
             "Le score est ton nombre de victoires sur le nombre de parties.</p>")
    x = d["conseil_variante"]
    if x:
        html += (f'<div class="encadre"><b>Changement conseillé</b> : {_changement(x)}'
                 f"<br>Les joueurs de ton niveau qui jouent cette version gagnent {_pct(x['taux'])} "
                 f"({x['parties']} parties), environ <b>+{round(x['gain'] * 100)} points</b> par rapport à la tienne.</div>")
    for autre in syn["par_deck"][1:]:
        contenu = _cartes(autre["deck"]) + "<h4>Contre quels decks ?</h4>" + _matchups(autre["matchups"])
        y = autre["conseil_variante"]
        if y:
            contenu += (f'<div class="encadre"><b>Changement conseillé</b> : {_changement(y)} '
                        f"({_pct(y['taux'])} sur {y['parties']} parties, +{round(y['gain'] * 100)} points)</div>")
        html += _plie(f"Ton autre deck : {escape(_nom_deck(autre['nom']))} · {_pct(autre['taux'])} sur "
                      f"{autre['parties']} parties", contenu)
    return _section("deck", "Ton deck", html)


def _section_pertes(syn):
    if not syn["pires"]:
        return _section("pertes", "Contre quoi tu perds",
                        '<p class="vide">Aucune carte adverse ne te pose de vrai problème pour l\'instant.</p>')
    html = ""
    for m in syn["pires"]:
        avec = (f'<div class="detail">souvent jouée avec {escape(", ".join(fr(c) for c in m["avec"][:4]))}</div>'
                if m["avec"] else "")
        conseil = f'<p><b>Comment jouer contre</b> : {escape(m["conseil"])}</p>' if m["conseil"] else ""
        contres = ""
        if m["contres"]:
            contres = ('<p><b>Dans ta collection, ce qui marche le mieux contre</b> (chez les joueurs de ton niveau) :</p>'
                       + '<div class="cartes">' + "".join(_carte(c["carte"]) for c in m["contres"]) + "</div>")
        html += (f'<div class="menace"><div class="menace-tete"><div><h3>{escape(fr(m["carte"]))}</h3>{avec}</div>'
                 f'<div class="deck-score">{_nb(m["taux"] * 100)}{NBSP}%<div class="detail">{m["victoires"]} victoires sur '
                 f'{m["parties"]} · <span class="mauvais">{round(m["ecart"] * 100):+d} pts</span> sous ta moyenne</div>'
                 f'</div></div>{conseil}{contres}</div>')
    return _section("pertes", "Contre quoi tu perds", html,
                    f"Les cartes adverses contre lesquelles tu gagnes nettement moins que ta moyenne ({_pct(syn['base'])}).")


def _section_jeu(syn):
    if not syn["habitudes"]:
        return _section("jeu", "Ta façon de jouer", '<p class="vide">Pas encore assez de parties pour juger tes habitudes.</p>')
    items = "".join(
        f'<li class="{"ok" if ok else "alerte"}"><span class="icone">{"✓" if ok else "!"}</span><div>'
        f'<b>{escape(titre)}</b> : {escape(constat)}<div class="action">{escape(action)}</div></div></li>'
        for ok, titre, constat, action in syn["habitudes"])
    return _section("jeu", "Ta façon de jouer", f'<ul class="habitudes">{items}</ul>',
                    "Ce que tes résultats disent de tes habitudes, au-delà du deck.")


def _section_cartes(joueur, combats):
    lignes = analyse.cartes_a_monter(joueur, combats, nb=5)
    if not lignes:
        return _section("cartes", "Cartes à monter", '<p class="vide">Tes cartes jouées sont déjà au maximum.</p>')
    items = "".join(f'<li><span class="nom">{escape(fr(l["carte"]))}</span>'
                    f'<span class="niveau">niveau {l["niveau"]} → {analyse.NIVEAU_MAX}</span>'
                    f'<span class="detail">jouée dans {l["parties"]} parties</span></li>' for l in lignes)
    return _section("cartes", "Cartes à monter en priorité", f'<ol class="a-monter">{items}</ol>',
                    "Les cartes de tes decks que tu joues le plus et qui sont le plus loin du niveau maximum.")


def _section_clan(instantane, verif):
    clan = analyse.stats_clan(instantane)
    if not clan["nb_membres"]:
        return _section("clan", "Ton clan", '<p class="vide">Données du clan non récupérées.</p>')
    s = clan["statuts"]
    tuiles = [("Membres", clan["nb_membres"]), ("Ont joué la course en cours", clan["participants_course"]),
              ("Inactifs depuis 7 jours ou plus", s.get("Inactif", 0)),
              ("Ne font jamais la guerre", s.get("Ne fait pas la guerre", 0))]
    html = '<div class="tuiles">' + "".join(
        f'<div class="tuile"><div class="etiquette">{a}</div><div class="valeur">{b}</div></div>' for a, b in tuiles) + "</div>"

    def noms(statut):
        liste = [m for m in clan["membres"] if m["statut"] == statut]
        return ", ".join(escape(m["nom"] or "") for m in liste) or "personne"

    html += (f'<p><b>Inactifs</b> (à retirer pour faire de la place) : {noms("Inactif")}.</p>'
             f'<p><b>Actifs mais ne font pas la guerre</b> (à relancer) : {noms("Ne fait pas la guerre")}.</p>')
    if verif["present_course"]:
        api = f"tu as joué {verif['decks_api']} deck(s) dans la course en cours"
    else:
        api = "tu n'apparais pas parmi les participants de la course en cours"
    html += (f'<p class="intro">Ta guerre : selon le jeu, {api}. Ton archive contient '
             f"{verif['combats_guerre_archives']} combat(s) de guerre, le dernier le {_date(verif['dernier_combat_guerre'])}.</p>")

    statuts = {"Actif": "bon", "Pas encore joué cette course": "neutre", "Ne fait pas la guerre": "mauvais", "Inactif": "mauvais"}
    lignes = []
    for m in clan["membres"]:
        absent = ("aujourd'hui" if m["jours_absent"] == 0 else
                  f"il y a {m['jours_absent']}{NBSP}j" if m["jours_absent"] is not None else "–")
        lignes.append([f"<b>{escape(m['nom'] or '')}</b>", ROLES.get(m["role"], escape(m["role"] or "")),
                       _nb(m["trophees"]), absent, _nb(m["dons"]), m["decks_course"],
                       f"{m['courses_jouees']}/{m['courses_total']}" if m["courses_total"] else "–",
                       f'<span class="{statuts[m["statut"]]}">{m["statut"]}</span>'])
    html += _plie("Tous les membres", _tableau(
        ["Membre", "Rôle", "Trophées", "Vu", "Dons", "Decks cette course", "Courses jouées (récentes)", "Statut"], lignes))
    return _section("clan", f"Ton clan : {escape(clan['nom'] or '')}", html)


# --------------------------------------------------------------------------- pour aller plus loin

def _details(combats, syn):
    blocs = []

    lignes = []
    for l in analyse.stats_par_deck(combats)[:15]:
        detail = "<br>".join(f"{escape(t)} : {b['victoires']}/{b['victoires'] + b['defaites']}" for t, b in l["par_type"])
        lignes.append([f"<b>{escape(_nom_deck(l['nom']))}</b>{_cartes(l['deck'])}", l["parties"], _bilan(l),
                       _pct(l["taux"]), detail])
    blocs.append(_plie("Tous mes decks", _tableau(["Deck", "Parties", "Bilan", "Victoires", "Par mode"], lignes, "decks")
                       + '<p class="intro">Les cartes en orange sont jouées évoluées. Une manche de duel compte comme une partie.</p>'))

    blocs.append(_plie("Résultats par mode de jeu", _tableau(
        ["Mode", "Combats", "Bilan", "Victoires", "3 couronnes", "Élixir gaspillé"],
        [[escape(l["type"]), l["parties"], _bilan(l), _pct(l["taux"]), l["trois_couronnes"], _nb(l["elixir_gaspille"], 1)]
         for l in analyse.stats_par_type(combats)])))

    blocs.append(_plie("Toutes les cartes adverses qui te gênent", _tableau(
        ["Carte adverse", "Parties", "Tes victoires", "Écart à ta moyenne"],
        [[escape(fr(m["carte"])) + (f'<div class="detail">avec {escape(", ".join(fr(c) for c in m["avec"][:4]))}</div>'
                                     if m["avec"] else ""),
          m["parties"], _pct(m["taux"]), f"{round(m['ecart'] * 100):+d} pts"]
         for m in syn["menaces"] if m["ecart"] < 0])))

    if syn["obs_meta"]:
        meta = "<h4>Decks les plus joués</h4>" + _tableau(["Deck", "Présence", "Victoires"], [
            [escape(_nom_deck(a["nom"])), f"{_nb(a['usage'] * 100, 1)}{NBSP}%", _pct(a["taux"])]
            for a in syn["meta_archetypes"]])
        fortes = sorted([c for c in syn["meta_cartes"] if c["usage"] >= 0.03], key=lambda c: c["taux_ajuste"], reverse=True)[:12]
        meta += "<h4>Cartes qui gagnent le plus</h4>" + _tableau(["Carte", "Présence", "Victoires"], [
            [escape(fr(c["carte"])), f"{_nb(c['usage'] * 100)}{NBSP}%", _pct(c["taux"])] for c in fortes])
        meta += "<h4>Meilleurs decks</h4>" + _tableau(["Deck", "Parties", "Victoires"], [
            [f"<b>{escape(_nom_deck(d['nom']))}</b>{_cartes(d['deck'])}", d["parties"], _pct(d["taux"])]
            for d in syn["meta_decks"]], "decks")
        blocs.append(_plie(f"La méta à ton niveau ({syn['obs_meta']} decks observés, 28 derniers jours)", meta))

    jeu = syn["jeu"]
    tableaux = ""
    for titre, cle in (("Après des défaites", "apres_defaites"), ("Longueur de session", "session"),
                       ("Moment de la journée", "heures"), ("Niveau de tes cartes face à l'adversaire", "niveaux")):
        tableaux += f"<h4>{titre}</h4>" + _tableau(["Situation", "Parties", "Victoires"],
                                                    [[escape(l["nom"]), l["parties"], _pct(l["taux"])] for l in jeu[cle]])
    blocs.append(_plie("Chiffres détaillés sur ta façon de jouer", tableaux))

    e = analyse.stats_elixir(combats)
    blocs.append(_plie("Combats où tu as le plus gaspillé d'élixir", _tableau(
        ["Date", "Mode", "Résultat", "Élixir gaspillé"],
        [[_date(c.date), escape(c.type_libelle), {True: "Victoire", False: "Défaite", None: "Égalité"}[c.victoire],
          f"<b>{_nb(c.elixir_gaspille, 1)}</b>"] for c in e["pires"]])
        + '<p class="intro">Pour un duel, le jeu donne le total de toutes les manches.</p>'))
    return _section("details", "Pour aller plus loin", "".join(blocs), "Clique sur un titre pour l'ouvrir.")


# --------------------------------------------------------------------------- page

CSS = """
:root{--fond:#f6f7f9;--carte:#fff;--texte:#1d2330;--doux:#5d6677;--ligne:#e3e6eb;
--bon:#17803d;--mauvais:#c0392b;--accent:#2457c5;--evo:#b85c00;--alerte:#b85c00}
@media (prefers-color-scheme:dark){:root{--fond:#14171c;--carte:#1d2128;--texte:#e8ebf0;
--doux:#9aa3b2;--ligne:#2d323b;--bon:#4cc27a;--mauvais:#ff7b6b;--accent:#7aa2ff;--evo:#ffab4a;--alerte:#ffab4a}}
*{box-sizing:border-box}body{margin:0;font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
background:var(--fond);color:var(--texte)}
header{padding:28px 20px 4px;max-width:960px;margin:auto}h1{margin:0;font-size:26px}
header p{margin:4px 0 0;color:var(--doux);font-size:14px}
nav{position:sticky;top:0;background:var(--fond);border-bottom:1px solid var(--ligne);z-index:1}
nav div{max-width:960px;margin:auto;padding:8px 20px;display:flex;gap:16px;flex-wrap:wrap;font-size:15px}
nav a{color:var(--accent);text-decoration:none;font-weight:500}
main{max-width:960px;margin:auto;padding:4px 20px 48px}
section{background:var(--carte);border:1px solid var(--ligne);border-radius:14px;padding:22px;margin:18px 0}
h2{margin:0 0 4px;font-size:21px}h3{margin:0;font-size:17px}h4{margin:18px 0 8px;font-size:15px}
.intro{color:var(--doux);margin:4px 0 14px;font-size:14px}p{margin:8px 0}
.tuiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:14px 0}
.tuile{background:var(--carte);border:1px solid var(--ligne);border-radius:12px;padding:12px 14px}
.tuile.grande{grid-column:span 2}.tuile.grande .valeur{font-size:34px}
.etiquette{color:var(--doux);font-size:13px}.valeur{font-size:25px;font-weight:650;margin-top:2px}
.detail{color:var(--doux);font-size:13px;font-weight:400}
.bon{color:var(--bon);font-weight:600}.mauvais{color:var(--mauvais);font-weight:600}.neutre{color:var(--doux)}
.priorite{display:flex;gap:14px;padding:14px 0;border-top:1px solid var(--ligne)}.priorite:first-of-type{border-top:0}
.numero{flex:0 0 34px;height:34px;border-radius:50%;background:var(--accent);color:#fff;font-weight:700;
display:flex;align-items:center;justify-content:center}
.action{color:var(--accent);font-weight:500}
.cartes{display:flex;flex-wrap:wrap;gap:5px;margin-top:6px}
.carte{font-size:13px;padding:2px 8px;border:1px solid var(--ligne);border-radius:6px;white-space:nowrap;font-weight:400}
.carte.evo{color:var(--evo);border-color:var(--evo)}
.carte.moins{color:var(--mauvais);border-color:var(--mauvais);margin:0 4px}
.carte.plus{color:var(--bon);border-color:var(--bon);margin:0 4px}
.deck-tete,.menace-tete{display:flex;justify-content:space-between;gap:16px;align-items:flex-start}
.deck-score{text-align:right;font-size:28px;font-weight:650;white-space:nowrap}
.matchups{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.colonne{border:1px solid var(--ligne);border-top:3px solid currentColor;border-radius:10px;padding:8px 12px}
.colonne h4{margin:2px 0 6px}.colonne ul{list-style:none;margin:0;padding:0;color:var(--texte);font-weight:400}
.colonne li{display:flex;justify-content:space-between;gap:8px;padding:3px 0;font-size:14px}
.score{color:var(--doux);font-variant-numeric:tabular-nums}
.menace{border-top:1px solid var(--ligne);padding:14px 0}.menace:first-of-type{border-top:0;padding-top:4px}
.habitudes{list-style:none;padding:0;margin:0}
.habitudes li{display:flex;gap:12px;padding:12px 0;border-top:1px solid var(--ligne)}.habitudes li:first-child{border-top:0}
.icone{flex:0 0 26px;height:26px;border-radius:50%;display:flex;align-items:center;justify-content:center;
font-weight:700;font-size:14px;color:#fff}
.ok .icone{background:var(--bon)}.alerte .icone{background:var(--alerte)}
@media (prefers-color-scheme:dark){.icone,.numero{color:#14171c}}
.habitudes .action{margin-top:2px}.ok .action{color:var(--doux);font-weight:400}
.a-monter{margin:0;padding-left:22px}.a-monter li{padding:6px 0}
.a-monter .nom{font-weight:600;margin-right:10px}.a-monter .niveau{margin-right:10px}
.encadre{border-left:3px solid var(--accent);padding:10px 14px;margin:16px 0 4px;background:var(--fond);
border-radius:0 8px 8px 0;font-size:15px;line-height:1.9}
details{border-top:1px solid var(--ligne)}details:first-of-type{border-top:0}
summary{cursor:pointer;padding:12px 0;font-weight:600;color:var(--accent)}
.plie{padding:0 0 16px}
.defile{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}
th{text-align:left;color:var(--doux);font-weight:500;border-bottom:1px solid var(--ligne);padding:6px 10px;white-space:nowrap}
td{border-bottom:1px solid var(--ligne);padding:7px 10px;vertical-align:top;font-variant-numeric:tabular-nums}
tr:last-child td{border-bottom:0}
.vide{color:var(--doux);font-style:italic}
footer{color:var(--doux);font-size:13px;text-align:center;padding-bottom:30px}
@media (max-width:640px){.matchups{grid-template-columns:1fr}.tuile.grande{grid-column:auto}
section{padding:16px}.deck-tete,.menace-tete{flex-direction:column}.deck-score{text-align:left}}
"""


def generer(instantane, combats_bruts, tag_joueur, meta_bruts=(), maintenant=None):
    maintenant = maintenant or datetime.now(timezone.utc)
    joueur = instantane.get("joueur")
    combats = analyse.lire_combats(combats_bruts, tag_joueur)
    profil = analyse.resume_profil(joueur)
    verif = analyse.verification_guerre(instantane, combats, tag_joueur)
    syn = conseils.synthese(combats, combats_bruts, list(meta_bruts), joueur, tag_joueur)
    date_collecte = analyse.date_api(instantane.get("date")) if instantane.get("date") else None

    sections = [
        _section_priorites(syn),
        _section_deck(syn),
        _section_pertes(syn),
        _section_jeu(syn),
        _section_cartes(joueur, combats),
        _section_clan(instantane, verif),
        _details(combats, syn),
    ]
    erreurs = instantane.get("erreurs") or {}
    avertissement = ""
    if erreurs:
        avertissement = ('<div class="encadre">Données incomplètes lors de la dernière collecte : '
                         + "; ".join(f"{escape(k)} : {escape(v)}" for k, v in erreurs.items()) + "</div>")
    nom = escape((profil or {}).get("nom") or tag_joueur)
    liens = [("priorites", "Priorités"), ("deck", "Ton deck"), ("pertes", "Contre quoi tu perds"),
             ("jeu", "Ta façon de jouer"), ("cartes", "Cartes à monter"), ("clan", "Clan"), ("details", "Détails")]
    nav = "".join(f'<a href="#{i}">{t}</a>' for i, t in liens)
    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>CrStats : {nom}</title><style>{CSS}</style></head>
<body><header><h1>{nom}</h1>
<p>Rapport du {_date(maintenant)} · données récupérées le {_date(date_collecte)}</p>
{_entete(profil, syn, combats)}</header>
<nav><div>{nav}</div></nav>
<main>{avertissement}{''.join(sections)}</main>
<footer>Données : API officielle Clash Royale. Ce rapport n'est ni produit ni approuvé par Supercell.</footer>
</body></html>
"""
