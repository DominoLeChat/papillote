#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dither.py — Pipeline photo -> PNG 1-bit thermique (portage serveur de
photo2zebra.py). Même algorithme, paramétré par DitherParams, opère en
mémoire (PIL in -> PIL out)."""
from __future__ import annotations
import logging
from dataclasses import dataclass, asdict, replace

import numpy as np
import cv2
from PIL import Image, ImageOps

log = logging.getLogger("dither")

# Réglages photo par défaut selon le type d'imprimante
REGLAGES = {"etiquette": {"gamma": 0.85, "nettete": 1.2},
            "ticket":    {"gamma": 0.80, "nettete": 1.1}}


def profil(pid: str) -> dict:
    """Format cible d'une imprimante configurée (Réglages)."""
    import imprimantes
    p = imprimantes.obtenir(pid)
    if not p:
        raise ValueError("Imprimante inconnue : choisissez-en une dans ⚙️ Réglages")
    w, h = imprimantes.dimensions(p)
    return {"w": w, "h": h, "dpi": p["dpi"], "dpm": p["dpi"] / 25.4, "nom": p["nom"],
            "role": p["role"], **REGLAGES[p["role"]]}

@dataclass
class DitherParams:
    printer: str = ""
    fond: str = "clair"            # clair | sombre | aucun
    force_fond: float = 0.45
    nettete: float | None = 1.2
    gamma: float | None = 0.85
    dither: str = "auto"           # auto | atkinson | floyd
    sans_ia: bool = False
    hauteur_mm: float = 0          # 0 = hauteur du profil (Epson : rouleau libre)

    @classmethod
    def depuis_form(cls, form, profil: dict | None = None) -> "DitherParams":
        """Paramètres depuis un formulaire web. Sans profil, la netteté et le
        gamma absents du formulaire restent à None : chaque imprimante
        prendra alors ses propres réglages par défaut (voir pour())."""
        def f(k, d):
            v = form.get(k)
            return float(v) if v not in (None, "") else d
        return cls(
            printer=form.get("printer", ""),
            fond=form.get("fond", "clair"),
            force_fond=min(1.0, max(0.0, f("force_fond", 0.45))),
            nettete=f("nettete", profil["nettete"] if profil else None),
            gamma=f("gamma", profil["gamma"] if profil else None),
            dither=form.get("dither", "auto"),
            sans_ia=form.get("sans_ia") in ("1", "true", "on"),
            hauteur_mm=f("hauteur_mm", 0),
        )

    def pour(self, pid: str) -> "DitherParams":
        """Copie pour une imprimante, avec ses réglages par défaut si besoin."""
        pr = profil(pid)
        return replace(self, printer=pid,
                       nettete=pr["nettete"] if self.nettete is None else self.nettete,
                       gamma=pr["gamma"] if self.gamma is None else self.gamma)

    def dims(self) -> tuple[int, int, int]:
        p = profil(self.printer)
        # La hauteur libre ne vaut que pour un rouleau de tickets
        h = round(self.hauteur_mm * p["dpm"]) if self.hauteur_mm > 0 and p["role"] == "ticket" else p["h"]
        return p["w"], h, p["dpi"]


# --- Étapes du pipeline (identiques à photo2zebra.py) ------------------------
def _orienter(img: Image.Image) -> Image.Image:
    img = ImageOps.exif_transpose(img).convert("RGB")
    if img.width > img.height:
        img = img.rotate(-90, expand=True)
    return img

def _masque_sujet(img: Image.Image):
    try:
        from rembg import remove, new_session
    except ImportError:
        return None
    try:
        alpha = np.array(remove(img, session=new_session("u2net")).getchannel("A"))
    except Exception as exc:
        log.warning("Détourage IA échoué (%s)", exc)
        return None
    couv = np.count_nonzero(alpha > 128) / alpha.size
    return alpha if 0.01 < couv < 0.98 else None

def _recadrer(img, masque, W, H):
    ech = max(W / img.width, H / img.height)
    nw, nh = round(img.width * ech), round(img.height * ech)
    img = img.resize((nw, nh), Image.LANCZOS)
    arr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
    if masque is not None:
        masque = cv2.resize(masque, (nw, nh), interpolation=cv2.INTER_LINEAR)
        m = cv2.moments(masque, binaryImage=False)
        cx = m["m10"] / m["m00"] if m["m00"] else nw / 2
        cy = m["m01"] / m["m00"] if m["m00"] else nh / 2
    else:
        cx, cy = nw / 2, nh / 2
    x0 = int(np.clip(cx - W / 2, 0, nw - W))
    y0 = int(np.clip(cy - H / 2, 0, nh - H))
    return (arr[y0:y0 + H, x0:x0 + W],
            masque[y0:y0 + H, x0:x0 + W] if masque is not None else None)

def _fond(bgr, masque, mode, force):
    if masque is None or mode == "aucun":
        return bgr
    m = cv2.GaussianBlur(masque, (0, 0), sigmaX=8).astype(np.float32) / 255.0
    poids = (1.0 - m)[..., None]
    cible = 255.0 if mode == "clair" else 0.0
    r = bgr.astype(np.float32)
    return np.clip(r + (cible - r) * (force * poids), 0, 255).astype(np.uint8)

def _clahe(bgr):
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l0 = lab[..., 0]
    lc = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8)).apply(l0)
    lf = l0.astype(np.float32)
    prot = cv2.GaussianBlur(np.clip((lf - 190.0) / 50.0, 0, 1), (0, 0), 4)
    lab[..., 0] = np.clip(lc * (1 - prot) + lf * prot, 0, 255).astype(np.uint8)
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)

def _accentuer(bgr, quantite, sigma=1.0, seuil=3):
    flou = cv2.GaussianBlur(bgr, (0, 0), sigma)
    det = bgr.astype(np.int16) - flou.astype(np.int16)
    det = np.where(np.abs(det) > seuil, det, 0)
    return np.clip(bgr.astype(np.float32) + quantite * det, 0, 255).astype(np.uint8)

def _gamma(gris, g):
    lut = (np.power(np.arange(256) / 255.0, g) * 255.0).astype(np.uint8)
    return lut[gris]

def _atkinson(gris, prog=None):
    h, w = gris.shape
    buf, out = gris.astype(np.float32), np.zeros_like(gris)
    for y in range(h):
        if prog and y % 40 == 0: prog(y / h)
        li = buf[y]
        for x in range(w):
            v = li[x]
            n = 255.0 if v >= 128.0 else 0.0
            out[y, x] = int(n)
            e = (v - n) * 0.125
            if x + 1 < w: li[x + 1] += e
            if x + 2 < w: li[x + 2] += e
            if y + 1 < h:
                if x > 0: buf[y + 1, x - 1] += e
                buf[y + 1, x] += e
                if x + 1 < w: buf[y + 1, x + 1] += e
            if y + 2 < h: buf[y + 2, x] += e
    return out

def _tramer(gris, algo, prog=None):
    if algo == "auto":
        ext = np.count_nonzero((gris < 50) | (gris > 205)) / gris.size
        algo = "floyd" if ext > 0.30 else "atkinson"
    if algo == "atkinson":
        return Image.fromarray(_atkinson(gris, prog)).convert("1")
    return Image.fromarray(gris).convert("1", dither=Image.Dither.FLOYDSTEINBERG)




# --- API publique -------------------------------------------------------------
def _preparer(img: Image.Image, p: DitherParams, note):
    note("Orientation", 0.02)
    img = _orienter(img)
    note("Détourage IA du sujet", 0.05)
    return img, (None if p.sans_ia else _masque_sujet(img))


def _rendre(img, masque, p: DitherParams, note, a: float, b: float) -> Image.Image:
    """Recadrage → tramage pour une imprimante ; progression de a à b."""
    def n(etape, f): note(etape, a + (b - a) * f)
    W, H, dpi = p.dims()
    n("Recadrage intelligent", 0.0)
    bgr, m = _recadrer(img, masque, W, H)
    n("Traitement du fond", 0.1)
    bgr = _fond(bgr, m, p.fond, p.force_fond)
    n("Optimisation HDR locale (CLAHE)", 0.2)
    bgr = _clahe(bgr)
    n("Accentuation de la netteté", 0.3)
    bgr = _accentuer(bgr, p.nettete)
    gris = _gamma(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), p.gamma)
    n("Tramage 1-bit", 0.4)
    out = _tramer(gris, p.dither, lambda f: n("Tramage 1-bit", 0.4 + 0.6 * f))
    out.info["dpi"] = (dpi, dpi)
    return out


def process(img: Image.Image, p: DitherParams, cb=None) -> Image.Image:
    """cb(etape: str, fraction: float) est appelé à chaque étape."""
    return process_multi(img, p, [p.printer], cb)[p.printer]


def process_multi(img: Image.Image, p: DitherParams, imprimantes: list[str],
                  cb=None) -> dict[str, Image.Image]:
    """Une version tramée par imprimante. Le détourage IA (le plus long) n'est
    fait qu'une fois, puis chaque format est recadré et tramé à part."""
    def note(etape, frac):
        if cb: cb(etape, frac)
    if not imprimantes:
        raise ValueError("Aucune imprimante : ajoutez-en une dans ⚙️ Réglages")
    base, masque = _preparer(img, p, note)
    out, n = {}, len(imprimantes)
    for k, pid in enumerate(imprimantes):
        pp = p.pour(pid)
        nom = profil(pid)["nom"]
        out[pid] = _rendre(base, masque, pp,
                           lambda e, f: note(f"{nom} : {e}" if n > 1 else e, f),
                           0.35 + 0.65 * k / n, 0.35 + 0.65 * (k + 1) / n)
    note("Terminé", 1.0)
    return out


def params_dict(p: DitherParams) -> dict:
    return asdict(p)
