"""Collecte de la méta : combats récents des joueurs de mon niveau.

Les adversaires de mon archive jouent au même niveau que moi : leurs 25
derniers combats donnent une image fidèle de ce qui gagne là où je joue.
On y ajoute, si l'API le permet, les meilleurs joueurs du classé.
"""

import time

from . import archive
from .api import ErreurAPI
from .conseils import TYPES_META


def tags_adversaires(bruts, moi, maximum):
    tags = []
    for b in sorted(bruts, key=lambda b: b.get("battleTime", ""), reverse=True):
        if b.get("type") not in TYPES_META:
            continue
        for p in b.get("opponent") or []:
            tag = p.get("tag")
            if tag and tag != moi and tag not in tags:
                tags.append(tag)
    return tags[:maximum]


def _utile(b, moi):
    if b.get("type") not in TYPES_META:
        return False
    if len(b.get("team") or []) != 1 or len(b.get("opponent") or []) != 1:
        return False
    return not any(p.get("tag") == moi for cote in ("team", "opponent") for p in b.get(cote) or [])


def meilleurs_joueurs(client, nombre, afficher=print):
    """Tags des meilleurs joueurs du classé. Essaie plusieurs adresses de l'API et dit ce qui marche."""
    try:
        items = client.classement_voie_des_legendes(nombre).get("items") or []
        afficher(f"  Classement de la saison en cours : {len(items)} joueur(s).")
        if items:
            return [p["tag"] for p in items if p.get("tag")]
    except ErreurAPI as e:
        afficher(f"  Classement de la saison en cours indisponible : {e}")
    try:
        saisons = client.saisons().get("items") or []
    except ErreurAPI as e:
        afficher(f"  Liste des saisons indisponible : {e}")
        return []
    for saison in reversed(saisons[-3:]):
        for champ in ("uniqueId", "id", "code"):
            ident = saison.get(champ)
            if ident is None:
                continue
            try:
                items = client.classement_saison(ident, nombre).get("items") or []
            except ErreurAPI as e:
                afficher(f"  Saison {ident} ({champ}) : {e}")
                continue
            afficher(f"  Saison {ident} ({champ}) : {len(items)} joueur(s).")
            if items:
                return [p["tag"] for p in items if p.get("tag")]
    return []


def collecter(client, bruts_moi, moi, fichier, nb_adversaires=50, nb_top=0, pause=0.05, afficher=print):
    sources = {t: "niveau" for t in tags_adversaires(bruts_moi, moi, nb_adversaires)}
    if nb_top:
        for t in meilleurs_joueurs(client, nb_top, afficher):
            sources.setdefault(t, "top")
    if not sources:
        afficher("Aucun adversaire dans l'archive : lance d'abord la collecte.")
        return 0
    nb_top_trouves = sum(1 for s in sources.values() if s == "top")
    afficher(f"Récupération des combats de {len(sources)} joueurs ({nb_top_trouves} du top classement)...")
    combats, echecs = [], 0
    for i, (tag, source) in enumerate(sources.items(), 1):
        try:
            for b in client.journal_combats(tag):
                if _utile(b, moi):
                    b["_source"] = source
                    combats.append(b)
        except ErreurAPI as e:
            if e.statut in (0, 403, 429, 503):
                afficher(f"  Arrêt : {e}")
                break
            echecs += 1
        if i % 10 == 0:
            afficher(f"  {i}/{len(sources)} joueurs")
        time.sleep(pause)
    ajoutes = archive.ajouter(fichier, combats)
    total = len(archive.charger(fichier))
    afficher(f"Méta : {ajoutes} nouveau(x) combat(s), {total} au total"
             + (f" ({echecs} joueur(s) introuvable(s))" if echecs else "") + ".")
    return ajoutes
