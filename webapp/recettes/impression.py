# -*- coding: utf-8 -*-
"""Mise en page d'une recette en ticket 80 mm (Epson TM-T88, 42 colonnes).

La mise en page produit une liste de blocs (texte stylé, image, QR) rendue
ensuite par deux moteurs : ESC/POS pour l'imprimante et PNG pour l'aperçu
dans le navigateur. Ce qu'on voit à l'écran est donc ce qui sort."""
from __future__ import annotations
import io, textwrap
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageEnhance

import tickets
from tickets import (txt, INIT, ALIGN_C, ALIGN_L, BOLD_ON, BOLD_OFF,
                     DOUBLE, NORMAL, INVERSE_ON, INVERSE_OFF)
from . import db
from .quantites import echelle


@dataclass
class Options:
    portions: int = 0                 # 0 = portions d'origine
    photo: bool = True
    qr: bool = True
    commentaire: bool = True
    cases: bool = True                # cases à cocher devant les ingrédients
    etapes_espacees: bool = True
    imprimante: str = ""              # id ; vide = imprimante par défaut

    @classmethod
    def depuis(cls, d: dict | None) -> "Options":
        d = d or {}
        o = cls()
        for k in o.__dataclass_fields__:
            if k in d:
                v = d[k]
                if k == "portions":
                    v = int(v or 0)
                elif k == "imprimante":
                    v = str(v or "")
                else:
                    v = str(v).lower() not in ("0", "false", "", "none", "non")
                setattr(o, k, v)
        return o


@dataclass
class Bloc:
    type: str                         # texte | image | qr | ligne | vide
    texte: str = ""
    gras: bool = False
    double: bool = False              # double largeur + hauteur
    haut: bool = False                # double hauteur seulement (titre)
    centre: bool = False
    inverse: bool = False
    image: Image.Image | None = field(default=None, repr=False)


def duree(mn: int) -> str:
    if not mn:
        return ""
    h, m = divmod(int(mn), 60)
    return f"{h} h {m:02d}" if h and m else (f"{h} h" if h else f"{m} min")


def _photo_tramee(r: dict, hauteur_max: int = 340) -> Image.Image | None:
    if not r.get("image"):
        return None
    p = db.IMG_DIR / r["image"]
    if not p.exists():
        return None
    img = Image.open(p).convert("L")
    img = ImageOps.fit(img, (tickets.WIDTH, min(hauteur_max, round(tickets.WIDTH * img.height / img.width))),
                       Image.LANCZOS)
    img = ImageOps.autocontrast(img, cutoff=1)
    img = ImageEnhance.Brightness(img).enhance(1.12)   # le papier thermique fonce
    img = ImageEnhance.Sharpness(img).enhance(1.6)
    return img.convert("1").convert("L")               # Floyd-Steinberg


def mise_en_page(r: dict, o: Options) -> list[Bloc]:
    b: list[Bloc] = []
    if o.photo:
        im = _photo_tramee(r)
        if im is not None:
            b += [Bloc("image", image=im), Bloc("vide")]

    # Titre en double hauteur seulement : lisible sans prendre 4 lignes
    b.append(Bloc("texte", r["titre"], gras=True, haut=True, centre=True))
    base = int(r.get("portions") or 0)
    cible = o.portions or base
    facteur = (cible / base) if (base and cible) else 1.0

    infos = []
    if cible:
        infos.append(f"{cible} pers.")
    elif r.get("rendement"):
        infos.append(r["rendement"])
    if r.get("prep_min"):
        infos.append("Prép. " + duree(r["prep_min"]))
    if r.get("cuisson_min"):
        infos.append("Cuisson " + duree(r["cuisson_min"]))
    if r.get("total_min") and not (r.get("prep_min") and r.get("cuisson_min")):
        infos.append("Total " + duree(r["total_min"]))
    if infos:
        b.append(Bloc("texte", " · ".join(infos), centre=True))
    if r.get("note"):
        b.append(Bloc("texte", "*" * r["note"] + "." * (5 - r["note"]), centre=True))
    b.append(Bloc("ligne"))

    titre_ing = "INGRÉDIENTS" + (f" · {cible} PERS." if cible else "")
    b.append(Bloc("texte", f" {titre_ing} ", gras=True, inverse=True))
    b.append(Bloc("vide"))
    for ing in r.get("ingredients", []):
        b.append(Bloc("texte", ("[ ] " if o.cases else "- ") + echelle(ing, facteur)))
    b.append(Bloc("vide"))
    b.append(Bloc("texte", " PRÉPARATION ", gras=True, inverse=True))
    b.append(Bloc("vide"))
    for n, e in enumerate(r.get("etapes", []), 1):
        b.append(Bloc("texte", f"{n}. {e}"))
        if o.etapes_espacees:
            b.append(Bloc("vide"))

    if o.commentaire and (r.get("commentaire") or "").strip():
        b.append(Bloc("ligne"))
        b.append(Bloc("texte", "MES NOTES", gras=True))
        for l in r["commentaire"].strip().splitlines():
            b.append(Bloc("texte", l))
    b.append(Bloc("ligne"))
    if o.qr and r.get("url"):
        b.append(Bloc("qr", r["url"]))
    if r.get("source"):
        b.append(Bloc("texte", r["source"], centre=True))
    return b


# ------------------------------------------------------------ ESC/POS
def _qr_image(data: str, taille: int = 220) -> Image.Image:
    import qrcode
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_L,
                      box_size=6, border=1)
    q.add_data(data)
    q.make(fit=True)
    img = q.make_image(fill_color="black", back_color="white").convert("L")
    return img.resize((taille, taille), Image.NEAREST)


def _centrer(img: Image.Image) -> Image.Image:
    c = Image.new("L", (tickets.WIDTH, img.height), 255)
    c.paste(img, ((tickets.WIDTH - img.width) // 2, 0))
    return c


def escpos(blocs: list[Bloc]) -> bytes:
    doc = bytearray(INIT + tickets.CP858)
    for bl in blocs:
        if bl.type == "image":
            doc += tickets._raster(_centrer(bl.image))
        elif bl.type == "qr":
            doc += tickets._raster(_centrer(_qr_image(bl.texte))) + b"\n"
        elif bl.type == "ligne":
            doc += ALIGN_L + txt("-" * tickets.COLS) + b"\n"
        elif bl.type == "vide":
            doc += b"\n"
        else:
            cols = tickets.COLS // 2 if bl.double else tickets.COLS
            taille = DOUBLE if bl.double else (b"\x1d!\x01" if bl.haut else NORMAL)
            doc += (ALIGN_C if bl.centre else ALIGN_L) + taille
            doc += (BOLD_ON if bl.gras else b"") + (INVERSE_ON if bl.inverse else b"")
            ind = "   " if bl.texte[:4] in ("[ ] ",) else ""
            for l in textwrap.wrap(bl.texte, cols, subsequent_indent=ind) or [""]:
                doc += txt(l) + b"\n"
            doc += BOLD_OFF + INVERSE_OFF + NORMAL + ALIGN_L
    doc += tickets.FEED_CUT
    return bytes(doc)


# ------------------------------------------------------------ Aperçu PNG
_POLICES = ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"]


def _police(gras: bool, double: bool):
    taille = 20 if not double else 40   # 12 px d'avance = Font A
    try:
        return ImageFont.truetype(_POLICES[1 if gras else 0], taille)
    except OSError:
        return ImageFont.load_default(size=taille)


def apercu_png(blocs: list[Bloc]) -> bytes:
    """Rendu approchant de la TM-T88 : 512 px de large, 12x24 px / caractère."""
    lignes: list[tuple] = []           # (hauteur, fonction de dessin)
    h_txt = 24
    for bl in blocs:
        if bl.type == "image":
            lignes.append((bl.image.height, ("img", bl.image)))
        elif bl.type == "qr":
            q = _qr_image(bl.texte)
            lignes.append((q.height + h_txt, ("img", _centrer(q))))
        elif bl.type == "ligne":
            lignes.append((h_txt, ("txt", "-" * tickets.COLS, False, False, False, False, False)))
        elif bl.type == "vide":
            lignes.append((h_txt, None))
        else:
            cols = tickets.COLS // 2 if bl.double else tickets.COLS
            ind = "   " if bl.texte.startswith("[ ] ") else ""
            for l in textwrap.wrap(bl.texte, cols, subsequent_indent=ind) or [""]:
                lignes.append((h_txt * (2 if bl.double or bl.haut else 1),
                               ("txt", l, bl.gras, bl.double, bl.centre, bl.inverse, bl.haut)))
    marge = 24
    H = sum(h for h, _ in lignes) + marge * 2
    img = Image.new("L", (tickets.WIDTH, H), 255)
    d = ImageDraw.Draw(img)
    y = marge
    for h, op in lignes:
        if op and op[0] == "img":
            img.paste(op[1], (0, y))
        elif op:
            _, l, gras, double, centre, inverse, haut = op
            f = _police(gras, double)
            larg = d.textlength(l, font=f)
            x = (tickets.WIDTH - larg) / 2 if centre else 0
            if haut:                    # texte normal étiré ×2 en hauteur
                t = Image.new("L", (max(1, int(larg)), h_txt), 255)
                ImageDraw.Draw(t).text((0, 0), l, font=f, fill=0)
                img.paste(t.resize((t.width, h)), (int(x), y))
            else:
                if inverse:
                    d.rectangle((x, y, x + larg, y + h - 1), fill=0)
                d.text((x, y), l, font=f, fill=255 if inverse else 0)
        y += h
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def format_courant() -> None:
    """Applique le format de l'imprimante à tickets (aperçu fidèle)."""
    import imprimantes
    tickets.configurer(imprimantes.par_role("ticket"))


def choisir_imprimante(pid: str = "") -> dict:
    """Imprimante pour une recette : celle demandée, sinon tickets, sinon classique."""
    import imprimantes
    p = imprimantes.obtenir(pid) if pid else None
    p = p or imprimantes.par_role("ticket") or imprimantes.par_role("page")
    if not p:
        raise RuntimeError("Aucune imprimante : ajoutez-en une dans ⚙️ Réglages, "
                           "ou utilisez le bouton PDF pour imprimer depuis cet appareil")
    if p["role"] == "etiquette":
        raise RuntimeError(f"« {p['nom']} » est une imprimante à étiquettes : "
                           "choisissez l'imprimante à tickets ou l'imprimante classique")
    return p


def imprimer(r: dict, o: Options) -> dict:
    import imprimantes, documents
    p = choisir_imprimante(o.imprimante)
    titre = r.get("titre", "Recette")
    if p["role"] == "page":
        imprimantes.imprimer_pdf(p, documents.recette(r, o, format_page(p)), titre)
    else:
        tickets.configurer(p)
        imprimantes.envoyer(p, escpos(mise_en_page(r, o)), titre)
    if r.get("id"):
        db.marquer_imprimee(r["id"])
    return p


def format_page(p: dict | None) -> str:
    return "Letter" if p and abs(p.get("largeur_mm", 210) - 215.9) < 1 else "A4"


# ------------------------------------------------------------ courses et menu sur ticket
def blocs_courses(rayons: list, titre: str = "Liste de courses") -> list[Bloc]:
    b = [Bloc("texte", titre, gras=True, haut=True, centre=True), Bloc("vide")]
    for nom, items in rayons:
        b.append(Bloc("texte", f" {nom.upper()} ", gras=True, inverse=True))
        for it in items:
            q = f" ({it['quantite']})" if it.get("quantite") else ""
            b.append(Bloc("texte", f"[ ] {it['texte']}{q}"))
        b.append(Bloc("vide"))
    if not rayons:
        b.append(Bloc("texte", "La liste est vide.", centre=True))
    return b


def blocs_menu(jours: list, titre: str = "Menu de la semaine") -> list[Bloc]:
    b = [Bloc("texte", titre, gras=True, haut=True, centre=True), Bloc("ligne")]
    for jour, repas in jours:
        b.append(Bloc("texte", jour.upper(), gras=True))
        for moment, plat in repas or [("", "-")]:
            b.append(Bloc("texte", (f"{moment} : " if moment else "  ") + plat))
        b.append(Bloc("vide"))
    return b


def imprimer_document(blocs: list[Bloc], pdf_fn, titre: str, pid: str = "") -> dict:
    """Ticket (blocs ESC/POS) ou PDF A4 selon l'imprimante choisie."""
    import imprimantes
    p = choisir_imprimante(pid)
    if p["role"] == "page":
        imprimantes.imprimer_pdf(p, pdf_fn(format_page(p)), titre)
    else:
        tickets.configurer(p)
        imprimantes.envoyer(p, escpos(blocs), titre)
    return p
