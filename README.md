<p align="center"><img src="docs/logo.png" width="96" alt="Papillote"></p>

<h1 align="center">Papillote</h1>

<p align="center"><a href="https://github.com/DominoLeChat/papillote/actions/workflows/images.yml"><img src="https://github.com/DominoLeChat/papillote/actions/workflows/images.yml/badge.svg" alt="Images Docker"></a></p>

<p align="center"><strong>Le carnet de recettes de la maison, qui imprime si vous le voulez.</strong><br>
Recherche dans votre carnet et sur le web, favoris et notes, planning des repas, liste de courses
rangée par rayon, mode cuisine pas à pas. En option : impression sur une imprimante classique (A4)
ou thermique (tickets, étiquettes), impressions programmées (météo du matin, blague du goûter, menu du jour),
photos tramées et mini-jeux. Une image Docker, dix lignes de configuration.</p>

<p align="center"><img src="docs/captures/recettes.png" alt="Le carnet de recettes" width="900"></p>

---

## Installation

Dans **Dockhand** (Stacks → Ajouter), ou dans un fichier `compose.yaml` :

```yaml
services:
  papillote:
    image: ghcr.io/dominolechat/papillote:latest
    network_mode: host   # AirPrint (Bonjour) et imprimantes réseau
    privileged: true     # accès aux imprimantes USB et série
    volumes:
      - papillote:/data
    restart: unless-stopped

volumes:
  papillote:
```

Déployez et ouvrez `http://<serveur>:8080`. Créez d'abord le **compte administrateur**, puis un **assistant** vous guide.
Il demande quelles imprimantes vous avez (**aucune** est une réponse valable : chaque fiche se télécharge alors en PDF),
les détecte en USB, en série ou sur le réseau, propose le bon modèle et imprime une page de test.
Il vous laisse ensuite activer les modules facultatifs. Aucune variable d'environnement, aucun fichier à éditer.

| Bienvenue | Fonctions |
|---|---|
| <img src="docs/captures/bienvenue.png" alt="Assistant : quelles imprimantes ?"> | <img src="docs/captures/bienvenue-fonctions.png" alt="Assistant : fonctions"> |

Tout reste modifiable ensuite dans **⚙️ Réglages**, où l'assistant peut aussi être relancé.

> Image sans détourage IA, 10× plus légère : `ghcr.io/dominolechat/papillote:latest-lite`.

## Ce que ça fait

### 🍳 Recettes

| | |
|---|---|
| <img src="docs/captures/fiche.png" alt="Fiche recette et aperçu du ticket"> | <img src="docs/captures/ticket.png" width="220" alt="Ticket imprimé"> |

- **Recherche plein texte** dans tout le carnet (titre, ingrédients, étapes, étiquettes et notes perso),
  insensible aux accents : « creme » trouve « crème ».
- **Recherche sur le web** en un clic, sur Marmiton, 750g, CuisineAZ, Journal des Femmes et Cookpad en même temps.
- **Import depuis n'importe quelle adresse** grâce à [recipe-scrapers](https://github.com/hhursev/recipe-scrapers)
  (plus de 700 sites), avec un repli sur le format standard schema.org/Recipe pour les autres.
- **Favoris ❤, notes ★ sur 5, étiquettes et notes perso**, saisie manuelle des recettes de famille, photo personnalisée.
- **Filtres** : favoris, temps max, note minimale, catégorie, étiquette, site source.
  **Tris** : récentes, pertinence, mieux notées, plus rapides, A → Z, plus cuisinées, pas faites depuis longtemps.
- **Nombre de personnes ajustable** : les quantités sont recalculées (« 200 g » pour 4 devient « 300 g » pour 6).
- Depuis chaque fiche : **👨‍🍳 Cuisiner**, **📅 Planifier**, **🛒 Aux courses**, **📄 PDF** et, si vous avez une imprimante, **🖨 Imprimer**.
- **Synchronisation des favoris Marmiton**, ajout depuis le menu Partager d'iOS, export et import JSON du carnet.

### 💡 Idées : quoi cuisiner ?

L'onglet **Idées** (dans Recettes) propose des plats selon ce que vous avez et ce que vous aimez :

- **La recherche comprend vos envies** : tapez simplement ce qui vous ferait plaisir dans la recherche du carnet,
  par exemple « un plat réconfortant avec ce que j'ai au frigo, sans champignons », « rapide et léger sans fromage »,
  « dessert au chocolat », « végétarien épicé » ou « asiatique avec du poulet ». Papillote comprend les ingrédients
  voulus ou exclus (« sans », « pas de », « je n'aime pas »), les régimes (végétarien, vegan, sans gluten, sans porc…),
  le temps (« rapide », « en 20 minutes »), le type de plat, l'ambiance (réconfortant, léger, épicé, italien, festif…),
  le frigo, la saison et vos goûts. Une ligne discrète sous la recherche affiche ce qu'il a compris, et
  **🌐 Sur le web** cherche avec les mots qui conviennent aux sites de recettes. Tout reste local, sans service d'IA.
- **Frigo et placard** : tapez ce qu'il reste (« 3 tomates, des œufs, un fond de crème »). Papillote montre les recettes de votre carnet que vous pouvez faire, ce que vous avez déjà et ce qu'il manque. Un clic sur 🛒 ajoute les ingrédients manquants aux courses.
- **Vos goûts** : Papillote apprend de vos favoris, de vos notes et des recettes cuisinées. Il en tire les ingrédients que vous aimez, sans compter le beurre, l'ail ou l'oignon.
- **À refaire** : vos favoris et recettes bien notées que vous n'avez pas faites depuis longtemps.
- **De saison** : les recettes avec les fruits et légumes du mois.
- **Jamais essayées** : les recettes de votre carnet jamais cuisinées, classées selon vos goûts.
- **Nouvelles idées sur le web** : des recettes que vous n'avez pas encore, trouvées à partir de vos ingrédients préférés et des produits de saison.
- **🎲 Surprends-moi** : une recette au hasard, choisie parmi celles qui ont des chances de vous plaire.
- Dans le **Planning**, **✨ Remplir la semaine** propose un plat pour chaque soir encore libre. Papillote écarte les desserts et les recettes mal notées, privilégie les plats de saison et ceux que vous n'avez pas faits depuis longtemps, et varie les catégories.
- Dans les **Courses**, **🧊 Ranger les achats au frigo** déplace les articles cochés vers le frigo, pour que les idées en tiennent compte.
- **📥 Importer** (carte du frigo) range au frigo vos dernières courses en ligne : collez le détail d'une commande
  Intermarché, Leclerc ou Auchan, ou déposez la facture PDF ou l'e-mail de confirmation. Papillote ne garde que
  les produits alimentaires reconnus (pas la lessive ni les totaux) et vous laisse décocher avant de ranger.
  En option, il relève lui-même votre boîte mail toutes les 6 heures (IMAP, avec un **mot de passe d'application**,
  en lecture seule) et range les produits de chaque nouvelle commande.

| Ordinateur | Téléphone |
|---|---|
| <img src="docs/captures/idees.png" alt="Idées de recettes"> | <img src="docs/captures/mobile-idees.png" width="260" alt="Idées sur téléphone"> |

### 📅 Planning des repas

Midi et soir, semaine par semaine. Une recette du carnet ou un simple texte (« restes », « pizza »),
le nombre de personnes, et un glisser-déposer pour changer de jour. En un clic, tous les ingrédients de la semaine
partent dans la liste de courses. Le menu s'imprime (ticket ou A4) ou se télécharge en PDF pour le frigo.

<img src="docs/captures/planning.png" alt="Planning des repas" width="900">

### 🛒 Liste de courses

Partagée par toute la maison et mise à jour toute seule. Les ingrédients sont analysés et **les quantités s'additionnent**
(200 g + 300 g de farine = 500 g), puis rangés **par rayon** : fruits et légumes, boucherie, crèmerie, épicerie…
On coche au magasin, sur son téléphone. La liste s'imprime aussi, sur ticket ou en A4.

**🚗 Drive** : choisissez Intermarché, E.Leclerc Drive (avec l'adresse de votre magasin) ou Auchan. Chaque article
reçoit un bouton 🛒 qui ouvre la recherche du drive avec un terme nettoyé (« 4 grosses tomates bien mûres » → « tomates »),
dans votre navigateur où vous êtes déjà connecté : ajoutez au panier, revenez, l'article est coché. 📌 retient votre
produit habituel pour l'ouvrir directement la fois suivante. Ces enseignes n'ont pas d'API publique (Jow passe par des
accords commerciaux) : Papillote ne se connecte jamais à votre compte drive. Les adresses de recherche se modifient
dans les réglages du drive si un site change les siennes.

| Ordinateur | Téléphone |
|---|---|
| <img src="docs/captures/courses.png" alt="Liste de courses"> | <img src="docs/captures/mobile-courses.png" width="260" alt="Liste de courses sur téléphone"> |

### 👨‍🍳 Mode cuisine

Plein écran, une étape à la fois en gros caractères, à faire défiler d'un geste. Les durées du texte
(« cuire 25 minutes ») deviennent des **minuteurs** qui sonnent et vibrent. L'écran reste allumé et les ingrédients
se cochent au fur et à mesure.

| | |
|---|---|
| <img src="docs/captures/cuisine.png" alt="Mode cuisine"> | <img src="docs/captures/mobile-cuisine.png" width="260" alt="Mode cuisine sur téléphone"> |

### 🖨 Impressions (facultatif)

- **Imprimante classique** (jet d'encre ou laser, A4 ou Letter) : une jolie fiche recette avec photo, ingrédients
  à cocher, étapes numérotées et QR code. Les modèles réseau récents (AirPrint, IPP Everywhere) marchent sans pilote.
- **Imprimante à tickets** : la recette sur rouleau 58 ou 80 mm. **L'aperçu à l'écran est exactement ce qui sort de l'imprimante.**
- **Impressions programmées** : choisissez les jours, l'heure et l'imprimante. Par exemple la météo (Météo-France) à 7 h 30 en semaine,
  une blague au goûter (la réponse est imprimée tête en bas), le menu du jour à 11 h, la liste de courses le samedi matin.
- **Petits tickets à la demande** : météo, blague du jour, citation, bande dessinée.

| Fiche A4 | Impressions programmées |
|---|---|
| <img src="docs/captures/fiche-a4.png" alt="Fiche A4"> | <img src="docs/captures/impressions.png" alt="Impressions programmées"> |

### 🧩 Modules facultatifs (désactivés par défaut)

À activer dans **⚙️ Réglages → Modules** :

- **🎨 Photos** : glisser des photos, détourage IA (rembg), tramage Atkinson ou Floyd-Steinberg calibré pour le papier
  thermique, galerie. Chaque photo est préparée d'un coup pour toutes vos imprimantes thermiques ; l'original part
  tel quel, en couleur, sur l'imprimante classique.
- **🎲 Mini-jeux** : sudoku, labyrinthe, morpion, feuilles de score, adaptés à la largeur du rouleau.

<img src="docs/captures/images-versions.png" alt="Une version par imprimante" width="700">

### 📱 Sur téléphone

| Carnet | Planning |
|---|---|
| <img src="docs/captures/mobile.png" width="280" alt="Carnet sur téléphone"> | <img src="docs/captures/mobile-planning.png" width="280" alt="Planning sur téléphone"> |

## Comptes et accès depuis Internet

Papillote demande toujours une connexion. Le compte administrateur se crée à la première visite, et
seulement depuis le réseau local : personne ne peut le réclamer à votre place par Internet. Il peut ensuite ajouter d'autres comptes dans **⚙️ Réglages → Comptes**. Les comptes simples
ont accès aux recettes, aux images et aux tickets. Les administrateurs gèrent aussi les imprimantes, les
réglages et les comptes. Le carnet de recettes est commun à toute la maison.

<img src="docs/captures/premier-compte.png" alt="Création du compte administrateur" width="380">

Pour y accéder depuis l'extérieur, mettez Papillote derrière le reverse proxy de votre choix (Cloudflare Tunnel,
Caddy, Traefik, Nginx Proxy Manager…). Il n'y a rien à régler côté Papillote, qui reconnaît le HTTPS du proxy. N'ouvrez pas le port 8080 directement
sur Internet : passez toujours par le proxy.

Ce qui protège la connexion :
- mots de passe hachés en scrypt ;
- sessions aléatoires de 256 bits dans un cookie `HttpOnly`, `SameSite=Lax`, et `Secure` en HTTPS ;
- blocage de 15 minutes après 5 échecs ;
- requêtes venues d'autres sites refusées ;
- un changement de mot de passe déconnecte tous les autres appareils.

Dans **Mon compte**, chacun peut changer son mot de passe et voir ses appareils connectés.

AirPrint (port 631) ne passe pas par ces comptes : il est fait pour le réseau local, ne l'exposez pas sur Internet.

## Imprimantes compatibles

L'impression est facultative. Tout se règle dans **⚙️ Réglages**. Chaque imprimante a un rôle : **classique**
(A4 ou Letter, pour les fiches recettes, menus et listes de courses), **tickets** (rouleau, pour les recettes et
les petits tickets) ou **étiquettes** (format fixe, pour les photos et les PDF).

| Modèle proposé | Langage | Exemples |
|---|---|---|
| Imprimante classique A4 / Letter | PDF via CUPS | HP, Canon, Epson, Brother… (AirPrint / IPP Everywhere sans pilote, ou pilote CUPS) |
| Ticket 80 mm (576 points) | ESC/POS | Epson TM-T20, TM-T88V/VI, TM-m30, Xprinter, Munbyn, Rongta… |
| Ticket 80 mm (512 points) | ESC/POS | Epson TM-T88II/III/IV |
| Ticket 58 mm (384 points) | ESC/POS | Petites imprimantes 58 mm USB ou série |
| Étiquettes Zebra 203 / 300 dpi | ZPL | GK420d, GX420d, ZD220, ZD420, ZD421, LP2844-Z… |
| Étiquettes Zebra 203 dpi | EPL2 | LP2844, TLP2844 |
| Étiquettes 203 dpi | TSPL | Munbyn, iDPRT, Xprinter XP-420B, HPRT, TSC… |
| Autre imprimante | Pilote CUPS | Dymo LabelWriter, Brother P-touch/QL, imprimantes IPP Everywhere… |

La largeur du rouleau, la taille des étiquettes, la résolution, la noirceur, la vitesse, la page de codes
(accents) et le massicot sont réglables pour chaque imprimante.

**Liaisons** : USB (`usb://…`, détecté automatiquement), série (`serial:/dev/ttyUSB0?baud=19200`,
vitesse réglable selon les DIP switches) et réseau (`socket://192.168.1.50:9100`, ou `ipp://192.168.1.20/ipp/print`
pour une imprimante de bureau).

<img src="docs/captures/reglages-imprimantes.png" alt="Réglages des imprimantes" width="800">

<img src="docs/captures/reglages-modifier.png" alt="Modifier une imprimante" width="560">

### AirPrint (iPhone, iPad, Mac)

Le partage AirPrint se règle imprimante par imprimante, dans l'assistant ou d'un clic dans **⚙️ Réglages → Imprimantes**. Depuis l'iPhone, **Partager → Imprimer**
puis choisissez-la : un PDF d'étiquette UPS part sur la Zebra, un document sur l'imprimante à tickets,
recadré au bon format.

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

<img src="docs/captures/marmiton.png" alt="Synchro Marmiton" width="700">

## Envoyer une recette depuis l'iPhone ou le Mac

- **Favori de navigateur** : dans **＋ → Synchro Marmiton & partage**, glissez le bouton « ＋ Papillote »
  dans la barre de favoris. Sur n'importe quelle page de recette, un clic l'ajoute au carnet.
- **Raccourci iOS** : créez un raccourci qui *reçoit des URL depuis la feuille de partage*, puis *Ouvrir l'URL*
  `http://<serveur>:8080/ajouter?url=[Entrée du raccourci]`. Ajoutez `&imprimer=1` pour imprimer dans la foulée.

## Mettre à jour, sauvegarder, migrer

- **Mettre à jour** : redéployez la stack (Dockhand : *Pull & redeploy*). Les images sont reconstruites à chaque modification.
  Papillote vérifie toutes les 12 h s'il existe une version plus récente. Si c'est le cas, une pastille discrète
  apparaît sur ⚙️ Réglages, avec la liste des nouveautés. Seuls les administrateurs la voient, et elle se désactive
  dans les préférences. La vérification passe par l'API publique de GitHub et n'envoie aucune donnée.
- **Sauvegarder** : tout est dans le volume `papillote` (carnet, photos, planning, courses, comptes, réglages).
  **⚙️ Réglages → Sauvegarde** télécharge le tout dans un zip ; pour restaurer, décompressez-le dans le volume
  et redémarrez. Le carnet seul s'exporte et se réimporte en JSON depuis le menu ＋ de l'onglet Recettes.
- **Fuseau horaire** : les impressions programmées suivent celui des Réglages (Europe/Paris par défaut).
- **Vous venez de l'ancienne version (deux conteneurs)** ? Remplacez `papillote:/data` par le chemin de votre
  ancien dossier `data` (par exemple `/srv/print/data:/data`) : la galerie et le modèle IA sont repris.
  Ajoutez ensuite vos imprimantes dans les Réglages.

## Développement

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r webapp/requirements.txt pytest
pytest                                    # tests
DATA_DIR=/tmp/demo python scripts/demo.py # carnet de démonstration (captures d'écran)
DATA_DIR=/tmp/demo PORT=8080 python webapp/app.py
# PAPILLOTE_AUTH=0 désactive la connexion : pour le développement uniquement

# Image Docker construite localement
docker compose -f compose.yaml -f compose.build.yaml up -d --build
```

```
Dockerfile          image unique : application + CUPS + AirPrint
docker/             démarrage du conteneur et filtre CUPS générique (PDF -> ESC/POS, ZPL, EPL2, TSPL)
webapp/
  app.py            serveur Flask (images, galerie, plugins, réglages)
  imprimantes.py    modèles, configuration, encodage et envoi aux imprimantes
  documents.py      fiches A4 en PDF (recette, menu, liste de courses)
  programmes.py     impressions programmées
  recettes/         carnet (SQLite + FTS5), import, recherche web, Marmiton, ticket,
                    planning.py, courses.py (analyse des ingrédients, rayons)
  plugins/          petits tickets de l'onglet Impressions (un fichier = un ticket)
  static/           interface (recettes.js, organisation.js, images.js, reglages.js, app.css)
compose.yaml        la stack
```
