"""Configuration : chemins, tags par défaut et lecture du fichier .env.

La clé API n'est jamais affichée ni écrite dans un journal : elle est lue ici
et transmise uniquement à l'en-tête HTTP de la requête.
"""

import os
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
FICHIER_ENV = RACINE / ".env"
DOSSIER_DONNEES = RACINE / "donnees"
FICHIER_COMBATS = DOSSIER_DONNEES / "combats.jsonl"
FICHIER_META = DOSSIER_DONNEES / "meta.jsonl"
FICHIER_META_DATE = DOSSIER_DONNEES / "meta_date.txt"
FICHIER_INSTANTANE = DOSSIER_DONNEES / "instantane.json"
FICHIER_RAPPORT = RACINE / "rapport.html"

URL_API_OFFICIELLE = "https://api.clashroyale.com/v1"
# Pour un serveur sans IP fixe (GitHub Actions) : https://proxy.royaleapi.dev/v1,
# avec une clé créée pour l'IP 45.79.218.79 (voir https://docs.royaleapi.com/proxy.html).
JOUEUR_PAR_DEFAUT = "#YL9PU2LV0"
CLAN_PAR_DEFAUT = "#2YJCG2G9"


def lire_env(chemin=FICHIER_ENV):
    """Lit un fichier .env simple (lignes CLE=valeur) et renvoie un dict."""
    valeurs = {}
    try:
        texte = Path(chemin).read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return valeurs
    for ligne in texte.splitlines():
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#") or "=" not in ligne:
            continue
        cle, _, val = ligne.partition("=")
        cle = cle.strip()
        if cle.startswith("export "):
            cle = cle[len("export "):].strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            val = val[1:-1]
        valeurs[cle] = val
    return valeurs


def valeur(nom, defaut=None, chemin_env=FICHIER_ENV):
    """Variable d'environnement, sinon valeur du .env, sinon défaut."""
    if os.environ.get(nom):
        return os.environ[nom]
    return lire_env(chemin_env).get(nom) or defaut


def normaliser_tag(tag):
    """'yl9pu2lvo' -> '#YL9PU2LV0' (les tags n'utilisent jamais la lettre O)."""
    tag = (tag or "").strip().upper().replace("O", "0")
    return tag if tag.startswith("#") else "#" + tag


def tag_joueur():
    return normaliser_tag(valeur("CR_PLAYER_TAG", JOUEUR_PAR_DEFAUT))


def tag_clan():
    return normaliser_tag(valeur("CR_CLAN_TAG", CLAN_PAR_DEFAUT))


def url_api():
    return valeur("CR_API_URL", URL_API_OFFICIELLE).rstrip("/")
