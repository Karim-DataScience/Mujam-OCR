"""Contrôle par l'INDEX IMPRIMÉ du livre (Geoffroy : « INDEX GENERAL », listes arabe et française avec les pages de chaque prénom).

Pourquoi : c'est une vérité terrain gratuite, indépendante du modèle. Un prénom extrait mais absent de l'index (ou l'inverse) est un
signal de lecture fautive ; les pages citées montrent les prénoms présents dans plusieurs thèmes.

Fiabilité (mesurée sur 3 pages de Geoffroy, OCR Tesseract après découpe en colonnes et suppression des points de conduite) :
les NOMS sont lus correctement dans l'ensemble, les NUMÉROS DE PAGE sont bruités. L'index sert donc de contrôle de PRÉSENCE ;
`non` veut dire « absent de l'index tel qu'il a été lu », pas « faux » : à vérifier sur le PDF avant de conclure à une perte.

Fichier produit / lu : index_<source>.json = {"meta": {...}, "fr": {clé_prénom: [pages]}, "ar": {clé_arabe: [pages]}}
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile

from mujam.schema_sortie import cle_arabe, cle_prenom

_CONFUSIONS = str.maketrans({"T": "1", "I": "1", "l": "1", "|": "1", "O": "0", "o": "0", "G": "6", "S": "5", "B": "8", "Z": "2"})
_RE_LIGNE = re.compile(r"^[\s|_{}\[\]]*(?P<nom>\S.*?)(?:[\s.…·_:,;]{2,}|\s)(?P<queue>[0-9TIlOoGSBZ|][0-9TIlOoGSBZ|,\s.]{0,22})\s*$")
_PAGE_MAX = 600


def pages_de(queue: str) -> list[int]:
    """« T26, 33O » -> [126, 330] (corrige les confusions classiques de l'OCR) ; les valeurs hors 1..600 sont ignorées."""
    out = []
    for morceau in re.split(r"[,;]", queue):
        s = re.sub(r"[\s.]", "", morceau.translate(_CONFUSIONS))
        if s.isdigit() and 1 <= int(s) <= _PAGE_MAX:
            out.append(int(s))
    return out


def parse_lignes(texte: str) -> list[tuple[str, list[int]]]:
    """Texte OCR d'une colonne d'index -> [(nom, pages)]. Les titres de lettre (une capitale seule) et les lignes sans nom sont ignorés."""
    res = []
    for brut in (texte or "").splitlines():
        l = brut.strip()
        if len(l) < 3:
            continue
        m = _RE_LIGNE.match(l)
        if not m:
            continue
        nom = re.sub(r"[\s.…·_:|]+$", "", m.group("nom")).strip(" |_{}[]")
        if len(re.sub(r"[^A-Za-zÀ-ÿ\u0600-\u06ff]", "", nom)) < 2:
            continue
        res.append((nom, pages_de(m.group("queue"))))
    return res


class Index:
    """Index de contrôle : clés latines (fr) et arabes (ar) -> pages imprimées."""

    def __init__(self, fr: dict[str, list[int]] | None = None, ar: dict[str, list[int]] | None = None, meta: dict | None = None):
        self.fr, self.ar, self.meta = fr or {}, ar or {}, meta or {}

    def verifier(self, v: dict) -> tuple[str, str]:
        """(dans_index, pages_index) d'une ligne v2 : « oui » si la clé_prénom OU la clé_arabe figure dans l'index, sinon « non »."""
        pages: set[int] = set()
        trouve = False
        for table, cle in ((self.fr, v.get("clé_prénom", "")), (self.ar, v.get("clé_arabe", ""))):
            if cle and cle in table:
                trouve = True
                pages.update(table[cle])
        return ("oui" if trouve else "non"), ", ".join(map(str, sorted(pages)))


def _ajouter(table: dict, cle: str, pages: list[int]) -> None:
    if cle:
        table.setdefault(cle, [])
        table[cle] = sorted(set(table[cle]) | set(pages))


def depuis_lignes(lignes_fr: list[tuple[str, list[int]]], lignes_ar: list[tuple[str, list[int]]], meta: dict | None = None) -> Index:
    idx = Index(meta=meta)
    for nom, pages in lignes_fr:
        _ajouter(idx.fr, cle_prenom(nom), pages)
    for nom, pages in lignes_ar:
        _ajouter(idx.ar, cle_arabe(nom), pages)
    return idx


def sauver(idx: Index, chemin: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(chemin)), exist_ok=True)
    with open(chemin, "w", encoding="utf-8") as f:
        json.dump({"meta": idx.meta, "fr": idx.fr, "ar": idx.ar}, f, ensure_ascii=False, indent=0)


def charger(chemin: str) -> Index:
    with open(chemin, encoding="utf-8") as f:
        d = json.load(f)
    return Index(d.get("fr"), d.get("ar"), d.get("meta"))


# ---------------------------------------------------------------------------
# Construction depuis le PDF (OCR) : colonnes découpées, points de conduite effacés
# ---------------------------------------------------------------------------

def _ocr_page(doc, numero: int, lang: str, tesseract: str, env: dict, dpi: int = 300) -> str:
    import cv2
    try:
        import pymupdf as fitz
    except ImportError:   # anciennes versions de PyMuPDF
        import fitz
    import numpy as np
    pix = doc[numero - 1].get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
    img = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)
    bw = cv2.adaptiveThreshold(img, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 51, 15)
    n, lab, st, _ = cv2.connectedComponentsWithStats(bw, 8)
    garde = np.zeros(n, bool)
    for i in range(1, n):
        a, w, h = st[i, cv2.CC_STAT_AREA], st[i, cv2.CC_STAT_WIDTH], st[i, cv2.CC_STAT_HEIGHT]
        garde[i] = a >= 45 and not (h <= 10 and w <= 16)             # petits points isolés = points de conduite
    out = 255 - (garde[lab] * 255).astype(np.uint8)
    H, W = out.shape
    texte = []
    for a, b in ((0.05, 0.52), (0.50, 0.97)):
        crop = np.ascontiguousarray(out[int(H * 0.08):int(H * 0.95), int(W * a):int(W * b)])
        tmp = os.path.join(tempfile.gettempdir(), f"_idx_{os.getpid()}.png")
        cv2.imwrite(tmp, crop)
        r = subprocess.run([tesseract, tmp, "-", "-l", lang, "--psm", "6"], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
        texte.append(r.stdout)
        try:
            os.remove(tmp)
        except OSError:
            pass
    return "\n".join(texte)


def construire(pdf: str, plages: dict, sortie_json: str, tesseract: str = "tesseract", tessdata: str = "", progres=None) -> Index:
    """OCR des pages d'index. plages = {"fr": [pdf_debut, pdf_fin], "ar": [pdf_debut, pdf_fin]} (pages PDF, 1 = première). Écrit sortie_json."""
    try:
        import pymupdf as fitz
    except ImportError:   # anciennes versions de PyMuPDF
        import fitz
    env = dict(os.environ)
    if tessdata:
        env["TESSDATA_PREFIX"] = tessdata
    lignes = {"fr": [], "ar": []}
    with fitz.open(pdf) as doc:
        for cle, lang in (("fr", "fra"), ("ar", "ara")):
            if cle not in plages:
                continue
            a, b = plages[cle]
            for p in range(a, min(b, len(doc)) + 1):
                lignes[cle].extend(parse_lignes(_ocr_page(doc, p, lang, tesseract, env)))
                if progres:
                    progres(cle, p)
    idx = depuis_lignes(lignes["fr"], lignes["ar"], {"pdf": os.path.basename(pdf), "plages_pdf": plages,
                                                   "lignes_fr": len(lignes["fr"]), "lignes_ar": len(lignes["ar"])})
    sauver(idx, sortie_json)
    return idx
