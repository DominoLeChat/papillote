# -*- coding: utf-8 -*-
"""Liste de courses : analyse des ingrédients, regroupement par rayon,
addition des quantités (200 g + 300 g de farine = 500 g)."""
from __future__ import annotations
import json, re, time, unicodedata
from fractions import Fraction

from . import db
from .quantites import _UNI, _NOMBRE, _lire, formater

RAYONS = ["Fruits et légumes", "Boucherie et poissonnerie", "Crèmerie et frais", "Boulangerie",
          "Épicerie", "Épices et condiments", "Surgelés", "Boissons", "Maison", "Autres"]

_MOTS = {
    "Fruits et légumes": """pomme, poire, banane, citron, orange, clementine, mandarine, pamplemousse, tomate,
        carotte, oignon, ail, echalote, poireau, courgette, aubergine, poivron, salade, laitue, roquette, mache,
        epinard, champignon, pomme de terre, patate douce, potiron, potimarron, courge, butternut, chou,
        chou-fleur, brocoli, haricot vert, concombre, avocat, fraise, framboise, myrtille, mure, cassis, groseille,
        persil, ciboulette, coriandre, basilic, menthe, estragon, aneth, cerfeuil, gingembre, celeri, radis,
        navet, betterave, fenouil, mangue, ananas, kiwi, raisin, peche, nectarine, abricot, cerise, prune,
        mirabelle, melon, pasteque, figue, grenade, endive, artichaut, asperge, petit pois, feve, panais,
        topinambour, citron vert, rhubarbe, cresson, blette, thym frais, romarin frais""",
    "Boucherie et poissonnerie": """poulet, volaille, boeuf, porc, veau, agneau, canard, dinde, lardon, jambon,
        saucisse, chorizo, steak, viande, hache, escalope, filet mignon, roti, cote de boeuf, rumsteck, bavette,
        paleron, magret, gesier, poisson, saumon, cabillaud, colin, lieu, merlu, dorade, bar, sole, truite,
        sardine, maquereau, crevette, gambas, moule, saint-jacques, calamar, seiche, poulpe, crabe, homard,
        bacon, chair a saucisse, merguez, andouillette, boudin, rillettes, foie gras, thon, lapin, pintade,
        caille, pancetta, coppa""",
    "Crèmerie et frais": """lait, beurre, creme, oeuf, yaourt, fromage, gruyere, emmental, parmesan, mozzarella,
        comte, chevre, feta, mascarpone, ricotta, fromage blanc, petit suisse, reblochon, raclette, roquefort,
        camembert, brie, burrata, cheddar, pate brisee, pate feuilletee, pate sablee, pate a pizza, tofu,
        creme fraiche, skyr, faisselle, pecorino""",
    "Boulangerie": "pain, baguette, brioche, pain de mie, croissant, pita, tortilla, wrap, biscotte, pain burger",
    "Épicerie": """farine, sucre, cassonade, vergeoise, riz, pate, spaghetti, tagliatelle, penne, coquillette,
        lasagne, semoule, couscous, quinoa, boulgour, lentille, pois chiche, haricot rouge, haricot blanc,
        flageolet, conserve, chocolat, levure, cacao, miel, sirop d'erable, confiture, biscuit, chapelure,
        maizena, fecule, gelatine, agar-agar, cafe, the, tisane, noix, amande, noisette, pistache, pignon,
        cacahuete, raisin sec, pruneau, datte, flocon d'avoine, cereale, lait de coco, lait concentre, coulis,
        concentre de tomate, tomate pelee, pulpe de tomate, coulis de tomate, bouillon, fond de veau, fumet,
        thon en boite, sardine a l'huile, mais, olive, capre, cornichon, huile, vinaigre, sucre glace,
        sucre vanille, extrait de vanille, praline, poudre d'amande, nouille, vermicelle, anchois""",
    "Épices et condiments": """sel, poivre, moutarde, ketchup, mayonnaise, sauce soja, nuoc-mam, tabasco, harissa,
        cumin, curry, paprika, piment, muscade, cannelle, vanille, gousse de vanille, clou de girofle, cardamome,
        curcuma, safran, herbes de provence, thym, romarin, laurier, origan, quatre-epices, gingembre en poudre,
        ras el hanout, noix de muscade, fleur de sel, badiane, anis, colombo, sauce worcestershire, piment d'espelette""",
    "Surgelés": "surgele, glace, sorbet, petits pois surgeles",
    "Boissons": "vin, biere, jus, cidre, rhum, cognac, porto, calvados, kirsch, champagne, grand marnier, cointreau",
    "Maison": "papier cuisson, papier aluminium, film alimentaire, sac congelation",
}
# mot-clé -> rayon ; la correspondance la plus longue l'emporte (« lait de coco » avant « lait »)
_INDEX = sorted(((" ".join(m.split()), r) for r, txt in _MOTS.items() for m in txt.split(",") if m.strip()),
                key=lambda x: -len(x[0]))

# Unités reconnues -> (unité canonique, facteur vers la base)
_UNITES = [
    (r"kg|kilos?|kilogrammes?", "g", 1000), (r"mg", "g", Fraction(1, 1000)), (r"g|gr|grammes?", "g", 1),
    (r"l|litres?", "ml", 1000), (r"dl|décilitres?", "ml", 100), (r"cl|centilitres?", "ml", 10),
    (r"ml|millilitres?", "ml", 1),
    (r"cuill?(?:è|e)res?\s+à\s+soupe|c\.?\s*à\s*soupe|c\.?\s*à\s*s\.?|càs|cs|c\.s\.", "c. à soupe", 1),
    (r"cuill?(?:è|e)res?\s+à\s+café|c\.?\s*à\s*café|c\.?\s*à\s*c\.?|càc|cc|c\.c\.", "c. à café", 1),
    (r"pincées?", "pincée", 1), (r"gousses?", "gousse", 1), (r"tranches?", "tranche", 1),
    (r"sachets?", "sachet", 1), (r"boîtes?|boites?", "boîte", 1), (r"bottes?", "botte", 1),
    (r"brins?", "brin", 1), (r"feuilles?", "feuille", 1), (r"verres?", "verre", 1), (r"bols?", "bol", 1),
    (r"tasses?", "tasse", 1), (r"filets?", "filet", 1), (r"morceaux?", "morceau", 1),
    (r"poignées?", "poignée", 1), (r"noix", "noix", 1), (r"zestes?", "zeste", 1),
    (r"pots?", "pot", 1), (r"briques?", "brique", 1), (r"paquets?", "paquet", 1), (r"rouleaux?", "rouleau", 1),
]
_RE_UNITE = re.compile(r"^(?:" + "|".join(f"(?P<u{i}>{p})" for i, (p, _, _) in enumerate(_UNITES)) + r")(?=[\s.,]|$)\.?", re.I)
_RE_QTE = re.compile(rf"^\s*({_NOMBRE})(?:\s*(?:à|-|–)\s*({_NOMBRE}))?\s*", re.I)
_IGNORES = {"eau", "eau tiede", "eau chaude", "eau froide", "glacons"}


def sans_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _singulier(mot: str) -> str:
    if len(mot) > 3 and mot.endswith(("s", "x")) and not mot.endswith(("ss", "us", "is", "noix", "riz")):
        return mot[:-1]
    return mot


def cle(nom: str) -> str:
    s = sans_accents(nom.lower()).replace("œ", "oe")
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[^a-z0-9' -]+", " ", s)
    return " ".join(_singulier(m) for m in s.split())


_INDEX_CLES = [(" " + " ".join(_singulier(x) for x in mot.split()) + " ", r) for mot, r in _INDEX]


def _meilleur(nom: str) -> tuple[str, str] | None:
    """Le mot-clé trouvé le plus tôt (le nom principal, en français) puis le plus long."""
    c = " " + cle(nom) + " "
    trouves = [(c.find(m), -len(m), m.strip(), r) for m, r in _INDEX_CLES if m in c]
    if not trouves:
        return None
    _, _, mot, r = min(trouves)
    return mot, r


def rayon(nom: str) -> str:
    m = _meilleur(nom)
    return m[1] if m else "Autres"


def produit(nom: str) -> str:
    """Produit de base : « 4 tomates cerises bien mûres » -> « tomate »,
    « pommes de terre » -> « pomme de terre » (sert à comparer frigo et recettes)."""
    m = _meilleur(nom)
    return m[0] if m else cle(nom)


def analyser(ligne: str) -> dict:
    """« 2 c. à soupe d'huile d'olive » -> {nom, qte, unite} (qte en unité de base)."""
    l = ligne.strip()
    for k, v in _UNI.items():
        l = l.replace(k, " " + v if l and l[0].isdigit() else v)
    l = re.sub(r"\s+", " ", l).strip(" -•*")
    qte, unite = None, ""
    m = _RE_QTE.match(l)
    if m:
        try:
            qte = _lire(m.group(2) or m.group(1))       # fourchette : on prend le haut
        except (ValueError, ZeroDivisionError):
            qte = None
        reste = l[m.end():]
        mu = _RE_UNITE.match(reste)
        if mu:
            i = int(next(k for k, v in mu.groupdict().items() if v)[1:])
            unite, f = _UNITES[i][1], _UNITES[i][2]
            qte = qte * f if qte is not None else None
            reste = reste[mu.end():]
        l = reste
    nom = re.sub(r"^(?:de la |de l'|d'|de |du |des )", "", l.strip(), flags=re.I).strip()
    nom = re.split(r",|\s+pour\s+|\s+\(", nom)[0].strip() or l.strip()
    return {"nom": nom, "qte": qte, "unite": unite}


def _fmt_qtes(qtes: dict) -> str:
    out = []
    for u, v in qtes.items():
        v = Fraction(v).limit_denominator(100)
        if u == "g" and v >= 1000:
            out.append(f"{formater(v / 1000)} kg")
        elif u == "ml" and v >= 1000:
            out.append(f"{formater(v / 1000)} l")
        elif u == "ml" and v >= 10 and v % 10 == 0:
            out.append(f"{formater(v / 10)} cl")
        elif u == "#":
            out.append(formater(v))
        else:
            out.append(f"{formater(v)} {u}")
    return " + ".join(out)


# ════════════════════════════════════════════════════════════ base
def _ligne(r) -> dict:
    d = dict(r)
    d["qtes"] = json.loads(d.get("qtes") or "{}")
    d["recettes"] = json.loads(d.get("recettes") or "[]")
    d["coche"] = bool(d["coche"])
    d["quantite"] = _fmt_qtes(d["qtes"])
    return d


def lister() -> list[dict]:
    rang = {r: i for i, r in enumerate(RAYONS)}
    items = [_ligne(r) for r in db.conn().execute("SELECT * FROM courses ORDER BY ordre, id")]
    return sorted(items, key=lambda x: (x["coche"], rang.get(x["rayon"], 99), x["ordre"]))


def ajouter(ligne: str, facteur: float = 1.0, recette: str = "") -> dict | None:
    a = analyser(ligne)
    if not a["nom"] or cle(a["nom"]) in _IGNORES:
        return None
    k = cle(a["nom"])
    u = a["unite"] or ("#" if a["qte"] is not None else "")
    q = Fraction(a["qte"]) * Fraction(facteur).limit_denominator(100) if a["qte"] is not None else None
    with db._LOCK:
        c = db.conn()
        ex = c.execute("SELECT * FROM courses WHERE cle=? AND coche=0", (k,)).fetchone()
        if ex:
            qtes = json.loads(ex["qtes"] or "{}")
            recs = json.loads(ex["recettes"] or "[]")
            if q is not None:
                qtes[u] = str(Fraction(qtes.get(u, "0")) + q)
            if recette and recette not in recs:
                recs.append(recette)
            c.execute("UPDATE courses SET qtes=?, recettes=? WHERE id=?",
                      (json.dumps(qtes), json.dumps(recs, ensure_ascii=False), ex["id"]))
            rid = ex["id"]
        else:
            qtes = {u: str(q)} if q is not None else {}
            nom = a["nom"][0].upper() + a["nom"][1:]
            cur = c.execute("INSERT INTO courses (texte, cle, qtes, rayon, recettes, ordre, cree_le) "
                            "VALUES (?,?,?,?,?,?,?)",
                            (nom, k, json.dumps(qtes), rayon(a["nom"]),
                             json.dumps([recette] if recette else [], ensure_ascii=False),
                             time.time(), int(time.time())))
            rid = cur.lastrowid
        c.commit()
    return _ligne(db.conn().execute("SELECT * FROM courses WHERE id=?", (rid,)).fetchone())


def ajouter_recette(r: dict, portions: int = 0) -> int:
    base = int(r.get("portions") or 0)
    f = (portions / base) if (base and portions) else 1.0
    n = 0
    for ing in r.get("ingredients", []):
        for morceau in re.split(r",\s*(?=(?:sel|poivre)\b)", ing):   # « sel, poivre »
            if ajouter(morceau, f, r.get("titre", "")):
                n += 1
    return n


def modifier(iid: int, champs: dict) -> None:
    sets, args = [], []
    if "coche" in champs:
        sets.append("coche=?"); args.append(1 if champs["coche"] else 0)
    if champs.get("texte"):
        sets.append("texte=?"); args.append(champs["texte"].strip())
    if champs.get("rayon") in RAYONS:
        sets.append("rayon=?"); args.append(champs["rayon"])
    if "quantite" in champs:
        a = analyser(str(champs["quantite"]) + " x")
        u = a["unite"] or "#"
        sets.append("qtes=?"); args.append(json.dumps({u: str(a["qte"])} if a["qte"] is not None else {}))
    if not sets:
        return
    with db._LOCK:
        c = db.conn()
        c.execute(f"UPDATE courses SET {', '.join(sets)} WHERE id=?", [*args, iid])
        c.commit()


def supprimer(iid: int | None = None, coches: bool = False, tout: bool = False) -> None:
    with db._LOCK:
        c = db.conn()
        if tout:
            c.execute("DELETE FROM courses")
        elif coches:
            c.execute("DELETE FROM courses WHERE coche=1")
        elif iid:
            c.execute("DELETE FROM courses WHERE id=?", (iid,))
        c.commit()


def par_rayon(items: list[dict] | None = None, seulement_a_acheter: bool = True) -> list[tuple[str, list[dict]]]:
    items = lister() if items is None else items
    out = []
    for r in RAYONS:
        l = [i for i in items if i["rayon"] == r and not (seulement_a_acheter and i["coche"])]
        if l:
            out.append((r, l))
    return out
