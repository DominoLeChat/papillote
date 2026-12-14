# -*- coding: utf-8 -*-
"""Documents A4 pour les imprimantes classiques (et le bouton « PDF ») :
fiche recette, liste de courses, menu de la semaine, page de test.

Rendu avec fpdf2 (pur Python) et les polices DejaVu de l'image Docker :
accents, €, ½ et œ passent sans souci."""
from __future__ import annotations
import io, os
from pathlib import Path

from fpdf import FPDF
from PIL import Image

POLICES = Path(os.environ.get("PAPILLOTE_POLICES", "/usr/share/fonts/truetype/dejavu"))
ORANGE = (214, 104, 40)
GRIS = (110, 104, 96)
NOIR = (30, 26, 22)


def duree(mn: int) -> str:
    if not mn:
        return ""
    h, m = divmod(int(mn), 60)
    return f"{h} h {m:02d}" if h and m else (f"{h} h" if h else f"{m} min")


class Doc(FPDF):
    def __init__(self, format_: str = "A4", pied: str = ""):
        super().__init__(format=format_, unit="mm")
        self.pied = pied
        self.set_margins(16, 14, 16)
        self.set_auto_page_break(True, 16)
        self.unicode = (POLICES / "DejaVuSans.ttf").exists()
        if self.unicode:
            self.add_font("sans", "", str(POLICES / "DejaVuSans.ttf"))
            self.add_font("sans", "B", str(POLICES / "DejaVuSans-Bold.ttf"))
            serif = POLICES / "DejaVuSerif-Bold.ttf"
            self.add_font("titre", "", str(serif if serif.exists() else POLICES / "DejaVuSans-Bold.ttf"))
            self.f_sans, self.f_titre = "sans", "titre"
        else:                                     # développement sans DejaVu
            self.f_sans, self.f_titre = "helvetica", "times"
        self.set_title("Papillote")
        self.set_creator("Papillote")

    def t(self, s) -> str:
        s = str(s or "")
        if not self.unicode:
            s = s.encode("latin-1", "replace").decode("latin-1")
        return s

    def footer(self):
        self.set_y(-11)
        self.set_font(self.f_sans, "", 7.5)
        self.set_text_color(*GRIS)
        self.cell(0, 5, self.t(self.pied), align="L")
        self.set_x(-40)
        self.cell(24, 5, f"{self.page_no()}/{{nb}}", align="R")

    # ------------------------------------------------------------ briques
    def titre(self, texte: str, taille: float = 22):
        self.set_font(self.f_titre, "", taille)
        self.set_text_color(*NOIR)
        self.multi_cell(0, taille * 0.45, self.t(texte), new_x="LMARGIN", new_y="NEXT")

    def sous_titre(self, texte: str, largeur: float = 0):
        x0 = self.get_x() if largeur else self.l_margin
        self.set_font(self.f_sans, "B", 10.5)
        self.set_text_color(*ORANGE)
        self.cell(largeur or self.epw, 7, self.t(texte.upper()))
        y = self.get_y() + 7
        self.set_draw_color(*ORANGE)
        self.set_line_width(0.4)
        self.line(x0, y, x0 + (largeur or self.epw), y)
        self.set_xy(x0, y + 2.5)
        self.set_text_color(*NOIR)

    def texte(self, s: str, taille: float = 10.5, gris: bool = False, gras: bool = False,
              w: float = 0, h: float = 5.2):
        self.set_font(self.f_sans, "B" if gras else "", taille)
        self.set_text_color(*(GRIS if gris else NOIR))
        self.multi_cell(w, h, self.t(s), new_x="LMARGIN" if not w else "LEFT", new_y="NEXT")

    def case(self, x: float, y: float, cote: float = 3.2):
        self.set_draw_color(*GRIS)
        self.set_line_width(0.3)
        self.rect(x, y, cote, cote)


def _photo(r: dict) -> Image.Image | None:
    from recettes import db
    if not r.get("image"):
        return None
    p = db.IMG_DIR / r["image"]
    if not p.exists():
        return None
    try:
        return Image.open(p).convert("RGB")
    except OSError:
        return None


def _qr(url: str) -> Image.Image:
    import qrcode
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=1)
    q.add_data(url)
    return q.make_image(fill_color="black", back_color="white").convert("RGB")


def _sortie(pdf: FPDF) -> bytes:
    return bytes(pdf.output())


# ════════════════════════════════════════════════════════════ fiche recette
def recette(r: dict, o=None, format_: str = "A4") -> bytes:
    """Fiche recette A4 : photo, infos, ingrédients (à cocher), étapes, notes, QR."""
    from recettes.quantites import echelle
    photo = getattr(o, "photo", True)
    cases = getattr(o, "cases", True)
    notes = getattr(o, "commentaire", True)
    qr = getattr(o, "qr", True)
    base = int(r.get("portions") or 0)
    cible = getattr(o, "portions", 0) or base
    f = (cible / base) if (base and cible) else 1.0

    pdf = Doc(format_, pied=f"Papillote · {r.get('source') or 'recette maison'}")
    pdf.alias_nb_pages()
    pdf.add_page()
    pdf.titre(r["titre"])
    infos = []
    if cible:
        infos.append(f"{cible} personne{'s' if cible > 1 else ''}")
    elif r.get("rendement"):
        infos.append(r["rendement"])
    for k, lib in (("prep_min", "Préparation"), ("cuisson_min", "Cuisson")):
        if r.get(k):
            infos.append(f"{lib} {duree(r[k])}")
    if r.get("total_min") and not (r.get("prep_min") and r.get("cuisson_min")):
        infos.append(f"Total {duree(r['total_min'])}")
    if r.get("categorie"):
        infos.append(r["categorie"])
    if r.get("note"):
        infos.append("★" * r["note"] if pdf.unicode else f"{r['note']}/5")
    if infos:
        pdf.ln(1)
        pdf.texte("  ·  ".join(infos), 10, gris=True)
    if (r.get("description") or "").strip():
        pdf.ln(1)
        pdf.texte(r["description"].strip(), 9.5, gris=True, h=4.6)
    pdf.ln(4)

    # Ingrédients à gauche, photo à droite (si elle existe)
    img = _photo(r) if photo else None
    y0 = pdf.get_y()
    col = pdf.epw
    if img is not None:
        lp = 72
        hp = min(70, lp * img.height / img.width)
        buf = io.BytesIO()
        img.thumbnail((900, 900))
        img.save(buf, "JPEG", quality=85)
        pdf.image(buf, x=pdf.l_margin + pdf.epw - lp, y=y0, w=lp, h=hp, keep_aspect_ratio=True)
        col = pdf.epw - lp - 8
        bas_photo = y0 + hp
    else:
        bas_photo = y0
    pdf.sous_titre("Ingrédients" + (f" · {cible} pers." if cible else ""), largeur=col)
    pdf.set_x(pdf.l_margin)
    for ing in r.get("ingredients", []):
        ligne = echelle(ing, f)
        x, y = pdf.l_margin, pdf.get_y()
        if cases:
            pdf.case(x, y + 1.1)
            pdf.set_x(x + 6)
            pdf.texte(ligne, 10.5, w=col - 6)
        else:
            pdf.set_x(x)
            pdf.texte("•  " + ligne, 10.5, w=col)
        pdf.set_x(pdf.l_margin)
        pdf.ln(0.8)
    pdf.set_y(max(pdf.get_y(), bas_photo) + 5)

    pdf.sous_titre("Préparation")
    for n, e in enumerate(r.get("etapes", []), 1):
        y = pdf.get_y()
        if y > pdf.h - 30:
            pdf.add_page()
            y = pdf.get_y()
        pdf.set_font(pdf.f_titre, "", 13)
        pdf.set_text_color(*ORANGE)
        pdf.set_xy(pdf.l_margin, y)
        pdf.cell(9, 6, str(n))
        pdf.set_xy(pdf.l_margin + 9, y)
        pdf.texte(e, 10.5, w=pdf.epw - 9, h=5.4)
        pdf.ln(2.2)

    if notes and (r.get("commentaire") or "").strip():
        pdf.ln(2)
        pdf.sous_titre("Mes notes")
        pdf.texte(r["commentaire"].strip(), 10, h=5)

    if qr and r.get("url"):
        if pdf.get_y() > pdf.h - 48:
            pdf.add_page()
        pdf.ln(4)
        y = pdf.get_y()
        pdf.image(_qr(r["url"]), x=pdf.l_margin, y=y, w=24)
        pdf.set_xy(pdf.l_margin + 28, y + 7)
        pdf.texte("Recette d'origine", 9, gras=True, w=pdf.epw - 28)
        pdf.set_x(pdf.l_margin + 28)
        pdf.texte(r["url"], 8, gris=True, w=pdf.epw - 28, h=4)
    return _sortie(pdf)


# ════════════════════════════════════════════════════════════ liste de courses
def courses(rayons: list[tuple[str, list[dict]]], titre: str = "Liste de courses",
            format_: str = "A4") -> bytes:
    """rayons = [(nom du rayon, [{"texte", "quantite"}…])…], sur deux colonnes."""
    pdf = Doc(format_, pied="Papillote · liste de courses")
    pdf.alias_nb_pages()
    pdf.add_page()
    pdf.titre(titre, 20)
    pdf.ln(4)
    largeur = (pdf.epw - 8) / 2
    xs = [pdf.l_margin, pdf.l_margin + largeur + 8]
    ys = [pdf.get_y(), pdf.get_y()]
    for nom, items in rayons:
        if not items:
            continue
        c = 0 if ys[0] <= ys[1] else 1
        besoin = 10 + 6 * len(items)
        if ys[c] + min(besoin, 40) > pdf.h - 20:
            c = 1 - c
            if ys[c] + min(besoin, 40) > pdf.h - 20:
                pdf.add_page()
                ys = [pdf.get_y(), pdf.get_y()]
                c = 0
        pdf.set_xy(xs[c], ys[c])
        pdf.sous_titre(nom, largeur=largeur)
        y = pdf.get_y()
        for it in items:
            if y > pdf.h - 22:
                pdf.add_page()
                y = pdf.get_y()
                ys = [y, y]
            pdf.case(xs[c], y + 1.1)
            pdf.set_xy(xs[c] + 6, y)
            q = it.get("quantite") or ""
            pdf.texte(it["texte"] + (f"  ({q})" if q else ""), 10.5, w=largeur - 6, h=5.2)
            y = pdf.get_y() + 0.8
        ys[c] = y + 4
    return _sortie(pdf)


# ════════════════════════════════════════════════════════════ menu de la semaine
def menu(jours: list[tuple[str, list[tuple[str, str]]]], titre: str = "Menu de la semaine",
         format_: str = "A4") -> bytes:
    """jours = [("Lundi 15", [("Midi", "Gratin…"), ("Soir", "…")]), …]"""
    pdf = Doc(format_, pied="Papillote · menu")
    pdf.alias_nb_pages()
    pdf.add_page()
    pdf.titre(titre, 20)
    pdf.ln(5)
    for jour, repas in jours:
        y = pdf.get_y()
        if y > pdf.h - 40:
            pdf.add_page()
            y = pdf.get_y()
        pdf.set_font(pdf.f_sans, "B", 11)
        pdf.set_text_color(*ORANGE)
        pdf.cell(34, 6.5, pdf.t(jour))
        if not repas:
            pdf.set_font(pdf.f_sans, "", 10.5)
            pdf.set_text_color(*GRIS)
            pdf.cell(0, 6.5, "—", new_x="LMARGIN", new_y="NEXT")
        for i, (moment, plat) in enumerate(repas):
            pdf.set_xy(pdf.l_margin + 34, pdf.get_y() if i else y)
            pdf.set_font(pdf.f_sans, "", 9)
            pdf.set_text_color(*GRIS)
            pdf.cell(16, 6.5, pdf.t(moment))
            pdf.set_x(pdf.l_margin + 50)
            pdf.texte(plat, 10.5, w=pdf.epw - 50, h=6.5)
        pdf.ln(1.5)
        pdf.set_draw_color(225, 218, 208)
        pdf.set_line_width(0.2)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + pdf.epw, pdf.get_y())
        pdf.ln(2.5)
    return _sortie(pdf)


# ════════════════════════════════════════════════════════════ page de test
def page_test(nom: str, resume: str) -> bytes:
    pdf = Doc("A4", pied="Papillote · page de test")
    pdf.alias_nb_pages()
    pdf.add_page()
    pdf.ln(60)
    pdf.titre("Papillote", 34)
    pdf.ln(4)
    pdf.texte(nom, 14, gras=True)
    pdf.texte(resume, 11, gris=True)
    pdf.ln(8)
    pdf.texte("Si vous lisez cette page, votre imprimante est prête pour les fiches recettes, "
              "les listes de courses et les menus de la semaine.", 11)
    return _sortie(pdf)


def apercu_png(pdf: bytes, largeur: int = 700) -> bytes | None:
    """Première page en PNG (pdftoppm, fourni par poppler-utils dans l'image)."""
    import subprocess, tempfile
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "doc.pdf"
        src.write_bytes(pdf)
        try:
            subprocess.run(["pdftoppm", "-png", "-f", "1", "-l", "1", "-scale-to", str(largeur),
                            str(src), str(Path(d) / "p")], capture_output=True, timeout=30, check=True)
        except (FileNotFoundError, subprocess.SubprocessError):
            return None
        pages = sorted(Path(d).glob("p*.png"))
        return pages[0].read_bytes() if pages else None
