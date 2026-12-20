# -*- coding: utf-8 -*-
"""Tests du schéma de sortie v2 (schema_sortie, controle_index, rubriques, extraction_native, fusion) — sans LM Studio.

    python test_schema_sortie.py

Les tests qui ont besoin d'un PDF réel (rubriques de Hareeri, extraction native de Haddadou) cherchent le PDF dans le dossier du projet
ou dans $PRENOMS_PDF_DIR et sont IGNORÉS s'il est introuvable (ils ne prouvent donc rien tant que le PDF n'est pas là).
"""
import contextlib
import csv
import glob
import io
import json
import os
import shutil
import tempfile
import unittest

from mujam import controle_index as CI
from mujam import extraction_native as EN
from tests import isolation_tests  # noqa: F401  (config de l'utilisateur ignorée, voir isolation_tests.py)
from mujam import extraire_prenoms_llm as X
from mujam import profils as PR
from mujam import rubriques as RB
from mujam import schema_sortie as S

from mujam.chemins import RACINE as ICI


def pdf_de(*morceaux):
    for dossier in (ICI, os.environ.get("PRENOMS_PDF_DIR", "")):
        if not dossier:
            continue
        for f in glob.glob(os.path.join(dossier, "*.pdf")):
            if all(m.lower() in os.path.basename(f).lower() for m in morceaux):
                return f
    return None


def entree(blocs, desc, page=57, ident=1, incomplete=False):
    return {"prenoms": blocs, "description": desc, "description_incomplete": incomplete, "page": page, "partiel": False, "id": ident}


def bloc(genre, graphies, arabe):
    return {"genre": genre, "orthographes": graphies, "arabe": arabe}


PROFIL_GEO = {"nom": "geoffroy_livre_des_prenoms_arabes", "source": "geoffroy", "langue": "fr",
              "champs": ["translittération", "équivalent_étranger", "thème", "sous_thème", "mixte"]}


class TestCles(unittest.TestCase):
    def test_cle_prenom(self):
        self.assertEqual(S.cle_prenom("Abd al-Qâdir"), "abdalqadir")
        self.assertEqual(S.cle_prenom("ʿAbd al-Qādir"), "abdalqadir")
        self.assertEqual(S.cle_prenom("Mu'min"), "mumin")
        self.assertEqual(S.cle_prenom("Zâhir"), S.cle_prenom("Zahir"))
        self.assertEqual(S.cle_prenom(""), "")

    def test_cle_prenom_lettres_berberes_non_perdues(self):
        self.assertEqual(S.cle_prenom("Ɣuri"), "ghuri")             # sans correctif, NFD+ASCII donnait « uri »
        self.assertEqual(S.cle_prenom("AM£AR"), "amghar")           # le texte de Haddadou imprime ɣ comme « £ »
        self.assertEqual(S.cle_prenom("Cœur"), "coeur")

    def test_variantes_de_graphie_arabe_ont_la_meme_cle(self):
        k = {S.cle_arabe(x) for x in ["عَبْدُ الْقَادِرِ", "عبد القادر", "عبدالقادر"]}
        self.assertEqual(k, {"عبدالقادر"})
        self.assertEqual(S.cle_arabe("أَحْمَد"), S.cle_arabe("احمد"))
        self.assertEqual(S.cle_arabe("إِبْرَاهِيم"), S.cle_arabe("ابراهيم"))
        self.assertEqual(S.cle_arabe("آمِنَة"), S.cle_arabe("امنة"))

    def test_cle_arabe_premiere_forme_et_vide(self):
        self.assertEqual(S.cle_arabe("بَلْقِيس، بِلْقِيس"), "بلقيس")
        self.assertEqual(S.cle_arabe("نُوح / نُوحٌ"), "نوح")
        self.assertEqual(S.cle_arabe(""), "")
        self.assertEqual(S.cle_arabe("Abc"), "")                    # pas de lettres arabes


class TestEnrichi(unittest.TestCase):
    SULAYMAN = ("Sulaymân (Salomon) : prophète constructeur du Temple de Jérusalem. Diminutif de Salmân (qui jouit d'une parfaite sécurité). "
                "Se prononce \" Slimane \" au Maghreb et \" Soliman \" en Turquie.")

    def test_geoffroy_sulaymane(self):
        e = S.enrichir(self.SULAYMAN)
        self.assertEqual((e["dérivé_de"], e["type_dérivation"], e["statut"], e["régions"]), ("Salmân", "diminutif", "prophète", "Maghreb; Turquie"))

    def test_sourate_et_region(self):
        e = S.enrichir("Balqîs / Bilqîs : reine du royaume de Saba (Yémen). Leur rencontre est relatée dans la 27e sourate du Coran.")
        self.assertEqual((e["réf_coran"], e["régions"], e["statut"]), ("sourate 27", "Yémen", ""))

    def test_langue_prophete_en_debut_de_phrase_et_regions(self):
        e = S.enrichir("Ilyâs (Élie) : de l'hébreu : divin, de Dieu. Prophète élevé au ciel. Au Moyen-Orient ce prénom est porté par les chrétiens, alors qu'au Maghreb...")
        self.assertEqual((e["langue_origine"], e["statut"], e["régions"]), ("hébreu", "prophète", "Maghreb; Moyen-Orient"))

    def test_variante_et_reference_coran(self):
        e = S.enrichir("Il-Yâsîn : ce prénom est considéré comme une variante du prénom Ilyâs (cf. Coran 37, 130), soit comme un pluriel.")
        self.assertEqual((e["réf_coran"], e["dérivé_de"], e["type_dérivation"]), ("37:130", "Ilyâs", "variante"))

    def test_compagnon_dun_prophete_nest_pas_compagnon_du_prophete(self):
        self.assertEqual(S.enrichir("Al-Yasa‘ (Elisée) : prophète et compagnon d'Ilyâs.")["statut"], "prophète")
        self.assertEqual(S.enrichir("Zâhir b. al-Aswad, compagnon du Prophète.")["statut"], "compagnon")
        self.assertEqual(S.enrichir("Jundab b. ‘Abd-Allah, l’un des compagnons.")["statut"], "compagnon")

    def test_du_prophete_seul_nest_pas_un_statut_de_prophete(self):
        self.assertEqual(S.enrichir("Surnom donné par le Prophète à un homme pieux.")["statut"], "")

    def test_famille_et_epouses(self):
        self.assertEqual(S.enrichir("Fille du Prophète et épouse de ‘Alî.")["statut"], "famille_du_prophète")
        self.assertEqual(S.enrichir("Épouse du Prophète, mère des croyants.")["statut"], "épouse_du_prophète")

    def test_anglais(self):
        self.assertEqual(S.enrichir("Intimate. A great Sahabi of the Holy Prophet (peace be upon him).")["statut"], "compagnon")
        self.assertEqual(S.enrichir("(Persian) Rose.")["langue_origine"], "persan")
        e = S.enrichir("(Pl. of Noor) Lights; glow; gleams.")
        self.assertEqual((e["dérivé_de"], e["type_dérivation"]), ("Noor", "pluriel"))

    def test_hadith_nest_pas_une_reference_coranique(self):
        self.assertEqual(S.enrichir("He Who Heals [Tirmidhi: 3419]")["réf_coran"], "")
        self.assertEqual(S.enrichir("The Hearer [mentioned 47 times in the Noble Qur'an. (Al-Baqarah 2:127)]")["réf_coran"], "2:127")
        self.assertEqual(S.enrichir("Seen in (Bukhari 3:45) the hadith")["réf_coran"], "")

    def test_texte_vide_ou_sans_motif(self):
        self.assertEqual(set(S.enrichir("").values()), {""})
        self.assertEqual(set(S.enrichir("Une description banale sans rien de particulier.").values()), {""})


class TestSpecifiques(unittest.TestCase):
    def test_penoncourt(self):
        d = "Brillant. Ex : Zâhir b. al-Aswad, compagnon du Prophète. Féminin : Zâhida"
        self.assertEqual(S._exemples(d), "Zâhir b. al-Aswad, compagnon du Prophète.")
        self.assertEqual(S._forme_feminine(d), "Zâhida")
        self.assertEqual(S._exemples("Diminutif de Jund : petit soldat."), "")
        self.assertEqual(S._mixte("(mixte) : Diminutif de Jûrî"), "oui")

    def test_usmani_parenthese_initiale(self):
        self.assertEqual(S._precision("('Amr) Life of a person"), "'Amr")
        self.assertEqual(S._precision("(Pl. of Noor) Lights"), "Pl. of Noor")
        self.assertEqual(S._precision("(Persian) Rose."), "")        # une langue va dans langue_origine, pas dans précision
        self.assertEqual(S._precision("Intimate; friendly."), "")

    def test_hareeri(self):
        d = "The All Hearer [This attributive Name is mentioned 47 times in the Noble Qur'an. (Al-Baqarah 2:127)]"
        self.assertEqual((S._mentions_coran(d), S._reference(d)), ("47", "Al-Baqarah 2:127"))
        self.assertEqual(S._mentions_coran("[mentioned only once in the Qur'an. (Al-Hashr 59:23)]"), "1")
        self.assertEqual(S._reference("He Who Heals [Tirmidhi: 3419]"), "Tirmidhi: 3419")
        self.assertEqual((S._mentions_coran("Sans note"), S._reference("Sans note")), ("", ""))

    def test_haddadou(self):
        d = "To, msc. ‘’celui qui se tapit’’ (de beket ‘’se tapir’’)"
        self.assertEqual((S._source_langue(d), S._sens(d)), ("To", "celui qui se tapit"))
        self.assertEqual(S._source_langue("To, Y, , fém., v.d.pr.,"), "To; Y")
        self.assertEqual(S._source_langue("M.A, MC, K, msc."), "M.A; MC; K")
        self.assertEqual(S._source_langue("MA, TO, msc."), "M.A; To")           # variantes de bruit normalisées
        self.assertEqual(S._remarques("To, msc., v. de EBBEKI"), "v. de EBBEKI")
        self.assertEqual(S._remarques("To, fém., v.d.pr."), "v.d.pr.")
        self.assertEqual(S._lecture_probable("Ant., msc. à l. prb. Bawsen, baw-sen ‘’leur père’’"), "Bawsen")

    def test_champ_declaratif_par_regex(self):
        profil = {"source": "x", "champs": [{"nom": "numero_sens", "regex": r"sens n°(\d+)", "groupe": 1}]}
        self.assertEqual(S.valider_profil(profil), [])
        r = {"description_en_français": "Quelque chose, sens n°3, et la suite."}
        self.assertEqual(S.champs_de(profil)[0]["f"](r, {}), "3")


class TestProfils(unittest.TestCase):
    def test_tous_les_profils_livres_sont_valides(self):
        for p in PR.liste_profils():
            self.assertEqual(S.valider_profil(p), [], p["nom"])

    def test_sources_uniques_et_declarees(self):
        sources = [p.get("source") for p in PR.liste_profils()]
        self.assertNotIn(None, sources)
        self.assertEqual(len(sources), len(set(sources)))
        self.assertTrue({"geoffroy", "penoncourt", "abdur_rahman", "hakim", "usmani", "hareeri", "treasury", "haddadou"} <= set(sources))

    def test_erreurs_de_declaration_detectees(self):
        self.assertTrue(S.valider_profil({"source": "Mauvais Nom"}))
        self.assertTrue(S.valider_profil({"champs": ["inconnu"]}))
        self.assertTrue(S.valider_profil({"champs": [{"nom": "x", "regex": "("}]}))
        self.assertTrue(S.valider_profil({"champs": ["mixte", "mixte"]}))
        self.assertTrue(S.valider_profil({"champs": [{"nom": "prénom", "regex": "a"}]}))       # nom réservé (colonne commune)
        self.assertTrue(S.valider_profil({"champs": [{"nom": "x"}]}))

    def test_le_profil_geoffroy_declare_les_colonnes_historiques_specifiques(self):
        p = PR.charger("geoffroy_livre_des_prenoms_arabes")
        self.assertEqual(p["champs"], ["translittération", "équivalent_étranger", "thème", "sous_thème", "mixte"])
        self.assertEqual(p["index"], {"fr": [400, 447]})


class TestLignesEtExports(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        X.reinitialiser_profil()
        desc = ("Yûsuf (Joseph) : fils de Ya’qub. La 12e sourate du Coran lui est consacrée. Signifie en hébreu : que Dieu ajoute (d’autres enfants).")
        desc2 = "Balqîs / Bilqîs : reine du royaume de Saba (Yémen). Elle épousa Sulaymân (mixte)."
        self.rows = X.exploser([
            entree([bloc("MASCULIN", ["Youssouf", "Youssef"], "يُوسُف")], desc, page=60, ident=1),
            entree([bloc("FEMININ", ["Balqis"], "بَلْقِيس"), bloc("MASCULIN", ["Bilqis"], "")], desc2, page=61, ident=2)])
        self.infos = [{"page_pdf": 60, "page_imprimée": 56, "statut": "ok", "entrées": 1, "lignes": 2}]

    def test_colonnes_et_ordre(self):
        v = S.lignes_v2(self.rows, PROFIL_GEO)
        self.assertEqual(list(v[0].keys()), S.colonnes_de(PROFIL_GEO))
        self.assertEqual(S.colonnes_de(PROFIL_GEO)[:15], S.NOYAU)
        self.assertEqual(S.colonnes_de(PROFIL_GEO)[-5:], PROFIL_GEO["champs"])

    def test_une_ligne_par_graphie_avec_id_ligne_unique(self):
        v = S.lignes_v2(self.rows, PROFIL_GEO)
        self.assertEqual([x["prénom"] for x in v], ["Youssouf", "Youssef", "Balqis", "Bilqis"])
        self.assertEqual([x["id_ligne"] for x in v], ["geoffroy-1.1", "geoffroy-1.2", "geoffroy-2.1", "geoffroy-2.2"])
        self.assertEqual(len({x["id_ligne"] for x in v}), 4)
        self.assertEqual({x["source"] for x in v}, {"geoffroy"})
        self.assertEqual(v[0]["variantes"], "Youssef")
        self.assertEqual(v[0]["clé_prénom"], "youssouf")
        self.assertEqual(v[0]["clé_arabe"], S.cle_arabe("يُوسُف"))
        self.assertEqual(v[2]["forme_associée"], "Bilqis")
        self.assertEqual(v[2]["langue_description"], "fr")

    def test_description_intacte_et_enrichi(self):
        v = S.lignes_v2(self.rows, PROFIL_GEO)
        self.assertEqual(v[0]["description"], self.rows[0]["description_en_français"])
        self.assertEqual(v[0]["langue_origine"], "hébreu")
        self.assertEqual(v[0]["réf_coran"], "sourate 12")
        self.assertEqual(v[2]["régions"], "Yémen")

    def test_colonnes_specifiques_geoffroy_reprises_du_moteur(self):
        v = S.lignes_v2(self.rows, PROFIL_GEO)
        for x, r in zip(v, self.rows):
            for c in PROFIL_GEO["champs"]:
                self.assertEqual(x[c], r[c], c)
        self.assertEqual(v[2]["mixte"], "oui")

    def test_sans_index_par_defaut(self):
        v = S.lignes_v2(self.rows, PROFIL_GEO)
        self.assertEqual({(x["dans_index"], x["pages_index"]) for x in v}, {("sans_index", "")})

    def test_document_sans_champs_specifiques(self):
        profil = {"nom": "hakim", "source": "hakim", "langue": "en", "champs": []}
        self.assertEqual(S.colonnes_de(profil), S.COMMUNES)
        self.assertEqual(S.lignes_v2(self.rows, profil)[0]["langue_description"], "en")

    def test_ecrire_sorties_fichiers_et_contenu(self):
        ch = S.ecrire_sorties(self.rows, self.infos, self.tmp, PROFIL_GEO, None, X.INFO_FLAGS)
        for k in ("csv_v2", "json_v2", "riche", "schema", "xlsx_v2"):
            self.assertTrue(os.path.isfile(ch[k]), k)
        self.assertEqual(os.path.basename(ch["csv_v2"]), "prenoms_geoffroy.csv")
        with open(ch["csv_v2"], encoding="utf-8-sig", newline="") as f:
            lignes = list(csv.DictReader(f))
        self.assertEqual(len(lignes), 4)
        self.assertEqual(list(lignes[0].keys()), S.colonnes_de(PROFIL_GEO))
        with open(ch["json_v2"], encoding="utf-8") as f:
            self.assertEqual(len(json.load(f)), 4)
        with open(ch["schema"], encoding="utf-8") as f:
            sch = json.load(f)
        self.assertEqual((sch["schema"], sch["source"], sch["fichier_plat"]), ("2", "geoffroy", "prenoms_geoffroy.json"))
        self.assertEqual(sch["groupes"]["spécifique"], PROFIL_GEO["champs"])

    def test_excel_feuilles(self):
        import openpyxl
        ch = S.ecrire_sorties(self.rows, self.infos, self.tmp, PROFIL_GEO, None, X.INFO_FLAGS)
        wb = openpyxl.load_workbook(ch["xlsx_v2"])
        self.assertEqual(wb.sheetnames, ["Prénoms", "À vérifier", "Pages", "Schéma"])
        self.assertEqual(wb["Prénoms"].max_row, 5)
        self.assertEqual([c.value for c in wb["Prénoms"][1]], S.colonnes_de(PROFIL_GEO))

    def test_json_riche_hierarchique(self):
        ch = S.ecrire_sorties(self.rows, self.infos, self.tmp, PROFIL_GEO, None, X.INFO_FLAGS)
        with open(ch["riche"], encoding="utf-8") as f:
            r = json.load(f)
        self.assertEqual((r["schema"], r["source"], len(r["entrées"])), ("2", "geoffroy", 2))
        e1, e2 = r["entrées"]
        self.assertEqual(len(e1["blocs"]), 1)
        self.assertEqual([g["prénom"] for g in e1["blocs"][0]["graphies"]], ["Youssouf", "Youssef"])
        self.assertEqual([b["genre"] for b in e2["blocs"]], ["FEMININ", "MASCULIN"])
        self.assertEqual(e1["enrichi"]["langue_origine"], "hébreu")
        self.assertEqual(e2["spécifique"]["mixte"], "oui")
        self.assertEqual(e1["description"], self.rows[0]["description_en_français"])

    def test_aucune_perte_entre_plat_et_riche(self):
        ch = S.ecrire_sorties(self.rows, self.infos, self.tmp, PROFIL_GEO, None, X.INFO_FLAGS)
        with open(ch["riche"], encoding="utf-8") as f:
            r = json.load(f)
        with open(ch["json_v2"], encoding="utf-8") as f:
            plat = json.load(f)
        ids_riche = [g["id_ligne"] for e in r["entrées"] for b in e["blocs"] for g in b["graphies"]]
        self.assertEqual(sorted(ids_riche), sorted(x["id_ligne"] for x in plat))


class TestExportMoteur(unittest.TestCase):
    """exporter_tout : le format historique reste identique à l'ancien exporter ; le format unifié s'ajoute sans le casser."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        X.reinitialiser_profil()
        self.rows = X.exploser([entree([bloc("MASCULIN", ["Youssouf", "Youssef"], "يُوسُف")], "Yûsuf (Joseph) : fils de Ya’qub.", page=60)])
        self.cfg = X.Config(pdf="", url="", modele="m", sortie=self.tmp)

    def cfg_avec(self, fmt):
        self.cfg.format_sortie = fmt
        return self.cfg

    def test_historique_identique_a_lancien_exporter(self):
        ref = os.path.join(self.tmp, "ref")
        X.exporter(self.rows, [], ref)
        ch = X.exporter_tout(self.rows, [], self.cfg_avec("historique"))
        with open(os.path.join(ref, "prenoms_arabes.csv"), "rb") as a, open(ch["csv"], "rb") as b:
            self.assertEqual(a.read(), b.read())
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "prenoms_geoffroy.csv")))
        with open(ch["csv"], encoding="utf-8-sig") as f:
            self.assertEqual(f.readline().strip(), ",".join(X.COLS))
        self.assertEqual(len(X.COLS), 15)

    def test_les_deux_par_defaut(self):
        self.assertEqual(X.Config(pdf="", url="", modele="m", sortie=self.tmp).format_sortie, "les-deux")
        ch = X.exporter_tout(self.rows, [], self.cfg_avec("les-deux"))
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "prenoms_arabes.csv")))
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "prenoms_geoffroy.csv")))
        self.assertTrue({"csv", "json", "xlsx", "csv_v2", "riche", "schema"} <= set(ch))

    def test_unifie_seul_garde_les_alias_csv_json_xlsx(self):
        ch = X.exporter_tout(self.rows, [], self.cfg_avec("unifie"))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "prenoms_arabes.csv")))
        self.assertEqual(ch["csv"], ch["csv_v2"])
        self.assertEqual(os.path.basename(ch["csv"]), "prenoms_geoffroy.csv")

    def test_profil_actif_donne_la_source_et_les_colonnes(self):
        profil = PR.charger("usmani_islamic_names")
        X.PROFIL_COURANT = profil
        self.addCleanup(X.reinitialiser_profil)
        ch = X.exporter_tout(self.rows, [], self.cfg_avec("unifie"))
        self.assertEqual(os.path.basename(ch["csv"]), "prenoms_usmani.csv")
        with open(ch["csv"], encoding="utf-8-sig") as f:
            self.assertEqual(next(csv.reader(f))[-1], "précision")

    def test_appliquer_profil_et_reinitialiser(self):
        import argparse
        a = argparse.Namespace(debut=1, fin=1, pdf="", methode="auto", sortie="")
        X.appliquer_profil(PR.charger("hakim_dictionary_of_muslim_names"), a, [])
        self.assertEqual(X.PROFIL_COURANT["source"], "hakim")
        X.reinitialiser_profil()
        self.assertIsNone(X.PROFIL_COURANT)

    def test_une_panne_du_format_unifie_ne_casse_pas_lexport_historique(self):
        with mock.patch.object(S, "ecrire_sorties", side_effect=RuntimeError("boum")):
            ch = X.exporter_tout(self.rows, [], self.cfg_avec("les-deux"))
        self.assertTrue(os.path.isfile(ch["csv"]))
        self.assertNotIn("csv_v2", ch)

    def test_options_de_la_ligne_de_commande(self):
        ap = X.creer_parser()
        a = ap.parse_args(["--format-sortie", "unifie", "--fusionner", "x", "--construire-index", "--extraction-native"])
        self.assertEqual((a.format_sortie, a.fusionner, a.construire_index, a.extraction_native), ("unifie", "x", True, True))
        self.assertEqual(ap.parse_args([]).format_sortie, "les-deux")
        self.assertEqual(ap.parse_args(["--fusionner"]).fusionner, ".")
        self.assertIsNone(ap.parse_args([]).fusionner)


from unittest import mock  # noqa: E402


class TestFusion(unittest.TestCase):
    def setUp(self):
        self.racine = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.racine, ignore_errors=True)
        X.reinitialiser_profil()

    def doc(self, source, graphies, desc, champs=(), langue="en"):
        """Écrit un document v2 dans racine/sortie_<source>/ avec une entrée par (graphie, arabe)."""
        profil = {"nom": source, "source": source, "langue": langue, "champs": list(champs)}
        rows = X.exploser([entree([bloc("MASCULIN", [g], ar)], desc, page=10 + i, ident=i + 1) for i, (g, ar) in enumerate(graphies)])
        S.ecrire_sorties(rows, [], os.path.join(self.racine, "sortie_" + source), profil, None, X.INFO_FLAGS)

    def trois_documents(self):
        self.doc("abdur_rahman", [("Abdul Qadir", "عَبْدُ الْقَادِرِ"), ("Ahmad", "أَحْمَد")], "Servant of the Powerful.")
        self.doc("hakim", [("Abd al-Qadir", "عبد القادر"), ("Zaid", "زَيْد")], "Servant of the Able.")
        self.doc("usmani", [("Abdulqadir", "عبدالقادر")], "(Persian) Servant.", champs=["précision"])

    def test_index_ignore_arabe_sans_voyelles_et_les_drapeaux_informatifs_du_document(self):
        """Cas réel (9 déc. 2026) : 100 % des lignes d'Abdur Rahman comptaient « à vérifier » dans l'index parce que arabe_sans_voyelles (pourtant
        informatif à l'export) et sans_point_final (normal pour des définitions courtes) étaient comptés."""
        base = {"clé_prénom": "x", "clé_arabe": "", "prénom": "X", "arabe": "", "genre": "", "à_vérifier": ""}
        lignes = [dict(base, source="a", à_vérifier="arabe_sans_voyelles"),
                  dict(base, source="a", à_vérifier="arabe_sans_voyelles; sans_point_final"),
                  dict(base, source="b", à_vérifier="sans_point_final"),
                  dict(base, source="b", à_vérifier="arabe_vide")]
        sans_flags_de_profil = S.index_cles(lignes)[0]["lignes_à_vérifier"]
        avec = S.index_cles(lignes, {"a": {"sans_point_final"}})[0]["lignes_à_vérifier"]
        self.assertEqual(sans_flags_de_profil, 3)          # a2 (sans_point_final), b1, b2 ; arabe_sans_voyelles seul ne compte plus
        self.assertEqual(avec, 2)                          # le profil de « a » déclare sans_point_final informatif : seules les lignes de « b » restent

    def test_schema_json_enregistre_les_drapeaux_informatifs_et_la_fusion_les_applique(self):
        racine = os.path.join(self.racine, "a")
        S.ecrire_sorties([], [], racine, {"nom": "p_a", "source": "a", "champs": []}, None, {"sans_point_final"})
        with open(os.path.join(racine, "schema.json"), encoding="utf-8") as f:
            meta = json.load(f)
        self.assertEqual(meta["drapeaux_informatifs"], ["arabe_sans_voyelles", "sans_point_final"])

    def test_profils_abdur_et_treasury_declarent_leurs_drapeaux_informatifs(self):
        from mujam import profils as PR
        self.assertEqual(sorted(PR.charger("abdur_rahman_dictionary_of_muslim_names")["drapeaux_informatifs"]), ["description_courte", "sans_point_final"])
        for nom in ("treasury_of_muslim_names", "hareeri_dictionary_of_islamic_names"):        # + masculin_en_ta_marbuta (Hamza, Talha… : v5.12.1)
            self.assertEqual(sorted(PR.charger(nom)["drapeaux_informatifs"]), ["description_courte", "masculin_en_ta_marbuta", "sans_point_final"])
        self.assertNotIn("drapeaux_informatifs", PR.charger("geoffroy_livre_des_prenoms_arabes"))     # Geoffroy : comportement inchangé

    def test_document_vide_est_signale_avec_son_nom(self):
        """Cas réel (8 déc. 2026) : un dossier sans cache exporté donnait « 0 lignes » sans rien dire."""
        self.trois_documents()
        self.doc("geoffroy", [], "x")
        res = S.fusionner(self.racine)
        self.assertEqual(res["resume"]["par_document"]["geoffroy"], 0)
        self.assertEqual(res["resume"]["par_document"]["hakim"], 2)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = X.main(["--fusionner", self.racine])
        self.assertEqual(code, 0)                                                  # les autres documents sont fusionnés
        self.assertIn("sans aucune ligne : geoffroy", err.getvalue())

    def test_fusion_de_documents_tous_vides_echoue(self):
        self.doc("geoffroy", [], "x")
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = X.main(["--fusionner", self.racine])
        self.assertEqual(code, 1)
        self.assertIn("aucune ligne", err.getvalue())

    def test_fusion_trois_sources_et_cle_arabe_commune(self):
        self.trois_documents()
        res = S.fusionner(self.racine)
        self.assertEqual(res["resume"]["lignes"], 5)
        self.assertEqual(sorted(res["resume"]["documents"]), ["abdur_rahman", "hakim", "usmani"])
        with open(res["index"], encoding="utf-8-sig", newline="") as f:
            idx = list(csv.DictReader(f))
        ar = [x for x in idx if x["type_clé"] == "arabe" and x["clé"] == "عبدالقادر"][0]
        self.assertEqual((ar["nb_sources"], ar["nb_lignes"], ar["sources"]), ("3", "3", "abdur_rahman;hakim;usmani"))
        # la clé latine ne joint que les graphies IDENTIQUES après normalisation : « Abdul Qadir » = « Abdulqadir » mais pas « Abd al-Qadir » (limite documentée)
        latines = {x["clé"]: x for x in idx if x["type_clé"] == "prénom" and x["clé"].startswith("abd")}
        self.assertEqual(sorted(latines), ["abdalqadir", "abdulqadir"])
        self.assertEqual((latines["abdulqadir"]["nb_sources"], latines["abdulqadir"]["sources"]), ("2", "abdur_rahman;usmani"))
        self.assertEqual(latines["abdalqadir"]["nb_sources"], "1")
        self.assertEqual(idx[0]["type_clé"], "arabe")                                   # triés : arabe d'abord, plus de sources d'abord
        self.assertEqual(idx[0]["clé"], "عبدالقادر")

    def test_table_fusionnee_noyau_et_specifique(self):
        self.trois_documents()
        res = S.fusionner(self.racine)
        with open(res["json"], encoding="utf-8") as f:
            toutes = json.load(f)
        self.assertEqual(len(toutes), 5)
        self.assertEqual({v["source"] for v in toutes}, {"abdur_rahman", "hakim", "usmani"})
        self.assertEqual(len({v["id_ligne"] for v in toutes}), 5)                       # clés primaires uniques entre documents
        usm = [v for v in toutes if v["source"] == "usmani"][0]
        self.assertEqual(usm["langue_origine"], "persan")
        self.assertEqual(usm["specifique"], {})                                          # « précision » vide -> pas de clé
        with open(res["csv"], encoding="utf-8-sig", newline="") as f:
            self.assertEqual(next(csv.reader(f)), S.COMMUNES + ["specifique"])
        import openpyxl
        self.assertEqual(openpyxl.load_workbook(res["xlsx"]).sheetnames, ["Prénoms", "Index", "Sources"])

    def test_specifique_garde_les_colonnes_propres_a_chaque_document(self):
        self.doc("usmani", [("Anwar", "")], "('Amr) Brighter.", champs=["précision"])
        self.doc("hakim", [("Zaid", "")], "x.")
        res = S.fusionner(self.racine)
        with open(res["json"], encoding="utf-8") as f:
            toutes = {v["source"]: v for v in json.load(f)}
        self.assertEqual(toutes["usmani"]["specifique"], {"précision": "'Amr"})
        self.assertEqual(toutes["hakim"]["specifique"], {})

    def test_refuse_des_versions_de_schema_differentes(self):
        self.trois_documents()
        chemin = os.path.join(self.racine, "sortie_hakim", "schema.json")
        with open(chemin, encoding="utf-8") as f:
            d = json.load(f)
        d["schema"] = "1"
        with open(chemin, "w", encoding="utf-8") as f:
            json.dump(d, f)
        with self.assertRaisesRegex(ValueError, "versions de schéma différentes"):
            S.fusionner(self.racine)
        self.assertFalse(os.path.exists(os.path.join(self.racine, "fusion", "prenoms_tous.csv")))

    def test_refuse_deux_dossiers_de_meme_source(self):
        self.doc("hakim", [("Zaid", "")], "x.")
        shutil.copytree(os.path.join(self.racine, "sortie_hakim"), os.path.join(self.racine, "copie_hakim"))
        with self.assertRaisesRegex(ValueError, "même source"):
            S.fusionner(self.racine)

    def test_aucun_document(self):
        with self.assertRaisesRegex(ValueError, "aucun dossier avec schema.json"):
            S.fusionner(self.racine)

    def test_fichier_plat_manquant(self):
        self.doc("hakim", [("Zaid", "")], "x.")
        os.remove(os.path.join(self.racine, "sortie_hakim", "prenoms_hakim.json"))
        with self.assertRaisesRegex(ValueError, "absent"):
            S.fusionner(self.racine)

    def test_refusion_ne_reprend_pas_le_dossier_fusion(self):
        self.trois_documents()
        S.fusionner(self.racine)
        self.assertEqual(S.fusionner(self.racine)["resume"]["lignes"], 5)

    def test_commande_fusionner(self):
        self.trois_documents()
        tampon = io.StringIO()
        with contextlib.redirect_stdout(tampon):
            code = X.main(["--fusionner", self.racine])
        self.assertEqual(code, 0)
        self.assertIn('"lignes": 5', tampon.getvalue())
        self.assertTrue(os.path.isfile(os.path.join(self.racine, "fusion", "index_prenoms.csv")))
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(X.main(["--fusionner", os.path.join(self.racine, "vide")]), 2)


class TestIndex(unittest.TestCase):
    def test_pages_et_confusions_ocr(self):
        self.assertEqual(CI.pages_de("69, 148, 231"), [69, 148, 231])
        self.assertEqual(CI.pages_de("T26, 33O"), [126, 330])
        self.assertEqual(CI.pages_de("GT"), [61])
        self.assertEqual(CI.pages_de("9999"), [])

    def test_parse_lignes_bruitees(self):
        lignes = CI.parse_lignes("Amina ......... 69, 148, 231\nAicha....72, 328\n| Amira......T33, 327\nA\nAbaque...............293\nAmelle . 277\n3Te\n")
        self.assertEqual([n for n, _ in lignes], ["Amina", "Aicha", "Amira", "Abaque", "Amelle"])
        self.assertEqual(dict(lignes)["Amina"], [69, 148, 231])
        self.assertEqual(dict(lignes)["Amira"], [133, 327])

    def idx(self):
        return CI.depuis_lignes([("Amina", [69, 148, 231]), ("Souléimane", [56])], [("أمينة", [69])])

    def test_verifier(self):
        idx = self.idx()
        self.assertEqual(idx.verifier({"clé_prénom": "amina", "clé_arabe": ""}), ("oui", "69, 148, 231"))
        self.assertEqual(idx.verifier({"clé_prénom": "soulaimane", "clé_arabe": ""})[0], "non")
        self.assertEqual(idx.verifier({"clé_prénom": "souleimane", "clé_arabe": ""}), ("oui", "56"))
        self.assertEqual(idx.verifier({"clé_prénom": "zzz", "clé_arabe": S.cle_arabe("أمينة")}), ("oui", "69"))   # trouvé par l'arabe seul
        self.assertEqual(idx.verifier({"clé_prénom": "", "clé_arabe": ""}), ("non", ""))

    def test_annotation_dans_les_lignes_v2(self):
        X.reinitialiser_profil()
        rows = X.exploser([entree([bloc("FEMININ", ["Amina"], "")], "Aminah : sûre.", ident=1), entree([bloc("FEMININ", ["Inconnue"], "")], "Y : z.", ident=2)])
        v = S.lignes_v2(rows, PROFIL_GEO, {"index": self.idx()})
        self.assertEqual((v[0]["dans_index"], v[0]["pages_index"]), ("oui", "69, 148, 231"))
        self.assertEqual((v[1]["dans_index"], v[1]["pages_index"]), ("non", ""))

    def test_sauver_charger(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        chemin = os.path.join(tmp, "sous", "index_geoffroy.json")
        CI.sauver(self.idx(), chemin)
        rel = CI.charger(chemin)
        self.assertEqual(rel.fr, self.idx().fr)
        self.assertEqual(rel.ar, self.idx().ar)

    def test_un_index_present_est_utilise_a_lexport(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        X.reinitialiser_profil()
        CI.sauver(self.idx(), os.path.join(tmp, "index_geoffroy.json"))
        rows = X.exploser([entree([bloc("FEMININ", ["Amina"], "")], "Aminah : sûre.")])
        ch = X.exporter_tout(rows, [], X.Config(pdf="", url="", modele="m", sortie=tmp, format_sortie="unifie"))
        with open(ch["csv"], encoding="utf-8-sig", newline="") as f:
            ligne = next(csv.DictReader(f))
        self.assertEqual((ligne["dans_index"], ligne["pages_index"]), ("oui", "69, 148, 231"))

    def test_commande_construire_index_sans_index_declare(self):
        cfg = X.Config(pdf="", url="", modele="m", sortie=tempfile.mkdtemp())
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(X.construire_index_cmd(cfg, {"nom": "hakim", "source": "hakim"}), 2)


class TestRubriques(unittest.TestCase):
    def test_titres_bruites(self):
        f = RB.rubrique_de_titre
        self.assertEqual(f("Chapter: 5 · ˕ Qur' anic Names for the Muslim Males"), "coraniques_masculins")
        self.assertEqual(f("Qur 'iinic Names for the Muslim Females"), "coraniques_féminins")
        self.assertEqual(f("Islamjc Names for the Muslim Females 201"), "islamiques_féminins")
        self.assertEqual(f("Islamic Names for the Muslim Males"), "islamiques_masculins")
        self.assertEqual(f("Attributive Names of Allah Almighty"), "noms_d_allah")
        self.assertEqual(f("The Martyrs of the Battle of Badr 'Ammar"), "martyrs_de_badr")
        self.assertEqual(f("The F etnale Companions Who Learned the Qur'an by Heart"), "compagnonnes")
        self.assertEqual(f("The Eminent Female Companions of the Messenger of Allah"), "compagnonnes")
        self.assertEqual(f("Names of the Messenger of Allah a Ahmad"), "noms_du_messager")
        self.assertEqual(f("Laila bint Qanif Maimunah Safiyyah"), "")

    def test_report_et_introduction_vide(self):
        titres = {1: "Chapter 1 Names of the Messenger", 2: "Preface", 3: "Attributive Names of Allah", 4: "Laila bint", 5: "Islamic Names for the Muslim Males", 6: ""}
        carte = RB.carte_depuis_titres(titres)
        self.assertEqual([carte[p] for p in range(1, 7)], ["", "", "noms_d_allah", "noms_d_allah", "islamiques_masculins", "islamiques_masculins"])

    def test_genre_depuis_la_rubrique_seulement_si_le_modele_l_a_laisse_vide(self):
        """Hareeri p.69-111 (prophètes, compagnons, épouses…) : le titre courant ne dit ni Males ni Females, le modèle laisse le genre vide."""
        prof = {"nom": "hareeri_dictionary_of_islamic_names", "source": "hareeri", "langue": "en", "champs": ["rubrique"], "genre_depuis_rubrique": True}
        ctx = {"rubriques": {70: "noms_du_messager", 76: "épouses_du_prophète", 78: "enfants_du_prophète", 60: "noms_d_allah", 90: "participants_de_badr"}}
        rows = X.exploser([
            entree([bloc("", ["Ahmad"], "أَحْمَد")], "Praised", page=70, ident=1),
            entree([bloc("", ["Khadijah"], "خَدِيجَة")], "Wife", page=76, ident=2),
            entree([bloc("", ["Fatimah"], "فَاطِمَة")], "Child", page=78, ident=3),
            entree([bloc("", ["Al-Alim"], "الْعَلِيم")], "The All Knower", page=60, ident=4),
            entree([bloc("FEMININ", ["Umm Waraqah"], "أُمّ وَرَقَة")], "Model dit FEMININ, rubrique masculine", page=90, ident=5)])
        v = S.lignes_v2(rows, prof, ctx)
        self.assertEqual([x["genre"] for x in v], ["MASCULIN", "FEMININ", "", "", "FEMININ"])         # la lecture du modèle n'est jamais écrasée
        sans = S.lignes_v2(rows, {**prof, "genre_depuis_rubrique": False}, ctx)
        self.assertEqual([x["genre"] for x in sans], ["", "", "", "", "FEMININ"])                     # option désactivée : comportement d'avant
        self.assertEqual({k: RB.GENRE_DE_RUBRIQUE[k] for k in ("dix_compagnons", "compagnonnes")}, {"dix_compagnons": "MASCULIN", "compagnonnes": "FEMININ"})
        self.assertNotIn("noms_d_allah", RB.GENRE_DE_RUBRIQUE)
        self.assertNotIn("enfants_du_prophète", RB.GENRE_DE_RUBRIQUE)

    def test_le_profil_hareeri_active_le_genre_depuis_la_rubrique(self):
        self.assertTrue(PR.charger("hareeri_dictionary_of_islamic_names").get("genre_depuis_rubrique"))

    def test_vrai_pdf_hareeri(self):
        pdf = pdf_de("islamic-names-dictionary") or pdf_de("hareeri")
        if not pdf:
            self.skipTest("PDF de Hareeri introuvable (islamic-names-dictionary.pdf)")
        m = RB.construire(pdf, 1, 238)
        attendu = {30: "", 60: "noms_d_allah", 70: "noms_du_messager", 75: "prophètes", 85: "participants_de_badr", 105: "compagnonnes",
                   115: "coraniques_masculins", 150: "coraniques_féminins", 160: "islamiques_masculins", 210: "islamiques_féminins"}
        for p, r in attendu.items():
            self.assertEqual(m[p], r, f"page {p}")


class TestNatif(unittest.TestCase):
    PAGE1 = (" \n29\n \n         BK \n \n0074- EBBEKI,  \nTo, msc. ‘’celui qui se tapit’’ (de beket ‘’se tapir’’)\n \n"
             "0075- SEBBEKI,\nTo, msc., v.d.pr. (sebeki ‘’tapir)\n \n0076- EBEK,\n To, msc., v. de EBBEKI\n \n"
             "0077- BAKA,\nTo, Y, , fém., v.d.pr.,\n \n0713- MENNA,\nTo, fém. et msc., msqpr.\n \n"
             "0578/- UKSEM,\nAnt., msc.\n")
    PAGE2 = "\fBK\n30\n0078- BEKKI,\nAnt., msc. à l. prb. Bawsen, baw-sen ‘’leur père, p. ext.\nleur chef’’, cf. To\nY\nabba ‘’père’’.\n\nMND\n0079- MENNAD,\nM.A, MC, K, msc.\n"

    def entrees(self):
        return EN.parser_corps([(30, self.PAGE1), (31, self.PAGE2)])

    def test_entrees_et_numeros(self):
        e = self.entrees()
        self.assertEqual([x["numéro"] for x in e], [74, 75, 76, 77, 713, 578, 78, 79])
        self.assertEqual(e[0]["nom"], "EBBEKI")
        self.assertEqual(e[0]["description"], "To, msc. ‘’celui qui se tapit’’ (de beket ‘’se tapir’’)")
        self.assertEqual(e[5]["nom"], "UKSEM")                                              # numéro imprimé « 0578/- » (coquille du livre)

    def test_racines_et_numeros_de_page_ignores(self):
        e = {x["numéro"]: x for x in self.entrees()}
        self.assertEqual(e[74]["racine"], "BK")
        self.assertEqual(e[78]["racine"], "BK")
        self.assertEqual(e[79]["racine"], "MND")                                            # titre de racine au milieu d'une page
        for x in e.values():
            self.assertNotIn("29", x["description"].split())
            self.assertNotIn("MND", x["description"])

    def test_description_sur_plusieurs_lignes_et_fragment_majuscule(self):
        d = {x["numéro"]: x for x in self.entrees()}[78]["description"]
        self.assertEqual(d, "Ant., msc. à l. prb. Bawsen, baw-sen ‘’leur père, p. ext. leur chef’’, cf. To Y abba ‘’père’’.")   # « Y » seul n'est pas une racine

    def test_genres(self):
        self.assertEqual(EN.genres_de("To, msc. ‘’celui qui se tapit’’"), ["MASCULIN"])
        self.assertEqual(EN.genres_de("To, Y, , fém., v.d.pr.,"), ["FEMININ"])
        self.assertEqual(EN.genres_de("To, fém. et msc., msqpr."), ["MASCULIN", "FEMININ"])
        self.assertEqual(EN.genres_de("To, msqpr."), [])
        self.assertEqual(EN.genres_de("MC, v.d.pr. ‘’il est msc. ou fém.’’"), [])          # genres cités dans le sens : ignorés
        self.assertEqual(EN.lecture_probable("Ant., msc. à l. prb. Bawsen, baw-sen"), "Bawsen")
        self.assertEqual(EN.lecture_probable("To, msc."), "")

    def test_lignes_internes_et_colonnes_v2(self):
        rows = EN.lignes_internes(self.entrees(), decalage_page=1)
        self.assertEqual(len(rows), 9)                                                       # mixte : 2 lignes
        menna = [r for r in rows if r["id_entrée"] == 713]
        self.assertEqual([r["genre"] for r in menna], ["MASCULIN", "FEMININ"])
        self.assertEqual({r["mixte"] for r in menna}, {"oui"})
        self.assertEqual(rows[0]["page_imprimée"], 29)
        profil = PR.charger("haddadou_prenoms_amazighs")
        v = {x["id_entrée"]: x for x in S.lignes_v2(rows, profil)}
        self.assertEqual((v[74]["source_langue"], v[74]["sens"], v[74]["numéro_imprimé"], v[74]["racine"]), ("To", "celui qui se tapit", "74", "BK"))
        self.assertEqual((v[76]["remarques"], v[78]["lecture_probable"], v[78]["variantes"]), ("v. de EBBEKI", "Bawsen", "Bawsen"))
        self.assertEqual(v[79]["source_langue"], "M.A; MC; K")
        self.assertEqual(S.colonnes_de(profil)[-6:], ["numéro_imprimé", "racine", "source_langue", "lecture_probable", "sens", "remarques"])

    def test_index_recoupement(self):
        index = EN.lire_index(["BAKA, fém., 77       EBEK, msc., 76\nMENNA, msc., 713\nBEKKI, msc., 78\nOUBLIE, msc., 80\n"])
        self.assertEqual(index[713], ("MENNA", {"MASCULIN"}))
        rows = EN.lignes_internes(self.entrees(), 1, index)
        flags = {(r["id_entrée"], f) for r in rows for f in r["à_vérifier"].split("; ") if f}
        self.assertIn((74, "absent_de_l_index"), flags)
        self.assertIn((713, "genre_differe_index"), flags)                                   # fém. et msc. dans le corps, msc. dans l'index
        self.assertNotIn((77, "genre_differe_index"), flags)
        st = EN.statistiques(self.entrees(), index)
        self.assertEqual(st["dans_index_pas_dans_corps"], [80])

    def test_nom_different_dans_lindex_est_signale(self):
        index = EN.lire_index(["EBEK, msc., 74\n"])                                        # le corps imprime EBBEKI sous le n° 74
        rows = EN.lignes_internes(self.entrees(), 1, index)
        self.assertIn("nom_differe_index", [r for r in rows if r["id_entrée"] == 74][0]["à_vérifier"])

    def test_nom_antique_lu_par_sa_lecture_probable_nest_pas_une_divergence(self):
        index = EN.lire_index(["BAWSEN, msc., 78\n"])
        rows = EN.lignes_internes(self.entrees(), 1, index)
        self.assertNotIn("nom_differe_index", [r for r in rows if r["id_entrée"] == 78][0]["à_vérifier"])

    def test_statistiques(self):
        st = EN.statistiques(self.entrees(), None)
        self.assertEqual((st["entrées"], st["numéro_max"]), (8, 713))
        self.assertEqual(st["numéros_absents"][:3], [1, 2, 3])                                # les trous de numérotation sont listés
        self.assertEqual(st["numéros_en_double"], [])
        self.assertEqual(st["sans_genre"], 0)

    def test_pdf_sans_texte_refuse(self):
        try:
            import pymupdf as fitz
        except ImportError:   # anciennes versions de PyMuPDF
            import fitz
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        chemin = os.path.join(tmp, "vide.pdf")
        d = fitz.open()
        d.new_page()
        d.save(chemin)
        d.close()
        with self.assertRaisesRegex(ValueError, "pas de couche de texte"):
            EN.extraire_haddadou(chemin, 1, 1)

    def test_commande_extraction_native_sans_declaration(self):
        cfg = X.Config(pdf="", url="", modele="m", sortie=tempfile.mkdtemp())
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(X.extraction_native_cmd(cfg, {"nom": "hakim"}), 2)

    def test_vrai_pdf_haddadou(self):
        pdf = pdf_de("haddadou")
        if not pdf:
            self.skipTest("PDF de Haddadou introuvable (Recueil_de_prénoms_Amazighs_de_M_A_HADDADOU…pdf)")
        rows, st = EN.extraire_haddadou(pdf, 21, 178, (179, 193), 1)
        self.assertEqual((st["entrées"], st["numéro_max"]), (1117, 1117))
        self.assertEqual(st["numéros_absents"], [725])
        self.assertEqual(st["numéros_en_double"], [425])
        e1 = [r for r in rows if r["id_entrée"] == 1][0]
        self.assertEqual((e1["prénom_fr"], e1["prénoms_équivalents"], e1["_extra"]["racine"], e1["page_pdf"]), ("BWSN", "Bawsen", "B", 21))
        e74 = [r for r in rows if r["id_entrée"] == 74][0]
        self.assertEqual((e74["prénom_fr"], e74["_extra"]["racine"], e74["page_pdf"]), ("EBBEKI", "BK", 30))
        self.assertEqual(len([r for r in rows if r["id_entrée"] == 713]), 2)

    def test_vrai_pdf_haddadou_bout_en_bout(self):
        pdf = pdf_de("haddadou")
        if not pdf:
            self.skipTest("PDF de Haddadou introuvable")
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        with contextlib.redirect_stdout(io.StringIO()):
            code = X.main([pdf, "--profil", "haddadou_prenoms_amazighs", "--sortie", tmp, "--extraction-native"])
        self.assertEqual(code, 0)
        with open(os.path.join(tmp, "prenoms_haddadou.csv"), encoding="utf-8-sig", newline="") as f:
            lignes = list(csv.DictReader(f))
        self.assertEqual(len(lignes), 1129)
        self.assertEqual(len({x["id_ligne"] for x in lignes}), 1129)
        self.assertTrue(os.path.isfile(os.path.join(tmp, "extraction_native_stats.json")))
        self.assertTrue(os.path.isfile(os.path.join(tmp, "prenoms_arabes.csv")))             # historique aussi (les-deux par défaut)


if __name__ == "__main__":
    unittest.main(verbosity=1)
