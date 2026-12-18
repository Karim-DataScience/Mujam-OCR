# REPRISE — Extraction du « Livre des prénoms arabes » (état au 20 oct. 2026, version 4.3.1)

> À donner tel quel dans une nouvelle discussion, avec `extraction_prenoms_llm_v4_2.zip` (tout le code), le PDF du livre et, si tu en as,
> le dernier **rapport de debug** (`python extraire_prenoms_llm.py --rapport`). Le bas du document contient un prompt prêt à coller.

## 1. Objectif et contexte

- **But** : extraire en CSV / Excel / JSON tout le dictionnaire du PDF scanné `lelivredesprenom0000geof.pdf` (« Le livre des prénoms arabes », Y. et N. Geoffroy,
  448 pages, **images sans couche de texte**, dictionnaire = pages PDF 53-338, page imprimée = page PDF − 4).
- **Format voulu** : une ligne par prénom (« Youssouf/Youssef » → deux lignes) avec `prénom_fr`, `prénom_arab_diacritiques` (arabe voyellé), `genre`
  (`MASCULIN`/`FEMININ`), `description_en_français`, + colonnes d'équivalents (autres orthographes, forme associée, équivalent étranger, translittération, thème, pages, drapeaux `à_vérifier`).
- **Machine de l'utilisateur** : Windows, Ryzen 9 9955HX, RTX 5070 Ti (12 Go de VRAM d'après le README de l'ancienne v2), 32 Go de RAM ; LM Studio avec
  `prism-ml/bonsai-27b` (Qwen3.6 27B quantifié ternaire/1-bit, vision, **réflexion activée par défaut**). Il mesurait **~8 tok/s** et des générations qui ne finissaient pas.
- **Souhaits exprimés** : un fichier de logs pour faciliter le dev/les corrections ; une interface CLI/TUI pour tout gérer ; **mélanger plusieurs méthodes**
  (LM Studio, Tesseract, éventuellement Unlimited-OCR de Baidu) en **comprenant la structure des pages** (recadrer, envoyer des zones, une tâche par spécialité) pour gagner en temps et en calcul.

## 2. Historique des versions

| Version | Contenu |
|---|---|
| v2 (fournie par l'utilisateur) | Tesseract + EasyOCR, résultats jugés imprécis |
| v3 | page entière → modèle de vision via LM Studio, JSON, cache par page |
| v4 / v4.1 | streaming, réflexion coupée (`reasoning: "off"`), budget de contexte, calibrage de l'image, abandon sur boucle/silence, reprise, **journaux** (`.log` + `.jsonl`), `--rapport`, **TUI Textual**, configuration `prenoms_config.json` |
| **v4.2** | **lecture hybride** : mise en page par traitement d'image + Tesseract + feuille de recadrages lue par le modèle de vision, repli automatique sur la page entière |

## 3. Fichiers (dans le zip)

`extraire_prenoms_llm.py` (moteur, CLI, journaux, config, rapport) · `prenoms_tui.py` (TUI) · `mise_en_page.py` (zones d'une page) ·
`lecture_hybride.py` (Tesseract, feuille, fusion) · `verite_terrain.py` (4 pages lues à l'œil pour `--autotest`) · `test_extraire_prenoms_llm.py`,
`test_prenoms_tui.py` · `README.md` · `requirements.txt` · `lancer.bat` · `analyse/stats_pages.json` (analyse de mise en page des 286 pages).

Tests : `python test_extraire_prenoms_llm.py` (129 tests, ≈ 3 min) et `python test_prenoms_tui.py` (23 tests, ≈ 2 min), sans LM Studio ni GPU (faux serveur
LM Studio : API native + OpenAI, streaming, pannes). Les tests de bout en bout utilisent le vrai PDF (`PDF_LIVRE` ou `livre.pdf` à côté) et Tesseract (ignorés s'il manque).
**Jamais testé** : un vrai LM Studio, la TUI sur Windows, la qualité de lecture du modèle sur les feuilles.

## 4. Constats établis (avec chiffres)

**Résultat de la v4 fourni par l'utilisateur** (`prenoms_arabes.csv`, 180 lignes, pages 55-77) et sortie brute `p055_b2.txt` :
- structure : orthographes empilées d'un même prénom lues comme des prénoms distincts, parfois avec le mauvais genre (`Adame` FEMININ), et **arabe vide** pour la 2ᵉ orthographe (`Haoua`, `Ralilallah`…) ;
- arabe : lettres confondues (خليم pour خليل, طوط pour لوط, أوب pour أيوب, رخمة pour رحمة, هُد pour هود, حاجر pour هاجر), intrusions cyrilliques/latines (`أдамه`, `سarah`), **32 % des lignes sans aucune voyelle** ;
- descriptions : césures non recollées (`islami-que`, `Co-ran`, 19 cas), accents faux (`Àdam`, `Idrís`, `Ħawâ'`), mot « corrigé » (`roux` → `rouge`) ;
- pages 63-71 : de vraies entrées dans une mise en page **sans légende** « MASCULIN / FEMININ » (suites de rubrique).

**Mise en page par traitement d'image (`mise_en_page.py`)** — validée sur les 286 pages : 271 pages d'entrées sans anomalie, 15 pages de texte (54, 62, 82, 92, 112, 134, 136,
164, 198, 222, 250, 280, 288, 290, 330), 0 échec ; **1 708 entrées, 2 253 blocs de prénoms** (la couverture annonce « plus de 2 200 prénoms »), 939 orthographes empilées,
3 192 formes (l'ancienne v2 : ≈ 3 240) ; ≈ 0,65 s/page. Sur les pages 55-61 et 72-75, les comptes d'entrées et de formes sont **identiques** à ceux du modèle ; le modèle avait
raté des entrées en fin de page 76-77. Principes : légende = filets de soulignement (ou ligne mixte noir/rouge) ; **genre = couleur** (noir/rouge) ; ligne de nom = latin puis arabe de même
couleur (le 1ᵉʳ amas est le français, les suivants l'arabe) ; orthographe empilée = ligne latine alignée sous un nom, aussi épaisse ; définition = le reste ; filet de notes (zone < 16 % de la
largeur, bas de page) ignoré ; sous-titres à puce rouge = « textes libres » ignorés (102 sur le livre, à vérifier au besoin).

**Tesseract 5.3** (`fra`, modèle `best` ≈ 4 Mo) sur les définitions : français courant quasi parfait ; il **perd** les signes de la translittération (Â→A, î→i, ḥ/ḍ→h/d, È→E,
« Il » lu « 11 », ê→é) ; 0,15-0,4 s par paragraphe, 2,5-8 s par page. Le modèle `fra` rapide (apt) fait plus d'erreurs (« rüuge », « roseant »). → la « tête » de chaque définition
(texte avant « : ») est relue par le modèle de vision sur un recadrage minuscule, avec la lecture de Tesseract comme indice.

**Unlimited-OCR (Baidu, juin 2026, MIT)** — non testé (pas de GPU/Hugging Face dans le bac à sable). Modèle de « document parsing » de type DeepSeek-OCR, pensé pour les documents longs ;
inférence Transformers (torch 2.10, CUDA 12.9), vLLM ou SGLang ; sortie avec balises `<|det|>type [x1,y1,x2,y2]<|/det|>`. Réserves : serveur séparé (pas dans LM Studio), **VRAM à partager** avec
le modèle de 27 B sur 12 Go (déchargement alterné), pas de preuve sur l'**arabe voyellé calligraphique**. Utilité probable : remplacer Tesseract pour le corps français (gain incertain), pas la lecture de l'arabe.
Piste : un connecteur « moteur OCR HTTP » (API compatible OpenAI) + banc d'essai, à n'activer que si l'autotest montre un gain.

**Vitesse (8 tok/s)** — hypothèse : calcul au moins en partie sur CPU (7 Go lus à ≈ 85 Go/s ≈ 8-12 tok/s). Causes à vérifier avec `--diagnostic` : « GPU Offload » incomplet, runtime llama.cpp CUDA de LM Studio
trop ancien pour le format Q2_0/ternaire, VRAM saturée (débordement silencieux), mode Silencieux. Le diagnostic mesure aussi le préremplissage (< 150 jetons/s = CPU).

## 5. Décisions de conception à connaître

- Cache par page dans `sortie_llm/cache/pNNN.json`, **empreinte** = prompt + consigne + modèle + découpe + nettoyage + max_cote + tokens_image + **méthode** (changer l'un recalcule) ; `--refaire`, `--export` (garde les caches périmés), `--statut`.
- Sortie moteur = entrées normalisées `{prenoms: [{genre, orthographes, arabe}], description, description_incomplete}` ; `assembler()` fusionne les suites de définitions d'une page à l'autre ; `exploser()` fait une ligne par orthographe.
- Hybride : `etat.hybride` décidé au démarrage (`preparer_hybride`) ; par page : `lire_page` (CPU) → si `page_texte` : aucune requête ; si `problemes` : **repli** page entière ; sinon feuille (images `A1…` arabe, `T1…` têtes, indices = lecture Tesseract/orthographes)
  → JSON `{A1: …, T1: …}` → `appliquer_feuille` (fusion de tête si les lettres de base concordent à ≥ 80 %, propagation des diacritiques de la tête dans le corps). Feuille illisible après `--essais` → repli.
- Journaux : `sortie_llm/logs/*.log|jsonl` (secrets masqués), `--rapport` → zip sans PDF ni image. TUI : tout passe par le moteur ; `Controle` = pont (arrêt, activité, progression).
- Pièges rencontrés : Textual réactive l'onglet d'un widget qui prend le focus (corrigé par `Onglets._on_tab_pane_focused`) ; `RichLog` d'un onglet jamais affiché garde ses lignes en attente ; sous Windows Ctrl+C
  ne coupe pas un verrou bloquant (attente par pas de 0,5 s) ; **le bac à sable de l'assistant peut être réinitialisé : tout est dans le zip**.

## 6. Prochaines étapes (par priorité)

1. **Sur la machine de l'utilisateur** : installer Tesseract (UB Mannheim, français) + `pip install -r requirements.txt` ; `--diagnostic livre.pdf` ; `livre.pdf --autotest --methode hybride` puis `--methode vlm` (comparer score et durée) ; envoyer le **zip `--rapport`**.
2. **Qualité de l'arabe** : regarder les feuilles réellement envoyées (`--sauver-images` garde maintenant les feuilles dans `sortie_llm/images/pNNN_feuille.png`) ; tester hauteur des recadrages (150 px), image non nettoyée (voyelles fines), indice de prénom.
3. **Vérifier l'arabe par la translittération** : la tête (« Nâḍil ») détermine presque les lettres arabes (schéma de translittération du livre, p. 46 du PDF) → squelette attendu vs lecture du modèle, drapeau en cas d'écart.
4. **Lexique global des diacritiques** : au moment de l'export, appliquer à toutes les définitions les formes validées des têtes (Adam → Âdam dans « fils d'Adam ») ; propagation actuelle limitée à une même définition.
5. **Unlimited-OCR / autre moteur** : connecteur HTTP + banc d'essai par type de zone (nom, tête, corps, arabe) sur les pages de vérité terrain ; n'adopter que s'il bat Tesseract.
6. **Étendre la vérité terrain** (10 pages avec diacritiques lus à l'œil) pour mesurer au-delà de 4 pages.
7. **TUI** : colonne « méthode » (hybride/vlm) dans Pages, bouton « Relire avec le modèle seul », réglage `--paralleles` guidé ; **README/GPU** : retour du diagnostic de l'utilisateur.
8. Vérifs ponctuelles : pages 63-71 (sans légende), les 102 « textes libres » (aucune entrée perdue ?), entrées en bas de page (`description_incomplete`), `--decoupe 2` (incompatible avec l'hybride).

## 7. Prompt à coller dans la nouvelle discussion

(Périmé : voir **§23**, prompt à jour et complet.)

## 8. Journal du 20 oct. 2026 (premier vrai run de la v4.2 sur la machine de l'utilisateur) — analyse et correctifs v4.2.1

Constats (journal TUI `20261020_100209_tui`, p053-p071, bonsai-27b, Tesseract 5.5.3, sans réflexion) :
- **Le moteur hybride fonctionne** : lecture locale 1-3 s/page, feuille de recadrages = 1 requête de 100-200 jetons (≈ 25 s/page) contre ≈ 70 s pour la page entière ; **17 tok/s** (contre ~8 avant).
- **6 pages sur 18 sont retombées sur la page entière à tort** : le contrôle « la définition commence par Tête : » était trop strict face au bruit d'OCR (`Nüûh (Noé) :'de`, `Dhüûün-n-nûn :lhomnie`,
  puce rouge lue `#`, ʿayn lu `*`, `Al-Yasa®`, `Shaymâ”`). Corrigé : `tete_plausible()` + `nettoyer_debut()` dans `lecture_hybride.py` (3 tests ajoutés). Rejoué sur p55-75 : 0 repli injustifié (21 pages).
- p053 = page de titre de section (« 1. LES PROPHÈTES », avec transparence du verso) : la mise en page y voit de fausses entrées → repli → le modèle répond `[]` (correct) ; coût ≈ 10 s, sans conséquence.
- **GPU** : le diagnostic a relevé contexte chargé 120 839, « Max Concurrent Predictions » 4, lot 512, VRAM 11,8/12,2 Go (presque pleine) → à corriger dans LM Studio (contexte 12288, parallèle 1, lot 1024) ;
  préremplissage lent (≈ 140 jetons/s sur la feuille) = symptôme de VRAM saturée. Non encore appliqué au moment du run.
- Le journal s'arrête à p071 (interrompu par l'utilisateur) : aucun export complet n'a été produit.

Suite (même jour) : banc de lecture locale rejoué sur 240 des 286 pages (Tesseract 5.3) : 25 pages signalées (≈ 10 %, contre 6/18 = 33 % avant correctif) ; les restes sont surtout
des pages d'ouverture de section avec citation « “ … » (repli normal, le modèle répond `[]`) et quelques têtes à formes multiples. Affinements : `tete_plausible` accepte `, ; /` et chiffres dans la tête,
refuse un guillemet initial suivi d'une espace (citation) ; un `“`/`"` collé à une lettre = ʿayn mal lu (« “Abd » -> « ʿAbd »). Rejoué sur p56/60/61/66/67/71/73 : 0 repli. Tests : 132 (moteur) + 23 (TUI) OK.
À faire côté utilisateur : recharger le modèle dans LM Studio (contexte 12288, parallèle 1, lot 1024), relancer `--autotest --methode hybride`, puis envoyer le `--rapport`.

## 9. v4.3.0-4.3.1 — vérification de l'arabe par la translittération (20 oct. 2026)

Constat sur tes sorties : 4.2 = run **hybride** (154 p., 1 878 lignes ; orthographes empilées bien groupées, mais 402 lignes sans voyelle, 21 avec lettres latines/cyrilliques, erreurs de lettres, tanwins parasites) ;
4.2.1 = run **modèle seul** (≈ 600 jetons/page, 10 p.) : orthographes empilées mal rattachées (genre FEMININ + arabe vide), lettres confondues (Yaqoub يَقُوب, Youssef يُسُوف…).
Ajouts : `verif_arabe.py` — squelette attendu d'après la translittération de la tête (ambiguïtés admises : s=س/ص, t=ت/ط, d=د/ض, h=ه/ح, sh=ش ou س+ح, ʿ/’, article assimilé, variantes « Fâdil / Fâdila »),
alignement pondéré avec le squelette lu, drapeau **`arabe_incoherent_translit`** (seuil 0,5) avec indice (« lu … ; attendu ≈ … »), retrait du **tanwin final** (hallucination du modèle), indice de translittération
ajouté à chaque recadrage arabe de la feuille. Mesure sur les 1 116 lectures du run 4.2 évaluables : 24 % signalées ; l'échantillon relu à la main est en grande majorité de vraies erreurs
(Mukhtâr→زُبَيْدَة, ʿImâd ad-Dîn→فَيْصَل, Manşûr→مَنسُور avec س au lieu de ص, Mundhir→مُنْدِر avec د au lieu de ذ…), quelques faux positifs (translittération du livre mal lue par Tesseract : « Ghivâth », « Mazâvà »).
**Limites** : une confusion entre deux lettres admises par la table (ش lu pour س+ح) ou un و mal placé (Yúsuf→يُسُوف, coût 0,4) passe sous le seuil ; le drapeau ne corrige rien.
**Pas encore fait (prochaine étape)** : relecture ciblée — renvoyer au modèle uniquement les recadrages signalés, avec « lecture précédente incohérente, attendu ≈ … », réflexion activée ; vote entre deux modèles (bonsai + gemma-4-12b-qat) ; test de gemma sur les 4 pages de vérité terrain.
Tests : 137 (moteur) + 23 (TUI).

## 10. v4.3.0 (suite) — audit complet + relecture ciblée (20 oct. 2026)

Voir **AUDIT.md** (constats chiffrés, correctifs, risques résiduels). Ajouts : détection de boucle d'entrées (p. 98 : 8 000 jetons / 550 s / 86 entrées fantômes), dédoublonnage à la lecture et à l'export,
contrôle de complétude contre la mise en page + repli « lecture locale seule » (6 pages à 0 entrée perdues en silence), avertissement d'option répétée en CLI, et **`--relire-arabe`** : relecture AVEC réflexion
des seuls mots arabes incohérents avec la translittération ; adoption seulement si le vérificateur trouve la nouvelle lecture meilleure (gain ≥ 0,25) ; corrections écrites dans le cache (`relectures`).
Ré-export du cache 4.2 avec le nouveau code : 1 878 → 1 791 lignes (87 doublons retirés), 413 lignes « arabe_incoherent_translit ».
Reste : bouton TUI pour `--relire-arabe` ; vote bonsai / gemma-4-12b-qat ; relecture du corps français ; vérité terrain étendue ; lancer l'extraction hybride complète (≈ 40 min) puis la relecture.
Tests : 142 (moteur) + 23 (TUI).

Note de livraison : le premier zip « v4_3_0 » (sans `--relire-arabe`) et le second portaient le même nom ; la version **4.3.1** (zip `extraction_prenoms_llm_v4_3_1.zip`) contient `--relire-arabe` et `AUDIT.md`. Vérification : `python extraire_prenoms_llm.py --version` doit afficher 4.3.1.

## 11. v4.3.2 — comparaison automatique de modèles (27 oct. 2026)
`comparer_modeles.py` (charge/décharge via `lms`, autotest + relecture ciblée par modèle, chaîne, rapport md/json) ; `trouver_pdf` (le PDF du dossier est retrouvé si le nom donné n'existe pas — erreur rencontrée avec « livre.pdf ») ;
l'autotest écrit `score.json`, la relecture `relecture_stats.json`. Tests : `test_comparer_modeles.py` (5) en plus de 142 + 23. Jamais testé sur un vrai LM Studio.

## 12. v4.3.3 — premiers résultats de comparaison (28 oct. 2026)
Autotest (4 p.) : **gemma-4-12b-qat 22/22 arabe exact, 35/35 voyelles, 7,9 s/p** ; bonsai-27b 10/22, 14/35, 9,1 s/p ; ornith-1.0-9b 17/22 mais 20/35 vedettes et 47,7 s/p (structure ratée, lent).
Relecture avec réflexion : **18 requêtes sur 18 (3 modèles) ont épuisé le budget de réflexion (1 500 jetons, en anglais, vérification lettre par lettre) sans rendre de réponse -> 0 correction.** Corrigé : relecture SANS réflexion par défaut
(`--reflexion oui` pour la forcer), lectures refusées renvoyées en indice. Prochaine étape : extraction complète avec gemma-4-12b-qat (≈ 38 min estimées) puis `--relire-arabe --modele google/gemma-4-12b-qat`.

## 13. v4.3.4 — run complet gemma-4-12b-qat vs bonsai-27b (28 oct. 2026) et correction d'une erreur de ma part
Run complet hybride (286 p., 271 pages d'entrées, ≈ 40 min) : **gemma 3 165 lignes, 4,0 % d'arabe incohérent avec la translittération, 108 sans voyelle, 15 sans arabe, 2 avec lettres latines** ;
**bonsai 3 156 lignes, 25,8 % incohérent, 1 301 sans voyelle, 334 sans arabe, 21 latines**. ornith-1.0-9b arrêté p. 65 (lent, 15 % incohérent, structure ratée). -> **gemma-4-12b-qat est le lecteur à utiliser.**
Erreur corrigée : les 11 pages « lecture locale » (53, 81, 111, 135, 163, 197, 221, 249, 279, 289, 329) sont des pages de TITRE de section ; mon « rescue » y fabriquait des entrées fantômes. Désormais réponse vide valide = acceptée ; caches locaux anciens ignorés à l'export.
Vérificateur affiné (-Allâh, ʻt final de mot = ة, y lu v par l'OCR, ș/š/ż, double lam de l'article) : faux positifs retirés (gemma 7,5 % -> 4,0 %). Les incohérences restantes sont surtout des TÊTES mal lues (Gjhâin, Wabhîd, Safivv-AÏlâh) et quelques vraies erreurs (Ghivâth→غِيَاص).
Reste : relecture des ≈ 119 mots signalés avec gemma (sans réflexion) ; relecture des têtes par le modèle ; corps français ; 26 pages en repli page entière (≈ 9 %).

## 14. v4.4.0 — revue manuelle + relecture des têtes (28 oct. 2026)
Relecture gemma des 72 mots signalés (sans réflexion, 508 s) : 11 corrigés, 62 restent ; réflexion jamais utilisée dans l'extraction ni la relecture (0 jeton) : seule la comparaison l'avait essayée (budget épuisé, 0 réponse).
Cause des restes (vérifiée sur les recadrages) : surtout des TÊTES mal lues par Tesseract (Khalil-ATâR, Safivv-AÏlâh) alors que l'arabe de gemma est juste ; quelques vraies erreurs (Ghiyâth lu غِيَاص). Ajouts : arbitrage de tête par l'arabe (extraction + `--relire-tetes`),
`revue_manuelle.py` (`--exporter-problemes`, `--appliquer-corrections`), coût de l'alef suscrit abaissé (طه, الله), journal `relecture_mot` / `relecture_tete` (lectures proposées). Taux d'incohérence gemma 3,6 %.
Tests : 145 + 10 (revue) + 23 (TUI) + 5 (comparateur).

## 15. v4.4.1 — premier retour de la revue manuelle (29 oct. 2026)
`--relire-tetes` sur le cache gemma : 31 têtes corrigées sur 56 suspectes (388 s). Export des problèmes : 96 mots (66 sans voyelles, 29 incohérents, 1 non arabe). corrections.csv rendu par l'utilisateur : 96 lignes, 87 arabes corrigés, 18 translittérations corrigées, 0 identifiant inconnu.
`--appliquer-corrections` signale maintenant les corrections à revoir (faute de frappe possible : كُحَيْلَاة pour Kuḥaylâ', مجير sans voyelle, translittération « Tufayi » mal lue). Vérificateur : forme féminine d'une tête masculine (ة finale facultative), « ou », hamza porté (Lu'lu'), ة pour â final (Ṣafwâ).
Reste : 79 drapeaux `genre_a_verifier` (surtout des prénoms « mixtes » ou masculins en ة : à traiter ou à neutraliser), 26 `sans_point_final`, 11 pages avec < 3 entrées, 5 suites de définition orphelines, ~9 % de pages en repli page entière.

## 16. v4.5.0 — français des définitions, prénoms mixtes (29 oct. 2026)
Audit de la sortie finale gemma (3 165 lignes, 116 « à vérifier ») : structure et arabe OK ; **français Tesseract = point faible** (≈ 17 % des définitions avec ≥ 1 faute probable, borne haute ; 5 % des mots).
Ajouts : `verif_francais.py` (suspect = hors dictionnaire fr + rare dans le corpus + hors lexique du domaine ; fusion mot à mot conservatrice), `--relire-corps` (feuille de paragraphes D1…, `EntreeLue.def_box`),
colonne `mixte`, drapeau de genre neutralisé pour les mixtes (167 entrées mixtes = 205 des 211 « doublons »). Les définitions déjà relues par le modèle ne sont pas réessayées (mots identiques = légitimes).
Reste : 5 suites de définition orphelines (p. 63, 93, 96, 228, 320), 11 pages à < 3 entrées, 44 `genre_a_verifier` non mixtes, 2 corrections manuelles à revoir (p191-e7-b1, p153-e7-b1), qualité réelle de `--relire-corps` à mesurer sur ton LM Studio.

## 17. v4.5.1 — premier run de `--relire-corps` (1er nov. 2026)
Run : 285 définitions ciblées, 198 mots corrigés, durée 2 h 04 dont ≈ 1 h 30 PERDUES : à partir de p. 332, LM Studio est resté muet (`stall` 300 s × 3 essais ≈ 909 s par page, 6 pages : 332, 334-338) sans aucun avertissement
(le code ne journalisait pas l'abandon « silence »). Correctif : `_garde_silence` (2 silences de suite -> ErreurFatale claire, pages déjà traitées conservées) dans `--relire-arabe/-tetes/-corps`.
Qualité (liste des 198 changements relue) : très majoritairement justes (seroiteur→serviteur, lunnière→lumière, fennne→femme, bonlieur→bonheur, intriédiatement→immédiatement…) ; ratés possibles sur les mots courts (sen→son, bou→bon, sir→sûr, nine→mine) et une apostrophe typographique redressée (aujourd’hui) :
corrigés (mots < 4 lettres jamais remplacés ; apostrophes ignorées). Définitions avec ≥ 1 mot suspect : 300 (18,0 %) -> 146 (8,8 %) ; mots suspects 370 -> 176 (5,3 % -> 2,5 %) ; le reste = translittérations en italique légitimes + pages 332-338 non traitées.
À refaire : relancer `--relire-corps` (ne traite que ce qui reste, quelques minutes). Export final : 3 165 lignes, 79 « à vérifier » (42 genre_a_verifier non mixtes, 26 sans_point_final, 5 description_coupee, 4 caracteres_suspects…).

## 18. v4.5.2 — 2ᵉ passe de `--relire-corps` (1er nov. 2026)
2ᵉ passe : 131 définitions / 156 mots suspects ; seulement 5 mots corrigés (632 s ; pages 332-338 enfin traitées). Diagnostic : le prompt envoyé au modèle ne contenait PAS l'indice Tesseract (pas d'ancrage) ; les mots restants sont soit légitimes
(≈ 130 : translittérations en italique, mots rares : jujube, houri, gnose…), soit des fautes (≈ 35 : fennne, femine, lunnère, honime, oinbre, nuilieu, parfun, forrnée…) que l'ancienne fusion ne pouvait pas corriger : (1) alignement `difflib` mot pour mot
(une différence voisine fusionnait les blocs et bloquait le remplacement) ; (2) un mot proposé avec élision (l'homme, l'hyacinthe) était jugé « inconnu » ; (3) « guidance » (2 occurrences) refusé car seuil de fréquence 3.
Corrigé : alignement par fenêtre de ± 4 mots autour de la position estimée, élisions décomposées, mot du modèle accepté s'il apparaît ≥ 2 fois dans le corpus. À relancer : `--relire-corps` (≈ 10 min). Les ≈ 130 mots légitimes resteront « suspects » (aucun effet).

## 19. v4.5.3 — entrées perdues par la mise en page (1er nov. 2026)
3ᵉ passe `--relire-corps` (v4.5.2 confirmée) : 17 mots corrigés sur 151 suspects (540 s) ; le français a convergé (reste ≈ 134 mots, surtout légitimes).
Investigation des « suites orphelines » : p. 63 et 93 = vrais paragraphes de texte (à ignorer) ; **p. 96 (Abdelmoumine), p. 320 (Ousfour/Ousfoura) = vraies entrées perdues**, et ≈ 18 autres pages perdaient 1 entrée sans signalement.
Causes : `HAUT_MAX_NOM` 95 < arabe de 97 px ; ligne de nom noire en un seul amas (trait épais ≥ 1,6, largeur 560-900 px). Corrections dans `mise_en_page.py` ; total du livre 1 708 → 1 720 entrées.
À faire : `--completer-pages` (relit les ≈ 20 pages concernées), puis relancer `--relire-tetes`, `--relire-arabe`, `--relire-corps` (7 pages avaient déjà des relectures auto : 60, 96, 105, 157, 183, 229, 293), puis `--exporter-problemes` pour les nouvelles entrées.

## 20. v4.5.4 — `--completer-pages` appliqué, voyelles finales (2 nov. 2026)
`--completer-pages` : 19 pages refaites en 5 min, 3 165 -> 3 201 lignes (1 665 -> 1 684 entrées), les 8 entrées contrôlées sont récupérées avec un arabe juste ; seule 1 des 264 lignes de ces pages porte un drapeau (genre) ; 75 « à vérifier » au total.
Constat sur le scan (p. 56, 59, 101) : le livre n'imprime AUCUNE voyelle de déclinaison finale (نُوح, إِبْرَاهِيم, خَلِيل الله) ; gemma en ajoutait 219 dammas + 111 kasras sur le dernier mot et 191 dammas dans les annexions (≈ 430 lignes, 13 %) ;
les 96 mots saisis à la main n'ont aucune marque finale (sauf طَهَ : fatha, conservée). Correctif : `normaliser_arabe_export` à l'export + consigne dans les prompts. Reste : relancer `--relire-tetes/-arabe/-corps` sur les 19 pages refaites, `--exporter-problemes`.

## 21. v5.0.0 — profils de documents (3 nov. 2026) — ÉTAT DE FIN DE DISCUSSION
Livré dans ce zip : `profils.py`, `profils/*.json` (9 profils), options `--profil` / `--lister-profils`, détection du PDF par son nom, `profil_utilise.json` écrit dans le dossier de sortie, repli sur le seul modèle chargé quand `--modele` n'est pas précisé,
`THEMES_ACTIFS` (thèmes du Livre des prénoms arabes désactivés pour les autres documents), tests `test_profils.py`. Un reset du bac à sable a effacé une première version de ce travail : refaite à partir du zip 4.5.4.
**Jamais testé avec un vrai LM Studio** : les 7 profils autres que Geoffroy (prompts écrits d'après des captures de pages : Abdur Rahman tableau 3 colonnes ; Hakim 4 colonnes ; Usmani liste « Nom : arabe / sens » avec Male/Female Names ; Pénoncourt « Nom (arabe) : définition » par sections Masculin/Féminin ;
Hareeri noms d'Allah puis prénoms ; Haddadou entrées numérotées « 0297- NOM, To, fém. » sans arabe ; Treasury = PHOTOS de livre ouvert, deux pages par image).
Plages de pages (PDF) : Abdur 7-147 (décalage -2) ; Hakim 19-161 (+2) ; Usmani 1-fin (-1, non vérifié) ; Pénoncourt 17-241 (+2) ; Hareeri 17-237 (0) ; Haddadou 21-178 (+1, index 179-193 exclu) ; Treasury 1-fin (0).
Le livre « Le livre des prénoms arabes » est TERMINÉ pour l'essentiel (3 201 lignes, 1 684 entrées, 75 lignes « à vérifier » ; relecture du français convergée ; 19 pages complétées ; voyelles finales de déclinaison retirées à l'export) ; restent mineurs :
2 corrections manuelles à revoir (p191-e7-b1 كُحَيْلَاء ?, p153-e7-b1 مُجِير ?), `--relire-corps` à relancer avec `--modele google/gemma-4-12b-qat` sur les 19 pages refaites (124 définitions suspectes dont la plupart légitimes), 42 genre_a_verifier non mixtes, 11 pages courtes non examinées.

## 21 bis. v5.1.0 — la TUI applique les profils (4 nov. 2026)
- **Bug** : `choisir_profil` / `appliquer_profil` n'étaient appelés que par `main()` ; la TUI appelait `construire_cfg` directement -> toujours pages 53-338, prompt de Geoffroy, `sortie_llm`, quel que soit le PDF.
- **Correctif** : `cfg_avec_profil(a, args)` (moteur) = chemin unique CLI + TUI ; `memoriser_profil` ; `reinitialiser_profil` (changer de profil sans relancer ne garde plus le décalage / l'exemple du précédent) ; champ « Profil du document » dans Réglages (clé `profil` de la configuration) ; l'Accueil affiche le profil.
- **Garde-fous** : `controler_dossier_profil` refuse de mélanger deux documents dans un dossier ; `--autotest` refusé hors profil Geoffroy.
- **Testé** : `test_profil_choix.py` (14 tests : PDF synthétique + TUI headless), `--statut` et TUI headless sur les 7 PDF réels (profil, plages, nb de pages). 53 tests rapides OK ; moteur 148 OK dont 55 ignorés et TUI 23 ignorés **faute du PDF de Geoffroy dans ce bac à sable** (non rejoués ici : à relancer chez toi).
- **Toujours non testé** : les 7 profils avec un vrai modèle.

## 21 ter. v5.6.0 — benchmark + deuxième passe arabe de la lecture de l'arabe (4 nov. 2026)
- **Constat sur la sortie réelle du profil Abdur Rahman** (81 pages en cache, 1 418 lignes) : 7 pages sur 80 n'ont AUCUN arabe (pages PDF 8, 17, 20, 21, 36, 63, 72 : échec « tout ou rien », pas du bruit de lecture) ; 73 pages sont complètes. Le moteur n'utilise Tesseract que pour le français du livre de Geoffroy (arabe = modèle de vision ; 7 autres profils : modèle seul).
- **Benchmark exécuté par l'utilisateur** (v5.2.0, Gemma-4-12b-qat + EasyOCR ; Tesseract en échec : chemin Windows entre guillemets, corrigé en 5.3.0 par TESSDATA_PREFIX + `--telecharger-tessdata`) : Gemma se TAIT sur 23/64 zones (réponse vide) mais lit à 0,6 % d'erreur quand il répond ; en page entière avec un prompt « liste l'arabe » simple : rappel 96,9 %, CER 0-6 %. **Preuve directe** : la page de l'image 5 (pdf p008, 17 entrées) a 0 arabe dans le cache du profil (prompt d'extraction JSON complet) alors que le prompt « liste l'arabe » la lit à 17/17 (CER 0,7 %). Hypothèses du silence (NON vérifiées) : budget de jetons épuisé par le raisonnement (`finish_reason=length`) ; prompt d'extraction trop chargé. Le benchmark 5.3.0 enregistre `finish_reason` / jetons / raisonnement et relance les réponses vides avec x4 jetons.
- **v5.3.0** : `--complet` / `--vlm` (modèles « vlm » de LM Studio via /api/v0/models), `--sans-crop`, `--echantillon`, `--reprendre`, `--budget-min`, `--decharger`, échauffement hors mesure, abandon après 3 erreurs, sauvegarde après chaque candidat, vote majoritaire, `:indice=easyocr`. 30 tests (`test_benchmark_arabe.py`).
- **v5.4.0 (demande : ne tester QUE les modèles cités, et installer ce qui manque)** : `--cites` = Tesseract fast/best, EasyOCR, PaddleOCR + catalogue `CATALOGUE_CITES` (Gemma 4 12B QAT, Qwen3-VL 8B/2B, Melaraby, InternVL, olmOCR 2, LFM3-VL 2B, Qwen2-VL, Qari-OCR) ; démarre le serveur (`lms server start`), annonce le plan, installe après accord (`--oui`) : pip, `ara.traineddata`, `lms get <terme> --yes` ; voisin installé accepté (InternVL 3.5, Qwen2.5-VL) ; introuvable = signalé, jamais fatal ; rapport limité à la sélection (JSON complet). Cause probable des « langue ara absente » chez l'utilisateur : chemin `D:\Téléchargements` accentué -> `dossier_ascii()` copie les langues dans un dossier ASCII (NON vérifié sous Windows). Mesures page entière déjà faites par l'utilisateur : gemma-4-26b-a4b 100 % / 98,6 % / CER 0,5 % (meilleur), gemma-4-12b-qat 96,9 %, easyocr 92,2 %, gemma-3-12b 90,6 %, gemma-4-12b 78,1 %.
- **NON testé** : `lms get` / `lms server start` / noms de modèles du catalogue (Qwen3-VL 2B, Melaraby, Qari, olmOCR 2, Qwen2-VL, InternVL 2.5 peuvent ne pas exister en GGUF dans LM Studio), pip de PaddleOCR sous Windows ; seulement testés avec de faux `lms` et un faux serveur (40 tests).
- **Résultats `--cites` de l'utilisateur (v5.4.0, API OpenAI donc réflexion NON coupée)** : qwen3-vl-8b crop 4,8 % (90,6 % exacts, 0,49 s/zone) mais page : rappel 82,8 % (usmani 22 %) ; **olmOCR 2 7B** crop 8,9 %, page rappel 98,4 % / précision 95,4 % / CER 2,5 %, 0,17 s/zone (meilleur compromis) ; qwen2.5-vl-7b crop 16,5 % ; Tesseract fast/best (corrigé : OK chez lui) 19 % dont 15,6 % de vides, 4,1 % hors vides, page 0 % ; EasyOCR 37 % ; lfm3-vl-2b 24 % mais 16 s/zone ; **internvl3_5-14b 100 % = invalide** (réponses sans rapport avec l'image : vision mal chargée) ; **gemma-4-12b-qat abandonné** (budget 30 min) car il raisonne : 1 575 jetons de réflexion/réponse, 14 relances. Accord qwen3-vl-8b + olmOCR : 85,9 % des zones à 2,7 % ; oracle 0,4 %. PaddleOCR : échec oneDNN (`ConvertPirAttribute2RuntimeAttribute`).
- **Défauts de l'outil corrigés en 5.5.0** : (1) le benchmark n'utilisait pas les conditions du moteur -> mode « moteur » (API native, réflexion coupée, `lms load --context-length 16384`, X.appeler_llm) ; contexte chargé / réflexion / quant relevés dans le rapport ; (2) « Qari téléchargé » était faux : le téléchargement antérieur d'olmOCR s'est terminé pendant celui de Qari -> un nouveau modèle n'est accepté que s'il correspond au modèle demandé ; (3) doublons (même modèle installé deux fois, 64/64 lectures identiques) et résultats invalides exclus des accords/votes ; (4) catalogue : Qari-OCR 0.2.2.1 (CER 0,059) au lieu de 0.1 (CER 0,77) ; (5) PaddleOCR : `enable_mkldnn=False`, sans modèles annexes (NON testé : modèles hors réseau du bac à sable) ; (6) `--ajouter <id>` / `benchmark/modeles_supplementaires.json`.
- **NON testé** : le mode moteur contre un vrai LM Studio (testé avec de faux `appeler_llm`/`charger`) ; `lms get` ; Paddle.
- **Résultats v5.5.0 (conditions du moteur : API native, réflexion coupée, contexte 16 384 chargé par `lms load`)** : `gemma-4-12b-qat` crop 1,5 % (93,8 % exacts, 0 vide, 0,36 s/zone), page rappel 95,3 % / précision 95,4 % / CER des zones trouvées 2,7 % ; olmOCR 2 7B crop 5,0 %, page 96,9 % / 95,3 % / 3,6 % ; qwen3-vl-8b (Q8) crop 7,4 %, page 78,1 % (usmani 11 %) ; qwen3-vl-2b crop 3,3 % mais page 48,4 % ; qwen2.5-vl-7b 13,6 % ; PaddleOCR (corrigé) 27,8 % ; EasyOCR 37,1 % ; Tesseract 19-20 % (15,6 % de vides, 4-6 % hors vides, page 0 %) ; lfm3-vl-2b 33,2 % (réfléchit 100 % du temps, 840 jetons, 11 s/zone, non coupable) ; internvl3_5-14b 92,2 % = INVALIDE (ne lit pas l'image dans LM Studio). Contexte 16 384 : aucun arrêt « length », donc suffisant pour ces lectures. Qari et Melaraby non installables (Melaraby F16 8,9 Go : téléchargement interrompu par timeout, reprise possible dans LM Studio ; Qari : pas de GGUF dans le catalogue). Accord gemma + qwen3-vl-2b : 90,6 % des zones à 0,6 %. Limite : 64 zones, vérité terrain lue par Claude, captures peu définies ; en page entière Gemma a lu « عبد الواحد » pour « Abd-ul-Ahad » (normalisation vers un nom courant) : le rappel (≤ 34 % d'erreur) ne la voit pas, le CER des zones trouvées si.
- **Décision : lecteur d'arabe = gemma-4-12b-qat (déjà chargé pour l'extraction, aucun échange de modèle), sans réflexion.** Les 7 pages vides du cache Abdur Rahman sont des OMISSIONS (penser=False, 0 jeton de réflexion, entrée normale, sortie plus courte : 641 jetons contre ≈ 1 400), pas un problème de réflexion ni de contexte.
- **v5.6.0 : `--completer-arabe`** (`completer_arabe`, `texte_passe_arabe`, `lignes_numerotees`, `PROMPT_PASSE_ARABE`, `Config.seuil_passe2`, `ARABE_ATTENDU` / clé de profil `arabe_attendu`) : liste numérotée des noms latins -> « numéro. arabe », sans réflexion ; ancrage sur les blocs déjà lus (accord ≥ 70 % sinon page douteuse) ; adoption si `verif_arabe.coherence` < seuil (défaut 0,2) sinon `propositions_arabe` + `passe_arabe.csv` ; ne touche ni les pages hybrides/locales (`--relire-arabe`), ni les blocs `valide`. 20 tests (`test_passe_arabe.py`). Détection vérifiée sur le vrai cache : exactement les 7 pages / 119 blocs.
- **Limite mesurée de `verif_arabe` sur ce profil** : sur 1 287 lectures présentes dans les 73 pages complètes, 68,3 % coût < 0,2 ; 2,9 % entre 0,2 et 0,5 ; **28,7 % ≥ 0,5 alors que celles relues sont correctes** (Afzal / أفضل, Ala-ud-Din / علاء الدين) : calibré pour les translittérations françaises (Geoffroy), pas anglaises. Conséquence : ~⅓ des lectures justes seront refusées par défaut (à valider dans `passe_arabe.csv`) ; et il laisse passer des substitutions plausibles à 0,25. Pistes : calibrer le vérificateur sur l'anglais (z -> ض/ظ, « -ud-Din »), ou adopter à `--seuil-passe2 0.5`.
- **NON testé** : `--completer-arabe` avec un vrai LM Studio (testé avec un modèle simulé et sur le vrai cache avec un modèle muet) ; le mode moteur du benchmark ; `lms get`.
- **À faire (utilisateur)** : `python extraire_prenoms_llm.py "<pdf Abdur Rahman>" --completer-arabe` (relire `passe_arabe.csv`) ; recommencer sur les autres profils « modèle de vision seul » après leurs premières extractions ; éventuellement ajouter olmOCR 2 en second lecteur pour départager les désaccords.
- **v5.6.1 (échec de lancement de l'utilisateur, 8 nov. 2026)** : sa commande `python extraire_prenoms_llm.py "<pdf Abdur Rahman>" --completer-arabe` (texte d'exemple recopié, puis nom avec espaces/parenthèses non protégé) n'atteignait pas la passe. Corrigé : `--profil X` retrouve le PDF du profil dans le dossier courant (`trouver_pdf(chemin, profil)`), message d'erreur explicite (`aide_pdf_introuvable` : exemple recopié, guillemets, liste des PDF présents avec profil reconnu), `--rapport` inclut `passe_arabe.csv` et `passe_arabe_stats.json`. RAPPEL : modèle par défaut du moteur = `prism-ml/bonsai-27b` (≠ Gemma) -> toujours `--modele google/gemma-4-12b-qat` et le charger avant avec `lms load … --context-length 16384`. 11 nouveaux tests (`test_pdf_introuvable.py` + zip rapport).
- **v5.6.2 — 1er retour de l'utilisateur sur `--completer-arabe` (8 nov. 2026, v5.6.1)** : la passe s'est exécutée sans erreur mais « 0 bloc sans arabe sur 0 page du cache » : `D:\Mujam-OCR\sortie_abdur_rahman_dictionary_of_muslim_names` n'a PAS de dossier `cache` (l'extraction de 81 pages, pdf 7-86, avait été faite dans l'ancien dossier `…\extraction_prenoms_llm_v5_1_0\…`). Elle a aussi exporté des fichiers vides (0 prénom). Corrigé : sans cache -> message explicite, code 2, pas d'appel LM Studio, pas d'export, pas de `passe_arabe_stats.json`. **La passe n'a donc toujours pas été exécutée sur de vraies données avec un vrai LM Studio.** Reste à faire : copier l'ancien dossier `cache` dans le nouveau dossier de sortie, relancer `--completer-arabe`, envoyer `--rapport` ; l'extraction des pages 87-147 (61 pages) n'a jamais été faite. 2 tests ajoutés (`TestCacheAbsent`).
- **v5.7.0 (9 nov. 2026) — 1re exécution RÉELLE de `--completer-arabe` (v5.6.1, ancien cache 7-86 de l'utilisateur, 45,6 s)** : 7 pages, 119 blocs, 88 adoptés, 31 refusés, 0 non lu, 0 page douteuse, 7 requêtes. Vérifié sur les images du PDF (pages 17, 20, 21, 36, 63, 72 relues bloc par bloc ; page 8 relue sur la capture) : refus = 26 justes + 5 fausses ; adoptions : ≥ 3 défauts réels sur 88. Étiquettes dans `benchmark/verite_passe_arabe.json`. Autre défaut vu, NON couvert par la passe : page 63, l'extraction n'a lu que 14 entrées sur 15 (le 2e « Abdul Qadir » manque).
- **Recalibrage de `verif_arabe.py`** (voir README « v5.7.0 ») : refus à tort 26 -> 5 sur les 119 lectures, détection inchangée sur corruptions synthétiques, mais motifs réglés sur ces 119 lectures ; limite : ي/و/ا ajouté ou manquant détecté 1 fois sur 2 ; « Mudassir / مدثر » (ث rendu par « s ») échoue depuis toujours (pas une régression). 7 tests (`test_verif_anglais.py`).
- **Appel automatique** : `passe_arabe_auto(cfg, resultats)` appelée à la fin de `_run_pipeline` (extraction ou cache complet) ; `Config.passe_arabe_auto` (défaut True), `--sans-passe-arabe` ; marque `passe_arabe_faite` par page ; `completer_arabe(cfg, ignorer_marques=True)` (la commande explicite réessaie) ; rafraîchit `resultats` pour l'export ; ne lève jamais ; silencieuse si aucune page. 8 tests dont 2 à travers `run_pipeline`.
- **État des caches de l'utilisateur (snapshot all.zip du 8 nov., v5.6.1)** : `sortie_abdur_rahman_…` ré-extrait en entier depuis la TUI (« refaire », pages 5-148, 142 pages, 2 588 entrées, arabe 94,0 %, tout `penser False`, ≈ 25 s/page) SANS la passe ; l'omission est ALÉATOIRE d'une exécution à l'autre (ancien cache : pdf 8, 17, 20, 21, 36, 63, 72 ; nouveau : 17, 20, 63, 73, 87, 102, 110, 113, 146 = 155 blocs). `sortie_treasury_of_muslim_names` (profil photos, 165 pages, 2 868 entrées, arabe 97,3 %) : 5 pages sans arabe (29, 36, 46, 101, 164 = 81 blocs), 8 pages partielles (13, 29, 39, 67, 81, 104, 105, 134 ; 3 par `boucle_reponse` ; tokens 576-2255 sur 8000 : le message « augmente --max-tokens » est trompeur pour ces cas), 21 pages sans entrée (couverture / fin).
- **À faire (utilisateur)** : lancer `--completer-arabe` sur les deux caches (ou simplement relancer « Lancer / reprendre » en v5.7.0 : la passe est automatique), relire `passe_arabe.csv`, refaire les 8 pages partielles Treasury (TUI, onglet Pages : « Cocher à refaire » puis « Refaire sans réfl. »), envoyer `--rapport`.
- **NON testé** : la passe automatique et la consigne « sens de lecture » avec un vrai LM Studio ; la passe sur le profil Treasury (photos de biais).
- **v5.8.0 (18-19 nov. 2026) — retour des 2 rapports `--completer-arabe` (v5.7.0)** : (1) **Abdur Rahman : 9 pages, 155 blocs, 0 adopté, 155 « non lus »** : cause = `prenoms_config.json` mémorisait `pdf = TREASURY OF MUSLIM NAMES.pdf` (existant) ; `--profil abdur…` sans PDF l'a repris (mon recours « le profil retrouve son PDF » ne jouait que pour un fichier INEXISTANT) ; entrée 1 477 jetons au lieu de ≈ 775. Défaut de conception du moteur, pas du modèle. CORRIGÉ : `pdf_pour_profil` (profil explicite impose son PDF, CLI et TUI via `cfg_avec_profil`), `pdf_correspond_au_cache` (texte intégré : bon PDF 142/142 pages ≥ 0,3 ; mauvais PDF 0/139 ; Treasury bon PDF 137/139), arrêt code 2 si > 50 % des pages incohérentes, erreur « aucune lecture exploitable ». (2) **Treasury : 81 blocs, 51 adoptés, 28 refusés, 2 non lus**, vérifié sur les images : p46 = 24 lectures dont 23 justes, 20 adoptées toutes justes, 4 refusées (2 faux refus « Mani », « Mueed » ; « Muddbir » arabe faux ; « Muqit » latin faux, arabe juste) ; p29 = arabe juste sur 4/5 (« ابو » pour « ابى », « عيدة » pour « عبيدة ») MAIS 3 noms LATINS faux dans le cache (Abdullah bin Awf / Abdur Rahman bin Awf ; Usaid / Saeed bin Zayd ; Ali ibn Jabir bin al Jarra / Abu Ubyadah bin Al Jarrah) et la page de DROITE du double page (≈ 24 noms) absente du cache. Le vérificateur refuse ces paires : un refus peut signaler une erreur du LATIN de la 1re passe, pas de l'arabe. (3) **`--controle-pdf`** (`controle_pdf`, `afficher_controle_pdf`, `controle_pdf.csv`, inclus dans `--rapport`) : couverture = texte du cache / texte intégré ; Abdur médiane 0,91 (min 0,78), Treasury 0,88 ; pages à refaire Treasury : contenu manquant 29, 67, 81, 88, 90, 163 + partielles du cache 13, 29, 39, 67, 81, 104, 105, 134 ; Abdur : 92, 132. (4) **Abdur p92 et p132** (jamais extraites) : JSON mal formé identique aux 3 essais (`{""arabe":…}`) -> réparation dans `meilleur_json` (21 entrées chacune sur les vraies réponses brutes). 33 tests ajoutés (`test_controle_pdf.py`, `test_json_repare.py`, `TestPdfCoherent`, règles PDF/profil).
- **NON testé** : tout avec un vrai LM Studio (passe automatique, passe sur Treasury après correction, relecture de p92/p132 avec la réparation) ; la couverture par texte intégré ne détecte qu'une perte importante.
- **Pistes** : contrôle/correction du LATIN par le texte intégré du PDF (Treasury : ≈ 25 % des noms du cache absents du texte OCR) ; page de droite des doubles pages Treasury (découpe en 2 images ?) ; faux refus « ʿayn » du vérificateur (« Mueed », « Mani »).

## 22. Feuille de route (état au 19 nov. 2026, v5.8.1)

**A. Priorité 1 — schéma de sortie unifié avec points de jointure (demande de l'utilisateur) — FAIT en v5.9.0, voir §22 bis (reste à le valider sur les vrais caches de l'utilisateur).**
- *État actuel* : UN SEUL format pour tous les PDF, celui du livre de Geoffroy : `COLS` = prénom_fr, prénom_arab_diacritiques, genre, description_en_français, prénoms_équivalents, forme_associée, équivalent_étranger, translittération, thème, sous_thème, page_imprimée, page_pdf, id_entrée, mixte, à_vérifier ; fichiers `prenoms_arabes.csv/.json/.xlsx` (Excel : feuilles Prénoms, À vérifier, Pages) dans `sortie_<profil>/`. Défauts : la colonne `description_en_français` contient de l'ANGLAIS pour les livres anglais ; `translittération`, `équivalent_étranger`, `thème`, `sous_thème`, `mixte` sont propres à Geoffroy (vides ailleurs) ; ce qui est propre aux autres livres (références coraniques / hadiths du livre des noms d'Allah, langue d'origine « (Per.) », « (Heb) », région / étymologie amazigh, patronymes des Compagnons de Badr pour Treasury) n'a pas de colonne ; AUCUNE colonne « source » (document) ni clé normalisée : jointure impossible proprement (`prénom_fr` varie : Abdul / Abdel / Abd al-).
- *Conception proposée (à valider avec l'utilisateur AVANT de coder)* : **noyau commun** dans tous les exports = `source` (id du document = nom du profil), `id_entrée`, `page_pdf`, `page_imprimée`, `prénom` (tel qu'imprimé), **`clé_prénom`** (latin normalisé : ASCII, minuscules, sans espaces / tirets / apostrophes), `arabe`, **`clé_arabe`** (lettres seules, voyelles retirées, alef / ya / hamza unifiés = la normalisation « légère » de `benchmark_arabe.py`), `genre`, `description`, `langue_description`, `à_vérifier` ; **colonnes spécifiques** déclarées dans le profil (clé `champs`) et ajoutées APRÈS le noyau (JSON : objet `specifique`) ; **commande `--fusionner`** : table longue `prenoms_tous.csv` (une ligne par occurrence, toutes sources) + `index_prenoms.csv` (une ligne par `clé_arabe` / `clé_prénom` avec la liste des sources) ; option de compatibilité pour garder les 15 colonnes historiques de Geoffroy. Renommer `description_en_français` -> `description`. Les tests d'export dépendent de `COLS` : une partie est ignorée sans le PDF de Geoffroy (55 + 23 tests), donc à exécuter avec le PDF dans le dossier avant de livrer.
- *Usage visé* : jointures entre dictionnaires, et alimentation de projets « 1 prénom = 1 vidéo » (cf. notes Athar / MPA_v6).

**B. Priorité 2 — usage SANS profil écrit à la main (demande de l'utilisateur ; « parfait » n'est pas atteignable, « sans réglage manuel par PDF » l'est en grande partie).**
- Un profil contient aujourd'hui : motifs de nom de fichier, langue, plage de pages, décalage de numérotation, méthode (vlm / hybride), description de la mise en page, règles genre / arabe, exemple, prompt. Déjà GÉNÉRIQUE (sans profil) : deuxième passe arabe, `--controle-pdf`, garde-fous PDF / cache, vérificateur, benchmark. Le profil `generique.json` n'a JAMAIS été testé avec un vrai modèle.
- *Plan* : `--analyser <pdf>` = (1) échantillonner ~6 pages réparties, couche de texte oui / non ; (2) faire décrire au modèle (réflexion coupée) mise en page, écritures présentes, champs par entrée, première / dernière page d'entrées, numéros imprimés (-> décalage) ; (3) générer un profil brouillon (+ colonnes spécifiques proposées) ; (4) l'essayer sur 3-4 pages et le valider par les contrôles automatiques (couverture / précision par le texte intégré, vérificateur, stabilité entre 2 lectures) ; (5) montrer un rapport et demander UNE validation ; (6) extraction complète. 
- *Protocole d'évaluation* : « leave-one-out » sur les 8 PDF déjà traités : générer le profil automatiquement sans regarder le profil manuel, comparer entrées trouvées / arabe lu / pages. Critère à fixer avec l'utilisateur (ex. ≥ 90 % des entrées et de l'arabe du profil manuel).
- *Risques honnêtes* : doubles pages photographiées (Treasury), tifinagh / autres écritures, PDF scannés sans texte intégré, entrées sur deux colonnes ; une validation humaine d'échantillon (5-10 min) restera nécessaire.

**C. Priorité 3 — reste à faire sur les données.** Abdur Rahman : refaire les pages 92 et 132 (JSON réparé en 5.8.0), `--completer-arabe` avec le BON PDF, relire `passe_arabe.csv`, entrée manquante p63. Treasury : pages à contenu manquant 29, 67, 81, 88, 90, 163 et partielles 13, 39, 104, 105, 134 (`--controle-pdf`), pages de droite des doubles pages, correction du LATIN par le texte intégré (≈ 25 % des noms absents du texte OCR), refus « ʿayn » du vérificateur (« Mueed », « Mani »). **Jamais lancés sur un vrai modèle** : Hakim, Usmani, Pénoncourt, Hareeri (`islamic-names-dictionary.pdf`), Haddadou. Livre de Geoffroy : points mineurs du §21 (2 corrections manuelles, 42 `genre_a_verifier` non mixtes, 11 pages courtes). 

**D. Idées déjà consignées, non faites.** Lexique global des diacritiques (propagation des formes validées des têtes dans les définitions, §10) ; connecteur « moteur OCR HTTP » (API compatible OpenAI) + banc d'essai (§4) ; bouton TUI pour `--completer-arabe` / `--controle-pdf` ; second lecteur d'arabe (olmOCR 2 mesuré à 96,9 % de rappel en page) pour départager les doutes ; calibrage du vérificateur sur d'autres livres.

## 22 bis. v5.9.0 — schéma de sortie unifié (23 nov. 2026) — ÉTAT DE FIN DE DISCUSSION

**Livré (A).** Nouveaux modules : `schema_sortie.py` (schéma, clés, analyseurs, exports, fusion), `controle_index.py` (index imprimé de Geoffroy), `rubriques.py` (rubrique de chaque page de Hareeri), `extraction_native.py` (Haddadou lu dans le texte intégré, sans modèle). Le moteur n'a presque pas changé : les lignes internes gardent leurs clés historiques ; `exporter_tout()` les transforme à l'export.
- **Colonnes** (dans cet ordre) : *noyau* `source, id_ligne, id_entrée, page_pdf, page_imprimée, prénom, clé_prénom, variantes, forme_associée, arabe, clé_arabe, genre, description, langue_description, à_vérifier` ; *enrichi* (heuristiques, listes fermées) `réf_coran, dérivé_de, type_dérivation, langue_origine, statut, régions` ; *contrôle* `dans_index, pages_index` ; puis les colonnes PROPRES au document, déclarées dans le profil (clé `champs`, noms du registre `schema_sortie.PARSEURS` ou regex déclarative `{"nom","regex","groupe","dans"}`). `description` est toujours le texte imprimé, intact.
- **Fichiers** par document : `prenoms_<source>.csv/.json/.xlsx` (plat, une ligne par graphie), `prenoms_<source>.riche.json` (entrée → blocs de genre → graphies), `schema.json`. Excel : Prénoms, À vérifier, Pages, Schéma.
- **Options** : `--format-sortie {les-deux (défaut), unifie, historique}` (historique = les 15 colonnes, `prenoms_arabes.*`, octet pour octet comme avant) ; `--fusionner [DOSSIER]` -> `fusion/prenoms_tous.csv/.json/.xlsx` + `index_prenoms.csv` (une ligne par clé : `type_clé` arabe|prénom, sources, nb_lignes…) ; refuse des versions de schéma différentes ou deux dossiers de même source ; `--construire-index` (OCR de l'index de Geoffroy) ; `--extraction-native` (Haddadou).
- **Profils** : tous déclarent `source` et `champs` (geoffroy : translittération, équivalent_étranger, thème, sous_thème, mixte ; penoncourt : exemples, forme_féminine, mixte ; usmani : précision ; hareeri : rubrique, mentions_coran, référence ; haddadou : numéro_imprimé, racine, source_langue, lecture_probable, sens, remarques ; abdur_rahman, hakim, treasury, generique : aucune). Geoffroy déclare `index` (pages PDF 400-447), Haddadou `extraction_native` et `index_natif` (179-193).

**Écarts avec le schéma validé par l'utilisateur (à connaître).** (1) format par défaut `les-deux` et non `unifie` (additif : aucun outil existant ne casse) ; (2) Usmani : la colonne `origine` est supprimée (`langue_origine` la couvre), il reste `précision` ; (3) Haddadou : colonne `lecture_probable` ajoutée, et `numéro_imprimé` / `racine` ne sont remplis qu'en extraction native (vides si lu par le modèle) ; (4) contrôle d'index : français seulement (Tesseract `ara` rend un texte illisible sur l'index arabe), Geoffroy seulement.

**Constats mesurés cette fois (sur les vrais PDF).**
- *Geoffroy* : 448 pages sans texte intégré ; pages 1-52 = essais (pas d'entrées) ; **Index général** en fin de volume (liste arabe pp. PDF 341-398, liste française 400-447, un prénom par ligne avec ses pages, variantes orthographiques comprises). OCR de l'index français (Tesseract `fra`, colonnes découpées, points de conduite effacés) : 2 411 clés latines, dont 150 sans page ; sur 3 pages mesurées 74 % des lignes sont propres, les NOMS sont lus correctement dans l'ensemble, les NUMÉROS de page sont bruités, quelques clés parasites courtes existent (« ab », « kz »). Donc l'index sert à contrôler la PRÉSENCE d'un prénom ; `non` = « absent de l'index tel que lu », à vérifier sur le PDF avant de conclure à une perte. Un index pré-construit est fourni : `donnees/index_geoffroy.json` (à copier dans le dossier de sortie sous le nom `index_geoffroy.json`) ; il n'a PAS été confronté à une extraction réelle (aucun cache dans le zip).
- *Haddadou* (texte intégré propre) : 1 117 entrées -> 1 129 lignes (« fém. et msc. » = 2 lignes) ; le n° 725 manque dans le corps ET dans l'index (probablement absent du livre), le n° 425 est en double, 57 entrées n'ont pas de genre imprimé ; sources relevées To 433, M.A 272, Ant. 177, MC 152, K 57 ; 158 entrées antiques ont une « lecture probable » (« à l. prb. Bawsen » : le corps imprime le squelette BWSN). Recoupement corps / index : 49 numéros absents de l'index lu, 36 genres différents, **95 noms différents** (variantes d'orthographe, lecture d'un nom antique différente de celle de l'index, et une quinzaine de numéros décalés entre index et corps : l'index place EBBEKI au n°73, le corps au n°74). Ces lignes sont signalées dans `à_vérifier` (`absent_de_l_index`, `genre_differe_index`, `nom_differe_index`) : ce sont des incohérences du LIVRE à examiner, pas des erreurs prouvées de l'extraction. Mon premier diagnostic (« 185 divergences = noms antiques ») était incomplet : 129 des 186 premières l'étaient en partie, 41 étaient des variantes d'orthographe, 16 des décalages.
- *Hareeri* : le texte intégré (bruité, arabe illisible) donne les titres courants : 15 rubriques (noms d'Allah p.55-68, noms du Messager, prophètes, épouses, enfants, dix compagnons, martyrs et participants de Badr, compagnons commandants, compagnonnes, prénoms coraniques et islamiques masculins / féminins) ; les pages 1-54 sont de l'introduction (rubrique vide). Carte vérifiée sur le PDF.
- *Pénoncourt* (1 page vue) : la forme est « Junayd (arabe) : Diminutif de Jund : petit soldat. » ; le nom précède les deux-points, donc pas de colonne `translittération` ; les titres Masculin / Féminin sont en milieu de page, par lettre, donc les pages de suite n'ont pas d'indice de genre. *Usmani* (1 page) : la parenthèse initiale est tantôt une variante « ('Amr) », tantôt une note « (Pl. of Noor) », tantôt une langue « (Persian) ». *Hareeri* : 4 noms d'Allah sur 14 (p.60) n'ont qu'une référence de hadith « [Tirmidhi: 3419] », sans la formule « attributive Name ».

**Limites des clés.** `clé_arabe` est la clé forte (« عَبْدُ الْقَادِرِ », « عبد القادر », « عبدالقادر » -> même clé). `clé_prénom` ne joint que les graphies identiques après normalisation ASCII (« Abdul Qadir » = « Abdulqadir », mais pas « Abd al-Qadir » ni « Abdel Kader ») ; pas de clé phonétique (une fausse fusion est pire qu'un oubli) ni de regroupement par entité. `id_ligne` est stable pour UNE extraction (change si on ré-extrait des pages) ; en extraction native de Haddadou `id_entrée` = numéro imprimé (stable). Colonnes enrichies : heuristiques jamais mesurées sur un corpus (faux positifs possibles sur `statut` et `régions`).

**NON FAIT / NON TESTÉ (honnêtement).**
1. Le schéma n'a jamais tourné sur un VRAI cache de l'utilisateur (aucun cache dans le zip) : à faire d'abord, `--export` puis `--fusionner` (procédure ci-dessous).
2. Les analyseurs de Penoncourt, Usmani, Hareeri et Haddadou sont testés sur des chaînes synthétiques et sur 1 page vue par livre, pas sur des extractions complètes ; l'extraction native de Haddadou n'a pas été comparée à une extraction par le modèle.
3. Problèmes de PROFIL signalés mais NON appliqués (décision de l'utilisateur attendue) : Hareeri `pages.debut` 17 -> 55 (17-54 = prose) ; Hareeri a des pages sur DEUX colonnes que le profil ne décrit pas ; Pénoncourt : genre des pages sans titre (règle de report à tester).
4. `--construire-index` : testé ici avec Tesseract 5 sous Linux (modèles `fra` « fast ») ; pas sous Windows. La comparaison page imprimée / `pages_index` n'est pas automatisée (numéros trop bruités).
5. Rien de nouveau n'appelle le modèle : aucun test LM Studio nouveau. Priorité 2 (B, `--analyser`) : non commencée.
6. Les 78 tests du moteur / de la TUI ignorés jusque-là faute du PDF de Geoffroy ont été rejoués : voir les chiffres plus bas (le fichier DOIT s'appeler `lelivredesprenom0000geof…pdf`, sinon le profil générique s'applique et 2 tests échouent : constaté aussi sur le zip 5.8.1).

**Procédure de validation sur la machine de l'utilisateur (Windows).**
```
python extraire_prenoms_llm.py --profil geoffroy_livre_des_prenoms_arabes --modele google/gemma-4-12b-qat --export
copy donnees\index_geoffroy.json sortie_llm_googlegemma-4-12b-qat\index_geoffroy.json   (ou : --construire-index)
python extraire_prenoms_llm.py --profil geoffroy_livre_des_prenoms_arabes --modele google/gemma-4-12b-qat --export
python extraire_prenoms_llm.py --profil haddadou_prenoms_amazighs --extraction-native
python extraire_prenoms_llm.py --profil <autre profil> --modele google/gemma-4-12b-qat --export     (chaque document déjà extrait)
python extraire_prenoms_llm.py --fusionner .
```
Regarder : `prenoms_geoffroy.csv` (colonnes `dans_index`, `à_vérifier`), `fusion/index_prenoms.csv` (lignes avec `nb_sources` ≥ 2 sur `type_clé` arabe).

## 22 ter. v5.9.1 — comparaison de modèles pour l'arabe : chargements qui expiraient (23 nov. 2026)

**Cause trouvée dans le code (non reproduite : pas de LM Studio ici).** `comparer_modeles.charger()` lançait `lms load` avec un délai FIXE de 240 s ; au-delà, la commande était tuée (« délai dépassé », code 124) alors que LM Studio continuait de charger le modèle, et le script passait au suivant en déchargeant tout. Les modèles de la liste de l'utilisateur pèsent 6 à 13 Go (Qwen Vlm Arabic OCR en F16 ≈ 8,9 Go, gemma-4-12b Q8 ≈ 12,8 Go pour une carte de 12 Go) : sur un disque lent ou avec un déchargement partiel sur le processeur, 4 minutes ne suffisent pas. Les délais du MOTEUR (`--timeout 1200`, `--stall 300`, `--attente 900`) étaient déjà larges.

**Corrigé** : `--delai-chargement` (défaut 900 s) ; progression affichée toutes les 15 s ; à l'expiration, on regarde pendant 2 minutes si LM Studio a fini de charger (API `/api/v1/models`) au lieu de conclure à un échec ; le nom du modèle est vérifié dans `lms ls --json` AVANT de décharger quoi que ce soit (sinon échec immédiat avec la liste des clés, rien n'est chargé ni téléchargé) ; avertissements si le contexte ou le parallélisme réellement chargés diffèrent de la demande, ou si le modèle dépasse `--vram-go` (12 par défaut) ; la cause de chaque échec figure dans le rapport Markdown ; `--lister` affiche les clés exactes, tailles et si le modèle tient en VRAM.

**À lancer** (les clés exactes viennent de `--lister`) :
```
python comparer_modeles.py --lister
python comparer_modeles.py --modeles qwen_vlm_arabic_ocr,allenai/olmocr-2-7b,qwen/qwen3-vl-8b,google/gemma-4-12b-qat --taches autotest --delai-chargement 1800
```
**Réserve** : `qwen_vlm_arabic_ocr` et `olmocr` sont des modèles d'OCR ; ils peuvent ignorer la consigne « réponds en JSON structuré » de l'autotest (page entière / hybride). La tâche `relecture` (recadrages de l'arabe seul) leur convient peut-être mieux. Rien n'a été testé avec ces modèles.

## 22 quater. v5.9.2 — isolation des tests de recherche de PDF (7 déc. 2026)

`test_pdf_introuvable` : 7 tests échouaient dès que de VRAIS PDF se trouvaient à la racine du projet (cas de l'utilisateur), car `pdfs_du_dossier()` cherche aussi à côté du script. Le moteur est inchangé ; les tests pointent maintenant `__file__` vers leur dossier temporaire. Mesuré dans le bac à sable (Linux, Tesseract 5.3.4 + `fra`/`ara` 4.1, 7 PDF réels SANS le livre de Geoffroy) : `python -m unittest …` 264 OK ; `test_extraire_prenoms_llm.py` 148 tests OK dont 55 ignorés ; `test_prenoms_tui.py` 23 tests tous ignorés (PDF de Geoffroy absent). `--extraction-native` Haddadou rejoué sur le vrai PDF : 1 117 entrées / 1 129 lignes, n° 725 absent, 57 sans genre (identique au §22 bis) ; `--fusionner .` sur ce seul document : 1 129 lignes, 1 113 clés. NON validé : caches réels, `--export` par document, index Geoffroy, LM Studio.

## 22 quinquies. v5.9.3 — tests isolés + DevOps / MLOps (8 déc. 2026)

Les tests étaient sensibles à la machine : `main()` lisait le vrai `prenoms_config.json` (profil Treasury + PDF mémorisés) et, sur un terminal interactif, `benchmark_arabe` posait « Installer maintenant ? ». Corrigé : `isolation_tests.py` (importé avant le moteur dans chaque `test_*.py`) + stdin non interactif dans le test concerné. Ajout : lint (`ruff.toml`), contrat de données (`ci/`), suivi des modèles (`mlops/`), GitHub Actions (`.github/workflows/`), `run.ps1`, `Dockerfile` ; voir `docs/DEVOPS_MLOPS.md` (dont « Ce qui n'est PAS testé »). TOUJOURS À FAIRE : tâche 1 (valider le schéma v5.9.x sur de vrais caches — besoin des messages d'erreur et des premières lignes des fichiers), tâche 2 (comparer les modèles d'arabe : besoin de `--lister` et du rapport), tâche 3 (profils Hareeri / Pénoncourt), puis (B) `--analyser`.

## 22 sexies. v5.9.4 — profil mémorisé, autotest protégé (8 déc. 2026)

Premier essai réel de `comparer_modeles` : les 3 modèles (qwen_vlm_arabic_ocr, allenai/olmocr-2-7b, qwen/qwen3-vl-8b) n'ont lu aucune page. Cause : `prenoms_config.json` mémorisait le profil Treasury, traité comme `--profil` explicite, qui remplaçait le PDF donné (Geoffroy puis Hakim) et faisait refuser l'autotest. Corrigé (voir docs/versions/extraction_prenoms_llm_v5_9_4.md). Constats : chargements de 16 à 75 s (le problème d'expiration n'est ni confirmé ni infirmé) ; aucun cache de Geoffroy sur la machine ; caches Abdur Rahman (142) et Treasury (165) à utiliser pour valider le schéma (tâche 1). Règle : pour comparer des modèles, l'autotest n'accepte que le PDF de Geoffroy.

## 22 septies. v5.9.5 — premières mesures réelles (9 déc. 2026)

Autotest réel (4 p. Geoffroy) : qwen_vlm_arabic_ocr 0/22 arabe exact (boucles, 149 s/p) ; olmocr-2-7b 19/22, 6 parasites, 24 s/p ; qwen3-vl-8b 22/22 exact mais 29/35 voyelles, 14 s/p ; référence gemma-4-12b-qat 22/22, 35/35, 7,9 s/p (autre session). Chargements de 19 à 64 s : l'ancien délai de 240 s n'aurait pas expiré ; problème d'expiration non reproduit. Schéma v5.9 validé sur Abdur Rahman (2 572 lignes) et Treasury (2 960) + fusion (6 661 lignes, 9 616 clés) ; « à vérifier » saturé corrigé par `drapeaux_informatifs` (voir docs/versions/extraction_prenoms_llm_v5_9_5.md). RESTE : relancer les exports (nouveaux comptes), tâche relecture pour départager les modèles sur un autre livre, tests dépendant du PDF de Geoffroy, tâche 3 (profils Hareeri / Pénoncourt), puis (B) `--analyser`. Attention : `fusion/` ne doit pas être versionné (contenu des livres).

## 22 octies. v5.9.6 — test hybride, tâche `cibles`, Hareeri (12 déc. 2026)

Échec `test_hybride_une_seule_requete_par_page` = faux serveur du test désaccordé (regex sans l'indice « translittération approximative »), pas le moteur ; 148/148 avec le PDF de Geoffroy, TUI 23/23. Nouvelle tâche `comparer_modeles --taches cibles` (vérité terrain Abdur, 119 lectures) : voir docs/versions/extraction_prenoms_llm_v5_9_6.md. Hareeri : début à la page 55. RESTE : lancer `cibles` + `autotest` avec gemma dans le MÊME `--modeles` ; Hareeri deux colonnes et genre Pénoncourt (PDF nécessaires) ; puis (B) `--analyser`. `fusion/`, `sortie_*/` et les PDF ne sont jamais versionnés.

## 22 nonies. v5.9.7 — premières mesures `cibles` (12 déc. 2026)

Même session, 119 cibles Abdur : gemma-4-12b-qat 108/111 (97,3 %), qwen3-vl-8b 102/111 (91,9 %, 5× plus lent), olmocr-2-7b 98/111 (88,3 %, 3 non lues) après correction du ya/kaf persan (voir docs/versions/extraction_prenoms_llm_v5_9_7.md). Décision confirmée : gemma-4-12b-qat reste le lecteur d'arabe. v5.9.6 taguée avec un test TUI en échec (course du test, corrigée ici). RESTE : Hareeri deux colonnes et genre Pénoncourt (PDF nécessaires), puis (B) `--analyser`.

## 22 decies. v5.9.8 — CI rouge sur v5.9.6 / v5.9.7 (12 déc. 2026)

`comparer_modeles` exigeait le PDF de Geoffroy même pour `cibles` / `relecture` : invisible chez toi (PDF à la racine), fatal sur la CI (aucun PDF dans le dépôt). Corrigé en 1.1.2 + test de non-régression. Règle : tester aussi SANS PDF dans le dossier avant de pousser (déplacer temporairement les PDF) ; v5.9.6 et v5.9.7 restent des tags à CI rouge.

## 22 undecies. v5.9.9 — genre de Hareeri depuis la rubrique (13 déc. 2026)

Le titre courant ne dit « Males / Females » que p.113-238 ; p.69-111 le genre restait vide. Option de profil `genre_depuis_rubrique` (Hareeri) : complète `genre` d'après la rubrique si le modèle l'a laissé vide (jamais d'écrasement), schéma v2 seulement. RESTE : deux colonnes de Hareeri (preuve à obtenir sur une vraie sortie), genre de Pénoncourt (PDF), puis (B) `--analyser`. CI verte sur v5.9.8.

## 22 duodecies. v5.10.0 — `--analyser` (objectif B, étape 1, 13 déc. 2026)

`--analyser <pdf>` : disposition des pages (1 / 2 colonnes), segments, couche de texte, pages doubles ; écrit `analyse/<nom>_analyse.json` et un profil brouillon `analyse/brouillon_<nom>.json`, SANS modèle. Vérifié sur Hareeri (2 colonnes p.112-237) et Geoffroy (index p.342-438, scan). RESTE de (B) : étapes 2 à 6 du plan (faire décrire les pages par le modèle : début / fin d'entrées, décalage, écritures, champs ; essai sur 3-4 pages ; contrôles automatiques ; une validation humaine), puis protocole leave-one-out. Deux colonnes de Hareeri p.112-237 : lecture par le modèle toujours NON examinée. Fichiers générés dans `analyse/` : à ne pas versionner si le livre est sous droit (ils ne contiennent que des étiquettes de pages, mais le brouillon porte le nom du fichier).

## 22 terdecies. v5.11.0 — diagnostics, double lecture, export RAG (18 déc. 2026)

Voir docs/versions/extraction_prenoms_llm_v5_11_0.md. Corrigé : macrons rejetés par LATIN_OK, `arabe_vide` ignorant `arabe_attendu`, genre Hakim / Hareeri. Ajouté : `--double-lecture`, `--exporter-problemes --desaccords-seulement`, `--exporter-rag`, `mesurer_plage.py`, docs/SCHEMA_ENTREES.md. RESTE : feuille de revue humaine (non reçue), mesure des erreurs de la vérité « lue par Claude », plage d'Usmani (lancer mesurer_plage.py), genre de Pénoncourt, Treasury pages partielles, `--analyser` étape 2 et leave-one-out, MoE / Bonsai. Tests avec PDF non exécutés dans le bac à sable.

## 23. Prompt à coller dans la nouvelle discussion (complet : rien à remplacer)
```
Je reprends un projet d'extraction de dictionnaires de prénoms (PDF -> CSV/Excel/JSON) avec LM Studio. Je joins extraction_prenoms_llm_v5_11_0.zip : code complet, README.md, REPRISE.md, AUDIT.md, profils/, benchmark/.
Lis REPRISE.md en premier, surtout §21 à §22 (état exact, constats chiffrés, feuille de route). Tout est en français.
Machine : Windows, Ryzen 9 9955HX, RTX 5070 Ti 12 Go, 32 Go ; LM Studio avec google/gemma-4-12b-qat (retenu après comparaison et benchmark : lecteur d'arabe le plus fiable) ; Tesseract 5.5. Le moteur n'utilise pas Gemma par défaut : toujours --modele google/gemma-4-12b-qat, modèle chargé avant avec `lms load google/gemma-4-12b-qat --context-length 16384 --parallel 1 --gpu max --identifier google/gemma-4-12b-qat -y`. Les PDF sont à la racine du projet ; un profil explicite (--profil) impose son PDF.
Deux objectifs décidés (§22) : (A) sorties adaptées au contenu de chaque PDF mais avec un noyau commun et des clés de jointure sur les prénoms (clé_prénom, clé_arabe, source) + une table fusionnée ; (B) à terme, pouvoir traiter un nouveau PDF SANS écrire de profil à la main (commande --analyser, profil généré automatiquement et validé par des contrôles automatiques).
Première tâche de cette discussion : valider le schéma v5.9.0 sur mes vrais caches (§22 bis, procédure de validation) et corriger ce qui casse ; ensuite seulement (B) --analyser. Lis d'abord « NON FAIT / NON TESTÉ » de §22 bis ; dis-moi quels problèmes de profil (Hareeri pages 17 à 54 et deux colonnes, genre Pénoncourt) tu veux traiter.
Règles de travail : le bac à sable peut être réinitialisé -> travaille depuis le zip ; relance les tests (python test_extraire_prenoms_llm.py, test_prenoms_tui.py, puis python -m unittest test_profils test_revue_manuelle test_comparer_modeles test_francais test_profil_choix test_benchmark_arabe test_passe_arabe test_verif_anglais test_pdf_introuvable test_controle_pdf test_json_repare) ; re-livre un zip complet sous un NOUVEAU nom de version. Sois honnête sur ce qui n'est pas testé (rien n'a été validé contre un vrai LM Studio dans le bac à sable) ; vérifie sur l'image / le PDF avant de conclure à une perte de données ; ne mets jamais dans une commande un texte d'exemple entre < > à remplacer.
```
