# v5.12.2 — drapeaux affinés d'après les lignes réelles (20 déc. 2026, soir)

Les lignes que tu as listées (`prenoms_arabes.csv` des essais) ont tranché :

- **Treasury** (5 `genre_a_verifier`) : tous des noms COMPOSÉS masculins (« Saahib ul Fadeelah », « Mutahhar ul Jannah »…) dont le dernier mot est féminin : faux positifs. **Hareeri** (4) : des prénoms simples en ة dont deux sont douteux (Rahmah, Rishdah classés MASCULIN), un probablement juste (Rifāʿah) : la règle y a une vraie utilité.
- La v5.12.1 rendait `masculin_en_ta_marbuta` informatif pour les deux livres : **annulé** (il aurait caché Rahmah et Rishdah). À la place, la règle ne s'applique plus aux arabes de plusieurs mots (noms composés) : Treasury tombe à 0, Hareeri garde ses 4 lignes à regarder. Les profils Hareeri et Treasury redeviennent comme en v5.12.0.
- Nouveau drapeau **`formule_honorifique`** : « صلى الله عليه وسلم » (et formules voisines) lue comme un prénom (cas Treasury, avec `prenom_court` et `caracteres_suspects`). La ligne n'est pas supprimée, seulement signalée.
- Non traité, constaté : Abdur « Akhtar (Per.) » : l'indication d'origine est restée dans le prénom (1 ligne sur 34) ; le drapeau `caracteres_suspects` a fait son travail ; pas de correction automatique pour l'instant.
- `--mesurer-corrections` : la colonne « nom » est ajoutée à `mesure_revue.csv`, et une ALERTE s'affiche si plus de la moitié des mots ont des lettres différentes (signe que les identifiants ne désignent plus les mêmes mots dans un cache refait).
