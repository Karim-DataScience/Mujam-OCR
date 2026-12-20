"""Contrôle du cache par le texte intégré du PDF (--controle-pdf). python -m unittest test_controle_pdf"""
import contextlib
import csv
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests import isolation_tests  # noqa: F401  (config de l'utilisateur ignorée, voir isolation_tests.py)
from mujam import extraire_prenoms_llm as X
from tests.test_passe_arabe import NOMS, faire_pdf, page

LISTE = list(NOMS)
LONG = "\n".join(f"{n} {'description of the name in the book ' * 2}" for n in LISTE)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.pdf = os.path.join(self.tmp, "livre.pdf")
        self.cfg = X.Config(sortie=os.path.join(self.tmp, "s"), pdf=self.pdf, pages=[1, 2, 3, 4, 5, 6])

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def cache(self, p, d):
        X.ecrire_atomique(X.chemin_cache(self.cfg, p, 1), json.dumps({**d, "empreinte": X.empreinte(self.cfg)}, ensure_ascii=False))

    def page_complete(self, p, noms=None):
        d = page(p, noms or LISTE)
        for e in d["entrees"]:
            e["description"] = "description of the name in the book " * 2
        return d

    def verdicts(self):
        return {l["page"]: l["verdict"] for l in X.controle_pdf(self.cfg)}


class TestControle(Base):
    def test_verdicts(self):
        scan = ""
        faire_pdf(self.pdf, [LONG, LONG, LONG, LONG, scan, LONG])
        self.cache(1, self.page_complete(1))                                       # complète : ok
        self.cache(2, self.page_complete(2, LISTE[:1]))                            # 1 entrée sur 6 : contenu manquant
        d3 = page(3, ["Zubair bin x", "Ommar bin y", "Qamar bin z", "Tariq bin w", "Yusuf bin v", "Jabir bin u"])
        for e in d3["entrees"]:
            e["description"] = "description of the name in the book " * 2
        self.cache(3, d3)                                                          # autres noms : noms non retrouvés
        # page 4 : pas de cache -> absente ; page 5 : sans texte intégré ; page 6 : page blanche dans le cache mais texte
        self.cache(6, page(6, [], blanche=True))
        v = self.verdicts()
        self.assertEqual(v, {1: "ok", 2: "contenu manquant", 3: "noms non retrouvés", 4: "absente du cache", 5: "non évaluable", 6: "non évaluable"})

    def test_aucune_entree_et_a_verifier(self):
        faire_pdf(self.pdf, [LONG, LONG])
        self.cfg.pages = [1, 2]
        self.cache(1, {**page(1, []), "entrees": []})
        d = self.page_complete(2)
        d["entrees"] = d["entrees"][:4]
        for e in d["entrees"]:
            e["description"] = "description of the name in the book " * 3
        self.cache(2, d)
        v = self.verdicts()
        self.assertEqual(v[1], "aucune entrée")
        self.assertIn(v[2], ("ok", "à vérifier"))

    def test_page_hors_pdf_ignoree(self):
        faire_pdf(self.pdf, [LONG])
        self.cfg.pages = [1, 7]
        self.cache(1, self.page_complete(1))
        self.assertEqual(list(self.verdicts()), [1])

    def test_valeurs_numeriques(self):
        faire_pdf(self.pdf, [LONG])
        self.cfg.pages = [1]
        self.cache(1, self.page_complete(1))
        l = X.controle_pdf(self.cfg)[0]
        self.assertEqual((l["entrees"], l["precision"]), (6, 1.0))
        self.assertGreaterEqual(l["couverture"], 0.7)


class TestCommande(Base):
    def lancer(self, *extra):
        faire_pdf(self.pdf, [LONG, LONG, LONG, LONG, LONG, LONG])
        for p in (1, 2, 3):
            self.cache(p, self.page_complete(p))
        self.cache(4, self.page_complete(4, LISTE[:1]))
        out = io.StringIO()
        with mock.patch.object(X.sys, "argv", ["x", self.pdf, "--controle-pdf", "--sortie", self.cfg.sortie, "--pages", "1-6"] + list(extra)), \
                contextlib.redirect_stdout(out):
            code = X.main()
        return code, out.getvalue()

    def test_commande_liste_les_pages_a_refaire_et_ecrit_le_csv(self):
        code, sortie = self.lancer()
        self.assertEqual(code, 0)
        self.assertIn("contenu manquant : pages 4", sortie)
        self.assertIn("absente du cache : pages 5,6", sortie)
        self.assertIn("--pages 4,5,6 --refaire", sortie)
        with open(os.path.join(self.cfg.sortie, "controle_pdf.csv"), encoding="utf-8-sig", newline="") as f:
            lignes = list(csv.DictReader(f, delimiter=";"))
        self.assertEqual([l["verdict"] for l in lignes], ["ok", "ok", "ok", "contenu manquant", "absente du cache", "absente du cache"])

    def test_le_rapport_zip_contient_le_controle(self):
        import zipfile
        self.lancer()
        with zipfile.ZipFile(X.creer_rapport(self.cfg)) as z:
            self.assertIn("controle_pdf.csv", z.namelist())

    def test_mauvais_pdf_message_clair(self):
        faire_pdf(self.pdf, ["\n".join(f"Zubair{k} bin Awwam another book entirely about companions {k}" for k in range(12))] * 6)
        for p in (1, 2, 3, 4):
            self.cache(p, self.page_complete(p))
        with mock.patch.object(X, "log") as lg:
            X.afficher_controle_pdf(self.cfg)
        self.assertTrue(any("probablement pas le PDF" in c.args[0] for c in lg.call_args_list))


if __name__ == "__main__":
    unittest.main()
