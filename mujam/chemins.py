"""Emplacements du projet. RACINE = dossier qui contient `profils/`, `benchmark/`, `donnees/`, les PDF et les dossiers `sortie_*` (et NON le paquet)."""
import os

PAQUET = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(PAQUET)
