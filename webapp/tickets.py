#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tickets.py — Impression ESC/POS DIRECTE sur Epson TM-T88II (port série).
Contourne totalement CUPS : texte en police native (qualité maximale),
logos et QR codes en raster GS v 0. Verrou fichier pour sérialiser l'accès
au port entre requêtes concurrentes."""
from __future__ import annotations
import os, fcntl, textwrap, datetime
from pathlib import Path
import time
import serial
import qrcode
from PIL import Image, ImageOps

# --- Format du rouleau : mis à jour par configurer() depuis les Réglages -----
WIDTH = 512                                          # points imprimables
COLS  = 42                                           # colonnes en Font A (12x24)
ENC   = "cp858"                                      # encodage du texte
LOCK  = "/tmp/papillote-serie.lock"
CHUNK = 1024   # < buffer 4 Ko de la TM-T88II
# --- Commandes ESC/POS -------------------------------------------------------
INIT      = b"\x1b@"          # réinitialisation
CP858     = b"\x1bt\x13"      # page de codes PC858 (accents français + €)
ALIGN_L, ALIGN_C = b"\x1ba\x00", b"\x1ba\x01"
BOLD_ON, BOLD_OFF = b"\x1bE\x01", b"\x1bE\x00"
DOUBLE    = b"\x1d!\x11"      # taille x2 (largeur + hauteur)
BIG       = b"\x1d!\x22"      # taille x3 (pour le code voucher)
NORMAL    = b"\x1d!\x00"
INVERSE_ON, INVERSE_OFF = b"\x1dB\x01", b"\x1dB\x00"
FEED_CUT  = b"\x1bd\x05\x1dVB\x00"   # avance 5 lignes + coupe partielle


def configurer(p: dict | None) -> dict | None:
    """Adapte largeur, colonnes, page de codes et coupe à l'imprimante à tickets."""
    global WIDTH, COLS, ENC, CP858, FEED_CUT
    if not p:
        return None
    import imprimantes
    WIDTH = p["largeur_px"]
    COLS = WIDTH // 12
    ENC, n = imprimantes.CODEPAGES.get(p.get("codepage", "cp858"), ("cp858", 19))
    CP858 = b"\x1bt" + bytes([n])
    FEED_CUT = imprimantes.coupe(p)
    return p


def imprimante() -> dict:
    """Imprimante à tickets des Réglages, avec le format appliqué."""
    import imprimantes
    p = imprimantes.par_role("ticket")
    if not p:
        raise RuntimeError("Aucune imprimante à tickets : ajoutez-en une dans ⚙️ Réglages")
    return configurer(p)


def envoyer(data: bytes, titre: str = "Papillote") -> str:
    """Envoie un flux ESC/POS à l'imprimante à tickets configurée."""
    import imprimantes
    return imprimantes.envoyer(imprimante(), data, titre)


def envoyer_serie(data: bytes, port: str = "/dev/ttyUSB0", baud: int = 19200) -> None:
    """Envoi série robuste : verrou inter-requêtes, blocs de 1 Ko,
    vrai handshake DTR/DSR par polling (pyserial ne le fait pas seul sur
    Linux). Repli en pacing temporel si le DSR n'est pas câblé (CH340)."""
    with open(LOCK, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        ser = serial.Serial(port, baud, bytesize=8, parity="N", stopbits=1,
                            dsrdtr=False, xonxoff=False, rtscts=False,
                            write_timeout=30)
        try:
            ser.dtr = True                      # signale "hôte prêt"
            time.sleep(0.1)
            dsr_cable = ser.dsr                 # le DSR est-il câblé/actif ?
            for i in range(0, len(data), CHUNK):
                if dsr_cable:
                    t0 = time.time()            # attend que l'imprimante soit prête
                    while not ser.dsr:
                        if time.time() - t0 > 30:
                            raise RuntimeError("Imprimante occupée/déconnectée (DSR bas)")
                        time.sleep(0.02)
                ser.write(data[i:i + CHUNK])
                ser.flush()                     # vide l'UART avant le bloc suivant
        finally:
            ser.close()

# Translittération des caractères typographiques absents de CP858
_TRANS = str.maketrans({
    "'": "'", "'": "'", "‚": "'", "‛": "'",
    "“": '"', "”": '"', "„": '"', "«": '"', "»": '"',
    "–": "-", "—": "-", "‑": "-", "…": "...",
    "œ": "oe", "Œ": "OE", "\u00a0": " ", "\u202f": " ",
    "•": "-", "·": "-", "→": ">", "←": "<", "″": '"', "′": "'",
})

def txt(s: str) -> bytes:
    """Encode en CP858 après translittération des caractères typographiques."""
    return str(s).translate(_TRANS).encode(ENC, errors="replace")

# --- Raster : PIL -> GS v 0 (bit 1 = noir), par bandes de 256 lignes ---------
def _raster(img: Image.Image) -> bytes:
    inv = ImageOps.invert(img.convert("L")).convert("1", dither=Image.Dither.NONE)
    out, bpr = bytearray(), inv.width // 8
    for y in range(0, inv.height, 256):
        band = inv.crop((0, y, inv.width, min(y + 256, inv.height)))
        out += b"\x1dv0\x00" + bytes([bpr & 0xFF, bpr >> 8,
                                      band.height & 0xFF, band.height >> 8])
        out += band.tobytes()
    return bytes(out)

def _centrer_512(img: Image.Image) -> Image.Image:
    """Pose l'image sur un canevas blanc de 512 px de large (multiple de 8)."""
    if img.width > WIDTH:
        img = img.resize((WIDTH, round(img.height * WIDTH / img.width)), Image.LANCZOS)
    canevas = Image.new("L", (WIDTH, img.height), 255)
    canevas.paste(img.convert("L"), ((WIDTH - img.width) // 2, 0))
    return canevas

# --- Logos : chargés et binarisés une fois au démarrage ----------------------
def _charger_logo(nom: str, largeur: int = 360) -> bytes | None:
    p = Path(__file__).parent / "logos" / f"{nom}.png"
    if not p.exists():
        return None
    img = Image.open(p)
    # Fond blanc si transparence, binarisation par seuil (logos = aplats)
    if img.mode in ("RGBA", "LA", "P"):
        fond = Image.new("RGB", img.size, (255, 255, 255))
        fond.paste(img.convert("RGBA"), mask=img.convert("RGBA").getchannel("A"))
        img = fond
    img = img.convert("L")
    if img.width > largeur:
        img = img.resize((largeur, round(img.height * largeur / img.width)),
                         Image.LANCZOS)
    img = img.point(lambda v: 0 if v < 128 else 255)
    return _raster(_centrer_512(img))

_LOGOS: dict = {}

def _logo(nom: str) -> bytes | None:
    """Logo binarisé, mis en cache pour la largeur de rouleau courante."""
    if (nom, WIDTH) not in _LOGOS:
        _LOGOS[(nom, WIDTH)] = _charger_logo(nom, largeur=min(360, WIDTH - 24))
    return _LOGOS[(nom, WIDTH)]

# --- QR code (la TM-T88II n'a PAS de QR natif -> rendu Python en raster) ----
def _qr(data: str) -> bytes:
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M,
                      box_size=9, border=2)
    q.add_data(data)
    q.make(fit=True)
    img = q.make_image(fill_color="black", back_color="white").convert("L")
    if img.width > 400:
        img = img.resize((400, 400), Image.NEAREST)
    return _raster(_centrer_512(img))

def _echapper_wifi(s: str) -> str:
    """Échappement des caractères spéciaux du format WIFI: (norme QR)."""
    for c in "\\;,:\"":
        s = s.replace(c, "\\" + c)
    return s

# =============================================================================
# MOTEUR DE RENDU DE TEMPLATES (.tpl)
# =============================================================================
TPL_DIR = Path(os.environ.get("TPL_DIR", Path(__file__).parent / "tpl"))

def _sizes() -> dict:
    return {"normal": (NORMAL, COLS), "double": (DOUBLE, COLS // 2), "big": (BIG, COLS // 3)}

class _Vars(dict):
    """Substitution tolérante : une variable inconnue devient ''."""
    def __missing__(self, k): return ""

def _text_ligne(s: str, cols: int) -> bytes:
    """Ligne de texte avec wrap + mini-markdown *gras*."""
    out = bytearray()
    for seg in textwrap.wrap(s, cols) or [""]:
        gras = False
        for part in seg.split("*"):
            out += txt(part)
            gras = not gras
            out += BOLD_ON if gras else BOLD_OFF
        out += BOLD_OFF + b"\n"
    return bytes(out)

def render_ticket(nom_tpl: str, variables: dict) -> bytes:
    """Lit tpl/<nom>.tpl et le compile en flux ESC/POS.
    Relu à chaque appel : éditer le fichier suffit, aucun redémarrage."""
    chemin = TPL_DIR / f"{nom_tpl}.tpl"
    if not chemin.exists():
        raise FileNotFoundError(f"Template introuvable : {chemin}")

    now = datetime.datetime.now()
    v = _Vars(variables)
    v.setdefault("date", now.strftime("%d/%m/%Y"))
    v.setdefault("heure", now.strftime("%H:%M:%S"))
    # Variantes échappées pour insertion dans un QR WIFI:
    for k in ("ssid", "password"):
        v[f"{k}_qr"] = _echapper_wifi(str(v.get(k, "")))

    doc, cols = bytearray(INIT + CP858), COLS
    for brute in chemin.read_text(encoding="utf-8").splitlines():
        ligne = brute.strip()
        if not ligne or ligne.startswith("#"):
            continue
        # Préfixe conditionnel : "?var directive ..." -> saut si var vide
        if ligne.startswith("?"):
            cond, _, reste = ligne[1:].partition(" ")
            if not str(v.get(cond, "")).strip():
                continue
            ligne = reste.strip()

        directive, _, arg = ligne.partition(" ")
        arg = arg.format_map(v)

        if   directive == "text":    doc += _text_ligne(arg, cols)
        elif directive == "logo":
            doc += (_logo(arg) or b"") + b"\n" if _logo(arg) else \
                   INVERSE_ON + txt(f"  {arg.upper()}  ") + b"\n" + INVERSE_OFF
        elif directive == "qr":      doc += _qr(arg) + b"\n"
        elif directive == "align":   doc += ALIGN_C if arg == "center" else ALIGN_L
        elif directive == "size":    code, cols = _sizes().get(arg, _sizes()["normal"]); doc += code
        elif directive == "bold":    doc += BOLD_ON if arg == "on" else BOLD_OFF
        elif directive == "inverse": doc += INVERSE_ON if arg == "on" else INVERSE_OFF
        elif directive == "line":    doc += txt("-" * cols) + b"\n"
        elif directive == "feed":    doc += b"\n" * max(1, int(arg or 1))
        elif directive == "cut":     doc += FEED_CUT
        else:
            raise ValueError(f"Directive inconnue dans {nom_tpl}.tpl : '{directive}'")
    return bytes(doc)

# =============================================================================
# API PUBLIQUE (signatures inchangées pour app.py)
# =============================================================================
def ticket_log(titre: str, texte: str) -> None:
    imprimante()
    envoyer(render_ticket("log", {"title": titre, "text": texte}))

def ticket_wifi(ssid: str = "", voucher: str = "", password: str = "",
                validite: str = "", note: str = "") -> None:
    import imprimantes
    imprimante()
    ssid = ssid or imprimantes.charger().get("wifi_ssid", "")
    envoyer(render_ticket("wifi", {
        "ssid": ssid, "voucher": voucher, "password": password,
        "validite": validite, "note": note}))
