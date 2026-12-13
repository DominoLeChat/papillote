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
  ['printer','dither','fond','force_fond','nettete','gamma','hauteur_mm']
    .forEach(k => fd.append(k, $('#p_' + k).value));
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

function terminerJob(carte, item) {
  carte.querySelector('img').src = `/gallery/${item.id}_dith.png`;
  carte.querySelector('.etape').textContent =
    `✅ ${item.w}×${item.h}px — ${item.printer}`;
  carte.querySelector('.boutons').innerHTML = `
    <button class="btn" style="padding:.4rem .8rem"
            onclick="imprimerItem('${item.id}', this)">🖨</button>
    <a class="btn sec" style="padding:.4rem .8rem; text-decoration:none"
       href="/gallery/${item.id}_dith.png" download>⬇️</a>`;
  sessionIds.push(item.id);
  // Grille des résultats en bas
  $('#zoneResultats').style.display = 'block';
  $('#resultats').insertAdjacentHTML('afterbegin', `
    <div class="vignette">
      <img src="/gallery/${item.id}_dith.png" loading="lazy">
      <div class="infos">${item.name}</div>
      <div class="actions">
        <button onclick="imprimerItem('${item.id}', this)">🖨</button>
        <button onclick="location.href='/gallery/${item.id}_dith.png'">⬇️</button>
      </div>
    </div>`);
}

async function toutImprimer(btn) {
  if (!sessionIds.length) return;
  btn.disabled = true; btn.textContent = '⏳ Impression…';
  const r = await (await fetch('/api/print-batch', { method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ids: sessionIds }) })).json();
  btn.disabled = false;
  btn.textContent = r.ok ? '✅ Tout est parti !' : '⚠️ Erreurs (voir galerie)';
  setTimeout(() => btn.textContent = '🖨 Tout imprimer', 4000);
}

/* ═══════════ GALERIE ═══════════ */
let filtreCourant = 'all', itemsGalerie = [];
function brancherFiltresGalerie() {
  const imps = (CONFIG?.imprimantes || []);
  const presents = new Set(itemsGalerie.map(i => i.printer));
  $('#filtresGalerie').innerHTML = `<button data-f="all">Toutes</button>` +
    [...presents].map(id => `<button data-f="${esc(id)}">${esc(imps.find(p => p.id === id)?.nom || id)}</button>`).join('');
  document.querySelectorAll('#filtresGalerie button').forEach(b => {
    b.classList.toggle('actif', b.dataset.f === filtreCourant);
    b.onclick = () => { filtreCourant = b.dataset.f; brancherFiltresGalerie(); rendreGalerie(); };
  });
}

async function chargerGalerie() {
  itemsGalerie = (await (await fetch('/api/gallery')).json()).items;
  brancherFiltresGalerie(); rendreGalerie();
}
function rendreGalerie() {
  const items = itemsGalerie.filter(i => filtreCourant === 'all' || i.printer === filtreCourant);
  const nomImp = id => (CONFIG?.imprimantes || []).find(p => p.id === id)?.nom || id;
  $('#grille').innerHTML = items.map(i => `
    <div class="vignette" id="v_${i.id}">
      <input type="checkbox" value="${i.id}" onchange="majSelection()">
      <img src="/gallery/${i.id}_dith.png" loading="lazy"
           onclick="this.src = this.src.includes('_dith') ? '/gallery/${i.id}_orig${i.ext}' : '/gallery/${i.id}_dith.png'"
           title="Cliquer : original / tramé">
      <div class="infos">${esc(i.name)}<br>${i.date} — ${esc(nomImp(i.printer))} ${i.w}×${i.h}</div>
      <div class="actions">
        <button onclick="imprimerItem('${i.id}', this)">🖨</button>
        <button onclick="location.href='/gallery/${i.id}_dith.png'">⬇️</button>
        <button onclick="supprimer('${i.id}')">🗑</button>
      </div>
    </div>`).join('') || '<p>Aucune image dans cette catégorie.</p>';
  majSelection();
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
  const r = await (await fetch('/api/print-batch', { method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ids: selection() }) })).json();
  btn.disabled = false;
  btn.textContent = r.ok ? '✅ Envoyé !' : '⚠️ Erreurs';
  setTimeout(() => btn.textContent = '🖨 Imprimer la sélection', 3000);
}
async function imprimerItem(id, btn) {
  btn.disabled = true;
  const r = await (await fetch(`/api/item/${id}/print`, { method: 'POST' })).json();
  btn.disabled = false; btn.textContent = r.ok ? '✅' : '❌';
  setTimeout(() => btn.textContent = '🖨', 2500);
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
  PLUGINS_CACHE = r.plugins;
  $('#listePlugins').innerHTML = r.plugins.map(p => `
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
    </div>`).join('');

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
