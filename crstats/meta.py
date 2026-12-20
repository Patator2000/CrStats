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


def collecter(client, bruts_moi, moi, fichier, nb_adversaires=50, nb_top=0, pause=0.05, afficher=print):
    tags = tags_adversaires(bruts_moi, moi, nb_adversaires)
    if nb_top:
        try:
            top = client.classement_voie_des_legendes(nb_top).get("items") or []
            tags += [p["tag"] for p in top if p.get("tag") and p["tag"] not in tags]
        except ErreurAPI as e:
            afficher(f"  (classement des meilleurs joueurs indisponible : {e})")
    if not tags:
        afficher("Aucun adversaire dans l'archive : lance d'abord la collecte.")
        return 0
    afficher(f"Récupération des combats de {len(tags)} joueurs...")
    combats, echecs = [], 0
    for i, tag in enumerate(tags, 1):
        try:
            combats += [b for b in client.journal_combats(tag) if _utile(b, moi)]
        except ErreurAPI as e:
            if e.statut in (0, 403, 429, 503):
                afficher(f"  Arrêt : {e}")
                break
            echecs += 1
        if i % 10 == 0:
            afficher(f"  {i}/{len(tags)} joueurs")
        time.sleep(pause)
    ajoutes = archive.ajouter(fichier, combats)
    total = len(archive.charger(fichier))
    afficher(f"Méta : {ajoutes} nouveau(x) combat(s), {total} au total"
             + (f" ({echecs} joueur(s) introuvable(s))" if echecs else "") + ".")
    return ajoutes
