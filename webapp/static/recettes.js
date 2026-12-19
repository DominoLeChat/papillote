/* ═══════════ Onglet Recettes ═══════════
   Bibliothèque locale (recherche plein texte, filtres, tri), recherche web,
   fiche avec aperçu du ticket en direct, édition, synchro Marmiton. */

const esc = s => String(s ?? '').replace(/[&<>"']/g,
  c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const api = async (url, opts = {}) => {
  if (opts.json !== undefined) {
    opts.body = JSON.stringify(opts.json); delete opts.json;
    opts.headers = { 'Content-Type': 'application/json' };
  }
  const r = await fetch(url, opts);
  if (r.status === 401 && !url.startsWith('/api/moi/')) return sessionExpiree();
  const j = await r.json().catch(() => ({ ok: false, error: `Erreur ${r.status}` }));
  if (!j.ok) throw new Error(j.error || 'Erreur');
  return j;
};
/* Session expirée ou déconnectée ailleurs : retour à la page de connexion */
function sessionExpiree() {
  location.href = '/connexion?suite=' + encodeURIComponent(location.pathname + location.hash);
  return new Promise(() => {});
}
// Les appels fetch directs (studio d'images…) passent aussi par là
const _fetch = window.fetch.bind(window);
window.fetch = async (...a) => {
  const r = await _fetch(...a);
  if (r.status === 401 && String(a[0]).startsWith('/') && !String(a[0]).startsWith('/api/moi/')) sessionExpiree();
  return r;
};
function toast(msg, ok = true) {
  const t = $('#toast');
  t.textContent = msg; t.className = 'toast ' + (ok ? 'ok' : 'ko'); t.style.display = 'block';
  clearTimeout(toast._t); toast._t = setTimeout(() => t.style.display = 'none', 3500);
}
function fermer(id) { $('#' + id).close(); }
function ouvrir(id) { const d = $('#' + id); if (!d.open) d.showModal(); }
const duree = m => !m ? '' : m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ' ' + String(m % 60).padStart(2, '0') : ''}`;
const etoiles = n => `<span class="etoiles">${'★'.repeat(n)}<span class="vide">${'★'.repeat(5 - n)}</span></span>`;
const nomSource = s => String(s || '').replace(/^cuisine\./, '').replace(/\.(com|org|fr|net)$/, '');
const debounce = (f, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => f(...a), ms); }; };

/* ---------- État ---------- */
const R = { favoris: false, liste: [], courante: null, options: null };
const FILTRES = ['temps', 'note', 'categorie', 'tag', 'source', 'tri'];

/* ---------- Bibliothèque ---------- */
async function chargerFacettes() {
  const f = await api('/api/recettes/facettes');
  const remplir = (sel, valeurs, titre) => {
    const v = $(sel).value;
    $(sel).innerHTML = `<option value="">${titre}</option>` +
      valeurs.map(x => `<option ${x === v ? 'selected' : ''}>${esc(x)}</option>`).join('');
  };
  remplir('#f_categorie', f.categories, '🍽 Catégories');
  remplir('#f_tag', f.tags, '🏷 Étiquettes');
  remplir('#f_source', f.sources, '🌍 Sources');
  R.total = f.total;
}

async function chargerRecettes() {
  const p = new URLSearchParams({
    q: $('#r_q').value, favoris: R.favoris ? 1 : 0, temps_max: $('#f_temps').value,
    note_min: $('#f_note').value, categorie: $('#f_categorie').value, tag: $('#f_tag').value,
    source: $('#f_source').value, tri: $('#f_tri').value });
  const j = await api('/api/recettes?' + p);
  R.liste = j.recettes;
  R.requeteWeb = j.requete_web || '';
  const compris = $('#r_compris');
  compris.hidden = !j.compris?.length;
  if (j.compris?.length) compris.textContent = (j.approche ? '✨ Au plus proche de : ' : '✨ ') + j.compris.join(' · ');
  rendreBibliotheque();
}

function carteRecette(r) {
  const photo = r.image ? `style="background-image:url('/recettes/img/${esc(r.image)}?v=${r.maj_le}')"` : '';
  return `
  <div class="carte-r" onclick="ouvrirFiche(${r.id})">
    <div class="photo" ${photo}>${r.image ? '' : '🍲'}</div>
    <button class="coeur ${r.favori ? 'on' : ''}" title="Favori"
      onclick="event.stopPropagation(); basculerFavori(${r.id}, this)">${r.favori ? '❤' : '♡'}</button>
    <div class="corps">
      <div class="titre">${esc(r.titre)}</div>
      ${r.note ? etoiles(r.note) : ''}
      <div class="meta">
        ${r.total_min ? `<span>⏱ ${duree(r.total_min)}</span>` : ''}
        ${r.portions ? `<span>👥 ${r.portions}</span>` : ''}
        <span>${esc(nomSource(r.source))}</span>
        ${r.impressions ? `<span title="Imprimée ${r.impressions} fois">🧾 ${r.impressions}</span>` : ''}
      </div>
    </div>
  </div>`;
}

function rendreBibliotheque() {
  const q = $('#r_q').value.trim();
  $('#r_compteur').textContent = `${R.liste.length} recette${R.liste.length > 1 ? 's' : ''}` +
    (R.total && R.total !== R.liste.length ? ` sur ${R.total}` : '');
  if (R.liste.length) {
    $('#r_grille').innerHTML = R.liste.map(carteRecette).join('');
  } else if (!R.total) {
    $('#r_grille').innerHTML = `<div class="vide-liste" style="grid-column:1/-1">
      <div style="font-size:3rem">👨‍🍳</div>
      <p><strong>Votre carnet est vide.</strong></p>
      <p>Tapez un plat dans la recherche puis « 🌐 Sur le web »,<br>
         ou synchronisez vos favoris Marmiton depuis le menu ＋.</p></div>`;
  } else {
    $('#r_grille').innerHTML = `<div class="vide-liste" style="grid-column:1/-1">
      Rien dans votre carnet${q ? ` pour « ${esc(q)} »` : ' avec ces filtres'}.
      <p>${q ? `<button class="btn" onclick="chercherWeb()">🌐 Chercher « ${esc(q)} » sur le web</button> ` : ''}
        <button class="btn sec" onclick="revenirAuCarnet()">Voir tout mon carnet (${R.total})</button></p></div>`;
  }
}

async function basculerFavori(id, btn) {
  const r = R.liste.find(x => x.id === id) || R.courante;
  const j = await api(`/api/recettes/${id}`, { method: 'PATCH', json: { favori: !r.favori } });
  Object.assign(r, { favori: j.recette.favori });
  if (btn) { btn.classList.toggle('on', r.favori); btn.textContent = r.favori ? '❤' : '♡'; }
  if (R.favoris && !r.favori) chargerRecettes();
}

/* ---------- Recherche web ---------- */
async function chercherWeb() {
  const saisie = $('#r_q').value.trim();
  if (saisie.length < 2) { $('#r_q').focus(); return toast('Tapez d\'abord ce que vous cherchez', false); }
  const q = R.requeteWeb || saisie;      // « un truc réconfortant sans viande » -> « gratin végétarien »
  $('#r_web').hidden = false;
  $('#r_web_bilan').innerHTML = '<span class="spinner"></span> recherche…';
  $('#r_web_grille').innerHTML = '';
  $('#r_web').scrollIntoView({ behavior: 'smooth', block: 'start' });
  try {
    const j = await api('/api/recettes/web?q=' + encodeURIComponent(q));
    $('#r_web_bilan').textContent = (q !== saisie ? `« ${q} » · ` : '') + j.sources.map(s => `${s.nom} ${s.n}`).join(' · ');
    R.web = j.resultats;
    $('#r_web_grille').innerHTML = j.resultats.map(carteWeb).join('') || '<div class="vide-liste" style="grid-column:1/-1">Aucun résultat sur les sites de recettes.</div>';
    observerVignettes();
  } catch (e) { $('#r_web_bilan').textContent = '❌ ' + e.message; }
}

function carteWeb(r, i) {
  return `
      <div class="carte-r" data-i="${i}" onclick="apercuWeb(${i})">
        <div class="photo chargement"></div>
        <span class="badge">${esc(r.source)}</span>
        <div class="corps"><div class="titre">${esc(r.titre)}</div><div class="meta"></div></div>
        <div class="actions-web" onclick="event.stopPropagation()">
          ${r.id ? `<button class="btn sec" onclick="ouvrirFiche(${r.id})">✔<span class="lib"> Dans le carnet</span></button>`
                 : `<button class="btn sec" onclick="ajouterWeb(${i}, this)" title="Ajouter au carnet">＋<span class="lib"> Carnet</span></button>`}
          ${imprimanteRecette() ? `<button class="btn" onclick="imprimerWeb(${i}, this)">🖨</button>` : ''}
        </div>
      </div>`;
}

/* Photos, temps et note des résultats web : récupérés par le serveur
   (les sites bloquent souvent l'affichage direct), au fil du défilement. */
const VIGNETTES = { file: [], actifs: 0, obs: null };
function observerVignettes() {
  VIGNETTES.obs?.disconnect(); VIGNETTES.file = [];
  VIGNETTES.obs = new IntersectionObserver(entrees => entrees.forEach(e => {
    if (!e.isIntersecting) return;
    VIGNETTES.obs.unobserve(e.target); VIGNETTES.file.push(e.target); pomperVignettes();
  }), { rootMargin: '300px' });
  document.querySelectorAll('#r_web_grille .carte-r[data-i], #id_web_grille .carte-r[data-i]').forEach(c => VIGNETTES.obs.observe(c));
  if (['note', 'rapide'].includes($('#f_tri').value)) chargerToutesVignettes();
}
/* Trier par note ou par temps demande les infos de tous les résultats, pas seulement des visibles */
function chargerToutesVignettes() {
  document.querySelectorAll('#r_web_grille .carte-r[data-i], #id_web_grille .carte-r[data-i]').forEach(c => {
    if (c.dataset.demandee) return;
    VIGNETTES.obs?.unobserve(c); VIGNETTES.file.push(c);
  });
  pomperVignettes();
}
function pomperVignettes() {
  while (VIGNETTES.actifs < 4 && VIGNETTES.file.length) {
    const carte = VIGNETTES.file.shift(), r = R.web[carte.dataset.i];
    if (!r || carte.dataset.demandee) continue;
    carte.dataset.demandee = 1;
    VIGNETTES.actifs++;
    api('/api/recettes/web/infos?' + new URLSearchParams({ url: r.url, image: r.image || '' }))
      .then(j => remplirCarteWeb(carte, r, j)).catch(() => remplirCarteWeb(carte, r, {}))
      .finally(() => { VIGNETTES.actifs--; pomperVignettes(); });
  }
}
function remplirCarteWeb(carte, r, j) {
  const photo = carte.querySelector('.photo');
  photo.classList.remove('chargement');
  if (j.image) {
    const img = new Image();
    img.onload = () => { r.vignette = img.src; photo.style.backgroundImage = `url('${img.src}')`; photo.classList.add('chargee'); };
    img.onerror = () => { photo.textContent = '🍽'; };
    img.src = '/recettes/vignettes/' + j.image;
  } else photo.textContent = '🍽';
  Object.assign(r, { total_min: j.total_min, note_web: j.note });
  if (['note', 'rapide'].includes($('#f_tri').value)) trierWebPlusTard();
  carte.querySelector('.meta').innerHTML = [
    j.note ? `<span title="${j.avis || 0} avis">★ ${Number(j.note).toFixed(1)}${j.avis ? ` (${j.avis})` : ''}</span>` : '',
    j.total_min ? `<span>⏱ ${duree(j.total_min)}</span>` : ''].join('');
}

async function ajouterWeb(i, btn) {
  const r = R.web[i];
  btn.disabled = true; btn.innerHTML = '<span class="spinner"></span>';
  try {
    const j = await api('/api/recettes/import', { method: 'POST', json: { url: r.url } });
    r.id = j.recette.id;
    btn.outerHTML = `<button class="btn sec" onclick="ouvrirFiche(${r.id})">✔<span class="lib"> Dans le carnet</span></button>`;
    toast(`« ${j.recette.titre} » ajoutée au carnet`);
    chargerFacettes(); chargerRecettes();
  } catch (e) { btn.disabled = false; btn.textContent = '＋ Carnet'; toast(e.message, false); }
}

async function imprimerWeb(i, btn) {
  const r = R.web[i];
  btn.disabled = true; btn.innerHTML = '<span class="spinner"></span>';
  try {
    if (r.id) await api(`/api/recettes/${r.id}/imprimer`, { method: 'POST', json: { options: optionsParDefaut() } });
    else await api('/api/recettes/imprimer-url', { method: 'POST', json: { url: r.url, options: optionsParDefaut() } });
    toast('🧾 Recette envoyée à l\'imprimante');
  } catch (e) { toast(e.message, false); }
  btn.disabled = false; btn.textContent = '🖨';
}

async function apercuWeb(i) {
  const r = R.web[i];
  if (r.id) return ouvrirFiche(r.id);
  $('#fi_titre').textContent = r.titre;
  $('#fi_contenu').innerHTML = '<p><span class="spinner"></span> Lecture de la recette…</p>';
  ouvrir('d_fiche');
  try {
    const j = await api('/api/recettes/web/apercu', { method: 'POST', json: { url: r.url } });
    const x = j.recette;
    $('#fi_titre').textContent = x.titre;
    $('#fi_contenu').innerHTML = `
      ${r.vignette || x.image_url ? `<img class="hero" referrerpolicy="no-referrer"
        src="${esc(r.vignette || x.image_url)}" alt="" onerror="this.remove()">` : ''}
      <div class="infos-fiche">${infosTexte(x)}<a href="${esc(r.url)}" target="_blank">${esc(r.source)} ↗</a></div>
      <h3>Ingrédients</h3><ul class="ing">${x.ingredients.map(l => `<li>${esc(l)}</li>`).join('')}</ul>
      <h3>Préparation</h3><ol class="et">${x.etapes.map(l => `<li>${esc(l)}</li>`).join('')}</ol>
      <p style="display:flex;gap:.6rem;flex-wrap:wrap;margin-top:1.4rem">
        <button class="btn" onclick="ajouterWebPuisOuvrir(${i}, this)">＋ Ajouter au carnet</button>
        ${imprimanteRecette() ? `<button class="btn sec" onclick="imprimerWeb(${i}, this)">🖨 Imprimer sans ajouter</button>` : ''}</p>`;
  } catch (e) { $('#fi_contenu').innerHTML = `<p>❌ ${esc(e.message)}</p><p><a href="${esc(r.url)}" target="_blank">Ouvrir la page</a></p>`; }
}
async function ajouterWebPuisOuvrir(i, btn) {
  btn.disabled = true;
  try {
    const j = await api('/api/recettes/import', { method: 'POST', json: { url: R.web[i].url } });
    R.web[i].id = j.recette.id; chargerFacettes(); chargerRecettes(); ouvrirFiche(j.recette.id);
  } catch (e) { btn.disabled = false; toast(e.message, false); }
}

/* ---------- Fiche ---------- */
function infosTexte(r) {
  return [r.portions ? `👥 ${r.portions} pers.` : (r.rendement ? `👥 ${esc(r.rendement)}` : ''),
          r.prep_min ? `🔪 ${duree(r.prep_min)}` : '', r.cuisson_min ? `🔥 ${duree(r.cuisson_min)}` : '',
          r.total_min ? `⏱ ${duree(r.total_min)}` : '', r.categorie ? `🍽 ${esc(r.categorie)}` : '',
          r.note_web ? `${Number(r.note_web).toFixed(1)}/5 sur le site` : '']
    .filter(Boolean).map(x => `<span>${x}</span>`).join('');
}
function optionsParDefaut() {
  return Object.assign({ photo: true, qr: true, commentaire: true, cases: true, etapes_espacees: true },
                       JSON.parse(localStorage.getItem('options_impr') || '{}'),
                       { portions: 0, imprimante: localStorage.getItem('imp_recette') || '' });
}

async function ouvrirFiche(id) {
  const j = await api(`/api/recettes/${id}`);
  const r = R.courante = j.recette;
  R.options = optionsParDefaut();
  R.options.portions = r.portions || 0;
  history.replaceState(null, '', `#recette=${id}`);
  $('#fi_titre').innerHTML = `${esc(r.titre)}`;
  const COCHES = { photo: '🖼 Photo', qr: '🔗 QR code', commentaire: '📝 Mes notes',
                   cases: '☐ Cases à cocher', etapes_espacees: '↕ Étapes aérées' };
  $('#fi_contenu').innerHTML = `
  <div class="fiche">
    <div>
      ${r.image ? `<img class="hero" src="/recettes/img/${esc(r.image)}?v=${r.maj_le}" alt="">` : ''}
      <div style="display:flex;align-items:center;gap:1rem;margin-top:.8rem;flex-wrap:wrap">
        <div class="note-clic" id="fi_note">${[1,2,3,4,5].map(n => `<span data-n="${n}" class="${n <= r.note ? 'on' : ''}">★</span>`).join('')}</div>
        <button class="btn sec petit" id="fi_fav">${r.favori ? '❤ Favori' : '♡ Ajouter aux favoris'}</button>
        ${r.url ? `<a href="${esc(r.url)}" target="_blank" class="aide">${esc(r.source)} ↗</a>` : ''}
      </div>
      <div class="infos-fiche">${infosTexte(r)}${r.cuisinee ? `<span>👨‍🍳 cuisinée ${r.cuisinee} fois</span>` : ''}</div>
      <div class="actions-fiche">
        <button class="btn" onclick="ouvrirCuisine()">👨‍🍳 Cuisiner</button>
        <button class="btn sec" onclick="planifierRecette(R.courante)">📅 Planifier</button>
        <button class="btn sec" onclick="recetteVersCourses(this)">🛒 Aux courses</button>
      </div>
      ${r.description ? `<p class="aide">${esc(r.description)}</p>` : ''}
      <div class="tags">${r.tags.map(t => `<span class="tag">#${esc(t)}</span>`).join('')}</div>
      <h3>Ingrédients</h3><ul class="ing" id="fi_ing"></ul>
      <h3>Préparation</h3><ol class="et">${r.etapes.map(l => `<li>${esc(l)}</li>`).join('')}</ol>
      <h3>Mes notes</h3>
      <textarea id="fi_com" placeholder="Astuces, variantes, « doubler l'ail »… (imprimées en bas du ticket)">${esc(r.commentaire)}</textarea>
      <label class="aide" style="display:block;margin-top:.6rem">Étiquettes (séparées par des virgules)</label>
      <input id="fi_tags" value="${esc(r.tags.join(', '))}" placeholder="hiver, apéro, enfants"
        style="width:100%;background:var(--carte2);border:1px solid var(--bord);color:var(--texte);border-radius:10px;padding:.6rem">
      <p style="display:flex;gap:.6rem;flex-wrap:wrap;margin-top:1.2rem">
        <button class="btn sec petit" onclick="ouvrirEdition(R.courante)">✏️ Modifier</button>
        <label class="btn sec petit" style="cursor:pointer">📷 Changer la photo
          <input type="file" accept="image/*" hidden onchange="changerPhoto(this)"></label>
        <button class="btn danger petit" onclick="supprimerRecette()">🗑 Supprimer</button>
      </p>
    </div>
    <aside class="panneau-impr">
      <div class="portions">
        <button onclick="portions(-1)">−</button><output id="fi_portions"></output>
        <button onclick="portions(1)">+</button>
      </div>
      <div class="coches">${Object.entries(COCHES).map(([k, l]) =>
        `<label><input type="checkbox" data-opt="${k}" ${R.options[k] ? 'checked' : ''}> ${l}</label>`).join('')}</div>
      <div class="cibles-impr" id="fi_cibles"></div>
      <div class="boutons-impr">
        <button class="btn" id="fi_imprimer" hidden>🖨 Imprimer</button>
        <button class="btn sec" id="fi_pdf" title="Fiche A4 à imprimer ou partager depuis cet appareil">📄 PDF</button>
      </div>
      <div class="ticket" id="fi_cadre"><img id="fi_apercu" alt="Aperçu"></div>
      <div class="aide" style="text-align:center" id="fi_aide_impr"></div>
    </aside>
  </div>`;
  ouvrir('d_fiche');

  $('#fi_note').onclick = async e => {
    const n = +e.target.dataset.n; if (!n) return;
    const note = n === r.note ? 0 : n;
    await sauver({ note });
    document.querySelectorAll('#fi_note span').forEach(s => s.classList.toggle('on', +s.dataset.n <= note));
    majApercu();
  };
  $('#fi_fav').onclick = async () => {
    await sauver({ favori: !r.favori });
    $('#fi_fav').textContent = r.favori ? '❤ Favori' : '♡ Ajouter aux favoris';
  };
  $('#fi_com').oninput = debounce(async () => { await sauver({ commentaire: $('#fi_com').value }); majApercu(); }, 700);
  $('#fi_tags').onchange = async () => {
    await sauver({ tags: $('#fi_tags').value.split(',').map(s => s.trim()).filter(Boolean) });
    chargerFacettes();
  };
  document.querySelectorAll('[data-opt]').forEach(c => c.onchange = () => {
    R.options[c.dataset.opt] = c.checked;
    const { portions, imprimante, ...garder } = R.options;
    localStorage.setItem('options_impr', JSON.stringify(garder));
    majApercu();
  });
  rendreCibles();
  $('#fi_imprimer').onclick = async () => {
    const b = $('#fi_imprimer'); b.disabled = true; b.innerHTML = '<span class="spinner"></span> Impression…';
    try {
      const j = await api(`/api/recettes/${r.id}/imprimer`, { method: 'POST', json: { options: R.options } });
      toast(j.role === 'page' ? '🖨 Bon appétit ! La fiche est envoyée à l\'imprimante.' : '🧾 Bon appétit ! Le ticket sort de l\'imprimante.');
      r.impressions++;
    } catch (e) { toast(e.message, false); }
    b.disabled = false; b.textContent = '🖨 Imprimer';
  };
  $('#fi_pdf').onclick = () => window.open(`/api/recettes/${r.id}/fiche.pdf?` + new URLSearchParams(optionsUrl()), '_blank');
  portions(0);
}

async function sauver(champs) {
  const j = await api(`/api/recettes/${R.courante.id}`, { method: 'PATCH', json: champs });
  Object.assign(R.courante, j.recette);
  const l = R.liste.find(x => x.id === R.courante.id);
  if (l) Object.assign(l, champs);
  rendreBibliotheque();
}

/* Mise à l'échelle côté navigateur (même règle que quantites.py) */
function echelle(ligne, f) {
  if (!f || Math.abs(f - 1) < 1e-9) return ligne;
  const uni = { '½': '1/2', '¼': '1/4', '¾': '3/4', '⅓': '1/3', '⅔': '2/3' };
  let l = ligne.replace(/[½¼¾⅓⅔]/g, c => uni[c]);
  const N = String.raw`(?:\d+\s+\d+/\d+|\d+/\d+|\d+(?:[.,]\d+)?)`;
  const m = l.match(new RegExp(String.raw`^(\s*)(${N})(?:(\s*(?:à|-|–)\s*)(${N}))?`));
  if (!m) return ligne;
  const lire = s => { s = s.trim().replace(',', '.');
    return s.split(/\s+/).reduce((a, p) => a + (p.includes('/') ? p.split('/')[0] / p.split('/')[1] : +p), 0); };
  const fmt = v => { v *= f;
    v = v >= 100 ? Math.round(v / 5) * 5 : v >= 10 ? Math.round(v) : v >= 1 ? Math.round(v * 2) / 2 : Math.max(.25, Math.round(v * 4) / 4);
    return String(v).replace('.', ','); };
  return m[1] + fmt(lire(m[2])) + (m[4] ? ' à ' + fmt(lire(m[4])) : '') + l.slice(m[0].length);
}

function portions(delta) {
  const r = R.courante, o = R.options;
  if (r.portions) o.portions = Math.max(1, Math.min(40, (o.portions || r.portions) + delta));
  $('#fi_portions').textContent = r.portions ? `${o.portions} pers.` : (r.rendement || '—');
  const f = r.portions ? o.portions / r.portions : 1;
  $('#fi_ing').innerHTML = r.ingredients.map(l => `<li>${esc(echelle(l, f))}</li>`).join('');
  majApercu();
}
/* Imprimante choisie pour les recettes : tickets ou classique (mémorisée sur l'appareil) */
function imprimanteRecette() {
  const imps = imprimantesRecette();
  const voulue = R.options?.imprimante || localStorage.getItem('imp_recette');
  return imps.find(p => p.id === voulue) || imps.find(p => p.id === CONFIG?.ticket) || imps[0] || null;
}
function rendreCibles() {
  const imps = imprimantesRecette(), p = imprimanteRecette();
  R.options.imprimante = p?.id || '';
  $('#fi_imprimer').hidden = !p;
  $('#fi_cibles').innerHTML = imps.length > 1 ? imps.map(i => `<button class="puce ${i.id === p.id ? 'actif' : ''}"
      onclick="choisirImprimanteRecette('${esc(i.id)}')">${ICONE_ROLE[i.role]} ${esc(i.nom)}</button>`).join('') : '';
  const ticket = p?.role === 'ticket';
  $('#fi_cadre').className = ticket ? 'ticket' : 'feuille';
  $('#fi_aide_impr').textContent = ticket ? `Aperçu fidèle du ticket${R.courante.impressions ? ` · déjà imprimée ${R.courante.impressions} fois` : ''}`
    : p ? `Fiche A4 sur ${p.nom}` : 'Fiche A4 : ouvrez le PDF puis imprimez-le depuis cet appareil';
  majApercu();
}
function choisirImprimanteRecette(id) {
  R.options.imprimante = id; localStorage.setItem('imp_recette', id); rendreCibles();
}
const optionsUrl = () => Object.fromEntries(Object.entries(R.options).map(([k, v]) => [k, typeof v === 'boolean' ? (v ? 1 : 0) : v]));
const majApercu = debounce(() => {
  if (!R.courante || !$('#fi_apercu')) return;
  const ticket = imprimanteRecette()?.role === 'ticket';
  $('#fi_apercu').src = `/api/recettes/${R.courante.id}/${ticket ? 'apercu.png' : 'apercu-page.png'}?`
    + new URLSearchParams(optionsUrl()) + `&t=${Date.now()}`;
}, 250);

async function changerPhoto(input) {
  const fd = new FormData(); fd.append('file', input.files[0]);
  try { await api(`/api/recettes/${R.courante.id}/photo`, { method: 'POST', body: fd });
        ouvrirFiche(R.courante.id); chargerRecettes(); }
  catch (e) { toast(e.message, false); }
}
async function supprimerRecette() {
  if (!confirm(`Supprimer « ${R.courante.titre} » du carnet ?`)) return;
  await api(`/api/recettes/${R.courante.id}`, { method: 'DELETE' });
  fermer('d_fiche'); chargerFacettes(); chargerRecettes(); toast('Recette supprimée');
}

/* ---------- Édition / création ---------- */
function ouvrirEdition(r = null) {
  $('#menuAjout').classList.remove('ouvert');
  r = r || { titre: '', portions: 4, prep_min: 0, cuisson_min: 0, total_min: 0,
             ingredients: [], etapes: [], categorie: '', tags: [], description: '' };
  $('#ed_titre').textContent = r.id ? 'Modifier la recette' : 'Nouvelle recette';
  $('#ed_contenu').innerHTML = `
    <label>Titre</label><input id="ed_t" value="${esc(r.titre)}" placeholder="Tarte tatin de mamie">
    <div class="ligne2">
      <div><label>Personnes</label><input id="ed_p" type="number" min="0" value="${r.portions || 0}"></div>
      <div><label>Préparation (min)</label><input id="ed_pr" type="number" min="0" value="${r.prep_min || 0}"></div>
      <div><label>Cuisson (min)</label><input id="ed_cu" type="number" min="0" value="${r.cuisson_min || 0}"></div>
      <div><label>Catégorie</label><input id="ed_cat" value="${esc(r.categorie)}" placeholder="Dessert" list="ed_cats"></div>
    </div>
    <datalist id="ed_cats">${[...$('#f_categorie').options].slice(1).map(o => `<option>${esc(o.value)}</option>`).join('')}</datalist>
    <label>Ingrédients — un par ligne, quantité en premier (« 200 g de farine »)</label>
    <textarea id="ed_ing" rows="8">${esc(r.ingredients.join('\n'))}</textarea>
    <label>Étapes — une par ligne</label>
    <textarea id="ed_et" rows="8">${esc(r.etapes.join('\n'))}</textarea>
    <label>Étiquettes (séparées par des virgules)</label>
    <input id="ed_tags" value="${esc(r.tags.join(', '))}">
    <p style="margin-top:1.2rem"><button class="btn" id="ed_ok">${r.id ? 'Enregistrer' : 'Ajouter au carnet'}</button></p>`;
  ouvrir('d_edit');
  $('#ed_ok').onclick = async () => {
    const pr = +$('#ed_pr').value, cu = +$('#ed_cu').value;
    const d = { titre: $('#ed_t').value, portions: +$('#ed_p').value, prep_min: pr, cuisson_min: cu,
      total_min: pr + cu || r.total_min || 0, categorie: $('#ed_cat').value,
      ingredients: $('#ed_ing').value.split('\n'), etapes: $('#ed_et').value.split('\n'),
      tags: $('#ed_tags').value.split(',').map(s => s.trim()).filter(Boolean) };
    try {
      const j = r.id ? await api(`/api/recettes/${r.id}`, { method: 'PATCH', json: d })
                     : await api('/api/recettes', { method: 'POST', json: d });
      fermer('d_edit'); chargerFacettes(); chargerRecettes(); ouvrirFiche(j.recette.id);
    } catch (e) { toast(e.message, false); }
  };
}

/* ---------- Petites fenêtres : URL, lot, réglages ---------- */
function petite(titre, html) {
  $('#menuAjout').classList.remove('ouvert');
  $('#pe_titre').textContent = titre; $('#pe_contenu').innerHTML = html; ouvrir('d_petit');
}
function ouvrirAjoutUrl() {
  petite('Ajouter depuis une adresse', `
    <p class="aide">Collez l'adresse d'une recette : Marmiton, 750g, CuisineAZ, Journal des Femmes,
      Cookpad, Jow, Ricardo, HelloFresh… et plus de 700 autres sites.</p>
    <input id="pe_url" type="url" placeholder="https://www.marmiton.org/recettes/…">
    <p><button class="btn" id="pe_ok">Ajouter</button></p>`);
  $('#pe_url').focus();
  $('#pe_ok').onclick = async () => {
    const b = $('#pe_ok'); b.disabled = true; b.innerHTML = '<span class="spinner"></span> Lecture…';
    try { const j = await api('/api/recettes/import', { method: 'POST', json: { url: $('#pe_url').value } });
          fermer('d_petit'); chargerFacettes(); chargerRecettes(); ouvrirFiche(j.recette.id); }
    catch (e) { toast(e.message, false); b.disabled = false; b.textContent = 'Ajouter'; }
  };
}
function ouvrirLot() {
  petite('Importer une liste d\'adresses', `
    <p class="aide">Collez autant d'adresses que vous voulez (une par ligne, ou un texte qui en contient).</p>
    <textarea id="pe_lot" rows="10"></textarea>
    <p><button class="btn" id="pe_ok">Importer</button> <span id="pe_res" class="aide"></span></p>`);
  $('#pe_ok').onclick = async () => {
    const b = $('#pe_ok'); b.disabled = true; $('#pe_res').innerHTML = '<span class="spinner"></span> Import en cours…';
    try { const j = await api('/api/recettes/import-lot', { method: 'POST', json: { urls: $('#pe_lot').value } });
          $('#pe_res').textContent = `✅ ${j.importees} importée(s)` + (j.erreurs.length ? `, ${j.erreurs.length} échec(s)` : '');
          chargerFacettes(); chargerRecettes(); }
    catch (e) { $('#pe_res').textContent = '❌ ' + e.message; }
    b.disabled = false;
  };
}

async function ouvrirReglages() {
  const m = await api('/api/recettes/marmiton');
  const base = location.origin;
  const bookmarklet = `javascript:location.href='${base}/ajouter?url='+encodeURIComponent(location.href)`;
  petite('Synchro Marmiton & partage', `
    <h3 style="margin-top:0">❤️ Favoris Marmiton</h3>
    <p class="aide">Papillote lit votre carnet Marmiton et importe chaque recette en favori.
      Vos notes et commentaires ne sont jamais écrasés.</p>
    <label>1. Adresse de votre carnet (ouvrez-le sur marmiton.org et copiez l'adresse)</label>
    <input id="mm_url" value="${esc(m.carnet_url)}" placeholder="https://www.marmiton.org/…">
    <label>2. Cookie de session ${m.cookie_defini ? '(✅ déjà enregistré, recollez-le s\'il a expiré)' : ''}</label>
    <textarea id="mm_cookie" rows="3" placeholder="Sur marmiton.org connecté : outils de développement → Réseau → une requête → en-tête « Cookie » → copier la valeur"></textarea>
    <p style="display:flex;gap:.6rem;align-items:center;flex-wrap:wrap">
      <button class="btn" id="mm_sync">🔄 Enregistrer et synchroniser</button>
      <span class="aide" id="mm_derniere">${m.derniere ? 'Dernière synchro : ' + new Date(m.derniere * 1000).toLocaleString('fr-FR') : ''}</span></p>
    <div class="progression" id="mm_prog" hidden><div></div></div>
    <div class="aide" id="mm_msg"></div>

    <h3>📲 Envoyer une recette depuis l'iPhone ou le Mac</h3>
    <p class="aide"><strong>Favori de navigateur :</strong> glissez ce lien dans votre barre de favoris,
      puis cliquez-le sur n'importe quelle page de recette :
      <a class="btn sec petit" href="${esc(bookmarklet)}" onclick="event.preventDefault(); toast('Glissez ce bouton dans la barre de favoris')">＋ Papillote</a></p>
    <p class="aide"><strong>Raccourci iOS (menu Partager) :</strong> créez un raccourci « Recevoir les URL depuis
      la feuille de partage » → « Ouvrir l'URL » :</p>
    <code class="bloc">${esc(base)}/ajouter?url=[Entrée du raccourci]</code>
    <p class="aide">Ajoutez <code>&amp;imprimer=1</code> à la fin pour imprimer directement.</p>`);
  $('#mm_sync').onclick = async () => {
    try {
      await api('/api/recettes/marmiton', { method: 'POST', json: { carnet_url: $('#mm_url').value, cookie: $('#mm_cookie').value } });
      await api('/api/recettes/marmiton/sync', { method: 'POST' });
      suivreSynchro();
    } catch (e) { $('#mm_msg').textContent = '❌ ' + e.message; }
  };
  if (m.etat.en_cours) suivreSynchro();
}
async function suivreSynchro() {
  $('#mm_prog').hidden = false; $('#mm_sync').disabled = true;
  while (true) {
    const { etat } = await api('/api/recettes/marmiton');
    $('#mm_prog > div').style.width = etat.total ? (100 * etat.fait / etat.total) + '%' : '5%';
    $('#mm_msg').textContent = etat.message + (etat.total ? ` (${etat.fait}/${etat.total})` : '') +
      (etat.erreurs.length ? ` — ${etat.erreurs.length} échec(s)` : '');
    if (!etat.en_cours) break;
    await new Promise(r => setTimeout(r, 1200));
  }
  $('#mm_sync').disabled = false; chargerFacettes(); chargerRecettes();
}

/* Retour au carnet complet : recherche, filtres et résultats web effacés */
function revenirAuCarnet() {
  $('#r_q').value = ''; $('#r_effacer').hidden = true; R.requeteWeb = '';
  R.favoris = false; $('#f_favoris').classList.remove('actif');
  FILTRES.filter(f => f !== 'tri').forEach(f => {
    const el = $('#f_' + f); el.value = el.options[0].value; el.classList.remove('actif');
  });
  if ($('#f_tri').value === 'pertinence') $('#f_tri').value = 'recent';
  $('#r_web').hidden = true; R.web = [];
  chargerRecettes();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

/* Tri des résultats web selon le tri choisi (note du site, temps, nom) */
function trierWeb() {
  const grille = $('#r_web_grille'), tri = $('#f_tri').value;
  if ($('#r_web').hidden || !R.web?.length) return;
  const cle = {
    note: r => -(r.note_web || 0),
    rapide: r => r.total_min || 1e9,
    nom: r => (r.titre || '').toLocaleLowerCase('fr'),
  }[tri] || (() => 0);
  [...grille.querySelectorAll('.carte-r[data-i]')]
    .map(c => ({ c, r: R.web[c.dataset.i], i: +c.dataset.i }))
    .sort((a, b) => { const x = cle(a.r), y = cle(b.r); return x < y ? -1 : x > y ? 1 : a.i - b.i; })
    .forEach(({ c }) => grille.appendChild(c));
}
const trierWebPlusTard = debounce(trierWeb, 400);

/* ---------- Branchements ---------- */
$('#r_effacer').onclick = () => {
  $('#r_q').value = ''; $('#r_effacer').hidden = true;
  if ($('#f_tri').value === 'pertinence') $('#f_tri').value = 'recent';
  $('#r_web').hidden = true; R.web = []; chargerRecettes();
};
$('#r_q').addEventListener('input', () => { $('#r_effacer').hidden = !$('#r_q').value; R.requeteWeb = ''; });
$('#r_q').oninput = debounce(() => {
  if ($('#r_q').value.trim() && $('#f_tri').value === 'recent') $('#f_tri').value = 'pertinence';
  if (!$('#r_q').value.trim() && $('#f_tri').value === 'pertinence') $('#f_tri').value = 'recent';
  $('#r_web').hidden = true; chargerRecettes();
}, 220);
$('#r_q').onkeydown = e => { if (e.key === 'Enter' && !R.liste.length) chercherWeb(); };
$('#r_web_btn').onclick = chercherWeb;
$('#f_favoris').onclick = () => { R.favoris = !R.favoris; $('#f_favoris').classList.toggle('actif', R.favoris); chargerRecettes(); };
FILTRES.forEach(f => $('#f_' + f).onchange = () => {
  $('#f_' + f).classList.toggle('actif', !!$('#f_' + f).value && $('#f_' + f).value !== '0' && f !== 'tri');
  chargerRecettes();
  if (f === 'tri') { if (['note', 'rapide'].includes($('#f_tri').value)) chargerToutesVignettes(); trierWeb(); }
});
document.addEventListener('click', e => { if (!e.target.closest('#menuAjout')) $('#menuAjout').classList.remove('ouvert'); });
window.addEventListener('hashchange', () => {
  const m = location.hash.match(/^#recette=(\d+)/);
  if (m && (!R.courante || R.courante.id !== +m[1] || !$('#d_fiche').open)) { onglet('recettes'); ouvrirFiche(+m[1]); }
});
$('#d_fiche').addEventListener('close', () => history.replaceState(null, '', location.pathname));

(async () => {
  await chargerFacettes(); await chargerRecettes();
  const m = location.hash.match(/^#recette=(\d+)/);
  if (m) ouvrirFiche(+m[1]);
})();

async function importerJson(input) {
  $('#menuAjout').classList.remove('ouvert');
  const fd = new FormData(); fd.append('file', input.files[0]); input.value = '';
  try { const j = await api('/api/recettes/import-json', { method: 'POST', body: fd });
        toast(`📥 ${j.importees} recette${j.importees > 1 ? 's' : ''} importée${j.importees > 1 ? 's' : ''}`);
        chargerFacettes(); chargerRecettes(); }
  catch (e) { toast(e.message, false); }
}
