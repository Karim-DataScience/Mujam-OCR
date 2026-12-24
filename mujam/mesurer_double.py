"""Croise la double lecture (cache) avec la revue humaine (mesure_revue.csv). Ne modifie rien, n'appelle aucun modèle.

    python -m mujam.mesurer_double sortie_rejeu_geoffroy

« signalé » = les deux lecteurs diffèrent sur les lettres (clé_arabe), comme dans la double lecture elle-même.
Les erreurs de voyelles seules (mêmes lettres) sont indétectables par construction : elles sont comptées à part.
"""
import csv
import glob
import json
import os
import re
import sys

from mujam import schema_sortie as SS


def lire_blocs(sortie: str) -> dict:
    blocs = {}
    for chemin in glob.glob(os.path.join(sortie, "cache", "p*.json")):
        m = re.fullmatch(r"p(\d+)\.json", os.path.basename(chemin))
        if not m:
            continue
        with open(chemin, encoding="utf-8") as f:
            page = json.load(f)
        for i, entree in enumerate(page.get("entrees") or [], 1):
            for j, bloc in enumerate(entree.get("prenoms") or [], 1):
                blocs[f"p{int(m.group(1)):03d}-e{i}-b{j}"] = bloc
    return blocs


def croiser(lignes: list, blocs: dict) -> dict:
    r = {"erreurs_signalees": [], "erreurs_manquees": [], "indetectables": 0, "fausses_alertes": [],
         "accords_justes": 0, "non_lus": 0, "absents": 0}
    for ligne in lignes:
        bloc = blocs.get(ligne["id"])
        if bloc is None or SS.cle_arabe(bloc.get("arabe", "")) != SS.cle_arabe(ligne["avant"]):
            r["absents"] += 1          # cache différent de celui de la revue
            continue
        lu = (bloc.get("lecture_2") or {}).get("arabe")
        if not lu:
            r["non_lus"] += 1
            continue
        signale = SS.cle_arabe(lu) != SS.cle_arabe(bloc["arabe"])
        if ligne["verdict"] == "lettres":
            r["erreurs_signalees" if signale else "erreurs_manquees"].append(ligne["id"])
        elif signale:
            r["fausses_alertes"].append(ligne["id"])
        elif ligne["verdict"] == "voyelles_seules":
            r["indetectables"] += 1    # mêmes lettres : voyelles différentes ou saisie partielle
        else:
            r["accords_justes"] += 1
    return r


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage : python -m mujam.mesurer_double DOSSIER_DE_SORTIE")
        return 2
    with open(os.path.join(args[0], "mesure_revue.csv"), encoding="utf-8-sig", newline="") as f:
        lignes = list(csv.DictReader(f, delimiter=";"))
    r = croiser(lignes, lire_blocs(args[0]))
    s, m = len(r["erreurs_signalees"]), len(r["erreurs_manquees"])
    print(f"Mots de la revue : {len(lignes)} (non lus par le 2e modèle : {r['non_lus']}, absents du cache : {r['absents']})")
    print(f"Erreurs de lettres signalées : {s} sur {s + m}")
    print(f"  manquées : {', '.join(r['erreurs_manquees']) or 'aucune'}")
    print(f"Fausses alertes (lettres justes mais désaccord) : {len(r['fausses_alertes'])}")
    print(f"Mêmes lettres, voyelles différentes de la saisie (indétectable) : {r['indetectables']}")
    print(f"Accords sur des mots justes : {r['accords_justes']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
