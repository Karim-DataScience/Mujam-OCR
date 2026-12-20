# v5.12.0 — réorganisation du dépôt en paquet + mesure de la revue humaine (20 déc. 2026)

## 1. Réorganisation (aucun changement de comportement voulu)

- **`mujam/`** : les 18 modules de code (+ `chemins.py`, qui fixe `RACINE`). Imports internes en `from mujam import …`.
- **`tests/`** : les 16 fichiers de test et `isolation_tests.py` ; ils se lancent par `python -m unittest tests.test_xxx` (moteur : `python -m tests.test_extraire_prenoms_llm`).
- **Racine** : cinq lanceurs de 3 lignes (`extraire_prenoms_llm.py`, `benchmark_arabe.py`, `comparer_modeles.py`, `mesurer_plage.py`, `prenoms_tui.py`) : les commandes de `bilan_local.ps1`, `lancer.bat`, du Dockerfile et des workflows sont donc INCHANGÉES. Les dossiers `sortie_*`, `analyse/`, `profils/`, `benchmark/` restent à la racine du projet (`RACINE`, comme avant : « à côté du script »).
- Adaptés : `run.ps1` et `ci.yml` (noms `tests.test_…`), `ci/valider_projet.py` et `mlops/suivi_modeles.py` (VERSION lue dans `mujam/`), `.pre-commit-config.yaml`, `test_devops`. Le contournement `sys.modules.setdefault` du moteur (double copie du module quand il est lancé en script) disparaît.
- Vérifié (bac à sable, sans PDF) : mêmes nombres de tests qu'en v5.11.1, 331 (6 ignorés) + 148 (55 ignorés) + 23 (23 ignorés), plus 3 nouveaux (`test_mesurer_revue`) ; ruff propre ; lanceurs essayés depuis un autre dossier ; les `sortie_*` se créent au même endroit.
- **À faire chez toi** : tests AVEC PDF (`.\run.ps1 test` après `Unblock-File`), puis `.\bilan_local.ps1 tout`. Non vérifié : TUI sous Windows, tests dépendant des PDF.
- Attention au dézippage : l'ancien contenu de la racine n'est pas supprimé. Il faut effacer les anciens modules et tests de la racine (liste dans la réponse), sinon ils resteraient en doublon.

## 2. Mesure de la revue humaine

`--mesurer-corrections corrections.csv [--sortie dossier]` (module `mujam/mesurer_revue.py`) :
- **audit de la feuille** (sans cache) : coquilles probables dans l'arabe tapé. Sur ta feuille (96 lignes, 89 arabes) : p253-e7-b1 et b2 (diacritique en tête : « َثرْوَة »), p121-e6-b1 (voyelles partielles : « نظام الدِّين »), p153-e7-b1 (« مجير » sans voyelles) ; déjà signalé en 4.4.1 : p191-e7-b1 (« كُحَيْلَاة », probablement كُحَيْلَاء).
- **mesure** (avec le cache de gemma sur Geoffroy) : le cache garde la lecture d'avant (`corrections_manuelles`) ; le rapport donne lectures justes, voyelles seules, lettres différentes, CER, et `mesure_revue.csv`. Ces mots ayant été signalés avant la revue, ce taux n'est pas le taux d'erreur global.
- Ta feuille ne recoupe aucune page de la vérité « lue par Claude » (`verite_terrain.py` : p. 55, 56, 100, 150) ; l'erreur de cette vérité reste donc à mesurer.
