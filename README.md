<p align="center"><img src="docs/logo.png" width="96" alt="Papillote"></p>

<h1 align="center">Papillote</h1>

<p align="center"><strong>Vos recettes sur ticket de caisse, vos photos sur étiquette.</strong><br>
Un carnet de recettes avec un vrai moteur de recherche qui imprime sur une Epson TM-T88 (80 mm),
un studio photo avec tramage et détourage IA pour Zebra (étiquettes 4×6"),
et un serveur CUPS/AirPrint pour imprimer depuis l'iPhone et le Mac.</p>

<p align="center"><img src="docs/captures/recettes.png" alt="Le carnet de recettes" width="900"></p>

---

## Sommaire

- [Ce que ça fait](#ce-que-ça-fait)
- [Installation avec Dockhand](#installation-avec-dockhand)
- [Installation en ligne de commande](#installation-en-ligne-de-commande)
- [Réglages](#réglages)
- [Synchroniser ses favoris Marmiton](#synchroniser-ses-favoris-marmiton)
- [Envoyer une recette depuis l'iPhone ou le Mac](#envoyer-une-recette-depuis-liphone-ou-le-mac)
- [Matériel](#matériel)
- [Développement](#développement)

## Ce que ça fait

### 🍳 Onglet Recettes

| | |
|---|---|
| <img src="docs/captures/fiche.png" alt="Fiche recette et aperçu du ticket"> | <img src="docs/captures/ticket.png" width="220" alt="Ticket imprimé"> |

- **Recherche plein texte** dans tout le carnet (titre, ingrédients, étapes, étiquettes et notes perso),
  insensible aux accents : « creme » trouve « crème ».
- **Recherche sur le web** en un clic, sur Marmiton, 750g, CuisineAZ, Journal des Femmes et Cookpad en même temps.
  Chaque résultat peut être ajouté au carnet ou **imprimé directement**.
- **Import depuis n'importe quelle adresse** grâce à [recipe-scrapers](https://github.com/hhursev/recipe-scrapers)
  (plus de 700 sites), avec un repli sur le format standard schema.org/Recipe pour les autres.
- **Favoris ❤, notes ★ sur 5, étiquettes et commentaires perso.** Les notes perso s'impriment en bas du ticket.
- **Filtres** : favoris, temps max, note minimale, catégorie, étiquette, site source.
  **Tris** : récentes, pertinence, mieux notées, plus rapides, A → Z, plus imprimées.
- **Ticket sur mesure** : nombre de personnes (les quantités sont recalculées : « 200 g » pour 4 devient « 300 g » pour 6),
  photo tramée, QR code vers la recette d'origine, cases à cocher pour les courses.
  **L'aperçu à l'écran est exactement ce qui sort de l'imprimante.**
- **Saisie manuelle** des recettes de famille, photo personnalisée, export JSON de tout le carnet.
- **Synchronisation des favoris Marmiton** et ajout depuis le menu Partager d'iOS.

| Recherche | Filtres | Sur téléphone |
|---|---|---|
| <img src="docs/captures/recherche.png" alt="Recherche"> | <img src="docs/captures/filtres.png" alt="Filtres"> | <img src="docs/captures/mobile.png" width="180" alt="Mobile"> <img src="docs/captures/mobile-fiche.png" width="180" alt="Mobile, fiche"> |

### 🎨 Onglet Images

Le studio de tramage d'origine, inchangé : glisser des photos, détourage IA (rembg), tramage Atkinson ou
Floyd-Steinberg calibré pour le papier thermique, galerie, impression bit-perfect sur la Zebra (EPL2, 800×1200 px)
ou l'Epson (512 px de large).

<img src="docs/captures/images.png" alt="Studio d'images" width="700">

### 🧩 Onglet Autres

Les tickets à thème : météo (Météo-France), sudoku, labyrinthe, morpion, feuille de score, citation, bande dessinée.
Plus les routes `/ticket/wifi` et `/ticket/log` pour Home Assistant.

<img src="docs/captures/autres.png" alt="Autres tickets" width="700">

## Installation avec Dockhand

Les images sont construites automatiquement par GitHub Actions pour **amd64 et arm64** et publiées sur GHCR :

| Image | Contenu |
|---|---|
| `ghcr.io/dominolechat/papillote-web:latest` | Application web avec détourage IA (~1,2 Go) |
| `ghcr.io/dominolechat/papillote-web:latest-lite` | Sans IA, 10× plus légère |
| `ghcr.io/dominolechat/papillote-cups:latest` | CUPS + AirPrint, files `zebra` et `epson` |

1. **Accès aux images.** Le dépôt est privé, donc les images aussi. Deux possibilités :
   - rendre les deux paquets publics (GitHub → *Packages* → `papillote-web` / `papillote-cups` → *Package settings* → *Change visibility*) ;
   - ou, dans Dockhand, *Settings → Registries*, ajouter `ghcr.io` avec votre identifiant GitHub
     et un [jeton](https://github.com/settings/tokens) ayant le droit `read:packages`.
2. Dans Dockhand, **Stacks → Ajouter → depuis Git** :
   - dépôt `https://github.com/DominoLeChat/papillote` (avec un jeton `repo` s'il est privé),
   - branche `main`, fichier `compose.yaml`.
3. Dans l'onglet **Environment** de la stack, renseignez ce qui vous concerne (voir [Réglages](#réglages)),
   par exemple vos coordonnées pour la météo.
4. **Déployer.** L'application répond sur `http://<serveur>:8080`, l'administration CUPS sur `https://<serveur>:631`.

Pour suivre les mises à jour, activez la synchro Git de la stack (ou un webhook) : chaque push sur `main`
reconstruit les images, et un redéploiement récupère `latest`.

> **Vous venez de l'ancienne version ?** La galerie était dans `./data`. Mettez `PAPILLOTE_DATA=/chemin/vers/data`
> pour réutiliser ce dossier tel quel : la galerie et le modèle IA y sont repris, et le carnet de recettes s'y ajoute.

## Installation en ligne de commande

```bash
git clone https://github.com/DominoLeChat/papillote && cd papillote
docker compose up -d                                              # images GHCR
docker compose -f compose.yaml -f compose.build.yaml up -d --build  # ou construction locale
```

## Réglages

Toutes les variables sont facultatives.

| Variable | Défaut | Rôle |
|---|---|---|
| `PAPILLOTE_VERSION` | `latest` | `latest-lite` pour l'image sans IA, ou une version (`1.0.0`) |
| `PAPILLOTE_PORT` | `8080` | Port de l'interface web |
| `PAPILLOTE_DATA` | volume `papillote-data` | Dossier des données (carnet, photos, galerie, modèle IA) |
| `EPSON_DEVICE` | `/dev/ttyUSB0` | Adaptateur série de l'Epson |
| `EPSON_BAUD` | `19200` | Doit correspondre aux DIP switches de l'imprimante |
| `ZEBRA_SPEED` / `ZEBRA_DENSITY` | `1` / `12` | Vitesse et noirceur de la Zebra |
| `CUPS_ADMIN_PASSWORD` | `print` | Mot de passe de l'utilisateur `admin` de CUPS |
| `METEO_LAT` / `METEO_LON` / `METEO_VILLE` | Paris | Ville par défaut du ticket météo |
| `WIFI_SSID` | `Invités` | Réseau affiché sur le ticket wifi |
| `MARMITON_SYNC_HEURES` | `0` | Synchro automatique des favoris Marmiton toutes les N heures (0 = manuelle) |
| `RECETTES_SOURCES` | sites FR | Liste JSON des sites interrogés par « Sur le web » (voir `webapp/recettes/recherche_web.py`) |
| `OMP_NUM_THREADS` | `4` | Cœurs utilisés par le détourage IA |

## Synchroniser ses favoris Marmiton

Marmiton n'a pas d'API publique. Papillote lit donc votre carnet comme le ferait votre navigateur,
avec votre cookie de session :

1. Sur marmiton.org, connectez-vous et ouvrez votre carnet de recettes. Copiez l'adresse de la page.
2. Ouvrez les outils de développement (Safari : *Développement → Afficher l'inspecteur web*),
   onglet **Réseau**, rechargez la page, cliquez la première requête et copiez la valeur de l'en-tête **Cookie**.
3. Dans Papillote : **＋ → Synchro Marmiton & partage**, collez les deux, puis **Enregistrer et synchroniser**.

Toutes les recettes du carnet arrivent en ❤ favori. Une recette déjà présente est mise à jour
sans toucher à vos notes, étiquettes et commentaires. Quand le cookie expire, la synchro l'indique : recollez-en un neuf.
Le cookie reste sur votre serveur, dans `recettes.db`.

<img src="docs/captures/reglages.png" alt="Synchro Marmiton" width="700">

## Envoyer une recette depuis l'iPhone ou le Mac

- **Favori de navigateur** : dans **＋ → Synchro Marmiton & partage**, glissez le bouton « ＋ Papillote »
  dans la barre de favoris. Sur n'importe quelle page de recette, un clic l'ajoute au carnet.
- **Raccourci iOS** : créez un raccourci qui *reçoit des URL depuis la feuille de partage*, puis *Ouvrir l'URL*
  `http://<serveur>:8080/ajouter?url=[Entrée du raccourci]`. Ajoutez `&imprimer=1` pour imprimer dans la foulée.

## Matériel

| Imprimante | Liaison | Langage | File CUPS |
|---|---|---|---|
| Epson TM-T88II | Série via adaptateur USB CH340, DTR/DSR | ESC/POS, 512 px, 42 colonnes | `epson` (filtre maison `pdftoescpos`) |
| Zebra LP2844 | USB | EPL2, 203 dpi, 4×6" | `zebra` |

Les tickets de recettes partent directement sur le port série (sans passer par CUPS) pour un texte en police
native, net et rapide. Les deux files CUPS sont partagées en AirPrint pour imprimer des PDF depuis l'iPhone et le Mac.

## Développement

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r webapp/requirements.txt pytest
pytest                                    # tests
DATA_DIR=/tmp/demo python scripts/demo.py # carnet de démonstration (captures d'écran)
DATA_DIR=/tmp/demo PORT=8080 python webapp/app.py
```

```
webapp/
  app.py            serveur Flask (images, galerie, plugins)
  recettes/         onglet Recettes : base SQLite + FTS5, import, recherche web, Marmiton, mise en page du ticket
  plugins/          tickets de l'onglet Autres (un fichier = un ticket)
  static/           interface (recettes.js, images.js, app.css)
cups/               image CUPS + AirPrint
compose.yaml        stack pour Dockhand / docker compose
```
