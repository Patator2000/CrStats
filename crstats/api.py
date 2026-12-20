"""Client minimal de l'API officielle Clash Royale (bibliothèque standard seulement)."""

import json
import urllib.error
import urllib.parse
import urllib.request

from .config import normaliser_tag

URL_API = "https://api.clashroyale.com/v1"


class ErreurAPI(Exception):
    """Erreur d'appel à l'API, avec une explication en français."""

    def __init__(self, statut, raison="", message=""):
        self.statut = statut
        self.raison = raison
        self.message_api = message
        super().__init__(self.explication())

    def explication(self):
        detail = f" (réponse de l'API : {self.message_api})" if self.message_api else ""
        if self.raison == "cleAbsente":
            return ("Aucune clé API trouvée. Ajoute la ligne CR_API_KEY=... dans le "
                    "fichier .env à la racine du projet.")
        if self.statut == 403 and "invalidIp" in self.raison:
            return ("La clé refuse l'adresse IP de cet ordinateur. Crée une nouvelle clé "
                    "sur https://developer.clashroyale.com avec ton IP actuelle, puis "
                    "remplace-la dans .env" + detail + ".")
        if self.statut == 403:
            return "Clé API refusée : vérifie qu'elle est complète et valide" + detail + "."
        if self.statut == 404:
            return "Introuvable : vérifie le tag du joueur ou du clan" + detail + "."
        if self.statut == 429:
            return "Trop de requêtes : attends un peu avant de relancer" + detail + "."
        if self.statut == 503:
            return "API indisponible (maintenance du jeu ?)" + detail + "."
        if self.statut == 0:
            return "Impossible de joindre l'API (connexion réseau ?)" + detail + "."
        return f"Erreur HTTP {self.statut}{detail}."


class ClientCR:
    def __init__(self, cle, url=URL_API, delai=20):
        if not cle:
            raise ErreurAPI(0, "cleAbsente")
        self._cle = cle
        self.url = url.rstrip("/")
        self.delai = delai

    def __repr__(self):  # ne jamais exposer la clé
        return f"ClientCR(url={self.url!r}, cle=***)"

    def _get(self, chemin, params=None):
        url = self.url + chemin
        if params:
            url += "?" + urllib.parse.urlencode(params)
        requete = urllib.request.Request(url, headers={
            "Authorization": "Bearer " + self._cle,
            "Accept": "application/json",
        })
        try:
            with urllib.request.urlopen(requete, timeout=self.delai) as reponse:
                return json.load(reponse)
        except urllib.error.HTTPError as e:
            raison = message = ""
            try:
                corps = json.loads(e.read().decode("utf-8"))
                raison, message = corps.get("reason", ""), corps.get("message", "")
            except Exception:
                pass
            raise ErreurAPI(e.code, raison, message) from None
        except urllib.error.URLError as e:
            raise ErreurAPI(0, "reseau", str(e.reason)) from None

    @staticmethod
    def _tag(tag):
        return urllib.parse.quote(normaliser_tag(tag), safe="")

    def joueur(self, tag):
        return self._get(f"/players/{self._tag(tag)}")

    def journal_combats(self, tag):
        return self._get(f"/players/{self._tag(tag)}/battlelog")

    def clan(self, tag):
        return self._get(f"/clans/{self._tag(tag)}")

    def course_en_cours(self, tag):
        return self._get(f"/clans/{self._tag(tag)}/currentriverrace")

    def classement_voie_des_legendes(self, limite=50, lieu="global"):
        """Meilleurs joueurs classés de la saison en cours."""
        return self._get(f"/locations/{lieu}/pathoflegend/players", {"limit": limite})

    def saisons(self, lieu="global"):
        return self._get(f"/locations/{lieu}/seasonsV2")

    def classement_saison(self, saison, limite=50, lieu="global"):
        """Classement de la Voie des légendes pour une saison donnée."""
        saison = urllib.parse.quote(str(saison), safe="")
        return self._get(f"/locations/{lieu}/pathoflegend/{saison}/rankings/players", {"limit": limite})

    def cartes(self):
        return self._get("/cards")

    def historique_courses(self, tag, limite=10):
        return self._get(f"/clans/{self._tag(tag)}/riverracelog", {"limit": limite})
