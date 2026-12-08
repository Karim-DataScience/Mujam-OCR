## Ce qui change

## Vérifications
- [ ] `.\run.ps1 test` vert sur ma machine (PDF réels présents)
- [ ] `.\run.ps1 lint` et `.\run.ps1 valider` verts
- [ ] Colonnes de sortie modifiées ? -> `ci/schema_attendu.json` ET `VERSION_SCHEMA` mis à jour ensemble
- [ ] Nouvelle version ? -> `VERSION` du code + `docs/versions/extraction_prenoms_llm_vX_Y_Z.md`
- [ ] Modèle ou prompt modifié ? -> comparaison relancée (workflow « Évaluation des modèles ») et `mlops/baseline.json` revu

## Ce qui n'est PAS testé
