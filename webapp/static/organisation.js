/* ═══════════ Planning des repas, liste de courses, mode cuisine ═══════════ */

const MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
const JOURS = ['Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi', 'Dimanche'];
const dateLocale = iso => new Date(iso + 'T12:00:00');
const isoDe = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const ajouterJours = (iso, n) => { const d = dateLocale(iso); d.setDate(d.getDate() + n); return isoDe(d); };
const nomJour = (iso, mois = false) => { const d = dateLocale(iso);
  return `${JOURS[(d.getDay() + 6) % 7]} ${d.getDate()}${mois ? ' ' + MOIS[d.getMonth()] : ''}`; };
const imprimanteParDefaut = () => (typeof imprimanteRecette === 'function' ? imprimanteRecette() : null);

/* ---------- Planning ---------- */
const PL = { debut: null, auj: null, repas: [] };

async function chargerPlanning() {
  const j = await api('/api/planning' + (PL.debut ? `?debut=${PL.debut}` : ''));
  Object.assign(PL, { debut: j.debut, auj: j.aujourdhui, repas: j.repas });
  rendrePlanning();
}
function semaine(delta) {
  PL.debut = delta ? ajouterJours(PL.debut, 7 * delta) : null;
  chargerPlanning();
}

function rendrePlanning() {
  const d0 = dateLocale(PL.debut), d6 = dateLocale(ajouterJours(PL.debut, 6));
  $('#pl_titre').textContent = d0.getMonth() === d6.getMonth()
    ? `Du ${d0.getDate()} au ${d6.getDate()} ${MOIS[d6.getMonth()]}`
    : `Du ${d0.getDate()} ${MOIS[d0.getMonth()]} au ${d6.getDate()} ${MOIS[d6.getMonth()]}`;
  const cetteSemaine = PL.auj >= PL.debut && PL.auj <= ajouterJours(PL.debut, 6);
  $('#pl_auj').hidden = cetteSemaine;
  $('#pl_impr').hidden = !imprimanteParDefaut();
  $('#pl_semaine').innerHTML = [0, 1, 2, 3, 4, 5, 6].map(i => {
    const jour = ajouterJours(PL.debut, i);
    return `<div class="jour ${jour === PL.auj ? 'auj' : ''} ${jour < PL.auj ? 'passe' : ''}">
      <h3>${nomJour(jour)}${jour === PL.auj ? ' <small>aujourd\'hui</small>' : ''}</h3>
      ${['midi', 'soir'].map(m => `
        <div class="creneau" data-jour="${jour}" data-moment="${m}">
          <span class="moment">${m === 'midi' ? '☀️ Midi' : '🌙 Soir'}</span>
          ${PL.repas.filter(p => p.jour === jour && p.moment === m).map(p => `
            <div class="repas" draggable="true" data-id="${p.id}" ${p.recette_id ? `onclick="ouvrirFiche(${p.recette_id})"` : ''}>
              ${p.r_image ? `<img src="/recettes/img/${esc(p.r_image)}?v=${p.r_maj}" alt="" loading="lazy">` : `<span class="pastille-plat">${p.recette_id ? '🍽' : '📝'}</span>`}
              <span class="t">${esc(p.titre)}${p.portions ? `<small> · ${p.portions} pers.</small>` : ''}</span>
              <button class="suppr" title="Retirer" onclick="event.stopPropagation(); retirerRepas(${p.id})">✕</button>
            </div>`).join('')}
          <button class="ajout" onclick="choisirPlat('${jour}', '${m}')" title="Ajouter un plat">＋</button>
        </div>`).join('')}
    </div>`;
  }).join('');
  // Glisser-déposer un repas vers un autre créneau
  document.querySelectorAll('#pl_semaine .repas').forEach(el =>
    el.ondragstart = e => e.dataTransfer.setData('text/plain', el.dataset.id));
  document.querySelectorAll('#pl_semaine .creneau').forEach(c => {
    c.ondragover = e => { e.preventDefault(); c.classList.add('survol'); };
    c.ondragleave = () => c.classList.remove('survol');
    c.ondrop = async e => {
      e.preventDefault(); c.classList.remove('survol');
      const id = e.dataTransfer.getData('text/plain'); if (!id) return;
      await api(`/api/planning/${id}`, { method: 'PATCH', json: { jour: c.dataset.jour, moment: c.dataset.moment } });
      chargerPlanning();
    };
  });
}

async function retirerRepas(id) {
  await api(`/api/planning/${id}`, { method: 'DELETE' });
  chargerPlanning();
}

function choisirPlat(jour, moment) {
  $('#pt_titre').textContent = `${nomJour(jour, true)}, ${moment}`;
  $('#pt_contenu').innerHTML = `
    <input id="pt_q" type="search" placeholder="Chercher dans mon carnet…" autocomplete="off">
    <div class="choix-plats" id="pt_liste"><p class="aide"><span class="spinner"></span></p></div>
    <label>Ou un plat sans recette</label>
    <div class="ligne-ajout"><input id="pt_libre" placeholder="Restes, pizza, restaurant…">
      <button class="btn" id="pt_libre_ok">Ajouter</button></div>`;
  ouvrir('d_plat');
  const ajouter = async corps => {
    try { await api('/api/planning', { method: 'POST', json: { jour, moment, ...corps } });
          fermer('d_plat'); chargerPlanning(); }
    catch (e) { toast(e.message, false); }
  };
  const lister = async () => {
    const q = $('#pt_q').value.trim();
    const j = await api('/api/recettes?' + new URLSearchParams(q ? { q, tri: 'pertinence' } : { tri: 'oubliee' }));
    $('#pt_liste').innerHTML = j.recettes.slice(0, 40).map(r => `
      <button class="plat" data-id="${r.id}">
        ${r.image ? `<img src="/recettes/img/${esc(r.image)}?v=${r.maj_le}" alt="" loading="lazy">` : '<span class="pastille-plat">🍽</span>'}
        <span><b>${esc(r.titre)}</b><small>${[r.favori ? '❤' : '', r.total_min ? duree(r.total_min) : '',
          r.cuisinee_le ? 'faite il y a ' + depuis(r.cuisinee_le) : ''].filter(Boolean).join(' · ')}</small></span>
      </button>`).join('') || '<p class="aide">Aucune recette trouvée.</p>';
    $('#pt_liste').querySelectorAll('.plat').forEach(b => b.onclick = () => ajouter({ recette_id: +b.dataset.id }));
  };
  $('#pt_q').oninput = debounce(lister, 250);
  $('#pt_libre_ok').onclick = () => ajouter({ texte: $('#pt_libre').value });
  $('#pt_libre').onkeydown = e => { if (e.key === 'Enter') ajouter({ texte: $('#pt_libre').value }); };
  lister();
  setTimeout(() => $('#pt_q').focus(), 50);
}
function depuis(t) {
  const j = Math.floor((Date.now() / 1000 - t) / 86400);
  return j < 1 ? 'moins d\'un jour' : j < 30 ? `${j} j` : j < 365 ? `${Math.floor(j / 30)} mois` : `${Math.floor(j / 365)} an(s)`;
}

/* Depuis une fiche : choisir le jour et le moment */
async function planifierRecette(r) {
  let auj = PL.auj;
  if (!auj) { try { auj = (await api('/api/planning')).aujourdhui; } catch { auj = isoDe(new Date()); } }
  const jours = [...Array(14).keys()].map(i => ajouterJours(auj, i));
  const pers = R.options?.portions || r.portions || 0;
  petite(`Planifier « ${r.titre} »`, `<div class="form">
    <label>Quel jour ?</label>
    <div class="jours-choix">${jours.map((j, i) => `<button class="puce ${i === 0 ? 'actif' : ''}" data-j="${j}">
      ${i === 0 ? 'Aujourd\'hui' : i === 1 ? 'Demain' : nomJour(j)}</button>`).join('')}</div>
    <div class="ligne2">
      <div><label>Repas</label><select id="pf_moment"><option value="midi">☀️ Midi</option>
        <option value="soir" selected>🌙 Soir</option></select></div>
      <div><label>Personnes</label><input id="pf_pers" type="number" min="0" value="${pers}"></div>
    </div>
    <p><button class="btn" id="pf_ok">📅 Ajouter au planning</button></p></div>`);
  let choisi = jours[0];
  document.querySelectorAll('.jours-choix .puce').forEach(b => b.onclick = () => {
    document.querySelectorAll('.jours-choix .puce').forEach(x => x.classList.remove('actif'));
    b.classList.add('actif'); choisi = b.dataset.j;
  });
  $('#pf_ok').onclick = async () => {
    try {
      await api('/api/planning', { method: 'POST', json: { jour: choisi, moment: $('#pf_moment').value,
        recette_id: r.id, portions: +$('#pf_pers').value } });
      fermer('d_petit'); toast(`📅 Prévu ${nomJour(choisi).toLowerCase()}, ${$('#pf_moment').value}`);
    } catch (e) { toast(e.message, false); }
  };
}

async function planningVersCourses(btn) {
  btn.disabled = true;
  try {
    const j = await api('/api/planning/courses', { method: 'POST', json: { debut: PL.debut } });
    toast(j.recettes ? `🛒 ${j.articles} ingrédient${j.articles > 1 ? 's' : ''} de ${j.recettes} recette${j.recettes > 1 ? 's' : ''} ajouté${j.articles > 1 ? 's' : ''} aux courses`
                     : 'Aucune recette du carnet cette semaine', !!j.recettes);
    compterCourses();
  } catch (e) { toast(e.message, false); }
  btn.disabled = false;
}

async function imprimerMenu(btn) {
  btn.disabled = true;
  try { await api('/api/planning/imprimer', { method: 'POST', json: { debut: PL.debut, imprimante: imprimanteParDefaut()?.id || '' } });
        toast('🖨 Menu envoyé à l\'imprimante'); }
  catch (e) { toast(e.message, false); }
  btn.disabled = false;
}

/* ---------- Liste de courses ---------- */
const CO = { articles: [], minuterie: null, drive: null };

async function chargerCourses() {
  const j = await api('/api/courses');
  CO.articles = j.articles;
  if (CO.drive) await chargerDrive(false);
  rendreCourses();
  clearInterval(CO.minuterie);           // la liste est partagée : rafraîchie tant qu'elle est affichée
  CO.minuterie = setInterval(() => {
    if (!$('#courses').classList.contains('actif')) return clearInterval(CO.minuterie);
    if (document.visibilityState === 'visible' && document.activeElement?.id !== 'co_texte')
      api('/api/courses').then(j => { if (JSON.stringify(j.articles) !== JSON.stringify(CO.articles)) { CO.articles = j.articles; rendreCourses(); } });
  }, 20000);
}

function rendreCourses() {
  const a = CO.articles.filter(x => !x.coche), faits = CO.articles.filter(x => x.coche);
  const ligne = x => `
    <div class="article ${x.coche ? 'fait' : ''}">
      <label><input type="checkbox" ${x.coche ? 'checked' : ''} onchange="cocherCourse(${x.id}, this.checked)">
        <span class="nom">${esc(x.texte)}</span>${x.quantite ? `<span class="qte">${esc(x.quantite)}</span>` : ''}</label>
      ${x.recettes.length && !CO.drive ? `<small class="pour" title="${esc(x.recettes.join(', '))}">${esc(x.recettes.join(', '))}</small>` : ''}
      ${CO.drive && !x.coche ? boutonDrive(x) : ''}
      <button class="suppr" onclick="retirerCourse(${x.id})" title="Retirer">✕</button>
    </div>`;
  const rayons = [...new Set(a.map(x => x.rayon))];
  $('#co_drive').innerHTML = CO.drive ? barreDrive() : '';
  $('#co_liste').innerHTML = (a.length ? rayons.map(r => `<h3 class="rayon">${esc(r)}</h3>` +
      a.filter(x => x.rayon === r).map(ligne).join('')).join('')
    : `<p class="vide-liste">${faits.length ? '🎉 Tout est dans le panier !' : 'La liste est vide. Ajoutez des articles ci-dessus, ou depuis une recette (🛒 Aux courses) ou le planning.'}</p>`)
    + (faits.length ? `<h3 class="rayon">✔ Dans le panier</h3>` + faits.map(ligne).join('') : '');
  $('#co_impr').hidden = !imprimanteParDefaut();
  majBadgeCourses(a.length);
}
function majBadgeCourses(n) { const b = $('#nbCourses'); b.hidden = !n; b.textContent = n; }
async function compterCourses() {
  try { majBadgeCourses((await api('/api/courses')).articles.filter(x => !x.coche).length); } catch {}
}

async function ajouterCourse(e) {
  e.preventDefault();
  const t = $('#co_texte').value.trim(); if (!t) return;
  const j = await api('/api/courses', { method: 'POST', json: { texte: t } });
  $('#co_texte').value = ''; CO.articles = j.articles; rendreCourses();
}
async function cocherCourse(id, coche) {
  const x = CO.articles.find(a => a.id === id); if (x) x.coche = coche;
  setTimeout(rendreCourses, 250);        // laisse voir la case se cocher
  CO.articles = (await api(`/api/courses/${id}`, { method: 'PATCH', json: { coche } })).articles;
}
async function retirerCourse(id) {
  CO.articles = (await api(`/api/courses/${id}`, { method: 'DELETE' })).articles; rendreCourses();
}
async function viderCourses(tout) {
  if (tout && !confirm('Vider toute la liste de courses ?')) return;
  CO.articles = (await api('/api/courses/vider', { method: 'POST', json: { tout } })).articles; rendreCourses();
}
async function imprimerCourses(btn) {
  btn.disabled = true;
  try { await api('/api/courses/imprimer', { method: 'POST', json: { imprimante: imprimanteParDefaut()?.id || '' } });
        toast('🖨 Liste envoyée à l\'imprimante'); }
  catch (e) { toast(e.message, false); }
  btn.disabled = false;
}
async function recetteVersCourses(btn) {
  btn.disabled = true;
  try {
    const j = await api(`/api/courses/recette/${R.courante.id}`, { method: 'POST', json: { portions: R.options.portions || 0 } });
    toast(`🛒 ${j.articles} ingrédient${j.articles > 1 ? 's' : ''} ajouté${j.articles > 1 ? 's' : ''} aux courses`);
    compterCourses();
  } catch (e) { toast(e.message, false); }
  btn.disabled = false;
}

/* ---------- Mode cuisine : une étape à la fois, minuteurs, écran allumé ---------- */
const CU = { etape: 0, minuteurs: [], verrou: null, coches: new Set(), tic: null };

function minuteursDans(texte) {
  // « 25 min », « 1 h 30 », « 1 heure », « 10 à 12 minutes », « 30 secondes »
  const out = [], re = /(\d+(?:[.,]\d+)?)(?:\s*(?:à|-)\s*(\d+(?:[.,]\d+)?))?\s*(h(?:eures?)?|min(?:utes?)?|mn|s(?:ec(?:ondes?)?)?)\b(?:\s*(\d{1,2})\b(?!\s*°))?/gi;
  let m;
  while ((m = re.exec(texte))) {
    const n = parseFloat((m[2] || m[1]).replace(',', '.')), u = m[3].toLowerCase();
    let s = u.startsWith('h') ? n * 3600 + (m[4] ? +m[4] * 60 : 0) : u.startsWith('s') ? n : n * 60;
    if (s >= 10 && s <= 12 * 3600) out.push({ s: Math.round(s), lib: m[0].trim() });
  }
  return out;
}
const hms = s => { s = Math.max(0, Math.round(s)); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60;
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(x).padStart(2, '0')}` : `${m}:${String(x).padStart(2, '0')}`; };

async function garderEcranAllume() {
  try { CU.verrou = await navigator.wakeLock?.request('screen'); } catch {}
}
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'visible' && $('#d_cuisine')?.open) garderEcranAllume();
});

function ouvrirCuisine() {
  const r = R.courante; if (!r) return;
  CU.etape = 0; CU.coches = new Set();
  ouvrir('d_cuisine');
  garderEcranAllume();
  rendreCuisine();
  clearInterval(CU.tic); CU.tic = setInterval(majMinuteurs, 500);
  const d = $('#d_cuisine');
  d.onkeydown = e => { if (e.key === 'ArrowRight') etapeCuisine(1); if (e.key === 'ArrowLeft') etapeCuisine(-1); };
  d.onclose = () => { CU.verrou?.release?.(); CU.verrou = null; if (!CU.minuteurs.some(m => !m.fini)) clearInterval(CU.tic); };
  let x0 = null;
  d.ontouchstart = e => { x0 = e.touches[0].clientX; };
  d.ontouchend = e => { if (x0 === null) return; const dx = e.changedTouches[0].clientX - x0; x0 = null;
    if (Math.abs(dx) > 70 && !e.target.closest('.cu-ing')) etapeCuisine(dx < 0 ? 1 : -1); };
}

function rendreCuisine() {
  const r = R.courante, n = r.etapes.length, i = CU.etape;
  const f = r.portions && R.options.portions ? R.options.portions / r.portions : 1;
  const texte = r.etapes[i] || 'Cette recette n\'a pas d\'étapes.';
  $('#cu_contenu').innerHTML = `
    <div class="cu-tete">
      <button class="btn sec petit" onclick="fermer('d_cuisine')">✕ Quitter</button>
      <div class="cu-titre">${esc(r.titre)}${R.options.portions ? ` · ${R.options.portions} pers.` : ''}</div>
      <button class="btn sec petit" onclick="$('#cu_ing').classList.toggle('ouvert')">🧺 Ingrédients</button>
    </div>
    <div class="cu-minuteurs" id="cu_min"></div>
    <div class="cu-corps">
      <aside class="cu-ing" id="cu_ing">${r.ingredients.map((l, k) => `
        <label><input type="checkbox" ${CU.coches.has(k) ? 'checked' : ''} onchange="this.checked ? CU.coches.add(${k}) : CU.coches.delete(${k})">
          <span>${esc(echelle(l, f))}</span></label>`).join('')}</aside>
      <div class="cu-etape">
        <div class="cu-num">Étape ${Math.min(i + 1, n)} sur ${n}</div>
        <div class="cu-barre"><i style="width:${n ? (i + 1) / n * 100 : 100}%"></i></div>
        <p class="cu-texte">${esc(texte)}</p>
        <div class="cu-chrono">${minuteursDans(texte).map(m =>
          `<button class="btn sec" onclick="lancerMinuteur(${m.s}, '${esc(m.lib).replace(/'/g, '&#39;')}')">⏲ ${esc(m.lib)}</button>`).join('')}</div>
      </div>
    </div>
    <div class="cu-pied">
      <button class="btn sec" onclick="etapeCuisine(-1)" ${i === 0 ? 'disabled' : ''}>← Précédente</button>
      ${i < n - 1 ? `<button class="btn" onclick="etapeCuisine(1)">Suivante →</button>`
                  : `<button class="btn" onclick="finirCuisine()">✅ C'est prêt !</button>`}
    </div>`;
  if (i === 0 && innerWidth > 900) $('#cu_ing').classList.add('ouvert');
  majMinuteurs();
}
function etapeCuisine(d) {
  const n = R.courante.etapes.length;
  CU.etape = Math.max(0, Math.min(n - 1, CU.etape + d));
  const ouvert = $('#cu_ing')?.classList.contains('ouvert');
  rendreCuisine();
  if (ouvert) $('#cu_ing').classList.add('ouvert');
}
async function finirCuisine() {
  try { const j = await api(`/api/recettes/${R.courante.id}/cuisinee`, { method: 'POST' });
        Object.assign(R.courante, j.recette); } catch {}
  fermer('d_cuisine');
  toast('👨‍🍳 Bon appétit !');
}

function lancerMinuteur(s, lib) {
  bip(0);              // débloque le son sur iOS (geste de l'utilisateur)
  CU.minuteurs.push({ fin: Date.now() + s * 1000, lib, fini: false, id: Math.random() });
  clearInterval(CU.tic); CU.tic = setInterval(majMinuteurs, 500);
  majMinuteurs();
}
function majMinuteurs() {
  const z = $('#cu_min');
  for (const m of CU.minuteurs) if (!m.fini && Date.now() >= m.fin) {
    m.fini = true; bip(3); navigator.vibrate?.([300, 150, 300, 150, 300]);
    toast(`⏰ Minuteur terminé : ${m.lib}`);
  }
  if (z) z.innerHTML = CU.minuteurs.map(m => `<span class="cu-m ${m.fini ? 'fini' : ''}">
      ${m.fini ? '⏰' : '⏲'} ${esc(m.lib)} · ${m.fini ? 'terminé' : hms((m.fin - Date.now()) / 1000)}
      <button onclick="CU.minuteurs = CU.minuteurs.filter(x => x.id !== ${m.id}); majMinuteurs()">✕</button></span>`).join('');
}
let _audio = null;
function bip(n) {
  try {
    _audio = _audio || new (window.AudioContext || window.webkitAudioContext)();
    for (let k = 0; k < n; k++) {
      const o = _audio.createOscillator(), g = _audio.createGain(), t = _audio.currentTime + k * 0.45;
      o.frequency.value = 880; o.connect(g); g.connect(_audio.destination);
      g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.5, t + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, t + 0.35); o.start(t); o.stop(t + 0.4);
    }
  } catch {}
}

compterCourses();

/* ---------- Impressions programmées ---------- */
const PG = { liste: [], etat: {}, types: {} };
const JOURS_COURTS = ['L', 'M', 'M', 'J', 'V', 'S', 'D'];

async function chargerProgrammes() {
  const j = await api('/api/programmes');
  Object.assign(PG, { liste: j.programmes, etat: j.etat, types: j.types });
  $('#pg_aide').textContent = `Papillote imprime tout seul à l'heure dite (fuseau ${j.fuseau}, il est ${j.maintenant}). `
    + 'Le menu et la liste de courses ne sortent que s\'ils ne sont pas vides.';
  rendreProgrammes();
}

function imprimantesPour(quoi) {
  const page = PG.types[quoi]?.page;
  return (CONFIG?.imprimantes || []).filter(p => p.role === 'ticket' || (page && p.role === 'page'));
}

function rendreProgrammes() {
  $('#pg_liste').innerHTML = PG.liste.map((p, i) => {
    const e = PG.etat[p.id], imps = imprimantesPour(p.quoi);
    return `<div class="programme ${p.actif ? '' : 'inactif'}">
      <div class="pg-ligne">
        <label class="interrupteur" title="Actif"><input type="checkbox" ${p.actif ? 'checked' : ''} onchange="majProgramme(${i}, 'actif', this.checked)"><i></i></label>
        <select onchange="majProgramme(${i}, 'quoi', this.value)">${Object.entries(PG.types)
          .filter(([k, t]) => t.page || k === p.quoi || (CONFIG?.imprimantes || []).some(x => x.role === 'ticket')).map(([k, t]) =>
          `<option value="${k}" ${k === p.quoi ? 'selected' : ''}>${esc(t.nom)}</option>`).join('')}</select>
        <input type="time" value="${p.heure}" onchange="majProgramme(${i}, 'heure', this.value)">
        <div class="pg-jours">${JOURS_COURTS.map((l, d) => `<button class="${p.jours.includes(d) ? 'on' : ''}"
          onclick="basculerJour(${i}, ${d})" title="${JOURS[d]}">${l}</button>`).join('')}</div>
      </div>
      <div class="pg-ligne pg-sous">
        ${imps.length > 1 ? `<select onchange="majProgramme(${i}, 'imprimante', this.value)">
          <option value="">Imprimante par défaut</option>${imps.map(x =>
            `<option value="${esc(x.id)}" ${x.id === p.imprimante ? 'selected' : ''}>${ICONE_ROLE[x.role]} ${esc(x.nom)}</option>`).join('')}</select>` : ''}
        ${p.quoi === 'meteo' ? `<input placeholder="Ville (${esc(CONFIG?.meteo_ville || 'Paris')})" value="${esc(p.params.ville || '')}"
          onchange="majProgramme(${i}, 'params', { ...PG.liste[${i}].params, ville: this.value })">` : ''}
        ${p.quoi === 'blague' ? `<select onchange="majProgramme(${i}, 'params', { genre: this.value })">${[['toutes', 'Toutes les blagues'],
          ['devinettes', 'Devinettes'], ['monsieur-madame', 'Monsieur et Madame'], ['cuisine', 'Spécial cuisine']].map(([v, l]) =>
          `<option value="${v}" ${(p.params.genre || 'toutes') === v ? 'selected' : ''}>${l}</option>`).join('')}</select>` : ''}
        <span class="pg-etat ${e ? (e.ok ? 'ok' : 'ko') : ''}">${e?.quand ? `${e.ok ? '✓' : '✗'} ${new Date(e.quand * 1000).toLocaleString('fr-FR',
          { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })} · ${esc(e.message)}` : ''}</span>
        <span class="espace"></span>
        <button class="btn sec petit" onclick="essayerProgramme('${p.id}', this)">▶ Essayer</button>
        <button class="suppr" onclick="supprimerProgramme(${i})" title="Supprimer">🗑</button>
      </div>
    </div>`;
  }).join('') || '<p class="aide">Aucune impression programmée. Par exemple : la météo chaque matin à 7 h 30, une blague au goûter, '
    + 'le menu du jour à 11 h ou la liste de courses le samedi matin.</p>';
}

const sauverProgrammes = debounce(async () => {
  try { PG.liste = (await api('/api/programmes', { method: 'POST', json: { programmes: PG.liste } })).programmes; }
  catch (e) { toast(e.message, false); }
}, 400);
function majProgramme(i, k, v) { PG.liste[i][k] = v; if (k === 'quoi') { PG.liste[i].params = {}; PG.liste[i].imprimante = ''; }
  rendreProgrammes(); sauverProgrammes(); }
function basculerJour(i, d) {
  const j = new Set(PG.liste[i].jours); j.has(d) ? j.delete(d) : j.add(d);
  majProgramme(i, 'jours', [...j].sort());
}
function ajouterProgramme() {
  const ticket = (CONFIG?.imprimantes || []).some(p => p.role === 'ticket');
  PG.liste.push({ id: Math.random().toString(36).slice(2, 10), quoi: ticket ? 'meteo' : 'menu_semaine', heure: ticket ? '07:30' : '18:00',
                  jours: ticket ? [0, 1, 2, 3, 4] : [6], imprimante: '', actif: true, params: {} });
  rendreProgrammes(); sauverProgrammes();
}
function supprimerProgramme(i) { PG.liste.splice(i, 1); rendreProgrammes(); sauverProgrammes(); }
async function essayerProgramme(id, btn) {
  btn.disabled = true;
  await new Promise(r => setTimeout(r, 450));       // laisse partir la sauvegarde
  try { const j = await api(`/api/programmes/${id}/essayer`, { method: 'POST' }); toast('🖨 ' + j.message); }
  catch (e) { toast(e.message, false); }
  btn.disabled = false;
  chargerProgrammes();
}
