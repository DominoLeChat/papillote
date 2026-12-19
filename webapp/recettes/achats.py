# -*- coding: utf-8 -*-
"""Dernières courses -> frigo.

Les drives n'ont pas d'API, mais chaque commande laisse une trace lisible :
- le détail de la commande sur le site (on le copie-colle),
- la facture PDF ou l'e-mail de confirmation (on le dépose),
- ou, en automatique, la boîte mail : Papillote relève les e-mails
  d'Intermarché, Leclerc et Auchan (IMAP, mot de passe d'application) et
  range les produits alimentaires reconnus au frigo.

Une ligne compte si elle contient un produit connu de la liste de courses
(lait, tomate, poulet…) ; les totaux, adresses, frais et produits ménagers
sont ignorés."""
from __future__ import annotations
import datetime as dt, email, email.policy, email.utils, html as htmlmod, imaplib, json, logging, re, subprocess, \
    tempfile, threading, time
from pathlib import Path

from . import db, courses, suggestions as S

log = logging.getLogger("recettes.achats")

EXPEDITEURS = {"intermarche": "Intermarché", "leclerc": "Leclerc", "auchan": "Auchan"}
_SUJET = re.compile(r"command|factur|retrait|r[ée]cap|pr[ée]par|pr[êe]te|livr|ticket|achat", re.I)
_BRUIT = re.compile(r"\b(total|sous-total|tva|frais|livraison|retrait|adresse|commande n|n° de commande|"
                    r"paiement|carte|remise|avantage|cagnotte|fid[ée]lit[ée]|bon d'achat|coupon|http|www\.|"
                    r"cr[ée]neau|magasin|horaire|siret|rcs|capital|conditions|merci|bonjour|client|"
                    r"consigne|sac|économis|prix au kg|prix au litre|remboursement|désabonn|unsubscribe)\b", re.I)
_PRIX = re.compile(r"(?:\d+[.,]\d{2}\s*(?:€|eur)?|€\s*\d+[.,]\d{2})", re.I)
_EXCLUS_RAYONS = {"Maison"}
# Mots qui trahissent un produit non alimentaire ou un arôme (« chips saveur poulet »)
_PAS_ALIMENT = re.compile(r"\b(saveur|parfum|ar[ôo]me|go[uû]t|shampo|gel douche|lessive|liquide vaisselle|"
                          r"croquettes? (?:pour|chat|chien)|p[âa]t[ée]e pour|litière|dentifrice|savon|"
                          r"d[ée]odorant|essuie|papier toilette|mouchoir|couche)\b", re.I)


# ════════════════════════════════════════════════════════════ lecture
def texte_html(h: str) -> str:
    h = re.sub(r"(?is)<(script|style|head).*?</\1>", " ", h)
    h = re.sub(r"(?i)<br\s*/?>|</(?:p|div|tr|li|h\d|table)>", "\n", h)
    h = re.sub(r"(?i)</t[dh]>", " \t ", h)
    return htmlmod.unescape(re.sub(r"<[^>]+>", " ", h))


def texte_pdf(donnees: bytes) -> str:
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(donnees)
        f.flush()
        try:
            r = subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, timeout=60)
        except FileNotFoundError:
            raise ValueError("Lecture des PDF indisponible (poppler-utils absent)")
        return r.stdout.decode("utf-8", "replace")


def texte_mail(msg: email.message.Message) -> str:
    """Corps lisible d'un e-mail, pièces jointes PDF comprises."""
    morceaux, html = [], []
    for part in msg.walk():
        ct = part.get_content_type()
        nom = (part.get_filename() or "").lower()
        try:
            if ct == "application/pdf" or nom.endswith(".pdf"):
                morceaux.append(texte_pdf(part.get_payload(decode=True) or b""))
            elif ct == "text/plain" and not part.get_filename():
                morceaux.append(part.get_content())
            elif ct == "text/html" and not part.get_filename():
                html.append(texte_html(part.get_content()))
        except Exception as exc:                      # une partie illisible n'empêche pas le reste
            log.debug("partie ignorée : %s", exc)
    # le HTML est souvent plus complet que la version texte : on garde le plus long
    corps = max(["\n".join(m for m in morceaux if m)] + html, key=len) if (morceaux or html) else ""
    pdfs = [m for m in morceaux if m and m not in corps]
    return "\n".join([corps, *pdfs])


def texte_fichier(nom: str, donnees: bytes) -> str:
    nom = (nom or "").lower()
    if nom.endswith(".pdf") or donnees[:5] == b"%PDF-":
        return texte_pdf(donnees)
    if nom.endswith(".eml") or re.match(rb"(?i)(received|return-path|from|delivered-to|mime-version):", donnees[:200]):
        return texte_mail(email.message_from_bytes(donnees, policy=email.policy.default))
    t = donnees.decode("utf-8", "replace")
    return texte_html(t) if re.search(r"(?i)<(html|table|div|body)\b", t) else t


def lire(texte: str) -> list[dict]:
    """Produits alimentaires reconnus dans un texte de commande, sans doublon.
    [{produit, texte (libellé), ligne (d'origine), rayon}]"""
    out, vus = [], set()
    for ligne in re.split(r"[\n\t]+|\s{3,}", texte or ""):
        l = re.sub(r"\s+", " ", ligne).strip(" -•*|:;")
        if not (3 <= len(l) <= 140) or _BRUIT.search(l) or _PAS_ALIMENT.search(l):
            continue
        l = _PRIX.sub(" ", l)
        l = re.sub(r"^\s*(?:x\s*)?\d+\s*(?:x|×)?\s+", "", l)          # « 2 x Lait… »
        if not re.search(r"[a-zA-Zéèà]{3}", l):
            continue
        m = courses._meilleur(l)
        if not m or m[1] in _EXCLUS_RAYONS:
            continue
        p = S.canon(m[0])
        if p in vus or p in courses._IGNORES:
            continue
        vus.add(p)
        lib = S.libelle(p)
        out.append({"produit": p, "texte": lib[:1].upper() + lib[1:], "ligne": l.strip()[:100], "rayon": m[1]})
    return out


def ranger(produits: list[dict], origine: str = "") -> int:
    """Ajoute au frigo ce qui n'y est pas déjà. Renvoie le nombre d'ajouts."""
    n = 0
    with db._LOCK:
        c = db.conn()
        for x in produits:
            p = (x.get("produit") or S.canon(x.get("texte", ""))).strip()
            t = (x.get("texte") or S.libelle(p)).strip()
            if not p or c.execute("SELECT 1 FROM frigo WHERE produit=?", (p,)).fetchone():
                continue
            c.execute("INSERT INTO frigo (texte, produit, ajoute_le, origine) VALUES (?,?,?,?)",
                      (t[:1].upper() + t[1:], p, int(time.time()), origine[:60]))
            n += 1
        c.commit()
    return n


# ════════════════════════════════════════════════════════════ boîte mail
ETAT = {"en_cours": False, "message": "", "fin": 0}


def reglages_mail(public: bool = False) -> dict:
    try:
        d = json.loads(db.reglage("courses_mail") or "{}")
    except json.JSONDecodeError:
        d = {}
    d = {"serveur": "", "port": 993, "utilisateur": "", "mot_de_passe": "", "dossier": "INBOX",
         "auto": False, "jours": 21, **d}
    if public:
        d["mot_de_passe_defini"] = bool(d.pop("mot_de_passe"))
    return d


def definir_mail(champs: dict) -> dict:
    d = reglages_mail()
    for k in ("serveur", "utilisateur", "dossier"):
        if k in champs:
            d[k] = str(champs[k] or "").strip()
    if not champs.get("serveur") and "@" in d["utilisateur"] and not d["serveur"]:
        d["serveur"] = serveur_pour(d["utilisateur"])
    if champs.get("mot_de_passe"):
        d["mot_de_passe"] = str(champs["mot_de_passe"]).replace(" ", "") if "gmail" in d["serveur"] \
            else str(champs["mot_de_passe"])
    if "auto" in champs:
        d["auto"] = bool(champs["auto"])
    if champs.get("port"):
        d["port"] = int(champs["port"])
    if champs.get("oublier"):
        d = {"serveur": "", "utilisateur": "", "mot_de_passe": "", "auto": False}
    db.definir_reglage("courses_mail", json.dumps(d, ensure_ascii=False))
    return reglages_mail(public=True)


def serveur_pour(adresse: str) -> str:
    dom = adresse.rsplit("@", 1)[-1].lower()
    return {"gmail.com": "imap.gmail.com", "googlemail.com": "imap.gmail.com", "icloud.com": "imap.mail.me.com",
            "me.com": "imap.mail.me.com", "mac.com": "imap.mail.me.com", "outlook.com": "outlook.office365.com",
            "outlook.fr": "outlook.office365.com", "hotmail.com": "outlook.office365.com",
            "hotmail.fr": "outlook.office365.com", "live.fr": "outlook.office365.com",
            "orange.fr": "imap.orange.fr", "wanadoo.fr": "imap.orange.fr", "free.fr": "imap.free.fr",
            "sfr.fr": "imap.sfr.fr", "laposte.net": "imap.laposte.net", "yahoo.fr": "imap.mail.yahoo.com",
            "yahoo.com": "imap.mail.yahoo.com", "gmx.fr": "imap.gmx.net"}.get(dom, f"imap.{dom}")


def _enseigne(expediteur: str) -> str:
    e = expediteur.lower()
    return next((v for k, v in EXPEDITEURS.items() if k in e), "")


def relever(d: dict | None = None) -> dict:
    """Lit les e-mails récents des drives et range leurs produits au frigo."""
    d = d or reglages_mail()
    if not (d.get("serveur") and d.get("utilisateur") and d.get("mot_de_passe")):
        raise ValueError("Renseignez la boîte mail (adresse et mot de passe d'application)")
    try:
        vus = set(json.loads(db.reglage("courses_mail_vus") or "[]"))
    except json.JSONDecodeError:
        vus = set()
    depuis = (dt.date.today() - dt.timedelta(days=int(d.get("jours") or 21))).strftime("%d-%b-%Y")
    commandes, ajoutes = [], 0
    try:
        im = imaplib.IMAP4_SSL(d["serveur"], int(d.get("port") or 993), timeout=30)
    except Exception as exc:
        raise ValueError(f"Serveur {d['serveur']} injoignable : {exc}")
    try:
        try:
            im.login(d["utilisateur"], d["mot_de_passe"])
        except imaplib.IMAP4.error:
            raise ValueError("Connexion refusée : vérifiez l'adresse et utilisez un mot de passe d'application")
        im.select(d.get("dossier") or "INBOX", readonly=True)
        nums = []
        for exp in EXPEDITEURS:
            typ, data = im.search(None, "SINCE", depuis, "FROM", exp)
            if typ == "OK" and data and data[0]:
                nums += data[0].split()
        for num in sorted(set(nums), key=int)[-60:]:
            typ, data = im.fetch(num, "(BODY.PEEK[])")
            if typ != "OK" or not data or not isinstance(data[0], tuple):
                continue
            msg = email.message_from_bytes(data[0][1], policy=email.policy.default)
            mid = str(msg.get("Message-ID") or f"{msg.get('Date')}|{msg.get('Subject')}")
            if mid in vus:
                continue
            vus.add(mid)
            ens = _enseigne(str(msg.get("From") or ""))
            if not ens or not _SUJET.search(str(msg.get("Subject") or "")):
                continue
            produits = lire(texte_mail(msg))
            if not produits:
                continue
            try:
                jour = email.utils.parsedate_to_datetime(msg.get("Date")).strftime("%d/%m")
            except Exception:
                jour = ""
            n = ranger(produits, f"{ens} {jour}".strip())
            ajoutes += n
            commandes.append({"enseigne": ens, "jour": jour, "produits": len(produits), "ajoutes": n})
    finally:
        try:
            im.logout()
        except Exception:
            pass
    db.definir_reglage("courses_mail_vus", json.dumps(sorted(vus)[-800:]))
    db.definir_reglage("courses_mail_dernier", str(int(time.time())))
    return {"commandes": commandes, "ajoutes": ajoutes}


def relever_en_fond() -> dict:
    if ETAT["en_cours"]:
        return ETAT
    ETAT.update(en_cours=True, message="Lecture de la boîte mail…")

    def _travail():
        try:
            r = relever()
            ETAT["message"] = (f"{len(r['commandes'])} commande(s) lue(s), {r['ajoutes']} produit(s) rangé(s) au frigo"
                               if r["commandes"] else "Aucune nouvelle commande dans la boîte mail")
        except Exception as exc:
            ETAT["message"] = f"❌ {exc}"
        finally:
            ETAT.update(en_cours=False, fin=int(time.time()))
    threading.Thread(target=_travail, daemon=True).start()
    return ETAT


def boucle_auto() -> None:
    """Relève la boîte mail toutes les 6 heures si l'option est cochée."""
    def _boucle():
        while True:
            time.sleep(6 * 3600)
            try:
                if reglages_mail().get("auto"):
                    relever_en_fond()
            except Exception:
                log.exception("Relève des courses")
    threading.Thread(target=_boucle, daemon=True).start()
