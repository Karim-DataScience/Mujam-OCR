"""Réparation du JSON où l'objet d'un prénom est coupé en deux (Abdur Rahman p92 et p132, 18 nov. 2026). python -m unittest test_json_repare"""
import json
import unittest

from tests import isolation_tests  # noqa: F401  (config de l'utilisateur ignorée, voir isolation_tests.py)
from mujam import extraire_prenoms_llm as X

# extrait RÉEL de brut/p092_essai1.txt (identique aux 3 essais)
DEFAUT = ('```json\r\n{"entrees":[{"prenoms":[{"genre":"FEMININ","orthographes":["Adila"]},{""arabe":"عديلة"}],"description":"equal"},'
          '{"prenoms":[{"genre":"FEMININ","orthographes":["Adila"]},{""arabe":"عادلة"}],"description":"honest, upright, just, righteous; fem. of Adil عادل"},'
          '{"prenoms":[{"genre":"FEMININ","orthographes":["Ahlam"]},{""arabe":"احلام"}],"description":"pl. of Hulm حلم, dream"}]}\r\n```')


def page(content, finish="stop"):
    return X.extraire_page_json({"content": content, "reasoning": "", "finish": finish})


class TestReparation(unittest.TestCase):
    def test_objet_coupe_en_deux_est_recolle(self):
        obj, avert, partiel = page(DEFAUT)
        self.assertEqual((avert, partiel), ([], False))
        self.assertEqual(len(obj["entrees"]), 3)
        self.assertEqual(obj["entrees"][0]["prenoms"], [{"genre": "FEMININ", "orthographes": ["Adila"], "arabe": "عديلة"}])
        self.assertEqual(obj["entrees"][2]["description"], "pl. of Hulm حلم, dream")

    def test_crochet_et_accolade_intervertis(self):
        # forme RÉELLE de brut/p258_essai1.txt (Geoffroy, identique aux 3 essais), raccourcie
        casse = ('```json\n{"entrees":[{"prenoms":[{"genre":"MASCULIN","orthographes":["Sarra"],"arabe":""},\n'
                 '{"genre":"FEMININ","orthographes":["Sarra"],"arabe":"سَرَّاء"\n        ]\n      },\n      "description":"meme sens"},'
                 '{"prenoms":[{"genre":"FEMININ","orthographes":["Masarra"],"arabe":"مَسْرَة"\n        ]\n      ],\n      "description":"idem"},'
                 '{"prenoms":[{"genre":"MASCULIN","orthographes":["Masrour"],"arabe":"مَسْرُور"}],"description":"joyeux"}]}\n```')
        obj, avert, partiel = page(casse)
        self.assertEqual((avert, partiel), ([], False))
        self.assertEqual([len(e["prenoms"]) for e in obj["entrees"]], [2, 1, 1])
        self.assertEqual(obj["entrees"][0]["description"], "meme sens")

    def test_drapeau_a_la_place_de_la_description(self):
        # forme RÉELLE de brut/p125.txt et p139.txt (Usmani), raccourcie
        casse = ('{"entrees":[{"prenoms":[{"genre":"MASCULIN","orthographes":["Razeen"],"arabe":"رزين"}],"description":"calm"},'
                 '{"prenoms":[{"genre":"MASCULIN","orthographes":["Razzaaq"],"arabe":"رزاق"}],\n'
                 '      "description": "description_incomplete": true\n    }\n  ],\n  "suite_page_precedente":""}')
        obj, avert, partiel = page(casse)
        self.assertEqual((avert, partiel), ([], False))
        self.assertEqual(len(obj["entrees"]), 2)
        self.assertEqual(obj["entrees"][1]["description"], "")
        self.assertTrue(obj["entrees"][1]["description_incomplete"])

    def test_json_valide_inchange(self):
        ok = {"entrees": [{"prenoms": [{"genre": "MASCULIN", "orthographes": ["Ahmad"], "arabe": "أحمد"}], "description": "most praised"}]}
        self.assertEqual(page(json.dumps(ok, ensure_ascii=False))[0], ok)
        self.assertEqual(page("```json\n" + json.dumps(ok, ensure_ascii=False) + "\n```")[0], ok)

    def test_virgule_finale_toujours_toleree(self):
        self.assertEqual(len(page('{"entrees":[{"prenoms":[{"genre":"MASCULIN","orthographes":["A"],"arabe":"ا"},],"description":"x"},]}')[0]["entrees"]), 1)

    def test_texte_sans_json_toujours_refuse(self):
        obj, avert, _ = page("je ne peux pas lire cette page")
        self.assertIsNone(obj)
        self.assertIn("aucun JSON exploitable", avert[0])

    def test_reponse_tronquee_toujours_recuperee(self):
        coupe = '{"entrees":[{"prenoms":[{"genre":"MASCULIN","orthographes":["A"],"arabe":"ا"}],"description":"x"},{"prenoms":[{"genre":"MASC'
        obj, avert, partiel = page(coupe, finish="length")
        self.assertTrue(partiel)
        self.assertEqual(len(obj["entrees"]), 1)


if __name__ == "__main__":
    unittest.main()
