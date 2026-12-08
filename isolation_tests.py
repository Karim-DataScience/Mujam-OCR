"""Isolation des tests : à importer AVANT extraire_prenoms_llm (`import isolation_tests  # noqa: F401`).

Sans cela, `main()` lit le VRAI `prenoms_config.json` du projet (profil et PDF mémorisés par la TUI ou une session précédente) et les tests
changent de résultat selon la machine : constaté le 7 déc. 2026, 3 tests de `test_profils` / `test_controle_pdf` / `test_pdf_introuvable`
échouaient chez l'utilisateur (config -> profil « treasury_of_muslim_names », PDF Treasury trouvé à la racine) et passaient sur une machine propre.
N'a aucun effet en dehors des tests (le moteur lit PRENOMS_CONFIG s'il est défini, sinon prenoms_config.json à côté du script).
"""
import os
import tempfile

if not os.environ.get("PRENOMS_CONFIG"):
    os.environ["PRENOMS_CONFIG"] = os.path.join(tempfile.gettempdir(), "prenoms_config_tests_absente.json")
