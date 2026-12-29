# REPRISE — état du projet au 29 déc. 2026 (code v5.12.11)

> Version COURTE. Tout le détail (état par livre, historique, mesures, conventions, feuille de route complète, commandes, pièges, règles de travail, prompt à coller) est dans **`docs/HANDOFF_2026-12-23.md`** : à lire en premier. Audit : `docs/audits/AUDIT_2026-12-19.md`. Anciens textes : `docs/historique/`.

## v5.12.11 (29 déc.)

Revue d’Usmani : les 382 mots n’avaient pas de recadrage (mise en page non reconnue) ; la ligne est maintenant repérée par le nom latin avec Tesseract. Essai sur une page : 8 lignes sur 9 retrouvées, la 9e laissée sans image.

## v5.12.10 (28 déc.)

Usmani : ة et ه finals comptés comme identiques entre les deux lecteurs (option de profil `ta_marbuta_equivaut_ha`). Simulation : 15 des 25 pages écartées repassent ; les 10 autres gardent des désaccords de lettres réels.

## v5.12.9 (28 déc.)

Double lecture Usmani : graphies ourdoues comptées à tort comme désaccords (corrigé) ; 40 pages écartées, cause inconnue : les réponses du 2e lecteur sont maintenant conservées dans `cache/brut/*_double.txt`.

## v5.12.8 (27 déc.)

Usmani extrait en entier (1 601 lignes, p. 125 et 139 partielles) ; drapeau écrit à la place de la description réparé. À faire : `--pages 125,139 --refaire`, puis relancer la commande complète.

## v5.12.7 (24 déc.)

Geoffroy extrait en entier avec gemma : 3 188 lignes, 1 page en échec (258, JSON mal fermé) corrigée dans le code. À faire : relancer la page, puis double lecture du livre.

## v5.12.6 (24 déc.)

Double lecture réelle faite : 10 erreurs de lettres sur 11 signalées, 16 fausses alertes, 12 mots non lus. Test qui lançait une vraie extraction corrigé ; minimum Pillow revenu à 10.1.

## v5.12.5 (23 déc.)

CI et Release v5.12.3 vertes ; les 10 PR Dependabot regroupées (à valider avec les PDF) ; `python -m mujam.mesurer_double` croise la double lecture avec la revue. Voir `docs/versions/extraction_prenoms_llm_v5_12_5.md`.

## Objectif

Tout en LOCAL (pas de gros modèle par API) pour un RAG de prénoms : extraction par profil de livre (8 PDF) -> entrées COMPLÈTES propres à chaque livre -> jointure entre livres par entités, le prénom ARABE sans voyelles étant le pivot et les graphies latines des variantes (Karim / Kareem). Priorité : arabe voyellé le plus exact possible, au moindre coût, sur 12 Go de VRAM (gemma-4-12b-qat ; MoE / Bonsai plus tard).

Machine : Windows, PowerShell 5.1, Python anaconda, RTX 5070 Ti 12 Go, LM Studio (serveur sur le port 1234), Tesseract 5.5. Dépôt `Karim-DataScience/Mujam-OCR`. Les PDF, `fusion/`, `sortie_*/`, `comparaison/`, `analyse/` (sauf `stats_pages.json`) et `corrections.csv` ne sont jamais versionnés.

## État en cinq lignes

- Code v5.12.3 poussé, tests avec PDF : 336 + 148 + 23 OK ; CI des versions 5.12.x non vérifiée.
- Extraction complète : Abdur, Treasury, Haddadou (natif). Geoffroy : cache perdu, 37 pages rejouées. Hakim, Hareeri, Penoncourt, Usmani : essais de 2 à 4 pages.
- Gemma contre la revue humaine (95 mots signalés de Geoffroy) : 64 % exacts, 83 % sans contradiction, 11 erreurs de lettres dont 5 points perdus.
- Jamais lancés pour de vrai : double lecture gemma + olmocr, export RAG sur les vrais documents.
- Dépôt réorganisé : `mujam/` (code), `tests/`, lanceurs à la racine.

## Feuille de route (résumé ; détail au §7 du HANDOFF)

Immédiat : vérifier la CI et les 10 PR Dependabot ; double lecture réelle sur `sortie_rejeu_geoffroy` ; vérifier la page 28 d'Usmani. Court terme : conventions (fatha finale, revue en mots entièrement voyellés), extractions complètes de tous les livres, revue mixte. Moyen terme : entrées complètes par livre, `--analyser` étape 2 et leave-one-out, fusion et export RAG réels. Plus tard : découper le moteur, MoE / Bonsai.

## Règles de travail (détail au §11 du HANDOFF)

Français ; travailler depuis le zip ; tests sans PDF ET avec PDF puis `.\run.ps1 release` ; zip complet sous un NOUVEAU numéro de version avec note `docs/versions/…`, `VERSION` et REPRISE à jour ; étapes git en blocs PowerShell avec rappel de lire `git status` ; honnêteté sur ce qui n'est pas testé ; jamais de texte entre chevrons dans une commande.

## Prompt à coller

```
Je reprends mon projet Mujam-OCR : extraction EN LOCAL de dictionnaires de prénoms (PDF -> CSV/Excel/JSON puis RAG) avec un modèle de vision dans LM Studio. Je joins extraction_prenoms_llm_v5_12_4.zip. Lis dans cet ordre : docs/HANDOFF_2026-12-23.md (tout le contexte, l'état, la feuille de route, les règles de travail), REPRISE.md, docs/audits/AUDIT_2026-12-19.md. Tout est en français.
Applique les règles de travail du §11 du HANDOFF. Commence par ce que le §7 appelle « Immédiat », dans l'ordre. Pose-moi tes questions si besoin.
```
