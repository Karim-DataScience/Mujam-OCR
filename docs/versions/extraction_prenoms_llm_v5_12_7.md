# v5.12.7 (24 décembre 2026)

- Réparation du JSON où `]` et `}` sont intervertis après l'arabe (deux formes, Geoffroy p. 258, 3 essais sur 3).
- Extraction complète de Geoffroy avec gemma-4-12b-qat (286 pages, avant ce correctif) : 3 188 lignes, 1 677 entrées, 131 « à vérifier », 1 page en échec.
- Vus dans la sortie, non corrigés : noms latins abîmés p. 182 et 281 ; arabe vide p. 95 (Abdoune) ; toutes les lignes en « sans_index » ; `donnees/index_geoffroy.json` est trop bruité pour contrôler la complétude.
