# v5.10.0 — `--analyser` : première étape sans profil (objectif B), sans modèle (13 déc. 2026)

## Ce que fait la commande

`python extraire_prenoms_llm.py mon_livre.pdf --analyser` mesure le PDF SANS profil, SANS configuration et SANS modèle (aucun LM Studio) :

- **disposition de chaque page** (une colonne / deux colonnes / vide / étroite) d'après le profil vertical de l'encre sur l'image : marche aussi sur un SCAN sans couche de texte ;
- **segments lissés** (« p.112-237 : deux colonnes ») : une page isolée ne crée pas de segment (vote des pages voisines, segment minimum de 4 pages) ;
- couche de texte intégrée (part des pages), pages doubles (largeur > 1,2 × hauteur), pages vides ;
- écrit `analyse/<nom>_analyse.json` (mesures par page) et `analyse/brouillon_<nom>.json` (profil brouillon) ; **ne touche pas à `profils/`** : à relire, compléter, puis copier.

Temps mesuré (bac à sable) : 2 s pour 238 pages (texte numérique), 14 s pour 448 pages (scan de 1362 × 2154 px).

## Vérifié sur deux vrais livres (images regardées)

- **Hareeri** (238 p.) : une colonne p.1-111, **deux colonnes p.112-237** (noms coraniques et islamiques, masculins et féminins). Page 130 et 200 vues à l'image.
- **Geoffroy** (448 p., scan sans texte) : une colonne p.1-341, deux colonnes p.342-438 = l'**index** (« Abdelkarim … 99 », page 400 vue à l'image) ; le profil manuel s'arrête bien à la page 338.

Cela confirme que les deux colonnes de Hareeri concernent 126 pages, mais **pas** qu'un modèle les lit mal : aucune sortie réelle de ces pages n'a été examinée.

## Ce que le profil brouillon contient, et ne contient pas

Mesuré : disposition (une consigne « deux colonnes, colonne de gauche puis colonne de droite » est ajoutée à `mise_en_page` pour les segments à deux colonnes : NON validée avec un modèle), couche de texte, pages doubles. **Non déterminé** (valeurs par défaut du profil générique, listées dans `notes`) : première / dernière page d'entrées (`pages` reste 1-0), décalage de numérotation, langue, écritures présentes, genre, champs spécifiques, exemple. Ces champs demandent de lire les pages : étape suivante (description par le modèle de vision), jamais testée avec un vrai modèle.

## Limites honnêtes

- La disposition ne dit rien du contenu : une introduction en prose (Hareeri p.17-54) est « une colonne » comme les noms d'Allah.
- Seuil de détection (creux central < 10 % de l'encre moyenne) réglé sur ces deux livres ; texte de gauche à droite supposé ; l'arabe seul, les tableaux, les planches et le tifinagh ne sont pas traités.
- Pas encore de protocole « leave-one-out » sur les 8 PDF : seuls 2 PDF sont disponibles ici.

## Tests (bac à sable Linux)

`test_analyse_pdf.py` (nouveau, 11 tests : PDF fabriqués ; 2 sur les vrais livres, ignorés sans PDF) ; ajouté à `run.ps1` et à la CI. Résultats d'ensemble : voir REPRISE §22 duodecies.
