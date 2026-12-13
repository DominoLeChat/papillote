<p align="center"><img src="docs/logo.png" width="96" alt="Papillote"></p>

<h1 align="center">Papillote</h1>

<p align="center"><a href="https://github.com/DominoLeChat/papillote/actions/workflows/images.yml"><img src="https://github.com/DominoLeChat/papillote/actions/workflows/images.yml/badge.svg" alt="Images Docker"></a></p>

<p align="center"><strong>Vos recettes sur ticket de caisse, vos photos sur étiquette.</strong><br>
Un carnet de recettes avec un vrai moteur de recherche, un studio photo avec tramage et détourage IA,
et AirPrint pour imprimer depuis l'iPhone et le Mac. Pour imprimantes à tickets (ESC/POS) et
à étiquettes (Zebra ZPL/EPL2, TSPL, Dymo, Brother…). Une image, dix lignes de configuration.</p>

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

Déployez et ouvrez `http://<serveur>:8080`. Créez d'abord le **compte administrateur**, puis un **assistant** vous guide :
il détecte les imprimantes branchées en USB, en série ou sur le réseau, propose le bon modèle, imprime
une page de test, puis vous laisse choisir les fonctions voulues (photos, tickets à thème, AirPrint,
météo, wifi, synchro Marmiton). C'est tout : aucune variable d'environnement, aucun fichier à éditer.

| Bienvenue | Détection | Fonctions |
|---|---|---|
| <img src="docs/captures/bienvenue.png" alt="Assistant : bienvenue"> | <img src="docs/captures/bienvenue-tickets.png" alt="Assistant : imprimante à tickets"> | <img src="docs/captures/bienvenue-fonctions.png" alt="Assistant : fonctions"> |

Tout reste modifiable ensuite dans **⚙️ Réglages**, où l'assistant peut aussi être relancé.

> Image sans détourage IA, 10× plus légère : `ghcr.io/dominolechat/papillote:latest-lite`.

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
| <img src="docs/captures/recherche.png" alt="Recherche"> | <img src="docs/captures/filtres.png" alt="Filtres"> | <img src="docs/captures/mobile.png" width="180" alt="Mobile"> <img src="docs/captures/mobile-reglages.png" width="180" alt="Mobile, réglages"> |

### 🎨 Onglet Images

Glisser des photos, détourage IA (rembg), tramage Atkinson ou Floyd-Steinberg calibré pour le papier
thermique, galerie, impression au point près. Pas besoin de choisir l'imprimante avant : chaque photo est
préparée d'un coup pour toutes vos imprimantes (rouleau de tickets, étiquettes…), chacune à son format
et avec ses propres réglages. Une petite barre propose ensuite d'imprimer, sur l'imprimante de votre choix.

<img src="docs/captures/images-versions.png" alt="Une version par imprimante" width="700">

<img src="docs/captures/images.png" alt="Studio d'images" width="700">

### 🧩 Onglet Autres

Les tickets à thème : météo (Météo-France), sudoku, labyrinthe, morpion, feuille de score, citation, bande dessinée.
Ils s'adaptent à la largeur du rouleau (58 ou 80 mm). Plus les routes `/ticket/wifi` et `/ticket/log` pour Home Assistant
(avec un jeton d'accès, voir plus bas).

<img src="docs/captures/autres.png" alt="Autres tickets" width="700">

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

Dans **Mon compte**, chacun voit ses appareils connectés et peut créer des **jetons d'accès** pour les
automatisations. Exemple pour Home Assistant :

```yaml
rest_command:
  ticket_wifi:
    url: http://<serveur>:8080/ticket/wifi
    method: POST
    headers:
      Authorization: "Bearer pap_…"
```

AirPrint (port 631) ne passe pas par ces comptes : il est fait pour le réseau local, ne l'exposez pas sur Internet.

## Imprimantes compatibles

Tout se règle dans **⚙️ Réglages**. Chaque imprimante a un rôle : **tickets** (rouleau, pour les recettes
et les tickets de l'onglet Autres) ou **étiquettes** (format fixe, pour les photos et les PDF).

| Modèle proposé | Langage | Exemples |
|---|---|---|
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
vitesse réglable selon les DIP switches) et réseau (`socket://192.168.1.50:9100`).

<img src="docs/captures/reglages-imprimantes.png" alt="Réglages des imprimantes" width="800">

<img src="docs/captures/reglages-modifier.png" alt="Modifier une imprimante" width="560">

### AirPrint (iPhone, iPad, Mac)

Chaque imprimante est partagée en AirPrint (désactivable). Depuis l'iPhone, **Partager → Imprimer**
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
- **Sauvegarder** : tout est dans le volume `papillote` (carnet de recettes, photos, galerie, réglages, file CUPS).
  Le carnet s'exporte aussi en JSON depuis le menu ＋ de l'onglet Recettes.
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
  recettes/         onglet Recettes : base SQLite + FTS5, import, recherche web, Marmiton, mise en page du ticket
  plugins/          tickets de l'onglet Autres (un fichier = un ticket)
  static/           interface (recettes.js, images.js, app.css)
compose.yaml        la stack
```
