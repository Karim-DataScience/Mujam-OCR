import unittest

from mujam.revue_manuelle import ligne_du_nom


class LigneDuNom(unittest.TestCase):
    MOTS = {"text": ["Aali:", "Muhammad", "Aali", "Aamir:", "Aali:"], "left": [20, 100, 400, 20, 22],
            "top": [50, 90, 90, 150, 300], "height": [20, 20, 20, 20, 20]}

    def test_tete_et_rang(self):
        self.assertEqual(ligne_du_nom(self.MOTS, "Aali", 0, 600), (0, 30, 480, 90))
        self.assertEqual(ligne_du_nom(self.MOTS, "Aali", 1, 600)[1], 280)   # deuxième tête, pas la citation à droite

    def test_parenthese_de_definition_ignoree(self):
        # Usmani p. d'essai : tête « Aaqib » mal lue, mais « (‘Aaqib) » lu juste en dessous
        mots = {"text": ["Aagib:", "('Aaqib)"], "left": [20, 90], "top": [50, 90], "height": [20, 20]}
        self.assertIsNone(ligne_du_nom(mots, "Aaqib", 0, 600))

    def test_rien_plutot_que_faux(self):
        self.assertIsNone(ligne_du_nom(self.MOTS, "Zayd", 0, 600))
        self.assertIsNone(ligne_du_nom(self.MOTS, "Aali", 2, 600))
        self.assertIsNone(ligne_du_nom(self.MOTS, "", 0, 600))


if __name__ == "__main__":
    unittest.main()
