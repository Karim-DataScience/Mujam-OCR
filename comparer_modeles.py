#!/usr/bin/env python3
"""Compare AUTOMATIQUEMENT plusieurs modèles de LM Studio sur ce projet : charge chaque modèle avec le bon contexte (CLI `lms`),
lance les tâches, le décharge, puis écrit un rapport comparatif (comparaison_modeles.md / .json).

Tâches (--taches, séparées par des virgules) :
  autotest   les 4 pages à vérité terrain (55, 56, 100, 150) en lecture hybride (et/ou --methodes vlm) : score + durée
  relecture  relecture ciblée AVEC réflexion des mots arabes incohérents d'un cache existant (--cache) : corrigés / restants
  chaine     (option --chainer) les modèles relisent le MÊME cache l'un après l'autre : ce que la combinaison corrige

Exemples (PowerShell) :
  python comparer_modeles.py lelivredesprenom0000geof.pdf --modeles "prism-ml/bonsai-27b,google/gemma-4-12b-qat"
  python comparer_modeles.py livre.pdf --modeles "prism-ml/bonsai-27b@16384,google/gemma-4-12b-qat@16384,ornith-1.0-9b@8192" --cache sortie_llm --chainer
  python comparer_modeles.py livre.pdf --modeles "grosmodele@8192#0.6" --simuler          # n'exécute rien, affiche les commandes

Syntaxe d'un modèle :  nom[@contexte][#gpu]   (contexte en jetons, défaut --ctx ; gpu = max | off | fraction 0-1, défaut max)
ATTENTION : chaque modèle est chargé après `lms unload --all` : les modèles déjà chargés dans LM Studio sont déchargés.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request

ICI = os.path.dirname(os.path.abspath(__file__))
MOTEUR = os.path.join(ICI, "extraire_prenoms_llm.py")
VERSION = "1.0.0"


# ----------------------------------------------------------------------------- spécification d'un modèle
def nom_fichier(nom: str) -> str:
    return re.sub(r"[^\w.-]+", "_", nom)


def lire_modele(spec: str, ctx_defaut: int, parallel: int = 1) -> dict:
    m = re.match(r"^\s*(?P<nom>[^@#\s]+)(?:@(?P<ctx>\d+))?(?:#(?P<gpu>max|off|[01](?:\.\d+)?))?\s*$", spec)
    if not m:
        raise ValueError(f"modèle illisible : « {spec} » (attendu : nom[@contexte][#gpu])")
    return {"nom": m["nom"], "ctx": int(m["ctx"] or ctx_defaut), "gpu": m["gpu"] or "max", "parallel": parallel}


def commande_chargement(lms: str, mdl: dict, cle: str) -> list[str]:
    return [lms, "load", cle, "--context-length", str(mdl["ctx"]), "--parallel", str(mdl["parallel"]),
            "--gpu", mdl["gpu"], "--identifier", mdl["nom"], "-y"]


# ----------------------------------------------------------------------------- exécution (remplaçable dans les tests)
class Executeur:
    def __init__(self, simuler: bool = False):
        self.simuler = simuler
        self.historique: list[list[str]] = []

    def lancer(self, cmd: list[str], sortie_fichier: str | None = None, timeout: int | None = None) -> tuple[int, str]:
        self.historique.append(cmd)
        print("  $ " + " ".join(f'"{c}"' if " " in c else c for c in cmd), flush=True)
        if self.simuler:
            return 0, ""
        try:
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        except FileNotFoundError as e:
            return 127, str(e)
        debut = time.time()
        pas = 15 if timeout and timeout > 20 else timeout          # une longue attente (chargement d'un gros modèle) affiche sa progression
        while True:
            try:
                out, err = p.communicate(timeout=pas)
                break
            except subprocess.TimeoutExpired:
                ecoule = time.time() - debut
                if timeout is not None and ecoule >= timeout:
                    p.kill()
                    p.communicate()
                    return 124, "délai dépassé"
                print(f"    … {int(ecoule)} s écoulées (délai {timeout} s)", flush=True)
        sortie = (out or "") + (err or "")
        if sortie_fichier:
            os.makedirs(os.path.dirname(sortie_fichier) or ".", exist_ok=True)
            with open(sortie_fichier, "w", encoding="utf-8") as f:
                f.write(sortie)
        return p.returncode, sortie

    def lire_charge(self, url: str, cle: str) -> dict | None:
        """Contexte / parallélisme réellement chargés pour `cle` (API de LM Studio), None si inconnu ou injoignable."""
        return lire_charge(url, cle)

    def attendre(self, s: float) -> None:
        if not self.simuler:
            time.sleep(s)


def trouver_lms() -> str:
    chemin = shutil.which("lms")
    if chemin:
        return chemin
    for c in (os.path.join(os.path.expanduser("~"), ".lmstudio", "bin", "lms.exe"),
              os.path.join(os.path.expanduser("~"), ".lmstudio", "bin", "lms"),
              os.path.join(os.path.expanduser("~"), ".cache", "lm-studio", "bin", "lms")):
        if os.path.isfile(c):
            return c
    return ""


def serveur_pret(url: str) -> bool:
    base = url.rstrip("/")
    base = base[:-3] if base.endswith("/v1") else base
    try:
        with urllib.request.urlopen(base + "/v1/models", timeout=3) as r:
            return r.status == 200
    except OSError:
        return False


def lire_charge(url: str, cle: str) -> dict | None:
    base = url.rstrip("/")
    base = base[:-3] if base.endswith("/v1") else base
    try:
        with urllib.request.urlopen(base + "/api/v1/models", timeout=5) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
    except (OSError, ValueError):
        return None
    fin = cle.lower().split("/")[-1]
    for m in data.get("models") or []:
        if fin not in str(m.get("key", "")).lower():
            continue
        for inst in m.get("loaded_instances") or []:
            c = inst.get("config") or {}
            return {"ctx": int(c.get("context_length") or 0), "parallel": int(c.get("parallel") or 0)}
    return None


def modeles_locaux(ex: Executeur, lms: str) -> list[dict]:
    """Modèles téléchargés (lms ls --json) : [{'cle', 'type', 'taille'}] ; liste vide si `lms ls` est indisponible."""
    code, out = ex.lancer([lms, "ls", "--json"])
    if code != 0 or ex.simuler:
        return []
    try:
        data = json.loads(out[out.index("["):out.rindex("]") + 1])
    except ValueError:
        return []
    res = []
    for d in data:
        if isinstance(d, dict) and d.get("type", "llm") in ("llm", "vlm"):
            res.append({"cle": str(d.get("modelKey") or d.get("path") or ""), "type": d.get("type", "llm"),
                        "taille": int(d.get("sizeBytes") or d.get("size_bytes") or 0)})
    return res


def resoudre_modele(nom: str, locaux: list[dict]) -> tuple[str, bool, int]:
    """(clé à charger, trouvé parmi les modèles téléchargés, taille en octets). Sans liste locale, on ne peut rien affirmer : trouvé = True."""
    if not locaux:
        return nom, True, 0
    exact = [d for d in locaux if d["cle"].lower() == nom.lower()]
    flou = [d for d in locaux if nom.lower().split("/")[-1] in d["cle"].lower()]
    ch = (exact or flou or [None])[0]
    return (ch["cle"], True, ch["taille"]) if ch else (nom, False, 0)


def cle_modele(ex: Executeur, lms: str, nom: str) -> str:
    """Identifiant exact pour `lms load` : le nom donné, ou la clé du modèle téléchargé qui le contient (lms ls --json)."""
    code, out = ex.lancer([lms, "ls", "--json"])
    if code != 0 or ex.simuler:
        return nom
    try:
        data = json.loads(out[out.index("["):out.rindex("]") + 1])
    except ValueError:
        return nom
    cles = [str(d.get("modelKey") or d.get("path") or "") for d in data if isinstance(d, dict) and d.get("type", "llm") in ("llm", "vlm")]
    exact = [c for c in cles if c.lower() == nom.lower()]
    flou = [c for c in cles if nom.lower().split("/")[-1] in c.lower()]
    return (exact or flou or [nom])[0]


def charger(ex: Executeur, lms: str, mdl: dict, url: str, delai: int = 900, vram_go: float = 12.0) -> dict:
    """Décharge tout, charge `mdl` avec son contexte, attend qu'il soit servi.
    -> {'ok', 'duree_s', 'cle', 'message', 'avertissements'}. Le nom est vérifié AVANT de décharger quoi que ce soit ; le délai de `lms load`
    est réglable (un gros modèle sur disque lent dépasse facilement 4 minutes) ; à l'expiration on regarde si LM Studio a fini de charger malgré tout."""
    t = time.time()
    av: list[str] = []
    locaux = modeles_locaux(ex, lms)
    cle, trouve, taille = resoudre_modele(mdl["nom"], locaux)
    if not trouve:
        proches = [d["cle"] for d in locaux][:12]
        return {"ok": False, "duree_s": round(time.time() - t, 1), "cle": cle, "avertissements": av,
                "message": f"modèle « {mdl['nom']} » introuvable parmi les modèles téléchargés (rien n'a été chargé ni téléchargé). "
                           f"Clés disponibles : {', '.join(proches)}"}
    if taille and taille > 0.9 * vram_go * 1e9 and str(mdl["gpu"]) in ("max", "1", "1.0"):
        av.append(f"{cle} pèse {taille / 1e9:.1f} Go pour {vram_go:g} Go de VRAM : chargement lent et déchargement partiel sur le processeur probables "
                  f"(réduis le contexte avec nom@8192, ou choisis une quantification plus légère)")
    ex.lancer([lms, "unload", "--all"])
    code, out = ex.lancer(commande_chargement(lms, mdl, cle), timeout=delai)
    if code == 124:
        # `lms load` a été interrompu par le délai, mais LM Studio peut avoir terminé (ou terminer) le chargement de son côté
        info = None
        for _ in range(24):                                         # 24 x 5 s = 2 minutes de vérification
            if ex.simuler:
                break
            info = ex.lire_charge(url, cle)
            if info:
                break
            ex.attendre(5)
        if info:
            av.append(f"`lms load` a dépassé {delai} s mais le modèle est chargé : augmente --delai-chargement pour éviter l'alerte")
            code = 0
        else:
            return {"ok": False, "duree_s": round(time.time() - t, 1), "cle": cle, "avertissements": av,
                    "message": f"chargement non terminé après {delai} s (+120 s de vérification). Augmente --delai-chargement (ex. 1800), "
                               f"vérifie la taille du modèle ({taille / 1e9:.1f} Go) et la vitesse du disque."}
    if code != 0:
        return {"ok": False, "duree_s": round(time.time() - t, 1), "cle": cle, "avertissements": av,
                "message": f"`lms load` a échoué (code {code}) : {out.strip()[-300:]}"}
    for _ in range(30):                                             # 30 x 2 s = 1 minute pour que `lms ps` voie le modèle
        if ex.simuler:
            break
        code, out = ex.lancer([lms, "ps"])
        if mdl["nom"].lower().split("/")[-1] in out.lower() or cle.lower().split("/")[-1] in out.lower():
            break
        ex.attendre(2)
    if not ex.simuler:
        info = ex.lire_charge(url, cle)
        if info and info["ctx"] and info["ctx"] < mdl["ctx"]:
            av.append(f"contexte chargé {info['ctx']} < {mdl['ctx']} demandé : le modèle a été chargé avec un contexte réduit")
        if info and info["parallel"] and info["parallel"] != mdl["parallel"]:
            av.append(f"requêtes simultanées chargées : {info['parallel']} (demandé : {mdl['parallel']})")
    for m in av:
        print("  ATTENTION : " + m, flush=True)
    return {"ok": True, "duree_s": round(time.time() - t, 1), "cle": cle, "message": "", "avertissements": av}


def lister(ex: Executeur, lms: str, vram_go: float) -> int:
    """--lister : modèles téléchargés (clé exacte à donner à --modeles), taille, et s'ils tiennent dans la VRAM."""
    locaux = modeles_locaux(ex, lms)
    if not locaux:
        print("Aucun modèle listé : `lms ls --json` indisponible ou vide (LM Studio installé ? `lms` dans le PATH ?).")
        return 1
    print(f"{'clé à donner à --modeles':56} {'type':5} {'taille':>8}  tient dans {vram_go:g} Go ?")
    for d in sorted(locaux, key=lambda x: x["cle"].lower()):
        go = d["taille"] / 1e9
        print(f"{d['cle']:56} {d['type']:5} {go:7.1f}G  {'oui' if d['taille'] and d['taille'] <= 0.9 * vram_go * 1e9 else ('NON (déchargement partiel)' if d['taille'] else '?')}")
    return 0


# ----------------------------------------------------------------------------- tâches
def _lire_json(chemin: str) -> dict:
    try:
        with open(chemin, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def taux_incoherent(dossier_sortie: str) -> dict:
    """Part des lectures arabes incohérentes avec la translittération, calculée sur le cache d'un dossier de sortie."""
    sys.path.insert(0, ICI)
    import verif_arabe as VA
    from extraire_prenoms_llm import parse_description
    n = ko = 0
    cache = os.path.join(dossier_sortie, "cache")
    for nom in sorted(os.listdir(cache)) if os.path.isdir(cache) else []:
        d = _lire_json(os.path.join(cache, nom))
        for e in d.get("entrees", []):
            tr, _ = parse_description(e.get("description", ""))
            for b in e.get("prenoms", []):
                if tr and b.get("arabe"):
                    c, _i = VA.coherence(tr, b["arabe"])
                    if c >= 0:
                        n += 1
                        ko += c >= VA.SEUIL
    return {"evaluees": n, "incoherentes": ko, "pct": round(100 * ko / n, 1) if n else None}


def commande_moteur(a, mdl_nom: str, sortie: str, *options: str) -> list[str]:
    cmd = [sys.executable, MOTEUR, a.pdf, "--cli", "--url", a.url, "--modele", mdl_nom, "--sortie", sortie, *options]
    return cmd


PROFIL_AUTOTEST = "geoffroy_livre_des_prenoms_arabes"      # la vérité terrain de l'autotest (pages 55, 56, 100, 150) est celle du Livre des prénoms arabes


def controler_pdf_autotest(pdf: str) -> str:
    """Message d'erreur si le PDF ne peut pas servir à l'autotest (introuvable, ou autre livre que Geoffroy) ; chaîne vide si tout va bien.
    Vérifié AVANT de charger le moindre modèle : un chargement coûte de 15 s à plusieurs minutes."""
    if not pdf or not os.path.isfile(pdf):
        return (f"PDF introuvable : « {pdf or '(non précisé)'} ». L'autotest lit 4 pages du Livre des prénoms arabes (Geoffroy) : donne le chemin COMPLET de ce PDF "
                "en premier argument de la commande, entre guillemets s'il contient des espaces.")
    import profils as PR
    motifs = PR.charger(PROFIL_AUTOTEST).get("motifs_fichier", [])
    nom = os.path.basename(pdf)
    if motifs and not any(re.search(m, nom, re.I) for m in motifs):
        return (f"« {nom} » n'est pas le Livre des prénoms arabes (le nom attendu contient : {', '.join(motifs)}). L'autotest compare à la vérité terrain de ce livre ; "
                "sur un autre PDF il n'a aucun sens. Pour comparer des modèles sur un autre livre, utilise la tâche relecture (--taches relecture avec --cache).")
    return ""


def _erreur_du_moteur(chemin_txt: str) -> str:
    """Première ligne « ERREUR … » (sinon dernière ligne non vide) de la sortie du moteur : ce que l'utilisateur doit lire quand une tâche échoue."""
    try:
        with open(chemin_txt, encoding="utf-8", errors="replace") as f:
            lignes = [x.strip() for x in f if x.strip()]
    except OSError:
        return ""
    for x in lignes:
        if "ERREUR" in x or "✘" in x:
            return re.sub(r"^\[\s*[\d.]+s\]\s*", "", x)[:300]
    return re.sub(r"^\[\s*[\d.]+s\]\s*", "", lignes[-1])[:300] if lignes else ""


def tache_autotest(ex: Executeur, a, mdl: dict, dossier: str, methode: str) -> dict:
    sortie = os.path.join(dossier, f"autotest_{methode}")
    fichier = os.path.join(dossier, f"autotest_{methode}.txt")
    t = time.time()
    code, _ = ex.lancer(commande_moteur(a, mdl["nom"], sortie, "--autotest", "--profil", PROFIL_AUTOTEST, "--methode", methode, "--essais", str(a.essais)),
                        sortie_fichier=fichier)
    res = _lire_json(os.path.join(sortie, "autotest", "score.json")) if not ex.simuler else {}
    out = {"code": code, "duree_totale_s": round(time.time() - t, 1), **res}
    if code and not ex.simuler:
        out["erreur"] = _erreur_du_moteur(fichier)
    return out


def tache_relecture(ex: Executeur, a, mdl: dict, cache_source: str, dossier_sortie: str) -> dict:
    if not ex.simuler:
        shutil.copytree(cache_source, dossier_sortie, dirs_exist_ok=True, ignore=shutil.ignore_patterns("logs", "images", "*.tmp"))
    avant = taux_incoherent(dossier_sortie) if not ex.simuler else {}
    opts = ["--relire-arabe", "--essais", str(a.essais), "--budget-reflexion", str(a.budget_reflexion), "--reflexion", a.reflexion]
    if a.pages:
        opts += ["--pages", a.pages]
    t = time.time()
    code, _ = ex.lancer(commande_moteur(a, mdl["nom"], dossier_sortie, *opts), sortie_fichier=dossier_sortie.rstrip("/\\") + "_relecture.txt")
    st = _lire_json(os.path.join(dossier_sortie, "relecture_stats.json")) if not ex.simuler else {}
    apres = taux_incoherent(dossier_sortie) if not ex.simuler else {}
    return {"code": code, "duree_totale_s": round(time.time() - t, 1), "stats": st, "avant": avant, "apres": apres}


# ----------------------------------------------------------------------------- orchestration
def comparer(a, ex: Executeur) -> dict:
    taches = {t.strip() for t in a.taches.split(",") if t.strip()}
    if "autotest" in taches and not ex.simuler:                  # avant tout le reste (serveur, chargement) : rien ne sert de charger un modèle pour rien
        erreur_pdf = controler_pdf_autotest(a.pdf)
        if erreur_pdf:
            raise SystemExit("✘ " + erreur_pdf)
    lms = a.lms or trouver_lms() or "lms"
    if not ex.simuler and not (a.lms or trouver_lms()):
        raise SystemExit("La commande `lms` (LM Studio) est introuvable. Dans LM Studio : Settings > Developer > « Install the lms CLI », "
                         "puis relance PowerShell. (Ou utilise --simuler pour voir les commandes.)")
    if not ex.simuler and not serveur_pret(a.url):
        print("Serveur LM Studio arrêté : `lms server start`")
        ex.lancer([lms, "server", "start"])
        for _ in range(15):
            if serveur_pret(a.url):
                break
            ex.attendre(2)
        if not serveur_pret(a.url):
            raise SystemExit(f"Le serveur LM Studio ne répond pas sur {a.url}.")
    modeles = [lire_modele(s, a.ctx) for s in a.modeles.split(",") if s.strip()]
    if "relecture" in taches or a.chainer:
        if not a.cache or not os.path.isdir(os.path.join(a.cache, "cache")):
            raise SystemExit("--cache : dossier de sortie existant (celui qui contient « cache/ »), requis pour la relecture / la chaîne.")
    rapport: dict = {"version": VERSION, "date": time.strftime("%Y-%m-%d %H:%M"), "pdf": a.pdf, "modeles": {}, "chaine": []}
    os.makedirs(a.sortie, exist_ok=True)
    try:
        for mdl in modeles:
            print(f"\n=== {mdl['nom']} (contexte {mdl['ctx']}, GPU {mdl['gpu']}) ===")
            d = os.path.join(a.sortie, nom_fichier(mdl["nom"]))
            os.makedirs(d, exist_ok=True)
            ch = charger(ex, lms, mdl, a.url, a.delai_chargement, a.vram_go)
            r: dict = {"chargement": ch, "spec": mdl}
            if not ch["ok"]:
                print("  ÉCHEC du chargement :", ch["message"])
                rapport["modeles"][mdl["nom"]] = r
                continue
            if "autotest" in taches:
                for meth in [m.strip() for m in a.methodes.split(",") if m.strip()]:
                    r[f"autotest_{meth}"] = tache_autotest(ex, a, mdl, d, meth)
            if "relecture" in taches:
                r["relecture"] = tache_relecture(ex, a, mdl, a.cache, os.path.join(d, "relecture"))
            rapport["modeles"][mdl["nom"]] = r
            if not a.garder_charge:
                ex.lancer([lms, "unload", "--all"])
        if a.chainer:
            print("\n=== CHAÎNE : les modèles relisent le même cache, l'un après l'autre ===")
            dc = os.path.join(a.sortie, "chaine")
            if not ex.simuler:
                shutil.copytree(a.cache, dc, dirs_exist_ok=True, ignore=shutil.ignore_patterns("logs", "images", "*.tmp"))
            rapport["chaine_avant"] = taux_incoherent(dc) if not ex.simuler else {}
            for mdl in modeles:
                ch = charger(ex, lms, mdl, a.url, a.delai_chargement, a.vram_go)
                if not ch["ok"]:
                    rapport["chaine"].append({"modele": mdl["nom"], "chargement": ch})
                    continue
                opts = ["--relire-arabe", "--essais", str(a.essais), "--budget-reflexion", str(a.budget_reflexion), "--reflexion", a.reflexion]
                if a.pages:
                    opts += ["--pages", a.pages]
                code, _ = ex.lancer(commande_moteur(a, mdl["nom"], dc, *opts), sortie_fichier=os.path.join(a.sortie, "chaine_" + nom_fichier(mdl["nom"]) + ".txt"))
                rapport["chaine"].append({"modele": mdl["nom"], "code": code, "stats": _lire_json(os.path.join(dc, "relecture_stats.json")) if not ex.simuler else {},
                                          "apres": taux_incoherent(dc) if not ex.simuler else {}})
    finally:
        if not a.garder_charge and not ex.simuler:
            ex.lancer([lms, "unload", "--all"])
    ecrire_rapport(rapport, a.sortie)
    return rapport


# ----------------------------------------------------------------------------- rapport
def _cellule(v) -> str:
    return "—" if v in (None, "", {}) else str(v)


def rapport_markdown(r: dict) -> str:
    L = [f"# Comparaison de modèles — {r['date']}", "", f"PDF : `{os.path.basename(r['pdf'])}`", ""]
    cles = ["vedettes", "parasites", "genre", "arabe_lu", "arabe_exact", "arabe_sim_moy", "arabe_voyelles"]
    notes = [(nom, m["chargement"]) for nom, m in r["modeles"].items() if m["chargement"].get("message") or m["chargement"].get("avertissements")]
    if notes:
        L += ["## Chargement des modèles : échecs et avertissements", ""]
        for nom, ch in notes:
            L += [f"- **{nom}** : " + " ; ".join(([ch["message"]] if ch.get("message") else []) + list(ch.get("avertissements") or []))]
        L.append("")
    for meth in sorted({k for m in r["modeles"].values() for k in m if k.startswith("autotest_")}):
        L += [f"## Autotest ({meth.split('_', 1)[1]}) — 4 pages lues à l'œil", "",
              "| Modèle | Chargement | " + " | ".join(cles) + " | s/page | tok/s |", "|---|---|" + "---|" * (len(cles) + 2)]
        for nom, m in r["modeles"].items():
            t = m.get(meth)
            if not m["chargement"]["ok"]:
                L.append(f"| {nom} | ÉCHEC | " + " | ".join("—" for _ in cles) + " | — | — |")
                continue
            if t and t.get("code"):
                L.append(f"| {nom} | {m['chargement']['duree_s']} s | **ÉCHEC (code {t['code']})** : {(t.get('erreur') or 'voir le fichier autotest_*.txt').replace('|', '/')} | "
                         + " | ".join("—" for _ in cles[1:]) + " | — | — |")
                continue
            sc = (t or {}).get("score", {})
            L.append(f"| {nom} | {m['chargement']['duree_s']} s | " + " | ".join(_cellule(sc.get(k)) for k in cles)
                     + f" | {_cellule((t or {}).get('duree_moy_s'))} | {_cellule((t or {}).get('tok_s_moy'))} |")
        L.append("")
    if any("relecture" in m for m in r["modeles"].values()):
        L += ["## Relecture ciblée de l'arabe (même cache de départ pour tous)", "",
              "| Modèle | Suspects | Corrigés | Restent | Incohérents avant → après | Jetons de réflexion | Durée |", "|---|---|---|---|---|---|---|"]
        for nom, m in r["modeles"].items():
            t = m.get("relecture")
            if not t:
                continue
            st, av, ap = t.get("stats", {}), t.get("avant", {}), t.get("apres", {})
            L.append(f"| {nom} | {_cellule(st.get('cibles'))} | {_cellule(st.get('corrigees'))} | {_cellule(st.get('restantes'))} | "
                     f"{_cellule(av.get('pct'))} % → {_cellule(ap.get('pct'))} % | {_cellule(st.get('jetons_reflexion'))} | {_cellule(st.get('duree_s'))} s |")
        L.append("")
    if r.get("chaine"):
        L += ["## Chaîne (modèles enchaînés sur le même cache)", "", f"Départ : {_cellule((r.get('chaine_avant') or {}).get('pct'))} % incohérents.", "",
              "| Étape | Modèle | Corrigés | Restent | Incohérents après |", "|---|---|---|---|---|"]
        for i, e in enumerate(r["chaine"], 1):
            st = e.get("stats", {})
            L.append(f"| {i} | {e['modele']} | {_cellule(st.get('corrigees'))} | {_cellule(st.get('restantes'))} | {_cellule((e.get('apres') or {}).get('pct'))} % |")
        L.append("")
    L += ["_Lecture_ : sur 4 pages l'autotest est un indicateur, pas une preuve ; la relecture (mêmes mots pour tous) est le test discriminant. "
          "Le vérificateur ne voit pas toutes les erreurs : « incohérents après » est une borne basse du taux d'erreur réel."]
    return "\n".join(L) + "\n"


def ecrire_rapport(r: dict, dossier: str) -> None:
    with open(os.path.join(dossier, "comparaison_modeles.json"), "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=1)
    with open(os.path.join(dossier, "comparaison_modeles.md"), "w", encoding="utf-8") as f:
        f.write(rapport_markdown(r))
    print(f"\nRapport : {os.path.join(dossier, 'comparaison_modeles.md')}")


def creer_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("pdf", nargs="?", default="", help="chemin du PDF (détecté automatiquement s'il est dans le dossier)")
    ap.add_argument("--modeles", default="prism-ml/bonsai-27b,google/gemma-4-12b-qat", help="liste séparée par des virgules : nom[@contexte][#gpu]")
    ap.add_argument("--ctx", type=int, default=16384, help="contexte par défaut (16384 suffit pour la lecture hybride, la page entière et la relecture avec réflexion)")
    ap.add_argument("--taches", default="autotest,relecture", help="autotest, relecture (virgules)")
    ap.add_argument("--methodes", default="hybride", help="méthodes de l'autotest : hybride, vlm ou hybride,vlm")
    ap.add_argument("--cache", default="", help="dossier de sortie existant (contenant cache/) servant de base à la relecture")
    ap.add_argument("--chainer", action="store_true", help="en plus : les modèles relisent le même cache à la suite (effet de la combinaison)")
    ap.add_argument("--pages", default="", help="restreindre la relecture à ces pages (ex. 55-120)")
    ap.add_argument("--essais", type=int, default=3)
    ap.add_argument("--reflexion", choices=["non", "oui", "auto"], default="non",
                    help="réflexion pendant la relecture : « non » par défaut (mesuré : avec réflexion le budget s'épuise sans réponse)")
    ap.add_argument("--budget-reflexion", type=int, default=3000, dest="budget_reflexion")
    ap.add_argument("--url", default="http://localhost:1234")
    ap.add_argument("--delai-chargement", type=int, default=900, dest="delai_chargement",
                    help="durée max de `lms load` en secondes (défaut 900 ; un modèle de 9 à 13 Go sur un disque lent dépasse 4 minutes)")
    ap.add_argument("--vram-go", type=float, default=12.0, dest="vram_go", help="VRAM du GPU en Go, pour signaler les modèles trop gros (défaut 12)")
    ap.add_argument("--lister", action="store_true", help="liste les modèles téléchargés (clé exacte à donner à --modeles) et leur taille, puis s'arrête")
    ap.add_argument("--sortie", default="comparaison", help="dossier des résultats et du rapport")
    ap.add_argument("--garder-charge", action="store_true", help="ne pas décharger le dernier modèle à la fin")
    ap.add_argument("--lms", default="", help="chemin de la commande lms (défaut : automatique)")
    ap.add_argument("--simuler", action="store_true", help="affiche les commandes sans rien exécuter")
    ap.add_argument("--version", action="version", version=f"comparer_modeles {VERSION}")
    return ap


def main(argv=None, ex: Executeur | None = None) -> int:
    a = creer_parser().parse_args(argv)
    if a.lister:
        return lister(ex or Executeur(a.simuler), a.lms or trouver_lms() or "lms", a.vram_go)
    sys.path.insert(0, ICI)
    from extraire_prenoms_llm import trouver_pdf
    a.pdf = trouver_pdf(a.pdf)
    if not os.path.isfile(a.pdf) and not a.simuler:
        print(f"✘ PDF introuvable : « {a.pdf or '(non précisé)'} ». Donne le chemin du PDF en premier argument de la commande, entre guillemets s'il contient des espaces "
              "(l'autotest : le Livre des prénoms arabes de Geoffroy).", file=sys.stderr)
        return 2
    try:
        r = comparer(a, ex or Executeur(a.simuler))
    except KeyboardInterrupt:
        print("interruption : décharge des modèles…")
        return 130
    return 0 if r else 1


if __name__ == "__main__":
    sys.exit(main())
