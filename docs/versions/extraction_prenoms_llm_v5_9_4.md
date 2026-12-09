# v5.9.4 — le profil mémorisé n'écrase plus le PDF donné, autotest protégé, échecs visibles (8 déc. 2026)

## Ce qui change

- **Bug du moteur (cause du premier essai réel de `comparer_modeles`)** : un `profil` mémorisé dans `prenoms_config.json` (écrit par la TUI) était traité comme un `--profil` explicite et REMPLAÇAIT le PDF donné en ligne de commande. Chez l'utilisateur, config = Treasury : les 3 modèles de l'autotest ont tous été redirigés vers Treasury, qui a refusé l'autotest ; aucune page n'a été lue. Maintenant, si un PDF est donné en ligne de commande et pas `--profil`, le profil mémorisé est ignoré (avec un message) et le profil est détecté par le nom du fichier. Sans PDF en ligne de commande (usage de la TUI) : inchangé.
- **`comparer_modeles`** : l'autotest impose `--profil geoffroy_livre_des_prenoms_arabes` ; le PDF est contrôlé AVANT de charger un modèle (introuvable, ou autre livre que Geoffroy : arrêt immédiat) ; une tâche en échec s'affiche dans le rapport (`ÉCHEC (code N)` + la ligne d'erreur du moteur) au lieu de « — » partout.
- **`--export` sans cache** : erreur explicite (code 2), rien n'est créé. Avant, il fabriquait un dossier avec des CSV vides (« 286 pages à traiter »).
- **`--fusionner`** : affiche le nombre de lignes par document, signale les documents vides, échoue si la fusion est vide.
- **Outillage** : `run.ps1` enregistré avec BOM (accents corrects sous PowerShell 5.1), commande `run.ps1 caches`, tests de `test_devops` silencieux.

## Résultats et mesures

- Constaté chez l'utilisateur : chargements de 16 à 75 s (qwen_vlm_arabic_ocr ≈ 16 s, allenai/olmocr-2-7b ≈ 20-51 s, qwen/qwen3-vl-8b ≈ 38-75 s) ; messages de progression « … 15 s écoulées » présents ; `lms ps`, `unload --all` et la vérification du nom fonctionnent. Aucun de ces chargements n'approchait 240 s : le problème d'expiration d'origine n'est ni confirmé ni infirmé.
- Extraction native de Haddadou sur Windows : 1 117 entrées / 1 129 lignes, n° 725 absent, 57 sans genre (identique au §22 bis).
- Aucun cache de Geoffroy n'existe sur la machine de l'utilisateur (`sortie_llm` vide) ; caches présents : Abdur Rahman (142 fichiers), Treasury (165).

## Limites et à retenir

- Aucune comparaison de modèles n'a encore produit de résultat réel (autotest jamais exécuté jusqu'au bout) ; à refaire avec cette version.
- Le schéma v5.9.x n'est toujours pas validé sur de vrais caches (à faire sur Abdur Rahman et Treasury).
- Les tests dépendant du PDF de Geoffroy restent ignorés si le PDF n'est pas à la racine.

## Chiffres du code

`VERSION = "5.9.4"` ; `VERSION_SCHEMA = "2"` (inchangé).
