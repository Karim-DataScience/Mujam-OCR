# v5.11.0 — diagnostics des profils, double lecture, export RAG (18 déc. 2026)

## 1. Diagnostics (sorties de `.\bilan_local.ps1 resume` + script PyMuPDF de l'utilisateur)

| Problème | Cause trouvée dans le code | Correction |
|---|---|---|
| (1) Haddadou : 18/18 `arabe_vide`, passe arabe 0/18 | Le script PyMuPDF donne **0 caractère arabe** dans la couche de texte : le livre n'imprime pas d'arabe. `arabe_attendu` valait vrai par défaut, ET `drapeaux()` ignorait de toute façon `arabe_attendu` (il posait `arabe_vide` quand même). | Profil : `"arabe_attendu": false`. `drapeaux()` : plus d'`arabe_vide` dans ce cas ; nouveau drapeau `arabe_inattendu` si le modèle invente de l'arabe. Recommandation : lire Haddadou par `--extraction-native` (sans modèle). |
| (2) Hareeri 79/79 et Hakim 28/28 « à vérifier » | **Bug** : `LATIN_OK` rejetait les signes de translittération hors Latin-1 (ā ī ū ḥ ṣ ɣ…) : « Amīn », « Al-Hāshir », « 'Amrullāh » étaient `caracteres_suspects` (66/79 et 14/28). Puis `sans_point_final` (75/79, 28/28 : définitions de tableau sans point) et `description_courte`. Hakim : `genre_a_verifier` 28/28 parce que le profil ne donne le genre que sous un titre Male/Female. Hareeri : les 4 `genre_a_verifier` restaient posés même quand le genre était complété depuis la rubrique. | `LATIN_OK` élargi (Latin étendu A/B, Latin étendu additionnel, diacritiques combinants) ; `drapeaux_informatifs` = `sans_point_final`, `description_courte` pour Hakim et Hareeri (comme Abdur / Treasury) ; profil Hakim `"genre_attendu": false` ; le drapeau de genre est retiré quand `genre_depuis_rubrique` complète le genre (sauf masculin en ة). |
| (3) Usmani : plage utile | `pages` = 1-fin ; 73 pages vides / 256 mesurées par `--analyser`, mais « vide » ne dit pas où commencent les entrées (l'essai a pris des pages d'introduction : 0 ligne). | `mesurer_plage.py` (Tesseract `eng`, sans modèle) : lignes « Nom : », titres Male / Female par page, première et dernière page d'entrées, CSV dans `analyse/`. |

`resume` (bilan_local.ps1) affiche TOUS les drapeaux, informatifs compris : les lignes « sans_point_final » y restent visibles mais ne comptent plus dans « à vérifier » après `--export`.

## 2. Double lecture et revue mixte

- `--double-lecture --modele allenai/olmocr-2-7b --sortie <dossier du cache>` : le modèle donné RELIT l'arabe de chaque bloc du cache (page + liste numérotée des noms, comme la passe arabe) et écrit `lecture_2` dans le cache. **L'arabe retenu n'est jamais modifié.** Comparaison sur les lettres seules (`clé_arabe`) : un désaccord de voyelles n'est pas vu. Les pages écrites par le même modèle sont ignorées ; une page où le 2e lecteur n'est d'accord que sur < 30 % des mots (≥ 4 comparés) est écartée et listée (réponse décalée). Statistiques : `double_lecture_stats.json`.
- Drapeau `arabe_desaccord_lecteurs` (donc « à vérifier ») ; `--exporter-problemes --desaccords-seulement` ne liste que les désaccords (catégorie `desaccord`, l'indice montre la lecture du 2e modèle). Sans recadrage possible (livres autres que Geoffroy), la page entière est enregistrée dans `problemes/images/` et liée dans la carte.
- Puis `--appliquer-corrections corrections.csv` comme avant.

**Non fait** : l'utilisation de ta feuille de revue corrigée comme vérité humaine (fichier non reçu : seul le zip l'était), la mesure d'erreur de la vérité « lue par Claude » et la re-notation des modèles.

## 3. Export RAG et entités

`--exporter-rag [DOSSIER]` (sans PDF ni modèle) lit les documents exportés (schema.json) et écrit `fusion/rag_entrees.jsonl` (une entrée complète par ligne : `texte`, `formes`, `description` intacte, `enrichi`, `specifique`, `metadata` source / pages / drapeaux) et `fusion/entites.jsonl` (clé `ar:<clé_arabe>` ; `formes_voyellées` avec sources et fiabilité ; `variantes_latines` = alias ; `voyelles_divergentes` quand deux formes se contredisent, ex. حَسَن / حُسْن). Une ligne sans arabe n'est jamais rattachée par sa graphie latine : entité `lat:` avec `candidats_arabes`. Schémas par livre : `docs/SCHEMA_ENTREES.md`.

## 4. Tests

`test_v5110.py` (8 tests, ajouté à run.ps1 et à la CI). Bac à sable Linux, sans PDF : groupe unittest 331 OK (6 ignorés), moteur 148 OK (55 ignorés), TUI 23 ignorés, ruff propre. **Avec les PDF : non exécuté ici (aucun PDF) : à faire chez toi.** Double lecture testée avec un faux serveur, jamais avec olmocr réel ; `mesurer_plage.py` vu sur une seule page Usmani ; l'export RAG sur des données synthétiques, pas sur tes 6 661 lignes.
