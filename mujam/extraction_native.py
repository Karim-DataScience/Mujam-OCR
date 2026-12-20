"""Extraction NATIVE (couche de texte du PDF, aucun modèle) pour les documents dont le texte intégré est propre.

Premier cas : Haddadou, « Recueil de prénoms amazighs » (entrées numérotées 0001- NOM, / sources, genre, sens ; classées par RACINES ;
index final NOM, genre, numéro). Le texte est exact (pas d'erreur de lecture) et donne des informations que la lecture par le modèle perd :
numéro d'entrée imprimé, racine, lecture probable des noms antiques (le corps imprime le squelette « BWSN », l'index la lecture « BAWSEN »).

Les fonctions `parser_*` / `lire_index` travaillent sur du TEXTE (testables sans PDF) ; `extraire_haddadou` lit le PDF avec PyMuPDF.
Les lignes produites ont le format INTERNE du moteur (clés historiques + `_extra`), donc exploitables par tous les exports.
"""
from __future__ import annotations

import re

from mujam.schema_sortie import cle_prenom

RE_ENTREE = re.compile(r"^\s*(\d{4})\s*[-/]+\s*(.*?)\s*$")
RE_NUMERO_PAGE = re.compile(r"^\d{1,3}$")


def _est_racine(ligne: str) -> bool:
    s = ligne.strip()
    return 1 <= len(s) <= 6 and s.isalpha() and s.isupper()


def parser_corps(pages: list[tuple[int, str]]) -> list[dict]:
    """[(page_pdf, texte)] -> entrées {numéro, nom, racine, description, page} dans l'ordre du livre."""
    entrees: list[dict] = []
    courante: dict | None = None
    racine = ""
    for page, texte in pages:
        lignes = [l.replace("\f", "").strip() for l in texte.splitlines()]
        vues_entree_page = False
        for i, l in enumerate(lignes):
            if not l or RE_NUMERO_PAGE.match(l):
                continue
            m = RE_ENTREE.match(l)
            if m:
                vues_entree_page = True
                reste = m.group(2)
                nom, _, apres = reste.partition(",")
                courante = {"numéro": int(m.group(1)), "nom": nom.strip(), "racine": racine, "description": apres.strip(), "page": page}
                entrees.append(courante)
                continue
            if _est_racine(l):
                suivante = next((x for x in lignes[i + 1:] if x and not RE_NUMERO_PAGE.match(x)), "")
                if not vues_entree_page or RE_ENTREE.match(suivante) or not suivante:      # en-tête de page, ou titre de racine avant une entrée
                    racine = l
                    continue
            if courante is not None:
                d = courante["description"]
                courante["description"] = (d[:-1] + l if d.endswith("-") and not d.endswith(" -") else (d + " " + l).strip())
    for e in entrees:
        e["description"] = re.sub(r"\s+", " ", e["description"]).strip()
    return entrees


def lire_index(texte_pages: list[str]) -> dict[int, tuple[str, set]]:
    """Pages d'index « NOM, msc., 361 » -> {numéro: (nom, {genres})}. Plusieurs colonnes par ligne (mode texte trié) sont gérées."""
    res: dict[int, tuple[str, set]] = {}
    motif = re.compile(r"(\S+?),\s*((?:msc|f[ée]m)\.(?:,\s*(?:msc|f[ée]m)\.)?)\s*,\s*(\d{1,4})(?=\s|$)")
    for t in texte_pages:
        for l in t.splitlines():
            for m in motif.finditer(l):
                genres = {"MASCULIN" if g.startswith("msc") else "FEMININ" for g in re.findall(r"msc|f[ée]m", m.group(2))}
                res[int(m.group(3))] = (m.group(1), genres)
    return res


def genres_de(description: str) -> list[str]:
    """Genres annoncés dans l'en-tête de l'entrée (avant le sens ‘’…’’, « cf. » ou « à l. prb. »). « fém. et msc. » -> deux genres."""
    tete = re.split(r"[‘’']{2}|\bcf\b|\bà\s+l\.?\s*prb", description or "")[0]
    out = []
    if re.search(r"\bmsc\b", tete):
        out.append("MASCULIN")
    if re.search(r"\bf[ée]m\b", tete):
        out.append("FEMININ")
    return out


def lecture_probable(description: str) -> str:
    m = re.search(r"à\s+l\.?\s*prb\.?\s*([^\s,‘’']+)", description or "")
    return m.group(1).strip() if m else ""


def lignes_internes(entrees: list[dict], decalage_page: int = 1, index: dict | None = None) -> list[dict]:
    """Entrées natives -> lignes internes du moteur (une par genre ; « mixte » = deux lignes)."""
    rows = []
    for e in entrees:
        gs = genres_de(e["description"]) or [""]
        flags = []
        if not e["description"]:
            flags.append("description_vide")
        if index is not None:
            if e["numéro"] not in index:
                flags.append("absent_de_l_index")
            else:
                nom_i, gi = index[e["numéro"]]
                if gi and gs != [""] and set(gs) != gi:
                    flags.append("genre_differe_index")
                lect = lecture_probable(e["description"])
                if cle_prenom(nom_i) not in (cle_prenom(e["nom"]), cle_prenom(lect)):
                    flags.append("nom_differe_index")
        for g in gs:
            rows.append({"prénom_fr": e["nom"], "prénom_arab_diacritiques": "", "genre": g,
                         "description_en_français": e["description"], "prénoms_équivalents": lecture_probable(e["description"]),
                         "forme_associée": "", "équivalent_étranger": "", "translittération": "", "thème": "", "sous_thème": "",
                         "page_imprimée": e["page"] - decalage_page, "page_pdf": e["page"], "id_entrée": e["numéro"],
                         "mixte": "oui" if len(gs) > 1 else "", "à_vérifier": "; ".join(flags),
                         "_extra": {"numéro_imprimé": e["numéro"], "racine": e["racine"]}})
    return rows


def statistiques(entrees: list[dict], index: dict | None) -> dict:
    nums = [e["numéro"] for e in entrees]
    mx = max(nums) if nums else 0
    st = {"entrées": len(entrees), "numéro_max": mx, "numéros_absents": sorted(set(range(1, mx + 1)) - set(nums)),
          "numéros_en_double": sorted({n for n in nums if nums.count(n) > 1}),
          "sans_genre": sum(1 for e in entrees if not genres_de(e["description"])),
          "racines_distinctes": len({e["racine"] for e in entrees if e["racine"]})}
    if index is not None:
        st["index_numéros"] = len(index)
        st["dans_index_pas_dans_corps"] = sorted(set(index) - set(nums))
        st["dans_corps_pas_dans_index"] = sorted(set(nums) - set(index))
    return st


def extraire_haddadou(pdf: str, debut: int, fin: int, index_pages: tuple[int, int] | None = None, decalage_page: int = 1):
    """Lit le PDF (texte intégré) -> (lignes internes, statistiques). index_pages = (pdf_debut, pdf_fin) de l'index final, pour le recoupement."""
    try:
        import pymupdf as fitz
    except ImportError:   # anciennes versions de PyMuPDF
        import fitz
    with fitz.open(pdf) as doc:
        pages = [(p, doc[p - 1].get_text("text")) for p in range(debut, min(fin, len(doc)) + 1)]
        idx_txt = [doc[p - 1].get_text("text", sort=True) for p in range(index_pages[0], min(index_pages[1], len(doc)) + 1)] if index_pages else []
    if not any(t.strip() for _, t in pages):
        raise ValueError("ce PDF n'a pas de couche de texte exploitable : l'extraction native est impossible (utilise la lecture par le modèle)")
    entrees = parser_corps(pages)
    index = lire_index(idx_txt) if idx_txt else None
    return lignes_internes(entrees, decalage_page, index), statistiques(entrees, index)
