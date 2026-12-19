# -*- coding: utf-8 -*-
"""Recherche « en langage courant » : « un plat réconfortant avec ce que j'ai au
frigo, rapide, sans champignons », « dessert au chocolat », « végétarien épicé ».

1. `comprendre` découpe la demande : ingrédients voulus, exclusions (« sans »,
   « pas de », régimes), temps, type de plat, ambiance (réconfortant, léger,
   asiatique…), frigo, saison, goûts, nouveauté, et les mots-clés restants.
2. `chercher` note chaque recette du carnet selon ces critères, en ajoutant
   toujours un peu de goûts (favoris, notes, recettes cuisinées) et de saison.
3. `requete_web` en tire une recherche courte pour les sites de recettes.

Tout est local et instantané : pas de service d'IA externe."""
from __future__ import annotations
import datetime as dt, re, time

from . import db, courses, suggestions as S

# ════════════════════════════════════════════════════════════ vocabulaire
STOP = set("""je j tu il elle on nous vous ils un une des de du d la le les l a au aux et ou avec
    pour par ce cet cette ces ca cela qui que qu quoi quelque chose truc trucs machin plat plats recette
    recettes idee idees envie envies faire manger cuisiner cuisine prepare preparer ai as avons avez
    veux voudrais voudrait aimerais aimerait bien bon bonne bons bonnes tres trop plutot assez peu un
    soir midi ce aujourd hui demain me moi mon ma mes notre nos en est c sur dans genre type style
    s il plait svp merci propose proposez donne donner trouve trouver cherche chercher quelque
    chose petit petite petits petites gros grosse grand grande base mode facon maison""".split())

AMBIANCES = {
    "reconfortant": ("réconfortant",
                     "reconfortant reconfortante cocooning cocon doudou hiver hivernal reconfort reconforter",
                     "gratin mijote soupe veloute puree raclette tartiflette ragout blanquette bourguignon "
                     "pot-au-feu lasagne risotto parmentier fondue potee cassoulet hachis daube croziflette "
                     "chili gnocchi crozet carbonade"),
    "leger": ("léger", "leger legere healthy sain saine detox light equilibre minceur diet",
              "salade vapeur legume poisson soupe bowl papillote grille courgette brocoli quinoa tartare "
              "carpaccio wok epinard"),
    "frais": ("frais et estival", "frais fraiche estival estivale ete chaleur canicule rafraichissant rafraichissante",
              "salade gaspacho tartare carpaccio ceviche taboule melon tomate concombre menthe glace sorbet "
              "verrine pasteque"),
    "epice": ("épicé", "epice epicee releve relevee piquant piquante pimente pimentee",
              "curry piment epice harissa chili tandoori massala masala gingembre ras el hanout colombo "
              "cajun sriracha espelette"),
    "asiatique": ("asiatique", "asiatique asie chinois chinoise japonais japonaise thai thailandais "
                  "thailandaise vietnamien vietnamienne indien indienne coreen coreenne",
                  "soja gingembre coco wok nouille riz curry sesame teriyaki thai ramen pho nem sushi "
                  "citronnelle coriandre bo bun dahl tikka"),
    "italien": ("italien", "italien italienne italie",
                "pate risotto parmesan pizza lasagne pesto mozzarella gnocchi basilic tiramisu carbonara "
                "bolognaise ravioli polenta burrata focaccia"),
    "mexicain": ("mexicain", "mexicain mexicaine tex-mex texmex",
                 "tortilla chili avocat guacamole fajita burrito taco quesadilla haricot rouge enchilada nacho"),
    "oriental": ("oriental", "oriental orientale marocain marocaine libanais libanaise maghrebin tunisien "
                 "algerien turc turque grec grecque mediterraneen mediterraneenne",
                 "couscous tajine ras el hanout pois chiche semoule merguez houmous falafel cumin boulgour "
                 "pastilla chorba harira taboule feta"),
    "festif": ("festif", "fete festif festive noel reveillon invite invites reception anniversaire chic raffine",
               "foie gras saint-jacques champagne homard truffe chapon magret buche huitre gambas saumon "
               "verrine canard"),
    "economique": ("petit budget", "economique economiques budget fauche radin",
                   "pate riz oeuf lentille pomme de terre pois chiche semoule carotte chou haricot omelette soupe"),
    "gourmand": ("gourmand", "gourmand gourmande gourmands regressif regressive plaisir",
                 "chocolat fromage creme caramel beurre raclette burger frite gratin fondant brownie cookie"),
    "enfants": ("pour les enfants", "enfant enfants gamin gamins kids famille",
                "pate gratin croque pizza nugget burger puree crepe gaufre coquillette jambon hachis"),
}
# expressions de plusieurs mots
AMBIANCES_EXPR = {"pas cher": "economique", "fin de mois": "economique", "nouvel an": "festif",
                  "tex mex": "mexicain"}

CATEGORIES = {   # clé : (libellé, déclencheurs, mots de titre ou de catégorie qui la reconnaissent)
    "dessert": ("dessert", "dessert desserts sucre sucree gouter patisserie",
                "dessert gateau tarte mousse cake cookie fondant clafoutis crumble tiramisu glace sorbet "
                "brownie muffin crepe gaufre flan entremet panna cotta charlotte madeleine financier "
                "biscuit macaron chou eclair compote riz au lait creme brulee creme dessert sucre"),
    "entree": ("entrée", "entree entrees starter", "entree salade veloute soupe terrine verrine"),
    "apero": ("apéro", "apero aperitif aperitifs tapas amuse-bouche", "apero aperitif tapas toast cake sale "
              "tartinade houmous rillette feuillete verrine dip chips"),
    "plat": ("plat principal", "principal", "plat principal"),
    "soupe": ("soupe", "soupe soupes veloute potage", "soupe veloute potage bouillon"),
    "salade": ("salade", "salade salades", "salade"),
    "petitdej": ("petit-déjeuner", "petit-dejeuner petit-dej brunch breakfast", "petit-dejeuner brunch pancake "
                 "porridge granola smoothie"),
    "boisson": ("boisson", "boisson boissons cocktail cocktails smoothie", "boisson cocktail smoothie jus"),
}

_PORC = "porc lardon jambon saucisse chorizo bacon pancetta coppa chair a saucisse rillettes andouillette boudin"
_VIANDES = ("poulet volaille boeuf porc veau agneau canard dinde lardon jambon saucisse chorizo steak viande hache "
            "escalope filet mignon roti magret bacon chair a saucisse merguez lapin pintade caille pancetta "
            "coppa foie gras gesier andouillette boudin rillettes cote de boeuf rumsteck bavette paleron")
_POISSONS = ("poisson saumon cabillaud colin lieu merlu dorade bar sole truite sardine maquereau crevette gambas "
             "moule saint-jacques calamar seiche poulpe crabe homard thon anchois fumet")
_LAITIERS = ("lait beurre creme yaourt fromage gruyere emmental parmesan mozzarella comte chevre feta mascarpone "
             "ricotta fromage blanc petit suisse reblochon raclette roquefort camembert brie burrata cheddar "
             "creme fraiche skyr faisselle pecorino")
_GLUTEN = ("farine pate spaghetti tagliatelle penne coquillette lasagne semoule couscous boulgour pain baguette "
           "brioche pain de mie biscotte chapelure pate brisee pate feuilletee pate sablee pate a pizza biscuit "
           "nouille vermicelle tortilla wrap croissant pita biere")


def _liste(txt: str) -> set[str]:
    """Une suite de mots-clés (les expressions connues de plusieurs mots restent groupées)."""
    connus = sorted((m for m, _ in courses._INDEX if " " in m), key=len, reverse=True)
    t, out = " " + txt + " ", set()
    for m in connus:
        if f" {m} " in t:
            out.add(m)
            t = t.replace(f" {m} ", " ")
    return out | {courses._singulier(w) for w in t.split()}


REGIMES = {  # (libellé, déclencheurs, produits exclus)
    "vegetarien": ("végétarien", r"v[eé]g[eé]tariens?|v[eé]g[eé]tariennes?|veggie|v[eé]g[eé]|sans viandes?",
                   _liste(_VIANDES) | _liste(_POISSONS)),
    "vegan": ("végétalien", r"v[eé]gans?|v[eé]g[eé]taliens?|v[eé]g[eé]taliennes?",
              _liste(_VIANDES) | _liste(_POISSONS) | _liste(_LAITIERS) | {"oeuf", "miel"}),
    "pescetarien": ("sans viande, poisson permis", r"pesc[eé]tariens?|pesc[eé]tariennes?", _liste(_VIANDES)),
    "sansgluten": ("sans gluten", r"sans gluten|c[oœ]eliaque", _liste(_GLUTEN)),
    "sanslactose": ("sans lactose", r"sans lactose|sans produits? laitiers?", _liste(_LAITIERS) - {"beurre"}),
    "sansporc": ("sans porc", r"sans porc|halal", _liste(_PORC)),
}

SYNONYMES = {"patate": "pomme de terre", "patates": "pomme de terre", "pdt": "pomme de terre",
             "frite": "pomme de terre", "frites": "pomme de terre", "pates": "pate", "chocolat noir": "chocolat",
             "volaille": "poulet", "steak hache": "boeuf", "viande hachee": "boeuf", "oeufs": "oeuf",
             "champi": "champignon", "champis": "champignon", "aubergines": "aubergine", "saint jacques": "saint-jacques"}

_RE_FRIGO = re.compile(r"\b(frigo|frigidaire|r[ée]frig[ée]rateur|placard|ce que j'?\s?ai|ce qu'on a|"
                       r"ce qu'il (?:me |nous )?reste|restes|anti-?gaspi|vider le frigo|sous la main)\b", re.I)
_RE_SAISON = re.compile(r"\bde (?:la )?saison\b|\bsaisonniers?\b", re.I)
_RE_AIME = re.compile(r"\b(j'aime|on aime|qu'on aime|que j'aime|nous aimons|j'adore|on adore|mes go[uû]ts|"
                      r"nos go[uû]ts|me pla(?:î|i)re?|nous pla(?:î|i)re?|me pla[iî]t|nous pla[iî]t|"
                      r"pr[ée]f[ée]r[ée]e?s?|coups? de c(?:œ|oe)ur)\b", re.I)
_RE_FAVORI = re.compile(r"\bfavori(?:te)?s?\b", re.I)
_RE_NOUVEAU = re.compile(r"\b(nouveau|nouvelle|nouveaut[ée]|jamais (?:fait|faite|essay[ée]e?|test[ée]e?|cuisin[ée]e?)|"
                         r"d[ée]couvrir|d[ée]couverte|changer|change|original|originale|surprenant)\b", re.I)
_RE_RAPIDE = re.compile(r"\b(rapides?|vite|express|press[ée]e?s?|minute|pas le temps|peu de temps|"
                        r"sur le pouce|en vitesse|deux minutes)\b", re.I)
_RE_FACILE = re.compile(r"\b(faciles?|simples?|flemme|sans prise de t[êe]te|d[ée]butant|basique)\b", re.I)
_RE_MIN = re.compile(r"(?:moins d[e']\s*|en |max(?:imum)?\s*|pas plus de |<\s*|≤\s*)?(\d{1,3})\s*(?:min|mn|minutes?)\b", re.I)
_RE_HEURE = re.compile(r"(?:moins d[e']\s*|en |max(?:imum)?\s*|pas plus de |<\s*)(une|1|2|deux)\s*(?:h|heures?)\b"
                       r"(?:\s*(\d{1,2}))?", re.I)
# « sans X », « pas de X », « sauf X », « ni X », « je n'aime pas les X », « allergique aux X »
_RE_SANS = re.compile(r"\b(?:sans|pas d[e'u]s?|pas d'|sauf|hors|ni|except[ée]|aucun(?:e)?|"
                      r"(?:je |on )?n'aime pas (?:les |la |le |l'|du |de la |des )?|"
                      r"(?:je |on )?d[ée]teste (?:les |la |le |l'|du |de la |des )?|"
                      r"allergiques? (?:aux |au |à la |à l'|a la |a l'|aux )?)\s*"
                      r"([a-zàâäçéèêëîïôöùûüœ' -]+?)(?=,|;|\.|!|\?| et | ni | mais | avec | pour | ou |$)", re.I)


def _norm(s: str) -> str:
    return " " + courses.cle(s or "").replace("-", " ") + " "


def comprendre(q: str) -> dict:
    """Ce que la demande veut dire, en morceaux (voir le docstring du module)."""
    brut = (q or "").strip()
    texte = brut.lower().replace("’", "'")
    c = {"q": brut, "ingredients": [], "exclus": [], "regimes": [], "temps_max": 0, "facile": False,
         "categories": [], "ambiances": [], "frigo": False, "saison": False, "aime": False,
         "favoris": False, "nouveau": False, "mots": []}

    for k, (_, motif, _) in REGIMES.items():
        if re.search(motif, texte, re.I):
            c["regimes"].append(k)
            texte = re.sub(motif, " ", texte, flags=re.I)
    if _RE_FRIGO.search(texte):
        c["frigo"] = True
        texte = _RE_FRIGO.sub(" ", texte)
    for drapeau, motif in (("saison", _RE_SAISON), ("aime", _RE_AIME), ("favoris", _RE_FAVORI),
                           ("nouveau", _RE_NOUVEAU), ("facile", _RE_FACILE)):
        if motif.search(texte):
            c[drapeau] = True
            texte = motif.sub(" ", texte)
    if _RE_RAPIDE.search(texte):
        c["temps_max"] = 30
        texte = _RE_RAPIDE.sub(" ", texte)
    m = _RE_HEURE.search(texte)
    if m:
        h = 2 if m.group(1) in ("2", "deux") else 1
        c["temps_max"] = h * 60 + int(m.group(2) or 0)
        texte = texte.replace(m.group(0), " ")
    m = _RE_MIN.search(texte)
    if m and 5 <= int(m.group(1)) <= 300:
        c["temps_max"] = int(m.group(1))
        texte = texte.replace(m.group(0), " ")

    for m in _RE_SANS.finditer(texte):
        for x in re.split(r"\s+(?:ni|et|ou)\s+|,", m.group(1)):
            x = re.sub(r"^(?:les?|la|l'|du|des|de|d')\s*", "", x.strip())
            if x and x not in STOP and len(x) > 1:
                c["exclus"].append(_produit(x))
    texte = _RE_SANS.sub(" ", texte)

    n = _norm(texte)
    for expr, k in AMBIANCES_EXPR.items():
        if f" {expr} " in n:
            c["ambiances"].append(k)
            n = n.replace(f" {expr} ", " ")
    for expr in ("creme fraiche", "fromage frais", "fromage blanc frais"):   # « frais » y est un ingrédient
        n = n.replace(f" {expr} ", f" {expr.replace(' ', '_')} ")
    for k, (_, decl, _) in AMBIANCES.items():
        for w in decl.split():
            w = courses._singulier(w)
            if f" {w} " in n:
                if k not in c["ambiances"]:
                    c["ambiances"].append(k)
                n = n.replace(f" {w} ", " ")
    for k, (_, decl, _) in CATEGORIES.items():
        for w in decl.split():
            w = courses._singulier(w.replace("-", " "))
            if f" {w} " in n:
                if k not in c["categories"]:
                    c["categories"].append(k)
                n = n.replace(f" {w} ", " ")

    n = n.replace("_", " ")
    # Ingrédients connus (l'expression la plus longue d'abord), puis mots-clés libres
    for syn, p in sorted(SYNONYMES.items(), key=lambda x: -len(x[0])):
        s = " " + courses.cle(syn) + " "
        if s in n:
            c["ingredients"].append(p)
            n = n.replace(s, " ")
    for mot, _ in courses._INDEX_CLES:
        if mot in n:
            p = S.canon(mot.strip())
            if p not in c["ingredients"] and p not in c["exclus"]:
                c["ingredients"].append(p)
            n = n.replace(mot, " ")
    c["mots"] = [w for w in n.split() if len(w) > 2 and w not in STOP and not w.isdigit()]
    c["exclus"] = list(dict.fromkeys(c["exclus"]))
    return c


def _produit(x: str) -> str:
    k = courses.cle(x)
    return SYNONYMES.get(k) or SYNONYMES.get(x) or S.canon(x)


def est_naturelle(c: dict) -> bool:
    """La saisie dit plus que des mots à chercher tels quels."""
    return any(c[k] for k in ("exclus", "regimes", "temps_max", "facile", "categories", "ambiances", "frigo",
                              "saison", "aime", "favoris", "nouveau"))


def puces(c: dict) -> list[str]:
    """Ce qui a été compris, en clair, pour l'afficher sous la recherche."""
    out = [S.libelle(i) for i in c["ingredients"]]
    out += [CATEGORIES[k][0] for k in c["categories"]]
    out += [AMBIANCES[k][0] for k in c["ambiances"]]
    out += [REGIMES[k][0] for k in c["regimes"]]
    out += ["sans " + S.libelle(x) for x in c["exclus"]]
    if c["temps_max"]:
        t = c["temps_max"]
        out.append(f"≤ {t // 60} h{t % 60:02d}" if t >= 60 and t % 60 else f"≤ {t // 60} h" if t >= 60 else f"≤ {t} min")
    if c["facile"]:
        out.append("facile")
    if c["frigo"]:
        out.append("🧊 avec le frigo")
    if c["saison"]:
        out.append("🌱 de saison")
    if c["aime"]:
        out.append("❤ selon vos goûts")
    if c["favoris"]:
        out.append("❤ favoris")
    if c["nouveau"]:
        out.append("🆕 jamais faites")
    out += [f"« {m} »" for m in c["mots"]]
    return out


# ════════════════════════════════════════════════════════════ carnet
_CACHE: dict = {}


def _tous_produits(r: dict) -> set[str]:
    """Tous les produits de la recette, basiques compris (pour les exclusions et régimes)."""
    k = (r.get("id"), r.get("maj_le"))
    if k[0] and k in _CACHE:
        return _CACHE[k]
    if len(_CACHE) > 20000:
        _CACHE.clear()
    out = _CACHE[k] = set()
    for ligne in r.get("ingredients", []):
        a = courses.analyser(ligne)
        if a["nom"]:
            out.add(S.canon(a["nom"]))
    return out


def _contient(produits: set[str], texte: str, p: str) -> bool:
    return S._correspond(produits, p) or _norm(p) in texte


def _ambiance_mots(k: str) -> list[str]:
    return [courses._singulier(w).replace("-", " ") for w in _liste(AMBIANCES[k][2])]


def _categorie_ok(r: dict, titre: str, k: str) -> int:
    """1 si la recette est de ce type, -1 si elle est clairement d'un autre, 0 si on ne sait pas."""
    cat = _norm(r.get("categorie") or "")
    mots = [courses._singulier(w) for w in CATEGORIES[k][2].split()]
    if any(f" {w} " in cat for w in mots) or any(f" {w} " in titre for w in mots if len(w) > 3):
        return 1
    if k == "plat" and cat.strip() and not any(f" {w} " in cat for w in ("dessert", "entree", "apero", "aperitif", "boisson")):
        return 1
    return -1 if cat.strip() else 0


def chercher(q: str | dict, limite: int = 48, mois: int | None = None) -> dict:
    c = comprendre(q) if isinstance(q, str) else q
    rs = S._toutes()
    pr = S.profil(rs)
    affs = {r["id"]: S._affinite(r, pr) for r in rs}
    aff_max = max([a for a in affs.values() if a > 0] or [1])
    st = {s["produit"] for s in S.stock()}
    saison = S._SAISON[mois or dt.date.today().month]
    exclus = set(c["exclus"])
    for k in c["regimes"]:
        exclus |= REGIMES[k][2]
    amb = {k: _ambiance_mots(k) for k in c["ambiances"]}
    maint = time.time()

    def noter(r: dict, strict: bool):
        titre = _norm(r["titre"])
        tout = _norm(" ".join([r["titre"], r.get("categorie") or "", r.get("cuisine") or "",
                               " ".join(r.get("tags", [])), " ".join(r.get("ingredients", []))]))
        tous = _tous_produits(r)
        if any(_contient(tous, titre, x) or (" " in x and f" {courses.cle(x)} " in tout) for x in exclus):
            return None
        tm = r.get("total_min") or 0
        if c["temps_max"] and tm > c["temps_max"]:
            return None
        score, pourquoi = 0.0, []
        prods = [p for p, _ in S._ingredients(r)]
        # ingrédients et mots demandés : il en faut au moins un
        hits = [i for i in c["ingredients"] if _contient(tous, titre, i)]
        mots = [m for m in c["mots"] if f" {m} " in tout or any(w.startswith(m) for w in tout.split() if len(m) > 3)]
        if strict and (c["ingredients"] or c["mots"]) and not hits and not mots:
            return None
        score += 4 * len(hits) + (2 if hits and len(hits) == len(c["ingredients"]) else 0)
        score += sum(3 if f" {m} " in titre else 1.5 for m in mots)
        pourquoi += [S.libelle(h) for h in hits]
        for k in c["categories"]:
            ok = _categorie_ok(r, titre, k)
            if ok < 0 and strict:
                return None
            score += 3 if ok > 0 else -1
        a_hits = 0
        for k, mots_a in amb.items():
            n = sum(1 for w in mots_a if f" {w} " in tout)
            if n:
                a_hits += 1
                score += 1.5 + 0.6 * min(n, 3)
                pourquoi.append(AMBIANCES[k][0])
        if strict and amb and not a_hits and not (hits or mots):
            return None
        if c["temps_max"]:
            score += 0.8 if tm else -1
            if tm:
                pourquoi.append(f"⏱ {tm} min")
        if c["facile"]:
            score += (1 if len(r.get("ingredients", [])) <= 8 else 0) + (0.5 if 0 < tm <= 45 else 0)
        # frigo
        if prods and st:
            ont = [p for p in prods if S._correspond(st, p)]
            cover = len(ont) / len(prods)
            if c["frigo"]:
                if strict and not ont:
                    return None
                score += 6 * cover + 0.6 * len(ont)
                if ont:
                    pourquoi.append(f"🧊 {len(ont)}/{len(prods)} au frigo")
            else:
                score += 0.8 * cover
        elif c["frigo"] and strict:
            return None
        # saison
        ds = [p for p in prods if p in saison]
        if ds:
            score += (1.2 if c["saison"] else 0.3) * min(3, len(ds))
            if c["saison"]:
                pourquoi.append("🌱 " + ", ".join(S.libelle(p) for p in ds[:2]))
        elif c["saison"] and strict and not (hits or mots):
            return None
        # goûts
        aff = max(0.0, affs.get(r["id"], 0)) / aff_max
        score += (5 if c["aime"] else 1.5) * aff
        if r["favori"]:
            score += 3 if c["favoris"] or c["aime"] else 0.8
            pourquoi.append("❤ favori")
        elif c["favoris"] and strict:
            return None
        if r["note"]:
            score += 0.4 * (r["note"] - 3) * (2 if c["aime"] else 1)
        if c["nouveau"]:
            if r.get("cuisinee"):
                if strict:
                    return None
            else:
                score += 2
                pourquoi.append("🆕 jamais faite")
        elif r.get("cuisinee_le") and maint - r["cuisinee_le"] < 5 * 86400:
            score -= 0.5                                   # faite il y a quelques jours
        return score, list(dict.fromkeys(pourquoi))

    for strict in (True, False):
        notes = []
        for r in rs:
            n = noter(r, strict)
            if n:
                notes.append((n[0], r, n[1]))
        if notes or not strict:
            break
    notes.sort(key=lambda x: -x[0])
    return {"comprehension": c, "puces": puces(c), "approche": not strict,
            "recettes": [{**S._resume(r), "pourquoi": p[:4], "score": round(s, 2)} for s, r, p in notes[:limite]],
            "requete_web": requete_web(c)}


# ════════════════════════════════════════════════════════════ web
_WEB_REGIMES = {"vegetarien": "végétarien", "vegan": "vegan", "sansgluten": "sans gluten", "sanslactose": "sans lactose"}
_WEB_CATS = {"dessert": "dessert", "entree": "entrée", "apero": "apéritif", "soupe": "soupe", "salade": "salade",
             "petitdej": "brunch", "boisson": "cocktail"}
_WEB_AMB = {"reconfortant": "gratin", "leger": "léger", "frais": "salade", "epice": "épicé", "asiatique": "asiatique",
            "italien": "italien", "mexicain": "mexicain", "oriental": "oriental", "festif": "fête",
            "economique": "économique", "gourmand": "gourmand", "enfants": "enfants"}


def requete_web(c: dict) -> str:
    """Quelques mots que les sites de recettes comprennent (« poulet curry rapide »)."""
    mots = [S.libelle(i) for i in c["ingredients"][:3]] + c["mots"][:2]
    if c["frigo"] and len(mots) < 2:
        frais = [s["produit"] for s in S.stock() if courses.rayon(s["produit"]) != "Épicerie"]
        mots += [S.libelle(p) for p in frais[:2] if S.libelle(p) not in mots]
    mots += [_WEB_CATS[k] for k in c["categories"] if k in _WEB_CATS][:1]
    if c["ambiances"] and len(mots) < 3:
        mots.append(_WEB_AMB[c["ambiances"][0]])
    mots += [_WEB_REGIMES[k] for k in c["regimes"] if k in _WEB_REGIMES][:1]
    if c["temps_max"] and c["temps_max"] <= 30 and len(mots) < 4:
        mots.append("rapide")
    if c["saison"] and not c["ingredients"]:
        mots += [x for x in S.requetes_web(n=2)[-1:] if x not in mots]
    if not mots:
        mots = S.requetes_web(n=1)
    return " ".join(dict.fromkeys(mots))


def filtrer_web(c: dict, resultats: list[dict]) -> list[dict]:
    """Écarte les résultats web dont le titre contient un ingrédient exclu."""
    exclus = set(c["exclus"])
    for k in c["regimes"]:
        exclus |= REGIMES[k][2]
    return [r for r in resultats
            if not any(f" {courses.cle(x)} " in _norm(r.get("titre", "")) for x in exclus)]
