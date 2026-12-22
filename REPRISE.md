# REPRISE — état du projet au 19 déc. 2026 (v5.12.3)

> Document court à donner au début d'une discussion avec le zip complet. L'historique détaillé (v4.2 → v5.11.0) est archivé dans `docs/historique/REPRISE_journal_v4_a_v5_11.md` : ne le relis que pour retrouver l'origine d'une décision. Audit : `docs/audits/AUDIT_2026-12-19.md`.

## 1. Objectif

Tout faire EN LOCAL (pas de gros modèle par API) pour alimenter un RAG de prénoms : extraction par profil de livre (8 PDF) → entrées COMPLÈTES propres à chaque livre → jointure entre livres par entités communes, le prénom ARABE (sans voyelles) étant le pivot et les graphies latines des variantes (Karim / Kareem). Priorité : arabe voyellé le plus exact possible, au moindre coût, sur 12 Go de VRAM (modèle de référence `google/gemma-4-12b-qat` ; MoE / Bonsai seulement après).

Machine : Windows PowerShell 5.1, Python anaconda, Ryzen 9 9955HX, RTX 5070 Ti 12 Go, 32 Go, LM Studio, Tesseract 5.5. Dépôt `Karim-DataScience/Mujam-OCR` (main, étiquettes vX.Y.Z, CI GitHub Actions). Les 8 PDF (droit d'auteur), `fusion/`, `sortie_*/`, `comparaison/`, `analyse/` (sauf `stats_pages.json`) ne sont JAMAIS versionnés.

## 2. Où en est-on

| Étape | État |
|---|---|
| Extraction par profil (8 livres) | faite en essai ; complète seulement pour Abdur, Treasury, Haddadou (natif) |
| Lecture de l'arabe | gemma : CER 2,2 % sur 64 zones ; qwen3-vl-8b 6,9 % ; olmocr-2-7b 13,5 % |
| Double lecture gemma + olmocr | CODÉE en v5.11.0, jamais lancée sur un vrai LM Studio |
| Revue humaine mixte | l'outil existe (`--exporter-problemes`, `--appliquer-corrections`) ; la feuille corrigée à la main n'a pas encore été transmise |
| Export RAG + entités | CODÉ en v5.11.0 (`--exporter-rag`), testé sur données synthétiques seulement |
| `--analyser` | étape 1 (sans modèle) faite ; étape 2 (description des pages par le modèle) et leave-one-out à faire |

## 3. Feuille de route

1. **Revue humaine** : la feuille `corrections.csv` (96 mots de Geoffroy, p. 67 à 331) est reçue ; lancer `--mesurer-corrections corrections.csv --sortie <cache de gemma sur Geoffroy>` (elle ne recoupe PAS les pages de `verite_terrain.py`, 55 / 56 / 100 / 150, ni les images du benchmark : l'erreur de la vérité « lue par Claude » reste à mesurer sur d'autres mots) ; mesurer les erreurs de la vérité « lue par Claude » (Abdur, 111 lectures) et re-noter les modèles.
2. **Double lecture réelle** : charger olmocr, `--double-lecture --modele allenai/olmocr-2-7b --sortie <cache de gemma>`, puis `--exporter-problemes --desaccords-seulement`.
3. **Problèmes de profils ouverts** : Usmani (plage 28 à 249 mesurée, à confirmer sur les p. 27-28 ; refaire l'essai : `.\bilan_local.ps1 essai -Profil usmani_islamic_names`), genre de Pénoncourt sur les pages sans titre, Treasury (pages partielles 13, 29, 39, 67, 81, 104, 105, 134).
4. **Export RAG sur les vrais documents** ; valider les entités (homographes sans voyelles) sur un échantillon ; décider des champs manquants par livre (`docs/SCHEMA_ENTREES.md`).
5. **`--analyser` étape 2**, puis protocole leave-one-out sur les 8 livres.
6. ~~Réorganisation du dépôt~~ FAITE en v5.12.0 : paquet `mujam/`, dossier `tests/`, lanceurs à la racine (commandes inchangées).
7. Plus tard : modèles MoE / Bonsai avec le même banc (`benchmark_arabe`, cibles).

## 4. Décisions de conception à connaître

- Cache par page dans `sortie_llm/cache/pNNN.json`, **empreinte** = prompt + consigne + modèle + découpe + nettoyage + max_cote + tokens_image + **méthode** (changer l'un recalcule) ; `--refaire`, `--export` (garde les caches périmés), `--statut`.
- Sortie moteur = entrées normalisées `{prenoms: [{genre, orthographes, arabe}], description, description_incomplete}` ; `assembler()` fusionne les suites de définitions d'une page à l'autre ; `exploser()` fait une ligne par orthographe.
- Hybride : `etat.hybride` décidé au démarrage (`preparer_hybride`) ; par page : `lire_page` (CPU) → si `page_texte` : aucune requête ; si `problemes` : **repli** page entière ; sinon feuille (images `A1…` arabe, `T1…` têtes, indices = lecture Tesseract/orthographes)
  → JSON `{A1: …, T1: …}` → `appliquer_feuille` (fusion de tête si les lettres de base concordent à ≥ 80 %, propagation des diacritiques de la tête dans le corps). Feuille illisible après `--essais` → repli.
- Journaux : `sortie_llm/logs/*.log|jsonl` (secrets masqués), `--rapport` → zip sans PDF ni image. TUI : tout passe par le moteur ; `Controle` = pont (arrêt, activité, progression).
- Pièges rencontrés : Textual réactive l'onglet d'un widget qui prend le focus (corrigé par `Onglets._on_tab_pane_focused`) ; `RichLog` d'un onglet jamais affiché garde ses lignes en attente ; sous Windows Ctrl+C
  ne coupe pas un verrou bloquant (attente par pas de 0,5 s) ; **le bac à sable de l'assistant peut être réinitialisé : tout est dans le zip**.


## 5. Règles de travail avec l'assistant

- Le bac à sable peut être réinitialisé : travailler depuis le zip.
- Tests TOUJOURS sans PDF (comme la CI) ET avec PDF (`.\run.ps1 test` détecte le PDF de Geoffroy ; sinon les tests qui en dépendent sont ignorés et ne prouvent rien).
- Honnêteté : dire ce qui n'est pas testé (rien n'est validé contre un vrai LM Studio dans le bac à sable) ; vérifier sur l'image ou le PDF avant de conclure à une perte de données.
- Aucun texte entre chevrons à remplacer dans une commande donnée à l'utilisateur.
- Chaque livraison : zip complet sous un NOUVEAU numéro de version, `docs/versions/extraction_prenoms_llm_vX_Y_Z.md`, `VERSION` dans `extraire_prenoms_llm.py`, ce fichier mis à jour, puis étapes git en blocs PowerShell (cd, dézipper par-dessus, tests sans puis avec PDF, `.\run.ps1 release`, `git add -A`, `git status` à vérifier, commit, push, tag, push du tag).

## 6. Prompt à coller

```
Je reprends mon projet d'extraction de dictionnaires de prénoms (PDF -> CSV/Excel/JSON) EN LOCAL avec un modèle de vision dans LM Studio. Je joins extraction_prenoms_llm_v5_12_3.zip. Lis REPRISE.md en premier, puis docs/audits/AUDIT_2026-12-19.md et docs/versions/extraction_prenoms_llm_v5_12_3.md. Tout est en français.
Objectif : tout en local pour alimenter un RAG ; pivot = prénom arabe sans voyelles, variantes latines en alias ; arabe voyellé le plus exact possible, 12 Go de VRAM, MoE / Bonsai plus tard.
Machine : Windows PowerShell 5.1, Python anaconda, RTX 5070 Ti 12 Go ; LM Studio avec google/gemma-4-12b-qat chargé par `lms load google/gemma-4-12b-qat --context-length 16384 --parallel 1 --gpu max --identifier google/gemma-4-12b-qat -y` ; Tesseract 5.5. Projet D:\Mujam-OCR, dépôt Karim-DataScience/Mujam-OCR.
Applique les règles de travail de REPRISE.md §5. Tâche : la feuille de route de REPRISE.md §3, dans l'ordre. Pose-moi tes questions si besoin.
```
