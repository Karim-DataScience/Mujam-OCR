"""Tests de comparer_modeles.py sans LM Studio : un exécuteur factice enregistre les commandes et fabrique les fichiers de résultats."""
import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

import isolation_tests  # noqa: F401  (config de l'utilisateur ignorée, voir isolation_tests.py)
import comparer_modeles as C


class FauxExecuteur(C.Executeur):
    def __init__(self):
        super().__init__(simuler=False)
        self.charge_api = None            # ce que « l'API de LM Studio » répond sur le modèle chargé (None = rien de chargé / injoignable)
        self.locaux = [{"modelKey": "google/gemma-4-12b-qat", "type": "llm"}, {"modelKey": "prism-ml/bonsai-27b", "type": "llm"},
                       {"modelKey": "ornith-1.0-9b", "type": "llm"}]
        self.delais = []                  # timeout passé à chaque commande

    def lire_charge(self, url, cle):
        return self.charge_api

    def lancer(self, cmd, sortie_fichier=None, timeout=None):
        self.historique.append(cmd)
        self.delais.append((cmd[1:2], timeout))
        if "--autotest" in cmd:
            sortie = cmd[cmd.index("--sortie") + 1]
            os.makedirs(os.path.join(sortie, "autotest"), exist_ok=True)
            with open(os.path.join(sortie, "autotest", "score.json"), "w", encoding="utf-8") as f:
                json.dump({"modele": cmd[cmd.index("--modele") + 1], "score": {"vedettes": "35/35", "parasites": 0, "genre": "35/35", "arabe_exact": "13/22"},
                           "duree_moy_s": 8.0, "tok_s_moy": 50.0}, f)
        if "--relire-arabe" in cmd:
            sortie = cmd[cmd.index("--sortie") + 1]
            with open(os.path.join(sortie, "relecture_stats.json"), "w", encoding="utf-8") as f:
                json.dump({"cibles": 10, "corrigees": 4, "restantes": 6, "jetons_reflexion": 1234, "duree_s": 99.0}, f)
        if cmd[1:2] == ["ps"]:
            return 0, "bonsai-27b gemma-4-12b-qat ornith-1.0-9b"
        if cmd[1:3] == ["ls", "--json"]:
            return 0, json.dumps(self.locaux)
        return 0, ""

    def attendre(self, s):
        pass


class TestComparerModeles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cache = os.path.join(self.tmp, "sortie_llm")
        os.makedirs(os.path.join(self.cache, "cache"))
        with open(os.path.join(self.cache, "cache", "p058.json"), "w", encoding="utf-8") as f:
            json.dump({"entrees": [{"prenoms": [{"arabe": "يَقُوب", "orthographes": ["Yaqoub"], "genre": "MASCULIN"}],
                                    "description": "Ya'qūb (Jacob) : fils d'Ishâq, petit-fils d'Ibrâhîm."}]}, f, ensure_ascii=False)
        self.pdf = os.path.join(self.tmp, "lelivredesprenom0000geof.pdf")
        open(self.pdf, "wb").close()

    def test_syntaxe_des_modeles(self):
        self.assertEqual(C.lire_modele("a/b", 16384), {"nom": "a/b", "ctx": 16384, "gpu": "max", "parallel": 1})
        self.assertEqual(C.lire_modele("a/b@8192#0.6", 16384)["ctx"], 8192)
        self.assertEqual(C.lire_modele("a/b@8192#0.6", 16384)["gpu"], "0.6")
        with self.assertRaises(ValueError):
            C.lire_modele("a b@x", 16384)

    def test_commande_de_chargement(self):
        cmd = C.commande_chargement("lms", C.lire_modele("m@4096#off", 1), "cle/m")
        self.assertEqual(cmd, ["lms", "load", "cle/m", "--context-length", "4096", "--parallel", "1", "--gpu", "off", "--identifier", "m", "-y"])

    def test_sequence_complete_et_rapport(self):
        ex = FauxExecuteur()
        argv = [self.pdf, "--modeles", "prism-ml/bonsai-27b,google/gemma-4-12b-qat@12288", "--cache", self.cache, "--chainer",
                "--sortie", os.path.join(self.tmp, "cmp"), "--lms", "lms"]
        with mock.patch.object(C, "serveur_pret", return_value=True):
            self.assertEqual(C.main(argv, ex), 0)
        verbes = [c[1] for c in ex.historique if c[0] == "lms"]
        # chaque chargement est précédé d'un déchargement complet ; tout est déchargé à la fin
        for i, v in enumerate(verbes):
            if v == "load":
                self.assertIn("unload", verbes[:i])
        loads = [c for c in ex.historique if c[0] == "lms" and c[1] == "load"]
        self.assertEqual(loads[1][loads[1].index("--context-length") + 1], "12288")
        self.assertEqual(verbes[-1], "unload")
        with open(os.path.join(self.tmp, "cmp", "comparaison_modeles.json"), encoding="utf-8") as f:
            rapport = json.load(f)
        self.assertEqual(set(rapport["modeles"]), {"prism-ml/bonsai-27b", "google/gemma-4-12b-qat"})
        self.assertEqual(rapport["modeles"]["prism-ml/bonsai-27b"]["relecture"]["stats"]["corrigees"], 4)
        self.assertEqual(len(rapport["chaine"]), 2)
        self.assertEqual(rapport["chaine_avant"]["incoherentes"], 1)           # يَقُوب est incohérent avec Ya'qūb
        with open(os.path.join(self.tmp, "cmp", "comparaison_modeles.md"), encoding="utf-8") as f:
            md = f.read()
        self.assertIn("| prism-ml/bonsai-27b |", md)
        self.assertIn("35/35", md)
        self.assertIn("## Chaîne", md)
        with open(os.path.join(self.cache, "cache", "p058.json"), encoding="utf-8") as f:   # le cache source n'est jamais modifié
            self.assertEqual(json.load(f)["entrees"][0]["prenoms"][0]["arabe"], "يَقُوب")

    def test_echec_de_chargement_n_arrete_pas_les_autres(self):
        ex = FauxExecuteur()
        base = ex.lancer

        def lancer(cmd, sortie_fichier=None, timeout=None):
            if cmd[1:2] == ["load"] and "ornith" in cmd[2]:
                ex.historique.append(cmd)
                return 1, "mémoire insuffisante"
            return base(cmd, sortie_fichier, timeout)
        ex.lancer = lancer
        argv = [self.pdf, "--modeles", "ornith-1.0-9b,prism-ml/bonsai-27b", "--taches", "autotest", "--sortie", os.path.join(self.tmp, "cmp"), "--lms", "lms"]
        with mock.patch.object(C, "serveur_pret", return_value=True):
            C.main(argv, ex)
        with open(os.path.join(self.tmp, "cmp", "comparaison_modeles.json"), encoding="utf-8") as f:
            rapport = json.load(f)
        self.assertFalse(rapport["modeles"]["ornith-1.0-9b"]["chargement"]["ok"])
        self.assertTrue(rapport["modeles"]["prism-ml/bonsai-27b"]["chargement"]["ok"])
        with open(os.path.join(self.tmp, "cmp", "comparaison_modeles.md"), encoding="utf-8") as f:
            md = f.read()
        self.assertIn("ÉCHEC", md)
        self.assertIn("mémoire insuffisante", md)                                    # la cause de l'échec est dans le rapport, pas seulement « ÉCHEC »


class TestChargementRobuste(unittest.TestCase):
    """Chargement des modèles : nom vérifié, délai réglable, délai dépassé mais modèle chargé, contexte réduit, VRAM."""

    def charger(self, ex, nom="google/gemma-4-12b-qat", delai=900, vram=12.0):
        return C.charger(ex, "lms", C.lire_modele(nom, 16384), "http://localhost:1234", delai, vram)

    def test_modele_inconnu_echoue_vite_sans_rien_charger_ni_decharger(self):
        ex = FauxExecuteur()
        r = self.charger(ex, "Melaraby/modele_qui_n_existe_pas")
        self.assertFalse(r["ok"])
        self.assertIn("introuvable parmi les modèles téléchargés", r["message"])
        self.assertIn("google/gemma-4-12b-qat", r["message"])                   # propose les clés disponibles
        verbes = [c[1] for c in ex.historique if c[0] == "lms"]
        self.assertNotIn("load", verbes)
        self.assertNotIn("unload", verbes)                                      # on ne décharge pas le modèle en cours pour rien

    def test_cle_sans_editeur_trouvee_par_son_nom_court(self):
        ex = FauxExecuteur()
        ex.locaux.append({"modelKey": "qwen_vlm_arabic_ocr", "type": "llm"})
        r = self.charger(ex, "Melaraby/qwen_vlm_arabic_ocr")
        self.assertTrue(r["ok"])
        self.assertEqual(r["cle"], "qwen_vlm_arabic_ocr")

    def test_delai_de_chargement_reglable(self):
        ex = FauxExecuteur()
        self.charger(ex, delai=1800)
        self.assertEqual([d for v, d in ex.delais if v == ["load"]], [1800])

    def test_delai_depasse_mais_modele_charge_est_accepte_avec_alerte(self):
        ex = FauxExecuteur()
        base = ex.lancer
        ex.lancer = lambda cmd, sortie_fichier=None, timeout=None: (124, "délai dépassé") if cmd[1:2] == ["load"] else base(cmd, sortie_fichier, timeout)
        ex.charge_api = {"ctx": 16384, "parallel": 1}
        r = self.charger(ex)
        self.assertTrue(r["ok"])
        self.assertTrue(any("a dépassé" in a for a in r["avertissements"]))

    def test_delai_depasse_et_rien_de_charge_est_un_echec_explicite(self):
        ex = FauxExecuteur()
        base = ex.lancer
        ex.lancer = lambda cmd, sortie_fichier=None, timeout=None: (124, "délai dépassé") if cmd[1:2] == ["load"] else base(cmd, sortie_fichier, timeout)
        r = self.charger(ex)
        self.assertFalse(r["ok"])
        self.assertIn("--delai-chargement", r["message"])

    def test_contexte_reduit_et_parallelisme_signales(self):
        ex = FauxExecuteur()
        ex.charge_api = {"ctx": 8192, "parallel": 4}
        r = self.charger(ex)
        self.assertTrue(r["ok"])
        texte = " ".join(r["avertissements"])
        self.assertIn("8192 < 16384", texte)
        self.assertIn("simultanées chargées : 4", texte)

    def test_modele_trop_gros_pour_la_vram_est_signale(self):
        ex = FauxExecuteur()
        ex.locaux = [{"modelKey": "google/gemma-4-12b", "type": "llm", "sizeBytes": 12844837966}]
        r = self.charger(ex, "google/gemma-4-12b")
        self.assertTrue(r["ok"])
        self.assertTrue(any("12.8 Go pour 12 Go de VRAM" in a for a in r["avertissements"]))
        ex2 = FauxExecuteur()
        ex2.locaux = [{"modelKey": "qwen/qwen3-vl-2b", "type": "llm", "sizeBytes": 1926983153}]
        self.assertEqual(self.charger(ex2, "qwen/qwen3-vl-2b")["avertissements"], [])

    def test_lister(self):
        import contextlib
        import io
        ex = FauxExecuteur()
        ex.locaux = [{"modelKey": "qwen_vlm_arabic_ocr", "type": "llm", "sizeBytes": 8890611936},
                     {"modelKey": "google/gemma-4-12b", "type": "llm", "sizeBytes": 12844837966}]
        tampon = io.StringIO()
        with contextlib.redirect_stdout(tampon):
            code = C.main(["--lister", "--lms", "lms"], ex)
        self.assertEqual(code, 0)
        sortie = tampon.getvalue()
        self.assertRegex(sortie, r"qwen_vlm_arabic_ocr\s+llm\s+8\.9G\s+oui")
        self.assertRegex(sortie, r"google/gemma-4-12b\s+llm\s+12\.8G\s+NON")

    def test_options_par_defaut(self):
        a = C.creer_parser().parse_args([])
        self.assertEqual((a.delai_chargement, a.vram_go, a.lister), (900, 12.0, False))

    def test_executeur_reel_code_sortie_et_delai(self):
        import sys
        ex = C.Executeur()
        code, out = ex.lancer([sys.executable, "-c", "print('bonjour')"], timeout=30)
        self.assertEqual((code, out.strip()), (0, "bonjour"))
        code, out = ex.lancer([sys.executable, "-c", "import time; time.sleep(30)"], timeout=1)
        self.assertEqual((code, out), (124, "délai dépassé"))
        self.assertEqual(ex.lancer(["commande_qui_n_existe_pas_xyz"])[0], 127)

    def test_executeur_reel_affiche_la_progression_des_longues_attentes(self):
        import contextlib
        import io
        import sys
        ex = C.Executeur()
        tampon = io.StringIO()
        with mock.patch.object(C.subprocess, "Popen", wraps=C.subprocess.Popen) as popen, contextlib.redirect_stdout(tampon):
            code, _ = ex.lancer([sys.executable, "-c", "print(1)"], timeout=60)      # attente > 20 s : lecture par pas de 15 s
        self.assertEqual(code, 0)
        self.assertTrue(popen.called)


class TestTrouverPdf(unittest.TestCase):
    def test_pdf_inexistant_remplace_par_le_pdf_du_dossier(self):
        import extraire_prenoms_llm as X
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        open(os.path.join(tmp, "lelivredesprenom0000geof.pdf"), "wb").close()
        ancien = os.getcwd()
        os.chdir(tmp)
        self.addCleanup(os.chdir, ancien)
        # isolation : trouver_pdf cherche aussi à côté du script ; un vrai PDF de Geoffroy à la racine du projet fausserait le test
        with mock.patch.object(X, "log"), mock.patch.object(X, "__file__", os.path.join(tmp, "extraire_prenoms_llm.py")):
            self.assertTrue(X.trouver_pdf("livre.pdf").endswith("lelivredesprenom0000geof.pdf"))
            self.assertEqual(X.trouver_pdf("lelivredesprenom0000geof.pdf"), "lelivredesprenom0000geof.pdf")


class TestAutotestSurLeBonLivre(unittest.TestCase):
    """L'autotest n'a de sens que sur le Livre des prénoms arabes : contrôle AVANT tout chargement, profil forcé, échec visible dans le rapport."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.sortie = os.path.join(self.tmp, "cmp")
        import extraire_prenoms_llm as X
        ancien = os.getcwd()
        os.chdir(self.tmp)                                                          # isolation : ni le dossier courant ni celui du script ne contiennent de vrais PDF
        self.addCleanup(os.chdir, ancien)
        patch = mock.patch.object(X, "__file__", os.path.join(self.tmp, "extraire_prenoms_llm.py"))
        patch.start()
        self.addCleanup(patch.stop)

    def pdf(self, nom):
        chemin = os.path.join(self.tmp, nom)
        open(chemin, "wb").close()
        return chemin

    def lancer(self, pdf, ex):
        with mock.patch.object(C, "serveur_pret", return_value=True):
            C.main([pdf, "--modeles", "google/gemma-4-12b-qat", "--taches", "autotest", "--sortie", self.sortie, "--lms", "lms"], ex)

    def charges(self, ex):
        return [c for c in ex.historique if c[1:2] == ["load"]]

    def test_pdf_introuvable_rien_n_est_charge(self):
        ex = FauxExecuteur()
        err = io.StringIO()
        with contextlib.redirect_stderr(err), mock.patch.object(C, "serveur_pret", return_value=True):
            code = C.main([os.path.join(self.tmp, "lelivredesprenom0000geof.pdf"), "--modeles", "google/gemma-4-12b-qat", "--taches", "autotest",
                           "--sortie", self.sortie, "--lms", "lms"], ex)
        self.assertEqual(code, 2)
        self.assertIn("PDF introuvable", err.getvalue())
        self.assertEqual(self.charges(ex), [])

    def test_autre_livre_refuse_rien_n_est_charge(self):
        ex = FauxExecuteur()
        with self.assertRaises(SystemExit) as cm:
            self.lancer(self.pdf("dictionaryofmusl0000haki_1.pdf"), ex)
        self.assertIn("n'est pas le Livre des prénoms arabes", str(cm.exception))
        self.assertEqual(self.charges(ex), [])

    def test_le_profil_de_geoffroy_est_impose_au_moteur(self):
        ex = FauxExecuteur()
        self.lancer(self.pdf("lelivredesprenom0000geof.pdf"), ex)
        cmd = [c for c in ex.historique if "--autotest" in c][0]
        self.assertEqual(cmd[cmd.index("--profil") + 1], C.PROFIL_AUTOTEST)

    def test_un_echec_de_l_autotest_est_lisible_dans_le_rapport(self):
        ex = FauxExecuteur()
        base = ex.lancer

        def lancer(cmd, sortie_fichier=None, timeout=None):
            if "--autotest" in cmd:
                ex.historique.append(cmd)
                with open(sortie_fichier, "w", encoding="utf-8") as f:
                    f.write("[    0.1s] profil : x\n[    0.3s] ERREUR : le modèle ne répond pas | au format attendu\n")
                return 2, ""
            return base(cmd, sortie_fichier, timeout)
        ex.lancer = lancer
        self.lancer(self.pdf("lelivredesprenom0000geof.pdf"), ex)
        with open(os.path.join(self.sortie, "comparaison_modeles.md"), encoding="utf-8") as f:
            md = f.read()
        self.assertIn("ÉCHEC (code 2)", md)
        self.assertIn("le modèle ne répond pas / au format attendu", md)          # le « | » est neutralisé pour ne pas casser le tableau



class FauxExecuteurCibles(FauxExecuteur):
    """Comme FauxExecuteur ; en plus `--completer-arabe` écrit passe_arabe.csv comme le moteur : une ligne par bloc VIDE de la copie du cache,
    avec la lecture prévue dans `self.lectures` {nom latin: arabe} (nom absent -> bloc non lu)."""

    def __init__(self, lectures):
        super().__init__()
        self.lectures = lectures

    def lancer(self, cmd, sortie_fichier=None, timeout=None):
        r = super().lancer(cmd, sortie_fichier, timeout)
        if "--completer-arabe" in cmd:
            sortie = cmd[cmd.index("--sortie") + 1]
            lignes = ["page;entree;bloc;nom;arabe;cout;decision;indice"]
            for nom_f in sorted(os.listdir(os.path.join(sortie, "cache"))):
                page = int(nom_f[1:4])
                with open(os.path.join(sortie, "cache", nom_f), encoding="utf-8") as f:
                    d = json.load(f)
                for i, e in enumerate(d["entrees"], 1):
                    for j, b in enumerate(e["prenoms"], 1):
                        nom = b["orthographes"][0]
                        if not b.get("arabe") and nom in self.lectures:
                            lignes.append(f"{page};{i};{j};{nom};{self.lectures[nom]};0.1;adoptée;")
            with open(os.path.join(sortie, "passe_arabe.csv"), "w", encoding="utf-8-sig") as f:
                f.write("\n".join(lignes) + "\n")
            with open(os.path.join(sortie, "passe_arabe_stats.json"), "w", encoding="utf-8") as f:
                json.dump({"pages": 1, "requetes": 1}, f)
        return r


class TestCibles(unittest.TestCase):
    """Tâche « cibles » : relecture d'arabe sur des mots dont la bonne lecture est connue (vérité terrain), sans filtre du vérificateur."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cache = os.path.join(self.tmp, "sortie_abdur")
        os.makedirs(os.path.join(self.cache, "cache"))

        def bloc(nom, arabe):
            return {"orthographes": [nom], "arabe": arabe, "genre": "MASCULIN", "valide": True}
        pages = {8: [bloc("Abd-ul-Ahad", "عبد الاحد"), bloc("Ahmad", "احمد"), bloc("Abdul Qadir", "عبد القادر"), bloc("Abdul Qadir", "عبد القادر"), bloc("Zaid", "زيد")],
                 17: [bloc("Salim", "سالم")]}
        for p, blocs in pages.items():
            d = {"entrees": [{"prenoms": [b], "description": "x"} for b in blocs], "passe_arabe_faite": True}
            with open(os.path.join(self.cache, "cache", f"p{p:03d}.json"), "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False)
        self.verite = os.path.join(self.tmp, "verite.json")
        lect = [
            {"page": 8, "entree": 1, "nom": "Abd-ul-Ahad", "arabe": "عبد الأحد", "juste": True, "erreur": ""},
            {"page": 8, "entree": 2, "nom": "Ahmad", "arabe": "أحمد", "juste": True, "erreur": ""},
            {"page": 8, "entree": 3, "nom": "Abdul Qadir", "arabe": "عبد القادر", "juste": True, "erreur": ""},
            {"page": 8, "entree": 4, "nom": "Abdul Qadir", "arabe": "عبد القدير", "juste": False, "erreur": "faux"},
            {"page": 17, "entree": 1, "nom": "Inconnu", "arabe": "غير", "juste": True, "erreur": ""},
            {"page": 99, "entree": 1, "nom": "Salim", "arabe": "سالم", "juste": True, "erreur": ""},
        ]
        with open(self.verite, "w", encoding="utf-8") as f:
            json.dump({"lectures": lect}, f, ensure_ascii=False)

    def test_normalisation(self):
        self.assertEqual(C.cle_nom("Abd-ul-Ahad"), "abdulahad")
        self.assertEqual(C.norm_arabe("عَبْدُ الأَحَد"), C.norm_arabe("عبد الاحد"))      # voyelles, alef-hamza et espaces ignorés
        self.assertEqual(C.norm_arabe("مَسْئُول"), C.norm_arabe("مسيول"))               # hamza sur ya = ya

    def test_ya_et_kaf_persans_sont_les_memes_lettres(self):
        """Mesure réelle du 12 déc. : « بختیار » (ی persan) jugé faux face à « بختيار » ; 9 faux échecs de gemma sur 12."""
        self.assertEqual(C.norm_arabe("بختیار"), C.norm_arabe("بختيار"))
        self.assertEqual(C.norm_arabe("ضحی"), C.norm_arabe("ضحى"))
        self.assertEqual(C.norm_arabe("کامل"), C.norm_arabe("كامل"))

    def test_appariement_dans_l_ordre_et_absentes(self):
        ok, ko = C.apparier_cibles(C.charger_cibles(self.verite), self.cache)
        self.assertEqual([(c["nom"], c["pos"]) for c in ok], [("Abd-ul-Ahad", (1, 1)), ("Ahmad", (2, 1)), ("Abdul Qadir", (3, 1)), ("Abdul Qadir", (4, 1))])
        raisons = {c["page"]: c["raison"] for c in ko}
        self.assertIn("nom introuvable", raisons[17])
        self.assertIn("page absente", raisons[99])

    def test_page_lue_en_hybride_n_est_pas_une_cible(self):
        chemin = os.path.join(self.cache, "cache", "p008.json")
        with open(chemin, encoding="utf-8") as f:
            d = json.load(f)
        d["methode"] = "hybride"
        with open(chemin, "w", encoding="utf-8") as f:
            json.dump(d, f)
        ok, ko = C.apparier_cibles(C.charger_cibles(self.verite), self.cache)
        self.assertEqual(ok, [])
        self.assertTrue(any("hybride" in c["raison"] for c in ko))

    def test_preparation_vide_l_arabe_cible_sans_toucher_la_source(self):
        ok, _ = C.apparier_cibles(C.charger_cibles(self.verite), self.cache)
        dest = os.path.join(self.tmp, "copie")
        self.assertEqual(C.preparer_cache_cibles(self.cache, dest, ok), [8])
        with open(os.path.join(dest, "cache", "p008.json"), encoding="utf-8") as f:
            d = json.load(f)
        arabes = [e["prenoms"][0]["arabe"] for e in d["entrees"]]
        self.assertEqual(arabes, ["", "", "", "", "زيد"])                 # les 4 cibles vidées, le 5e bloc (non ciblé) garde son arabe
        self.assertNotIn("valide", d["entrees"][0]["prenoms"][0])
        self.assertNotIn("passe_arabe_faite", d)
        with open(os.path.join(self.cache, "cache", "p008.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["entrees"][0]["prenoms"][0]["arabe"], "عبد الاحد")

    def test_notation(self):
        ok, _ = C.apparier_cibles(C.charger_cibles(self.verite), self.cache)
        dest = os.path.join(self.tmp, "copie")
        C.preparer_cache_cibles(self.cache, dest, ok)
        ex = FauxExecuteurCibles({"Abd-ul-Ahad": "عَبْدُ الْأَحَدِ", "Ahmad": "محمد", "Abdul Qadir": "عبد القادر"})     # 1 exacte (voyelles ignorées), 1 fausse, 2 « Abdul Qadir » identiques
        ex.lancer(["python", "moteur", "--completer-arabe", "--sortie", dest])
        n = C.noter_cibles(ok, dest)
        self.assertEqual((n["etiquetees_justes"], n["exactes"], n["pct_exact"]), (3, 2, 66.7))      # Abd-ul-Ahad et le 1er Abdul Qadir
        self.assertEqual((n["etiquetees_fausses"], n["erreurs_reproduites"]), (1, 0))               # lecture différente de l'erreur connue : « à juger »
        verdicts = {(d["nom"], d["verdict"]) for d in n["detail"]}
        self.assertIn(("Ahmad", "fausse"), verdicts)
        self.assertIn(("Abdul Qadir", "autre lecture (à juger)"), verdicts)

    def test_comparaison_complete_meme_session_et_rapport(self):
        ex = FauxExecuteurCibles({"Abd-ul-Ahad": "عبد الاحد", "Ahmad": "أحمد", "Abdul Qadir": "عبد القدير"})
        sortie = os.path.join(self.tmp, "cmp")
        argv = ["--modeles", "google/gemma-4-12b-qat,qwen/qwen3-vl-8b", "--taches", "cibles", "--cache", self.cache, "--verite", self.verite,
                "--sortie", sortie, "--lms", "lms"]
        ex.locaux.append({"modelKey": "qwen/qwen3-vl-8b", "type": "llm"})
        with mock.patch.object(C, "serveur_pret", return_value=True):
            self.assertEqual(C.main(argv, ex), 0)
        cmds = [c for c in ex.historique if "--completer-arabe" in c]
        self.assertEqual(len(cmds), 2)
        c = cmds[0]
        self.assertEqual(c[c.index("--profil") + 1], C.PROFIL_CIBLES)
        self.assertEqual(c[c.index("--seuil-passe2") + 1], "99")           # le vérificateur ne filtre pas : on mesure la lecture brute
        self.assertEqual(c[c.index("--pages") + 1], "8")
        with open(os.path.join(sortie, "comparaison_modeles.json"), encoding="utf-8") as f:
            r = json.load(f)
        self.assertEqual(r["session"]["ordre"], ["google/gemma-4-12b-qat", "qwen/qwen3-vl-8b"])
        t = r["modeles"]["google/gemma-4-12b-qat"]["cibles"]
        self.assertEqual((t["exactes"], t["etiquetees_justes"], t["erreurs_reproduites"], t["etiquetees_fausses"]), (2, 3, 1, 1))   # « عبد القدير » : rate la cible juste, redonne l'erreur connue
        self.assertEqual(len(r["cibles_absentes"]), 2)
        with open(os.path.join(sortie, "comparaison_modeles.md"), encoding="utf-8") as f:
            md = f.read()
        self.assertIn("Relecture sur cibles connues", md)
        self.assertIn("| google/gemma-4-12b-qat | 4 | 2 / 3 | 66.7 % |", md)
        self.assertIn("| 1 / 1 |", md)
        self.assertIn("ordre de passage : google/gemma-4-12b-qat → qwen/qwen3-vl-8b", md)

    def test_aucune_cible_arrete_avant_tout_chargement(self):
        with open(self.verite, "w", encoding="utf-8") as f:
            json.dump({"lectures": [{"page": 99, "entree": 1, "nom": "Salim", "arabe": "سالم", "juste": True, "erreur": ""}]}, f)
        ex = FauxExecuteurCibles({})
        argv = ["--modeles", "google/gemma-4-12b-qat", "--taches", "cibles", "--cache", self.cache, "--verite", self.verite, "--sortie", os.path.join(self.tmp, "cmp"), "--lms", "lms"]
        with mock.patch.object(C, "serveur_pret", return_value=True), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as cm:
                C.main(argv, ex)
        self.assertIn("aucune lecture étiquetée", str(cm.exception))
        self.assertEqual([c for c in ex.historique if c[0] == "lms" and c[1] == "load"], [])

    def test_cibles_ne_demande_pas_le_pdf_de_geoffroy_mais_l_autotest_oui(self):
        """Régression v5.9.8 : la CI (sans aucun PDF) échouait, car main() exigeait le PDF de Geoffroy même pour --taches cibles.
        `trouver_pdf` est neutralisé : un PDF présent à la racine du projet (ta machine) masquerait le défaut."""
        import extraire_prenoms_llm as X
        ex = FauxExecuteurCibles({"Abd-ul-Ahad": "عبد الاحد"})
        base = ["--modeles", "google/gemma-4-12b-qat", "--cache", self.cache, "--verite", self.verite, "--lms", "lms"]
        with mock.patch.object(X, "trouver_pdf", return_value=""), mock.patch.object(C, "serveur_pret", return_value=True), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(C.main(base + ["--taches", "cibles", "--sortie", os.path.join(self.tmp, "c1")], ex), 0)
            self.assertEqual(C.main(base + ["--taches", "autotest", "--sortie", os.path.join(self.tmp, "c2")], ex), 2)

    def test_cache_manquant_pour_cibles(self):
        argv = ["--modeles", "google/gemma-4-12b-qat", "--taches", "cibles", "--sortie", os.path.join(self.tmp, "cmp"), "--lms", "lms"]
        with mock.patch.object(C, "serveur_pret", return_value=True), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as cm:
                C.main(argv, FauxExecuteurCibles({}))
        self.assertIn("--cache", str(cm.exception))

    def test_vraie_verite_terrain_du_depot(self):
        cibles = C.charger_cibles()
        self.assertEqual(len(cibles), 119)
        self.assertEqual(sorted({c["page"] for c in cibles}), [8, 17, 20, 21, 36, 63, 72])
        self.assertTrue(all(c["arabe"] and C.norm_arabe(c["arabe"]) for c in cibles))


class TestRelectureSansCible(unittest.TestCase):
    def test_signale_quand_le_cache_n_a_aucun_suspect(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        cache = os.path.join(tmp, "sortie")
        os.makedirs(os.path.join(cache, "cache"))
        with open(os.path.join(cache, "cache", "p010.json"), "w", encoding="utf-8") as f:
            json.dump({"entrees": [{"prenoms": [{"arabe": "أحمد", "orthographes": ["Ahmad"], "genre": "MASCULIN"}], "description": "Ahmad : le plus loué."}]}, f, ensure_ascii=False)
        ex = FauxExecuteur()
        argv = ["--modeles", "google/gemma-4-12b-qat", "--taches", "relecture", "--cache", cache, "--sortie", os.path.join(tmp, "cmp"), "--lms", "lms"]
        with mock.patch.object(C, "serveur_pret", return_value=True):
            C.main(argv, ex)
        with open(os.path.join(tmp, "cmp", "comparaison_modeles.md"), encoding="utf-8") as f:
            md = f.read()
        self.assertIn("Relecture sans cible", md)


if __name__ == "__main__":
    unittest.main()
