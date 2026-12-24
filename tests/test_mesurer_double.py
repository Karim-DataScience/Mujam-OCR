import unittest

from mujam import mesurer_double as MD


class Croisement(unittest.TestCase):
    def test_categories(self):
        def ligne(i, verdict):
            return {"id": i, "verdict": verdict, "avant": "غياس"}

        def bloc(lu):
            return {"arabe": "غياس", "lecture_2": {"arabe": lu}}

        lignes = [ligne("a", "lettres"), ligne("b", "lettres"), ligne("c", "juste_identique"),
                  ligne("d", "voyelles_seules"), ligne("e", "juste_identique"), ligne("f", "lettres"), ligne("g", "lettres")]
        blocs = {"a": bloc("غياث"), "b": bloc("غياس"), "c": bloc("غياث"), "d": bloc("غياس"), "e": bloc("غياس"), "f": {"arabe": "غياس"}}
        r = MD.croiser(lignes, blocs)
        self.assertEqual((r["erreurs_signalees"], r["erreurs_manquees"], r["fausses_alertes"]), (["a"], ["b"], ["c"]))
        self.assertEqual((r["indetectables"], r["accords_justes"], r["non_lus"], r["absents"]), (1, 1, 1, 1))


if __name__ == "__main__":
    unittest.main()
