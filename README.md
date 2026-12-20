# CrStats

Outil Python d'analyse Clash Royale pour le joueur `#YL9PU2LV0` et le clan Carp Hunters (`#2YJCG2G9`).

Il interroge l'API officielle, archive chaque combat dans un fichier local (sans doublons, pour garder plus que les 25 derniers combats), observe la méta chez les joueurs de ton niveau et produit un rapport HTML en français :

- **conseils prioritaires** : quoi changer dans ton deck, ta plus grosse menace, tes habitudes qui coûtent des victoires ;
- **améliorer mes decks** : pour chaque deck principal, les variantes de la méta à 1 ou 2 cartes près qui gagnent plus, ce qui te bat, et les cartes de ta collection qui marchent le mieux contre ces menaces ;
- **ce contre quoi je perds** : cartes et archétypes adverses contre lesquels tu gagnes moins que ta moyenne ;
- **méta à ton niveau** : archétypes, cartes les plus jouées et les plus gagnantes, meilleurs decks ;
- **ma façon de jouer** : taux de victoire après des défaites, selon la longueur de session, l'heure et le niveau des cartes ;
- profil, collection et évolutions ;
- taux de victoire par type de partie et par deck (une manche de duel = une partie avec le deck joué) ;
- decks et cartes adverses les plus fréquents et les plus problématiques ;
- élixir gaspillé moyen et pires combats ;
- cartes à monter en priorité dans les decks réellement joués ;
- activité et participation à la guerre de chaque membre du clan, plus une vérification des decks de guerre de ton compte.

Python 3.9 ou plus récent suffit : aucune bibliothèque à installer.

## Installation

1. Crée une clé sur https://developer.clashroyale.com en déclarant l'adresse IP publique de l'ordinateur qui lancera l'outil (la clé refuse toute autre IP).
2. À la racine du projet, copie `.env.example` en `.env` et colle la clé après `CR_API_KEY=`.

Le fichier `.env` est ignoré par Git : la clé ne doit jamais être versionnée, affichée ou collée dans une conversation. L'outil ne l'affiche jamais, même en cas d'erreur.

## Utilisation

```
python -m crstats test        # vérifie que la clé fonctionne (à faire en premier)
python -m crstats collecte    # récupère tes données et archive tes nouveaux combats
python -m crstats meta        # récupère les combats récents des joueurs de ton niveau (environ 1 minute)
python -m crstats rapport     # écrit rapport.html à partir des données collectées
python -m crstats tout --ouvrir   # collecte + méta + rapport, puis l'ouvre dans le navigateur
```

Sous Windows, remplace `python` par `py` si besoin.

L'API ne donne que les 25 derniers combats : lance la collecte régulièrement (par exemple une fois par jour) pour que l'archive `donnees/combats.jsonl` se complète. Les données et le rapport restent sur l'ordinateur (ils sont ignorés par Git).

## D'où vient la méta

L'outil reprend les adversaires de ton archive (ils jouent à ton niveau) et, si l'API le permet, les 25 meilleurs joueurs du classé, puis récupère leurs 25 derniers combats en 1c1 (échelle, classé, guerre). Tes propres combats en sont exclus. Seuls les 28 derniers jours comptent, car la méta change à chaque équilibrage. Options : `--joueurs 80` pour suivre plus d'adversaires, `--top 0` pour ignorer le classement.

Les pourcentages des analyses d'amélioration sont « prudents » : un petit échantillon est ramené vers la moyenne, pour que 2 défaites sur 2 ne fassent pas d'une carte une menace. Les cartes presque toujours vues ensemble (le même deck adverse) sont regroupées sous leur condition de victoire.

## Bon à savoir

- Les noms de cartes sont ceux de l'API (en anglais). Les niveaux sont convertis dans l'échelle du jeu (1 à 16).
- Une carte en orange dans le rapport est jouée évoluée ; un même deck avec ou sans évolution compte comme deux decks.
- Pour un duel de guerre, l'élixir gaspillé donné par l'API est le total de toutes les manches.

## Tests

```
python -m unittest
```

Les tests utilisent des données fictives (`tests/exemple.py`) et un faux serveur local : ils n'appellent pas la vraie API.
