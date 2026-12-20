"""Point d'entrée : python -m crstats [test | collecte | rapport | tout]."""

import argparse
import json
import sys
import webbrowser
from datetime import datetime, timedelta, timezone

from . import archive, config, meta, rapport
from .api import ClientCR, ErreurAPI


def _client():
    return ClientCR(config.valeur("CR_API_KEY"), url=config.url_api())


def commande_test(_args):
    tag = config.tag_joueur()
    print(f"Test d'appel à l'API pour le joueur {tag}...")
    joueur = _client().joueur(tag)
    print(f"OK : la clé fonctionne. {joueur.get('name')} a {joueur.get('trophies')} trophées.")
    return 0


def catalogue(reponse):
    """Nom -> image, image évoluée, élixir et rareté de chaque carte du jeu."""
    sortie = {}
    for c in (reponse or {}).get("items", []) + (reponse or {}).get("supportItems", []):
        icones = c.get("iconUrls") or {}
        sortie[c.get("name")] = {"image": icones.get("medium"), "image_evo": icones.get("evolutionMedium"),
                                 "elixir": c.get("elixirCost"), "rarete": c.get("rarity")}
    return sortie


def commande_collecte(_args):
    client = _client()
    tag_j, tag_c = config.tag_joueur(), config.tag_clan()
    instantane = {"date": datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.000Z"),
                  "tag_joueur": tag_j, "tag_clan": tag_c, "erreurs": {}}
    etapes = [
        ("joueur", "profil et cartes", lambda: client.joueur(tag_j)),
        ("journal", "journal de combats", lambda: client.journal_combats(tag_j)),
        ("clan", "clan et membres", lambda: client.clan(tag_c)),
        ("course", "course fluviale en cours", lambda: client.course_en_cours(tag_c)),
        ("historique_courses", "historique des courses", lambda: client.historique_courses(tag_c)),
        ("cartes", "catalogue des cartes (images)", lambda: catalogue(client.cartes())),
    ]
    for cle, libelle, appel in etapes:
        try:
            instantane[cle] = appel()
            print(f"  ✓ {libelle}")
        except ErreurAPI as e:
            if e.statut in (0, 403) and cle == "joueur":
                raise  # clé ou réseau en cause : inutile de continuer
            instantane["erreurs"][libelle] = str(e)
            print(f"  ✗ {libelle} : {e}")

    journal = instantane.pop("journal", None) or []
    ajoutes = archive.ajouter(config.FICHIER_COMBATS, journal)
    total = len(archive.charger(config.FICHIER_COMBATS))
    print(f"Archive : {ajoutes} nouveau(x) combat(s), {total} au total.")

    config.DOSSIER_DONNEES.mkdir(parents=True, exist_ok=True)
    config.FICHIER_INSTANTANE.write_text(json.dumps(instantane, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    return 0


def commande_meta(args):
    intervalle = getattr(args, "intervalle", 0)
    if intervalle and config.FICHIER_META_DATE.exists():
        try:
            derniere = datetime.fromisoformat(config.FICHIER_META_DATE.read_text(encoding="utf-8").strip())
            if datetime.now(timezone.utc) - derniere < timedelta(hours=intervalle):
                print(f"Méta déjà collectée il y a moins de {intervalle} h : on passe.")
                return 0
        except ValueError:
            pass
    print("Collecte de la méta (joueurs de ton niveau)...")
    meta.collecter(_client(), archive.charger(config.FICHIER_COMBATS), config.tag_joueur(),
                   config.FICHIER_META, nb_adversaires=getattr(args, "joueurs", 50),
                   nb_top=getattr(args, "top", 25))
    retires = archive.elaguer(config.FICHIER_META, 35)
    if retires:
        print(f"Méta : {retires} combat(s) de plus de 35 jours retirés.")
    config.FICHIER_META_DATE.write_text(datetime.now(timezone.utc).isoformat(), encoding="utf-8")
    return 0


def commande_rapport(args):
    if not config.FICHIER_INSTANTANE.exists():
        print("Aucune donnée : lance d'abord « python -m crstats collecte ».")
        return 1
    instantane = json.loads(config.FICHIER_INSTANTANE.read_text(encoding="utf-8"))
    tag = instantane.get("tag_joueur") or config.tag_joueur()
    html = rapport.generer(instantane, archive.charger(config.FICHIER_COMBATS), tag,
                           archive.charger(config.FICHIER_META))
    config.FICHIER_RAPPORT.write_text(html, encoding="utf-8")
    print(f"Rapport écrit : {config.FICHIER_RAPPORT}")
    if getattr(args, "ouvrir", False):
        webbrowser.open(config.FICHIER_RAPPORT.as_uri())
    return 0


def commande_tout(args):
    return commande_collecte(args) or commande_meta(args) or commande_rapport(args)


def main(argv=None):
    for flux in (sys.stdout, sys.stderr):  # accents et ✓ dans la console Windows
        try:
            flux.reconfigure(encoding="utf-8")
        except Exception:
            pass
    parser = argparse.ArgumentParser(prog="python -m crstats",
                                     description="Statistiques Clash Royale : collecte et rapport HTML.")
    sous = parser.add_subparsers(dest="commande")
    sous.add_parser("test", help="vérifie que la clé API fonctionne")
    sous.add_parser("collecte", help="récupère les données et archive les nouveaux combats")
    p_meta = sous.add_parser("meta", help="récupère les combats des joueurs de ton niveau (méta)")
    p_rapport = sous.add_parser("rapport", help="génère rapport.html à partir des données déjà collectées")
    p_tout = sous.add_parser("tout", help="collecte, méta puis rapport (commande par défaut)")
    for p in (p_rapport, p_tout):
        p.add_argument("--ouvrir", action="store_true", help="ouvre le rapport dans le navigateur")
    for p in (p_meta, p_tout):
        p.add_argument("--joueurs", type=int, default=50, help="nombre d'adversaires à suivre (défaut 50)")
        p.add_argument("--top", type=int, default=25, help="meilleurs joueurs du classé à ajouter (défaut 25)")
        p.add_argument("--intervalle", type=int, default=0,
                       help="ne recollecte la méta que si la dernière date de plus de N heures")
    args = parser.parse_args(argv)
    commandes = {"test": commande_test, "collecte": commande_collecte, "meta": commande_meta,
                 "rapport": commande_rapport, "tout": commande_tout}
    try:
        return commandes.get(args.commande or "tout")(args)
    except ErreurAPI as e:
        print(f"Erreur : {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
