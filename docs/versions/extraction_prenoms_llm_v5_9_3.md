# v5.9.3 — tests isolés de la machine, couche DevOps / MLOps (8 déc. 2026)

## Ce qui change

- **Tests** : les tests ne lisent plus le `prenoms_config.json` de l'utilisateur ni les PDF posés à la racine (`isolation_tests.py`, importé avant le moteur). Sur la machine de l'utilisateur, 5 tests échouaient pour cette raison ou parce que le terminal était interactif (`test_benchmark_arabe` : la question « Installer maintenant ? » était posée).
- **Lint** : `ruff.toml` ; 4 `except Exception` voulus annotés `# noqa: BLE001`, 2 f-strings sans champ, 2 variables/imports inutilisés.
- **Contrat de données** : `ci/valider_projet.py` + `ci/schema_attendu.json` (colonnes communes de `schema_sortie.py`, profils, version, index).
- **MLOps** : `mlops/suivi_modeles.py` (historique CSV + porte de qualité), `mlops/baseline.json`.
- **GitHub Actions** : `ci.yml`, `release.yml`, `eval-modeles.yml` (runner auto-hébergé), `dependabot.yml`, modèle de pull request.
- **Outillage** : `run.ps1`, `Dockerfile`, `.dockerignore`, `.gitattributes`, `.pre-commit-config.yaml`, `requirements-dev.txt`, `docs/DEVOPS_MLOPS.md`.

## Résultats et mesures

- Environnement de développement (Linux, sans PDF ni config) : 282 tests unitaires OK (3 ignorés), moteur 148 OK (55 ignorés), interface 23 ignorés.
- Même suite avec 7 PDF à la racine, la config de l'utilisateur et un terminal simulé : 282 OK.
- Les 5 échecs de l'utilisateur ont été reproduits puis corrigés (4 : configuration mémorisée ; 1 : terminal interactif).
- `actionlint` 1.7.7 : 0 problème sur les 3 workflows (2 erreurs YAML — « : » dans un `name:` — corrigées avant livraison).

## Limites et à retenir

- Aucun workflow n'a encore tourné sur GitHub ; `Dockerfile`, `run.ps1` et `eval-modeles.yml` jamais exécutés.
- Le PDF de Geoffroy était absent : les 55 + 23 tests qui en dépendent restent ignorés, et la validation du schéma v5.9.x sur de vrais caches (tâche 1) n'est pas faite.
- Les tests restent plus lents sous Windows (≈ 100 s mesurés chez l'utilisateur contre ≈ 20 s sous Linux) : cause non identifiée.

## Chiffres du code

`VERSION = "5.9.3"` ; `VERSION_SCHEMA = "2"` (inchangé).
