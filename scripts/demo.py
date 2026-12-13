#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Remplit une bibliothèque de démonstration (captures d'écran du README).

    DATA_DIR=/tmp/demo python scripts/demo.py

Les « photos » sont des illustrations générées (emoji sur dégradé) : aucune
image tierce n'est embarquée dans le dépôt."""
import os, sys, time, random
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "webapp"))
from PIL import Image, ImageDraw, ImageFont
from recettes import db

EMOJI_FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"

R = [
 ("Gratin dauphinois", "🥔", ("#f6c77a", "#c9772f"), "Accompagnement", 6, 20, 75, 5, True, ["hiver", "famille"],
  ["1,5 kg de pommes de terre à chair ferme", "50 cl de crème entière", "50 cl de lait entier", "2 gousses d'ail", "30 g de beurre", "1 pincée de noix de muscade", "Sel, poivre"],
  ["Préchauffer le four à 150 °C.", "Éplucher les pommes de terre et les trancher finement sans les rincer.", "Chauffer lait, crème, ail écrasé et muscade ; y cuire les pommes de terre 10 minutes.", "Verser dans un plat frotté d'ail et beurré, parsemer de noisettes de beurre.", "Cuire 1 h 15 jusqu'à ce que le dessus soit bien doré."],
  "Un soupçon de gruyère sur le dessus les soirs de fête.", "marmiton.org"),
 ("Crêpes de la Chandeleur", "🥞", ("#ffe1a8", "#f0a04b"), "Dessert", 4, 10, 20, 5, True, ["enfants", "goûter"],
  ["250 g de farine", "4 œufs", "50 cl de lait", "1 pincée de sel", "2 cuillères à soupe de sucre", "50 g de beurre fondu"],
  ["Mélanger farine, sucre et sel, creuser un puits.", "Ajouter les œufs puis le lait petit à petit en fouettant.", "Incorporer le beurre fondu, laisser reposer 1 heure.", "Cuire dans une poêle chaude légèrement graissée."],
  "Un trait de rhum ambré dans la pâte.", "maison"),
 ("Poulet basquaise", "🍗", ("#ffb199", "#d9534f"), "Plat principal", 4, 25, 50, 4, True, ["été"],
  ["1 poulet découpé en 8", "3 poivrons de couleurs", "4 tomates", "2 oignons", "2 gousses d'ail", "1 piment d'Espelette", "10 cl de vin blanc", "Huile d'olive"],
  ["Dorer les morceaux de poulet dans l'huile, réserver.", "Faire fondre oignons et poivrons en lanières.", "Ajouter tomates, ail, piment et vin blanc.", "Remettre le poulet, couvrir et mijoter 45 minutes."],
  "", "750g.com"),
 ("Soupe de potiron", "🎃", ("#ffc785", "#e07a1f"), "Entrée", 6, 15, 30, 4, False, ["hiver", "végétarien"],
  ["1 kg de potiron", "2 pommes de terre", "1 oignon", "1 l de bouillon de légumes", "10 cl de crème", "Muscade"],
  ["Éplucher et couper les légumes en cubes.", "Faire revenir l'oignon puis ajouter les légumes et le bouillon.", "Cuire 25 minutes et mixer avec la crème."],
  "", "cuisineaz.com"),
 ("Tarte tatin", "🍎", ("#ffd59e", "#b5651d"), "Dessert", 8, 30, 45, 5, True, ["automne"],
  ["1 pâte brisée", "8 pommes", "150 g de sucre", "80 g de beurre demi-sel"],
  ["Faire un caramel avec le sucre et le beurre directement dans le moule.", "Ranger les quartiers de pommes serrés sur le caramel.", "Couvrir de pâte, cuire 45 minutes à 190 °C.", "Retourner tiède sur un plat."],
  "Pommes Reinette ou Boskoop.", "marmiton.org"),
 ("Risotto aux champignons", "🍄", ("#e8d9c0", "#8b6f47"), "Plat principal", 4, 10, 25, 4, False, ["végétarien"],
  ["300 g de riz arborio", "400 g de champignons", "1 échalote", "1 l de bouillon chaud", "10 cl de vin blanc", "50 g de parmesan", "30 g de beurre"],
  ["Nacrer le riz avec l'échalote.", "Déglacer au vin blanc.", "Ajouter le bouillon louche par louche en remuant.", "Incorporer champignons poêlés, parmesan et beurre."],
  "", "cuisine.journaldesfemmes.fr"),
 ("Salade niçoise", "🥗", ("#c8f0b0", "#4f9a3a"), "Entrée", 4, 20, 10, 3, False, ["été", "rapide"],
  ["4 tomates", "200 g de haricots verts", "4 œufs", "1 boîte de thon", "12 olives noires", "8 filets d'anchois", "Huile d'olive"],
  ["Cuire les œufs durs et les haricots.", "Disposer tous les ingrédients dans un grand plat.", "Arroser d'huile d'olive au moment de servir."],
  "", "750g.com"),
 ("Croque-monsieur", "🥪", ("#ffe7b3", "#d49a3a"), "Plat principal", 2, 5, 10, 3, False, ["rapide", "enfants"],
  ["4 tranches de pain de mie", "2 tranches de jambon", "80 g d'emmental râpé", "20 cl de béchamel"],
  ["Tartiner le pain de béchamel.", "Garnir de jambon et de fromage.", "Passer 10 minutes au four sous le gril."],
  "", "maison"),
 ("Mousse au chocolat", "🍫", ("#c9a27e", "#5a3520"), "Dessert", 6, 20, 0, 5, True, ["fête"],
  ["200 g de chocolat noir", "6 œufs", "1 pincée de sel", "30 g de sucre"],
  ["Faire fondre le chocolat.", "Mélanger les jaunes au chocolat tiédi.", "Monter les blancs en neige avec le sel et le sucre.", "Incorporer délicatement, réserver 4 heures au frais."],
  "", "marmiton.org"),
 ("Ratatouille", "🍆", ("#d7b8f3", "#7b4fa0"), "Accompagnement", 6, 30, 60, 4, False, ["été", "végétarien"],
  ["2 aubergines", "3 courgettes", "2 poivrons", "4 tomates", "2 oignons", "3 gousses d'ail", "Herbes de Provence", "Huile d'olive"],
  ["Couper tous les légumes en dés.", "Les faire revenir séparément dans l'huile d'olive.", "Réunir le tout avec ail et herbes, mijoter 45 minutes."],
  "", "cuisineaz.com"),
 ("Quiche lorraine", "🥧", ("#fff0b8", "#d8a93b"), "Plat principal", 6, 15, 35, 4, False, ["famille"],
  ["1 pâte brisée", "200 g de lardons", "3 œufs", "20 cl de crème", "20 cl de lait", "Muscade"],
  ["Foncer le moule avec la pâte.", "Faire revenir les lardons et les répartir.", "Battre œufs, crème et lait, verser.", "Cuire 35 minutes à 180 °C."],
  "", "marmiton.org"),
 ("Pad thaï aux crevettes", "🍜", ("#ffd6a5", "#e76f51"), "Plat principal", 2, 15, 10, 0, False, ["asiatique", "rapide"],
  ["150 g de nouilles de riz", "200 g de crevettes", "2 œufs", "100 g de pousses de soja", "2 cuillères à soupe de sauce poisson", "1 citron vert", "Cacahuètes concassées"],
  ["Réhydrater les nouilles.", "Saisir les crevettes au wok, pousser sur le côté et brouiller les œufs.", "Ajouter nouilles, sauce et soja, mélanger vivement.", "Servir avec citron vert et cacahuètes."],
  "", "cookpad.com"),
]


def illustration(emoji, couleurs, chemin):
    W, H = 900, 675
    img = Image.new("RGB", (W, H))
    c1, c2 = (Image.new("RGB", (1, 1), c).getpixel((0, 0)) for c in couleurs)
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(c1, c2)))
    f = ImageFont.truetype(EMOJI_FONT, 109)
    e = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
    ImageDraw.Draw(e).text((80, 80), emoji, font=f, embedded_color=True, anchor="mm")
    e = e.resize((420, 420), Image.LANCZOS)
    img.paste(e, ((W - 420) // 2, (H - 420) // 2), e)
    img.save(chemin, "JPEG", quality=88)


def main():
    db.conn()
    now = int(time.time())
    for i, (t, emo, coul, cat, pers, prep, cuis, note, fav, tags, ing, et, com, src) in enumerate(R):
        r = db.ajouter({
            "url": None if src == "maison" else f"https://www.{src.replace('www.', '')}/demo/{i}",
            "source": src, "titre": t, "categorie": cat, "portions": pers,
            "rendement": f"{pers} personnes", "prep_min": prep, "cuisson_min": cuis,
            "total_min": prep + cuis, "ingredients": ing, "etapes": et, "tags": tags,
            "favori": fav, "note": note, "commentaire": com,
            "note_web": round(random.uniform(4.1, 4.9), 1) if src != "maison" else 0,
            "cree_le": now - i * 86400 * 3})
        illustration(emo, coul, db.IMG_DIR / f"{r['id']}.jpg")
        db.definir_image(r["id"], f"{r['id']}.jpg")
        for _ in range(random.randint(0, 6)):
            db.marquer_imprimee(r["id"])
    print(f"{len(R)} recettes de démo dans {db.DB_PATH}")


if __name__ == "__main__":
    main()
