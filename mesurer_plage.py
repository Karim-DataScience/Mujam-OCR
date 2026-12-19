"""Mesure la plage utile d'un dictionnaire SCANNÉ sans modèle (OCR Tesseract du latin) : python mesurer_plage.py "mon livre.pdf"

Par page : nombre de lignes « Nom : … » et titre « Male Names » / « Female Names » (mise en page du livre Usmani).
Écrit analyse/<nom>_plage.csv et affiche la première et la dernière page d'entrées. Le résultat est une MESURE OCR : ouvre
les deux pages limites dans le PDF avant de modifier le profil.
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import shutil
import subprocess
import sys

_ENTREE = re.compile(r"^\W{0,2}[A-Z][A-Za-z'‘’`\- ]{1,30}?\s*:")
_TITRE = re.compile(r"\b(fe)?male\s+names\b", re.I)


def analyser_texte(texte: str) -> tuple[int, str]:
    lignes = [x.strip() for x in texte.splitlines() if x.strip()]
    titre = ""
    for x in lignes[:3]:
        m = _TITRE.search(x)
        if m:
            titre = "FEMININ" if m.group(1) else "MASCULIN"
            break
    return sum(1 for x in lignes if _ENTREE.match(x)), titre


def plage(pages: list[dict], minimum: int = 3) -> tuple[int, int] | None:
    utiles = [p["page_pdf"] for p in pages if p["lignes_nom"] >= minimum or p["titre"]]
    return (utiles[0], utiles[-1]) if utiles else None


def trouver_tesseract(chemin: str = "") -> str:
    for c in (chemin, shutil.which("tesseract"), r"C:\Program Files\Tesseract-OCR\tesseract.exe"):
        if c and os.path.isfile(c):
            return c
    raise SystemExit("Tesseract introuvable : donne son chemin avec --tesseract")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pdf")
    ap.add_argument("--tesseract", default="")
    a = ap.parse_args(argv)
    try:
        import pymupdf as fitz
    except ImportError:   # anciennes versions de PyMuPDF
        import fitz
    exe = trouver_tesseract(a.tesseract)
    pages = []
    with fitz.open(a.pdf) as doc:
        for n, page in enumerate(doc, 1):
            png = page.get_pixmap(dpi=150, colorspace=fitz.csGRAY).tobytes("png")
            r = subprocess.run([exe, "stdin", "stdout", "-l", "eng", "--psm", "4"], input=png, capture_output=True, timeout=120)
            if r.returncode != 0:
                raise SystemExit("Tesseract : " + r.stderr.decode("utf-8", "replace")[:300])
            nb, titre = analyser_texte(r.stdout.decode("utf-8", "replace"))
            pages.append({"page_pdf": n, "lignes_nom": nb, "titre": titre})
            if n % 25 == 0:
                print(f"  {n}/{len(doc)} pages", flush=True)
    os.makedirs("analyse", exist_ok=True)
    nom = re.sub(r"[^A-Za-z0-9]+", "_", os.path.splitext(os.path.basename(a.pdf))[0]).strip("_")
    chemin = os.path.join("analyse", f"{nom}_plage.csv")
    with open(chemin, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["page_pdf", "lignes_nom", "titre"], delimiter=";")
        w.writeheader()
        w.writerows(pages)
    p = plage(pages)
    print(f"Plage utile mesurée : {p[0]} à {p[1]}" if p else "Aucune page d'entrées reconnue.")
    for t in ("MASCULIN", "FEMININ"):
        x = [q["page_pdf"] for q in pages if q["titre"] == t]
        print(f"  titre {t} : {len(x)} page(s)" + (f", de {x[0]} à {x[-1]}" if x else ""))
    if p:
        trous = [q["page_pdf"] for q in pages if p[0] <= q["page_pdf"] <= p[1] and q["lignes_nom"] < 3]
        print(f"  pages de la plage avec moins de 3 noms reconnus : {len(trous)}" + (" : " + ",".join(map(str, trous[:60])) if trous else ""))
    print(f"Détail : {chemin}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
