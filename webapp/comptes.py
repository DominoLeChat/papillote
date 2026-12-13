# -*- coding: utf-8 -*-
"""Comptes utilisateurs et connexion.

Papillote n'embarque pas de reverse proxy : on le place derrière celui de son
choix (Cloudflare Tunnel, Caddy, Traefik, Nginx…) ou on l'utilise tel quel
sur le réseau local. La connexion, elle, est gérée ici :

- mots de passe hachés en scrypt (werkzeug), jamais stockés en clair ;
- sessions par jeton aléatoire de 256 bits, seule son empreinte SHA-256 est
  en base ; cookie HttpOnly, SameSite=Lax, Secure dès que la page est servie
  en HTTPS (en-tête X-Forwarded-Proto du proxy) ;
- anti-brute force : blocage temporaire après 5 échecs par compte ou par
  adresse en 15 minutes ;
- requêtes d'écriture refusées si elles viennent d'un autre site (Origin) ;
- jetons d'accès pour les automatisations (Home Assistant, raccourcis iOS),
  à passer dans l'en-tête « Authorization: Bearer … ».

Au tout premier lancement, la page de connexion propose de créer le compte
administrateur."""
from __future__ import annotations
import hashlib, os, re, secrets, sqlite3, threading, time
from pathlib import Path
from werkzeug.security import check_password_hash, generate_password_hash

DATA = Path(os.environ.get("DATA_DIR", "/data"))
DB_PATH = DATA / "comptes.db"
COOKIE = "papillote_session"
DUREE_SESSION = 30 * 86400          # glissante : prolongée à chaque visite
ESSAIS_MAX, FENETRE = 5, 15 * 60    # 5 échecs en 15 min -> blocage 15 min
MDP_MIN = 8

SCHEMA = """
CREATE TABLE IF NOT EXISTS utilisateurs (
  id INTEGER PRIMARY KEY, nom TEXT UNIQUE COLLATE NOCASE NOT NULL, hash TEXT NOT NULL,
  admin INTEGER DEFAULT 0, cree_le REAL, derniere_connexion REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions (
  empreinte TEXT PRIMARY KEY, uid INTEGER NOT NULL REFERENCES utilisateurs(id) ON DELETE CASCADE,
  cree_le REAL, expire REAL, appareil TEXT, ip TEXT);
CREATE TABLE IF NOT EXISTS jetons (
  id INTEGER PRIMARY KEY, uid INTEGER NOT NULL REFERENCES utilisateurs(id) ON DELETE CASCADE,
  nom TEXT, empreinte TEXT UNIQUE, debut TEXT, cree_le REAL, dernier_usage REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS echecs (cle TEXT, t REAL);
CREATE INDEX IF NOT EXISTS echecs_cle ON echecs(cle, t);
"""

_CONN: sqlite3.Connection | None = None
_VERROU = threading.RLock()


class ErreurCompte(ValueError):
    pass


def actif() -> bool:
    """Connexion obligatoire (désactivable uniquement pour le développement)."""
    return os.environ.get("PAPILLOTE_AUTH", "1") != "0"


def conn() -> sqlite3.Connection:
    global _CONN
    if _CONN is None:
        DATA.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(DB_PATH, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)
        _CONN = c
        try:
            os.chmod(DB_PATH, 0o600)
        except OSError:
            pass
    return _CONN


def _sql(req: str, args=(), un=False, ecrire=False):
    with _VERROU:
        cur = conn().execute(req, args)
        res = cur.fetchone() if un else cur.fetchall()
        if ecrire:
            conn().commit()
        return res


def _empreinte(jeton: str) -> str:
    return hashlib.sha256(jeton.encode()).hexdigest()


def _public(u) -> dict | None:
    if u is None:
        return None
    return {"id": u["id"], "nom": u["nom"], "admin": bool(u["admin"]),
            "derniere_connexion": u["derniere_connexion"]}


# ════════════════════════════════════════════════════════════ utilisateurs
def aucun_compte() -> bool:
    return _sql("SELECT COUNT(*) FROM utilisateurs", un=True)[0] == 0


def _verifier(nom: str, mdp: str | None) -> str:
    nom = (nom or "").strip()
    if not re.fullmatch(r"[\w.\- @]{2,40}", nom):
        raise ErreurCompte("Nom : 2 à 40 caractères (lettres, chiffres, espace, . - _ @)")
    if mdp is not None and len(mdp) < MDP_MIN:
        raise ErreurCompte(f"Mot de passe : {MDP_MIN} caractères minimum")
    return nom


def creer(nom: str, mdp: str, admin: bool = False) -> dict:
    nom = _verifier(nom, mdp)
    with _VERROU:
        try:
            cur = conn().execute(
                "INSERT INTO utilisateurs (nom, hash, admin, cree_le) VALUES (?,?,?,?)",
                (nom, generate_password_hash(mdp), int(admin), time.time()))
            conn().commit()
        except sqlite3.IntegrityError:
            raise ErreurCompte("Ce nom est déjà pris")
    return obtenir(cur.lastrowid)


def creer_premier_admin(nom: str, mdp: str) -> dict:
    with _VERROU:                       # pas de course entre deux premiers visiteurs
        if not aucun_compte():
            raise ErreurCompte("Le compte administrateur existe déjà")
        return creer(nom, mdp, admin=True)


def obtenir(uid: int) -> dict | None:
    return _public(_sql("SELECT * FROM utilisateurs WHERE id = ?", (uid,), un=True))


def liste() -> list[dict]:
    return [_public(u) for u in _sql("SELECT * FROM utilisateurs ORDER BY nom")]


def _admins() -> int:
    return _sql("SELECT COUNT(*) FROM utilisateurs WHERE admin = 1", un=True)[0]


def modifier(uid: int, admin: bool | None = None, mdp: str | None = None) -> dict:
    u = obtenir(uid)
    if not u:
        raise ErreurCompte("Compte introuvable")
    with _VERROU:
        if admin is not None and not admin and u["admin"] and _admins() <= 1:
            raise ErreurCompte("Il faut garder au moins un administrateur")
        if admin is not None:
            conn().execute("UPDATE utilisateurs SET admin = ? WHERE id = ?", (int(admin), uid))
        if mdp is not None:
            _verifier(u["nom"], mdp)
            conn().execute("UPDATE utilisateurs SET hash = ? WHERE id = ?",
                           (generate_password_hash(mdp), uid))
            conn().execute("DELETE FROM sessions WHERE uid = ?", (uid,))   # partout déconnecté
        conn().commit()
    return obtenir(uid)


def changer_mdp(uid: int, ancien: str, nouveau: str) -> None:
    u = _sql("SELECT * FROM utilisateurs WHERE id = ?", (uid,), un=True)
    if not u or not check_password_hash(u["hash"], ancien or ""):
        raise ErreurCompte("Mot de passe actuel incorrect")
    modifier(uid, mdp=nouveau)


def supprimer(uid: int) -> None:
    u = obtenir(uid)
    if not u:
        return
    with _VERROU:
        if u["admin"] and _admins() <= 1:
            raise ErreurCompte("Impossible de supprimer le dernier administrateur")
        conn().execute("DELETE FROM utilisateurs WHERE id = ?", (uid,))
        conn().commit()


# ════════════════════════════════════════════════════════════ anti-brute force
def _cles(nom: str, ip: str) -> list[str]:
    return ["nom:" + (nom or "").strip().lower(), "ip:" + (ip or "?")]


def bloque(nom: str, ip: str) -> int:
    """Secondes restantes de blocage (0 = autorisé)."""
    depuis = time.time() - FENETRE
    pire = 0
    for k in _cles(nom, ip):
        n, premier = _sql("SELECT COUNT(*), MIN(t) FROM echecs WHERE cle = ? AND t > ?",
                          (k, depuis), un=True)
        if n >= ESSAIS_MAX:
            pire = max(pire, int(premier + FENETRE - time.time()) + 1)
    return pire


def _echec(nom: str, ip: str) -> None:
    with _VERROU:
        t = time.time()
        conn().executemany("INSERT INTO echecs (cle, t) VALUES (?, ?)",
                           [(k, t) for k in _cles(nom, ip)])
        conn().execute("DELETE FROM echecs WHERE t < ?", (t - FENETRE,))
        conn().commit()


# Hachage factice : un nom inconnu prend autant de temps qu'un mauvais mot de passe
_FACTICE = generate_password_hash(secrets.token_hex(8))


def authentifier(nom: str, mdp: str, ip: str) -> dict:
    attente = bloque(nom, ip)
    if attente:
        raise ErreurCompte(f"Trop d'essais. Réessayez dans {max(1, attente // 60)} min.")
    u = _sql("SELECT * FROM utilisateurs WHERE nom = ?", ((nom or "").strip(),), un=True)
    ok = check_password_hash(u["hash"] if u else _FACTICE, mdp or "") and u is not None
    if not ok:
        _echec(nom, ip)
        raise ErreurCompte("Nom ou mot de passe incorrect")
    with _VERROU:
        conn().execute("DELETE FROM echecs WHERE cle = ?", (_cles(nom, ip)[0],))
        conn().execute("UPDATE utilisateurs SET derniere_connexion = ? WHERE id = ?",
                       (time.time(), u["id"]))
        conn().commit()
    return _public(u)


# ════════════════════════════════════════════════════════════ sessions
def ouvrir_session(uid: int, appareil: str = "", ip: str = "") -> str:
    jeton = secrets.token_urlsafe(32)
    t = time.time()
    _sql("INSERT INTO sessions VALUES (?,?,?,?,?,?)",
         (_empreinte(jeton), uid, t, t + DUREE_SESSION, appareil[:200], ip), ecrire=True)
    _sql("DELETE FROM sessions WHERE expire < ?", (t,), ecrire=True)
    _sql("UPDATE utilisateurs SET derniere_connexion = ? WHERE id = ?", (t, uid), ecrire=True)
    return jeton


def session(jeton: str | None) -> dict | None:
    if not jeton:
        return None
    e = _empreinte(jeton)
    s = _sql("SELECT * FROM sessions WHERE empreinte = ?", (e,), un=True)
    if not s or s["expire"] < time.time():
        return None
    if s["expire"] - time.time() < DUREE_SESSION - 3600:     # glissement, au plus 1×/h
        _sql("UPDATE sessions SET expire = ? WHERE empreinte = ?",
             (time.time() + DUREE_SESSION, e), ecrire=True)
    return obtenir(s["uid"])


def fermer_session(jeton: str | None) -> None:
    if jeton:
        _sql("DELETE FROM sessions WHERE empreinte = ?", (_empreinte(jeton),), ecrire=True)


def fermer_autres_sessions(uid: int, jeton_courant: str | None) -> int:
    with _VERROU:
        cur = conn().execute("DELETE FROM sessions WHERE uid = ? AND empreinte != ?",
                             (uid, _empreinte(jeton_courant or "")))
        conn().commit()
        return cur.rowcount


def sessions_de(uid: int, jeton_courant: str | None) -> list[dict]:
    e = _empreinte(jeton_courant or "")
    return [{"appareil": s["appareil"], "ip": s["ip"], "cree_le": s["cree_le"],
             "courante": s["empreinte"] == e}
            for s in _sql("SELECT * FROM sessions WHERE uid = ? AND expire > ? ORDER BY cree_le DESC",
                          (uid, time.time()))]


# ════════════════════════════════════════════════════════════ jetons d'accès
def creer_jeton(uid: int, nom: str) -> str:
    jeton = "pap_" + secrets.token_urlsafe(32)
    _sql("INSERT INTO jetons (uid, nom, empreinte, debut, cree_le) VALUES (?,?,?,?,?)",
         (uid, (nom or "Jeton").strip()[:60], _empreinte(jeton), jeton[:8], time.time()), ecrire=True)
    return jeton


def jetons_de(uid: int) -> list[dict]:
    return [dict(j)
            for j in _sql("SELECT id, nom, debut, cree_le, dernier_usage FROM jetons "
                          "WHERE uid = ? ORDER BY cree_le DESC", (uid,))]


def revoquer_jeton(uid: int, jid: int) -> None:
    _sql("DELETE FROM jetons WHERE id = ? AND uid = ?", (jid, uid), ecrire=True)


def par_jeton(jeton: str | None) -> dict | None:
    if not jeton or not jeton.startswith("pap_"):
        return None
    j = _sql("SELECT * FROM jetons WHERE empreinte = ?", (_empreinte(jeton),), un=True)
    if not j:
        return None
    if time.time() - j["dernier_usage"] > 300:
        _sql("UPDATE jetons SET dernier_usage = ? WHERE id = ?", (time.time(), j["id"]), ecrire=True)
    return obtenir(j["uid"])
