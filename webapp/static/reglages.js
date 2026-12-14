/* ═══════════ Réglages ═══════════
   Imprimantes (détection, modèles, format, AirPrint) et préférences.
   Tout est enregistré côté serveur dans /data/config.json. */

let CONFIG = null, MODELES = {}, LANGAGES = {}, CODEPAGES = [];
const ICONE_ROLE = { ticket: '🧾', etiquette: '🏷', page: '🖨' };
const imprimantesRecette = () => (CONFIG?.imprimantes || []).filter(p => p.role === 'ticket' || p.role === 'page');

async function chargerConfig() {
  const j = await api('/api/reglages');
  CONFIG = j.config; MODELES = j.modeles; LANGAGES = j.langages; CODEPAGES = j.codepages;
  remplirSelectStudio();
  appliquerOnglets();
  return CONFIG;
}

function remplirSelectStudio() {
  const zone = $('#p_cibles'); if (!zone) return;
  const avant = new Set([...zone.querySelectorAll('input:not(:checked)')].map(c => c.value));
  const thermiques = CONFIG.imprimantes.filter(p => p.role !== 'page');
  zone.innerHTML = thermiques.length
    ? '<span class="doux">Versions préparées pour</span>' + thermiques.map(p => `
      <label class="puce"><input type="checkbox" value="${esc(p.id)}" ${avant.has(p.id) ? '' : 'checked'}>
        ${p.role === 'ticket' ? '🧾' : '🏷'} ${esc(p.nom)}</label>`).join('')
    : '<span class="doux">Aucune imprimante thermique : ajoutez-en une dans ⚙️ Réglages</span>';
  if (typeof majToutImprimer === 'function') majToutImprimer();
}

async function chargerReglages() {
  await chargerConfig();
  const c = CONFIG;
  $('#listeImprimantes').innerHTML = c.imprimantes.map(p => `
    <div class="imp">
      <div class="ic">${ICONE_ROLE[p.role]}</div>
      <div class="desc"><strong>${esc(p.nom)}</strong>
        ${c.ticket === p.id ? '<span class="tag">Tickets et recettes</span>' : ''}
        ${c.etiquette === p.id ? '<span class="tag">Étiquettes</span>' : ''}
        ${c.page === p.id ? '<span class="tag">Fiches A4</span>' : ''}
        <br>
        <small>${esc(p.resume)}</small><br><small class="uri">${esc(p.uri || 'adresse à régler')}</small></div>
      <div class="actions">
        ${p.role === 'page' ? '' : `<label class="coche air" title="Visible depuis l'iPhone, l'iPad et le Mac">
          <input type="checkbox" ${p.airprint ? 'checked' : ''} onchange="basculerAirprint('${p.id}', this.checked)"> 📲 AirPrint</label>`}
        <button class="btn sec petit" onclick="testerImprimante('${p.id}', this)">Page de test</button>
        <button class="btn sec petit" onclick="editerImprimante('${p.id}')">Modifier</button>
        <button class="btn danger petit" onclick="supprimerImprimante('${p.id}')">Supprimer</button>
      </div>
    </div>`).join('') || `<p class="aide">Aucune imprimante : c'est facultatif. Chaque recette s'imprime déjà
      depuis votre téléphone ou votre ordinateur avec le bouton 📄 PDF.<br>Pour imprimer directement d'un clic sur une
      imprimante à tickets, à étiquettes ou de bureau, branchez-la, allumez-la puis cliquez « ＋ Ajouter » :
      Papillote la détecte et propose le bon modèle.</p>`;

  const opts = role => `<option value="">—</option>` + c.imprimantes.filter(p => p.role === role)
    .map(p => `<option value="${esc(p.id)}" ${c[role] === p.id ? 'selected' : ''}>${esc(p.nom)}</option>`).join('');
  const m = c.modules || {};
  $('#preferences').innerHTML = `
    <h2>🧩 Modules</h2>
    <p class="aide">Papillote reste un carnet de recettes simple ; activez seulement ce qui vous sert.</p>
    <label class="coche"><input type="checkbox" id="pr_mod_photos" ${m.photos ? 'checked' : ''} onchange="basculerModule('photos', this.checked)">
      <span><b>🎨 Photos</b> : tramage des photos (détourage IA) et galerie, pour les imprimantes thermiques ou classiques</span></label>
    <label class="coche"><input type="checkbox" id="pr_mod_jeux" ${m.jeux ? 'checked' : ''} onchange="basculerModule('jeux', this.checked)">
      <span><b>🎲 Mini-jeux</b> : sudoku, labyrinthe, morpion, feuilles de score (onglet Tickets)</span></label>
    <hr class="sep">
    <h2>⚙️ Préférences</h2>
    <div class="ligne2">
      <div><label>Imprimante des tickets et recettes</label><select id="pr_ticket">${opts('ticket')}</select></div>
      <div><label>Imprimante des étiquettes (photos)</label><select id="pr_etiquette">${opts('etiquette')}</select></div>
      <div><label>Imprimante classique (fiches A4)</label><select id="pr_page">${opts('page')}</select></div>
      <div><label>Fuseau horaire</label><input id="pr_fuseau" value="${esc(c.fuseau || 'Europe/Paris')}" list="pr_fuseaux">
        <datalist id="pr_fuseaux">${['Europe/Paris', 'Europe/Brussels', 'Europe/Zurich', 'America/Montreal', 'Indian/Reunion',
          'America/Martinique', 'Pacific/Noumea', 'Africa/Casablanca', 'UTC'].map(f => `<option>${f}</option>`).join('')}</datalist></div>
      <div><label>Ville par défaut (météo)</label><input id="pr_ville" value="${esc(c.meteo_ville)}"></div>
      <div><label>Synchro Marmiton automatique</label><select id="pr_marmiton">
        ${[[0, 'Manuelle'], [6, 'Toutes les 6 h'], [24, 'Tous les jours'], [168, 'Toutes les semaines']]
          .map(([v, l]) => `<option value="${v}" ${+c.marmiton_sync_heures === v ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
      <div><label>Cache des photos de recettes web</label><select id="pr_cache">
        ${[[256, '256 Mo'], [512, '512 Mo'], [1024, '1 Go'], [2048, '2 Go'], [5120, '5 Go'], [10240, '10 Go']]
          .map(([v, l]) => `<option value="${v}" ${+(c.cache_vignettes_mo || 1024) === v ? 'selected' : ''}>${l} maximum</option>`).join('')}</select>
        <p class="aide" id="pr_cache_etat">…</p></div>
    </div>
    <label class="coche"><input type="checkbox" id="pr_majs" ${c.verifier_majs !== false ? 'checked' : ''}>
      Rechercher les mises à jour de Papillote</label>
    <p class="aide" id="pr_version"></p>
    <p><button class="btn" id="pr_ok">Enregistrer</button> <span class="aide" id="pr_msg"></span></p>
    <hr class="sep">
    <h2>💾 Sauvegarde</h2>
    <p class="aide">Tout Papillote dans un fichier : recettes et photos, planning, courses, comptes et réglages.
      Pour restaurer, décompressez-le dans le volume <code>/data</code> du conteneur arrêté, puis redémarrez.</p>
    <p><a class="btn sec" href="/api/reglages/sauvegarde.zip">⬇ Télécharger la sauvegarde</a></p>`;
  $('#pr_ok').onclick = async () => {
    await sauverConfig({ ticket: $('#pr_ticket').value, etiquette: $('#pr_etiquette').value,
      page: $('#pr_page').value, fuseau: $('#pr_fuseau').value.trim() || 'Europe/Paris',
      meteo_ville: $('#pr_ville').value,
      marmiton_sync_heures: +$('#pr_marmiton').value,
      cache_vignettes_mo: +$('#pr_cache').value, verifier_majs: $('#pr_majs').checked });
    chargerMaj();
    $('#pr_msg').textContent = '✅ Enregistré';
  };
  afficherCache().catch(() => {});
  if (MAJ) afficherVersion();
}

function tailleLisible(o) {
  return o >= 1024 ** 3 ? (o / 1024 ** 3).toFixed(1).replace('.', ',') + ' Go'
       : o >= 1024 ** 2 ? Math.round(o / 1024 ** 2) + ' Mo' : Math.round(o / 1024) + ' Ko';
}
async function afficherCache(j) {
  j = j || await api('/api/recettes/cache');
  const el = $('#pr_cache_etat'); if (!el) return;
  el.innerHTML = `${tailleLisible(j.octets)} utilisés · ${j.photos} photo${j.photos > 1 ? 's' : ''}.
    Une fois plein, on garde d'abord les favoris puis les plus consultées.
    ${j.photos ? '<button class="lien" id="pr_cache_vider">Vider</button>' : ''}`;
  const b = $('#pr_cache_vider');
  if (b) b.onclick = async () => afficherCache(await api('/api/recettes/cache/vider', { method: 'POST' }));
}

/* AirPrint : un interrupteur par imprimante, directement dans la liste */
async function basculerModule(nom, actif) {
  await sauverConfig({ modules: { ...(CONFIG.modules || {}), [nom]: actif } });
  toast(actif ? 'Module activé' : 'Module désactivé');
}

async function basculerAirprint(id, actif) {
  const imps = CONFIG.imprimantes.map(p => p.id === id ? { ...p, airprint: actif } : p);
  await sauverConfig({ imprimantes: imps });
  toast(actif ? 'Partagée en AirPrint' : 'Plus partagée en AirPrint');
}

async function sauverConfig(changements) {
  const j = await api('/api/reglages', { method: 'POST', json: changements });
  const erreurs = (j.messages || []).filter(m => m.includes('erreur'));
  if (erreurs.length) toast(erreurs.join(' · '), false);
  await chargerReglages();
  return j;
}

async function testerImprimante(id, btn) {
  btn.disabled = true; btn.innerHTML = '<span class="spinner"></span>';
  try { await api(`/api/reglages/test/${id}`, { method: 'POST' }); toast('🖨 Page de test envoyée'); }
  catch (e) { toast(e.message, false); }
  btn.disabled = false; btn.textContent = 'Page de test';
}

async function supprimerImprimante(id) {
  const p = CONFIG.imprimantes.find(x => x.id === id);
  if (!confirm(`Retirer « ${p.nom} » ?`)) return;
  await sauverConfig({ imprimantes: CONFIG.imprimantes.filter(x => x.id !== id) });
}

/* ---------- Assistant d'ajout ---------- */
async function ajouterImprimante() {
  if (!CONFIG) await chargerConfig();
  petite('Ajouter une imprimante', `
    <p class="aide">Branchez l'imprimante (USB, série ou réseau) et allumez-la.</p>
    <div id="det_liste"><p><span class="spinner"></span> Recherche des imprimantes…</p></div>
    <p><button class="btn sec petit" onclick="editerImprimante(null, {})">Saisir l'adresse à la main</button>
       <button class="btn sec petit" onclick="ajouterImprimante()">↻ Relancer la recherche</button></p>`);
  try {
    const j = await api('/api/reglages/detecter');
    const deja = new Set(CONFIG.imprimantes.map(p => p.uri));
    const libres = j.trouvees.filter(t => !deja.has(t.uri));
    R.detectees = libres;
    $('#det_liste').innerHTML = libres.length ? libres.map((t, i) => `
      <div class="imp cliquable" onclick="editerImprimante(null, R.detectees[${i}])">
        <div class="ic">${t.type === 'network' ? '📡' : t.type === 'serial' ? '🔌' : '🖨'}</div>
        <div class="desc"><strong>${esc(t.nom)}</strong><br><small class="uri">${esc(t.uri)}</small>
          ${t.modele ? `<br><small>Modèle reconnu : ${esc(MODELES[t.modele].nom)}</small>` : ''}</div>
        <div class="actions"><button class="btn petit">Choisir</button></div>
      </div>`).join('') : '<p class="aide">Aucune nouvelle imprimante détectée. Vérifiez le câble et l\'alimentation, ou saisissez l\'adresse à la main.</p>';
  } catch (e) { $('#det_liste').innerHTML = `<p class="aide">❌ ${esc(e.message)}</p>`; }
}

function editerImprimante(id, detectee = null) {
  const exist = id ? CONFIG.imprimantes.find(p => p.id === id) : null;
  petite(exist ? `Modifier « ${exist.nom} »` : 'Nouvelle imprimante', '');
  formulaireImprimante($('#pe_contenu'), exist, detectee, {
    apres: n => { fermer('d_petit'); toast(`✅ « ${n.nom} » enregistrée`); } });
}

/* Formulaire d'imprimante, dans une fenêtre ou dans l'assistant.
   o.role : limite les modèles proposés ; o.apres(imprimante) : après l'enregistrement. */
function formulaireImprimante(conteneur, exist, detectee, o = {}) {
  const roleOk = k => !o.role || MODELES[k].role === o.role;
  const defaut = o.role === 'etiquette' ? 'zpl-203' : o.role === 'page' ? 'page-a4' : 'escpos-80';
  const guess = detectee?.modele && roleOk(detectee.modele) ? detectee.modele : null;
  const mid = exist?.modele || guess || defaut;
  const p = exist ? { ...exist } : { ...MODELES[mid], modele: mid, uri: detectee?.uri || '',
    nom: detectee?.nom && !detectee.nom.startsWith('Port série') ? detectee.nom : MODELES[mid].nom.split(',')[0],
    airprint: true, coupe: true, densite: 12, vitesse: 2, codepage: 'cp858' };
  const serie = (p.uri || '').startsWith('serial:');
  const baud = (p.uri.match(/baud=(\d+)/) || [])[1] || '19200';
  conteneur.innerHTML = `
    <label>Nom</label><input id="im_nom" value="${esc(p.nom)}">
    <label>Modèle</label>
    <select id="im_modele">${Object.entries(MODELES).filter(([k]) => roleOk(k)).map(([k, m]) =>
      `<option value="${k}" ${k === p.modele ? 'selected' : ''}>${esc(m.nom)}</option>`).join('')}</select>
    <p class="aide" id="im_aide"></p>
    <label>Adresse</label>
    <input id="im_uri" value="${esc(p.uri)}" placeholder="usb://…, serial:/dev/ttyUSB0, socket://192.168.1.50:9100">
    <p class="aide">Exemples : <code>socket://192.168.1.50:9100</code> (réseau), <code>ipp://192.168.1.20/ipp/print</code> (imprimante de bureau),
      <code>serial:/dev/ttyUSB0?baud=19200</code> (série), ou l'adresse <code>usb://</code> détectée.</p>
    <div id="im_serie" ${serie ? '' : 'hidden'}><label>Vitesse du port série (bauds, = DIP switches)</label>
      <select id="im_baud">${[9600, 19200, 38400, 57600, 115200].map(b => `<option ${+baud === b ? 'selected' : ''}>${b}</option>`).join('')}</select></div>
    <div id="im_ticket" class="ligne2">
      <div><label>Largeur imprimable (points)</label><select id="im_lpx">
        ${[[384, '384 (58 mm)'], [512, '512 (80 mm, Epson TM-T88II/III/IV)'], [576, '576 (80 mm)'], [640, '640 (80 mm, 203 dpi pleine largeur)']]
          .map(([v, l]) => `<option value="${v}" ${+p.largeur_px === v ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
      <div><label>Page de codes (accents)</label><select id="im_cp">
        ${CODEPAGES.map(c => `<option ${c === p.codepage ? 'selected' : ''}>${c}</option>`).join('')}</select></div>
      <div><label>Massicot</label><select id="im_coupe"><option value="1" ${p.coupe ? 'selected' : ''}>Couper le ticket</option>
        <option value="0" ${p.coupe ? '' : 'selected'}>Pas de coupe</option></select></div>
    </div>
    <div id="im_etiq" class="ligne2">
      <div><label>Largeur étiquette (mm)</label><input id="im_lmm" type="number" step="0.1" value="${p.largeur_mm}"></div>
      <div><label>Hauteur étiquette (mm)</label><input id="im_hmm" type="number" step="0.1" value="${p.hauteur_mm}"></div>
      <div><label>Résolution</label><select id="im_dpi">${[203, 300, 600].map(d => `<option ${+p.dpi === d ? 'selected' : ''}>${d}</option>`).join('')}</select></div>
      <div><label>Noirceur (0-15)</label><input id="im_dens" type="number" min="0" max="15" value="${p.densite}"></div>
      <div><label>Vitesse (1-6)</label><input id="im_vit" type="number" min="1" max="6" value="${p.vitesse}"></div>
    </div>
    <div id="im_cups"><label>Pilote CUPS</label>
      <input id="im_pil_q" placeholder="Chercher un pilote : dymo 450, brother ql-700…">
      <select id="im_pil"><option value="${esc(p.pilote || '')}">${esc(p.pilote || 'IPP Everywhere (imprimantes réseau récentes)')}</option></select></div>
    <label class="coche" id="im_air_l"><input type="checkbox" id="im_air" ${p.airprint ? 'checked' : ''}> Partager en AirPrint</label>
    <p><button class="btn" id="im_ok">${exist ? 'Enregistrer' : (o.texteOk || 'Ajouter')}</button></p>`;

  const majChamps = () => {
    const m = MODELES[$('#im_modele').value];
    $('#im_aide').textContent = m.aide || '';
    $('#im_ticket').hidden = m.role !== 'ticket';
    $('#im_etiq').hidden = m.role !== 'etiquette';
    $('#im_cups').hidden = m.langage !== 'cups';
    $('#im_air_l').hidden = m.role === 'page';
  };
  $('#im_modele').onchange = () => {
    const m = MODELES[$('#im_modele').value];
    if (m.largeur_px) $('#im_lpx').value = m.largeur_px;
    if (m.largeur_mm) { $('#im_lmm').value = m.largeur_mm; $('#im_hmm').value = m.hauteur_mm; $('#im_dpi').value = m.dpi; }
    majChamps();
  };
  $('#im_uri').oninput = () => $('#im_serie').hidden = !$('#im_uri').value.startsWith('serial:');
  $('#im_pil_q').oninput = debounce(async () => {
    const j = await api('/api/reglages/pilotes?q=' + encodeURIComponent($('#im_pil_q').value));
    $('#im_pil').innerHTML = j.pilotes.map(d => `<option value="${esc(d.ppd)}">${esc(d.nom)}</option>`).join('')
      || '<option value="">Aucun pilote trouvé</option>';
  }, 400);
  majChamps();

  $('#im_ok').onclick = async () => {
    const m = MODELES[$('#im_modele').value];
    let uri = $('#im_uri').value.trim();
    if (uri.startsWith('serial:')) {
      uri = uri.replace(/baud=\d+/, `baud=${$('#im_baud').value}`);
      if (!/baud=/.test(uri)) uri += (uri.includes('?') ? '+' : '?') + `baud=${$('#im_baud').value}`;
      if (!/flow=/.test(uri)) uri += '+bits=8+parity=none+flow=dtrdsr';
    }
    const n = { ...(exist || {}), nom: $('#im_nom').value, modele: $('#im_modele').value, role: m.role,
      langage: m.langage, uri, largeur_px: +$('#im_lpx').value, codepage: $('#im_cp').value,
      coupe: $('#im_coupe').value === '1', largeur_mm: +$('#im_lmm').value, hauteur_mm: +$('#im_hmm').value,
      dpi: m.role === 'etiquette' ? +$('#im_dpi').value : m.dpi, densite: +$('#im_dens').value,
      vitesse: +$('#im_vit').value, pilote: $('#im_pil').value, airprint: m.role !== 'page' && $('#im_air').checked };
    if (m.role === 'page') { n.largeur_mm = m.largeur_mm; n.hauteur_mm = m.hauteur_mm; }
    const liste = exist ? CONFIG.imprimantes.map(x => x.id === exist.id ? n : x) : [...CONFIG.imprimantes, n];
    try {
      const role = {};
      if (!exist && !CONFIG[m.role]) role[m.role] = '';      // le serveur choisira la première
      const j = await sauverConfig({ imprimantes: liste, ...role });
      const cree = j.config.imprimantes.find(x => x.uri === n.uri && x.nom === n.nom.trim()) || n;
      if (o.apres) o.apres(cree);
    } catch (e) { toast(e.message, false); }
  };
}

/* ---------- Mises à jour (discret : pastille sur ⚙️ et carte dans Réglages) ---------- */
let MAJ = null;
async function chargerMaj(j) {
  try { MAJ = j || await api('/api/majs'); } catch { return; }
  const nouvelle = MAJ.active && MAJ.disponible && MAJ.derniere !== MAJ.ignoree;
  $('#pastilleMaj').hidden = !nouvelle;
  const z = $('#carteMaj');
  z.hidden = !nouvelle;
  if (nouvelle) z.innerHTML = `
    <div class="titre-section"><h2>🎁 Nouvelle version de Papillote</h2>
      <button class="lien" onclick="ignorerMaj()">Ignorer cette version</button></div>
    <p class="aide">${MAJ.nombre} nouveauté${MAJ.nombre > 1 ? 's' : ''} depuis votre version (${esc(MAJ.version)}) :</p>
    <ul class="nouveautes">${MAJ.nouveautes.map(n => `<li>${esc(n)}</li>`).join('')}
      ${MAJ.nombre > MAJ.nouveautes.length ? `<li>… <a href="https://github.com/${esc(MAJ.depot)}/commits/main" target="_blank" rel="noopener">et le reste</a></li>` : ''}</ul>
    <p class="aide">Pour l'installer : dans Dockhand, <strong>Pull &amp; redeploy</strong> sur la stack
      (ou <code>docker compose pull &amp;&amp; docker compose up -d</code>). Vos recettes, photos et réglages sont conservés.</p>`;
  afficherVersion();
}
function afficherVersion() {
  const el = $('#pr_version'); if (!el || !MAJ) return;
  const etat = !MAJ.active ? '' : MAJ.erreur ? ` · ${esc(MAJ.erreur)}`
    : MAJ.disponible ? ' · une mise à jour est disponible' : MAJ.verifie_le ? ' · à jour' : '';
  el.innerHTML = `Version ${esc(MAJ.version)}${etat}
    ${MAJ.active && MAJ.version !== 'dev' ? '· <button class="lien" id="pr_verifier">Vérifier maintenant</button>' : ''}`;
  const b = $('#pr_verifier');
  if (b) b.onclick = async () => { b.textContent = 'Vérification…'; chargerMaj(await api('/api/majs/verifier', { method: 'POST' })); };
}
async function ignorerMaj() {
  await api('/api/reglages', { method: 'POST', json: { maj_ignoree: MAJ.derniere } });
  chargerMaj();
}
