# v5.12.1 — drapeau « masculin en ة » séparé, plage d'Usmani (20 déc. 2026)

Constats sur ta sortie du 20 déc. (re-export des `sortie_essai_*` puis `.\bilan_local.ps1 resume`, qui lit `prenoms_arabes.csv`) :
- **Corrigés par la v5.11.0, confirmés** : plus de `caracteres_suspects` pour Hakim et Hareeri, plus d'`arabe_vide` pour Haddadou, plus de `genre_a_verifier` pour Hakim. Lignes « à vérifier » : Hakim 28 → 0, Hareeri 79 → 5.
- **Hareeri 4 et Treasury 5 `genre_a_verifier`** : leur genre est rempli (79/79 et 49/49) ; la règle « MASCULIN + arabe finissant par ة » les signalait. Cette règle protège Geoffroy, mais beaucoup de prénoms masculins sont vraiment en ة (Hamza, Talha, Usama…). *Hypothèse non vérifiée sur les lignes elles-mêmes* : liste-les (commande dans la réponse) avant d'en tirer plus.

## Changements
- Deux drapeaux au lieu d'un : `genre_a_verifier` = genre ABSENT (profil qui l'attend) ; `masculin_en_ta_marbuta` = genre masculin et arabe en ة (hors « mixte »). Geoffroy : comportement identique (les deux comptent). **Hareeri et Treasury** : `masculin_en_ta_marbuta` devient informatif (il reste écrit dans la colonne, il ne compte plus dans « à vérifier »).
- Export unifié : quand le genre est complété par la rubrique (Hareeri), le drapeau de genre vide est retiré et `masculin_en_ta_marbuta` est posé si l'arabe finit en ة.
- **Usmani** : `pages` = 28 à 249 (`mesurer_plage.py` : Male Names jusqu'à la p. 170, Female Names ensuite ; peu de noms reconnus sur les p. 5 à 27, donc introduction probable : à confirmer en regardant les p. 27 et 28). L'essai de Usmani donnait 0 ligne parce que le cache ne contenait que les p. 20 et 21 (essai ancien), pas parce que la lecture échoue ; à refaire avec `.\bilan_local.ps1 essai -Profil usmani_islamic_names` (pages 60 et suivantes), modèle chargé.
- Tests : `test_francais`, `test_extraire_prenoms_llm`, `test_v5110`, `test_schema_sortie` adaptés au nouveau drapeau.
