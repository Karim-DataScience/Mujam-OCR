# v5.9.8 — la CI échouait sur v5.9.6 et v5.9.7 : `comparer_modeles` n'exige plus le PDF de Geoffroy hors autotest (12 déc. 2026)

## Ce qui s'est passé

Les workflows CI et Release ont échoué sur v5.9.6 et v5.9.7 (v5.9.5 passait). Diagnostic fait SANS les journaux GitHub (non fournis) : reproduit en retirant tous les PDF du dossier du projet, comme sur le runner (les PDF, sous droit d'auteur, ne sont pas dans le dépôt). 4 tests de `test_comparer_modeles.py` échouent alors, tous introduits en v5.9.6 : `TestCibles` (3) et `TestRelectureSansCible` (1).

Cause réelle, dans l'outil et pas seulement dans les tests : `comparer_modeles.main()` refusait de démarrer (« PDF introuvable ») même pour `--taches cibles` ou `--taches relecture`, qui n'ont pas besoin du livre de Geoffroy. Chez toi les tests passaient parce que le PDF était à la racine du projet.

## Correctif

- `comparer_modeles` 1.1.2 : le PDF n'est exigé que si la tâche `autotest` est demandée (l'autotest garde son contrôle avant tout chargement de modèle).
- Test de non-régression `test_cibles_ne_demande_pas_le_pdf_de_geoffroy_mais_l_autotest_oui` (neutralise `trouver_pdf`, donc ne dépend pas d'un PDF présent à la racine) ; vérifié qu'il échoue avec l'ancienne condition.

## Tests (bac à sable Linux, SANS aucun PDF dans le dossier : conditions de la CI)

Groupe unittest 310 OK (3 ignorés) ; moteur 148 OK ; interface 23 OK ; `ruff check .` propre. Non vérifié : Windows et Python 3.13 (matrice de la CI), et les journaux GitHub réels.
