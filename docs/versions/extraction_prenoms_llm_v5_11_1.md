# v5.11.1 — ménage : audit, documentation, petites corrections (19 déc. 2026)

Aucune modification de comportement du moteur ; version « maintenance ».

- **Audit du projet** : `docs/audits/AUDIT_2026-12-19.md` (inventaire, graphe d'imports, vulture / bandit / radon, 12 constats, proposition de réorganisation v5.12.0 non faite). L'ancien `AUDIT.md` (20 oct., v4.2.1) est archivé dans `docs/audits/`.
- **Documentation** : `README.md` réécrit (installation, démarrage rapide, chaîne étape par étape, sorties, profils, tests, dépannage, carte des fichiers) ; l'ancien README (51 Ko, par version) est dans `docs/historique/README_ancien_v4_a_v5_11.md` ; `REPRISE.md` ramené à l'essentiel (état, feuille de route, règles de travail, prompt) ; journal complet dans `docs/historique/REPRISE_journal_v4_a_v5_11.md`.
- **PyMuPDF** : `import pymupdf` (repli sur `fitz`) partout : plus d'avertissement d'obsolescence dans les tests.
- **Code mort retiré** : `comparer_modeles.cle_modele`, `extraction_native.RE_INDEX`. `benchmark_arabe` : MD5 marqué `usedforsecurity=False` ; `controle_index` : dossier temporaire par `tempfile`.
- Tests : 331 + 148 + 23, comme en v5.11.0 (sans PDF, bac à sable). **Avec PDF : à faire chez toi** (`.\run.ps1 test`, après `Unblock-File .\run.ps1`).
