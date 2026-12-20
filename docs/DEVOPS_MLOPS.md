# DevOps, MLOps et GitHub Actions

Ajouté en v5.9.3. Objectif : qu'une régression (code, colonnes de sortie, qualité d'un modèle) soit détectée par une machine avant de l'être par toi, et que publier une version soit reproductible.

## Vue d'ensemble

| Couche | Fichier | Ce que ça garantit | Où ça tourne |
|---|---|---|---|
| Qualité du code | `ruff.toml`, `ruff check .` | pas d'import mort, pas d'`except Exception` sans justification (`# noqa: BLE001`) | CI + `.\run.ps1 lint` |
| Contrat de données | `ci/valider_projet.py`, `ci/schema_attendu.json` | les colonnes communes de `schema_sortie.py` ne changent pas sans que tu l'aies décidé | CI + `.\run.ps1 valider` |
| Tests | `tests/test_*.py` | tests unitaires sans LM Studio (faux serveur) | CI (Linux + Windows, Python 3.12 + 3.13) + `.\run.ps1 test` |
| Release | `.github/workflows/release.yml` | une version n'est publiée que si la CI passe, `VERSION` = étiquette et la note `docs/versions/…` existe | GitHub, au `git push origin vX.Y.Z` |
| MLOps : évaluation | `.github/workflows/eval-modeles.yml`, `comparer_modeles.py` | comparaison de modèles sur ton GPU, à la demande | runner auto-hébergé (ta machine) |
| MLOps : suivi | `mlops/suivi_modeles.py`, `mlops/baseline.json`, `mlops/historique_modeles.csv` | historique des mesures + échec si un modèle de la baseline régresse | à la suite de la comparaison |
| Conteneur | `Dockerfile`, `.dockerignore` | environnement reproductible sans GPU (LM Studio reste sur l'hôte) | CI (non bloquant) + `.\run.ps1 docker` |
| Dépendances | `.github/dependabot.yml`, job `pip-audit` | mises à jour et alertes hebdomadaires | GitHub |

## Les workflows

**`ci.yml`** : déclenché à chaque `push` sur `main`, chaque pull request, à la main, et appelé par `release.yml`. Quatre jobs : `lint` (ruff + validation du projet), `tests` (matrice 2 OS × 2 versions de Python), `audit-dependances` (informatif), `docker` (non bloquant). Les PDF des livres ne sont pas dans le dépôt : **les tests qui en dépendent (55 + 23 + 3) sont ignorés sur GitHub**. Ils tournent sur ta machine ; ne considère pas la CI verte comme une preuve sur ces points.

**`release.yml`** : `git tag v5.9.3` puis `git push origin v5.9.3`. Enchaîne CI → contrôle `VERSION` = étiquette et note de version → archive `git archive` (uniquement les fichiers suivis) + `SHA256SUMS.txt` → release GitHub avec la note `docs/versions/extraction_prenoms_llm_v5_9_3.md` comme description.

**`eval-modeles.yml`** : lancement manuel (onglet *Actions* → *Évaluation des modèles* → *Run workflow*). Charge chaque modèle (`lms load`), lance l'autotest et/ou la relecture, écrit le rapport dans l'onglet du run, puis applique la porte de qualité.

## MLOps : suivi et porte de qualité

```powershell
python comparer_modeles.py --lister
python comparer_modeles.py --modeles "google/gemma-4-12b-qat" --taches autotest --delai-chargement 1800
python mlops/suivi_modeles.py comparaison/comparaison_modeles.json
```

- **Historique** : `mlops/historique_modeles.csv` (format long, `date;version;modele;tache;metrique;valeur`) ; les lignes s'ajoutent, rien n'est écrasé. Il est versionné dans Git : commite-le après une évaluation que tu veux garder.
- **Porte de qualité** : seuls les modèles de `mlops/baseline.json` sont jugés. Aujourd'hui : `google/gemma-4-12b-qat`, autotest hybride, avec les seules mesures connues (22/22 arabe exact, 35/35 voyelles, 7,9 s/page ; REPRISE §21). Tolérances : ratio en baisse de plus de 0,05 ou durée en hausse de plus de 50 % = échec. Un modèle hors baseline est mesuré et historisé, jamais jugé.
- **Mettre à jour la baseline** est une décision : après une évaluation validée par toi (prompt, profil ou modèle changé volontairement), modifie `mlops/baseline.json` dans le même commit que le changement.

## Runner auto-hébergé (pour `eval-modeles.yml`)

GitHub n'a ni GPU ni LM Studio : l'évaluation doit tourner sur ta machine.

1. Dépôt → *Settings* → *Actions* → *Runners* → *New self-hosted runner* → Windows ; suis les commandes affichées.
2. À la configuration, ajoute le label **`lmstudio`** (le workflow demande `self-hosted, windows, lmstudio`).
3. Lance le runner dans ta session ouverte (`run.cmd`) plutôt qu'en service Windows : LM Studio et la commande `lms` doivent tourner dans la session de l'utilisateur. **Non testé** : si tu l'installes en service et que `lms` est introuvable, c'est la cause probable.
4. *Settings* → *Secrets and variables* → *Actions* → *Variables* : crée `PDF_LIVRE` = chemin complet du PDF de Geoffroy sur cette machine (ou renseigne l'entrée `pdf` à chaque lancement).
5. **Sécurité** : un runner auto-hébergé exécute le code du dépôt sur ta machine. Le workflow n'est déclenchable que manuellement, jamais sur `pull_request`. Si le dépôt est public, garde *Settings → Actions → General → « Require approval for all outside collaborators »*.

## Protection de la branche (recommandé, à faire dans GitHub)

*Settings* → *Branches* → règle sur `main` : exiger les contrôles « Lint et validation du projet » et « Tests (…) » avant fusion. Ne pas exiger « Image Docker » tant qu'elle n'a pas été verte.

## Conteneur

```powershell
.\run.ps1 docker
docker run --rm mujam-ocr:local --cli
docker run --rm -v "${PWD}:/data" -w /data mujam-ocr:local --profil haddadou_prenoms_amazighs --extraction-native --sortie /data/sortie_haddadou
```

Dans le conteneur, LM Studio n'est joignable que via `--url http://host.docker.internal:1234`, et si LM Studio écoute hors de localhost.

## Ce qui n'est PAS testé

- Aucun workflow n'a tourné sur GitHub : `actionlint` ne signale aucun problème et le YAML est valide, mais le premier vrai run peut révéler un souci (permissions, nom d'action, runner).
- `Dockerfile` : jamais construit (pas de Docker dans l'environnement de développement) ; son job CI est non bloquant pour cette raison.
- `run.ps1` : jamais exécuté (pas de PowerShell dans l'environnement de développement).
- `eval-modeles.yml` : jamais lancé, et jamais contre un vrai LM Studio.
- `mlops/suivi_modeles.py` est testé sur des rapports de forme conforme au code de `comparer_modeles.py`, pas sur un rapport issu d'un vrai LM Studio.
- Les actions sont épinglées par version majeure (`@v4`, `@v5`), pas par empreinte (SHA) ; Dependabot les met à jour.
