"""Archive locale des combats (un combat JSON par ligne, sans doublons).

L'API ne renvoie que les 25 derniers combats : en lançant la collecte
régulièrement, l'archive construit un historique complet.
"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

CHAMPS_COMBAT = ("type", "battleTime", "boatBattleWon", "isLadderTournament", "_source")
CHAMPS_JOUEUR = ("tag", "name", "crowns", "elixirLeaked", "startingTrophies", "trophyChange")
CHAMPS_CARTE = ("name", "level", "maxLevel", "rarity", "elixirCost", "evolutionLevel")


def identifiant(combat):
    """Clé unique d'un combat : date + type + tags de tous les participants."""
    tags = sorted(p.get("tag", "") for cote in ("team", "opponent")
                  for p in combat.get(cote) or [])
    return "|".join([combat.get("battleTime", ""), combat.get("type", ""), ",".join(tags)])


def _cartes(cartes):
    return [{k: c[k] for k in CHAMPS_CARTE if k in c} for c in cartes or []]


def alleger(combat):
    """Garde seulement ce que les analyses utilisent (environ 5 fois plus léger)."""
    leger = {k: combat[k] for k in CHAMPS_COMBAT if k in combat}
    if combat.get("gameMode"):
        leger["gameMode"] = {"name": combat["gameMode"].get("name")}
    for cote in ("team", "opponent"):
        joueurs = []
        for p in combat.get(cote) or []:
            j = {k: p[k] for k in CHAMPS_JOUEUR if k in p}
            j["cards"] = _cartes(p.get("cards"))
            if p.get("rounds"):
                j["rounds"] = [{"crowns": r.get("crowns", 0), "elixirLeaked": r.get("elixirLeaked"),
                                "cards": _cartes(r.get("cards"))} for r in p["rounds"]]
            joueurs.append(j)
        leger[cote] = joueurs
    return leger


def elaguer(chemin, jours):
    """Retire de l'archive les combats de plus de `jours` jours. Renvoie le nombre retiré."""
    chemin = Path(chemin)
    combats = charger(chemin)
    limite = (datetime.now(timezone.utc) - timedelta(days=jours)).strftime("%Y%m%dT%H%M%S")
    gardes = [c for c in combats if c.get("battleTime", "") >= limite]
    if len(gardes) != len(combats):
        with chemin.open("w", encoding="utf-8") as f:
            for c in gardes:
                f.write(json.dumps(c, ensure_ascii=False) + "\n")
    return len(combats) - len(gardes)


def charger(chemin):
    chemin = Path(chemin)
    if not chemin.exists():
        return []
    combats = []
    with chemin.open(encoding="utf-8") as f:
        for ligne in f:
            ligne = ligne.strip()
            if not ligne:
                continue
            try:
                combats.append(json.loads(ligne))
            except json.JSONDecodeError:
                continue  # ligne abîmée : on l'ignore plutôt que tout bloquer
    return combats


def ajouter(chemin, nouveaux):
    """Ajoute les combats absents de l'archive. Renvoie le nombre ajouté."""
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    connus = {identifiant(c) for c in charger(chemin)}
    a_ecrire = []
    for combat in sorted(nouveaux, key=lambda c: c.get("battleTime", "")):
        combat = alleger(combat)
        cle = identifiant(combat)
        if cle not in connus:
            connus.add(cle)
            a_ecrire.append(combat)
    if a_ecrire:
        with chemin.open("a", encoding="utf-8") as f:
            for combat in a_ecrire:
                f.write(json.dumps(combat, ensure_ascii=False) + "\n")
    return len(a_ecrire)
