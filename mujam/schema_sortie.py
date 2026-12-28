"""Schéma de sortie v2 : noyau commun + colonnes enrichies + contrôle d'index + colonnes propres à chaque document.

Ce module ne lit JAMAIS le PDF et n'appelle JAMAIS le modèle (sauf rubriques.py / controle_index.py, optionnels) :
il transforme les lignes internes du moteur (clés historiques « prénom_fr », « description_en_français »…) en lignes v2,
avec des analyseurs déterministes appliqués à la description imprimée. Tout est donc testable sans PDF ni LM Studio.

Principes :
  * `description` est TOUJOURS le texte imprimé, intact ; les colonnes enrichies / spécifiques en sont des copies extraites ;
  * une colonne enrichie est une HEURISTIQUE (listes fermées, motifs prudents) : vide plutôt que fausse en cas de doute ;
  * clé_prénom (latin normalisé) et clé_arabe (lettres arabes seules) servent aux jointures entre documents.
"""
from __future__ import annotations

import csv
import json
import os
import re
import unicodedata
from collections import Counter, OrderedDict

VERSION_SCHEMA = "2"

NOYAU = ["source", "id_ligne", "id_entrée", "page_pdf", "page_imprimée", "prénom", "clé_prénom", "variantes",
         "forme_associée", "arabe", "clé_arabe", "genre", "description", "langue_description", "à_vérifier"]
ENRICHI = ["réf_coran", "dérivé_de", "type_dérivation", "langue_origine", "statut", "régions"]
CONTROLE = ["dans_index", "pages_index"]
COMMUNES = NOYAU + ENRICHI + CONTROLE

DOC_COLONNES = {
    "source": "identifiant court du document (profil)",
    "id_ligne": "clé primaire : source-id_entrée.rang (stable pour UNE extraction ; change si on ré-extrait des pages)",
    "id_entrée": "numéro d'ordre de l'entrée dans l'extraction",
    "page_pdf": "page du PDF", "page_imprimée": "page imprimée (page PDF - décalage du profil)",
    "prénom": "graphie imprimée (une ligne par graphie)", "clé_prénom": "latin normalisé : minuscules, sans accents/espaces/tirets/apostrophes",
    "variantes": "autres graphies du même bloc", "forme_associée": "graphies des autres blocs de l'entrée (ex. forme de l'autre genre)",
    "arabe": "écriture arabe lue (voyelles si imprimées)", "clé_arabe": "lettres arabes seules (voyelles retirées, alef/ya/hamza unifiés, sans espaces) ; 1re forme si plusieurs « / »",
    "genre": "MASCULIN / FEMININ / vide", "description": "texte imprimé, intact", "langue_description": "fr ou en",
    "à_vérifier": "drapeaux de contrôle du moteur",
    "réf_coran": "(heuristique) références coraniques citées : « 37:130 », « sourate 27 » ; plusieurs séparées par « ; »",
    "dérivé_de": "(heuristique) prénom dont celui-ci dérive (« Diminutif de Salmân » → Salmân)",
    "type_dérivation": "(heuristique) diminutif, variante, féminin, masculin, pluriel, superlatif, dérivé, forme",
    "langue_origine": "(heuristique, liste fermée) hébreu, persan, turc, araméen, syriaque, grec, latin, berbère, kurde, hindi, ourdou, sanskrit, swahili",
    "statut": "(heuristique, liste fermée) prophète, compagnon, épouse_du_prophète, famille_du_prophète, calife",
    "régions": "(heuristique, liste fermée) Maghreb, Turquie, Égypte, Moyen-Orient…",
    "dans_index": "oui / non / sans_index : le prénom figure-t-il dans l'index du livre (contrôle indépendant du modèle)",
    "pages_index": "pages imprimées citées par l'index pour ce prénom",
}

# ============================================================================
# 1) CLÉS DE JOINTURE
# ============================================================================

_LATIN_MAP = {"ɣ": "gh", "Ɣ": "gh", "£": "gh", "œ": "oe", "Œ": "oe", "æ": "ae", "Æ": "ae", "ǝ": "e", "Ǝ": "e", "ø": "o", "ð": "d"}
_HARAKAT = "\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u08d3-\u08ff"
_RE_DIACR_AR = re.compile(f"[{_HARAKAT}\u0640]")
_RE_LETTRE_AR = re.compile(r"[\u0621-\u063a\u0641-\u064a\u066e-\u06d3]")


def cle_prenom(s: str) -> str:
    """Latin normalisé pour joindre : minuscules, sans accents, sans espaces / tirets / apostrophes / ʿ. « Abd al-Qâdir » → abdalqadir."""
    s = "".join(_LATIN_MAP.get(c, c) for c in (s or ""))
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "", s)


def cle_arabe(ar: str) -> str:
    """Lettres arabes seules : sans voyelles ni tatwil, alef/ya/hamza unifiés, sans espaces. Si plusieurs formes séparées par « / » ou « ، » : la première."""
    if not ar:
        return ""
    premier = re.split(r"\s*[/،]\s*", ar.strip())[0]
    s = unicodedata.normalize("NFKC", premier)
    s = _RE_DIACR_AR.sub("", s)
    s = "".join(c if _RE_LETTRE_AR.match(c) else " " for c in s)
    for a, b in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ٱ", "ا"), ("ى", "ي"), ("ئ", "ي"), ("ؤ", "و"), ("ء", ""), ("ی", "ي"), ("ک", "ك")):
        s = s.replace(a, b)
    return re.sub(r"\s+", "", s)


# ============================================================================
# 2) COLONNES ENRICHIES (heuristiques, listes fermées)
# ============================================================================

_LANGUES = {  # forme(s) reconnue(s) -> valeur française
    "hébreu": "hébreu", "hebreu": "hébreu", "hebrew": "hébreu", "persan": "persan", "persian": "persan", "farsi": "persan",
    "turc": "turc", "turkish": "turc", "araméen": "araméen", "arameen": "araméen", "aramaic": "araméen",
    "syriaque": "syriaque", "syriac": "syriaque", "grec": "grec", "greek": "grec", "latin": "latin",
    "berbère": "berbère", "berbere": "berbère", "berber": "berbère", "kurde": "kurde", "kurdish": "kurde",
    "hindi": "hindi", "ourdou": "ourdou", "urdu": "ourdou", "sanskrit": "sanskrit", "swahili": "swahili",
}
_LANG_ALT = "|".join(sorted(map(re.escape, _LANGUES), key=len, reverse=True))
_RE_LANG_FR = re.compile(rf"(?i:\b(?:de\s+l[’']|du\s+|d[’']origine\s+|origine\s+|en\s+|mot\s+))({_LANG_ALT})\b")
_RE_LANG_EN = re.compile(rf"(?:\(\s*({_LANG_ALT})\s*\)|\b(?:from|in|of)\s+(?:the\s+)?({_LANG_ALT})\b|\b({_LANG_ALT})\s+(?:origin|name|word)\b)", re.I)

_REGIONS = [(r"Maghreb", "Maghreb"), (r"Machrek|Mashreq", "Machrek"), (r"Moyen[-\s]Orient|Middle\s+East", "Moyen-Orient"),
            (r"Turquie|Turkey", "Turquie"), (r"[ÉE]gypte|Egypt", "Égypte"), (r"Alg[ée]rie|Algeria", "Algérie"),
            (r"Maroc|Morocco", "Maroc"), (r"Tunisie|Tunisia", "Tunisie"), (r"Syrie|Syria", "Syrie"), (r"Iran\b", "Iran"),
            (r"Inde\b|India\b", "Inde"), (r"Pakistan", "Pakistan"), (r"Afrique|Africa", "Afrique"), (r"Y[ée]men", "Yémen"),
            (r"Arabie|Arabia", "Arabie"), (r"Andalousie|Andalusia", "Andalousie"), (r"Irak|Iraq", "Irak"),
            (r"Liban|Lebanon", "Liban"), (r"Palestine", "Palestine")]
_REGIONS_RE = [(re.compile(rf"\b(?:{p})"), v) for p, v in _REGIONS]

_TYPES_FR = {"diminutif": "diminutif", "variante": "variante", "féminin": "féminin", "masculin": "masculin", "pluriel": "pluriel",
             "superlatif": "superlatif", "dérivé": "dérivé", "forme": "forme"}
_TYPES_EN = {"diminutive": "diminutif", "variant": "variante", "feminine": "féminin", "masculine": "masculin", "plural": "pluriel",
             "superlative": "superlatif", "derived": "dérivé"}
_NOM = r"([A-ZÀ-ÖØ-ÞĀ-ſ‘ʿʾʻ][^\s,;:.()\[\]]*(?:[-\s][A-ZÀ-ÖØ-ÞĀ-ſ][^\s,;:.()\[\]]*)?)"
_RE_DERIVE_FR = re.compile(r"(?i:\b(diminutif|variante|féminin|masculin|pluriel|superlatif|dérivé|forme))\s+(?:\w+\s+)?(?:de|du|d[’'])\s*(?:l[’']|le\s+|la\s+)?(?:prénom\s+)?" + _NOM)
_RE_DERIVE_EN = re.compile(r"(?i:\b(diminutive|variant|feminine|masculine|plural|superlative|derived))\s+(?:form\s+)?(?:of|from)\s+(?:the\s+name\s+)?" + _NOM)
_RE_PL_EN = re.compile(r"\bPl\.?\s+of\s+" + _NOM)

_HADITH = {"bukhari", "muslim", "tirmidhi", "tirmidbi", "abu", "dawud", "nasai", "ibn", "majah", "ahmad", "bayhaqi"}
_RE_CORAN_FR = re.compile(r"Coran\s*\(?\s*(\d{1,3})\s*[,:.]\s*(\d{1,3})(?:\s*[-–]\s*(\d{1,3}))?")
_RE_CORAN_EN = re.compile(r"(?:Qur['’]?an|Quran)\D{0,10}?(\d{1,3})\s*:\s*(\d{1,3})", re.I)
_RE_SOURATE_N = re.compile(r"(\d{1,3})\s*(?:e|ᵉ|ème|er|re)\s+sourate|sourate\s+(\d{1,3})\b", re.I)
_RE_SOURATE_PAREN = re.compile(r"\(\s*([A-Z][^()\d:]{2,25}?)\s+(\d{1,3})\s*:\s*(\d{1,3})\s*\)")

_PROPHETE_PREF = re.compile(r"(?:\bdu|\bau|\ble|\bLe|\bnotre|\bNotre|\bde|\bce|\bCe|\bsaint|\bSaint)\s+(?:[Ss]aint\s+)?$")
_REL_PROPHETE = r"(?:de|du|d[’'])\s*(?:notre\s+|le\s+|l[’'])?(?:[Ss]aint\s+)?[Pp]rophète"


def _unique(seq):
    return list(OrderedDict.fromkeys(x for x in seq if x))


def ref_coran(d: str) -> str:
    refs = []
    for m in _RE_CORAN_FR.finditer(d):
        refs.append(f"{m.group(1)}:{m.group(2)}" + (f"-{m.group(3)}" if m.group(3) else ""))
    for m in _RE_CORAN_EN.finditer(d):
        refs.append(f"{m.group(1)}:{m.group(2)}")
    for m in _RE_SOURATE_N.finditer(d):
        refs.append("sourate " + (m.group(1) or m.group(2)))
    for m in _RE_SOURATE_PAREN.finditer(d):
        if m.group(1).split()[0].lower().strip("’'") not in _HADITH:
            refs.append(f"{m.group(2)}:{m.group(3)}")
    return "; ".join(_unique(refs))


def derivation(d: str) -> tuple[str, str]:
    """(dérivé_de, type_dérivation) : première dérivation trouvée, sinon ('', '')."""
    cands = []
    for rx, table in ((_RE_DERIVE_FR, _TYPES_FR), (_RE_DERIVE_EN, _TYPES_EN)):
        m = rx.search(d)
        if m:
            cands.append((m.start(), table[m.group(1).lower()], m.group(2)))
    m = _RE_PL_EN.search(d)
    if m:
        cands.append((m.start(), "pluriel", m.group(1)))
    if not cands:
        return "", ""
    _, t, nom = min(cands)
    return nom.strip(" -‘"), t


def langue_origine(d: str) -> str:
    out = []
    for m in _RE_LANG_FR.finditer(d):
        out.append(_LANGUES[m.group(1).lower()])
    for m in _RE_LANG_EN.finditer(d):
        g = next(x for x in m.groups() if x)
        out.append(_LANGUES[g.lower()])
    return "; ".join(_unique(out))


def statut(d: str) -> str:
    out = []
    for m in re.finditer(r"\bprophète\b|\bProphète\b", d):                       # singulier seulement ; « du Prophète » = Muhammad, exclu
        if not _PROPHETE_PREF.search(d[max(0, m.start() - 16):m.start()]):
            out.append("prophète")
            break
    else:
        if re.search(r"\b(?:a|an|the|one\s+of\s+the)\s+(?:noble\s+|great\s+|major\s+|Israelite\s+)?prophets?\b", d):
            out.append("prophète")
    comp = False
    for m in re.finditer(r"\bcompagn(?:on|e)s?\b", d, re.I):
        apres = d[m.end():m.end() + 40]
        if re.match(r"\s+" + _REL_PROPHETE, apres) or not re.match(r"\s+(?:de|d[’']|du)\b", apres):
            comp = True
            break
    if comp or re.search(r"\bSahabi\w*\b|\bSahabah\b|\bCompanions?\b", d):
        out.append("compagnon")
    if re.search(r"\b[ÉéEe]pouses?\s+" + _REL_PROPHETE, d) or re.search(r"\bwife\s+of\s+(?:the\s+)?(?:Holy\s+)?Prophet|Mothers?\s+of\s+the\s+(?:Believers|Faithful)", d, re.I):
        out.append("épouse_du_prophète")
    fam = r"(?i:fille|fils|oncle|cousin|cousine|petit-fils|petite-fille|père|mère|nourrice|gendre|tante|frère|sœur)s?"
    if re.search(rf"\b{fam}\s+" + _REL_PROPHETE, d) or re.search(
            r"\b(?:daughter|son|uncle|cousin|grandson|granddaughter|father|mother|nurse|son-in-law|aunt|brother|sister)\s+of\s+(?:the\s+)?(?:Holy\s+)?Prophet", d, re.I):
        out.append("famille_du_prophète")
    if re.search(r"\bcalifes?\b|\bcaliph\b|\bKhalifa\b", d, re.I):
        out.append("calife")
    return "; ".join(_unique(out))


def regions(d: str) -> str:
    return "; ".join(_unique(v for rx, v in _REGIONS_RE if rx.search(d)))


def enrichir(d: str) -> dict:
    d = d or ""
    de, td = derivation(d)
    return {"réf_coran": ref_coran(d), "dérivé_de": de, "type_dérivation": td, "langue_origine": langue_origine(d),
            "statut": statut(d), "régions": regions(d)}


# ============================================================================
# 3) COLONNES SPÉCIFIQUES (déclarées dans le profil : "champs")
# ============================================================================

def _mixte(d):
    return "oui" if re.search(r"\(mixte\)", (d or "")[:120], re.I) else ""


def _exemples(d):
    m = re.search(r"\bEx\s*:\s*(.+?)(?=\s*F[ée]minin\s*:|\Z)", d or "", re.S)
    return m.group(1).strip() if m else ""


def _forme_feminine(d):
    m = re.search(r"F[ée]minin\s*:\s*([^.;\n]+)", d or "")
    return m.group(1).strip() if m else ""


def _precision(d):
    """Parenthèse initiale d'Usmani qui n'est PAS une langue : variante « ('Amr) », note « (Pl. of Noor) »."""
    m = re.match(r"\s*\(([^)]{1,60})\)", d or "")
    if not m:
        return ""
    contenu = m.group(1).strip()
    return "" if contenu.lower() in _LANGUES else contenu


def _mentions_coran(d):
    d = d or ""
    if re.search(r"mentioned\s+(?:only\s+)?once", d, re.I):
        return "1"
    m = re.search(r"mentioned\s+(\d[\d\s]{0,4}?)\s+times", d, re.I)
    return re.sub(r"\s+", "", m.group(1)) if m else ""


def _reference(d):
    m = re.findall(r"\[([^\]]*)\]", d or "")
    if not m:
        return ""
    c = m[-1].strip()
    if re.search(r"mentioned", c, re.I):
        p = re.search(r"\(\s*\{?\s*([^()]+?)\s*[)}]", c)
        return p.group(1).strip() if p else ""
    return c


_SOURCES_NORM = {"TO": "To", "M.A": "M.A", "MA": "M.A", "ANT": "Ant.", "MC": "MC", "K": "K", "Y": "Y", "MZB": "Mzb"}


def _source_langue(d):
    d = d or ""
    m = re.search(r"\b(?:msc|f[ée]m|msqpr|v\.\s?d|v\.\s?de|cf\.)", d)
    pref = d[:m.start()] if m else re.split(r"[‘’']{2}", d)[0]
    out = []
    for t in pref.split(","):
        t = t.strip()
        k = t.rstrip(".").upper()
        if k in _SOURCES_NORM:
            out.append(_SOURCES_NORM[k])
        elif re.fullmatch(r"[A-ZÀ-ÿ][A-Za-zÀ-ÿ.]{0,4}", t):
            out.append(t.rstrip(".") if t.rstrip(".").upper() not in _SOURCES_NORM else _SOURCES_NORM[t.rstrip(".").upper()])
    return "; ".join(_unique(out))


def _sens(d):
    m = re.search(r"[‘’'`]{2}\s*(.+?)\s*[’'‘`]{2}", d or "")
    return m.group(1).strip() if m else ""


def _lecture_probable(d):
    m = re.search(r"à\s+l\.?\s*prb\.?\s*([^\s,‘’']+)", d or "")
    return m.group(1).strip() if m else ""


def _remarques(d):
    return "; ".join(_unique(re.sub(r"\s+", " ", x).strip() for x in re.findall(
        r"v\.\s?d\.\s?pr\.?|msqpr\.?|v\.\s?de\s+[A-ZƐƔ£Č]+|cf\.[^,;(]+", d or "")))


# nom de colonne -> fonction(row_interne, ctx) ; les colonnes déjà calculées par le moteur (Geoffroy) sont reprises telles quelles
PARSEURS = {
    "translittération": lambda r, c: r.get("translittération", ""),
    "équivalent_étranger": lambda r, c: r.get("équivalent_étranger", ""),
    "thème": lambda r, c: r.get("thème", ""),
    "sous_thème": lambda r, c: r.get("sous_thème", ""),
    "mixte": lambda r, c: r.get("mixte") or _mixte(r["description_en_français"]),
    "exemples": lambda r, c: _exemples(r["description_en_français"]),
    "forme_féminine": lambda r, c: _forme_feminine(r["description_en_français"]),
    "précision": lambda r, c: _precision(r["description_en_français"]),
    "mentions_coran": lambda r, c: _mentions_coran(r["description_en_français"]),
    "référence": lambda r, c: _reference(r["description_en_français"]),
    "rubrique": lambda r, c: (c.get("rubriques") or {}).get(r["page_pdf"], ""),
    "numéro_imprimé": lambda r, c: str((r.get("_extra") or {}).get("numéro_imprimé", "")),
    "racine": lambda r, c: (r.get("_extra") or {}).get("racine", ""),
    "source_langue": lambda r, c: _source_langue(r["description_en_français"]),
    "sens": lambda r, c: _sens(r["description_en_français"]),
    "remarques": lambda r, c: _remarques(r["description_en_français"]),
    "lecture_probable": lambda r, c: _lecture_probable(r["description_en_français"]),
}


def source_id(profil: dict | None) -> str:
    p = profil or {}
    return p.get("source") or p.get("nom") or "inconnu"


def champs_de(profil: dict | None) -> list[dict]:
    """Normalise profil["champs"] -> [{"nom":…, "parseur":callable}] ; une chaîne = parseur du registre, un dict = regex déclarative."""
    out = []
    for ch in (profil or {}).get("champs") or []:
        if isinstance(ch, str):
            out.append({"nom": ch, "f": PARSEURS[ch]})
        else:
            rx = re.compile(ch["regex"], re.S)
            grp, dans = ch.get("groupe", 1), ch.get("dans", "description")

            def f(r, c, rx=rx, grp=grp, dans=dans):
                txt = r["description_en_français"] if dans == "description" else str(r.get(dans, ""))
                m = rx.search(txt or "")
                return (m.group(grp) or "").strip() if m else ""
            out.append({"nom": ch["nom"], "f": f})
    return out


def valider_profil(profil: dict) -> list[str]:
    """Erreurs de déclaration (source, champs) d'un profil ; liste vide = valide."""
    err = []
    s = profil.get("source")
    if s is not None and not re.fullmatch(r"[a-z0-9_]+", str(s)):
        err.append(f"source « {s} » : minuscules, chiffres et _ seulement")
    vus = set()
    for ch in profil.get("champs") or []:
        if isinstance(ch, str):
            nom = ch
            if ch not in PARSEURS:
                err.append(f"champ « {ch} » : analyseur inconnu (connus : {', '.join(sorted(PARSEURS))})")
        elif isinstance(ch, dict) and ch.get("nom") and ch.get("regex"):
            nom = ch["nom"]
            try:
                re.compile(ch["regex"])
            except re.error as e:
                err.append(f"champ « {nom} » : regex invalide ({e})")
        else:
            err.append(f"champ {ch!r} : attendu un nom du registre ou {{'nom','regex'[,'groupe','dans']}}")
            continue
        if nom in COMMUNES:
            err.append(f"champ « {nom} » : nom réservé (colonne commune)")
        if nom in vus:
            err.append(f"champ « {nom} » déclaré deux fois")
        vus.add(nom)
    return err


# ============================================================================
# 4) LIGNES v2
# ============================================================================

def colonnes_de(profil: dict | None) -> list[str]:
    return COMMUNES + [c["nom"] for c in champs_de(profil)]


def lignes_v2(rows: list[dict], profil: dict | None, ctx: dict | None = None) -> list[dict]:
    """Lignes internes du moteur (clés historiques) -> lignes v2 (ordre conservé)."""
    ctx = ctx or {}
    src = source_id(profil)
    lang = (profil or {}).get("langue", "fr")
    champs = champs_de(profil)
    idx = ctx.get("index")
    rangs: Counter = Counter()
    out = []
    for r in rows:
        rangs[r["id_entrée"]] += 1
        d = r["description_en_français"]
        ar = r["prénom_arab_diacritiques"]
        v = {"source": src, "id_ligne": f"{src}-{r['id_entrée']}.{rangs[r['id_entrée']]}", "id_entrée": r["id_entrée"],
             "page_pdf": r["page_pdf"], "page_imprimée": r["page_imprimée"], "prénom": r["prénom_fr"],
             "clé_prénom": cle_prenom(r["prénom_fr"]), "variantes": r["prénoms_équivalents"], "forme_associée": r["forme_associée"],
             "arabe": ar, "clé_arabe": cle_arabe(ar), "genre": r["genre"], "description": d, "langue_description": lang,
             "à_vérifier": r["à_vérifier"]}
        v.update(enrichir(d))
        if (profil or {}).get("genre_depuis_rubrique") and not v["genre"]:       # genre vide chez le modèle : celui de la rubrique, s'il est certain
            from mujam import rubriques as RB
            v["genre"] = RB.GENRE_DE_RUBRIQUE.get((ctx.get("rubriques") or {}).get(r["page_pdf"], ""), "")
            if v["genre"]:                                   # le drapeau posé sur le genre vide n'a plus lieu d'être
                fl = [x for x in v["à_vérifier"].split("; ") if x != "genre_a_verifier"]
                if v["genre"] == "MASCULIN" and v.get("mixte") != "oui" and re.sub(f"[{_HARAKAT}]+$", "", ar).endswith("ة"):
                    fl.append("masculin_en_ta_marbuta")
                v["à_vérifier"] = "; ".join(x for x in fl if x)
        v["dans_index"], v["pages_index"] = idx.verifier(v) if idx is not None else ("sans_index", "")
        for ch in champs:
            v[ch["nom"]] = ch["f"](r, ctx)
        out.append(v)
    return out


INFO_FLAGS_DEFAUT = frozenset({"arabe_sans_voyelles"})       # drapeaux qui INFORMENT sans demander de vérification ; un profil peut en ajouter (clé « drapeaux_informatifs »)


def est_a_verifier(v: dict, info_flags=()) -> bool:
    return any(x and x not in info_flags for x in (v.get("à_vérifier") or "").split("; "))


# ============================================================================
# 5) ÉCRITURE : plat (CSV/JSON/Excel), riche (JSON hiérarchique), schema.json
# ============================================================================

def _propre(v):
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", v) if isinstance(v, str) else v


def ecrire_csv(chemin: str, cols: list[str], lignes: list[dict]) -> None:
    with open(chemin, "w", encoding="utf-8-sig", newline="") as f:
        f.write(",".join(cols) + "\n")
        w = csv.writer(f, quoting=csv.QUOTE_ALL, lineterminator="\n")
        for r in lignes:
            w.writerow([r.get(c, "") for c in cols])


def riche(lignes: list[dict], profil: dict | None) -> dict:
    """JSON hiérarchique sans perte : entrée -> blocs (genre, arabe) -> graphies."""
    spec = [c["nom"] for c in champs_de(profil)]
    entrees: "OrderedDict[int, dict]" = OrderedDict()
    for v in lignes:
        e = entrees.get(v["id_entrée"])
        if e is None:
            e = entrees[v["id_entrée"]] = {
                "id_entrée": v["id_entrée"], "page_pdf": v["page_pdf"], "page_imprimée": v["page_imprimée"],
                "description": v["description"], "langue_description": v["langue_description"],
                "enrichi": {c: v[c] for c in ENRICHI}, "contrôle": {c: v[c] for c in CONTROLE},
                "spécifique": {c: v[c] for c in spec}, "blocs": []}
        cle = (v["genre"], v["arabe"])
        bloc = next((b for b in e["blocs"] if (b["genre"], b["arabe"]) == cle), None)
        if bloc is None:
            bloc = {"genre": v["genre"], "arabe": v["arabe"], "clé_arabe": v["clé_arabe"], "graphies": []}
            e["blocs"].append(bloc)
        bloc["graphies"].append({"id_ligne": v["id_ligne"], "prénom": v["prénom"], "clé_prénom": v["clé_prénom"], "à_vérifier": v["à_vérifier"]})
    return {"schema": VERSION_SCHEMA, "source": source_id(profil), "entrées": list(entrees.values())}


def ecrire_sorties(rows: list[dict], infos_pages: list[dict], dossier: str, profil: dict | None, ctx: dict | None = None,
                   info_flags=(), nom: str | None = None) -> dict:
    """Écrit prenoms_<source>.csv/.json/.xlsx + .riche.json + schema.json. Retourne {format: chemin}."""
    os.makedirs(dossier, exist_ok=True)
    src = source_id(profil)
    nom = nom or f"prenoms_{src}"
    cols = colonnes_de(profil)
    lignes = lignes_v2(rows, profil, ctx)
    ch = {}
    ch["csv_v2"] = os.path.join(dossier, nom + ".csv")
    ecrire_csv(ch["csv_v2"], cols, lignes)
    ch["json_v2"] = os.path.join(dossier, nom + ".json")
    with open(ch["json_v2"], "w", encoding="utf-8") as f:
        json.dump([{c: v.get(c, "") for c in cols} for v in lignes], f, ensure_ascii=False, indent=1)
    ch["riche"] = os.path.join(dossier, nom + ".riche.json")
    with open(ch["riche"], "w", encoding="utf-8") as f:
        json.dump(riche(lignes, profil), f, ensure_ascii=False, indent=1)
    ch["schema"] = os.path.join(dossier, "schema.json")
    spec = [c["nom"] for c in champs_de(profil)]
    with open(ch["schema"], "w", encoding="utf-8") as f:
        json.dump({"schema": VERSION_SCHEMA, "source": src, "profil": (profil or {}).get("nom", ""), "colonnes": cols,
                   "groupes": {"noyau": NOYAU, "enrichi": ENRICHI, "contrôle": CONTROLE, "spécifique": spec},
                   "fichier_plat": nom + ".json", "drapeaux_informatifs": sorted(set(info_flags) | INFO_FLAGS_DEFAUT)}, f, ensure_ascii=False, indent=1)
    try:
        ch["xlsx_v2"] = _ecrire_xlsx(os.path.join(dossier, nom + ".xlsx"), cols, lignes, infos_pages, spec, info_flags)
    except ImportError:
        pass
    return ch


def _ecrire_xlsx(chemin, cols, lignes, infos_pages, spec, info_flags):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    jaune, entete = PatternFill("solid", fgColor="FFF2CC"), PatternFill("solid", fgColor="1F4E78")
    larg = {"prénom": 20, "arabe": 24, "description": 80, "variantes": 22, "forme_associée": 20, "à_vérifier": 28, "source": 14,
            "id_ligne": 16, "clé_prénom": 18, "clé_arabe": 16}

    def feuille(ws, ls):
        ws.append(cols)
        for c in ws[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), entete
        for r in ls:
            ws.append([_propre(r.get(c, "")) for c in cols])
            if est_a_verifier(r, info_flags):
                for c in ws[ws.max_row]:
                    c.fill = jaune
        for k, c in enumerate(cols, 1):
            ws.column_dimensions[get_column_letter(k)].width = larg.get(c, 14)
            if c == "arabe":
                for cell in ws[get_column_letter(k)][1:]:
                    cell.font, cell.alignment = Font(name="Arial", size=14), Alignment(horizontal="right", readingOrder=2)
            elif c == "description":
                for cell in ws[get_column_letter(k)][1:]:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "B2"
        ws.auto_filter.ref = ws.dimensions

    ws = wb.active
    ws.title = "Prénoms"
    feuille(ws, lignes)
    feuille(wb.create_sheet("À vérifier"), [v for v in lignes if est_a_verifier(v, info_flags)])
    colp = ["page_pdf", "page_imprimée", "statut", "entrées", "lignes", "durée_s", "tokens_entrée", "tokens_sortie", "tokens_réflexion", "tok_s", "remarque"]
    wp = wb.create_sheet("Pages")
    wp.append(colp)
    for c in wp[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), entete
    for p in infos_pages or []:
        wp.append([_propre(p.get(c, "")) for c in colp])
    wsch = wb.create_sheet("Schéma")
    wsch.append(["groupe", "colonne", "description"])
    for c in wsch[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), entete
    for g, liste in (("noyau", NOYAU), ("enrichi", ENRICHI), ("contrôle", CONTROLE), ("spécifique", spec)):
        for c in liste:
            wsch.append([g, c, DOC_COLONNES.get(c, "propre à ce document (voir le profil)")])
    wsch.column_dimensions["B"].width, wsch.column_dimensions["C"].width = 22, 120
    wb.save(chemin)
    return chemin


# ============================================================================
# 6) FUSION : plusieurs documents -> une table + un index de clés
# ============================================================================

def _lire_document(dossier: str) -> tuple[dict, list[dict]] | None:
    sch = os.path.join(dossier, "schema.json")
    if not os.path.isfile(sch):
        return None
    with open(sch, encoding="utf-8") as f:
        meta = json.load(f)
    fichier = os.path.join(dossier, meta.get("fichier_plat", ""))
    if not os.path.isfile(fichier):
        raise ValueError(f"{dossier} : schema.json cite {meta.get('fichier_plat')!r} mais ce fichier est absent")
    with open(fichier, encoding="utf-8") as f:
        return meta, json.load(f)


def trouver_documents(racine: str) -> list[str]:
    """Dossiers contenant un schema.json (au plus 2 niveaux sous la racine, ex. sortie_<profil>/)."""
    res = []
    for base, dirs, files in os.walk(racine):
        if os.path.relpath(base, racine).count(os.sep) >= 2:
            dirs[:] = []
        if "schema.json" in files and os.path.basename(base) != "fusion":
            res.append(base)
    return sorted(res)


def index_cles(lignes: list[dict], flags_par_source: dict | None = None) -> list[dict]:
    groupes: dict = {}
    for v in lignes:
        for typ, cle in (("arabe", v.get("clé_arabe", "")), ("prénom", v.get("clé_prénom", ""))):
            if cle:
                g = groupes.setdefault((typ, cle), {"sources": Counter(), "prenoms": Counter(), "arabes": Counter(), "genres": set(), "n": 0, "av": 0})
                g["sources"][v["source"]] += 1
                g["prenoms"][v["prénom"]] += 1
                if v.get("arabe"):
                    g["arabes"][v["arabe"]] += 1
                if v.get("genre"):
                    g["genres"].add(v["genre"])
                g["n"] += 1
                g["av"] += 1 if est_a_verifier(v, INFO_FLAGS_DEFAUT | set((flags_par_source or {}).get(v.get("source")) or ())) else 0
    res = []
    for (typ, cle), g in groupes.items():
        res.append({"type_clé": typ, "clé": cle, "nb_sources": len(g["sources"]), "sources": ";".join(sorted(g["sources"])),
                    "nb_lignes": g["n"], "prénoms": " / ".join(p for p, _ in g["prenoms"].most_common()),
                    "arabe": g["arabes"].most_common(1)[0][0] if g["arabes"] else "", "genres": ";".join(sorted(g["genres"])),
                    "lignes_à_vérifier": g["av"]})
    res.sort(key=lambda x: (x["type_clé"], -x["nb_sources"], x["clé"]))
    return res


COLS_INDEX = ["type_clé", "clé", "nb_sources", "sources", "nb_lignes", "prénoms", "arabe", "genres", "lignes_à_vérifier"]


def fusionner(racine: str, sortie: str | None = None) -> dict:
    """Fusionne tous les documents v2 trouvés sous `racine` : fusion/prenoms_tous.csv|json|xlsx + index_prenoms.csv. ValueError si versions mélangées."""
    docs = trouver_documents(racine)
    if not docs:
        raise ValueError(f"aucun dossier avec schema.json sous {racine!r} : exporte d'abord chaque document (format unifié)")
    sortie = sortie or os.path.join(racine, "fusion")
    metas, toutes = [], []
    for d in docs:
        meta, lignes = _lire_document(d)
        metas.append((d, meta, len(lignes)))
        spec = meta["groupes"]["spécifique"]
        for v in lignes:
            w = {c: v.get(c, "") for c in COMMUNES}
            w["specifique"] = {c: v[c] for c in spec if v.get(c, "") != ""}
            toutes.append(w)
    versions = {m["schema"] for _, m, _ in metas}
    if len(versions) > 1:
        raise ValueError("versions de schéma différentes, fusion refusée : " + "; ".join(f"{m['source']}={m['schema']}" for _, m, _ in metas))
    sources = [m["source"] for _, m, _ in metas]
    if len(set(sources)) != len(sources):
        raise ValueError("deux dossiers déclarent la même source : " + ", ".join(sorted(s for s in set(sources) if sources.count(s) > 1)))
    os.makedirs(sortie, exist_ok=True)
    ch = {}
    cols = COMMUNES + ["specifique"]
    ch["csv"] = os.path.join(sortie, "prenoms_tous.csv")
    plat = [{**w, "specifique": json.dumps(w["specifique"], ensure_ascii=False) if w["specifique"] else ""} for w in toutes]
    ecrire_csv(ch["csv"], cols, plat)
    ch["json"] = os.path.join(sortie, "prenoms_tous.json")
    with open(ch["json"], "w", encoding="utf-8") as f:
        json.dump(toutes, f, ensure_ascii=False, indent=1)
    idx = index_cles(toutes, {m["source"]: set(m.get("drapeaux_informatifs") or ()) | INFO_FLAGS_DEFAUT for _, m, _ in metas})
    ch["index"] = os.path.join(sortie, "index_prenoms.csv")
    ecrire_csv(ch["index"], COLS_INDEX, idx)
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        wb = Workbook()
        entete = PatternFill("solid", fgColor="1F4E78")
        for titre, c, ls in (("Prénoms", cols, plat), ("Index", COLS_INDEX, idx),
                             ("Sources", ["source", "dossier", "schéma", "lignes"], [
                                 {"source": m["source"], "dossier": d, "schéma": m["schema"], "lignes": n} for d, m, n in metas])):
            ws = wb.active if titre == "Prénoms" else wb.create_sheet(titre)
            ws.title = titre
            ws.append(c)
            for cell in ws[1]:
                cell.font, cell.fill = Font(bold=True, color="FFFFFF"), entete
            for r in ls:
                ws.append([_propre(r.get(k, "")) for k in c])
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
        ch["xlsx"] = os.path.join(sortie, "prenoms_tous.xlsx")
        wb.save(ch["xlsx"])
    except ImportError:
        pass
    ch["resume"] = {"documents": sources, "lignes": len(toutes), "cles": len(idx), "par_document": {m["source"]: n for _, m, n in metas}}
    return ch


_GRAPHIES_OURDOUES = str.maketrans({"ہ": "ه", "ۂ": "ه", "ھ": "ه", "ۃ": "ة", "ں": "ن"})


def memes_lettres(a: str, b: str, ta_ha: bool = False) -> bool:
    """Deux lectures ont-elles les mêmes lettres ? Comme cle_arabe, plus les graphies ourdoues ; le ہ ourdou vaut ه ou ة."""
    x, y = cle_arabe((a or "").translate(_GRAPHIES_OURDOUES)), cle_arabe((b or "").translate(_GRAPHIES_OURDOUES))
    if ta_ha:          # livre qui imprime ه pour ة (option de profil) : seulement en fin de mot
        x, y = re.sub(r"ة(?=\s|$)", "ه", x), re.sub(r"ة(?=\s|$)", "ه", y)
    if x == y:
        return True
    return ("ہ" in (a or "") + (b or "")) and x.replace("ة", "ه") == y.replace("ة", "ه")
