# v5.12.11 (29 décembre 2026)

- Revue : quand la mise en page n’est pas reconnue, recadrage de la ligne repérée par le nom latin (Tesseract). Sans correspondance sûre, pas d’image (le lien vers la page reste).
- Essayé sur `benchmark/pages/img2_usmani.png` (Tesseract 5.3.4, anglais) : 8 lignes sur 9.
- Non testé : avec le PDF d’Usmani, Tesseract français, Windows.
- La saisie gardée par le navigateur était commune à tous les livres (mêmes identifiants `pNNN-eN-bN`) : le titre de la page, qui sert de clé, porte maintenant le nom du dossier de sortie. La saisie faite dans une ancienne page reste sous l’ancienne clé.
