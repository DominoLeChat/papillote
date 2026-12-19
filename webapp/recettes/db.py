# -*- coding: utf-8 -*-
"""Bibliothèque de recettes : SQLite + index plein texte FTS5.

Une seule table `recettes` (les listes sont stockées en JSON) et une table
virtuelle `recettes_fts` synchronisée par triggers. La recherche ignore les
accents et la casse (tokenizer unicode61 remove_diacritics)."""
from __future__ import annotations
import json, os, re, sqlite3, threading, time
from pathlib import Path

DATA = Path(os.environ.get("DATA_DIR", "/data"))
DB_PATH = DATA / "recettes.db"
IMG_DIR = DATA / "recettes" / "img"

_LOCK = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS recettes (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    url          TEXT UNIQUE,
    source       TEXT DEFAULT '',
    titre        TEXT NOT NULL,
    description  TEXT DEFAULT '',
    image_url    TEXT DEFAULT '',
    image        TEXT DEFAULT '',          -- fichier local dans IMG_DIR
    portions     INTEGER DEFAULT 0,        -- 0 = inconnu
    rendement    TEXT DEFAULT '',          -- texte d'origine ("4 personnes")
    prep_min     INTEGER DEFAULT 0,
    cuisson_min  INTEGER DEFAULT 0,
    total_min    INTEGER DEFAULT 0,
    ingredients  TEXT DEFAULT '[]',        -- JSON list[str]
    etapes       TEXT DEFAULT '[]',        -- JSON list[str]
    categorie    TEXT DEFAULT '',
    cuisine      TEXT DEFAULT '',
    tags         TEXT DEFAULT '[]',        -- JSON list[str]
    favori       INTEGER DEFAULT 0,
    note         INTEGER DEFAULT 0,        -- 0..5 (0 = pas notée)
    commentaire  TEXT DEFAULT '',          -- notes perso
    note_web     REAL DEFAULT 0,           -- note moyenne sur le site source
    marmiton     INTEGER DEFAULT 0,        -- 1 = vient du carnet Marmiton
    impressions  INTEGER DEFAULT 0,
    imprimee_le  INTEGER DEFAULT 0,
    cree_le      INTEGER NOT NULL,
    maj_le       INTEGER NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS recettes_fts USING fts5(
    titre, ingredients, etapes, tags, commentaire, categorie,
    content='recettes', content_rowid='id',
    tokenize='unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS recettes_ai AFTER INSERT ON recettes BEGIN
  INSERT INTO recettes_fts(rowid, titre, ingredients, etapes, tags, commentaire, categorie)
  VALUES (new.id, new.titre, new.ingredients, new.etapes, new.tags, new.commentaire, new.categorie);
END;
CREATE TRIGGER IF NOT EXISTS recettes_ad AFTER DELETE ON recettes BEGIN
  INSERT INTO recettes_fts(recettes_fts, rowid, titre, ingredients, etapes, tags, commentaire, categorie)
  VALUES ('delete', old.id, old.titre, old.ingredients, old.etapes, old.tags, old.commentaire, old.categorie);
END;
CREATE TRIGGER IF NOT EXISTS recettes_au AFTER UPDATE ON recettes BEGIN
  INSERT INTO recettes_fts(recettes_fts, rowid, titre, ingredients, etapes, tags, commentaire, categorie)
  VALUES ('delete', old.id, old.titre, old.ingredients, old.etapes, old.tags, old.commentaire, old.categorie);
  INSERT INTO recettes_fts(rowid, titre, ingredients, etapes, tags, commentaire, categorie)
  VALUES (new.id, new.titre, new.ingredients, new.etapes, new.tags, new.commentaire, new.categorie);
END;
CREATE TABLE IF NOT EXISTS reglages (cle TEXT PRIMARY KEY, valeur TEXT);
-- Cache des photos de la recherche web (voir recherche_web.ranger)
CREATE TABLE IF NOT EXISTS vignettes (cle TEXT PRIMARY KEY, url TEXT, taille INTEGER DEFAULT 0,
  vues INTEGER DEFAULT 0, dernier REAL DEFAULT 0);
-- Planning des repas : une recette du carnet ou un texte libre (« restes »)
CREATE TABLE IF NOT EXISTS planning (
  id INTEGER PRIMARY KEY AUTOINCREMENT, jour TEXT NOT NULL, moment TEXT DEFAULT 'soir',
  recette_id INTEGER, texte TEXT DEFAULT '', portions INTEGER DEFAULT 0, cree_le INTEGER);
CREATE INDEX IF NOT EXISTS planning_jour ON planning(jour);
-- Liste de courses partagée par la maison
CREATE TABLE IF NOT EXISTS courses (
  id INTEGER PRIMARY KEY AUTOINCREMENT, texte TEXT NOT NULL, cle TEXT DEFAULT '',
  qtes TEXT DEFAULT '{}', rayon TEXT DEFAULT 'Autres', recettes TEXT DEFAULT '[]',
  coche INTEGER DEFAULT 0, ordre REAL DEFAULT 0, cree_le INTEGER);
-- Frigo et placard : ce qu'il reste à la maison (pour les suggestions)
CREATE TABLE IF NOT EXISTS frigo (
  id INTEGER PRIMARY KEY AUTOINCREMENT, texte TEXT NOT NULL, produit TEXT DEFAULT '', ajoute_le INTEGER);
"""

# Colonnes ajoutées après coup (ALTER TABLE si la base est plus ancienne)
COLONNES = {"recettes": {"cuisinee": "INTEGER DEFAULT 0", "cuisinee_le": "INTEGER DEFAULT 0"},
            "frigo": {"origine": "TEXT DEFAULT ''"}}

JSON_COLS = ("ingredients", "etapes", "tags")
EDITABLES = {"titre", "description", "portions", "rendement", "prep_min",
             "cuisson_min", "total_min", "ingredients", "etapes", "categorie",
             "cuisine", "tags", "favori", "note", "commentaire", "image_url"}


_INIT = threading.Lock()
_LOCAL = threading.local()
_SCHEMA_OK = False


def conn() -> sqlite3.Connection:
    """Une connexion par fil : le serveur web, la synchro Marmiton et le cache
    des vignettes travaillent en parallèle sans se marcher dessus (WAL)."""
    global _SCHEMA_OK
    c = getattr(_LOCAL, "c", None)
    if c is not None and getattr(_LOCAL, "chemin", None) == DB_PATH:
        return c
    with _INIT:
        DATA.mkdir(parents=True, exist_ok=True)
        IMG_DIR.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=15)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA busy_timeout=15000")
        if not _SCHEMA_OK:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)
            for table, cols in COLONNES.items():
                existantes = {r[1] for r in c.execute(f"PRAGMA table_info({table})")}
                for nom, typ in cols.items():
                    if nom not in existantes:
                        c.execute(f"ALTER TABLE {table} ADD COLUMN {nom} {typ}")
            c.commit()
            _SCHEMA_OK = True
    _LOCAL.c, _LOCAL.chemin = c, DB_PATH
    return c


def _ligne(r: sqlite3.Row | None) -> dict | None:
    if r is None:
        return None
    d = dict(r)
    for k in JSON_COLS:
        try:
            d[k] = json.loads(d.get(k) or "[]")
        except json.JSONDecodeError:
            d[k] = []
    d["favori"] = bool(d["favori"])
    d["marmiton"] = bool(d["marmiton"])
    return d


def _prep(champs: dict) -> dict:
    out = {}
    for k, v in champs.items():
        if k in JSON_COLS:
            v = json.dumps([str(x).strip() for x in (v or []) if str(x).strip()],
                           ensure_ascii=False)
        elif k in ("favori", "marmiton"):
            v = 1 if v else 0
        elif k == "note":
            v = max(0, min(5, int(v or 0)))
        elif k in ("portions", "prep_min", "cuisson_min", "total_min"):
            v = max(0, int(v or 0))
        out[k] = v
    return out


# ------------------------------------------------------------------ lecture
def obtenir(rid: int) -> dict | None:
    return _ligne(conn().execute("SELECT * FROM recettes WHERE id=?", (rid,)).fetchone())


def par_url(url: str) -> dict | None:
    return _ligne(conn().execute("SELECT * FROM recettes WHERE url=?", (url,)).fetchone())


def urls_connues(urls: list[str]) -> dict[str, int]:
    if not urls:
        return {}
    q = ",".join("?" * len(urls))
    return {r["url"]: r["id"] for r in
            conn().execute(f"SELECT id, url FROM recettes WHERE url IN ({q})", urls)}


def _requete_fts(texte: str) -> str:
    """Transforme la saisie libre en requête FTS5 : chaque mot devient un
    préfixe obligatoire ("gratin dauph" -> "gratin"* "dauph"*)."""
    mots = re.findall(r"\w+", texte, re.UNICODE)
    return " ".join(f'"{m}"*' for m in mots)


TRIS = {
    "recent":   "r.cree_le DESC",
    "note":     "r.note DESC, r.note_web DESC, r.titre COLLATE NOCASE",
    "rapide":   "CASE WHEN r.total_min=0 THEN 99999 ELSE r.total_min END, r.titre COLLATE NOCASE",
    "nom":      "r.titre COLLATE NOCASE",
    "imprimee": "r.impressions DESC, r.imprimee_le DESC",
    "cuisinee": "r.cuisinee DESC, r.cuisinee_le DESC",
    "oubliee": "CASE WHEN r.cuisinee_le=0 THEN 0 ELSE 1 END, r.cuisinee_le, r.note DESC",
    "pertinence": "bm25(recettes_fts, 10.0, 4.0, 1.0, 3.0, 2.0, 2.0)",
}


def chercher(q: str = "", favoris: bool = False, note_min: int = 0,
             temps_max: int = 0, categorie: str = "", tag: str = "",
             source: str = "", tri: str = "recent", limite: int = 500) -> list[dict]:
    where, args = [], []
    fts = _requete_fts(q or "")
    sql = "SELECT r.* FROM recettes r"
    if fts:
        sql += " JOIN recettes_fts ON recettes_fts.rowid = r.id"
        where.append("recettes_fts MATCH ?")
        args.append(fts)
    elif tri == "pertinence":
        tri = "recent"
    if favoris:
        where.append("r.favori = 1")
    if note_min:
        where.append("r.note >= ?"); args.append(int(note_min))
    if temps_max:
        where.append("r.total_min > 0 AND r.total_min <= ?"); args.append(int(temps_max))
    if categorie:
        where.append("r.categorie = ?"); args.append(categorie)
    if source:
        where.append("r.source = ?"); args.append(source)
    if tag:
        where.append("EXISTS (SELECT 1 FROM json_each(r.tags) WHERE value = ?)")
        args.append(tag)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += f" ORDER BY {TRIS.get(tri, TRIS['recent'])} LIMIT ?"
    args.append(limite)
    return [_ligne(r) for r in conn().execute(sql, args)]


def facettes() -> dict:
    c = conn()
    cats = [r[0] for r in c.execute(
        "SELECT categorie FROM recettes WHERE categorie != '' "
        "GROUP BY categorie ORDER BY COUNT(*) DESC")]
    sources = [r[0] for r in c.execute(
        "SELECT source FROM recettes WHERE source != '' "
        "GROUP BY source ORDER BY COUNT(*) DESC")]
    tags = [r[0] for r in c.execute(
        "SELECT value FROM recettes, json_each(recettes.tags) "
        "GROUP BY value ORDER BY COUNT(*) DESC LIMIT 60")]
    n = c.execute("SELECT COUNT(*), SUM(favori) FROM recettes").fetchone()
    return {"categories": cats, "sources": sources, "tags": tags,
            "total": n[0] or 0, "favoris": n[1] or 0}


# ------------------------------------------------------------------ écriture
def ajouter(champs: dict) -> dict:
    """Insère une recette (ou met à jour le contenu si l'URL existe déjà,
    sans toucher aux favoris, notes et commentaires de l'utilisateur)."""
    now = int(time.time())
    d = _prep(champs)
    with _LOCK:
        c = conn()
        exist = c.execute("SELECT id FROM recettes WHERE url=? AND url IS NOT NULL",
                          (d.get("url"),)).fetchone() if d.get("url") else None
        if exist:
            perso = {"favori", "note", "commentaire", "tags"}
            if d.get("marmiton"):
                perso.discard("favori")     # la synchro peut poser le favori
            cols = {k: v for k, v in d.items() if k not in perso and k != "url"}
            if d.get("marmiton"):
                cols["favori"] = 1
            cols["maj_le"] = now
            c.execute(f"UPDATE recettes SET {', '.join(k + '=?' for k in cols)} WHERE id=?",
                      [*cols.values(), exist["id"]])
            rid = exist["id"]
        else:
            d.setdefault("cree_le", now)
            d["maj_le"] = now
            cur = c.execute(f"INSERT INTO recettes ({', '.join(d)}) VALUES ({', '.join('?' * len(d))})",
                            list(d.values()))
            rid = cur.lastrowid
        c.commit()
    return obtenir(rid)


def modifier(rid: int, champs: dict) -> dict | None:
    d = _prep({k: v for k, v in champs.items() if k in EDITABLES})
    if not d:
        return obtenir(rid)
    d["maj_le"] = int(time.time())
    with _LOCK:
        c = conn()
        c.execute(f"UPDATE recettes SET {', '.join(k + '=?' for k in d)} WHERE id=?",
                  [*d.values(), rid])
        c.commit()
    return obtenir(rid)


def marquer_imprimee(rid: int) -> None:
    with _LOCK:
        c = conn()
        c.execute("UPDATE recettes SET impressions = impressions + 1, imprimee_le=? WHERE id=?",
                  (int(time.time()), rid))
        c.commit()


def marquer_cuisinee(rid: int) -> None:
    with _LOCK:
        c = conn()
        c.execute("UPDATE recettes SET cuisinee = cuisinee + 1, cuisinee_le=? WHERE id=?",
                  (int(time.time()), rid))
        c.commit()


def definir_image(rid: int, fichier: str) -> None:
    with _LOCK:
        c = conn()
        c.execute("UPDATE recettes SET image=? WHERE id=?", (fichier, rid))
        c.commit()


def supprimer(rid: int) -> None:
    r = obtenir(rid)
    with _LOCK:
        c = conn()
        c.execute("DELETE FROM recettes WHERE id=?", (rid,))
        c.commit()
    if r and r.get("image"):
        (IMG_DIR / r["image"]).unlink(missing_ok=True)


# ------------------------------------------------------------------ réglages
def reglage(cle: str, defaut: str = "") -> str:
    r = conn().execute("SELECT valeur FROM reglages WHERE cle=?", (cle,)).fetchone()
    return r[0] if r else defaut


def definir_reglage(cle: str, valeur: str) -> None:
    with _LOCK:
        c = conn()
        c.execute("INSERT INTO reglages(cle, valeur) VALUES(?, ?) "
                  "ON CONFLICT(cle) DO UPDATE SET valeur=excluded.valeur", (cle, valeur))
        c.commit()
