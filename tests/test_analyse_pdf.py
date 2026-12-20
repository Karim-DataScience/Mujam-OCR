# -*- coding: utf-8 -*-
"""Tests de --analyser (analyse_pdf) : mesure de la disposition des pages, SANS modèle et sans LM Studio.

    python test_analyse_pdf.py

Les PDF de test sont fabriqués ici (une colonne / deux colonnes / vide). Les tests sur les vrais livres (Hareeri, Geoffroy) cherchent le PDF dans
le dossier du projet ou dans $PRENOMS_PDF_DIR et sont IGNORÉS s'il est introuvable (ils ne prouvent alors rien).
"""
import contextlib
import glob
import io
import json
import os
import shutil
import tempfile
import unittest

from mujam import analyse_pdf as AP
from tests import isolation_tests  # noqa: F401  (config de l'utilisateur ignorée, voir isolation_tests.py)
from mujam import profils as PR

from mujam.chemins import RACINE as ICI
LOREM = ("Aaliyah : la plus haute, la plus noble. Abd al-Qadir : serviteur du Puissant. Ahmad : le plus loué. Amina : celle qui est en sécurité. " * 6)


def pdf_de(*morceaux):
    for dossier in (ICI, os.environ.get("PRENOMS_PDF_DIR", "")):
        if not dossier:
            continue
        for f in glob.glob(os.path.join(dossier, "*.pdf")):
            if all(m.lower() in os.path.basename(f).lower() for m in morceaux):
                return f
    return None


def fabriquer(chemin, plan):
    """plan : liste de '1', '2' ou '0' (une colonne, deux colonnes, page vide) -> PDF 400 x 600."""
    import pymupdf
    doc = pymupdf.open()
    for t in plan:
        page = doc.new_page(width=400, height=600)
        if t == "1":
            assert page.insert_textbox(pymupdf.Rect(30, 60, 370, 540), LOREM * 2, fontsize=11) >= 0
        elif t == "2":
            for x0, x1 in ((30, 185), (215, 370)):                  # insert_textbox n'écrit RIEN si le texte ne rentre pas : on vérifie le retour
                assert page.insert_textbox(pymupdf.Rect(x0, 60, x1, 540), LOREM, fontsize=11) >= 0
    doc.save(chemin)
    doc.close()


class TestSynthetique(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_une_colonne_deux_colonnes_vide(self):
        import pymupdf
        chemin = os.path.join(self.tmp, "t.pdf")
        fabriquer(chemin, ["1", "2", "0"])
        doc = pymupdf.open(chemin)
        self.assertEqual([AP.disposition_page(doc[i]) for i in range(3)], ["1col", "2col", "vide"])

    def test_segments_sur_un_livre_en_deux_parties(self):
        chemin = os.path.join(self.tmp, "t.pdf")
        fabriquer(chemin, ["1"] * 12 + ["2"] * 15)
        an = AP.analyser(chemin)
        self.assertEqual([(s["debut"], s["fin"], s["disposition"]) for s in an["segments"]], [(1, 12, "1col"), (13, 27, "2col")])
        self.assertEqual(an["pages"], 27)
        self.assertGreater(an["couche_texte"], 0.9)             # PDF numérique : texte intégré

    def test_une_page_isolee_ne_cree_pas_de_segment(self):
        chemin = os.path.join(self.tmp, "t.pdf")
        fabriquer(chemin, ["1"] * 8 + ["2"] + ["1"] * 8 + ["0"] + ["1"] * 4)
        an = AP.analyser(chemin)
        self.assertEqual([(s["disposition"], s["debut"], s["fin"]) for s in an["segments"]], [("1col", 1, 22)])
        self.assertEqual(an["pages_vides"], 1)

    def test_lisser_et_segments_sans_pdf(self):
        self.assertEqual(AP.lisser(["1col", "1col", "2col", "1col", "1col"]), ["1col"] * 5)
        s = AP.segments(["1col"] * 10 + ["vide", "etroit"] + ["2col"] * 10)
        self.assertEqual([(x["debut"], x["fin"], x["disposition"]) for x in s], [(1, 10, "1col"), (13, 22, "2col")])
        self.assertEqual(AP.segments(["vide"] * 5), [])

    def test_pas_d_echantillonnage_herite_de_la_voisine(self):
        chemin = os.path.join(self.tmp, "t.pdf")
        fabriquer(chemin, ["1"] * 10 + ["2"] * 10)
        an = AP.analyser(chemin, pas=2)
        self.assertEqual(an["pas"], 2)
        self.assertEqual(len(an["par_page"]), 20)
        self.assertEqual(an["segments"][-1]["disposition"], "2col")

    def test_profil_brouillon_est_un_profil_valide_et_honnete(self):
        chemin = os.path.join(self.tmp, "Mon Dictionnaire (2e éd.).pdf")
        fabriquer(chemin, ["1"] * 10 + ["2"] * 10)
        an = AP.analyser(chemin)
        prof = AP.profil_brouillon(an)
        self.assertEqual(prof["nom"], "brouillon_mon_dictionnaire_2e_ed")
        self.assertTrue(prof["brouillon"])
        self.assertEqual(prof["pages"], {"debut": 1, "fin": 0})            # début / fin NON devinés : pas mesurables sans lire les pages
        self.assertIn("DEUX colonnes", prof["mise_en_page"])
        self.assertIn("11-20", prof["mise_en_page"])
        self.assertIn("NON déterminé", prof["notes"])
        dest = os.path.join(self.tmp, "p.json")
        with open(dest, "w", encoding="utf-8") as f:
            json.dump(prof, f, ensure_ascii=False)
        self.assertEqual(PR.charger(dest)["nom"], prof["nom"])               # le chargeur de profils l'accepte

    def test_commande_ecrit_les_fichiers_sans_toucher_aux_profils(self):
        chemin = os.path.join(self.tmp, "livre.pdf")
        fabriquer(chemin, ["1"] * 6 + ["2"] * 6)
        avant = sorted(os.listdir(os.path.join(ICI, "profils")))
        sortie = os.path.join(self.tmp, "analyse")
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(AP.commande(chemin, sortie), 0)
        self.assertEqual(sorted(os.listdir(sortie)), ["brouillon_livre.json", "livre_analyse.json"])
        self.assertIn("DEUX colonnes", buf.getvalue())
        self.assertEqual(sorted(os.listdir(os.path.join(ICI, "profils"))), avant)

    def test_pdf_introuvable(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(AP.commande(os.path.join(self.tmp, "absent.pdf"), self.tmp), 2)
        self.assertIn("introuvable", err.getvalue())

    def test_option_du_moteur(self):
        from mujam import extraire_prenoms_llm as X
        chemin = os.path.join(self.tmp, "livre.pdf")
        fabriquer(chemin, ["1"] * 6)
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            code = X.main([chemin, "--analyser"])
        self.assertEqual(code, 0)
        self.assertIn("aucun modèle appelé", buf.getvalue())
        for f in ("livre_analyse.json", "brouillon_livre.json"):           # écrits dans analyse/ du projet : nettoyage
            with contextlib.suppress(OSError):
                os.remove(os.path.join(ICI, "analyse", f))


class TestVraisLivres(unittest.TestCase):
    def test_hareeri_une_colonne_puis_deux_colonnes(self):
        pdf = pdf_de("islamic-names-dictionary") or pdf_de("hareeri")
        if not pdf:
            self.skipTest("PDF de Hareeri introuvable (islamic-names-dictionary.pdf)")
        an = AP.analyser(pdf)
        seg = [(s["disposition"], s["debut"], s["fin"]) for s in an["segments"]]
        self.assertEqual(seg, [("1col", 1, 111), ("2col", 112, 237)])      # vérifié à l'image (p.130, 200) : noms coraniques / islamiques sur deux colonnes
        self.assertGreater(an["couche_texte"], 0.9)

    def test_geoffroy_scan_et_index_sur_deux_colonnes(self):
        pdf = pdf_de("lelivredesprenom")
        if not pdf:
            self.skipTest("PDF de Geoffroy introuvable (lelivredesprenom0000geof.pdf)")
        an = AP.analyser(pdf)
        self.assertLess(an["couche_texte"], 0.05)                          # scan sans texte intégré
        deux = [s for s in an["segments"] if s["disposition"] == "2col"]
        self.assertEqual([(s["debut"], s["fin"]) for s in deux], [(342, 438)])     # l'index (nom ... page) ; les entrées vont de la page 53 à 338


if __name__ == "__main__":
    unittest.main()
