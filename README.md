# Mujam-OCR — extraction locale de dictionnaires de prénoms

Transforme des dictionnaires de prénoms en PDF (8 livres, scannés ou non) en tables propres (CSV, Excel, JSON) puis en données prêtes pour un RAG, **entièrement en local** : un modèle de vision dans LM Studio lit les pages, Tesseract et un traitement d'image aident, des contrôles automatiques signalent les doutes. Le prénom **arabe** (sans voyelles) est le pivot entre les livres ; les graphies latines (Karim / Kareem) sont ses variantes.

> Les PDF sont sous droit d'auteur : ils ne sont jamais dans le dépôt. Le projet ne fonctionne qu'avec tes propres copies, posées à la racine.

## 1. Installation (Windows, PowerShell)

```powershell
pip install -r requirements.txt        # PyMuPDF, OpenCV, openpyxl, Textual, pytesseract, ...
pip install -r requirements-dev.txt    # ruff (tests et lint)
```

Il faut aussi : **Tesseract 5** (langues `fra`, `ara`, `eng`) et **LM Studio ≥ 0.4** avec un modèle de vision. Charger le modèle de référence (12 Go de VRAM) :

```powershell
lms load google/gemma-4-12b-qat --context-length 16384 --parallel 1 --gpu max --identifier google/gemma-4-12b-qat -y
```

## 2. Démarrage rapide

```powershell
python extraire_prenoms_llm.py --lister-profils                      # les 8 profils de livres
python extraire_prenoms_llm.py --diagnostic livre.pdf                # LM Studio, vitesse, GPU
python extraire_prenoms_llm.py "mon livre.pdf" --modele google/gemma-4-12b-qat --pages 55-60   # essai
python extraire_prenoms_llm.py "mon livre.pdf" --modele google/gemma-4-12b-qat                 # tout le livre (reprenable)
python extraire_prenoms_llm.py --statut                              # où en est-on ? (sans LM Studio)
```

Le profil du livre est reconnu d'après le nom du PDF (sinon `--profil nom`). Sans argument, dans un terminal : interface plein écran (TUI). `.\bilan_local.ps1 <étape>` enchaîne les contrôles et mesures (`controle`, `analyser`, `charger`, `essai`, `resume`, `comparer`, `benchmark`, `statut`, `tout`).

## 3. La chaîne, étape par étape

| # | Étape | Commande | Modèle ? |
|---|---|---|---|
| 1 | Analyser un PDF inconnu (disposition, profil brouillon dans `analyse/`) | `--analyser` | non |
| 1b | Plage utile d'un livre scanné (Tesseract) | `python mesurer_plage.py "livre.pdf"` | non |
| 2 | Extraire (cache par page, reprise automatique) | `livre.pdf --modele …` | oui |
| 2b | Livre avec texte intégré (ex. Haddadou) | `--extraction-native` | non |
| 3 | Compléter l'arabe manquant (passe 2, lancée seule à la fin de l'extraction) | `--completer-arabe` | oui |
| 4 | Relire l'arabe incohérent avec la translittération (avec réflexion) | `--relire-arabe` | oui |
| 5 | **Double lecture** par un autre modèle (désaccords seulement) | `--double-lecture --modele allenai/olmocr-2-7b --sortie <dossier>` | oui |
| 6 | Relire têtes, français, pages perdues | `--relire-tetes`, `--relire-corps`, `--completer-pages` | oui |
| 7 | Contrôler le cache contre le PDF | `--controle-pdf` | non |
| 8 | Revue humaine : page HTML des mots douteux, puis application | `--exporter-problemes [--desaccords-seulement]`, `--appliquer-corrections corrections.csv` | non |
| 8b | Mesurer ta feuille de revue : coquilles de saisie + part des lectures du modèle qui étaient justes | `--mesurer-corrections corrections.csv --sortie <dossier du cache>` | non |
| 9 | Régénérer les exports depuis le cache | `--export` | non |
| 10 | Fusionner les livres, construire l'index de jointure | `--fusionner`, `--construire-index` | non |
| 11 | **Export RAG** : une entrée par ligne + entités (pivot arabe) | `--exporter-rag` | non |

Les 5 et 6 supposent qu'un AUTRE modèle que celui qui a extrait est chargé (un modèle ne se contrôle pas lui-même). Les étapes « sans modèle » tournent sans LM Studio.

## 4. Ce que produit un livre

Dans `sortie_<profil>/` : `cache/` (une page = un JSON), `logs/`, `prenoms_<source>.csv|json|xlsx` + `.riche.json` + `schema.json` (format unifié : noyau commun, colonnes propres au livre, drapeaux `à_vérifier`), `prenoms_arabes.*` (format historique), `problemes/` (revue), `passe_arabe.csv`, `double_lecture_stats.json`. Après fusion : `fusion/` (`prenoms_tous`, `index_prenoms`) ; après `--exporter-rag` : `fusion/rag_entrees.jsonl` et `fusion/entites.jsonl`. Schémas par livre : `docs/SCHEMA_ENTREES.md`.

Chaque ligne porte des drapeaux (`arabe_sans_voyelles`, `arabe_incoherent_translit`, `arabe_desaccord_lecteurs`, `genre_a_verifier`, `caracteres_suspects`…). Certains sont **informatifs** selon le livre (le profil les liste) et ne comptent pas comme « à vérifier ».

## 5. Profils de livres (`profils/`)

`abdur_rahman`, `geoffroy` (hybride : mise en page + Tesseract + modèle), `haddadou` (sans arabe), `hakim` (sans genre), `hareeri` (deux colonnes, genre par rubrique), `penoncourt`, `treasury`, `usmani`, + `generique`. Un profil décrit : motifs du nom de fichier, plage de pages, décalage de numérotation, méthode, mise en page, règles de genre et d'arabe (`arabe_attendu`, `genre_attendu`), colonnes propres, drapeaux informatifs. Pour un nouveau livre : `--analyser`, relire le profil brouillon, le copier dans `profils/`.

## 6. Tests et qualité

```powershell
.\run.ps1 test          # tous les tests (PDF de Geoffroy détecté à la racine)
.\run.ps1 rapide        # groupe rapide
.\run.ps1 release       # lint + validation + tests, avant d'étiqueter
```

Si PowerShell refuse le script : `Unblock-File .\run.ps1`. Les tests (dossier `tests/`, lancés par `python -m unittest tests.test_xxx`) ne demandent ni LM Studio ni GPU (faux serveur). **Ceux qui dépendent des PDF sont ignorés quand le PDF est absent : une CI verte ne les prouve pas.** La CI (GitHub Actions : lint, tests Linux + Windows, audit des dépendances, Docker) et la procédure de release sont décrites dans `docs/DEVOPS_MLOPS.md`.

## 7. Dépannage rapide

| Symptôme | Piste |
|---|---|
| « aucun modèle chargé » | `lms ps`, puis `lms load …` (commande du §1) |
| Réponses vides ou lentes | `--diagnostic` ; contexte 16384, `--parallel 1`, réflexion coupée |
| « le PDF ne correspond pas au cache » | mauvais PDF ou mauvais profil : `--controle-pdf`, `--profil` |
| Toutes les lignes « à vérifier » | `.\bilan_local.ps1 resume` donne les raisons par drapeau |
| Caractères latins « suspects » | v5.11.0 accepte macrons et points souscrits ; sinon vrai parasite |
| `run.ps1` non signé | `Unblock-File .\run.ps1` |

## 8. Carte des fichiers

```
Mujam-OCR/
  extraire_prenoms_llm.py  benchmark_arabe.py  comparer_modeles.py  mesurer_plage.py  prenoms_tui.py   ← lanceurs (les commandes ne changent pas)
  run.ps1  bilan_local.ps1  lancer.bat  requirements*.txt  Dockerfile  ruff.toml
  mujam/      le code (paquet Python)
  tests/      les tests
  profils/  donnees/  benchmark/  ci/  mlops/  docs/  .github/
```

| Dans `mujam/` | Rôle |
|---|---|
| `extraire_prenoms_llm` | moteur : client LM Studio, pipeline, passes, exports, CLI |
| `prenoms_tui` | interface plein écran |
| `mise_en_page`, `lecture_hybride`, `extraction_native`, `analyse_pdf`, `mesurer_plage`, `rubriques` | lecture des pages |
| `verif_arabe`, `verif_francais`, `revue_manuelle`, `mesurer_revue`, `verite_terrain` | qualité et revue |
| `schema_sortie`, `controle_index`, `export_rag` | sorties, jointure, RAG |
| `benchmark_arabe`, `comparer_modeles` | évaluation des modèles |
| `profils`, `chemins` | profils de livres ; emplacements (`RACINE`) |

Les dossiers `sortie_*`, `analyse/`, `fusion/`, `comparaison/` et les PDF restent à la racine (jamais versionnés).

## 9. Documentation

- `docs/HANDOFF_2026-12-23.md` : passation complète (état par livre, historique, feuille de route, commandes, pièges, règles de travail).
- `REPRISE.md` : version courte de l'état et prompt de reprise.
- `docs/versions/` : une note par version ; `docs/audits/` : audits ; `docs/SCHEMA_ENTREES.md` ; `docs/DEVOPS_MLOPS.md`.
- `docs/historique/` : ancien README (v4 à v5.11, avec les procédures détaillées par version) et journal des discussions.
