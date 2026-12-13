/* ═══════════ Assistant de premier démarrage ═══════════
   S'ouvre tant que l'assistant n'a pas été terminé (config.bienvenue).
   Étapes : bienvenue → imprimante à tickets → imprimante à étiquettes →
   fonctionnalités → c'est prêt. Relançable depuis les Réglages. */

const B = { etape: 0, detectees: null };
const ETAPES = ['Bienvenue', 'Tickets', 'Étiquettes', 'Fonctionnalités', 'Prêt'];

function ouvrirBienvenue() {
  B.etape = 0; B.detectees = null;
  ouvrir('d_bienvenue');
  etapeBienvenue();
}

function cadre(html, pied) {
  $('#bv_points').innerHTML = ETAPES.map((e, i) =>
    `<span class="${i === B.etape ? 'on' : i < B.etape ? 'fait' : ''}">${i < B.etape ? '✓' : i + 1}<small>${e}</small></span>`).join('');
  $('#bv_contenu').innerHTML = html;
  $('#bv_pied').innerHTML = pied;
}
const aller = n => { B.etape = n; [etapeBienvenue, () => etapeImprimante('ticket'),
  () => etapeImprimante('etiquette'), etapeFonctions, etapeFin][n](); };

function etapeBienvenue() {
  cadre(`
    <div class="bv-hero"><img src="/static/favicon.svg" width="88" height="88" alt="">
      <h2>Bienvenue dans Papillote</h2>
      <p>Vos recettes sur ticket de caisse, vos photos sur étiquette.<br>
         Trois minutes pour tout régler : vos imprimantes, puis les fonctions qui vous intéressent.</p></div>
    <div class="bv-cartes">
      <div><b>🧾 Une imprimante à tickets</b><span>Recettes, météo, jeux… (58 ou 80 mm, ESC/POS)</span></div>
      <div><b>🏷 Une imprimante à étiquettes</b><span>Photos tramées, étiquettes d'expédition en AirPrint</span></div>
    </div>
    <p class="aide" style="text-align:center">Branchez-les et allumez-les maintenant : Papillote va les chercher.
      Une seule suffit, et tout reste modifiable dans ⚙️ Réglages.</p>`,
    `<button class="btn sec" onclick="terminerBienvenue(true)">Passer</button>
     <button class="btn" onclick="aller(1)">Commencer →</button>`);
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
  const ticket = role === 'ticket';
  const deja = CONFIG.imprimantes.filter(p => p.role === role);
  const titre = ticket ? '🧾 Votre imprimante à tickets' : '🏷 Votre imprimante à étiquettes';
  const intro = ticket
    ? 'Pour les recettes et les tickets de l\'onglet Autres : rouleau 58 ou 80 mm (Epson TM, Xprinter, Munbyn…).'
    : 'Pour les photos et les étiquettes d\'expédition : Zebra, TSPL (Munbyn, iDPRT…), Dymo, Brother…';
  const suivant = `<button class="btn sec" onclick="aller(${B.etape - 1})">← Retour</button>
     <button class="btn" onclick="aller(${B.etape + 1})">${deja.length ? 'Suivant →' : 'Je n\'en ai pas, suivant →'}</button>`;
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
  const c = CONFIG, on = c.onglets || {};
  const opts = (role) => c.imprimantes.filter(p => p.role === role);
  cadre(`<h2>✨ Les fonctions qui vous intéressent</h2>
    <div class="bv-options form">
      <label class="coche"><input type="checkbox" checked disabled> <span><b>🍳 Recettes</b><br>
        <small>Carnet, recherche sur le web, favoris, impression sur ticket</small></span></label>
      <label class="coche"><input type="checkbox" id="bv_images" ${on.images !== false ? 'checked' : ''}> <span><b>🎨 Images</b><br>
        <small>Photos tramées avec détourage IA, galerie</small></span></label>
      <label class="coche"><input type="checkbox" id="bv_autres" ${on.autres !== false ? 'checked' : ''}> <span><b>🧩 Autres tickets</b><br>
        <small>Météo, sudoku, labyrinthe, feuilles de score…</small></span></label>
      ${c.imprimantes.length ? `<p class="aide" style="margin:.8rem 0 .2rem"><b>📲 AirPrint</b> : imprimantes visibles depuis l'iPhone, l'iPad et le Mac (étiquettes UPS, PDF…)</p>
      ${c.imprimantes.map(p => `<label class="coche"><input type="checkbox" class="bv-air" value="${esc(p.id)}" ${p.airprint ? 'checked' : ''}>
        <span>${p.role === 'ticket' ? '🧾' : '🏷'} ${esc(p.nom)}</span></label>`).join('')}` : ''}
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
    `<button class="btn sec" onclick="aller(2)">← Retour</button>
     <button class="btn" onclick="sauverFonctions()">Suivant →</button>`);
}

async function sauverFonctions() {
  const d = { onglets: { images: $('#bv_images').checked, autres: $('#bv_autres').checked },
    meteo_ville: $('#bv_ville').value,
    marmiton_sync_heures: +$('#bv_marmiton').value };
  const air = new Set([...document.querySelectorAll('.bv-air:checked')].map(c => c.value));
  if (CONFIG.imprimantes.length) d.imprimantes = CONFIG.imprimantes.map(p => ({ ...p, airprint: air.has(p.id) }));
  if ($('#bv_ticket')) d.ticket = $('#bv_ticket').value;
  if ($('#bv_etiq')) d.etiquette = $('#bv_etiq').value;
  try { await sauverConfig(d); aller(4); } catch (e) { toast(e.message, false); }
}

function etapeFin() {
  const c = CONFIG, t = c.imprimantes.find(p => p.id === c.ticket), e = c.imprimantes.find(p => p.id === c.etiquette);
  cadre(`<div class="bv-hero"><div style="font-size:4rem">🎉</div><h2>C'est prêt !</h2></div>
    <div class="bv-cartes">
      <div><b>🧾 Tickets</b><span>${t ? esc(t.nom) : 'Aucune imprimante (à ajouter dans Réglages)'}</span></div>
      <div><b>🏷 Étiquettes</b><span>${e ? esc(e.nom) : 'Aucune imprimante (à ajouter dans Réglages)'}</span></div>
    </div>
    <p class="aide" style="text-align:center">Pour commencer, cherchez une recette et cliquez « 🌐 Sur le web ».<br>
      ${c.imprimantes.some(p => p.airprint) ? 'Sur l\'iPhone, vos imprimantes apparaissent dans <b>Partager → Imprimer</b>.<br>' : ''}
      Tout reste modifiable dans ⚙️ Réglages, et cet assistant peut y être relancé.</p>`,
    `<button class="btn sec" onclick="aller(3)">← Retour</button>
     <button class="btn" onclick="terminerBienvenue()">Commencer à cuisiner 🍳</button>`);
}

async function terminerBienvenue(passer = false) {
  await sauverConfig({ bienvenue: true });
  fermer('d_bienvenue');
  appliquerOnglets();
  onglet('recettes');
  if (passer) toast('Vous pourrez relancer l\'assistant depuis ⚙️ Réglages');
}

function appliquerOnglets() {
  const on = CONFIG?.onglets || {};
  for (const t of ['images', 'autres'])
    document.querySelector(`nav.onglets > button[data-tab="${t}"]`).hidden = on[t] === false;
}
