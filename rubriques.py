"""Rubrique de chaque page d'après le TITRE COURANT lu dans la couche de texte du PDF (aucun modèle).

Utilisé pour Hareeri (profil : colonne `rubrique`). Le texte intégré est bruité (« Qur 'iinic », « Islamjc »), donc la détection est
par mots-clés tolérants ; une page dont le titre n'est pas reconnu hérite de la rubrique de la page précédente reconnue
(report) ; avant la première rubrique reconnue, la valeur est vide (pages d'introduction).
"""
from __future__ import annotations

import re
import unicodedata

REGLES = [  # (test sur le titre normalisé, rubrique) — premier qui correspond
    (lambda t: "attributive" in t or "names of allah" in t, "noms_d_allah"),
    (lambda t: "companion" in t and ("female" in t or "etnale" in t or "scribes" in t), "compagnonnes"),
    (lambda t: "names of the messenger" in t or "excellent and authentic" in t, "noms_du_messager"),
    (lambda t: "prophets" in t and "noble" in t, "prophètes"),
    (lambda t: "wives" in t, "épouses_du_prophète"),
    (lambda t: "children" in t, "enfants_du_prophète"),
    (lambda t: "blessed" in t or "glad tidings" in t, "dix_compagnons"),
    (lambda t: "martyr" in t, "martyrs_de_badr"),
    (lambda t: "badr" in t, "participants_de_badr"),
    (lambda t: "commander" in t, "compagnons_commandants"),
]


# Genre IMPOSÉ par la rubrique (titre courant), quand il ne fait aucun doute : sert à remplir `genre` si le modèle l'a laissé vide
# (profil avec « genre_depuis_rubrique »). Absent = pas de genre déduit : noms d'Allah ; enfants du Prophète (fils ET filles).
GENRE_DE_RUBRIQUE = {
    "noms_du_messager": "MASCULIN", "prophètes": "MASCULIN", "dix_compagnons": "MASCULIN", "martyrs_de_badr": "MASCULIN",
    "participants_de_badr": "MASCULIN", "compagnons_commandants": "MASCULIN", "coraniques_masculins": "MASCULIN",
    "islamiques_masculins": "MASCULIN",
    "épouses_du_prophète": "FEMININ", "compagnonnes": "FEMININ", "coraniques_féminins": "FEMININ", "islamiques_féminins": "FEMININ",
}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z ]+", " ", s)


def rubrique_de_titre(titre: str) -> str:
    """Rubrique d'un titre courant ('' si non reconnu)."""
    t = " " + re.sub(r"\s+", " ", _norm(titre)) + " "
    for test, val in REGLES:
        if test(t):
            return val
    sexe = "féminins" if re.search(r"\bfem\w*|\bfemal", t) else ("masculins" if re.search(r"\bmales?\b|\bmale\b", t) else "")
    if sexe:
        if re.search(r"\bqu\w*r|\bqur", t):
            return "coraniques_" + sexe
        if re.search(r"\bisl\w*", t):
            return "islamiques_" + sexe
    return ""


def titre_courant(texte_page: str, lignes: int = 3) -> str:
    ls = [l.strip() for l in texte_page.splitlines() if l.strip()]
    return " ".join(ls[:lignes])


def carte_depuis_titres(titres: dict[int, str], premiere: str = "noms_d_allah") -> dict[int, str]:
    """{page: titre} -> {page: rubrique} avec report des pages non reconnues. Les pages AVANT la première page de rubrique `premiere`
    (introduction : leurs titres de chapitre citent des mots-clés sans être des entrées) restent vides."""
    res, courante, debut = {}, "", False
    for p in sorted(titres):
        r = rubrique_de_titre(titres[p])
        if r == premiere:
            debut = True
        if debut and r:
            courante = r
        res[p] = courante if debut else ""
    return res


def construire(pdf: str, debut: int, fin: int) -> dict[int, str]:
    """Lit le titre courant de chaque page (texte intégré du PDF) et renvoie {page_pdf: rubrique}. {} si le PDF n'a pas de texte."""
    try:
        import pymupdf as fitz
    except ImportError:   # anciennes versions de PyMuPDF
        import fitz
    titres = {}
    with fitz.open(pdf) as doc:
        for p in range(max(1, debut), min(fin, len(doc)) + 1):
            titres[p] = titre_courant(doc[p - 1].get_text("text"))
    if not any(titres.values()):
        return {}
    return carte_depuis_titres(titres)
