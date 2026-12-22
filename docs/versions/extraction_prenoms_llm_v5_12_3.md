# v5.12.3 — première mesure de gemma contre ta revue humaine (21 déc. 2026)

## Mesure (rejeu de 37 pages de Geoffroy avec gemma-4-12b-qat, comparé aux 95 mots de `corrections.csv` ayant un arabe saisi ou une validation)

Les noms de `mesure_revue.csv` correspondent bien aux mots de ta feuille (Ghiyâth, Hakima, Nassifa…) : l'alignement des identifiants est correct.

Lecture comparée sous sa forme EXPORTÉE (damma / kasra finales et tanwin retirés par l'export, marques dans l'ordre canonique, lam-alif-fatha normalisé) :

| Catégorie | Mots |
|---|---|
| exacts (6 validés tels quels + 55 identiques) | 61 (64,2 %) |
| ta saisie est partielle : toutes tes marques sont dans la lecture, qui en a plus | 18 |
| mêmes lettres, voyelles en désaccord | 3 |
| même squelette, hamza ou ى/ي différent | 2 |
| lettres différentes | 11 |

Lecture : 64 % exacts (borne basse), 83 % sans contradiction avec ta saisie (borne haute), 17 % de vraies erreurs (16 mots), squelette consonantique juste pour 88 %. Ces mots avaient été SIGNALÉS avant ta revue : ce n'est pas le taux d'erreur global (benchmark : CER 2,2 %).

- **Ta saisie est partielle sur 18 mots** (ex. « نَاصفة », « مُنْصف », « جَبْرة » sans la voyelle de la lettre précédente) : la lecture de gemma y est probablement la meilleure. Pour que la revue serve de vérité, les mots corrigés devraient être entièrement voyellés.
- **Les 11 erreurs de lettres** : 5 sont des points perdus (ع/غ ×2, د/ذ ×2, س/ث), 2 des alifs en trop ou manquants (وَالْهَى, ولى), 1 ة/ى (رَجْوَة/رَجْوَى), 1 ya manquant (جِهَان/جِيهان), 1 lettre inventée (زُهْدَا), 1 cas où ta saisie est peut-être fautive (كُحَيْلَاة). Les points perdus sont le cas où un 2e lecteur (olmocr) a le plus de chances de signaler le désaccord : **argument concret pour la double lecture**.
- La désinence casuelle (damma finale) n'est pas un problème : l'export la retire déjà. La fatha finale est conservée volontairement (« طَهَ ») : « أَفْلَحَ » et « فَلَاحَ » restent donc des écarts à ta convention.

## Changements
- `mujam/mesurer_revue.py` : classes `identique`, `saisie_incomplete`, `voyelles_differentes`, `orthographe`, `lettres` ; deux bornes (exacts / sans contradiction) ; forme exportée comparée.
- Profil Usmani : `arabe_sans_voyelles` informatif (le livre n'imprime pas les voyelles : 13 lignes sur 13 étaient signalées).
- Usmani essai p. 28-29 : 4 + 9 entrées, 13 lignes, 1 `arabe_incoherent_translit` : la lecture fonctionne avec le profil 28 à 249. **À vérifier** : la p. 28 a-t-elle bien plus de 4 entrées ?
- Le serveur : `lms server start` prenait le port 8080 sur ta machine ; les outils attendent 1234.
