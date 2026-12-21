"""v5.11.0 : drapeaux corrigés, double lecture, export RAG, mesure de plage. python -m unittest test_v5110"""
from tests import isolation_tests  # noqa: F401,I001  (avant le moteur)

import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from mujam import export_rag as ER
from mujam import extraire_prenoms_llm as M
from mujam import mesurer_plage as MP
from mujam import profils as PR
from mujam import revue_manuelle as RM
from mujam import schema_sortie as SS


def ligne(prenom, arabe, genre="MASCULIN"):
    return {"prénom_fr": prenom, "prénom_arab_diacritiques": arabe, "genre": genre, "description_en_français": "A generous person."}


ENTREE = {"description_incomplete": False, "partiel": False}


class Drapeaux(unittest.TestCase):
    def setUp(self):
        self.avant = (M.ARABE_ATTENDU, M.GENRE_ATTENDU)

    def tearDown(self):
        M.ARABE_ATTENDU, M.GENRE_ATTENDU = self.avant

    def test_translitteration_savante_acceptee(self):
        for nom in ("Amīn", "Al-Hāshir", "'Amrullāh", "Ḥasan", "ƐLI"):
            self.assertNotIn("caracteres_suspects", M.drapeaux(ligne(nom, "أَمِين"), ENTREE), nom)
        for nom in ("Am?n", "Аmin", "Am_in"):                       # ponctuation parasite, A cyrillique
            self.assertIn("caracteres_suspects", M.drapeaux(ligne(nom, "أَمِين"), ENTREE), nom)

    def test_document_sans_arabe(self):
        M.ARABE_ATTENDU = False
        self.assertNotIn("arabe_vide", M.drapeaux(ligne("Ebbeki", ""), ENTREE))
        self.assertIn("arabe_inattendu", M.drapeaux(ligne("Ebbeki", "ابك"), ENTREE))

    def test_document_sans_genre(self):
        M.GENRE_ATTENDU = False
        self.assertNotIn("genre_a_verifier", M.drapeaux(ligne("Amr", "عَمْرو", ""), ENTREE))
        self.assertIn("masculin_en_ta_marbuta", M.drapeaux(ligne("Amira", "أَمِيرَة"), ENTREE))        # genre masculin + ة : flag séparé
        M.GENRE_ATTENDU = True
        self.assertIn("genre_a_verifier", M.drapeaux(ligne("Amira", "أَمِيرَة", ""), ENTREE))          # genre vide, genre attendu

    def test_profils(self):
        self.assertFalse(PR.charger("haddadou_prenoms_amazighs")["arabe_attendu"])
        self.assertFalse(PR.charger("hakim_dictionary_of_muslim_names")["genre_attendu"])


class Drapeaux2(unittest.TestCase):
    def test_nom_compose_et_formule(self):
        # v5.12.2 : « Saahib ul Fadeelah » (composé) n'est plus « masculin en ة » ; Hamza (simple) l'est toujours
        self.assertNotIn("masculin_en_ta_marbuta", M.drapeaux(ligne("Saahib ul Fadeelah", "صاحب الفضيلة"), ENTREE))
        self.assertIn("masculin_en_ta_marbuta", M.drapeaux(ligne("Hamza", "حَمْزَة"), ENTREE))
        self.assertIn("formule_honorifique", M.drapeaux(ligne("salla", "صلى الله عليه وسلم"), ENTREE))
        self.assertNotIn("formule_honorifique", M.drapeaux(ligne("Muhammad", "مُحَمَّد"), ENTREE))


class Desaccord(unittest.TestCase):
    def bloc(self, second):
        return {"orthographes": ["Karim"], "arabe": "كَرِيم", "genre": "MASCULIN", "lecture_2": {"modele": "x", "arabe": second}}

    def test_drapeau_et_revue(self):
        meme, autre = self.bloc("کریم"), self.bloc("رحيم")          # kaf / ya persans = accord
        self.assertNotIn("arabe_desaccord_lecteurs", M.drapeaux(ligne("Karim", "كَرِيم"), ENTREE, meme))
        self.assertIn("arabe_desaccord_lecteurs", M.drapeaux(ligne("Karim", "كَرِيم"), ENTREE, autre))
        pages = {5: {"entrees": [{"description": "x", "prenoms": [meme, autre]}]}}
        res = RM.lister_problemes(pages, M.parse_description, None, M.HARAKAT)
        self.assertEqual([(r["id"], r["categorie"]) for r in res], [("p005-e1-b2", "desaccord")])
        self.assertIn("رحيم", res[0]["indice"])

    def test_double_lecture_ecrit_le_cache_sans_remplacer(self):
        noms = [("Karim", "كريم"), ("Amin", "امين"), ("Nur", "نور")]
        d = {"modele": "gemma", "entrees": [{"description": "x", "prenoms": [{"orthographes": [n], "arabe": a} for n, a in noms]}]}
        ecrits = {}
        dossier = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, dossier, True)
        cfg = M.Config(pdf="", modele="olmocr", sortie=dossier, pages=[1])
        rep = {"content": "1. كريم\n2. أمين\n3. منير", "abandon": None, "tokens_reflexion": 0}
        info = mock.Mock(id="olmocr")
        with mock.patch.object(M, "lire_cache", return_value=(d, True)), mock.patch.object(M, "resoudre_modele", return_value=info), \
                mock.patch.object(M, "afficher_info"), mock.patch.object(M, "Etat", return_value=mock.Mock(**{"stop.is_set.return_value": False})), mock.patch.object(M, "preparer_image", return_value=(b"", 0)), \
                mock.patch.object(M, "appeler_llm", return_value=rep), mock.patch.object(M, "_garde_silence"), mock.patch.object(M, "_journaliser_essai"), \
                mock.patch.object(M, "ecrire_atomique", side_effect=lambda c, t: ecrits.__setitem__(os.path.basename(c), t)):
            st = M.double_lecture(cfg)
        self.assertEqual((st["accords"], st["desaccords"], st["non_lus"]), (2, 1, 0))
        blocs = d["entrees"][0]["prenoms"]
        self.assertEqual([b["arabe"] for b in blocs], ["كريم", "امين", "نور"])
        self.assertEqual(blocs[2]["lecture_2"]["arabe"], "منير")


class Rag(unittest.TestCase):
    def doc(self, source, rows):
        dossier = os.path.join(self.racine, "sortie_" + source)
        SS.ecrire_sorties(rows, [], dossier, {"source": source, "langue": "en"})

    def rangee(self, i, prenom, arabe, genre="MASCULIN", flags=""):
        return {"id_entrée": i, "page_pdf": 3, "page_imprimée": 1, "prénom_fr": prenom, "prénoms_équivalents": "", "forme_associée": "",
                "prénom_arab_diacritiques": arabe, "genre": genre, "description_en_français": "Generous.", "à_vérifier": flags}

    def test_pivot_arabe_et_prudence(self):
        self.racine = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.racine, True)
        self.doc("a", [self.rangee(1, "Karim", "كَرِيم"), self.rangee(1, "Karima", "كَرِيمَة", "FEMININ"), self.rangee(2, "Hasan", "حَسَن")])
        self.doc("b", [self.rangee(1, "Kareem", "كريم"), self.rangee(2, "Husn", "حُسْن"), self.rangee(3, "Karim", "", flags="arabe_vide")])
        res = ER.exporter(self.racine)
        with open(res["entites"], encoding="utf-8") as f:
            ent = {g["id"]: g for g in map(json.loads, f)}
        with open(res["entrees"], encoding="utf-8") as f:
            entrees = {e["id"]: e for e in map(json.loads, f)}
        k = ent["ar:كريم"]
        self.assertEqual([v["prénom"] for v in k["variantes_latines"]], ["Karim", "Kareem"])
        self.assertEqual(k["sources"], ["a", "b"])
        self.assertFalse(k["voyelles_divergentes"])
        self.assertTrue(ent["ar:حسن"]["voyelles_divergentes"])
        self.assertEqual(ent["lat:karim"]["candidats_arabes"], ["ar:كريم"])
        self.assertEqual(len(entrees), 5)
        self.assertEqual(len(entrees["a:1"]["formes"]), 2)
        self.assertTrue(entrees["b:3"]["metadata"]["à_vérifier"])


class Plage(unittest.TestCase):
    def test_texte_et_plage(self):
        self.assertEqual(MP.analyser_texte("Male Names 30\nAali: x\nsense: no\nAalim : y"), (2, "MASCULIN"))
        self.assertEqual(MP.analyser_texte("Female Names\n")[1], "FEMININ")
        pages = [{"page_pdf": n, "lignes_nom": x, "titre": ""} for n, x in ((1, 0), (2, 5), (3, 0), (4, 7), (5, 1))]
        self.assertEqual(MP.plage(pages), (2, 4))


if __name__ == "__main__":
    unittest.main()
