# v5.9.6 — test hybride corrigé, tâche `cibles`, Hareeri sans introduction (12 déc. 2026)

## Ce qui change

- **Échec de `test_hybride_une_seule_requete_par_page` : diagnostiqué, ce n'était PAS une régression du moteur ni de Tesseract.** Reproduit à l'identique dans le bac à sable (Linux, Tesseract 5.3.4) avec le PDF de Geoffroy. Cause : le faux LM Studio du test repère les lignes `A1 : prénom « … »` avec une regex qui exige la fin de ligne juste après `»`, alors que le moteur ajoute à ces lignes `, translittération approximative « … » (aide pour les lettres de base ; l'image fait foi)` dès que Tesseract lit la tête de l'entrée. Le faux serveur ne répondait donc rien pour les mots arabes et `Adame` restait vide. Jusqu'ici le test était ignoré faute du PDF de Geoffroy. Correctif : regex du faux serveur tolérante à l'indice facultatif. Le moteur est inchangé.
- **Bruit `ConnectionAbortedError` des faux serveurs** : `isolation_tests.py` fait taire, pour les tests seulement, les erreurs de connexion (`ConnectionError`, `TimeoutError`) que `socketserver` affiche quand le client coupe avant la fin de la réponse ; toute autre exception reste affichée. Non reproductible sous Linux (WinError 10053) : à vérifier sur ta machine.
- **Avertissement « --methode donnée plusieurs fois »** du test bout en bout supprimé (le test n'ajoute plus `--methode vlm` s'il en passe un autre).
- **`comparer_modeles` 1.1.0 — tâche `cibles`** : relecture de l'arabe avec VÉRITÉ TERRAIN. Elle part de `benchmark/verite_passe_arabe.json` (119 lectures d'Abdur Rahman jugées sur les images), retrouve ces mots dans ton cache (`--cache`, page PDF + nom latin, dans l'ordre), VIDE leur arabe dans une copie, lance `--completer-arabe --seuil-passe2 99` (le vérificateur ne filtre plus : adoptées et refusées comptent) et compte les lectures exactes (lettres de base, voyelles ignorées, hamza / ya tolérés comme dans la vérité terrain). Pour les lectures étiquetées fausses, on ne connaît que l'erreur : « erreur reproduite » ou « autre lecture (à juger) », jamais comptée juste. Vérifie avant de charger le moindre modèle qu'il y a des cibles.
- **Pied d'égalité** : le rapport note l'ordre de passage, les dates, les essais, la réflexion et le contexte ; mets tous les modèles (gemma compris) dans le même `--modeles`. La tâche `relecture` signale « sans cible » quand le vérificateur ne voit aucun suspect (cas du cache Abdur).
- **Profil Hareeri** : `pages.debut` 17 -> 55 (pages 1-54 = introduction en prose, d'après la carte des rubriques établie en v5.9.0 sur le PDF). NON retraité ici : je n'ai pas le PDF de Hareeri dans ce bac à sable.

## Non traité

- Hareeri sur deux colonnes (la mise en page du profil ne les décrit pas) et genre de Pénoncourt sur les pages sans titre : il faut les PDF et un vrai modèle pour valider ; modifier un prompt à l'aveugle risque une régression.
- Tâche `cibles` jamais lancée contre un vrai LM Studio ni sur ton vrai cache (testée avec un exécuteur factice et un cache synthétique).

## Tests (bac à sable Linux, Tesseract 5.3.4 fra/ara, PyMuPDF, PDF de Geoffroy présent)

`test_extraire_prenoms_llm.py` 148 OK ; `test_prenoms_tui.py` 23 OK ; groupe unittest : voir REPRISE §22 octies ; `ruff check .` propre.
