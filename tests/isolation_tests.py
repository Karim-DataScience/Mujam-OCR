"""Isolation des tests : à importer AVANT extraire_prenoms_llm (`import isolation_tests  # noqa: F401`).

Sans cela, `main()` lit le VRAI `prenoms_config.json` du projet (profil et PDF mémorisés par la TUI ou une session précédente) et les tests
changent de résultat selon la machine : constaté le 7 déc. 2026, 3 tests de `test_profils` / `test_controle_pdf` / `test_pdf_introuvable`
échouaient chez l'utilisateur (config -> profil « treasury_of_muslim_names », PDF Treasury trouvé à la racine) et passaient sur une machine propre.
N'a aucun effet en dehors des tests (le moteur lit PRENOMS_CONFIG s'il est défini, sinon prenoms_config.json à côté du script).
"""
import os
import socketserver
import sys
import tempfile

if not os.environ.get("PRENOMS_CONFIG"):
    os.environ["PRENOMS_CONFIG"] = os.path.join(tempfile.gettempdir(), "prenoms_config_tests_absente.json")


# Bruit des faux serveurs HTTP : quand le client coupe la connexion avant la fin de la réponse (délai, arrêt volontaire d'un test, fermeture
# du socket), `socketserver` affiche par défaut une trace « Exception occurred during processing of request … ConnectionAbortedError »
# (WinError 10053 sous Windows ; ConnectionResetError / BrokenPipeError ailleurs). Ce n'est pas un échec : on ne fait taire QUE les
# erreurs de connexion ; toute autre exception d'un faux serveur reste affichée.
_handle_error_origine = socketserver.BaseServer.handle_error


def _handle_error_silencieux(self, request, client_address):
    exc = sys.exc_info()[1]
    if isinstance(exc, (ConnectionError, TimeoutError)):   # ConnectionAborted / Reset / Refused, BrokenPipe sont des sous-classes de ConnectionError
        return
    _handle_error_origine(self, request, client_address)


socketserver.BaseServer.handle_error = _handle_error_silencieux
