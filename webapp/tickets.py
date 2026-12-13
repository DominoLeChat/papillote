#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tickets.py — Impression ESC/POS DIRECTE sur Epson TM-T88II (port série).
Contourne totalement CUPS : texte en police native (qualité maximale),
images en raster GS v 0. Verrou fichier pour sérialiser l'accès
au port entre requêtes concurrentes."""
from __future__ import annotations
import os, fcntl, textwrap
from pathlib import Path
import time
import serial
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
