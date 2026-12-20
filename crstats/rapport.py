"""Génération du rapport HTML : l'essentiel d'abord, avec les images des cartes."""

from datetime import datetime, timezone
from html import escape

from . import analyse, conseils
from .textes import fr

try:
    from zoneinfo import ZoneInfo
    FUSEAU = ZoneInfo("Europe/Paris")
except Exception:  # Windows sans le paquet tzdata
    FUSEAU = timezone.utc

NBSP = "\u00a0"


# --------------------------------------------------------------------------- formats

def _date(d, heure=True):
    if not d:
        return "–"
    return d.astimezone(FUSEAU).strftime("%d/%m/%Y à %H:%M" if heure else "%d/%m/%Y")


def _nb(x, decimales=0):
    if x is None:
        return "–"
    return f"{x:,.{decimales}f}".replace(",", "\u202f").replace(".", ",")


def _pct(t, colore=True):
    if t is None:
        return '<span class="doux">–</span>'
    if not colore:
        return f"{_nb(t * 100)}{NBSP}%"
    classe = "bon" if t >= 0.55 else "mauvais" if t < 0.45 else ""
    return f'<span class="{classe}">{_nb(t * 100)}{NBSP}%</span>'


def _pts(e):
    pts = round(e * 100)
    classe = "bon" if pts >= 3 else "mauvais" if pts <= -3 else "doux"
    return f'<span class="{classe}">{pts:+d}{NBSP}pts</span>'


def _nom_deck(nom):
    return " + ".join(fr(n) for n in nom.split(" + "))


# --------------------------------------------------------------------------- cartes (images)

def infos_cartes(instantane, *listes_combats):
    """Nom anglais -> {image, image_evo, elixir, rarete}, depuis le catalogue, ta collection et les combats."""
    infos = {}

    def completer(nom, **valeurs):
        fiche = infos.setdefault(nom, {})
        for k, v in valeurs.items():
            if v is not None and fiche.get(k) is None:
                fiche[k] = v

    for nom, fiche in (instantane.get("cartes") or {}).items():
        completer(nom, **fiche)
    for c in (instantane.get("joueur") or {}).get("cards") or []:
        icones = c.get("iconUrls") or {}
        completer(c.get("name"), image=icones.get("medium"), image_evo=icones.get("evolutionMedium"),
                  elixir=c.get("elixirCost"), rarete=c.get("rarity"))
    for combats in listes_combats:
        for b in combats:
            for cote in ("team", "opponent"):
                for p in b.get(cote) or []:
                    for c in p.get("cards") or []:
                        completer(c.get("name"), elixir=c.get("elixirCost"), rarete=c.get("rarity"))
    return infos


class Cartes:
    """Fabrique les vignettes de cartes (image + élixir), avec le nom en secours si l'image manque."""

    def __init__(self, infos):
        self.infos = infos

    def tuile(self, nom, petite=False, niveau=None):
        evo = nom.endswith("*")
        nom = nom.rstrip("*")
        fiche = self.infos.get(nom, {})
        image = (fiche.get("image_evo") if evo else None) or fiche.get("image")
        rarete = (fiche.get("rarete") or "common").lower()
        classes = f"ct r-{escape(rarete)}" + (" evo" if evo else "") + (" petite" if petite else "")
        titre = escape(fr(nom) + (" (évoluée)" if evo else ""))
        img = (f'<img src="{escape(image)}" alt="" loading="lazy" onerror="this.remove()">' if image else "")
        elixir = f'<span class="ct-elixir">{fiche["elixir"]}</span>' if fiche.get("elixir") is not None and not petite else ""
        niv = f'<span class="ct-niveau">niv. {niveau}</span>' if niveau is not None else ""
        return f'<div class="{classes}" title="{titre}">{img}<span class="ct-nom">{escape(fr(nom))}</span>{elixir}{niv}</div>'

    def deck(self, cartes, petite=False):
        # Les évolutions d'abord, puis par coût d'élixir, comme dans le jeu.
        def ordre(n):
            return (not n.endswith("*"), self.infos.get(n.rstrip("*"), {}).get("elixir") or 0, n)
        tuiles = "".join(self.tuile(n, petite) for n in sorted(cartes, key=ordre))
        return f'<div class="deck{" mini" if petite else ""}">{tuiles}</div>'

    def elixir_moyen(self, cartes):
        couts = [self.infos.get(n.rstrip("*"), {}).get("elixir") for n in cartes]
        couts = [c for c in couts if isinstance(c, (int, float))]
        return sum(couts) / len(couts) if couts else None


# --------------------------------------------------------------------------- briques

def _section(ident, icone, titre, contenu, intro=""):
    intro = f'<p class="intro">{intro}</p>' if intro else ""
    return (f'<section id="{ident}"><h2><span class="h-icone">{icone}</span>{titre}</h2>'
            f"{intro}{contenu}</section>")


def _vide(texte):
    return f'<p class="vide">{texte}</p>'


def _plie(titre, contenu):
    return f'<details><summary>{titre}</summary><div class="plie">{contenu}</div></details>'


def _tableau(colonnes, lignes, tri=True):
    """colonnes : [(titre, triable)] ; lignes : [[(html, valeur_de_tri)]]."""
    if not lignes:
        return _vide("Pas encore assez de données.")
    tete = "".join(f'<th{" data-tri" if t and tri else ""}>{c}</th>' for c, t in colonnes)
    corps = "".join("<tr>" + "".join(f'<td data-v="{escape(str(v))}">{h}</td>' for h, v in l) + "</tr>"
                    for l in lignes)
    return f'<div class="defile"><table class="{"tri" if tri else ""}"><thead><tr>{tete}</tr></thead><tbody>{corps}</tbody></table></div>'


def _jauge(t):
    if t is None:
        return ""
    return f'<span class="jauge"><span style="width:{max(0, min(100, t * 100)):.0f}%"></span></span>'


# --------------------------------------------------------------------------- en-tête

def _entete(profil, syn, combats, maintenant, date_collecte, tag):
    nom = escape((profil or {}).get("nom") or tag)
    f = syn["forme"]
    forme = ""
    if f and f["recent"] is not None:
        tendance = ""
        if f["avant"] is not None and f["parties_avant"] >= 10:
            diff = round((f["recent"] - f["avant"]) * 100)
            fleche = "▲" if diff >= 3 else "▼" if diff <= -3 else "■"
            classe = "bon" if diff >= 3 else "mauvais" if diff <= -3 else "doux"
            tendance = f'<span class="{classe}">{fleche} {diff:+d} pts</span> par rapport à avant'
        forme = (f'<div class="forme"><div class="etiquette">Ta forme · {f["jours"]} derniers jours</div>'
                 f'<div class="grand">{_pct(f["recent"], colore=False)}</div>'
                 f'<div class="doux">de victoires sur {f["parties_recent"]} parties</div>'
                 f'<div class="tendance">{tendance}</div></div>')
    chiffres = []
    if profil:
        chiffres += [("🏆", _nb(profil["trophees"]), f"record {_nb(profil['record'])}"),
                     ("⚔️", _pct(profil["taux"], colore=False), f"de victoires sur {_nb(profil['parties'])} parties"),
                     ("👑", _pct(profil["taux_trois_couronnes"], colore=False), "de tes victoires à 3 couronnes")]
    chiffres.append(("📚", _nb(len(combats)), "combats dans ton archive"))
    puces = "".join(f'<div class="chiffre"><span class="emoji">{e}</span><div><b>{v}</b>'
                    f'<div class="doux">{d}</div></div></div>' for e, v, d in chiffres)
    return (f'<header class="hero"><div class="hero-in"><div class="hero-haut"><div>'
            f'<div class="marque">CrStats</div><h1>{nom}</h1>'
            f'<div class="doux">{escape((profil or {}).get("tag") or tag)}'
            f'{" · " + escape(profil["clan"]) if profil and profil.get("clan") else ""}</div></div>{forme}</div>'
            f'<div class="chiffres">{puces}</div>'
            f'<div class="maj">Mis à jour le {_date(date_collecte or maintenant)} · prochaine mise à jour automatique '
            f"dans moins de 4 heures</div></div></header>")


# --------------------------------------------------------------------------- l'essentiel

def _section_priorites(syn):
    if not syn["priorites"]:
        return _section("priorites", "🎯", "Tes priorités",
                        _vide("Rien d'alarmant pour l'instant. Les conseils s'affinent au fil de tes parties."))
    cartes = "".join(
        f'<div class="priorite"><div class="numero">{i}</div><div><h3>{escape(p["titre"])}</h3>'
        f'<p>{escape(p["pourquoi"])}</p><p class="action">{escape(p["action"])}</p></div></div>'
        for i, p in enumerate(syn["priorites"], 1))
    return _section("priorites", "🎯", "Tes priorités", cartes, "Ce qui devrait te faire gagner le plus, dans l'ordre.")


def _matchups(mu):
    colonnes = [("facile", "Faciles", "bon"), ("equilibre", "Équilibrés", "moyen"), ("difficile", "Difficiles", "mauvais")]
    html = '<div class="matchups">'
    for cle, titre, classe in colonnes:
        items = "".join(f'<li><span>{escape(fr(m["nom"]))}</span><span class="score">{m["victoires"]}/{m["parties"]}</span></li>'
                        for m in mu[cle]) or '<li class="doux">aucun pour l\'instant</li>'
        html += f'<div class="colonne {classe}"><h4>{titre}</h4><ul>{items}</ul></div>'
    return html + "</div>"


def _versions(d, cartes):
    if not d["versions"]:
        return ""
    ma = d["ma_version"]
    ref = (f"Ta version exacte : {_pct(ma['taux'])} sur {ma['parties']} parties observées."
           if ma and ma["parties"] else "Ta version exacte n'apparaît pas encore dans la méta observée.")
    html = (f'<h4>Les meilleures versions de ton archétype</h4><p class="intro">Les decks de la méta qui jouent '
            f"aussi {escape(fr(analyse.nom_deck(d['deck']).split(' + ')[0]))}, classés du plus gagnant au moins gagnant. "
            f"{ref}</p>")
    for v in d["versions"]:
        ajouts = "".join(cartes.tuile(a["carte"], petite=True, niveau=a["niveau"]) for a in v["ajouts"])
        retraits = "".join(cartes.tuile(r, petite=True) for r in v["retraits"])
        manque = [a for a in v["ajouts"] if a["niveau"] is None]
        alerte = (f'<div class="doux">Pas encore débloquée : {escape(", ".join(fr(a["carte"]) for a in manque))}</div>'
                  if manque else "")
        html += (f'<div class="version"><div class="version-tete"><div>{_pct(v["taux"])} '
                 f'<span class="doux">sur {v["parties"]} parties</span></div><div>{_pts(v["gain"])} '
                 f'<span class="doux">vs ta version</span></div></div>{cartes.deck(v["deck"], petite=True)}'
                 f'<div class="diff"><div><span class="doux">Ajoute</span><div class="rangee">{ajouts}</div></div>'
                 f'<div><span class="doux">Retire</span><div class="rangee">{retraits}</div></div></div>{alerte}</div>')
    return html


def _section_deck(syn, cartes):
    if not syn["par_deck"]:
        return _section("deck", "🃏", "Ton deck", _vide("Il faut au moins 5 parties avec un même deck."))
    d = syn["par_deck"][0]
    em = cartes.elixir_moyen(d["deck"])
    html = (f'<div class="deck-tete"><div><h3>{escape(_nom_deck(d["nom"]))}</h3>'
            f'<div class="doux">{d["parties"]} parties · élixir moyen {_nb(em, 1)}</div></div>'
            f'<div class="score-grand">{_pct(d["taux"])}</div></div>{cartes.deck(d["deck"])}')
    x = d["conseil_variante"]
    if x:
        html += (f'<div class="conseil"><b>Changement conseillé</b><div class="echange">'
                 + "".join(cartes.tuile(c, petite=True) for c in x["retire"]) + '<span class="fleche">→</span>'
                 + "".join(cartes.tuile(c, petite=True) for c in x["ajoute"])
                 + f'</div><div>Les joueurs qui font ce changement gagnent {_pct(x["taux"])} ({x["parties"]} parties), '
                   f'environ <b>{round(x["gain"] * 100):+d} points</b> par rapport à ta version.</div></div>')
    html += "<h4>Contre quels decks ?</h4>" + _matchups(d["matchups"])
    html += '<p class="intro">Chaque deck adverse est nommé par sa carte principale. Score : tes victoires / tes parties.</p>'
    html += _versions(d, cartes)
    for autre in syn["par_deck"][1:]:
        contenu = cartes.deck(autre["deck"]) + "<h4>Contre quels decks ?</h4>" + _matchups(autre["matchups"]) + _versions(autre, cartes)
        html += _plie(f"Ton autre deck : {escape(_nom_deck(autre['nom']))} · {_pct(autre['taux'])} sur {autre['parties']} parties",
                      contenu)
    return _section("deck", "🃏", "Ton deck", html)


def _section_pertes(syn, cartes):
    if not syn["pires"]:
        return _section("pertes", "⚠️", "Contre quoi tu perds",
                        _vide("Aucune carte adverse ne te pose de vrai problème pour l'instant."))
    html = ""
    for m in syn["pires"]:
        avec = "".join(cartes.tuile(c, petite=True) for c in m["avec"][:5])
        avec = f'<div class="doux">souvent avec</div><div class="rangee">{avec}</div>' if m["avec"] else ""
        conseil = f'<p><b>Comment jouer contre :</b> {escape(m["conseil"])}</p>' if m["conseil"] else ""
        contres = ""
        if m["contres"]:
            contres = ('<p><b>Dans ta collection, ce qui marche le mieux contre :</b></p><div class="rangee">'
                       + "".join(cartes.tuile(c["carte"], petite=True, niveau=c["niveau"]) for c in m["contres"]) + "</div>")
        html += (f'<div class="menace"><div class="menace-tete">{cartes.tuile(m["carte"])}<div class="menace-info">'
                 f'<h3>{escape(fr(m["carte"]))}</h3><div><b>{_pct(m["taux"], colore=False)}</b> de victoires '
                 f'<span class="doux">({m["victoires"]} sur {m["parties"]})</span></div>'
                 f'<div>{_pts(m["ecart"])} <span class="doux">sous ta moyenne</span></div>{avec}</div></div>'
                 f"{conseil}{contres}</div>")
    return _section("pertes", "⚠️", "Contre quoi tu perds", html,
                    f"Les cartes adverses contre lesquelles tu gagnes nettement moins que d'habitude ({_pct(syn['base'], colore=False)}).")


def _graphique_heures(heures, base):
    """Colonnes : taux de victoire par heure (heures avec au moins 2 parties), ligne de référence = ta moyenne."""
    l, h, g, b, hh = 720, 230, 46, 26, 14
    zone = h - b - hh
    pas = (l - g) / 24
    largeur = min(18, pas - 6)

    def y(t):
        return hh + zone * (1 - t)

    svg = [f'<svg viewBox="0 0 {l} {h}" class="graphe" role="img" aria-label="Taux de victoire par heure de la journée">']
    for t in (0, 0.5, 1):
        svg.append(f'<line x1="{g}" x2="{l}" y1="{y(t):.1f}" y2="{y(t):.1f}" class="grille"/>'
                   f'<text x="{g - 6}" y="{y(t) + 4:.1f}" class="axe" text-anchor="end">{int(t * 100)} %</text>')
    for hr in heures:
        x = g + pas * hr["heure"] + (pas - largeur) / 2
        if hr["heure"] % 3 == 0:
            svg.append(f'<text x="{x + largeur / 2:.1f}" y="{h - 8}" class="axe" text-anchor="middle">{hr["heure"]} h</text>')
        if hr["parties"] >= 2:
            haut = y(hr["taux"])
            bas = y(0)
            r = min(4, max(0.0, bas - haut))
            chemin = (f"M{x:.1f},{bas:.1f} V{haut + r:.1f} Q{x:.1f},{haut:.1f} {x + r:.1f},{haut:.1f} "
                      f"H{x + largeur - r:.1f} Q{x + largeur:.1f},{haut:.1f} {x + largeur:.1f},{haut + r:.1f} V{bas:.1f} Z")
            info = (f"{hr['heure']} h - {hr['heure'] + 1} h : {round(hr['taux'] * 100)} % de victoires "
                    f"({hr['victoires']} sur {hr['parties']})")
            svg.append(f'<rect x="{g + pas * hr["heure"]:.1f}" y="{hh}" width="{pas:.1f}" height="{zone}" '
                       f'class="cible" data-info="{escape(info)}"/><path d="{chemin}" class="barre"/>')
    if base is not None:
        svg.append(f'<line x1="{g}" x2="{l - 60}" y1="{y(base):.1f}" y2="{y(base):.1f}" class="reference"/>'
                   f'<text x="{l}" y="{y(base) + 4:.1f}" class="axe" text-anchor="end">moy. {round(base * 100)} %</text>')
    svg.append("</svg>")
    return '<div class="graphe-boite">' + "".join(svg) + '<div class="infobulle" hidden></div></div>'


def _lignes_stats(lignes, prefixe=""):
    if not lignes:
        return _vide("Pas encore assez de parties.")
    return '<div class="stats">' + "".join(
        f'<div class="stat"><div>{prefixe}{escape(l["nom"])}</div><div class="stat-val">{_jauge(l["taux"])}'
        f'<b>{_pct(l["taux"], colore=False)}</b><span class="doux">{l["parties"]} parties</span></div></div>'
        for l in lignes) + "</div>"


def _section_jeu(syn):
    jeu = syn["jeu"]
    html = ""
    if syn["habitudes"]:
        html += '<ul class="habitudes">' + "".join(
            f'<li class="{"ok" if ok else "alerte"}"><span class="pastille">{"✓" if ok else "!"}</span><div>'
            f'<b>{escape(titre)}</b> : {escape(constat)}<div class="action">{escape(action)}</div></div></li>'
            for ok, titre, constat, action in syn["habitudes"]) + "</ul>"
    else:
        html += _vide("Pas encore assez de parties pour juger tes habitudes.")
    if any(h["parties"] >= 2 for h in jeu["heures"]):
        html += ("<h4>À quelle heure tu gagnes le plus</h4>"
                 '<p class="intro">Ton taux de victoire selon l\'heure où tu joues (heures avec au moins 2 parties). '
                 "Touche ou survole une barre pour le détail.</p>" + _graphique_heures(jeu["heures"], jeu["base"]))
    html += ("<h4>La partie qui suit…</h4>"
             '<p class="intro">Ton taux de victoire selon le résultat des parties juste avant.</p>'
             + _lignes_stats(jeu["apres_defaites"]))
    html += ("<h4>Au fil d'une session</h4>"
             '<p class="intro">Une session = des parties enchaînées sans pause de plus de 45 minutes. '
             "Est-ce que tu gagnes moins quand tu joues longtemps d'affilée ?</p>"
             + _lignes_stats(jeu["session"], "Tes "))
    html += ("<h4>Le niveau de tes cartes</h4>"
             '<p class="intro">Ton taux de victoire selon le niveau moyen de ton deck comparé à celui de l\'adversaire.</p>'
             + _lignes_stats(jeu["niveaux"], "Avec "))
    return _section("jeu", "🧠", "Ta façon de jouer", html, "Ce que tes résultats disent de tes habitudes, au-delà du deck.")


def _section_cartes(joueur, combats, syn, cartes):
    collection = {c.get("name"): c for c in (joueur or {}).get("cards") or []}
    html = ""
    jouees = analyse.cartes_a_monter(joueur, combats, nb=6)
    if jouees:
        html += ('<h4>Tes cartes les plus jouées</h4><p class="intro">Classées par (parties jouées avec) × '
                 "(niveaux manquants jusqu'au niveau 16).</p><div class=\"grille-cartes\">")
        for l in jouees:
            html += (f'<div class="fiche">{cartes.tuile(l["carte"], niveau=l["niveau"])}'
                     f'<div><b>{escape(fr(l["carte"]))}</b><div class="doux">niveau {l["niveau"]} → 16</div>'
                     f'<div class="doux">{l["parties"]} parties</div></div></div>')
        html += "</div>"
    conseillees = syn["cartes_conseillees"]
    if conseillees:
        html += ('<h4>Pour améliorer ton deck</h4><p class="intro">Les cartes qui apparaissent dans les meilleures '
                 "versions de ton deck (voir « Ton deck »). Les monter te prépare à changer de version.</p>"
                 '<div class="grille-cartes">')
        for c in conseillees:
            carte = collection.get(c["carte"])
            niv = analyse.niveau_jeu(carte) if carte else None
            etat = f"niveau {niv} → 16" if niv is not None else "pas encore débloquée"
            html += (f'<div class="fiche">{cartes.tuile(c["carte"], niveau=niv)}<div><b>{escape(fr(c["carte"]))}</b>'
                     f'<div class="doux">{etat}</div><div>{_pts(c["gain"])} <span class="doux">avec</span></div></div></div>')
        html += "</div>"
    if not html:
        html = _vide("Tes cartes jouées sont déjà au maximum.")
    return _section("cartes", "⬆️", "Cartes à monter", html)


def _tableaux_meta(m, cartes):
    archetypes = _tableau([("Deck", True), ("Présence", True), ("Victoires", True), ("Parties", True)], [
        [(f"<b>{escape(_nom_deck(a['nom']))}</b>", fr(a["nom"])), (f"{_nb(a['usage'] * 100, 1)}{NBSP}%", a["usage"]),
         (_pct(a["taux"]), a["taux"]), (a["parties"], a["parties"])] for a in m["archetypes"]])
    decks = _tableau([("Deck", False), ("Victoires", True), ("Parties", True)], [
        [(f"<b>{escape(_nom_deck(d['nom']))}</b>{cartes.deck(d['deck'], petite=True)}", ""),
         (_pct(d["taux"]), d["taux"]), (d["parties"], d["parties"])] for d in m["decks"]])
    liste_cartes = _tableau([("Carte", True), ("Présence", True), ("Victoires", True)], [
        [(f'<div class="carte-ligne">{cartes.tuile(c["carte"], petite=True)}{escape(fr(c["carte"]))}</div>', fr(c["carte"])),
         (f"{_nb(c['usage'] * 100)}{NBSP}%", c["usage"]), (_pct(c["taux"]), c["taux"])]
        for c in m["cartes"] if c["usage"] >= 0.02])
    return (f"<h4>Les decks (par carte principale)</h4>{archetypes}"
            f"<h4>Les decks exacts qui gagnent le plus</h4>{decks}"
            f"<h4>Les cartes</h4>{liste_cartes}")


def _section_meta(syn, cartes):
    meta = syn["meta"]
    if not meta:
        return _section("meta", "🌍", "La méta", _vide("Pas encore de données de méta : elles arrivent au prochain passage."))
    noms = {"niveau": ("Ton niveau", "les combats récents de tes adversaires, donc des joueurs de ton niveau"),
            "top": ("Top classement", "les combats récents des meilleurs joueurs du classement mondial")}
    onglets = "".join(f'<button class="onglet{" actif" if i == 0 else ""}" data-onglet="meta-{s}">{noms[s][0]} '
                      f'<span class="doux">· {meta[s]["obs"]} decks</span></button>' for i, s in enumerate(meta))
    panneaux = "".join(f'<div class="panneau" id="meta-{s}"{"" if i == 0 else " hidden"}><p class="intro">D\'après '
                       f"{noms[s][1]} (28 derniers jours). Clique sur un titre de colonne pour trier.</p>"
                       f"{_tableaux_meta(meta[s], cartes)}</div>" for i, s in enumerate(meta))
    absent = ("" if "top" in meta else
              '<p class="intro">Le classement des meilleurs joueurs n\'est pas encore disponible : seule ta méta '
              "(tes adversaires) est affichée.</p>")
    return _section("meta", "🌍", "La méta", f'<div class="onglets">{onglets}</div>{absent}{panneaux}')


def _section_details(combats, syn, cartes):
    blocs = []
    lignes = []
    for l in analyse.stats_par_deck(combats)[:20]:
        modes = "<br>".join(f"{escape(t)} : {b['victoires']}/{b['victoires'] + b['defaites']}" for t, b in l["par_type"])
        lignes.append([(f"<b>{escape(_nom_deck(l['nom']))}</b>{cartes.deck(l['deck'], petite=True)}", ""),
                       (l["parties"], l["parties"]), (_pct(l["taux"]), l["taux"] if l["taux"] is not None else -1),
                       (modes, ""), (_date(l["dernier"], False), l["dernier"].isoformat())])
    blocs.append(_plie("Tous mes decks", _tableau(
        [("Deck", False), ("Parties", True), ("Victoires", True), ("Par mode", False), ("Dernière fois", True)], lignes)
        + '<p class="intro">Les cartes avec un contour violet sont jouées évoluées. Une manche de duel compte comme une partie.</p>'))
    blocs.append(_plie("Résultats par mode de jeu", _tableau(
        [("Mode", True), ("Combats", True), ("Victoires", True), ("3 couronnes", True)],
        [[(escape(l["type"]), l["type"]), (l["parties"], l["parties"]), (_pct(l["taux"]), l["taux"] or 0),
          (l["trois_couronnes"], l["trois_couronnes"])] for l in analyse.stats_par_type(combats)])))
    blocs.append(_plie("Toutes les cartes adverses qui te gênent", _tableau(
        [("Carte adverse", True), ("Parties", True), ("Tes victoires", True), ("Écart à ta moyenne", True)],
        [[(f'<div class="carte-ligne">{cartes.tuile(m["carte"], petite=True)}{escape(fr(m["carte"]))}</div>', fr(m["carte"])),
          (m["parties"], m["parties"]), (_pct(m["taux"]), m["taux"]), (_pts(m["ecart"]), m["ecart"])]
         for m in syn["menaces"] if m["ecart"] < 0])))
    heures = [h for h in syn["jeu"]["heures"] if h["parties"]]
    blocs.append(_plie("Tes résultats heure par heure", _tableau(
        [("Heure", True), ("Parties", True), ("Victoires", True)],
        [[(f"{h['heure']} h - {h['heure'] + 1} h", h["heure"]), (h["parties"], h["parties"]), (_pct(h["taux"]), h["taux"])]
         for h in heures])))
    return _section("details", "🔎", "Pour aller plus loin", "".join(blocs), "Touche un titre pour l'ouvrir.")


# --------------------------------------------------------------------------- page

CSS = """
:root{--fond:#0b1020;--fond2:#10172b;--surface:#151d33;--surface2:#1b2540;--ligne:rgba(255,255,255,.08);
--texte:#eef2ff;--doux:#93a0bf;--or:#ffc83d;--or2:#ff9f1c;--bleu:#338ced;--bon:#3ddc84;--mauvais:#ff6b6b;
--moyen:#93a0bf;--violet:#c06bff;--rayon:16px}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:var(--texte);
background:radial-gradient(1200px 500px at 50% -200px,#1d2d5c 0%,transparent 70%),var(--fond)}
.doux{color:var(--doux);font-weight:400}.bon{color:var(--bon);font-weight:650}.mauvais{color:var(--mauvais);font-weight:650}
h1,h2,h3,h4{margin:0;letter-spacing:-.01em}
.hero{padding:28px 16px 8px}.hero-in{max-width:880px;margin:auto}
.hero-haut{display:flex;justify-content:space-between;gap:20px;flex-wrap:wrap;align-items:flex-end}
.marque{font-weight:800;font-size:13px;letter-spacing:.14em;text-transform:uppercase;
background:linear-gradient(90deg,var(--or),var(--or2));-webkit-background-clip:text;background-clip:text;color:transparent}
h1{font-size:34px;font-weight:800;margin:2px 0}
.forme{background:linear-gradient(160deg,#22305a,#172140);border:1px solid rgba(255,200,61,.35);border-radius:var(--rayon);
padding:14px 18px;min-width:220px;box-shadow:0 10px 30px rgba(0,0,0,.35)}
.etiquette{font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:var(--or);font-weight:700}
.grand{font-size:44px;font-weight:800;line-height:1.1}.tendance{font-size:14px;margin-top:2px}
.chiffres{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:18px 0 6px}
.chiffre{display:flex;gap:10px;align-items:center;background:var(--surface);border:1px solid var(--ligne);
border-radius:12px;padding:10px 12px}.chiffre b{font-size:19px}.chiffre .doux{font-size:13px}
.emoji{font-size:22px}.maj{font-size:13px;color:var(--doux);margin-top:8px}
nav{position:sticky;top:0;z-index:5;background:rgba(11,16,32,.85);backdrop-filter:blur(10px);border-bottom:1px solid var(--ligne)}
nav div{max-width:880px;margin:auto;padding:10px 16px;display:flex;gap:8px;overflow-x:auto;scrollbar-width:none}
nav a{color:var(--texte);text-decoration:none;font-size:14px;font-weight:600;white-space:nowrap;padding:6px 12px;
border-radius:999px;background:var(--surface);border:1px solid var(--ligne)}nav a:hover{border-color:var(--or)}
main{max-width:880px;margin:auto;padding:6px 16px 40px}
.bandeau{background:rgba(51,140,237,.12);border:1px solid rgba(51,140,237,.35);border-radius:12px;padding:12px 14px;margin:14px 0;font-size:15px}
section{background:linear-gradient(180deg,var(--surface),var(--fond2));border:1px solid var(--ligne);border-radius:20px;
padding:22px 20px;margin:18px 0;box-shadow:0 12px 40px rgba(0,0,0,.25)}
h2{font-size:22px;font-weight:800;display:flex;align-items:center;gap:10px}
.h-icone{width:36px;height:36px;border-radius:10px;display:inline-flex;align-items:center;justify-content:center;
background:linear-gradient(160deg,#2a3a6b,#1b2647);font-size:18px}
h3{font-size:18px;font-weight:750}h4{font-size:15px;font-weight:750;margin:22px 0 8px;color:var(--or)}
.intro{color:var(--doux);margin:6px 0 14px;font-size:14px}p{margin:8px 0}.vide{color:var(--doux);font-style:italic}
.priorite{display:flex;gap:14px;padding:16px;margin:10px 0;background:var(--surface2);border:1px solid var(--ligne);border-radius:14px}
.numero{flex:0 0 38px;height:38px;border-radius:12px;font-weight:800;font-size:18px;color:#1b1300;
background:linear-gradient(160deg,var(--or),var(--or2));display:flex;align-items:center;justify-content:center}
.action{color:var(--texte);background:rgba(255,200,61,.08);border-left:3px solid var(--or);padding:8px 12px;border-radius:0 8px 8px 0}
.deck{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;max-width:420px;margin:12px 0}
.deck.mini{grid-template-columns:repeat(8,34px);gap:3px;max-width:none;margin:6px 0}
.ct{position:relative;aspect-ratio:5/6;border-radius:10px;overflow:hidden;display:flex;align-items:center;justify-content:center;
background:linear-gradient(160deg,#3a4a75,#202b4b);border:2px solid #4b5b88;text-align:center}
.ct img{width:100%;height:100%;object-fit:contain;position:absolute;inset:0}
.ct-nom{font-size:11px;font-weight:700;line-height:1.15;padding:3px;color:#fff}.ct img~.ct-nom{display:none}
.r-rare{border-color:#f39c33}.r-epic{border-color:#b660f0}.r-legendary{border-color:#7fe3ff}
.r-champion{border-color:var(--or)}.ct.evo{border-color:var(--violet);box-shadow:0 0 0 2px rgba(192,107,255,.35),0 0 14px rgba(192,107,255,.45)}
.ct-elixir{position:absolute;top:3px;left:3px;width:20px;height:20px;border-radius:50%;
background:radial-gradient(circle at 30% 30%,#ff7af0,#c12ad6);display:flex;align-items:center;justify-content:center;
font-size:11px;font-weight:800;box-shadow:0 1px 3px rgba(0,0,0,.5)}
.ct-niveau{position:absolute;bottom:0;left:0;right:0;font-size:11px;font-weight:800;background:rgba(0,0,0,.7);padding:1px 0}
.ct.petite{width:34px;border-radius:6px;border-width:1.5px}.ct.petite .ct-nom{font-size:7px;padding:1px}
.ct.petite .ct-niveau{font-size:8px}
.rangee{display:flex;flex-wrap:wrap;gap:4px;margin:4px 0}
.deck-tete,.version-tete{display:flex;justify-content:space-between;gap:12px;align-items:flex-end}
.score-grand{font-size:34px;font-weight:800}
.conseil{background:rgba(61,220,132,.07);border:1px solid rgba(61,220,132,.3);border-radius:14px;padding:12px 14px;margin:14px 0}
.echange{display:flex;align-items:center;gap:6px;margin:8px 0}.fleche{font-size:20px;color:var(--bon);margin:0 4px}
.matchups{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.colonne{background:var(--surface2);border:1px solid var(--ligne);border-radius:12px;padding:10px 12px;border-top:3px solid}
.colonne.bon{border-top-color:var(--bon)}.colonne.moyen{border-top-color:var(--moyen)}.colonne.mauvais{border-top-color:var(--mauvais)}
.colonne h4{margin:0 0 6px;color:var(--texte)}.colonne ul{list-style:none;margin:0;padding:0;font-weight:400;color:var(--texte)}
.colonne li{display:flex;justify-content:space-between;gap:8px;padding:3px 0;font-size:14px}.score{color:var(--doux)}
.version{background:var(--surface2);border:1px solid var(--ligne);border-radius:14px;padding:12px 14px;margin:10px 0}
.diff{display:flex;gap:24px;flex-wrap:wrap;font-size:13px}
.menace{background:var(--surface2);border:1px solid var(--ligne);border-radius:14px;padding:14px;margin:10px 0}
.menace-tete{display:flex;gap:14px;align-items:flex-start}.menace-tete>.ct{width:74px;flex:0 0 74px}
.habitudes{list-style:none;padding:0;margin:0}
.habitudes li{display:flex;gap:12px;padding:12px 14px;margin:8px 0;background:var(--surface2);border-radius:12px;border:1px solid var(--ligne)}
.pastille{flex:0 0 26px;height:26px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:14px;color:#0b1020}
.ok .pastille{background:var(--bon)}.alerte .pastille{background:var(--or)}
.habitudes .action{margin-top:6px;font-size:15px}.ok .action{border-left-color:var(--bon);background:rgba(61,220,132,.06)}
.stats{display:grid;gap:6px}.stat{display:flex;justify-content:space-between;align-items:center;gap:12px;
padding:9px 12px;background:var(--surface2);border-radius:10px;font-size:15px}
.stat-val{display:flex;align-items:center;gap:10px;white-space:nowrap}.stat-val .doux{font-size:13px;min-width:72px;text-align:right}
.jauge{display:inline-block;width:90px;height:8px;border-radius:999px;background:rgba(51,140,237,.22);overflow:hidden}
.jauge span{display:block;height:100%;background:var(--bleu);border-radius:999px}
.graphe-boite{position:relative;background:var(--surface2);border-radius:14px;padding:10px 8px 4px;overflow-x:auto}
.graphe{width:100%;min-width:600px;height:auto;display:block}.grille{stroke:rgba(255,255,255,.08);stroke-width:1}
.axe{fill:var(--doux);font-size:12px}.barre{fill:var(--bleu)}.cible{fill:transparent;cursor:pointer}
.cible:hover+.barre{fill:#5aa5f5}.reference{stroke:var(--doux);stroke-width:1.5;stroke-dasharray:6 4}
.infobulle{position:absolute;pointer-events:none;background:#0b1020;border:1px solid var(--ligne);border-radius:8px;
padding:6px 10px;font-size:13px;white-space:nowrap;box-shadow:0 6px 18px rgba(0,0,0,.5);transform:translate(-50%,-110%)}
.grille-cartes{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:10px}
.fiche{display:flex;gap:12px;align-items:center;background:var(--surface2);border-radius:12px;padding:10px;border:1px solid var(--ligne)}
.fiche>.ct{width:60px;flex:0 0 60px}
.onglets{display:flex;gap:8px;margin:4px 0 8px;flex-wrap:wrap}
.onglet{font:inherit;font-size:14px;font-weight:700;color:var(--texte);background:var(--surface2);border:1px solid var(--ligne);
border-radius:999px;padding:7px 14px;cursor:pointer}.onglet.actif{border-color:var(--or);background:rgba(255,200,61,.12)}
.defile{overflow-x:auto;border-radius:12px;border:1px solid var(--ligne)}
table{border-collapse:collapse;width:100%;font-size:14px}
th{text-align:left;color:var(--doux);font-weight:650;font-size:13px;padding:9px 12px;background:var(--surface2);white-space:nowrap;
position:sticky;top:0}
th[data-tri]{cursor:pointer;user-select:none}th[data-tri]::after{content:" ⇅";opacity:.45}
th[data-sens=asc]::after{content:" ▲";opacity:1;color:var(--or)}th[data-sens=desc]::after{content:" ▼";opacity:1;color:var(--or)}
td{border-top:1px solid var(--ligne);padding:9px 12px;vertical-align:middle;font-variant-numeric:tabular-nums}
.carte-ligne{display:flex;align-items:center;gap:10px}
details{background:var(--surface2);border:1px solid var(--ligne);border-radius:12px;margin:8px 0}
summary{cursor:pointer;padding:13px 16px;font-weight:700;list-style:none}summary::-webkit-details-marker{display:none}
summary::before{content:"▸";color:var(--or);margin-right:10px;display:inline-block;transition:transform .15s}
details[open] summary::before{transform:rotate(90deg)}.plie{padding:0 14px 14px}
footer{color:var(--doux);font-size:13px;text-align:center;padding:10px 16px 34px}
@media (max-width:640px){h1{font-size:28px}.forme{width:100%}.matchups{grid-template-columns:1fr}
section{padding:18px 14px;border-radius:16px}.deck.mini{grid-template-columns:repeat(8,30px)}.ct.petite{width:30px}
.jauge{width:56px}.stat{font-size:14px}}
"""

JS = """
document.querySelectorAll('table.tri').forEach(function(t){
  t.querySelectorAll('th[data-tri]').forEach(function(th){
    th.addEventListener('click',function(){
      var asc=th.dataset.sens==='desc';
      t.querySelectorAll('th').forEach(function(x){delete x.dataset.sens});
      th.dataset.sens=asc?'asc':'desc';
      var i=Array.prototype.indexOf.call(th.parentNode.children,th),corps=t.tBodies[0];
      Array.prototype.slice.call(corps.rows).sort(function(a,b){
        var x=a.cells[i].dataset.v,y=b.cells[i].dataset.v,nx=parseFloat(x),ny=parseFloat(y);
        var c=(isNaN(nx)||isNaN(ny))?String(x).localeCompare(String(y),'fr'):nx-ny;
        return asc?c:-c;
      }).forEach(function(r){corps.appendChild(r)});
    });
  });
});
document.querySelectorAll('.onglet').forEach(function(b){
  b.addEventListener('click',function(){
    document.querySelectorAll('.onglet').forEach(function(x){x.classList.remove('actif')});
    document.querySelectorAll('.panneau').forEach(function(p){p.hidden=true});
    b.classList.add('actif');document.getElementById(b.dataset.onglet).hidden=false;
  });
});
document.querySelectorAll('.graphe-boite').forEach(function(boite){
  var bulle=boite.querySelector('.infobulle');
  function montrer(e,cible){var r=boite.getBoundingClientRect(),c=cible.getBoundingClientRect();
    bulle.textContent=cible.dataset.info;bulle.hidden=false;
    bulle.style.left=(c.left+c.width/2-r.left+boite.scrollLeft)+'px';bulle.style.top=(c.top-r.top+20)+'px';}
  boite.querySelectorAll('.cible').forEach(function(cible){
    cible.addEventListener('mouseenter',function(e){montrer(e,cible)});
    cible.addEventListener('click',function(e){montrer(e,cible)});
    cible.addEventListener('mouseleave',function(){bulle.hidden=true});
  });
});
"""


def generer(instantane, combats_bruts, tag_joueur, meta_bruts=(), maintenant=None):
    maintenant = maintenant or datetime.now(timezone.utc)
    meta_bruts = list(meta_bruts)
    joueur = instantane.get("joueur")
    combats = analyse.lire_combats(combats_bruts, tag_joueur)
    profil = analyse.resume_profil(joueur)
    syn = conseils.synthese(combats, combats_bruts, meta_bruts, joueur, tag_joueur)
    cartes = Cartes(infos_cartes(instantane, combats_bruts, meta_bruts))
    date_collecte = analyse.date_api(instantane.get("date")) if instantane.get("date") else None

    bandeau = ""
    if syn["peu_de_donnees"]:
        bandeau = (f'<div class="bandeau">Encore peu de parties analysées ({syn["obs_moi"]}). Les conseils deviennent '
                   "plus précis au fil de tes parties : le site se met à jour tout seul toutes les 4 heures, "
                   "tu n'as rien à faire.</div>")
    erreurs = instantane.get("erreurs") or {}
    if erreurs:
        bandeau += ('<div class="bandeau">Certaines données n\'ont pas pu être récupérées au dernier passage : '
                    + "; ".join(escape(k) for k in erreurs) + ".</div>")
    sections = [
        _section_priorites(syn),
        _section_deck(syn, cartes),
        _section_pertes(syn, cartes),
        _section_jeu(syn),
        _section_cartes(joueur, combats, syn, cartes),
        _section_meta(syn, cartes),
        _section_details(combats, syn, cartes),
    ]
    nom = escape((profil or {}).get("nom") or tag_joueur)
    liens = [("priorites", "🎯 Priorités"), ("deck", "🃏 Ton deck"), ("pertes", "⚠️ Tes pertes"),
             ("jeu", "🧠 Ton jeu"), ("cartes", "⬆️ Cartes"), ("meta", "🌍 Méta"), ("details", "🔎 Détails")]
    nav = "".join(f'<a href="#{i}">{t}</a>' for i, t in liens)
    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#0b1020">
<title>CrStats : {nom}</title><style>{CSS}</style></head>
<body>{_entete(profil, syn, combats, maintenant, date_collecte, tag_joueur)}
<nav><div>{nav}</div></nav>
<main>{bandeau}{''.join(sections)}</main>
<footer>Données : API officielle Clash Royale. Ce site n'est ni produit ni approuvé par Supercell.</footer>
<script>{JS}</script>
</body></html>
"""
