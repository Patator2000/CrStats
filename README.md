# CrStats

Outil Python d'analyse Clash Royale pour le joueur `#YL9PU2LV0` et le clan Carp Hunters (`#2YJCG2G9`).

Il interroge l'API officielle, archive chaque combat dans un fichier local (sans doublons, pour garder plus que les 25 derniers combats) et produit un rapport HTML en français :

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
python -m crstats collecte    # récupère les données et archive les nouveaux combats
python -m crstats rapport     # écrit rapport.html à partir des données collectées
python -m crstats tout --ouvrir   # collecte + rapport, puis l'ouvre dans le navigateur
```

Sous Windows, remplace `python` par `py` si besoin.

L'API ne donne que les 25 derniers combats : lance la collecte régulièrement (par exemple une fois par jour) pour que l'archive `donnees/combats.jsonl` se complète. Les données et le rapport restent sur l'ordinateur (ils sont ignorés par Git).

## Bon à savoir

- Les noms de cartes sont ceux de l'API (en anglais). Les niveaux sont convertis dans l'échelle du jeu (1 à 16).
- Une carte en orange dans le rapport est jouée évoluée ; un même deck avec ou sans évolution compte comme deux decks.
- Pour un duel de guerre, l'élixir gaspillé donné par l'API est le total de toutes les manches.

## Tests

```
python -m unittest
```

Les tests utilisent des données fictives (`tests/exemple.py`) et un faux serveur local : ils n'appellent pas la vraie API.
