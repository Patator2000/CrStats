import json
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from crstats import analyse, archive, config, rapport
from crstats.api import ClientCR, ErreurAPI
from tests import exemple

FAUSSE_CLE = "cle-secrete-de-test-123"


class TestConfig(unittest.TestCase):
    def test_lire_env(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / ".env"
            f.write_text('# commentaire\nCR_API_KEY="abc=def"\nexport CR_CLAN_TAG=2yjcg2g9\n', encoding="utf-8")
            env = config.lire_env(f)
        self.assertEqual(env["CR_API_KEY"], "abc=def")
        self.assertEqual(config.normaliser_tag(env["CR_CLAN_TAG"]), "#2YJCG2G9")

    def test_tag_lettre_o(self):
        self.assertEqual(config.normaliser_tag(" yl9pu2lvo "), "#YL9PU2LV0")


class TestArchive(unittest.TestCase):
    def test_sans_doublons(self):
        combats = exemple.journal(30)
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "combats.jsonl"
            self.assertEqual(archive.ajouter(f, combats[:20]), 20)
            self.assertEqual(archive.ajouter(f, combats[10:]), 10)
            self.assertEqual(archive.ajouter(f, combats), 0)
            self.assertEqual(len(archive.charger(f)), 30)


class TestAnalyse(unittest.TestCase):
    def setUp(self):
        self.combats = analyse.lire_combats(exemple.journal(), exemple.MOI)

    def test_niveau_jeu(self):
        self.assertEqual(analyse.niveau_jeu({"rarity": "legendary", "level": 8}), 16)
        self.assertEqual(analyse.niveau_jeu({"rarity": "rare", "level": 12}), 14)
        self.assertEqual(analyse.niveau_jeu({"rarity": "champion", "level": 6}), 16)

    def test_duel_par_manche(self):
        duel = next(c for c in self.combats if c.type_code == "riverRaceDuel")
        self.assertGreaterEqual(len(duel.parties), 2)
        self.assertTrue(all(p.manche for p in duel.parties))
        pekka = analyse.cle_deck(exemple.cartes(exemple.PEKKA))
        self.assertEqual(duel.parties[0].deck, pekka)
        self.assertIs(duel.parties[0].victoire, True)

    def test_stats_decks_coherentes(self):
        decks = analyse.stats_par_deck(self.combats)
        total = sum(len(c.parties) for c in self.combats)
        self.assertEqual(sum(d["parties"] for d in decks), total)
        self.assertEqual(decks[0]["nom"], "Hog Rider")
        self.assertIn("Valkyrie*", decks[0]["deck"])

    def test_adversaires_problematiques(self):
        _, problematiques = analyse.stats_cartes_adverses(self.combats)
        self.assertIn(problematiques[0]["carte"], {n for n, *_ in exemple.MK})

    def test_cartes_a_monter(self):
        lignes = analyse.cartes_a_monter(exemple.joueur(), self.combats)
        self.assertTrue(lignes)
        self.assertTrue(all(l["niveau"] < 16 for l in lignes))
        self.assertEqual(lignes, sorted(lignes, key=lambda l: l["score"], reverse=True))

    def test_clan(self):
        maintenant = datetime(2026, 12, 20, 18, tzinfo=timezone.utc)
        clan = analyse.stats_clan(exemple.instantane(), maintenant)
        self.assertEqual(clan["nb_membres"], 12)
        self.assertEqual(clan["participants_course"], 4)
        statut = {m["tag"]: m["statut"] for m in clan["membres"]}
        self.assertEqual(statut["#M1"], "Actif")
        self.assertEqual(statut["#M7"], "Inactif")
        self.assertEqual(statut["#M9"], "Ne fait pas la guerre")
        self.assertEqual(statut[exemple.MOI], "Pas encore joué cette course")

    def test_rapport(self):
        html = rapport.generer(exemple.instantane(), exemple.journal(), exemple.MOI)
        for titre in ("Mes decks", "Adversaires", "Élixir gaspillé", "Cartes à monter", "Clan Carp Hunters"):
            self.assertIn(titre, html)

    def test_rapport_sans_donnees(self):
        html = rapport.generer({}, [], exemple.MOI)
        self.assertIn("Pas encore de données", html)


class _FauxServeur(BaseHTTPRequestHandler):
    recu = {}

    def do_GET(self):
        _FauxServeur.recu = {"chemin": self.path, "auth": self.headers.get("Authorization")}
        if self.path.startswith("/players/%23IP"):
            corps, code = {"reason": "accessDenied.invalidIp",
                           "message": "API key does not allow access from IP 1.2.3.4"}, 403
        else:
            corps, code = {"name": "patator2000", "trophies": 14331}, 200
        donnees = json.dumps(corps).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(donnees)

    def log_message(self, *args):
        pass


class TestAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.serveur = HTTPServer(("127.0.0.1", 0), _FauxServeur)
        threading.Thread(target=cls.serveur.serve_forever, daemon=True).start()
        cls.client = ClientCR(FAUSSE_CLE, url=f"http://127.0.0.1:{cls.serveur.server_port}")

    @classmethod
    def tearDownClass(cls):
        cls.serveur.shutdown()

    def test_appel(self):
        self.assertEqual(self.client.joueur("yl9pu2lv0")["trophies"], 14331)
        self.assertEqual(_FauxServeur.recu["chemin"], "/players/%23YL9PU2LV0")
        self.assertEqual(_FauxServeur.recu["auth"], "Bearer " + FAUSSE_CLE)

    def test_erreur_ip_sans_cle(self):
        with self.assertRaises(ErreurAPI) as ctx:
            self.client.joueur("#IP")
        self.assertIn("adresse IP", str(ctx.exception))
        self.assertNotIn(FAUSSE_CLE, str(ctx.exception))
        self.assertNotIn(FAUSSE_CLE, repr(self.client))

    def test_cle_absente(self):
        with self.assertRaises(ErreurAPI) as ctx:
            ClientCR("")
        self.assertIn(".env", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
