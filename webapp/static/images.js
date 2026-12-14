/* Onglets Images (studio + galerie) et Autres (plugins de tickets).
   Repris tel quel de la v3, seule la navigation a changé. */
const sessionIds = [];        // items produits dans cette session studio

/* ═══════════ STUDIO ═══════════ */
const drop = $('#drop'), fichiers = $('#fichiers');
drop.onclick = () => fichiers.click();
drop.ondragover = e => { e.preventDefault(); drop.classList.add('over'); };
drop.ondragleave = () => drop.classList.remove('over');
drop.ondrop = e => { e.preventDefault(); drop.classList.remove('over');
                     [...e.dataTransfer.files].forEach(lancerJob); };
fichiers.onchange = () => { [...fichiers.files].forEach(lancerJob); fichiers.value = ''; };

async function lancerJob(f) {
  // Carte avec aperçu immédiat de l'original + croix de fermeture
  const carte = document.createElement('div');
  carte.className = 'job-card';
  carte.innerHTML = `
    <button class="fermer" onclick="this.parentElement.remove()">✕</button>
    <img src="${URL.createObjectURL(f)}">
    <div class="corps">
      <div class="nom">${f.name}</div>
      <div class="etape">Envoi au serveur…</div>
      <div class="barre"><div></div></div>
      <div class="boutons" style="margin-top:.6rem"></div>
    </div>`;
  $('#jobs').prepend(carte);
  const etape = carte.querySelector('.etape'), barre = carte.querySelector('.barre > div');

  const fd = new FormData();
  fd.append('file', f);
  ['dither','fond','force_fond','hauteur_mm'].forEach(k => fd.append(k, $('#p_' + k).value));
  // Netteté et gamma : seulement si on les a réglés, sinon chaque imprimante a les siens
  ['nettete','gamma'].forEach(k => { if ($('#p_' + k).dataset.touche) fd.append(k, $('#p_' + k).value); });
  fd.append('printers', [...document.querySelectorAll('#p_cibles input:checked')].map(c => c.value).join(','));
  if (!$('#p_ia').checked) fd.append('sans_ia', '1');

  try {
    const r = await (await fetch('/api/dither', { method: 'POST', body: fd })).json();
    if (!r.ok) throw r.error;
    // Polling de la progression
    while (true) {
      await new Promise(res => setTimeout(res, 700));
      const j = await (await fetch('/api/job/' + r.job)).json();
      if (!j.ok) throw j.error;
      etape.textContent = j.stage;
      barre.style.width = Math.round(j.progress * 100) + '%';
      if (j.status === 'error') throw j.error;
      if (j.status === 'done') { terminerJob(carte, j.item); break; }
    }
  } catch (e) {
    etape.innerHTML = `<span style="color:#ff5b5b">❌ ${e}</span>`;
  }
}

const nomImp = id => (CONFIG?.imprimantes || []).find(p => p.id === id)?.nom || id;
const iconeImp = id => ICONE_ROLE[(CONFIG?.imprimantes || []).find(p => p.id === id)?.role] || '🏷';
const ITEMS = {};                       // id -> élément (studio + galerie)

/* Bascule d'aperçu entre les versions d'un élément */
function puceVersions(item, cible) {
  if (item.versions.length < 2) return '';
  return `<div class="versions">${item.versions.map((v, k) => `
    <button class="${k ? '' : 'actif'}" data-k="${k}"
      onclick="event.stopPropagation(); montrerVersion('${item.id}', ${k}, this, '${cible}')">${iconeImp(v.printer)} ${esc(nomImp(v.printer))}</button>`).join('')}</div>`;
}
function montrerVersion(id, k, btn, cible) {
  const v = ITEMS[id].versions[k], bloc = btn.closest(cible);
  bloc.querySelectorAll('.versions button').forEach(b => b.classList.toggle('actif', b === btn));
  const img = bloc.querySelector('img'); img.src = '/gallery/' + v.fichier; img.dataset.k = k;
  const dl = bloc.querySelector('a[download]'); if (dl) dl.href = '/gallery/' + v.fichier;
  const t = bloc.querySelector('.taille'); if (t) t.textContent = `${v.w}×${v.h}`;
}

/* Proposition d'impression discrète, sous l'image tramée */
function propositionImpression(item) {
  return `<div class="proposer">
    <span>Imprimer ?</span>
    ${item.versions.map(v => `<button class="btn sec" onclick="imprimerItem('${item.id}', this, '${esc(v.printer)}')">
      ${iconeImp(v.printer)} ${esc(nomImp(v.printer))}</button>`).join('')}
    <button class="lien" onclick="this.parentElement.remove()">Plus tard</button>
  </div>`;
}

function terminerJob(carte, item) {
  ITEMS[item.id] = item;
  const v0 = item.versions[0];
  carte.querySelector('img').src = '/gallery/' + v0.fichier;
  carte.querySelector('.barre').remove();
  carte.querySelector('.etape').innerHTML =
    `✅ ${item.versions.length > 1 ? item.versions.length + ' versions' : esc(nomImp(v0.printer))}
     · <span class="taille">${v0.w}×${v0.h}</span>
     · <a download href="/gallery/${v0.fichier}">télécharger</a>`;
  carte.querySelector('.boutons').innerHTML = puceVersions(item, '.job-card') + propositionImpression(item);
  sessionIds.push(item.id);
  $('#zoneResultats').style.display = 'block';
  $('#resultats').insertAdjacentHTML('afterbegin', `
    <div class="vignette">
      <img src="/gallery/${v0.fichier}" loading="lazy">
      <div class="infos">${esc(item.name)}</div>
      ${puceVersions(item, '.vignette')}
      <div class="actions">${boutonsImpression(item)}
        <a download href="/gallery/${v0.fichier}"><button>⬇️</button></a>
      </div>
    </div>`);
  majToutImprimer();
}

function boutonsImpression(item) {
  // Versions tramées (thermiques) + la photo d'origine sur les imprimantes classiques
  const cibles = [...item.versions.map(v => v.printer),
                  ...(CONFIG?.imprimantes || []).filter(p => p.role === 'page').map(p => p.id)];
  return cibles.map(pid => `<button title="Imprimer sur ${esc(nomImp(pid))}"
    onclick="imprimerItem('${item.id}', this, '${esc(pid)}')">🖨${cibles.length > 1 ? ' ' + iconeImp(pid) : ''}</button>`).join('');
}

function majToutImprimer() {
  const zone = $('#toutImprimer'); if (!zone) return;
  const imps = (CONFIG?.imprimantes || []).filter(p =>
    sessionIds.some(id => ITEMS[id]?.versions.some(v => v.printer === p.id)));
  zone.innerHTML = imps.map(p => `<button class="btn" onclick="toutImprimer(this, '${esc(p.id)}')">
    🖨 Tout imprimer${imps.length > 1 ? ' sur ' + esc(p.nom) : ''}</button>`).join(' ');
}

async function toutImprimer(btn, printer) {
  const ids = sessionIds.filter(id => ITEMS[id]?.versions.some(v => v.printer === printer));
  if (!ids.length) return;
  const txt = btn.textContent;
  btn.disabled = true; btn.textContent = '⏳ Impression…';
  const r = await (await fetch('/api/print-batch', { method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ids, printer }) })).json();
  btn.disabled = false;
  btn.textContent = r.ok ? '✅ Tout est parti !' : '⚠️ ' + (r.resultats.find(x => !x.ok)?.error || 'Erreurs');
  setTimeout(() => btn.textContent = txt, 4000);
}

/* ═══════════ GALERIE ═══════════ */
let filtreCourant = 'all', itemsGalerie = [];
function brancherFiltresGalerie() {
  const presents = new Set(itemsGalerie.flatMap(i => i.versions.map(v => v.printer)));
  $('#filtresGalerie').innerHTML = `<button data-f="all">Toutes</button>` +
    [...presents].map(id => `<button data-f="${esc(id)}">${esc(nomImp(id))}</button>`).join('');
  document.querySelectorAll('#filtresGalerie button').forEach(b => {
    b.classList.toggle('actif', b.dataset.f === filtreCourant);
    b.onclick = () => { filtreCourant = b.dataset.f; brancherFiltresGalerie(); rendreGalerie(); };
  });
}

async function chargerGalerie() {
  itemsGalerie = (await (await fetch('/api/gallery')).json()).items;
  itemsGalerie.forEach(i => ITEMS[i.id] = i);
  brancherFiltresGalerie(); rendreGalerie();
}
function rendreGalerie() {
  const items = itemsGalerie.filter(i => filtreCourant === 'all' || i.versions.some(v => v.printer === filtreCourant));
  $('#grille').innerHTML = items.map(i => {
    const k = Math.max(0, i.versions.findIndex(v => v.printer === filtreCourant)), v = i.versions[k];
    return `
    <div class="vignette" id="v_${i.id}">
      <input type="checkbox" value="${i.id}" onchange="majSelection()">
      <img src="/gallery/${v.fichier}" data-k="${k}" loading="lazy"
           onclick="basculerOriginal(this, '${i.id}')" title="Cliquer : original / tramé">
      <div class="infos">${esc(i.name)}<br>${i.date} · <span class="taille">${v.w}×${v.h}</span></div>
      ${puceVersions(i, '.vignette')}
      <div class="actions">${boutonsImpression(i)}
        <a download href="/gallery/${v.fichier}"><button>⬇️</button></a>
        <button onclick="supprimer('${i.id}')">🗑</button>
      </div>
    </div>`; }).join('') || '<p>Aucune image dans cette catégorie.</p>';
  if (filtreCourant !== 'all') items.forEach(i => {
    const k = i.versions.findIndex(v => v.printer === filtreCourant);
    document.querySelectorAll(`#v_${i.id} .versions button`).forEach(b => b.classList.toggle('actif', +b.dataset.k === k));
  });
  majSelection();
}
function basculerOriginal(img, id) {
  const i = ITEMS[id], v = i.versions[+img.dataset.k || 0];
  img.src = img.src.includes('_orig') ? '/gallery/' + v.fichier : `/gallery/${id}_orig${i.ext}`;
}
function selection() {
  return [...document.querySelectorAll('#grille input:checked')].map(c => c.value);
}
function majSelection() {
  const n = selection().length;
  $('#barreSel').style.display = n ? 'block' : 'none';
  $('#nbSel').textContent = `${n} sélectionnée(s)`;
}
async function imprimerSelection(btn) {
  btn.disabled = true; btn.textContent = '⏳…';
  const printer = filtreCourant !== 'all' ? filtreCourant : '';
  const r = await (await fetch('/api/print-batch', { method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ids: selection(), printer }) })).json();
  btn.disabled = false;
  btn.textContent = r.ok ? '✅ Envoyé !' : '⚠️ Erreurs';
  setTimeout(() => btn.textContent = '🖨 Imprimer la sélection', 3000);
}
async function imprimerItem(id, btn, printer = '') {
  const txt = btn.innerHTML;
  btn.disabled = true; btn.innerHTML = '<span class="spinner"></span>';
  const r = await (await fetch(`/api/item/${id}/print`, { method: 'POST',
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ printer }) })).json();
  btn.disabled = false;
  const zone = btn.closest('.proposer');
  if (zone && r.ok) { zone.innerHTML = `<span>✅ Envoyée sur ${esc(nomImp(r.printer))}</span>
    <button class="lien" onclick="this.parentElement.replaceWith(document.createRange().createContextualFragment(propositionImpression(ITEMS['${id}'])))">Imprimer encore</button>`; return; }
  btn.innerHTML = r.ok ? '✅' : '❌';
  if (!r.ok) toast(r.error, false);
  setTimeout(() => btn.innerHTML = txt, 2500);
}
async function supprimer(id) {
  if (!confirm('Supprimer cette image ?')) return;
  await fetch(`/api/item/${id}`, { method: 'DELETE' });
  itemsGalerie = itemsGalerie.filter(i => i.id !== id);
  rendreGalerie();
}

/* ═══════════ PLUGINS ═══════════ */
let PLUGINS_CACHE = [];

async function chargerPlugins() {
  const r = await (await fetch('/api/plugins')).json();
  PLUGINS_CACHE = (CONFIG?.imprimantes || []).some(p => p.role === 'ticket') ? r.plugins : [];
  r.plugins = PLUGINS_CACHE;
  const groupes = [['quotidien', '☀️ Au quotidien'], ['jeu', '🎲 Mini-jeux']];
  $('#listePlugins').innerHTML = groupes.map(([g, titre]) => {
    const liste = r.plugins.filter(p => (p.categorie || 'quotidien') === g);
    return liste.length ? `<h3 class="plugins-titre">${titre}</h3>` + liste.map(carteplugin).join('') : '';
  }).join('');
  bindPlugins();
}

function carteplugin(p) {
  return `
    <div class="carte plugin">
      <div class="ic">${p.icon}</div>
      <div class="desc"><strong>${p.name}</strong><br><small>${p.desc}</small><br>
        ${(p.params || []).map(pa => `<label style="font-size:.8rem;color:#9aa4b8">${pa.label} </label>` +
          (pa.type === 'city'
            ? `<span style="position:relative;display:inline-block">
                 <input id="pp_${p.id}_${pa.id}_aff" type="text" autocomplete="off"
                        placeholder="${pa.placeholder ?? ''}" style="width:240px;margin:.3rem .6rem 0 0"
                        oninput="chercherVille(this, '${p.id}', '${pa.id}')">
                 <input id="pp_${p.id}_${pa.id}" type="hidden" value="${pa.default ?? ''}">
                 <div id="pp_${p.id}_${pa.id}_liste" class="geo-liste"></div>
               </span>`
            : pa.type === 'select'
            ? `<select id="pp_${p.id}_${pa.id}" style="margin:.3rem .6rem 0 0">
                ${pa.options.map(o => `<option ${o === pa.default ? 'selected' : ''}>${o}</option>`).join('')}
               </select>`
            : `<input id="pp_${p.id}_${pa.id}" type="${pa.type}" value="${pa.default ?? ''}"
                      placeholder="${pa.placeholder ?? ''}"
                      style="margin:.3rem .6rem 0 0; width:${pa.type === 'text' ? '220px' : '70px'}">`)).join('')}
      </div>
      <button class="btn" data-pid="${p.id}">🖨 Imprimer</button>
    </div>`;
}

function bindPlugins() {
  // Liaison des boutons SANS injection de JSON dans le HTML (apostrophe-proof)
  document.querySelectorAll('#listePlugins button[data-pid]').forEach(b => {
    b.onclick = () => lancerPlugin(
      PLUGINS_CACHE.find(x => x.id === b.dataset.pid), b);
  });
}

/* --- Autocomplete ville (débouncé) --- */
let geoTimer = null;
function chercherVille(input, pid, paid) {
  const liste = $(`#pp_${pid}_${paid}_liste`);
  $(`#pp_${pid}_${paid}`).value = input.value;   // repli : texte brut géocodé côté serveur
  clearTimeout(geoTimer);
  if (input.value.length < 2) { liste.innerHTML = ''; return; }
  geoTimer = setTimeout(async () => {
    const r = await (await fetch('/api/geo?q=' + encodeURIComponent(input.value))).json();
    liste.innerHTML = (r.resultats || []).map(v =>
      `<div onclick="choisirVille('${pid}','${paid}',this.dataset.v,this.textContent)"
            data-v="${v.value}">${v.label}</div>`).join('');
  }, 350);
}
function choisirVille(pid, paid, valeur, label) {
  $(`#pp_${pid}_${paid}`).value = valeur;          // "lat|lon|nom"
  $(`#pp_${pid}_${paid}_aff`).value = label;
  $(`#pp_${pid}_${paid}_liste`).innerHTML = '';
}

/* --- lancerPlugin : les erreurs ne sont plus avalées --- */
async function lancerPlugin(p, btn) {
  btn.disabled = true; btn.textContent = '⏳…';
  const params = {};
  (p.params || []).forEach(pa => params[pa.id] = $(`#pp_${p.id}_${pa.id}`).value);
  try {
    const rep = await fetch(`/api/plugins/${p.id}/print`,
      { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(params) });
    const r = await rep.json();
    $('#logTickets').innerHTML = `<div class="msg ${r.ok ? 'ok' : 'ko'}">
      ${r.ok ? '✅ ' + p.name + ' envoyé' : '❌ ' + r.error}</div>`;
  } catch (e) {
    $('#logTickets').innerHTML = `<div class="msg ko">❌ ${p.name} : ${e}</div>`;
  } finally { btn.disabled = false; btn.textContent = '🖨 Imprimer'; }
}
