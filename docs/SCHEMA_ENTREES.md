# Schéma d'entrée complète par livre (v5.11.0)

Noyau commun à tous (voir `schema_sortie.NOYAU`) + colonnes `champs` du profil, extraites du texte imprimé (`description` reste intacte). Ce tableau dit ce qui existe ; ce qui manque demande de regarder les pages (étape 2 de `--analyser`, non faite) et ta validation.

| Livre (source) | Champs propres déjà extraits | Imprimé mais sans champ (à décider) |
|---|---|---|
| geoffroy | translittération, équivalent_étranger, thème, sous_thème, mixte | |
| abdur_rahman, hakim, treasury | aucun (nom, arabe, sens) | hakim : variante d'orthographe = `variantes` ; patronymes des Compagnons de Badr (treasury) |
| usmani | précision | origine entre parenthèses (couverte par `langue_origine`) |
| penoncourt | exemples, forme_féminine, mixte | |
| hareeri | rubrique, mentions_coran, référence | |
| haddadou | numéro_imprimé, racine, source_langue, lecture_probable, sens, remarques (extraction native) | pas d'arabe : `arabe_attendu` = false |

Pivot RAG : `clé_arabe` (lettres seules) ; latin = alias ; formes voyellées gardées. Limite : sans voyelles, des noms distincts partagent une clé (`voyelles_divergentes`).
