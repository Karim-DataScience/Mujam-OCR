# v5.12.6 (24 décembre 2026)

- Test `test_lancement_automatique_de_la_tui_sans_argument` isolé (ni PDF, ni LM Studio, ni prenoms_config.json).
- Pillow : minimum revenu à 10.1.0 ; Dependabot ignore Pillow 13.
- Double lecture réelle (gemma puis olmocr, 37 pages) : 233 accords, 53 désaccords, 4 non lus sur 322 mots ; pages écartées 116, 153, 242, 324.
  Sur la revue (95 mots) : 10 erreurs de lettres signalées sur 11 (manquée : p239-e4-b2), 16 fausses alertes, 12 non lus.
