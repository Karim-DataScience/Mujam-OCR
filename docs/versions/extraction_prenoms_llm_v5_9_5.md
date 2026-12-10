# v5.9.5 — « à vérifier » utilisable, premières mesures réelles de modèles, tests isolés du PDF de Geoffroy (9 déc. 2026)

## Ce qui change

- **« À vérifier » saturé** (premiers exports réels, schéma v5.9) : 92 % des lignes d'Abdur Rahman (2 359 / 2 572) et 57 % de celles de Treasury (1 682 / 2 960) étaient comptées « à vérifier ». Deux causes : (1) l'index de fusion comptait `arabe_sans_voyelles`, pourtant informatif à l'export (bug) ; (2) `sans_point_final` et `description_courte`, conçus pour les longues descriptions de Geoffroy, s'appliquent à des glossaires dont les définitions sont courtes par nature. Nouvelle clé de profil `drapeaux_informatifs` (liste), posée sur `abdur_rahman` et `treasury` seulement ; les drapeaux restent écrits dans la colonne `à_vérifier` mais ne comptent plus ni dans les totaux ni dans l'index ni dans le surlignage Excel. Enregistrée dans `schema.json` pour que `--fusionner` l'applique par document. Geoffroy et les autres profils : inchangés.
- **Tests** : `test_comparer_modeles` n'est plus dépendant des vrais PDF à la racine (2 échecs constatés sur la machine de l'utilisateur dès que le PDF de Geoffroy y est) ; fichiers de test refermés (ResourceWarning).
- **MLOps** : `mlops/historique_modeles.csv` créé avec les 33 premières mesures réelles ; la colonne `version` y porte la VERSION du projet (et non celle de `comparer_modeles`) ; option `--version` pour un rapport plus ancien.
- **Dependabot** : `versioning-strategy: increase-if-necessary` pour `pip`.

## Résultats et mesures (autotest hybride, 4 pages de Geoffroy, 3 essais — mesuré le 9 déc. 2026 sur RTX 5070 Ti 12 Go)

| Modèle | vedettes | parasites | arabe exact | voyelles | s / page | chargement |
|---|---|---|---|---|---|---|
| qwen_vlm_arabic_ocr (8,9 Go) | 6/35 | 1 | 0/22 | 0/7 | 149 | 19 s |
| allenai/olmocr-2-7b | 33/35 | 6 | 19/22 | 39/39 | 24 | 64 s |
| qwen/qwen3-vl-8b | 35/35 | 0 | 22/22 | 29/35 | 14 | 38 s |
| *google/gemma-4-12b-qat (REPRISE, nov. 2026, autre session)* | — | — | 22/22 | 35/35 | 7,9 | — |

Lecture : aucun des trois ne dépasse gemma-4-12b-qat sur ces 4 pages. qwen3-vl-8b l'égale sur l'arabe exact mais lit moins de voyelles et prend ~1,8× plus de temps. qwen_vlm_arabic_ocr ignore la consigne de structure et boucle (« boucle_reponse »). Le dénominateur des voyelles dépend des lignes retrouvées, donc n'est pas comparable d'un modèle à l'autre. Gemma n'a pas été remesuré dans la même session.

Constat sur les exports réels : Abdur Rahman 2 572 lignes (1 530 M / 1 042 F, arabe rempli 2 416), pages 92 et 132 absentes du cache ; Treasury 2 960 lignes (arabe rempli 2 930), 8 pages partielles, 13 pages suspectes (155 à 165 + 108-109) ; fusion de 3 documents : 6 661 lignes, 9 616 clés.

## Limites et à retenir

- Le jeu d'autotest est de 4 pages : un écart de quelques points n'est pas significatif.
- Les nouveaux comptes « à vérifier » après `drapeaux_informatifs` ne sont pas encore connus (à mesurer en ré-exportant).
- Les 55 + 23 tests dépendant du PDF de Geoffroy n'ont pas encore tourné (l'exécution de `run.ps1 release` s'est arrêtée avant).

## Chiffres du code

`VERSION = "5.9.5"` ; `VERSION_SCHEMA = "2"` (inchangé ; `schema.json` gagne la clé `drapeaux_informatifs`, ajout compatible).
