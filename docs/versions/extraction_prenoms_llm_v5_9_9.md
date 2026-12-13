# v5.9.9 — Hareeri : genre complété par la rubrique (13 déc. 2026)

## Constat (vérifié sur le PDF de Hareeri, `islamic-names-dictionary.pdf`)

Le profil disait que le genre se lit dans le titre courant « Males / Females ». C'est vrai pour les pages 113-238 seulement. Les pages 69-111 (noms du Messager, prophètes, épouses et enfants du Prophète, dix compagnons, martyrs et participants de Badr, compagnons commandants, compagnonnes) ont d'autres titres : le modèle laisse donc le genre vide sur environ 43 pages, alors que la rubrique le donne sans ambiguïté. Carte des rubriques relue sur le PDF : p.1-54 introduction, 55-68 noms d'Allah, 69-72 Messager, 73-75 prophètes, 76-77 épouses, 78 enfants, 79 dix compagnons, 80 martyrs, 81-101 Badr, 102-103 commandants, 104-111 compagnonnes, 112-138 coraniques masculins, 139-155 coraniques féminins, 156-199 islamiques masculins, 200-237 islamiques féminins.

## Ce qui change

- `rubriques.GENRE_DE_RUBRIQUE` : genre certain de chaque rubrique (absent pour les noms d'Allah et pour les enfants du Prophète, fils ET filles).
- Option de profil `genre_depuis_rubrique` (activée pour Hareeri) : dans les sorties du schéma v2, le genre est complété par celui de la rubrique SEULEMENT si le modèle l'a laissé vide ; une lecture du modèle n'est jamais écrasée. Sans l'option : comportement inchangé. Sans modèle, sans LM Studio.
- Profil Hareeri : notes mises à jour avec les rubriques réelles.
- Tests : remplissage du genre (rubrique, modèle prioritaire, option désactivée, exclusions) ; carte des rubriques sur le vrai PDF (déjà présent, repasse OK).

## Non traité

- **Deux colonnes** (environ 111 pages sur 55-237, détection par la couche de texte) : aucune sortie réelle de Hareeri n'a été examinée, donc le défaut n'est pas prouvé ; une consigne de prompt ne peut pas être validée sans LM Studio.
- Genre de Pénoncourt sur les pages sans titre : PDF non fourni.
- Les sorties historiques (CSV/JSON/XLSX « prenoms_*.csv » du moteur) ne reçoivent pas ce remplissage : seul le schéma v2 et la table fusionnée.

## Tests (bac à sable Linux ; groupe unittest 312 OK sans aucun PDF, 3 ignorés)
