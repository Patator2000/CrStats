"""Noms de cartes en français et conseils généraux pour jouer contre chaque condition de victoire.

L'API donne les noms en anglais. Les cartes absentes de NOMS_FR restent en anglais :
ajoute ou corrige une ligne si un nom ne te parle pas.
"""

NOMS_FR = {
    "Archers": "Archers", "Arrows": "Flèches", "Baby Dragon": "Bébé dragon", "Balloon": "Ballon",
    "Bandit": "Bandit", "Barbarians": "Barbares", "Bats": "Chauves-souris", "Battle Ram": "Bélier de combat",
    "Bomb Tower": "Tour à bombes", "Bomber": "Bombardier", "Bowler": "Bouliste", "Cannon": "Canon",
    "Clone": "Clone", "Dark Prince": "Prince ténébreux", "Dart Goblin": "Gobelin à sarbacane",
    "Earthquake": "Séisme", "Electro Wizard": "Électro-sorcier", "Elite Barbarians": "Barbares d'élite",
    "Executioner": "Bourreau", "Fireball": "Boule de feu", "Freeze": "Gel", "Giant": "Géant",
    "Giant Skeleton": "Squelette géant", "Goblin Barrel": "Fût à gobelins", "Goblin Cage": "Cage gobeline",
    "Goblin Gang": "Gang de gobelins", "Goblin Hut": "Cabane de gobelins", "Goblins": "Gobelins",
    "Golem": "Golem", "Graveyard": "Cimetière", "Guards": "Gardes", "Hog Rider": "Chevaucheur de cochon",
    "Hunter": "Chasseur", "Ice Golem": "Golem de glace", "Ice Spirit": "Esprit de glace",
    "Ice Wizard": "Sorcier de glace", "Inferno Dragon": "Dragon de l'enfer", "Inferno Tower": "Tour de l'enfer",
    "Knight": "Chevalier", "Lava Hound": "Molosse de lave", "Lightning": "Foudre", "Lumberjack": "Bûcheron",
    "Magic Archer": "Archer magique", "Mega Knight": "Méga chevalier", "Miner": "Mineur",
    "Mini P.E.K.K.A": "Mini P.E.K.K.A", "Mirror": "Miroir", "Mortar": "Mortier", "Musketeer": "Mousquetaire",
    "Night Witch": "Sorcière de la nuit", "P.E.K.K.A": "P.E.K.K.A", "Poison": "Poison", "Prince": "Prince",
    "Princess": "Princesse", "Rage": "Rage", "Rocket": "Roquette", "Royal Ghost": "Fantôme royal",
    "Royal Giant": "Géant royal", "Royal Hogs": "Cochons royaux", "Royal Recruits": "Recrues royales",
    "Skeleton Army": "Armée de squelettes", "Skeletons": "Squelettes", "Sparky": "Sparky", "Tesla": "Tesla",
    "The Log": "La bûche", "Three Musketeers": "Trois mousquetaires", "Tombstone": "Pierre tombale",
    "Tornado": "Tornade", "Valkyrie": "Valkyrie", "Wall Breakers": "Briseurs de murs", "Witch": "Sorcière",
    "Wizard": "Sorcier", "X-Bow": "X-Arc", "Electro Giant": "Électro-géant", "Goblin Giant": "Géant gobelin",
    "Elixir Golem": "Golem d'élixir", "Ram Rider": "Chevaucheuse de bélier", "Goblin Drill": "Foreuse gobeline",
    "Skeleton Barrel": "Fût à squelettes", "Electro Dragon": "Électro-dragon", "Fire Spirit": "Esprit de feu",
    "Electro Spirit": "Électro-esprit", "Heal Spirit": "Esprit guérisseur", "Mega Minion": "Méga gargouille",
    "Minions": "Gargouilles", "Minion Horde": "Horde de gargouilles", "Spear Goblins": "Gobelins à lances",
    "Mother Witch": "Mère sorcière", "Skeleton Dragons": "Dragons squelettes", "Firecracker": "Artificière",
    "Royal Delivery": "Livraison royale", "Archer Queen": "Reine des archers", "Golden Knight": "Chevalier d'or",
    "Skeleton King": "Roi squelette", "Monk": "Moine", "Little Prince": "Petit prince", "Phoenix": "Phénix",
}


def fr(nom):
    return NOMS_FR.get(nom, nom)


# Conseils généraux (valables quel que soit ton deck) pour jouer contre une condition de victoire.
JOUER_CONTRE = {
    "Mega Knight": "C'est 7 élixirs : quand il le pose, contre-attaque sur l'autre voie. En défense, ne lui "
                   "offre pas plusieurs petites troupes groupées à écraser d'un saut ; vise-le avec une carte "
                   "qui tape fort une seule cible.",
    "Golem": "C'est 8 élixirs : dès qu'il le pose au fond, attaque fort l'autre voie. En défense, tue d'abord "
             "les troupes de soutien derrière lui, puis le Golem.",
    "Lava Hound": "Garde tes cartes qui touchent les airs pour l'arrivée du Molosse ; prévois de quoi tuer "
                  "les chiots de lave qui sortent quand il meurt.",
    "Hog Rider": "Bâtiment au centre ou troupe qui tape fort posée juste devant ta tour au moment où il "
                 "saute la rivière. Ne le laisse jamais taper la tour sans réponse.",
    "Balloon": "Ne le laisse jamais atteindre ta tour : garde une troupe anti-aérienne ou un bâtiment prêt "
               "dès qu'il a l'élixir pour le poser.",
    "Goblin Barrel": "Garde ton petit sort (Bûche, Flèches…) pour le Fût, ne le gaspille pas ailleurs. "
                     "Quand il a l'élixir, anticipe : le Fût arrive presque toujours sur ta tour.",
    "X-Bow": "Ne laisse pas l'X-Arc se verrouiller sur ta tour : pose un tank devant ou attaque-le "
             "directement, et contre-attaque l'autre voie quand il le pose.",
    "Mortar": "Pose une troupe directement sur le Mortier ou un tank devant ; il ne touche pas ce qui est "
              "collé à lui.",
    "Graveyard": "Pose une troupe qui fait des dégâts de zone au milieu des squelettes, et garde un sort "
                 "pour ce qui protège le Cimetière.",
    "Miner": "Il vise souvent ta tour : une petite troupe posée à côté le tue vite. Ce n'est que 3 élixirs, "
             "ne surréagis pas.",
    "P.E.K.K.A": "Distrais-la avec des petites troupes pas chères et ne lui envoie pas tes grosses troupes "
                 "en face ; attaque l'autre voie quand elle est en défense.",
    "Giant": "Laisse-le avancer et défends près de ta tour avec une troupe qui tape fort ; tue d'abord les "
             "troupes de soutien derrière lui.",
    "Royal Giant": "Il tire de loin : défends tôt, avant qu'il ne se poste au pont, avec une troupe qui tape "
                   "fort ou un bâtiment au centre.",
    "Goblin Giant": "Tue vite les gobelins à lances sur son dos, puis concentre-toi sur le géant avec une "
                    "troupe qui tape fort.",
    "Electro Giant": "Ne l'attaque pas avec plein de petites troupes : il les électrocute. Utilise des "
                     "troupes à distance qui tapent fort ou un bâtiment, et gère son soutien.",
    "Elixir Golem": "Chaque morceau tué lui rend de l'élixir : défends-le proprement près de ta tour, puis "
                    "contre-attaque tout de suite avec ton avance.",
    "Royal Hogs": "Une troupe de zone ou un bâtiment au centre les arrête ; un petit sort de zone en tue "
                  "plusieurs d'un coup.",
    "Goblin Drill": "Pose une troupe directement sur la foreuse quand elle sort : elle vise la tour la plus "
                    "proche.",
    "Battle Ram": "Arrête le bélier avant le pont avec une petite troupe ou un bâtiment, puis gère les "
                  "barbares qui sortent.",
    "Ram Rider": "Arrête le bélier vite : la chevaucheuse ralentit tes troupes avec ses lassos.",
    "Wall Breakers": "Une petite troupe ou la Bûche les arrête : garde toujours une réponse pas chère.",
    "Three Musketeers": "Elles coûtent 9 élixirs : punis la mise sur l'autre voie. Un sort de zone quand "
                        "elles sont groupées fait très mal.",
    "Sparky": "L'électrocution ou l'Électro-sorcier recharge son tir : garde-en un pour elle.",
    "Skeleton Barrel": "Une petite troupe anti-aérienne ou la Bûche sur les squelettes qui tombent suffit.",
    "Royal Recruits": "Une troupe de zone sur une moitié, puis contre-attaque l'autre voie : c'est 7 élixirs.",
    "Giant Skeleton": "Éloigne-le de ta tour avant qu'il ne meure : sa bombe fait d'énormes dégâts.",
}
