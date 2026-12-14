# -*- coding: utf-8 -*-
"""Imprimantes : modèles, configuration, encodage et envoi.

Toute la configuration vit dans DATA_DIR/config.json et s'édite depuis la page
Réglages. Chaque imprimante a :
  - un rôle : « ticket » (rouleau, ESC/POS), « etiquette » (format fixe) ou
    « page » (imprimante classique A4/Letter, jet d'encre ou laser, via CUPS) ;
  - un langage : escpos | zpl | epl2 | tspl | cups (pilote CUPS installé) ;
  - une adresse (URI CUPS) : usb://…, serial:/dev/ttyUSB0?baud=…, socket://ip:9100…

Envoi : les ports série sont pilotés en direct (handshake DTR/DSR fiable sur
CH340), tout le reste passe par une file CUPS créée automatiquement, qui peut
aussi être partagée en AirPrint (filtre générique `papillote-filtre`)."""
from __future__ import annotations
import glob, io, json, logging, os, re, socket, subprocess, tempfile, threading
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote

from PIL import Image, ImageOps

log = logging.getLogger("imprimantes")
DATA = Path(os.environ.get("DATA_DIR", "/data"))
CONFIG = DATA / "config.json"
PPD_DIR = Path(os.environ.get("PAPILLOTE_PPD_DIR", "/tmp/papillote-ppd"))
_LOCK = threading.Lock()

# ════════════════════════════════════════════════════════════ modèles
MODELES = {
    "escpos-80": {"nom": "Ticket 80 mm, ESC/POS (576 points)", "role": "ticket", "langage": "escpos",
                  "largeur_px": 576, "dpi": 203,
                  "aide": "Epson TM-T20/T88V/m30, Xprinter, Munbyn, Rongta, Star en mode ESC/POS…",
                  "mots": ["tm-t20", "tm-m30", "tm-t88v", "tm-t88vi", "xprinter", "xp-80", "pos-80", "pos80",
                           "receipt", "thermal", "rongta", "munbyn ITPP"]},
    "escpos-80-512": {"nom": "Ticket 80 mm, ESC/POS (512 points, Epson TM-T88II/III/IV)", "role": "ticket",
                      "langage": "escpos", "largeur_px": 512, "dpi": 180,
                      "aide": "Anciennes Epson TM-T88 (72 mm imprimables à 180 dpi).",
                      "mots": ["tm-t88ii", "tm-t88iii", "tm-t88iv", "tm-t88"]},
    "escpos-58": {"nom": "Ticket 58 mm, ESC/POS (384 points)", "role": "ticket", "langage": "escpos",
                  "largeur_px": 384, "dpi": 203,
                  "aide": "Petites imprimantes 58 mm, Bluetooth ou USB (Goojprt, Xprinter XP-58…).",
                  "mots": ["58", "pos-58", "pos58", "xp-58", "goojprt", "mtp"]},
    "zpl-203": {"nom": "Étiquettes Zebra ZPL 203 dpi", "role": "etiquette", "langage": "zpl", "dpi": 203,
                "largeur_mm": 101.6, "hauteur_mm": 152.4,
                "aide": "Zebra GK420d, GX420d, ZD220, ZD420, ZD421, LP2844-Z, TLP2844-Z…",
                "mots": ["zebra", "zd", "gk420", "gx420", "zpl", "2844-z"]},
    "zpl-300": {"nom": "Étiquettes Zebra ZPL 300 dpi", "role": "etiquette", "langage": "zpl", "dpi": 300,
                "largeur_mm": 101.6, "hauteur_mm": 152.4,
                "aide": "Zebra GX430t, ZD421 300 dpi, ZT230 300 dpi…", "mots": ["300dpi", "gx430"]},
    "epl2-203": {"nom": "Étiquettes Zebra EPL2 203 dpi (LP2844, TLP2844)", "role": "etiquette",
                 "langage": "epl2", "dpi": 203, "largeur_mm": 101.6, "hauteur_mm": 152.4,
                 "aide": "Zebra LP2844 et TLP2844 d'origine (EPL2).", "mots": ["lp2844", "tlp2844", "epl"]},
    "tspl-203": {"nom": "Étiquettes TSPL 203 dpi", "role": "etiquette", "langage": "tspl", "dpi": 203,
                 "largeur_mm": 101.6, "hauteur_mm": 152.4,
                 "aide": "Munbyn, iDPRT, Xprinter XP-420B/470B, HPRT, Jadens, Phomemo PM-241, TSC…",
                 "mots": ["tsc", "tspl", "munbyn", "idprt", "xp-420", "xp-470", "hprt", "jadens", "phomemo", "beeprt"]},
    "cups": {"nom": "Autre imprimante (pilote CUPS : Dymo, Brother QL, laser…)", "role": "etiquette",
             "langage": "cups", "dpi": 300, "largeur_mm": 62, "hauteur_mm": 100,
             "aide": "Utilise un pilote CUPS installé dans l'image (Dymo, Brother P-touch/QL, Gutenprint…).",
             "mots": ["dymo", "brother", "ql-", "labelwriter"]},
}

# Imprimantes classiques (bureau) : PDF envoyé à CUPS, pilote IPP Everywhere
# (imprimantes AirPrint/réseau récentes) ou pilote installé.
_MOTS_PAGE = ["laserjet", "deskjet", "officejet", "envy", "pixma", "maxify", "ecotank", "workforce",
              "expression", "mfc-", "dcp-", "hl-l", "imagerunner", "i-sensys", "xerox", "lexmark",
              "kyocera", "ricoh", "samsung", "color laser", "inkjet", "ipp://", "ipps://", "dnssd://"]
MODELES["page-a4"] = {"nom": "Imprimante classique A4 (jet d'encre, laser)", "role": "page",
                      "langage": "cups", "dpi": 300, "largeur_mm": 210, "hauteur_mm": 297,
                      "aide": "Toute imprimante de bureau : HP, Canon, Epson, Brother… Les modèles "
                              "réseau récents (AirPrint, IPP Everywhere) fonctionnent sans pilote.",
                      "mots": _MOTS_PAGE}
MODELES["page-letter"] = {"nom": "Imprimante classique US Letter", "role": "page", "langage": "cups",
                          "dpi": 300, "largeur_mm": 215.9, "hauteur_mm": 279.4,
                          "aide": "Comme A4, pour le papier US Letter.", "mots": []}

ROLES = ("ticket", "etiquette", "page")
MODULES = ("photos", "jeux")             # fonctions facultatives, désactivées par défaut

LANGAGES = {"escpos": "ESC/POS", "zpl": "ZPL", "epl2": "EPL2", "tspl": "TSPL", "cups": "Pilote CUPS"}

CODEPAGES = {  # clé -> (encodage Python, n de ESC t n)
    "cp858": ("cp858", 19), "cp850": ("cp850", 2), "cp437": ("cp437", 0),
    "cp1252": ("cp1252", 16), "cp863": ("cp863", 4),
}

DEFAUT = {"imprimantes": [], "ticket": "", "etiquette": "", "page": "",
          "meteo_ville": "Paris", "marmiton_sync_heures": 0,
          "bienvenue": False, "cache_vignettes_mo": 1024,
          "verifier_majs": True, "maj_ignoree": "",
          "modules": {"photos": False, "jeux": False},
          "programmes": [], "fuseau": os.environ.get("TZ") or "Europe/Paris"}


# ════════════════════════════════════════════════════════════ configuration
def _slug(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "-", s.encode("ascii", "ignore").decode()).strip("-")
    return (s or "imprimante")[:40]


def charger() -> dict:
    try:
        c = json.loads(CONFIG.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        c = {}
    # Ancien réglage global « AirPrint désactivé » : reporté sur chaque imprimante
    if c.get("airprint") is False:
        for p in c.get("imprimantes", []):
            p["airprint"] = False
    c.pop("airprint", None)
    c.pop("wifi_ssid", None)
    # Avant les modules : une installation existante garde ses onglets Images
    # et Autres ; une nouvelle installation démarre sans (activables ensuite).
    on = c.pop("onglets", None)
    if "modules" not in c and c:
        on = on or {}
        c["modules"] = {"photos": on.get("images", True) is not False,
                        "jeux": on.get("autres", True) is not False}
    c["modules"] = {m: bool((c.get("modules") or {}).get(m, False)) for m in MODULES}
    return {**DEFAUT, **c}


def enregistrer(c: dict) -> dict:
    DATA.mkdir(parents=True, exist_ok=True)
    c = {**DEFAUT, **c}
    c.pop("onglets", None)
    c["modules"] = {m: bool((c.get("modules") or {}).get(m, False)) for m in MODULES}
    # Normalisation des imprimantes
    vus, imps = set(), []
    for p in c.get("imprimantes", []):
        p = normaliser(p)
        base, i = p["id"], 2
        while p["id"] in vus:
            p["id"] = f"{base}-{i}"; i += 1
        vus.add(p["id"])
        imps.append(p)
    c["imprimantes"] = imps
    for role in ROLES:
        if c.get(role) not in vus:
            c[role] = next((p["id"] for p in imps if p["role"] == role), "")
    tmp = CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(c, ensure_ascii=False, indent=1))
    os.chmod(tmp, 0o644)            # lu par le filtre CUPS (utilisateur lp)
    tmp.replace(CONFIG)
    return c


def normaliser(p: dict) -> dict:
    m = MODELES.get(p.get("modele", ""), {})
    out = {
        "id": p.get("id") or _slug(p.get("nom") or m.get("nom", "imprimante")),
        "nom": (p.get("nom") or m.get("nom", "Imprimante")).strip(),
        "modele": p.get("modele", ""),
        "role": p.get("role") if p.get("role") in ROLES else m.get("role", "ticket"),
        "langage": p.get("langage") or m.get("langage", "escpos"),
        "uri": (p.get("uri") or "").strip(),
        "dpi": int(p.get("dpi") or m.get("dpi", 203)),
        "largeur_px": int(p.get("largeur_px") or m.get("largeur_px", 576)),
        "largeur_mm": float(p.get("largeur_mm") or m.get("largeur_mm", 101.6)),
        "hauteur_mm": float(p.get("hauteur_mm") or m.get("hauteur_mm", 152.4)),
        "codepage": p.get("codepage") if p.get("codepage") in CODEPAGES else "cp858",
        "coupe": bool(p.get("coupe", True)),
        "densite": int(p.get("densite", 12) or 0),
        "vitesse": int(p.get("vitesse", 2) or 0),
        "pilote": (p.get("pilote") or "").strip(),
        "airprint": bool(p.get("airprint", m.get("role") != "page")),
    }
    if out["role"] == "page":
        out["langage"] = "cups"         # une imprimante de bureau reçoit du PDF
    out["id"] = _slug(out["id"])
    out["largeur_px"] -= out["largeur_px"] % 8
    return out


def liste() -> list[dict]:
    return charger()["imprimantes"]


def obtenir(pid: str | None) -> dict | None:
    return next((p for p in liste() if p["id"] == pid), None)


def par_role(role: str) -> dict | None:
    c = charger()
    return obtenir(c.get(role)) or next((p for p in c["imprimantes"] if p["role"] == role), None)


def dimensions(p: dict) -> tuple[int, int]:
    """Taille d'image cible en points (largeur multiple de 8)."""
    if p["role"] == "ticket":
        w = p["largeur_px"]
        return w, round(w * 1.5)
    w = round(p["largeur_mm"] * p["dpi"] / 25.4)
    h = round(p["hauteur_mm"] * p["dpi"] / 25.4)
    return w - w % 8, h


def resume(p: dict) -> str:
    if p["role"] == "page":
        fmt = "A4" if abs(p["largeur_mm"] - 210) < 1 else "Letter" if abs(p["largeur_mm"] - 215.9) < 1 \
            else f"{p['largeur_mm']:g}×{p['hauteur_mm']:g} mm"
        return f"Imprimante classique · {fmt} · {'pilote ' + p['pilote'] if p['pilote'] else 'sans pilote (IPP Everywhere)'}"
    if p["role"] == "ticket":
        return f"{LANGAGES[p['langage']]} · rouleau {p['largeur_px']} points"
    return f"{LANGAGES[p['langage']]} · {p['largeur_mm']:g}×{p['hauteur_mm']:g} mm · {p['dpi']} dpi"


# ════════════════════════════════════════════════════════════ encodage
def _bits(img: Image.Image, w: int, h: int | None = None, noir_1: bool = True) -> tuple[bytes, int, int]:
    """Image -> octets 1-bit, largeur w (multiple de 8). noir_1 : bit 1 = noir."""
    img = img.convert("L")
    if img.width != w:
        img = img.resize((w, max(1, round(img.height * w / img.width))), Image.LANCZOS)
    if h and img.height != h:
        fond = Image.new("L", (w, h), 255)
        fond.paste(img.crop((0, 0, w, min(h, img.height))), (0, 0))
        img = fond
    b = img.convert("1")                         # PIL : 1 = blanc
    if noir_1:
        b = ImageOps.invert(b.convert("L")).convert("1", dither=Image.Dither.NONE)
    return b.tobytes(), w // 8, b.height


def escpos_raster(img: Image.Image, w: int) -> bytes:
    data, bpr, h = _bits(img, w)
    out = bytearray()
    for y in range(0, h, 256):                   # bandes de 256 lignes (buffer)
        n = min(256, h - y)
        out += b"\x1dv0\x00" + bytes([bpr & 0xFF, bpr >> 8, n & 0xFF, n >> 8])
        out += data[y * bpr:(y + n) * bpr]
    return bytes(out)


def coupe(p: dict) -> bytes:
    return b"\x1bd\x05" + (b"\x1dVB\x00" if p.get("coupe", True) else b"")


def encoder_image(p: dict, img: Image.Image) -> bytes:
    """Image (déjà tramée ou non) -> flux natif de l'imprimante."""
    lang = p["langage"]
    if lang == "escpos":
        return b"\x1b@" + escpos_raster(img, p["largeur_px"]) + coupe(p)
    w, h = dimensions(p)
    if img.size != (w, h):
        img = ImageOps.pad(img.convert("L"), (w, h), color=255)
    if lang == "zpl":
        data, bpr, h = _bits(img, w, h, noir_1=True)
        dens = max(0, min(30, p["densite"] * 2))
        return (f"^XA~SD{dens:02d}^PR{max(1, p['vitesse'])}^PW{w}^LL{h}^LH0,0^FO0,0"
                f"^GFA,{len(data)},{len(data)},{bpr},{data.hex().upper()}^FS^XZ\n").encode()
    if lang == "epl2":
        data, bpr, h = _bits(img, w, h, noir_1=False)
        head = (f"\r\nN\r\nq{w}\r\nQ{h},24\r\nS{max(1, p['vitesse'])}\r\n"
                f"D{max(0, min(15, p['densite']))}\r\n").encode()
        return head + f"GW0,0,{bpr},{h},".encode() + data + b"\r\nP1\r\n"
    if lang == "tspl":
        data, bpr, h = _bits(img, w, h, noir_1=False)
        head = (f"SIZE {p['largeur_mm']:g} mm,{p['hauteur_mm']:g} mm\r\nGAP 2 mm,0 mm\r\n"
                f"DIRECTION 1\r\nDENSITY {max(0, min(15, p['densite']))}\r\n"
                f"SPEED {max(1, p['vitesse'])}\r\nCLS\r\n").encode()
        return head + f"BITMAP 0,0,{bpr},{h},0,".encode() + data + b"\r\nPRINT 1,1\r\n"
    raise ValueError(f"Langage sans encodage brut : {lang}")


# ════════════════════════════════════════════════════════════ envoi
def _serie_params(uri: str) -> tuple[str, int, str]:
    u = urlparse(uri)
    chemin = unquote(u.path or uri.split(":", 1)[1].split("?")[0])
    q = {}
    for kv in (u.query or "").replace("+", "&").split("&"):
        if "=" in kv:
            k, v = kv.split("=", 1); q[k] = v
    return chemin, int(q.get("baud", 19200)), q.get("flow", "dtrdsr")


def file_cups(p: dict) -> str:
    return p["id"]


def envoyer(p: dict, data: bytes, titre: str = "Papillote") -> str:
    uri = p["uri"]
    if not uri:
        raise ValueError(f"Aucune adresse pour « {p['nom']} » : réglez-la dans ⚙️ Réglages")
    if uri.startswith("serial:"):
        import tickets
        port, baud, _ = _serie_params(uri)
        tickets.envoyer_serie(data, port=port, baud=baud)
        return "envoyé en direct (série)"
    r = subprocess.run(["lp", "-d", file_cups(p), "-t", titre, "-o", "raw"],
                       input=data, capture_output=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode(errors="replace").strip() or "Échec de l'envoi à CUPS")
    m = re.search(r"request id is (\S+)", r.stdout.decode())
    return m.group(1) if m else "envoyé"


def imprimer_pdf(p: dict, pdf: bytes, titre: str = "Papillote", copies: int = 1) -> str:
    """Document PDF vers une imprimante classique (ou tout pilote CUPS)."""
    if not p["uri"]:
        raise ValueError(f"Aucune adresse pour « {p['nom']} » : réglez-la dans ⚙️ Réglages")
    if p["langage"] != "cups":
        raise ValueError(f"« {p['nom']} » n'imprime pas de documents A4")
    args = ["lp", "-d", file_cups(p), "-t", titre, "-n", str(max(1, min(20, copies)))]
    if p["role"] == "page":
        args += ["-o", "media=" + ("Letter" if abs(p["largeur_mm"] - 215.9) < 1 else "A4"),
                 "-o", "fit-to-page"]
    r = subprocess.run(args, input=pdf, capture_output=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode(errors="replace").strip() or "Échec de l'envoi à CUPS")
    m = re.search(r"request id is (\S+)", r.stdout.decode())
    return m.group(1) if m else "envoyé"


def imprimer_image(p: dict, img: Image.Image, titre: str = "Papillote") -> str:
    if p["langage"] == "cups":
        buf = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        # Une imprimante classique garde les couleurs ; les autres reçoivent du gris
        img = img.convert("RGB") if p["role"] == "page" else img.convert("L")
        img.save(buf, "PNG", dpi=(p["dpi"], p["dpi"]))
        buf.close()
        try:
            r = subprocess.run(["lp", "-d", file_cups(p), "-t", titre, "-o", "fit-to-page",
                                buf.name], capture_output=True, timeout=120)
        finally:
            os.unlink(buf.name)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.decode(errors="replace").strip())
        return "envoyé au pilote CUPS"
    return envoyer(p, encoder_image(p, img), titre)


# ════════════════════════════════════════════════════════════ CUPS / AirPrint
def _ppd(p: dict) -> str:
    if p["role"] == "ticket":
        wpt = round(p["largeur_px"] / p["dpi"] * 72)
        tailles = [(f"Roll{h}", f"Ticket {h} mm", wpt, round(h / 25.4 * 72)) for h in (100, 200, 300)]
    else:
        tailles = [("Label", f"Étiquette {p['largeur_mm']:g}x{p['hauteur_mm']:g} mm",
                    round(p["largeur_mm"] / 25.4 * 72), round(p["hauteur_mm"] / 25.4 * 72))]
    d = tailles[0][0]
    L = ['*PPD-Adobe: "4.3"', '*FormatVersion: "4.3"', '*FileVersion: "1.0"',
         '*LanguageVersion: English', '*LanguageEncoding: ISOLatin1',
         '*PCFileName: "PAPILLOT.PPD"', '*Manufacturer: "Papillote"',
         f'*Product: "({p["nom"]})"', f'*ModelName: "Papillote {LANGAGES[p["langage"]]}"',
         f'*ShortNickName: "Papillote {LANGAGES[p["langage"]]}"',
         f'*NickName: "Papillote {LANGAGES[p["langage"]]}"', '*PSVersion: "(3010.000) 0"',
         '*LanguageLevel: "3"', '*ColorDevice: False', '*DefaultColorSpace: Gray',
         '*FileSystem: False', '*Throughput: "1"', '*cupsVersion: 2.0', '*cupsManualCopies: True',
         '*cupsModelNumber: 0', '*cupsFilter: "application/pdf 0 papillote-filtre"',
         f'*DefaultResolution: {p["dpi"]}dpi']
    for opt in ("PageSize", "PageRegion"):
        L += [f'*OpenUI *{opt}: PickOne', f'*OrderDependency: 10 AnySetup *{opt}', f'*Default{opt}: {d}']
        L += [f'*{opt} {k}/{t}: "<</PageSize[{w} {h}]>>setpagedevice"' for k, t, w, h in tailles]
        L += [f'*CloseUI: *{opt}']
    L += [f'*DefaultImageableArea: {d}'] + [f'*ImageableArea {k}: "0 0 {w} {h}"' for k, _, w, h in tailles]
    L += [f'*DefaultPaperDimension: {d}'] + [f'*PaperDimension {k}: "{w} {h}"' for k, _, w, h in tailles]
    return "\n".join(L) + "\n"


def _cmd(*a, timeout=30) -> subprocess.CompletedProcess:
    return subprocess.run(list(a), capture_output=True, text=True, timeout=timeout)


def appliquer_cups() -> list[str]:
    """Crée / met à jour une file CUPS par imprimante, supprime les anciennes."""
    if os.environ.get("PAPILLOTE_CUPS", "1") != "1":
        return []                                 # développement sans CUPS
    c = charger()
    msgs = []
    try:
        existantes = {l.split()[1] for l in _cmd("lpstat", "-p").stdout.splitlines()
                      if l.startswith("printer ")}
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ["CUPS indisponible : files non créées"]
    voulues = set()
    PPD_DIR.mkdir(parents=True, exist_ok=True)
    for p in c["imprimantes"]:
        if not p["uri"]:
            continue
        q = file_cups(p)
        voulues.add(q)
        args = ["lpadmin", "-p", q, "-E", "-v", p["uri"], "-D", p["nom"],
                "-L", "Papillote", "-o", "printer-error-policy=retry-job",
                "-o", f"printer-is-shared={'true' if p['airprint'] else 'false'}"]
        if p["langage"] == "cups":
            args += ["-m", p["pilote"] or "everywhere"]
            if p["role"] == "page":
                args += ["-o", "media-default=" + ("na_letter_8.5x11in" if abs(p["largeur_mm"] - 215.9) < 1
                                                   else "iso_a4_210x297mm")]
        else:
            ppd = PPD_DIR / f"{q}.ppd"
            ppd.write_text(_ppd(p), encoding="latin-1", errors="replace")
            args += ["-P", str(ppd)]
        r = _cmd(*args, timeout=60)
        msgs.append(f"{p['nom']} : " + ("file CUPS prête" if r.returncode == 0
                                         else "erreur CUPS " + (r.stderr or r.stdout).strip()))
    for q in existantes - voulues:
        info = _cmd("lpstat", "-l", "-p", q).stdout
        if "Papillote" in info:                  # ne touche qu'à nos propres files
            _cmd("lpadmin", "-x", q)
    # AirPrint se règle imprimante par imprimante ; le partage CUPS suit
    partage = any(p["airprint"] and p["uri"] for p in c["imprimantes"])
    _cmd("cupsctl", f"--{'' if partage else 'no-'}share-printers")
    return msgs


def detecter() -> list[dict]:
    """Imprimantes visibles : USB, série, réseau (via les backends CUPS)."""
    trouvees, vues = [], set()
    try:
        sortie = _cmd("lpinfo", "-l", "-v", timeout=25).stdout
    except (FileNotFoundError, subprocess.TimeoutExpired):
        sortie = ""
    bloc: dict = {}
    for l in sortie.splitlines() + ["Device: uri = "]:
        if l.startswith("Device:"):
            u = bloc.get("uri", "")
            utile = bool(re.match(r"^[a-z]+:.+", u)) and not re.match(r"^[a-z]+:/*$", u)
            if u.startswith("serial:/dev/ttyS"):           # ports série de la carte mère
                utile = False
            if u.startswith("serial:") and bloc.get("info", "").lower() in ("", "unknown") or \
                    re.match(r"serial port #\d+", bloc.get("info", ""), re.I):
                bloc["info"] = "Port série " + u.split(":", 1)[1].split("?")[0]
            if utile and bloc.get("classe") in ("direct", "serial", "network") \
                    and u not in vues and "papillote" not in (bloc.get("info", "") + u).lower():
                vues.add(u)
                trouvees.append({"uri": u, "type": bloc.get("classe", ""),
                                 "nom": bloc.get("make-and-model") or bloc.get("info") or u})
            bloc = {"uri": l.split("=", 1)[1].strip() if "=" in l else ""}
        else:
            k, _, v = l.strip().partition(" = ")
            bloc[{"class": "classe"}.get(k, k)] = v.strip()
    for dev in sorted(glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*")):
        u = f"serial:{dev}?baud=19200+bits=8+parity=none+flow=dtrdsr"
        if not any(t["uri"].startswith(f"serial:{dev}") for t in trouvees):
            trouvees.append({"uri": u, "nom": f"Port série {dev}", "type": "serial"})
    for t in trouvees:
        t["modele"] = deviner_modele(t["nom"] + " " + t["uri"])
    return trouvees


def deviner_modele(texte: str) -> str:
    t = texte.lower().replace("%20", " ")
    meilleur, score = "", 0
    for mid, m in MODELES.items():
        for mot in m["mots"]:
            if mot.lower() in t and len(mot) > score:
                meilleur, score = mid, len(mot)
    return meilleur


def pilotes(recherche: str) -> list[dict]:
    if len(recherche.strip()) < 2:
        return []
    try:
        lignes = _cmd("lpinfo", "-m", timeout=40).stdout.splitlines()
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return []
    mots = recherche.lower().split()
    out = []
    for l in lignes:
        ppd, _, nom = l.partition(" ")
        if all(m in l.lower() for m in mots):
            out.append({"ppd": ppd, "nom": nom})
    return out[:60]


def page_test(p: dict) -> str:
    """Petite image de test adaptée au format de l'imprimante."""
    from PIL import ImageDraw, ImageFont
    if p["role"] == "page":
        import documents
        return imprimer_pdf(p, documents.page_test(p["nom"], resume(p)), "Page de test")
    w, h = dimensions(p)
    if p["role"] == "ticket":
        h = 260
    img = Image.new("L", (w, h), 255)
    d = ImageDraw.Draw(img)
    try:
        f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", max(18, w // 14))
        f2 = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", max(14, w // 24))
    except OSError:
        f = f2 = ImageFont.load_default()
    d.rectangle((2, 2, w - 3, h - 3), outline=0, width=4)
    d.text((w // 2, h // 2 - w // 14), "Papillote", font=f, fill=0, anchor="mm")
    d.text((w // 2, h // 2 + w // 24), p["nom"], font=f2, fill=0, anchor="mm")
    d.text((w // 2, h // 2 + w // 10), resume(p), font=f2, fill=0, anchor="mm")
    for i in range(0, w, 16):
        d.line((i, h - 30, i + 8, h - 30), fill=0, width=6)
    return imprimer_image(p, img, "Page de test")
