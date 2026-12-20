"""Archive locale des combats (un combat JSON par ligne, sans doublons).

L'API ne renvoie que les 25 derniers combats : en lançant la collecte
régulièrement, l'archive construit un historique complet.
"""

import json
from pathlib import Path


def identifiant(combat):
    """Clé unique d'un combat : date + type + tags de tous les participants."""
    tags = sorted(p.get("tag", "") for cote in ("team", "opponent")
                  for p in combat.get(cote) or [])
    return "|".join([combat.get("battleTime", ""), combat.get("type", ""), ",".join(tags)])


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
        cle = identifiant(combat)
        if cle not in connus:
            connus.add(cle)
            a_ecrire.append(combat)
    if a_ecrire:
        with chemin.open("a", encoding="utf-8") as f:
            for combat in a_ecrire:
                f.write(json.dumps(combat, ensure_ascii=False) + "\n")
    return len(a_ecrire)
