/* ═══════════ Assistant de premier démarrage ═══════════
   S'ouvre tant que l'assistant n'a pas été terminé (config.bienvenue).
   Étapes : bienvenue (quelles imprimantes ?) → une étape par imprimante
   cochée → fonctions → c'est prêt. Relançable depuis les Réglages. */

const B = { etape: 0, detectees: null, roles: [] };
const ROLES_BV = {
  ticket: { court: 'Tickets', titre: '🧾 Votre imprimante à tickets',
    intro: 'Pour les recettes sur ticket, la météo, les blagues… : rouleau 58 ou 80 mm (Epson TM, Xprinter, Munbyn…).' },
  page: { court: 'Classique', titre: '🖨 Votre imprimante classique',
    intro: 'Jet d\'encre ou laser (HP, Canon, Epson, Brother…) : fiches recettes A4, listes de courses, menus. Les modèles réseau récents fonctionnent sans pilote.' },
  etiquette: { court: 'Étiquettes', titre: '🏷 Votre imprimante à étiquettes',
    intro: 'Pour les photos et les étiquettes d\'expédition : Zebra, TSPL (Munbyn, iDPRT…), Dymo, Brother…' },
};
const etapesBv = () => ['Bienvenue', ...B.roles.map(r => ROLES_BV[r].court), 'Fonctions', 'Prêt'];

function ouvrirBienvenue() {
  B.etape = 0; B.detectees = null;
  B.roles = ['ticket', 'page', 'etiquette'].filter(r => CONFIG.imprimantes.some(p => p.role === r));
  ouvrir('d_bienvenue');
  etapeBienvenue();
}

function cadre(html, pied) {
  $('#bv_points').innerHTML = etapesBv().map((e, i) =>
    `<span class="${i === B.etape ? 'on' : i < B.etape ? 'fait' : ''}">${i < B.etape ? '✓' : i + 1}<small>${e}</small></span>`).join('');
  $('#bv_contenu').innerHTML = html;
  $('#bv_pied').innerHTML = pied;
}
const aller = n => {
  B.etape = n;
  const fin = B.roles.length + 1;
  if (n === 0) etapeBienvenue();
  else if (n < fin) etapeImprimante(B.roles[n - 1]);
  else if (n === fin) etapeFonctions();
  else etapeFin();
};

function etapeBienvenue() {
  const coche = r => B.roles.includes(r) ? 'checked' : '';
  cadre(`
    <div class="bv-hero"><img src="/static/favicon.svg" width="88" height="88" alt="">
      <h2>Bienvenue dans Papillote</h2>
      <p>Votre carnet de recettes : recherche sur le web, favoris, planning des repas, liste de courses
         et mode cuisine.<br>Deux minutes pour l'adapter à votre maison.</p></div>
    <p style="text-align:center"><b>Avez-vous une imprimante ?</b> C'est facultatif : sans imprimante,
      chaque fiche se télécharge en PDF.</p>
    <div class="bv-cartes bv-choix">
      <label><input type="checkbox" class="bv-role" value="ticket" ${coche('ticket')}><b>🧾 À tickets</b><span>Recettes et petits tickets sur rouleau 58/80 mm</span></label>
      <label><input type="checkbox" class="bv-role" value="page" ${coche('page')}><b>🖨 Classique</b><span>Jet d'encre ou laser : fiches A4</span></label>
      <label><input type="checkbox" class="bv-role" value="etiquette" ${coche('etiquette')}><b>🏷 À étiquettes</b><span>Zebra, Dymo, Brother… : photos tramées</span></label>
    </div>`,
    `<button class="btn sec" onclick="terminerBienvenue(true)">Passer</button>
     <button class="btn" onclick="choisirRoles()">Continuer →</button>`);
}

function choisirRoles() {
  B.roles = [...document.querySelectorAll('.bv-role:checked')].map(c => c.value);
  aller(1);
}

async function detecterUneFois(forcer = false) {
  if (!B.detectees || forcer) {
    const j = await api('/api/reglages/detecter');
    B.detectees = j.trouvees;
  }
  const pris = new Set(CONFIG.imprimantes.map(p => p.uri));
  return B.detectees.filter(t => !pris.has(t.uri));
}

async function etapeImprimante(role, forcer = false) {
  const deja = CONFIG.imprimantes.filter(p => p.role === role);
  const { titre, intro } = ROLES_BV[role];
  const suivant = `<button class="btn sec" onclick="aller(${B.etape - 1})">← Retour</button>
     <button class="btn" onclick="aller(${B.etape + 1})">${deja.length ? 'Suivant →' : 'Plus tard, suivant →'}</button>`;
  cadre(`<h2>${titre}</h2><p class="aide">${intro}</p>
    ${deja.map(p => `<div class="imp ok"><div class="ic">✅</div><div class="desc"><strong>${esc(p.nom)}</strong><br>
      <small>${esc(p.resume)}</small></div><div class="actions">
      <button class="btn sec petit" onclick="testerImprimante('${p.id}', this)">Page de test</button></div></div>`).join('')}
    <div id="bv_liste"><p><span class="spinner"></span> Recherche des imprimantes branchées…</p></div>
    <div id="bv_form"></div>`, suivant);
  try {
    const libres = await detecterUneFois(forcer);
    // Les modèles reconnus pour ce rôle d'abord
    const rang = t => t.modele && MODELES[t.modele].role === role ? 0 : t.modele ? 2 : 1;
    const liste = [...libres].sort((a, b) => rang(a) - rang(b));
    B.liste = liste;
    $('#bv_liste').innerHTML = (liste.length ? `<p class="aide">${deja.length ? 'En ajouter une autre :' : 'Imprimantes trouvées, choisissez la vôtre :'}</p>` +
      liste.map((t, i) => `
      <div class="imp cliquable" onclick="formulaireBienvenue('${role}', ${i})">
        <div class="ic">${t.type === 'network' ? '📡' : t.type === 'serial' ? '🔌' : '🖨'}</div>
        <div class="desc"><strong>${esc(t.nom)}</strong><br><small class="uri">${esc(t.uri)}</small>
          ${t.modele ? `<br><small>${MODELES[t.modele].role === role ? '👍 ' : ''}${esc(MODELES[t.modele].nom)}</small>` : ''}</div>
        <div class="actions"><button class="btn petit">Choisir</button></div></div>`).join('')
      : `<p class="aide">Aucune imprimante détectée. Vérifiez le câble et l'alimentation, ou saisissez son adresse.</p>`) +
      `<p><button class="btn sec petit" onclick="formulaireBienvenue('${role}', -1)">Saisir l'adresse à la main</button>
          <button class="btn sec petit" onclick="etapeImprimante('${role}', true)">↻ Chercher à nouveau</button></p>`;
  } catch (e) { $('#bv_liste').innerHTML = `<p class="aide">❌ ${esc(e.message)}</p>`; }
}

function formulaireBienvenue(role, i) {
  $('#bv_liste').hidden = true;
  formulaireImprimante($('#bv_form'), null, i >= 0 ? B.liste[i] : {}, {
    role, texteOk: 'Ajouter cette imprimante',
    apres: async p => {
      toast(`✅ « ${p.nom} » ajoutée`);
      if (p.id && p.uri) {
        try { await api(`/api/reglages/test/${p.id}`, { method: 'POST' }); toast('🖨 Page de test envoyée : elle doit sortir maintenant'); }
        catch (e) { toast('Page de test : ' + e.message, false); }
      }
      etapeImprimante(role);
    } });
  $('#bv_form').insertAdjacentHTML('afterbegin',
    `<p><button class="btn sec petit" onclick="$('#bv_form').innerHTML=''; $('#bv_liste').hidden=false">← Liste des imprimantes</button></p>`);
}

function etapeFonctions() {
  const c = CONFIG, m = c.modules || {};
  const opts = (role) => c.imprimantes.filter(p => p.role === role);
  const partageables = c.imprimantes.filter(p => p.role !== 'page');
  cadre(`<h2>✨ Les fonctions qui vous intéressent</h2>
    <div class="bv-options form">
      <label class="coche"><input type="checkbox" checked disabled> <span><b>🍳 Recettes</b><br>
        <small>Carnet, recherche sur le web, favoris, planning, courses, mode cuisine</small></span></label>
      <label class="coche"><input type="checkbox" id="bv_photos" ${m.photos ? 'checked' : ''}> <span><b>🎨 Photos</b><br>
        <small>Photos tramées pour imprimante thermique (détourage IA), galerie</small></span></label>
      <label class="coche"><input type="checkbox" id="bv_jeux" ${m.jeux ? 'checked' : ''}> <span><b>🎲 Mini-jeux</b><br>
        <small>Sudoku, labyrinthe, morpion, feuilles de score sur ticket</small></span></label>
      ${partageables.length ? `<p class="aide" style="margin:.8rem 0 .2rem"><b>📲 AirPrint</b> : imprimantes visibles depuis l'iPhone, l'iPad et le Mac (étiquettes UPS, PDF…)</p>
      ${partageables.map(p => `<label class="coche"><input type="checkbox" class="bv-air" value="${esc(p.id)}" ${p.airprint ? 'checked' : ''}>
        <span>${ICONE_ROLE[p.role]} ${esc(p.nom)}</span></label>`).join('')}` : ''}
      <div class="ligne2">
        <div><label>Ville pour la météo</label><input id="bv_ville" value="${esc(c.meteo_ville)}"></div>
        <div><label>Synchro des favoris Marmiton</label><select id="bv_marmiton">
          ${[[0, 'Manuelle'], [24, 'Tous les jours'], [168, 'Toutes les semaines']]
            .map(([v, l]) => `<option value="${v}" ${+c.marmiton_sync_heures === v ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
      </div>
      ${opts('ticket').length > 1 || opts('etiquette').length > 1 ? `<div class="ligne2">
        <div><label>Imprimante des tickets</label><select id="bv_ticket">${opts('ticket').map(p => `<option value="${p.id}" ${c.ticket === p.id ? 'selected' : ''}>${esc(p.nom)}</option>`).join('')}</select></div>
        <div><label>Imprimante des étiquettes</label><select id="bv_etiq">${opts('etiquette').map(p => `<option value="${p.id}" ${c.etiquette === p.id ? 'selected' : ''}>${esc(p.nom)}</option>`).join('')}</select></div>
      </div>` : ''}
    </div>`,
    `<button class="btn sec" onclick="aller(${B.etape - 1})">← Retour</button>
     <button class="btn" onclick="sauverFonctions()">Suivant →</button>`);
}

async function sauverFonctions() {
  const d = { modules: { photos: $('#bv_photos').checked, jeux: $('#bv_jeux').checked },
    meteo_ville: $('#bv_ville').value,
    marmiton_sync_heures: +$('#bv_marmiton').value };
  const air = new Set([...document.querySelectorAll('.bv-air:checked')].map(c => c.value));
  if (CONFIG.imprimantes.length) d.imprimantes = CONFIG.imprimantes.map(p => ({ ...p, airprint: p.role !== 'page' && air.has(p.id) }));
  if ($('#bv_ticket')) d.ticket = $('#bv_ticket').value;
  if ($('#bv_etiq')) d.etiquette = $('#bv_etiq').value;
  try { await sauverConfig(d); aller(B.etape + 1); } catch (e) { toast(e.message, false); }
}

function etapeFin() {
  const c = CONFIG, nom = r => c.imprimantes.find(p => p.id === c[r])?.nom;
  const imps = ['ticket', 'page', 'etiquette'].filter(nom);
  cadre(`<div class="bv-hero"><div style="font-size:4rem">🎉</div><h2>C'est prêt !</h2></div>
    <div class="bv-cartes">
      ${imps.length ? imps.map(r => `<div><b>${ICONE_ROLE[r]} ${ROLES_BV[r].court}</b><span>${esc(nom(r))}</span></div>`).join('')
        : '<div><b>📄 Sans imprimante</b><span>Chaque recette se télécharge en PDF, à imprimer depuis n\'importe quel appareil</span></div>'}
    </div>
    <p class="aide" style="text-align:center">Pour commencer, cherchez une recette et cliquez « 🌐 Sur le web ».<br>
      ${c.imprimantes.some(p => p.airprint) ? 'Sur l\'iPhone, vos imprimantes apparaissent dans <b>Partager → Imprimer</b>.<br>' : ''}
      Tout reste modifiable dans ⚙️ Réglages, et cet assistant peut y être relancé.</p>`,
    `<button class="btn sec" onclick="aller(${B.etape - 1})">← Retour</button>
     <button class="btn" onclick="terminerBienvenue()">Commencer à cuisiner 🍳</button>`);
}

async function terminerBienvenue(passer = false) {
  await sauverConfig({ bienvenue: true });
  fermer('d_bienvenue');
  appliquerOnglets();
  onglet('recettes');
  if (passer) toast('Vous pourrez relancer l\'assistant depuis ⚙️ Réglages');
}

/* Onglets visibles : Tickets si une imprimante à tickets existe, Photos si le module est actif */
function appliquerOnglets() {
  const c = CONFIG || {}, m = c.modules || {};
  const imps = c.imprimantes || [];
  const visibles = { images: !!m.photos, autres: imps.some(p => p.role === 'ticket' || p.role === 'page') };
  for (const [t, v] of Object.entries(visibles)) {
    const b = document.querySelector(`nav.onglets > button[data-tab="${t}"]`);
    if (b) b.hidden = !v;
    if (!v && b?.classList.contains('actif')) onglet('recettes');
  }
}
