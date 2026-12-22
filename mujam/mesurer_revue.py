"""Mesure de la revue humaine (feuille `corrections.csv`) : combien la lecture du modèle était juste, et la feuille elle-même est-elle fiable ?

1. `auditer_feuille` (sans cache) : coquilles probables dans l'arabe tapé (diacritique en tête, mot partiellement voyellé, caractères latins…).
2. `comparer_au_cache` : le cache garde, pour chaque mot corrigé, la lecture d'avant (`corrections_manuelles` : avant / après).
   Une ligne « valide » sans arabe corrigé = lecture juste ; un arabe corrigé identique au cache = lecture juste ; sinon erreur du modèle.
   Les ids se lisent comme dans la revue : pPAGE-eENTREE-bBLOC (numérotés depuis 1).
"""
from __future__ import annotations

import re
import unicodedata

from mujam import revue_manuelle as RM
from mujam import schema_sortie as SS
from mujam import verif_arabe as VA

HARAKAT = "\u064b\u064c\u064d\u064e\u064f\u0650\u0651\u0652\u0670"
VOYELLES_BREVES = "\u064e\u064f\u0650\u0652"            # fatha, damma, kasra, sukun (pas la shadda)
_LETTRE = re.compile(r"[\u0621-\u064a\u0671-\u06d3]")


def _nu(s: str) -> str:
    return re.sub(f"[{HARAKAT}]", "", s)


def distance(a: str, b: str) -> int:
    prec = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prec[j] + 1, cur[j - 1] + 1, prec[j - 1] + (x != y)))
        prec = cur
    return prec[-1]


def cer(lu: str, vrai: str) -> float:
    return distance(lu, vrai) / max(1, len(vrai))


def auditer_mot(arabe: str) -> list[str]:
    """Anomalies de saisie probables dans UN mot arabe tapé à la main."""
    out = []
    a = unicodedata.normalize("NFC", arabe.strip())
    if not a:
        return out
    if re.match(f"^[{HARAKAT}]", a):
        out.append("diacritique_en_tete")
    if re.search(rf"[ \t][{HARAKAT}]", a):
        out.append("diacritique_apres_espace")
    if re.search(rf"[{VOYELLES_BREVES}]{{2,}}", a):
        out.append("voyelles_doublees")
    if re.search(r"[A-Za-z0-9]", a):
        out.append("caractere_latin")
    mots = [m for m in a.split() if _LETTRE.search(m)]
    voyelles = [bool(re.search(f"[{VOYELLES_BREVES}\u064b\u064c\u064d]", m)) for m in mots]
    if mots and not any(voyelles):
        out.append("sans_voyelles")
    elif mots and not all(voyelles):
        out.append("voyelles_partielles")
    return out


def auditer_feuille(lignes: list[dict]) -> dict:
    n = ar = 0
    anomalies: dict[str, list[str]] = {}
    for L in lignes:
        a = (L.get("arabe_corrige") or "").strip()
        if not (L.get("id") or "").strip():
            continue
        n += 1
        if a:
            ar += 1
            for x in auditer_mot(a):
                anomalies.setdefault(x, []).append(L["id"])
    return {"lignes": n, "arabes_saisis": ar, "anomalies": anomalies}


def _journal(entree: dict, bloc: int, champ: str) -> list[dict]:
    return [x for x in entree.get("corrections_manuelles", []) if x.get("bloc") == bloc and x.get("champ") == champ]


def _norm(s: str) -> str:
    """Forme comparée : celle de l'EXPORT (damma / kasra finales et tanwin retirés), marques dans l'ordre canonique, lam-alif-fatha ramené à lam-fatha-alif."""
    s = unicodedata.normalize("NFC", VA.normaliser_arabe_export(s))
    return re.sub("\u0644\u0627\u064e", "\u0644\u064e\u0627", s)


def _marques(s: str) -> list[tuple[str, set[str]]]:
    out: list[tuple[str, set[str]]] = []
    for c in s:
        if re.match(f"[{HARAKAT}]", c) and out:
            out[-1][1].add(c)
        elif not re.match(f"[{HARAKAT}]", c):
            out.append((c, set()))
    return out


def classer(lu: str, humain: str) -> str:
    """identique | saisie_incomplete (toutes les marques de l'humain sont dans la lecture : sa saisie est probablement partielle)
    | voyelles_differentes | orthographe (même squelette, hamza ou ى/ي différents) | lettres."""
    a, h = _norm(lu), _norm(humain)
    if a == h:
        return "identique"
    ma, mh = _marques(a), _marques(h)
    if [x for x, _ in ma] == [x for x, _ in mh]:
        return "saisie_incomplete" if all(m2 <= m1 for (_, m1), (_, m2) in zip(ma, mh, strict=True)) else "voyelles_differentes"
    return "orthographe" if SS.cle_arabe(a) == SS.cle_arabe(h) else "lettres"


def comparer_au_cache(pages: dict, lignes: list[dict], nettoyer=lambda s: s) -> dict:
    """pages = {numéro PDF : contenu du cache}. Une ligne = un mot ; retourne les statistiques et le détail."""
    detail, inconnus = [], []
    for L in lignes:
        ident = (L.get("id") or "").strip()
        try:
            p, i, j = RM.lire_identifiant(ident)
        except ValueError:
            continue
        d = pages.get(p)
        if not d or i >= len(d.get("entrees", [])) or j >= len(d["entrees"][i].get("prenoms", [])):
            inconnus.append(ident)
            continue
        e = d["entrees"][i]
        b = e["prenoms"][j]
        nom = " / ".join(b.get("orthographes") or [])
        humain = (L.get("arabe_corrige") or "").strip()
        if not humain:
            if (L.get("valide") or "").strip().lower() in RM.OUI:
                detail.append({"id": ident, "nom": nom, "avant": b.get("arabe", ""), "humain": b.get("arabe", ""), "verdict": "juste_valide"})
            continue
        jr = _journal(e, j + 1, "arabe")
        avant = jr[0]["avant"] if jr else b.get("arabe", "")
        humain = nettoyer(humain)                         # même nettoyage que --appliquer-corrections
        v = classer(avant, humain) if avant else "absent"
        detail.append({"id": ident, "nom": nom, "avant": avant, "humain": humain, "verdict": v,
                       "cer_lettres": round(cer(_nu(avant), _nu(humain)), 3), "cer_complet": round(cer(avant, humain), 3)})
    comptes: dict[str, int] = {}
    for x in detail:
        comptes[x["verdict"]] = comptes.get(x["verdict"], 0) + 1
    n = len(detail)
    exact = comptes.get("juste_valide", 0) + comptes.get("identique", 0)
    sans_contradiction = exact + comptes.get("saisie_incomplete", 0)
    return {"mesures": n, "comptes": comptes, "justes": exact, "taux_juste": round(exact / n, 3) if n else None,
            "taux_sans_contradiction": round(sans_contradiction / n, 3) if n else None,
            "taux_lettres_justes": round((sans_contradiction + comptes.get("voyelles_differentes", 0) + comptes.get("orthographe", 0)) / n, 3) if n else None,
            "cer_moyen_lettres": round(sum(x.get("cer_lettres", 0) for x in detail) / n, 3) if n else None,
            "inconnus": inconnus, "detail": detail}


def rapport(audit: dict, mesure: dict | None) -> str:
    L = [f"FEUILLE : {audit['lignes']} ligne(s), {audit['arabes_saisis']} arabe(s) saisi(s)."]
    if audit["anomalies"]:
        for k, ids in sorted(audit["anomalies"].items(), key=lambda kv: -len(kv[1])):
            L.append(f"  anomalie « {k} » : {len(ids)} mot(s) : {', '.join(ids[:12])}{' …' if len(ids) > 12 else ''}")
    else:
        L.append("  aucune anomalie de saisie détectée.")
    if mesure is None:
        L.append("MESURE : pas de cache donné (--sortie) : la comparaison avec la lecture du modèle n'est pas faite.")
        return "\n".join(L)
    L.append(f"MESURE sur {mesure['mesures']} mot(s) vérifié(s) par l'humain (lecture comparée sous sa forme EXPORTÉE) :")
    lib = {"juste_valide": "lecture juste (validée telle quelle)", "identique": "identique à la saisie",
           "saisie_incomplete": "toutes les marques de ta saisie sont dans la lecture, qui en a PLUS (saisie probablement partielle : pas une erreur du modèle)",
           "voyelles_differentes": "mêmes lettres, voyelles en désaccord", "orthographe": "même squelette, hamza ou ى/ي différent",
           "lettres": "lettres différentes", "absent": "arabe absent du cache"}
    for k in ("juste_valide", "identique", "saisie_incomplete", "voyelles_differentes", "orthographe", "lettres", "absent"):
        if mesure["comptes"].get(k):
            L.append(f"  {lib[k]} : {mesure['comptes'][k]}")
    if mesure["mesures"]:
        L.append(f"  exacts : {mesure['taux_juste']:.1%} (borne basse) ; sans contradiction avec ta saisie : {mesure['taux_sans_contradiction']:.1%} (borne haute) ; "
                 f"squelette consonantique juste : {mesure['taux_lettres_justes']:.1%} ; CER moyen des lettres : {mesure['cer_moyen_lettres']:.1%}")
    if mesure["inconnus"]:
        L.append(f"  {len(mesure['inconnus'])} identifiant(s) absent(s) du cache : {', '.join(mesure['inconnus'][:10])}")
    if mesure["mesures"] >= 10 and mesure["comptes"].get("lettres", 0) / mesure["mesures"] > 0.5:
        L.append("ALERTE : plus de la moitié des mots ont des LETTRES différentes : les identifiants (pPAGE-eENTREE-bBLOC) ne désignent peut-être plus les mêmes mots (cache refait). Compare la colonne « nom » de mesure_revue.csv aux prénoms de ta feuille avant de conclure.")
    L.append("ATTENTION : ces mots ont été SIGNALÉS par les contrôles avant d'être relus ; ce taux n'est donc PAS le taux d'erreur global du modèle (voir le benchmark : CER 2,2 %).")
    return "\n".join(L)
