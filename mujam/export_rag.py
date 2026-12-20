"""Export pour RAG (v5.11.0), depuis les documents déjà exportés en schéma v2 (sans PDF ni modèle).

fusion/rag_entrees.jsonl : UNE entrée complète par ligne (tous ses blocs et graphies), `texte` à vectoriser + `metadata` de source.
fusion/entites.jsonl     : UNE entité par prénom arabe sans voyelles (pivot) ; graphies latines = alias ; formes voyellées conservées.

Règle de prudence : une ligne sans arabe n'est JAMAIS rattachée d'office par sa graphie latine (entité « lat: » à part, avec les
entités arabes candidates). Sans voyelles, des noms différents peuvent partager une clé : `voyelles_divergentes` le signale.
"""
from __future__ import annotations

import json
import os
from collections import OrderedDict

from mujam import schema_sortie as SS

_VOYELLES = set("\u064b\u064c\u064d\u064e\u064f\u0650\u0652")


def _lettres(forme: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for c in forme:
        if c in _VOYELLES:
            if out:
                out[-1] = (out[-1][0], c)
        elif SS.cle_arabe(c) or c == "ء":
            out.append((SS.cle_arabe(c), ""))
    return out


def voyelles_contradictoires(a: str, b: str) -> bool:
    """Vrai si une même lettre porte deux voyelles différentes (la dernière, désinence, est ignorée). Une voyelle absente ne contredit rien."""
    x, y = _lettres(a), _lettres(b)
    if len(x) != len(y):
        return False
    return any(v and w and v != w for (_l, v), (_m, w) in zip(x[:-1], y[:-1], strict=True))


def _uniques(seq):
    return list(OrderedDict.fromkeys(x for x in seq if x))


def construire(documents: list[tuple[dict, list[dict]]]) -> tuple[list[dict], list[dict]]:
    """[(schema.json, lignes plates)] -> (entrées RAG, entités)."""
    entrees: "OrderedDict[str, dict]" = OrderedDict()
    entites: "OrderedDict[str, dict]" = OrderedDict()
    for meta, lignes in documents:
        infos = set(meta.get("drapeaux_informatifs") or ()) | SS.INFO_FLAGS_DEFAUT
        spec = meta["groupes"]["spécifique"]
        for v in lignes:
            ident = f"{v['source']}:{v['id_entrée']}"
            doute = SS.est_a_verifier(v, infos)
            cle = v.get("clé_arabe", "")
            eid = f"ar:{cle}" if cle else f"lat:{v.get('clé_prénom', '')}"
            e = entrees.get(ident)
            if e is None:
                e = entrees[ident] = {
                    "id": ident, "texte": "", "description": v.get("description", ""), "formes": [],
                    "enrichi": {c: v[c] for c in SS.ENRICHI if v.get(c)}, "specifique": {c: v[c] for c in spec if v.get(c, "") != ""},
                    "metadata": {"source": v["source"], "page_pdf": v.get("page_pdf"), "page_imprimée": v.get("page_imprimée"),
                                 "langue": v.get("langue_description", ""), "entités": [], "à_vérifier": False, "drapeaux": []}}
            e["formes"].append({"prénom": v["prénom"], "arabe": v.get("arabe", ""), "genre": v.get("genre", "")})
            md = e["metadata"]
            md["entités"] = _uniques(md["entités"] + [eid])
            md["à_vérifier"] = md["à_vérifier"] or doute
            md["drapeaux"] = _uniques(md["drapeaux"] + [x for x in (v.get("à_vérifier") or "").split("; ") if x not in infos])

            g = entites.get(eid)
            if g is None:
                g = entites[eid] = {"id": eid, "clé_arabe": cle, "formes_voyellées": OrderedDict(), "variantes_latines": OrderedDict(),
                                    "genres": [], "sources": [], "entrées": []}
            if v.get("arabe"):
                f = g["formes_voyellées"].setdefault(v["arabe"], {"arabe": v["arabe"], "sources": [], "fiable": False})
                f["sources"] = _uniques(f["sources"] + [v["source"]])
                f["fiable"] = f["fiable"] or not doute
            a = g["variantes_latines"].setdefault(v["prénom"], {"prénom": v["prénom"], "clé_prénom": v.get("clé_prénom", ""), "sources": []})
            a["sources"] = _uniques(a["sources"] + [v["source"]])
            g["genres"] = _uniques(g["genres"] + [v.get("genre", "")])
            g["sources"] = _uniques(g["sources"] + [v["source"]])
            g["entrées"] = _uniques(g["entrées"] + [ident])

    for e in entrees.values():
        noms = " / ".join(_uniques(f["prénom"] for f in e["formes"]))
        arabes = " / ".join(_uniques(f["arabe"] for f in e["formes"]))
        genres = " / ".join(_uniques(f["genre"].lower() for f in e["formes"]))
        e["texte"] = "\n".join(x for x in (f"Prénom : {noms}", arabes and f"Arabe : {arabes}", genres and f"Genre : {genres}", e["description"]) if x)

    arabes_par_latin: dict = {}
    for g in entites.values():
        if g["clé_arabe"]:
            for a in g["variantes_latines"].values():
                arabes_par_latin.setdefault(a["clé_prénom"], set()).add(g["id"])
    for g in entites.values():
        formes = list(g["formes_voyellées"].values())
        g["voyelles_divergentes"] = any(voyelles_contradictoires(a["arabe"], b["arabe"]) for i, a in enumerate(formes) for b in formes[i + 1:])
        g["formes_voyellées"] = formes
        g["variantes_latines"] = list(g["variantes_latines"].values())
        if not g["clé_arabe"]:
            g["candidats_arabes"] = sorted(set().union(*(arabes_par_latin.get(a["clé_prénom"], set()) for a in g["variantes_latines"])))
    return list(entrees.values()), list(entites.values())


def exporter(racine: str, sortie: str | None = None) -> dict:
    docs = [SS._lire_document(d) for d in SS.trouver_documents(racine)]
    if not docs:
        raise ValueError(f"aucun dossier avec schema.json sous {racine!r} : exporte d'abord chaque document")
    sources = [m["source"] for m, _ in docs]
    if len(set(sources)) != len(sources):
        raise ValueError("deux dossiers déclarent la même source : " + ", ".join(sorted({s for s in sources if sources.count(s) > 1})))
    entrees, entites = construire(docs)
    sortie = sortie or os.path.join(racine, "fusion")
    os.makedirs(sortie, exist_ok=True)
    res = {"entrees": os.path.join(sortie, "rag_entrees.jsonl"), "entites": os.path.join(sortie, "entites.jsonl")}
    for cle, objets in (("entrees", entrees), ("entites", entites)):
        with open(res[cle], "w", encoding="utf-8", newline="\n") as f:
            for o in objets:
                f.write(json.dumps(o, ensure_ascii=False) + "\n")
    res["resume"] = {"sources": sources, "entrées": len(entrees), "entrées_à_vérifier": sum(e["metadata"]["à_vérifier"] for e in entrees),
                     "entités_arabes": sum(bool(g["clé_arabe"]) for g in entites), "entités_sans_arabe": sum(not g["clé_arabe"] for g in entites),
                     "entités_multi_sources": sum(bool(g["clé_arabe"]) and len(g["sources"]) > 1 for g in entites),
                     "voyelles_divergentes": sum(g["voyelles_divergentes"] for g in entites)}
    return res
