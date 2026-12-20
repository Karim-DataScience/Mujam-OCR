"""Contrôles de cohérence du dépôt, sans LM Studio ni PDF (utilisés par la CI et `.\\run.ps1 valider`).

  python ci/valider_projet.py                 # contrôles courants
  python ci/valider_projet.py --release v5.9.3  # en plus : la version du code == l'étiquette, et la note docs/versions existe

Contrôles :
  1. CONTRAT DE DONNÉES : les colonnes communes de mujam/schema_sortie.py (noyau / enrichi / contrôle) et VERSION_SCHEMA doivent être identiques à
     ci/schema_attendu.json. Changer une colonne est possible, mais volontairement : on met à jour le fichier attendu ET VERSION_SCHEMA dans le même commit.
  2. PROFILS : chaque profils/*.json est un JSON valide, son champ « nom » = son nom de fichier, ses motifs_fichier sont des regex valides.
  3. VERSION : « X.Y.Z » dans mujam/extraire_prenoms_llm.py ; avec --release, elle doit égaler l'étiquette et la note docs/versions/… doit exister.
  4. INDEX : donnees/index_geoffroy.json (s'il existe) est un JSON lisible et non vide.
Code de sortie : 0 = tout va bien, 1 = au moins une erreur.
"""
import argparse
import json
import os
import re
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _json(chemin: str):
    with open(chemin, encoding="utf-8") as f:
        return json.load(f)


def controler_contrat(racine: str = RACINE) -> list[str]:
    sys.path.insert(0, racine)
    try:
        from mujam import schema_sortie as S
    finally:
        sys.path.pop(0)
    attendu = _json(os.path.join(racine, "ci", "schema_attendu.json"))
    reel = {"version_schema": S.VERSION_SCHEMA, "noyau": S.NOYAU, "enrichi": S.ENRICHI, "controle": S.CONTROLE}
    erreurs = []
    for cle in ("version_schema", "noyau", "enrichi", "controle"):
        if reel[cle] != attendu.get(cle):
            erreurs.append(f"contrat de données : « {cle} » a changé (code : {reel[cle]} ; attendu : {attendu.get(cle)}). "
                           "Si c'est voulu : mets à jour ci/schema_attendu.json et VERSION_SCHEMA dans le même commit.")
    return erreurs


def controler_profils(racine: str = RACINE) -> list[str]:
    erreurs = []
    dossier = os.path.join(racine, "profils")
    fichiers = sorted(f for f in os.listdir(dossier) if f.endswith(".json"))
    if not fichiers:
        return ["profils/ : aucun profil"]
    for f in fichiers:
        try:
            p = _json(os.path.join(dossier, f))
        except (OSError, ValueError) as e:
            erreurs.append(f"profils/{f} : JSON illisible ({e})")
            continue
        if p.get("nom") != f[:-5]:
            erreurs.append(f"profils/{f} : « nom » vaut {p.get('nom')!r}, attendu {f[:-5]!r}")
        d = p.get("drapeaux_informatifs", [])
        if not isinstance(d, list) or not all(isinstance(x, str) and x for x in d):
            erreurs.append(f"profils/{f} : « drapeaux_informatifs » doit être une liste de chaînes non vides")
        for m in p.get("motifs_fichier") or []:
            try:
                re.compile(m)
            except re.error as e:
                erreurs.append(f"profils/{f} : motif_fichier invalide {m!r} ({e})")
    return erreurs


def version_du_code(racine: str = RACINE) -> str:
    with open(os.path.join(racine, "mujam", "extraire_prenoms_llm.py"), encoding="utf-8") as f:
        m = re.search(r'^VERSION\s*=\s*"([^"]+)"', f.read(), re.M)
    return m.group(1) if m else ""


def controler_version(racine: str = RACINE, etiquette: str = "") -> list[str]:
    v = version_du_code(racine)
    if not re.fullmatch(r"\d+\.\d+\.\d+", v):
        return [f"VERSION du code illisible ou mal formée : {v!r} (attendu X.Y.Z)"]
    if not etiquette:
        return []
    erreurs = []
    if etiquette.lstrip("v") != v:
        erreurs.append(f"l'étiquette {etiquette} ne correspond pas à VERSION = {v} dans mujam/extraire_prenoms_llm.py")
    note = os.path.join(racine, "docs", "versions", f"extraction_prenoms_llm_v{v.replace('.', '_')}.md")
    if not os.path.isfile(note):
        erreurs.append(f"note de version absente : {os.path.relpath(note, racine)} (voir GUIDE_GIT_PERSO : une note datée par version)")
    return erreurs


def controler_index(racine: str = RACINE) -> list[str]:
    chemin = os.path.join(racine, "donnees", "index_geoffroy.json")
    if not os.path.isfile(chemin):
        return []
    try:
        d = _json(chemin)
    except (OSError, ValueError) as e:
        return [f"donnees/index_geoffroy.json illisible ({e})"]
    return [] if d else ["donnees/index_geoffroy.json est vide"]


def valider(racine: str = RACINE, etiquette: str = "") -> list[str]:
    return controler_contrat(racine) + controler_profils(racine) + controler_version(racine, etiquette) + controler_index(racine)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--release", default="", help="étiquette Git (ex. v5.9.3) : contrôle aussi version du code et note de version")
    ap.add_argument("--version-code", action="store_true", help="affiche seulement la VERSION du code (pour les scripts)")
    a = ap.parse_args(argv)
    if a.version_code:
        print(version_du_code())
        return 0
    erreurs = valider(RACINE, a.release)
    for e in erreurs:
        print("✘", e)
    print(f"{'✘' if erreurs else '✔'} validation du projet : {len(erreurs)} erreur(s) (version du code {version_du_code()})")
    return 1 if erreurs else 0


if __name__ == "__main__":
    sys.exit(main())
