"""Recherche du PDF (--profil) et message d'erreur explicite. python -m unittest test_pdf_introuvable"""
import contextlib
import io
import os
import shutil
import tempfile
import unittest
from unittest import mock

import isolation_tests  # noqa: F401  (config de l'utilisateur ignorée, voir isolation_tests.py)
import extraire_prenoms_llm as X

ABDUR = "A-Dictionary-of-Muslim-Names_by_Professor-Abdur-Rahman (1).pdf"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.ancien = os.getcwd()
        for nom in (ABDUR, "dictionaryofmusl0000haki_1.pdf", "TREASURY OF MUSLIM NAMES.pdf", "IslamicNamesByShaykhImaranAshrafUsmani.pdf"):
            open(os.path.join(self.tmp, nom), "wb").close()
        os.chdir(self.tmp)
        # isolation : pdfs_du_dossier() cherche aussi à côté du script ; si de vrais PDF sont à la racine du projet, ils fausseraient ces tests
        self._fichier = mock.patch.object(X, "__file__", os.path.join(self.tmp, "extraire_prenoms_llm.py"))
        self._fichier.start()
        # isolation : le prenoms_config.json de l'utilisateur (profil / PDF mémorisés) ne doit pas influencer ces tests
        self._config = mock.patch.object(X, "CONFIG_DEFAUT", os.path.join(self.tmp, "config_absente.json"))
        self._config.start()

    def tearDown(self):
        self._config.stop()
        self._fichier.stop()
        os.chdir(self.ancien)
        X.reinitialiser_profil()
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestTrouverPdf(Base):
    def test_profil_trouve_son_pdf_avec_espaces_et_parentheses(self):
        r = X.trouver_pdf("<pdf Abdur Rahman>", "abdur_rahman_dictionary_of_muslim_names")
        self.assertEqual(os.path.basename(r), ABDUR)

    def test_autres_profils(self):
        self.assertEqual(os.path.basename(X.trouver_pdf("", "hakim_dictionary_of_muslim_names")), "dictionaryofmusl0000haki_1.pdf")
        self.assertEqual(os.path.basename(X.trouver_pdf("", "treasury_of_muslim_names")), "TREASURY OF MUSLIM NAMES.pdf")

    def test_profil_explicite_remplace_le_pdf_d_un_autre_livre(self):
        """Cas réel (18 nov. 2026) : prenoms_config.json mémorisait TREASURY ; `--profil abdur_rahman…` a utilisé ce PDF-là : 155 blocs « non lus »."""
        r = X.trouver_pdf("TREASURY OF MUSLIM NAMES.pdf", "abdur_rahman_dictionary_of_muslim_names")
        self.assertEqual(os.path.basename(r), ABDUR)

    def test_pdf_conforme_au_profil_conserve(self):
        self.assertEqual(X.trouver_pdf(ABDUR, "abdur_rahman_dictionary_of_muslim_names"), ABDUR)

    def test_sans_profil_un_fichier_existant_est_conserve(self):
        self.assertEqual(X.trouver_pdf("TREASURY OF MUSLIM NAMES.pdf"), "TREASURY OF MUSLIM NAMES.pdf")

    def test_incoherence_sans_candidat_avertit_et_garde_le_fichier(self):
        with mock.patch.object(X, "log") as lg:
            r = X.trouver_pdf("TREASURY OF MUSLIM NAMES.pdf", "haddadou_prenoms_amazighs")            # aucun PDF Haddadou dans le dossier
        self.assertEqual(r, "TREASURY OF MUSLIM NAMES.pdf")
        self.assertTrue(any("ne ressemble pas au profil" in c.args[0] for c in lg.call_args_list))

    def test_cfg_avec_profil_applique_la_meme_regle_que_la_ligne_de_commande(self):
        """La TUI passe par cfg_avec_profil : son champ PDF (ancien livre) ne doit pas l'emporter sur le profil choisi."""
        a = X.valeurs_effectives(os.path.join(tempfile.gettempdir(), "prenoms_aucune_config.json"))
        a.update({"pdf": "TREASURY OF MUSLIM NAMES.pdf", "profil": "abdur_rahman_dictionary_of_muslim_names", "sortie": os.path.join(self.tmp, "s")})
        import argparse
        cfg, profil = X.cfg_avec_profil(argparse.Namespace(**a), [])
        self.assertEqual(os.path.basename(cfg.pdf), ABDUR)
        a.update({"pdf": "TREASURY OF MUSLIM NAMES.pdf", "profil": ""})                                  # profil non explicite : détecté d'après le PDF, inchangé
        cfg, profil = X.cfg_avec_profil(argparse.Namespace(**a), [])
        self.assertEqual((os.path.basename(cfg.pdf), profil["nom"]), ("TREASURY OF MUSLIM NAMES.pdf", "treasury_of_muslim_names"))

    def test_plusieurs_pdf_pour_un_profil_ne_choisit_pas(self):
        open(os.path.join(self.tmp, "abdur-autre-edition.pdf"), "wb").close()
        self.assertEqual(X.trouver_pdf("x.pdf", "abdur_rahman_dictionary_of_muslim_names"), "x.pdf")

    def test_profil_sans_pdf_ni_profil_connu(self):
        self.assertEqual(X.trouver_pdf("x.pdf", "haddadou_prenoms_amazighs"), "x.pdf")
        self.assertEqual(X.trouver_pdf("x.pdf", "profil_inexistant"), "x.pdf")
        self.assertEqual(X.trouver_pdf("x.pdf"), "x.pdf")                      # plusieurs PDF, aucun « prenom » : pas de devinette


class TestMessage(Base):
    def test_exemple_recopie(self):
        m = X.aide_pdf_introuvable("<pdf Abdur Rahman>")
        self.assertIn("exemple", m)
        self.assertIn(ABDUR, m)
        self.assertIn("abdur_rahman_dictionary_of_muslim_names", m)            # profil reconnu pour chaque PDF présent
        self.assertIn("--profil", m)

    def test_espaces_non_proteges(self):
        m = X.aide_pdf_introuvable("A-Dictionary-of-Muslim-Names_by_Professor-Abdur-Rahman")
        self.assertIn("GUILLEMETS", m)
        self.assertNotIn("exemple", m)

    def test_cli_erreur_explicite(self):
        err = io.StringIO()
        with mock.patch.object(X.sys, "argv", ["x", "<pdf Abdur Rahman>", "--completer-arabe", "--sortie", self.tmp]), \
                contextlib.redirect_stderr(err), self.assertRaises(SystemExit):
            X.main()
        self.assertIn("remplace-le", err.getvalue())

    def test_cli_profil_trouve_le_pdf(self):
        vus = {}

        def faux(cfg):
            vus["pdf"] = cfg.pdf
            return {"adoptes": 0, "refuses": 0, "pages": 0, "blocs_vides": 0, "non_lus": 0, "pages_douteuses": 0, "requetes": 0, "duree_s": 0}
        with mock.patch.object(X.sys, "argv", ["x", "--profil", "abdur_rahman_dictionary_of_muslim_names", "--completer-arabe", "--sortie", self.tmp]), \
                mock.patch.object(X, "completer_arabe", side_effect=faux), mock.patch.object(X, "run_pipeline", return_value=([], [], [])), \
                contextlib.suppress(SystemExit):
            X.main()
        self.assertEqual(os.path.basename(vus.get("pdf", "")), ABDUR)


class TestCacheAbsent(Base):
    def test_sans_cache_la_passe_s_arrete_et_n_exporte_rien(self):
        sortie = os.path.join(self.tmp, "sortie_vide")
        with mock.patch.object(X.sys, "argv", ["x", "--profil", "abdur_rahman_dictionary_of_muslim_names", "--completer-arabe", "--sortie", sortie]), \
                mock.patch.object(X, "resoudre_modele") as modele, self.assertRaises(SystemExit) as e:
            X.main()
        self.assertEqual(e.exception.code, 2)
        modele.assert_not_called()                                              # LM Studio n'est même pas sollicité
        self.assertFalse(os.path.exists(os.path.join(sortie, "prenoms_arabes.csv")))
        self.assertFalse(os.path.exists(os.path.join(sortie, "passe_arabe_stats.json")))

    def test_stats_cache_absent(self):
        cfg = X.Config(sortie=os.path.join(self.tmp, "s"), pdf="x.pdf", pages=[7, 8])
        st = X.completer_arabe(cfg)
        self.assertTrue(st["cache_absent"])
        self.assertEqual(st["requetes"], 0)


class TestProfilMemorise(Base):
    """Cas réel (8 déc. 2026) : prenoms_config.json mémorisait le profil Treasury ; tout PDF donné en ligne de commande (comparer_modeles, relectures)
    était remplacé par celui de Treasury. Un profil mémorisé n'est pas un --profil explicite."""

    def config(self):
        chemin = os.path.join(self.tmp, "cfg.json")
        with open(chemin, "w", encoding="utf-8") as f:
            f.write('{"profil": "treasury_of_muslim_names", "pdf": "TREASURY OF MUSLIM NAMES.pdf"}')
        return chemin

    def lancer(self, *args):
        tampon = io.StringIO()
        with contextlib.redirect_stdout(tampon), mock.patch.object(X, "resoudre_modele"), self.assertRaises(SystemExit):
            X.main(["--config", self.config(), *args, "--completer-arabe", "--sortie", os.path.join(self.tmp, "sortie_vide")])
        return tampon.getvalue()

    def test_pdf_en_ligne_de_commande_l_emporte_sur_le_profil_memorise(self):
        sortie = self.lancer(ABDUR)
        self.assertIn("profil : abdur_rahman_dictionary_of_muslim_names", sortie)
        self.assertNotIn("profil : treasury_of_muslim_names", sortie)
        self.assertIn("mémorisé dans cfg.json ignoré", sortie)                    # l'utilisateur est prévenu, pas surpris

    def test_profil_explicite_en_ligne_de_commande_reste_prioritaire(self):
        sortie = self.lancer(ABDUR, "--profil", "hakim_dictionary_of_muslim_names")
        self.assertIn("profil : hakim_dictionary_of_muslim_names", sortie)

    def test_sans_pdf_en_ligne_de_commande_le_profil_memorise_reste_utilise(self):
        sortie = self.lancer()
        self.assertIn("profil : treasury_of_muslim_names", sortie)               # usage de la TUI et des commandes sans PDF : inchangé
        self.assertNotIn("ignoré", sortie)


class TestExportSansCache(Base):
    def test_export_sans_cache_echoue_sans_rien_creer(self):
        sortie = os.path.join(self.tmp, "sortie_inexistante")
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = X.main(["--export", "--profil", "hakim_dictionary_of_muslim_names", "--sortie", sortie])
        self.assertEqual(code, 2)
        self.assertIn("aucun cache", err.getvalue())
        self.assertFalse(os.path.exists(sortie))                                  # ni dossier, ni journal, ni CSV vides qui fausseraient --fusionner


if __name__ == "__main__":
    unittest.main()
