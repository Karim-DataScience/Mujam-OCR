"""Suivi des comparaisons de modèles (MLOps) : historique CSV + porte de qualité.

  python mlops/suivi_modeles.py comparaison/comparaison_modeles.json
  python mlops/suivi_modeles.py comparaison/comparaison_modeles.json --sans-historique --baseline mlops/baseline.json

1. HISTORIQUE : chaque métrique de chaque modèle est ajoutée à mlops/historique_modeles.csv (format long : date;version;modele;tache;metrique;valeur),
   pour suivre l'évolution d'un modèle ou du code dans le temps (le rapport .md, lui, est écrasé à chaque comparaison).
2. PORTE DE QUALITÉ : un modèle présent dans mlops/baseline.json ne doit pas régresser : ratio (ex. « 22/22 ») en baisse de plus que la tolérance,
   ou durée par page en hausse de plus que la tolérance -> échec (code 1). Un modèle dont le chargement échoue est signalé mais ne fait pas échouer la porte
   (c'est une contrainte matérielle, pas une régression de qualité) sauf s'il figure dans la baseline.
Modèles absents de la baseline : mesurés et historisés, jamais jugés.
"""
import argparse
import csv
import json
import os
import re
import sys
import time

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENTETE = ["date", "version", "modele", "tache", "metrique", "valeur"]
METRIQUES_AUTOTEST = ("vedettes", "parasites", "genre", "arabe_lu", "arabe_exact", "arabe_sim_moy", "arabe_voyelles")


def en_nombre(v):
    """« 22/22 » -> 1.0 ; « 0.93 » -> 0.93 ; 7 -> 7.0 ; sinon None."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if "/" in s:
        a, _, b = s.partition("/")
        try:
            return float(a) / float(b) if float(b) else None
        except ValueError:
            return None
    try:
        return float(s)
    except ValueError:
        return None


def extraire(rapport: dict) -> list[dict]:
    """Aplatit comparaison_modeles.json en lignes (modele, tache, metrique, valeur brute)."""
    lignes = []
    for nom, m in (rapport.get("modeles") or {}).items():
        ch = m.get("chargement") or {}
        lignes.append({"modele": nom, "tache": "chargement", "metrique": "ok", "valeur": int(bool(ch.get("ok")))})
        if ch.get("duree_s") is not None:
            lignes.append({"modele": nom, "tache": "chargement", "metrique": "duree_s", "valeur": ch["duree_s"]})
        for tache, t in m.items():
            if tache.startswith("autotest_") and isinstance(t, dict):
                for k in METRIQUES_AUTOTEST:
                    if k in (t.get("score") or {}):
                        lignes.append({"modele": nom, "tache": tache, "metrique": k, "valeur": t["score"][k]})
                for k in ("duree_moy_s", "tok_s_moy"):
                    if t.get(k) is not None:
                        lignes.append({"modele": nom, "tache": tache, "metrique": k, "valeur": t[k]})
            elif tache == "relecture" and isinstance(t, dict):
                for k in ("cibles", "corrigees", "restantes", "jetons_reflexion", "duree_s"):
                    if k in (t.get("stats") or {}):
                        lignes.append({"modele": nom, "tache": "relecture", "metrique": k, "valeur": t["stats"][k]})
                for k, bloc in (("incoherents_avant_pct", "avant"), ("incoherents_apres_pct", "apres")):
                    if (t.get(bloc) or {}).get("pct") is not None:
                        lignes.append({"modele": nom, "tache": "relecture", "metrique": k, "valeur": t[bloc]["pct"]})
    return lignes


def version_du_projet(racine: str = RACINE) -> str:
    """VERSION du code (extraire_prenoms_llm.py) : c'est elle qui relie une mesure au code qui l'a produite (le champ « version » du rapport est celle de comparer_modeles)."""
    try:
        with open(os.path.join(racine, "mujam", "extraire_prenoms_llm.py"), encoding="utf-8") as f:
            m = re.search(r'^VERSION\s*=\s*"([^"]+)"', f.read(), re.M)
        return m.group(1) if m else ""
    except OSError:
        return ""


def ajouter_historique(chemin: str, rapport: dict, lignes: list[dict], version: str | None = None) -> int:
    neuf = not os.path.isfile(chemin) or os.path.getsize(chemin) == 0
    os.makedirs(os.path.dirname(os.path.abspath(chemin)), exist_ok=True)
    date = rapport.get("date") or time.strftime("%Y-%m-%d %H:%M")
    with open(chemin, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        if neuf:
            w.writerow(ENTETE)
        for ln in lignes:
            w.writerow([date, version if version is not None else rapport.get("version", ""), ln["modele"], ln["tache"], ln["metrique"], ln["valeur"]])
    return len(lignes)


def verifier(lignes: list[dict], baseline: dict) -> tuple[list[str], list[str]]:
    """(échecs, notes). Ne juge que les modèles présents dans la baseline."""
    tol = baseline.get("tolerances") or {}
    baisse = float(tol.get("ratio_baisse_max", 0.05))
    hausse = float(tol.get("duree_hausse_max_pct", 50)) / 100.0
    par = {(ln["modele"], ln["tache"], ln["metrique"]): ln["valeur"] for ln in lignes}
    echecs, notes = [], []
    modeles_mesures = {ln["modele"] for ln in lignes}
    for nom, taches in (baseline.get("modeles") or {}).items():
        if nom not in modeles_mesures:
            notes.append(f"{nom} : dans la baseline mais absent du rapport (non comparé)")
            continue
        if par.get((nom, "chargement", "ok")) == 0:
            echecs.append(f"{nom} : le chargement a échoué (modèle de la baseline)")
            continue
        for tache, mesures in taches.items():
            for metrique, ref in mesures.items():
                cle = (nom, tache, metrique)
                if cle not in par:
                    echecs.append(f"{nom} / {tache} / {metrique} : métrique absente du rapport (référence {ref})")
                    continue
                v, r = en_nombre(par[cle]), en_nombre(ref)
                if v is None or r is None:
                    echecs.append(f"{nom} / {tache} / {metrique} : valeur illisible ({par[cle]!r} vs {ref!r})")
                elif metrique in ("duree_moy_s",):
                    if v > r * (1 + hausse):
                        echecs.append(f"{nom} / {tache} / {metrique} : {v:g} s > {r:g} s + {hausse:.0%}")
                elif v < r - baisse:
                    echecs.append(f"{nom} / {tache} / {metrique} : {par[cle]} < référence {ref} (tolérance {baisse})")
    return echecs, notes


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("rapport", help="comparaison_modeles.json produit par comparer_modeles.py")
    ap.add_argument("--historique", default=os.path.join(RACINE, "mlops", "historique_modeles.csv"))
    ap.add_argument("--baseline", default=os.path.join(RACINE, "mlops", "baseline.json"))
    ap.add_argument("--version", default="", help="version du code qui a produit le rapport (défaut : VERSION du projet ; à préciser si le rapport est plus ancien)")
    ap.add_argument("--sans-historique", action="store_true", help="ne pas écrire dans l'historique (contrôle seul)")
    a = ap.parse_args(argv)
    with open(a.rapport, encoding="utf-8") as f:
        rapport = json.load(f)
    lignes = extraire(rapport)
    if not lignes:
        print("✘ rapport sans aucun modèle : rien à suivre")
        return 1
    if not a.sans_historique:
        print(f"historique : {ajouter_historique(a.historique, rapport, lignes, a.version or version_du_projet())} ligne(s) ajoutée(s) à {a.historique}")
    baseline = {}
    if os.path.isfile(a.baseline):
        with open(a.baseline, encoding="utf-8") as f:
            baseline = json.load(f)
    echecs, notes = verifier(lignes, baseline)
    for n in notes:
        print("·", n)
    for e in echecs:
        print("✘", e)
    print(f"{'✘ PORTE DE QUALITÉ : ' + str(len(echecs)) + ' régression(s)' if echecs else '✔ porte de qualité : aucune régression'} ; {len(lignes)} mesure(s)")
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
