# -*- coding: utf-8 -*-
"""--analyser : première étape d'un traitement d'un PDF SANS profil écrit à la main (objectif B). AUCUN MODÈLE n'est appelé.

Ce que la mesure donne (sur l'image des pages, donc aussi pour un scan sans couche de texte) :
  - la DISPOSITION de chaque page : une colonne, deux colonnes (creux d'encre vertical au centre), vide, étroite (page courte / liste) ;
  - la disposition lissée en SEGMENTS de pages (« pages 112-237 : deux colonnes ») ;
  - la présence d'une couche de texte intégrée (PDF numérique ou scan brut) et la part de pages « doubles » (deux pages photographiées côte à côte).
Ce qu'elle NE donne PAS : la première / dernière page d'entrées, le décalage de numérotation, les écritures présentes, le genre, les champs
spécifiques : cela demande de LIRE les pages (modèle de vision) ; ces champs restent à valeur par défaut dans le profil brouillon et sont
listés dans ses notes. Le brouillon est écrit dans `analyse/` (pas dans `profils/`) : à relire, compléter, puis copier dans `profils/`.

    python extraire_prenoms_llm.py mon_livre.pdf --analyser
"""
from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
from collections import Counter

ICI = os.path.dirname(os.path.abspath(__file__))
VERSION = "1.0.0"
INFORMATIVES = ("1col", "2col")      # « vide » et « étroit » ne disent rien sur la disposition du livre : elles ne votent pas
FENETRE = 3                          # pages informatives de chaque côté pour le vote de lissage
LONGUEUR_MIN = 4                     # un segment plus court est absorbé par son voisin (page isolée = ornement, tableau, planche)


def disposition_page(page, dpi: int = 40) -> str:
    """'vide' | 'etroit' | '1col' | '2col' d'après le profil vertical de l'encre dans la zone de texte (marges haute et basse retirées)."""
    import numpy as np
    import pymupdf
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
    a = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w)
    h, w = a.shape
    zone = a[int(h * 0.10):int(h * 0.92), :] < 140
    if int(zone.sum()) < 30:
        return "vide"
    prof = np.convolve(zone.sum(axis=0).astype(float), np.ones(3) / 3, mode="same")
    xs = np.where(prof > 0.02 * prof.max())[0]
    x0, x1 = int(xs[0]), int(xs[-1])
    largeur = x1 - x0
    if largeur < 0.35 * w:
        return "etroit"
    centre = prof[int(x0 + 0.42 * largeur):int(x0 + 0.58 * largeur)]
    return "2col" if centre.min() / (prof[x0:x1].mean() + 1e-9) < 0.10 else "1col"


def lisser(labels: list[str]) -> list[str]:
    """Vote majoritaire parmi les pages informatives voisines (±FENETRE) : une page à deux colonnes isolée au milieu d'un livre à une colonne
    (page de titre, planche, fin de chapitre) ne crée pas de segment. À égalité, la page garde son étiquette."""
    idx = [i for i, e in enumerate(labels) if e in INFORMATIVES]
    out = list(labels)
    for k, i in enumerate(idx):
        voisins = [labels[j] for j in idx[max(0, k - FENETRE):k + FENETRE + 1]]
        c = Counter(voisins).most_common()
        if len(c) == 1 or c[0][1] > c[1][1]:
            out[i] = c[0][0]
    return out


def segments(labels: list[str]) -> list[dict]:
    """Segments de pages consécutives (numéros 1-based) de même disposition lissée ; pages vides / étroites rattachées au segment qui les entoure."""
    lis = lisser(labels)
    runs: list[list] = []                     # [disposition, première page, dernière page, nb pages informatives]
    for i, e in enumerate(lis, 1):
        if e not in INFORMATIVES:
            continue
        if runs and runs[-1][0] == e:
            runs[-1][2], runs[-1][3] = i, runs[-1][3] + 1
        else:
            runs.append([e, i, i, 1])
    fusion: list[list] = []
    for r in runs:                            # absorbe les segments trop courts dans le précédent
        if fusion and (r[3] < LONGUEUR_MIN or fusion[-1][0] == r[0]):
            fusion[-1][2], fusion[-1][3] = r[2], fusion[-1][3] + r[3]
        else:
            fusion.append(r)
    if len(fusion) > 1 and fusion[0][3] < LONGUEUR_MIN:      # tout premier segment trop court : absorbé par le suivant
        fusion[1][1], fusion[1][3] = fusion[0][1], fusion[1][3] + fusion[0][3]
        fusion.pop(0)
    # fusion des voisins redevenus identiques
    res: list[list] = []
    for r in fusion:
        if res and res[-1][0] == r[0]:
            res[-1][2], res[-1][3] = r[2], res[-1][3] + r[3]
        else:
            res.append(r)
    return [{"debut": d, "fin": f, "disposition": e, "pages": n} for e, d, f, n in res]


def analyser(chemin: str, pas: int | None = None, dpi: int = 40) -> dict:
    """Mesure d'un PDF. `pas` : une page sur `pas` (défaut 1, ou 3 au-delà de 1500 pages) ; les pages non mesurées héritent de leur voisine."""
    import pymupdf
    doc = pymupdf.open(chemin)
    n = doc.page_count
    pas = pas or (1 if n <= 1500 else 3)
    mesure: dict[int, str] = {}
    texte = double = 0
    echantillon = list(range(1, n + 1, pas))
    for p in echantillon:
        page = doc[p - 1]
        mesure[p] = disposition_page(page, dpi)
        if len(page.get_text("text").strip()) > 50:
            texte += 1
        if page.rect.width > 1.2 * page.rect.height:
            double += 1
    labels = []
    dernier = "vide"
    for p in range(1, n + 1):
        dernier = mesure.get(p, dernier)
        labels.append(dernier)
    m = len(echantillon)
    return {"version": VERSION, "fichier": os.path.basename(chemin), "pages": n, "pas": pas, "dpi": dpi,
            "couche_texte": round(texte / m, 3), "pages_doubles": round(double / m, 3),
            "pages_vides": sum(1 for e in labels if e == "vide"),
            "dispositions": {"1col": labels.count("1col"), "2col": labels.count("2col"), "etroit": labels.count("etroit"), "vide": labels.count("vide")},
            "segments": segments(labels), "par_page": labels}


def _slug(nom: str) -> str:
    s = unicodedata.normalize("NFKD", os.path.splitext(os.path.basename(nom))[0].lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_") or "document"


def profil_brouillon(an: dict) -> dict:
    """Profil de départ construit UNIQUEMENT sur ce qui est mesuré ; le reste est le défaut du profil générique et est signalé dans `notes`."""
    stem = _slug(an["fichier"])
    deux = [s for s in an["segments"] if s["disposition"] == "2col"]
    mise = ("Chaque entrée associe un prénom (souvent en gras, parfois accompagné de son écriture arabe) à sa signification ou définition ; "
            "repère le nom, son éventuelle écriture arabe, sa signification, et le genre quand la page l'indique par un titre de section ou une mention.")
    if deux:
        plages = ", ".join(f"{s['debut']}-{s['fin']}" for s in deux)
        mise += (f" Pages {plages} (mesuré) : texte sur DEUX colonnes ; lis toute la colonne de gauche, puis toute celle de droite, "
                 "sans jamais enchaîner une ligne de gauche avec la ligne de droite.")
    notes = ["BROUILLON généré par --analyser (aucun modèle appelé) : à relire avant usage.",
             f"Mesuré : {an['pages']} pages ; couche de texte sur {round(100 * an['couche_texte'])} % des pages"
             + (" (scan sans texte intégré : le contrôle par le texte du PDF ne servira pas)" if an["couche_texte"] < 0.2 else "")
             + f" ; pages doubles : {round(100 * an['pages_doubles'])} % ; pages vides : {an['pages_vides']}.",
             "Segments de disposition : " + " ; ".join(f"p.{s['debut']}-{s['fin']} {s['disposition']}" for s in an["segments"]) + ".",
             "NON déterminé (à lire sur les pages ou à compléter) : première / dernière page d'entrées (`pages`), décalage de numérotation, langue, "
             "écritures présentes, genre (règle), champs spécifiques, exemple. Essaie 3-4 pages (--pages) avant tout traitement complet."]
    if an["pages_doubles"] > 0.3:
        notes.append("Plus de 30 % de pages doubles (deux pages côte à côte) : prévoir une lecture page de gauche / page de droite.")
    return {"nom": f"brouillon_{stem}", "source": stem, "champs": [], "description": f"BROUILLON — {an['fichier']} (à compléter)",
            "motifs_fichier": [stem], "langue": "?", "pages": {"debut": 1, "fin": 0}, "decalage_page_imprimee": 0, "methode": "vlm",
            "themes": False, "titre": os.path.splitext(an["fichier"])[0], "mise_en_page": mise, "notes": " ".join(notes), "brouillon": True}


def rapport_texte(an: dict) -> str:
    L = [f"Analyse de « {an['fichier']} » : {an['pages']} pages (mesure d'une page sur {an['pas']}), aucun modèle appelé.",
         f"  couche de texte intégrée : {round(100 * an['couche_texte'])} % des pages" + ("  -> SCAN sans texte exploitable" if an["couche_texte"] < 0.2 else ""),
         f"  pages doubles (largeur > 1,2 x hauteur) : {round(100 * an['pages_doubles'])} %  ;  pages vides : {an['pages_vides']}",
         "  disposition par segments de pages :"]
    for s in an["segments"]:
        L.append(f"    p.{s['debut']:>4}-{s['fin']:<4} {'DEUX colonnes' if s['disposition'] == '2col' else 'une colonne'}  ({s['pages']} pages)")
    L.append("  limites : cette mesure ne dit PAS où commencent / finissent les entrées ni quelles écritures figurent dans le livre (lecture par modèle, étape suivante).")
    return "\n".join(L)


def commande(chemin: str, dossier: str | None = None) -> int:
    """`--analyser` : écrit analyse/<nom>_analyse.json et analyse/brouillon_<nom>.json, affiche le rapport. Retourne un code de sortie."""
    if not chemin or not os.path.isfile(chemin):
        print(f"✘ --analyser : PDF introuvable « {chemin or '(non précisé)'} ». Donne son chemin en premier argument.", file=sys.stderr)
        return 2
    dossier = dossier or os.path.join(ICI, "analyse")
    os.makedirs(dossier, exist_ok=True)
    an = analyser(chemin)
    stem = _slug(chemin)
    a_json = os.path.join(dossier, f"{stem}_analyse.json")
    b_json = os.path.join(dossier, f"brouillon_{stem}.json")
    with open(a_json, "w", encoding="utf-8") as f:
        json.dump(an, f, ensure_ascii=False, indent=1)
    with open(b_json, "w", encoding="utf-8") as f:
        json.dump(profil_brouillon(an), f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(rapport_texte(an))
    print(f"  mesures : {a_json}\n  profil brouillon : {b_json}  (à relire, compléter, puis copier dans profils/)")
    return 0


if __name__ == "__main__":
    sys.exit(commande(sys.argv[1] if len(sys.argv) > 1 else ""))
