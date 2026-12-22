"""Mesure de la revue humaine (v5.12.0). python -m unittest tests.test_mesurer_revue"""
from tests import isolation_tests  # noqa: F401  (config de l'utilisateur ignorée, voir isolation_tests.py)

import unittest

from mujam import mesurer_revue as MR


def cache():
    def b(a):
        return {"orthographes": ["x"], "arabe": a}
    e1 = {"description": "x", "prenoms": [b("طاهر"), b("قاسم")], "corrections_manuelles": [{"bloc": 1, "champ": "arabe", "avant": "طاهز", "apres": "طَاهِر"}]}
    e2 = {"description": "y", "prenoms": [b("كريم")]}
    return {5: {"entrees": [e1, e2]}}


class Mesure(unittest.TestCase):
    def test_audit_de_saisie(self):
        self.assertEqual(MR.auditer_mot("َثرْوَة"), ["diacritique_en_tete"])
        self.assertEqual(MR.auditer_mot("مجير"), ["sans_voyelles"])
        self.assertEqual(MR.auditer_mot("نظام الدِّين"), ["voyelles_partielles"])
        self.assertEqual(MR.auditer_mot("قَاسِم"), [])

    def test_comparaison_au_cache(self):
        lignes = [{"id": "p005-e1-b1", "arabe_corrige": "طَاهِر"},      # modèle faux (lettres)
                  {"id": "p005-e1-b2", "arabe_corrige": "قاسم", "valide": ""},      # identique au cache : juste
                  {"id": "p005-e2-b1", "arabe_corrige": "", "valide": "1"},        # validé tel quel : juste
                  {"id": "p005-e2-b2", "arabe_corrige": "x"}]                      # absent du cache
        m = MR.comparer_au_cache(cache(), lignes)
        self.assertEqual(m["mesures"], 3)
        self.assertEqual(m["comptes"], {"lettres": 1, "identique": 1, "juste_valide": 1})
        self.assertEqual(m["justes"], 2)
        self.assertEqual(m["inconnus"], ["p005-e2-b2"])
        self.assertIn("PAS le taux d'erreur global", MR.rapport(MR.auditer_feuille(lignes), m))

    def test_voyelles_seules(self):
        c = cache()
        c[5]["entrees"][1]["prenoms"][0]["arabe"] = "كريم"
        m = MR.comparer_au_cache(c, [{"id": "p005-e2-b1", "arabe_corrige": "كَرِيم"}])
        self.assertEqual(m["comptes"], {"voyelles_differentes": 1})                 # la lecture n'a AUCUNE marque, la saisie en a : lecture incomplète
        self.assertEqual(m["taux_sans_contradiction"], 0.0)
        self.assertEqual(m["taux_lettres_justes"], 1.0)

    def test_classes(self):
        self.assertEqual(MR.classer("نُوحُ", "نُوح"), "identique")                            # damma finale retirée à l'export
        self.assertEqual(MR.classer("طَوَّاف", "طَوَّاف"), "identique")                        # ordre shadda / fatha
        self.assertEqual(MR.classer("ظِلَال", "ظِلاَل"), "identique")                          # lam-alif-fatha
        self.assertEqual(MR.classer("نَاصِفَة", "نَاصفة"), "saisie_incomplete")
        self.assertEqual(MR.classer("عِزّ", "عَزّ"), "voyelles_differentes")
        self.assertEqual(MR.classer("نُهَي", "نُهَى"), "orthographe")
        self.assertEqual(MR.classer("نَابِع", "نَابِغ"), "lettres")


if __name__ == "__main__":
    unittest.main()
