import unittest

from mujam.schema_sortie import memes_lettres


class MemesLettres(unittest.TestCase):
    def test_graphies_ourdoues(self):
        # paires du type rencontré sur Usmani (gemma écrit en lettres ourdoues)
        for a, b in (("دانیہ", "دانية"), ("دانیہ", "دانيه"), ("درخشاں", "درخشان"), ("وردۃ", "وردة")):
            self.assertTrue(memes_lettres(a, b), (a, b))

    def test_vraies_differences_gardees(self):
        for a, b in (("حبیب", "خبيب"), ("اصعب", "أشعب"), ("ناصرة", "ناصره"), ("رسیم", "رسم")):
            self.assertFalse(memes_lettres(a, b), (a, b))

    def test_ta_marbuta_seulement_si_demande(self):
        # Usmani p212 : gemma écrit ه, olmocr ة
        self.assertFalse(memes_lettres("ناشطه", "ناشطة"))
        self.assertTrue(memes_lettres("ناشطه", "ناشطة", True))
        self.assertFalse(memes_lettres("ناصره", "ناشرة", True))      # vraie différence (ص / ش) gardée


if __name__ == "__main__":
    unittest.main()
