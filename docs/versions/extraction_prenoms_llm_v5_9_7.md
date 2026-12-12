# v5.9.7 — première mesure `cibles` réelle, normalisation ya/kaf persans, test TUI (12 déc. 2026)

## Ce qui change

- **`comparer_modeles` 1.1.1 : ya (ی) et kaf (ک) persans = ya / kaf arabes** dans `norm_arabe`. La vérité terrain d'Abdur Rahman imprime les noms persans avec le ya persan ; les modèles rendent le ya arabe. Sur la première mesure réelle, 9 des 12 « erreurs » de gemma étaient ce seul artefact de comparaison. Les chiffres du premier rapport (`comparaison_modeles.md` du 12 déc.) sont donc trop bas ; les chiffres corrigés sont ci-dessous.
- **`test_prenoms_tui.py::test_rapport_depuis_l_interface`** (échec sous Windows, 22/23, passait sous Linux) : course dans le TEST. Le zip du rapport apparaît avant que le fil écrive « rapport de debug : … » dans le journal ; le test lisait le journal tout de suite. Il attend maintenant la ligne. Le moteur et l'interface sont inchangés.
- Le tag v5.9.6 a été posé alors que ce test échouait (`run.ps1 release` s'était arrêté) : la v5.9.7 le corrige.

## Mesures réelles (12 déc. 2026, une seule session, RTX 5070 Ti 12 Go, essais 3, réflexion coupée)

Autotest hybride (4 pages de Geoffroy) : gemma-4-12b-qat 22/22 arabe exact, 35/35 voyelles, 7,9 s/p ; qwen3-vl-8b 22/22, 29/35, 13,9 s/p ; olmocr-2-7b 19/22, 6 parasites, 24,1 s/p.

Cibles (119 lectures d'Abdur, 111 étiquetées justes), après correction ya/kaf, recalculé depuis le JSON du rapport :

| Modèle | Exactes / 111 | % | Durée (7 pages) | Non lues |
|---|---|---|---|---|
| google/gemma-4-12b-qat | 108 | 97,3 | 41,5 s | 0 |
| qwen/qwen3-vl-8b | 102 | 91,9 | 204,8 s | 0 |
| allenai/olmocr-2-7b | 98 | 88,3 | 74,6 s | 3 |

Erreurs restantes de gemma : « Abd-ul-Ahad » rendu « عبدالواحد » (normalisation vers un nom courant, déjà vue en v5.5.0, coût vérificateur 0,25 : adoptée à `--seuil-passe2` 0,5, refusée à 0,2), « Dil Nawaz » → « دلواز » (nun sautée), « Farih » → « فرح » (alef sautée). qwen3-vl-8b : 9 erreurs de lettres, 5× plus lent. olmocr : 13 erreurs dont 3 non lues et un « عبد الواحد » pour « Akbar » (coût 5,5).

## Limites

- Vérité terrain lue sur les images par Claude, non vérifiée par un arabophone ; « Pasha (Tur) » : la vérité a « باشا », les deux modèles « پاشا » (pe) : possible erreur de la vérité, comptée fausse ici.
- Les 8 lectures étiquetées FAUSSES : les trois modèles en reproduisent 1 ou 2 ; les autres donnent une autre lecture non jugée.
- Un seul livre, une seule passe de chaque : l'écart gemma / qwen (5 points) est net, l'écart qwen / olmocr (3,6 points) ne l'est pas.
