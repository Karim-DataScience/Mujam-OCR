"""Tests de la couche DevOps / MLOps : ci/valider_projet.py et mlops/suivi_modeles.py. python -m unittest test_devops"""
import contextlib
import csv
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

from mujam.chemins import RACINE as RACINE
sys.path.insert(0, os.path.join(RACINE, "ci"))
sys.path.insert(0, os.path.join(RACINE, "mlops"))
import suivi_modeles as M  # noqa: E402
import valider_projet as V  # noqa: E402


def mini_depot(tmp: str) -> str:
    """Copie minimale du dépôt (code + profils + contrat) pour casser des choses sans toucher au vrai."""
    os.makedirs(os.path.join(tmp, "mujam"))
    for f in ("schema_sortie.py", "extraire_prenoms_llm.py"):
        shutil.copy(os.path.join(RACINE, "mujam", f), os.path.join(tmp, "mujam"))
    shutil.copytree(os.path.join(RACINE, "profils"), os.path.join(tmp, "profils"))
    os.makedirs(os.path.join(tmp, "ci"))
    shutil.copy(os.path.join(RACINE, "ci", "schema_attendu.json"), os.path.join(tmp, "ci"))
    return tmp


class TestValiderProjet(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_le_vrai_depot_est_valide(self):
        self.assertEqual(V.valider(RACINE), [])

    def test_changement_de_colonne_detecte(self):
        d = mini_depot(self.tmp)
        chemin = os.path.join(d, "ci", "schema_attendu.json")
        with open(chemin, encoding="utf-8") as f:
            att = json.load(f)
        att["noyau"] = att["noyau"][:-1]                                        # le code a « gagné » une colonne non déclarée
        with open(chemin, "w", encoding="utf-8") as f:
            json.dump(att, f)
        e = V.controler_contrat(d)
        self.assertEqual(len(e), 1)
        self.assertIn("noyau", e[0])

    def test_changement_de_version_de_schema_detecte(self):
        d = mini_depot(self.tmp)
        chemin = os.path.join(d, "ci", "schema_attendu.json")
        with open(chemin, encoding="utf-8") as f:
            att = json.load(f)
        att["version_schema"] = "0"
        with open(chemin, "w", encoding="utf-8") as f:
            json.dump(att, f)
        self.assertTrue(any("version_schema" in x for x in V.controler_contrat(d)))

    def test_profil_mal_nomme_ou_regex_invalide(self):
        d = mini_depot(self.tmp)
        with open(os.path.join(d, "profils", "faux.json"), "w", encoding="utf-8") as f:
            json.dump({"nom": "autre", "motifs_fichier": ["(non fermée"]}, f)
        e = V.controler_profils(d)
        self.assertTrue(any("« nom »" in x for x in e))
        self.assertTrue(any("motif_fichier invalide" in x for x in e))

    def test_drapeaux_informatifs_mal_formes(self):
        d = mini_depot(self.tmp)
        with open(os.path.join(d, "profils", "faux.json"), "w", encoding="utf-8") as f:
            json.dump({"nom": "faux", "drapeaux_informatifs": "sans_point_final"}, f)
        self.assertTrue(any("drapeaux_informatifs" in x for x in V.controler_profils(d)))

    def test_profil_json_illisible(self):
        d = mini_depot(self.tmp)
        with open(os.path.join(d, "profils", "casse.json"), "w", encoding="utf-8") as f:
            f.write("{pas du json")
        self.assertTrue(any("illisible" in x for x in V.controler_profils(d)))

    def test_release_version_et_note(self):
        d = mini_depot(self.tmp)
        v = V.version_du_code(d)
        self.assertRegex(v, r"^\d+\.\d+\.\d+$")
        self.assertTrue(any("ne correspond pas" in x for x in V.controler_version(d, "v0.0.1")))
        e = V.controler_version(d, "v" + v)                                     # bonne étiquette mais pas de note
        self.assertEqual(len(e), 1)
        self.assertIn("note de version absente", e[0])
        os.makedirs(os.path.join(d, "docs", "versions"))
        with open(os.path.join(d, "docs", "versions", f"extraction_prenoms_llm_v{v.replace('.', '_')}.md"), "w", encoding="utf-8") as f:
            f.write("# note")
        self.assertEqual(V.controler_version(d, "v" + v), [])


def rapport(ex="22/22", vo="35/35", duree=7.9, ok=True):
    ch = {"ok": ok, "duree_s": 12.0}
    m = {"chargement": ch}
    if ok:
        m["autotest_hybride"] = {"score": {"vedettes": "35/35", "parasites": 0, "arabe_exact": ex, "arabe_voyelles": vo, "arabe_sim_moy": 1.0},
                                 "duree_moy_s": duree, "tok_s_moy": 40.0}
        m["relecture"] = {"stats": {"cibles": 4, "corrigees": 3, "restantes": 1, "jetons_reflexion": 0, "duree_s": 9.5},
                          "avant": {"pct": 10.0}, "apres": {"pct": 2.5}}
    return {"version": "5.9.3", "date": "2026-12-08 10:00", "pdf": "x.pdf", "modeles": {"google/gemma-4-12b-qat": m, "autre/modele": dict(m)}, "chaine": []}


BASE = {"tolerances": {"ratio_baisse_max": 0.05, "duree_hausse_max_pct": 50},
        "modeles": {"google/gemma-4-12b-qat": {"autotest_hybride": {"arabe_exact": "22/22", "arabe_voyelles": "35/35", "duree_moy_s": 7.9}}}}


class TestSuiviModeles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_en_nombre(self):
        self.assertEqual(M.en_nombre("22/22"), 1.0)
        self.assertEqual(M.en_nombre("11/22"), 0.5)
        self.assertEqual(M.en_nombre("0.93"), 0.93)
        self.assertIsNone(M.en_nombre("0/0"))
        self.assertIsNone(M.en_nombre("abc"))
        self.assertIsNone(M.en_nombre(None))
        self.assertIsNone(M.en_nombre(True))

    def test_extraire_aplatit_le_rapport(self):
        L = M.extraire(rapport())
        cles = {(x["modele"], x["tache"], x["metrique"]) for x in L}
        self.assertIn(("google/gemma-4-12b-qat", "autotest_hybride", "arabe_exact"), cles)
        self.assertIn(("google/gemma-4-12b-qat", "relecture", "incoherents_apres_pct"), cles)
        self.assertIn(("autre/modele", "chargement", "ok"), cles)

    def test_version_du_projet_et_historique(self):
        self.assertRegex(M.version_du_projet(), r"^\d+\.\d+\.\d+$")
        h = os.path.join(self.tmp, "h.csv")
        r = rapport()
        M.ajouter_historique(h, r, M.extraire(r), "9.9.9")
        with open(h, encoding="utf-8", newline="") as f:
            lignes = list(csv.reader(f, delimiter=";"))
        self.assertEqual({x[1] for x in lignes[1:]}, {"9.9.9"})                # la version du projet, pas celle de comparer_modeles

    def test_historique_ajoute_sans_ecraser(self):
        h = os.path.join(self.tmp, "sous", "hist.csv")
        r = rapport()
        n = M.ajouter_historique(h, r, M.extraire(r))
        M.ajouter_historique(h, r, M.extraire(r))
        with open(h, encoding="utf-8", newline="") as f:
            lignes = list(csv.reader(f, delimiter=";"))
        self.assertEqual(lignes[0], M.ENTETE)
        self.assertEqual(len(lignes), 1 + 2 * n)                                # un seul en-tête, deux ajouts

    def test_porte_ok_sur_la_baseline_exacte(self):
        echecs, _ = M.verifier(M.extraire(rapport()), BASE)
        self.assertEqual(echecs, [])

    def test_porte_dans_la_tolerance(self):
        echecs, _ = M.verifier(M.extraire(rapport(ex="21/22", duree=10.0)), BASE)   # 0.955 >= 0.95 ; 10 <= 7.9*1.5
        self.assertEqual(echecs, [])

    def test_porte_echoue_sur_regression_arabe(self):
        echecs, _ = M.verifier(M.extraire(rapport(ex="17/22")), BASE)
        self.assertEqual(len(echecs), 1)
        self.assertIn("arabe_exact", echecs[0])

    def test_porte_echoue_sur_lenteur(self):
        echecs, _ = M.verifier(M.extraire(rapport(duree=20.0)), BASE)
        self.assertTrue(any("duree_moy_s" in x for x in echecs))

    def test_chargement_echoue_d_un_modele_de_la_baseline(self):
        echecs, _ = M.verifier(M.extraire(rapport(ok=False)), BASE)
        self.assertTrue(any("chargement a échoué" in x for x in echecs))

    def test_modele_hors_baseline_n_est_jamais_juge(self):
        r = rapport()
        del r["modeles"]["google/gemma-4-12b-qat"]
        r["modeles"]["autre/modele"]["autotest_hybride"]["score"]["arabe_exact"] = "1/22"
        echecs, notes = M.verifier(M.extraire(r), BASE)
        self.assertEqual(echecs, [])
        self.assertTrue(any("absent du rapport" in n for n in notes))

    def test_metrique_absente_est_un_echec(self):
        r = rapport()
        del r["modeles"]["google/gemma-4-12b-qat"]["autotest_hybride"]["score"]["arabe_voyelles"]
        echecs, _ = M.verifier(M.extraire(r), BASE)
        self.assertTrue(any("absente" in x for x in echecs))

    def test_cli_codes_de_sortie(self):
        for r, attendu in ((rapport(), 0), (rapport(ex="5/22"), 1)):
            p = os.path.join(self.tmp, "r.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump(r, f)
            b = os.path.join(self.tmp, "b.json")
            with open(b, "w", encoding="utf-8") as f:
                json.dump(BASE, f)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(M.main([p, "--baseline", b, "--sans-historique"]), attendu)
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"modeles": {}}, f)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(M.main([p, "--sans-historique"]), 1)               # rapport vide = échec, pas un faux succès

    def test_baseline_du_depot_lisible(self):
        with open(os.path.join(RACINE, "mlops", "baseline.json"), encoding="utf-8") as f:
            b = json.load(f)
        self.assertIn("google/gemma-4-12b-qat", b["modeles"])


if __name__ == "__main__":
    unittest.main()
