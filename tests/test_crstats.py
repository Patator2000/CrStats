import json
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from crstats import analyse, archive, config, conseils, meta, rapport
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


class TestAllegerElaguer(unittest.TestCase):
    def test_alleger_garde_l_utile(self):
        brut = exemple.journal(1)[0]
        brut["arena"] = {"name": "Arène"}
        brut["team"][0]["cards"][0]["iconUrls"] = {"medium": "https://exemple/x.png"}
        leger = archive.alleger(brut)
        self.assertNotIn("arena", leger)
        self.assertNotIn("iconUrls", leger["team"][0]["cards"][0])
        self.assertEqual(leger["team"][0]["cards"][0]["name"], brut["team"][0]["cards"][0]["name"])
        self.assertEqual(archive.identifiant(leger), archive.identifiant(brut))
        duel = next(b for b in exemple.journal() if b["type"] == "riverRaceDuel")
        self.assertEqual(len(archive.alleger(duel)["team"][0]["rounds"]), len(duel["team"][0]["rounds"]))

    def test_elaguer(self):
        vieux = exemple.combat("01T100000", "PvP", exemple.HOG, exemple.MK, True)
        vieux["battleTime"] = "20200101T100000.000Z"
        recent = exemple.combat("01T100000", "PvP", exemple.HOG, exemple.MK, True)
        recent["battleTime"] = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.000Z")
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "meta.jsonl"
            archive.ajouter(f, [vieux, recent])
            self.assertEqual(archive.elaguer(f, 35), 1)
            self.assertEqual(len(archive.charger(f)), 1)

    def test_url_api_reglable(self):
        import os
        ancien = os.environ.get("CR_API_URL")
        os.environ["CR_API_URL"] = "https://proxy.royaleapi.dev/v1/"
        try:
            self.assertEqual(config.url_api(), "https://proxy.royaleapi.dev/v1")
        finally:
            if ancien is None:
                del os.environ["CR_API_URL"]
            else:
                os.environ["CR_API_URL"] = ancien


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
        html = rapport.generer(exemple.instantane(), exemple.journal(), exemple.MOI, exemple.meta())
        for titre in ("Tes priorités", "Ton deck", "Contre quoi tu perds", "Ta façon de jouer",
                      "Cartes à monter", "La méta", "Méga chevalier", "data-tri"):
            self.assertIn(titre, html)
        self.assertNotIn("Ton clan", html)

    def test_rapport_sans_donnees(self):
        html = rapport.generer({}, [], exemple.MOI)
        self.assertIn("Pas encore assez de données", html)


class TestConseils(unittest.TestCase):
    def setUp(self):
        self.obs_meta = list(conseils.observations(exemple.meta(), types=conseils.TYPES_META, deux_cotes=True))
        self.obs_moi = list(conseils.observations(exemple.journal(), tag=exemple.MOI))

    def test_observations(self):
        self.assertEqual(len(self.obs_meta), 3000)
        # les duels donnent une observation par manche
        self.assertGreater(len(self.obs_moi), len(exemple.journal()))

    def test_ajuste_petit_echantillon(self):
        self.assertAlmostEqual(conseils.ajuste(0, 2, 0.6), 0.6 * 12 / 14)
        self.assertGreater(conseils.ajuste(0, 2, 0.6), conseils.ajuste(0, 40, 0.6))

    def test_menace_principale(self):
        lignes, base = conseils.menaces(self.obs_moi)
        self.assertIn(lignes[0]["carte"], {n for n, *_ in exemple.MK})
        self.assertLess(lignes[0]["ecart"], 0)

    def test_variante_tesla(self):
        deck = frozenset(n for n, *_ in exemple.HOG)
        ref, var = conseils.variantes(deck, self.obs_meta)
        self.assertEqual(var[0]["retire"], ["Cannon"])
        self.assertEqual(var[0]["ajoute"], ["Tesla"])
        self.assertGreater(var[0]["gain"], 0.03)

    def test_contres_limites_a_ma_collection(self):
        collection = {c["name"]: c for c in exemple.joueur()["cards"]}
        lignes = conseils.contres("Mega Knight", self.obs_meta, collection)
        self.assertTrue(lignes)
        self.assertTrue(all(l["carte"] in collection for l in lignes))

    def test_synthese_conseille_la_variante(self):
        combats = analyse.lire_combats(exemple.journal(), exemple.MOI)
        syn = conseils.synthese(combats, exemple.journal(), exemple.meta(), exemple.joueur(), exemple.MOI)
        titres = [p["titre"] for p in syn["priorites"]]
        self.assertEqual(titres[0], "Remplace Canon par Tesla")
        self.assertIn("Apprends à jouer contre Méga chevalier", titres)
        self.assertLessEqual(len(titres), 3)

    def test_matchups(self):
        deck = frozenset(n for n, *_ in exemple.HOG)
        mu, _ = conseils.matchups([o for o in self.obs_moi if o.deck == deck])
        noms = {m["nom"]: cat for cat, liste in mu.items() for m in liste}
        self.assertEqual(noms["Mega Knight"], "equilibre")
        self.assertEqual(noms["Golem"], "facile")

    def test_menaces_groupees_par_condition_de_victoire(self):
        lignes, _ = conseils.menaces(self.obs_moi)
        self.assertEqual(lignes[0]["carte"], "Mega Knight")
        self.assertIn("Inferno Dragon", lignes[0]["avec"])

    def test_meta_exclut_mes_combats(self):
        tags = meta.tags_adversaires(exemple.journal(), exemple.MOI, 10)
        self.assertEqual(len(tags), 10)
        self.assertNotIn(exemple.MOI, tags)


class _FauxClient:
    def __init__(self):
        self.appels = []

    def classement_voie_des_legendes(self, limite):
        raise ErreurAPI(404, "notFound")

    def saisons(self):
        raise ErreurAPI(404, "notFound")

    def journal_combats(self, tag):
        self.appels.append(tag)
        if len(self.appels) == 1:  # le premier joueur demandé est introuvable
            raise ErreurAPI(404, "notFound")
        moi = exemple.combat("20T100000", "PvP", exemple.HOG, exemple.MK, True, adv_tag=tag)
        autre = exemple.meta(3)
        for b in autre:
            b["team"][0]["tag"] = tag
        return [moi] + autre


class TestCollecteMeta(unittest.TestCase):
    def test_collecte(self):
        client = _FauxClient()
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "meta.jsonl"
            ajoutes = meta.collecter(client, exemple.journal(20), exemple.MOI, f, nb_adversaires=5,
                                     nb_top=10, pause=0, afficher=lambda *_: None)
            stockes = archive.charger(f)
        self.assertEqual(len(client.appels), 5)
        self.assertEqual(ajoutes, len(stockes))
        self.assertEqual(ajoutes, 4 * 3)  # 4 joueurs trouvés x 3 combats, mes combats exclus
        self.assertFalse(any(meta._utile(b, exemple.MOI) is False for b in stockes))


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
