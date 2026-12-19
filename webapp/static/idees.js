/* ═══════════ Idées : frigo, goûts, saison, web ═══════════ */
const ID = { donnees: null, web: null };
const MOIS_N = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
const joli = s => String(s || '').replace(/^./, c => c.toUpperCase())
  .replace(/oe/g, 'œ').replace(/\bcreme\b/g, 'crème').replace(/\bepinard/g, 'épinard').replace(/\bceleri/g, 'céleri')
  .replace(/\bclementine/g, 'clémentine').replace(/\bmache\b/g, 'mâche').replace(/\bfeve/g, 'fève').replace(/\bpeche\b/g, 'pêche')
  .replace(/\bpasteque/g, 'pastèque').replace(/\bmure\b/g, 'mûre').replace(/^Epinard/, 'Épinard');

function sousRecettes(id) {
  if (!document.getElementById(id)) id = 'r_carnet';
  document.querySelectorAll('.sousnav-r button').forEach(b => b.classList.toggle('actif', b.dataset.rsous === id));
  document.querySelectorAll('#recettes .rsous').forEach(e => e.classList.toggle('actif', e.id === id));
  localStorage.setItem('sous_recettes', id);
  if (id === 'r_idees') chargerIdees();
}

async function chargerIdees() {
  const j = await api('/api/idees');
  ID.donnees = j;
  rendreFrigo(j.frigo, j.avec_le_frigo);
  const mois = MOIS_N[new Date().getMonth()];
  $('#id_profil').textContent = j.aime.length
    ? `Vous aimez : ${j.aime_libelles.slice(0, 5).join(', ')}…` : '';
  const section = (titre, l, sous = '', vide = '') => `
    <div class="section-idees"><h3>${titre} ${sous ? `<small>${sous}</small>` : ''}</h3>
      ${l.length ? `<div class="rangee">${l.map(carteIdee).join('')}</div>` : `<p class="aide">${vide}</p>`}</div>`;
  $('#id_sections').innerHTML = !j.total
    ? '<p class="vide-liste">Ajoutez quelques recettes à votre carnet : les idées s\'appuient sur vos favoris, vos notes et ce que vous cuisinez.</p>'
    : section('❤ À refaire', j.a_refaire, 'vos favoris et recettes bien notées, pas faites depuis un moment',
              'Mettez des recettes en favori ou notez-les ★★★★ pour les retrouver ici.')
      + section(`🌱 De saison en ${mois}`, j.saison, j.produits_saison.slice(0, 10).map(joli).join(', ').toLowerCase() + '…',
              'Aucune recette de votre carnet avec des produits de saison.')
      + section('🆕 Jamais essayées', j.jamais, 'dans votre carnet, classées selon vos goûts', 'Vous avez tout essayé !');
  if (ID.web) { R.web = ID.web; rendreIdeesWeb(); }
}

function carteIdee(r) {
  const photo = r.image ? `style="background-image:url('/recettes/img/${esc(r.image)}?v=${r.maj_le}')"` : '';
  const info = r.saison?.length ? '🌱 ' + r.saison.slice(0, 3).map(joli).join(', ')
    : r.depuis_jours ? `pas faite depuis ${r.depuis_jours > 60 ? Math.round(r.depuis_jours / 30) + ' mois' : r.depuis_jours + ' j'}`
    : r.cuisinee ? '' : (r.total_min ? '⏱ ' + duree(r.total_min) : '');
  return `<div class="carte-r idee" onclick="ouvrirFiche(${r.id})">
    <div class="photo" ${photo}>${r.image ? '' : '🍲'}</div>
    <div class="corps"><div class="titre">${esc(r.titre)}</div>
      ${r.note ? etoiles(r.note) : ''}<div class="meta"><span>${esc(info)}</span></div></div></div>`;
}

/* Exemple de recherche en langage courant : lancé dans « Mon carnet » */
function essayerEnvie(b) {
  sousRecettes('r_carnet');
  $('#r_q').value = b.textContent; $('#r_effacer').hidden = false; R.requeteWeb = '';
  $('#f_tri').value = 'pertinence';
  chargerRecettes();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

/* ---------- Frigo ---------- */
function rendreFrigo(stock, recettes) {
  $('#fr_vider').hidden = !stock.length;
  $('#fr_puces').innerHTML = stock.map(s => `<span class="puce-frigo" ${s.origine ? `title="${esc(s.origine)}"` : ''}>${esc(s.texte)}
    <button onclick="retirerFrigo(${s.id})" title="Retirer">✕</button></span>`).join('');
  $('#fr_resultats').innerHTML = !stock.length
    ? '<p class="aide">Notez ce qu\'il vous reste (ou rangez vos achats depuis la liste de courses) : Papillote cherche dans votre carnet ce que vous pouvez cuisiner avec.</p>'
    : !recettes.length ? '<p class="aide">Aucune recette du carnet n\'utilise ces ingrédients. Essayez <b>🌐 Sur le web</b> avec l\'un d\'eux.</p>'
    : `<div class="liste-frigo ${recettes.length > 6 ? 'repliee' : ''}">${recettes.slice(0, 12).map(r => `
      <div class="ligne-frigo" onclick="ouvrirFiche(${r.id})">
        ${r.image ? `<img src="/recettes/img/${esc(r.image)}?v=${r.maj_le}" alt="" loading="lazy">` : '<span class="pastille-plat">🍲</span>'}
        <div class="txt"><b>${esc(r.titre)}</b>
          <small class="avec">Avec : ${r.utilises.map(esc).join(', ')}</small>
          ${r.manquants.length ? `<small class="manque">Il manque : ${r.manquants.map(esc).join(', ')}</small>`
                               : '<small class="avec"><b>Vous avez tout !</b></small>'}</div>
        ${r.manquants.length ? `<button class="btn sec petit" onclick="event.stopPropagation(); manquantsAuxCourses(${r.id}, this)" title="Ajouter ce qui manque à la liste de courses">🛒</button>` : ''}
      </div>`).join('')}</div>
      ${recettes.length > 6 ? `<p><button class="lien" onclick="this.parentElement.previousElementSibling.classList.remove('repliee'); this.remove()">Voir ${Math.min(12, recettes.length) - 6} autres idées</button></p>` : ''}`;
}
async function ajouterFrigo(e) {
  e.preventDefault();
  const t = $('#fr_texte').value.trim(); if (!t) return;
  await api('/api/frigo', { method: 'POST', json: { texte: t } });
  $('#fr_texte').value = ''; chargerIdees();
}
async function retirerFrigo(id) { await api(`/api/frigo/${id}`, { method: 'DELETE' }); chargerIdees(); }
async function viderFrigo() {
  if (!confirm('Retirer tous les ingrédients du frigo ?')) return;
  await api('/api/frigo/vider', { method: 'POST' }); chargerIdees();
}
async function manquantsAuxCourses(id, btn) {
  btn.disabled = true;
  try { const j = await api(`/api/idees/manquants/${id}`, { method: 'POST' });
        toast(`🛒 ${j.articles} ingrédient${j.articles > 1 ? 's' : ''} ajouté${j.articles > 1 ? 's' : ''} aux courses`); compterCourses(); }
  catch (e) { toast(e.message, false); }
  btn.disabled = false;
}
async function rangerCourses(btn) {
  btn.disabled = true;
  try {
    const j = await api('/api/courses/ranger', { method: 'POST' });
    CO.articles = j.articles; rendreCourses();
    toast(j.ranges ? `🧊 ${j.ranges} article${j.ranges > 1 ? 's' : ''} rangé${j.ranges > 1 ? 's' : ''} au frigo` : 'Cochez d\'abord ce que vous avez acheté', !!j.ranges);
  } catch (e) { toast(e.message, false); }
  btn.disabled = false;
}

/* ---------- Surprise, web, planning ---------- */
async function surprendsMoi(btn) {
  btn.disabled = true;
  try { const j = await api('/api/idees/surprise'); ouvrirFiche(j.recette.id); }
  catch (e) { toast(e.message, false); }
  btn.disabled = false;
}
async function ideesWeb(btn) {
  btn.disabled = true; btn.innerHTML = '<span class="spinner"></span> Recherche selon vos goûts et la saison…';
  try {
    const j = await api('/api/idees/web');
    ID.web = j.resultats; ID.requetes = j.requetes;
    R.web = ID.web;
    rendreIdeesWeb();
  } catch (e) { btn.disabled = false; btn.textContent = 'Réessayer'; toast(e.message, false); }
}
function rendreIdeesWeb() {
  $('#id_web_req').textContent = ID.requetes?.length ? '« ' + ID.requetes.join(' », « ') + ' »' : '';
  $('#id_web_zone').innerHTML = ID.web.length ? `<button class="lien" onclick="ID.web=null; ideesWeb(this)">↻ D'autres idées</button>`
    : '<p class="aide">Pas de nouveauté trouvée pour l\'instant. <button class="lien" onclick="ideesWeb(this)">Réessayer</button></p>';
  $('#id_web_grille').innerHTML = ID.web.map(carteWeb).join('');
  observerVignettes();
}
async function remplirSemaine(btn) {
  btn.disabled = true;
  try {
    const j = await api('/api/planning/remplir', { method: 'POST', json: { debut: PL.debut, moments: ['soir'] } });
    toast(j.ajoutes ? `✨ ${j.ajoutes} soir${j.ajoutes > 1 ? 's' : ''} proposé${j.ajoutes > 1 ? 's' : ''} : changez ce qui ne vous tente pas`
                    : 'Tous les soirs sont déjà prévus', !!j.ajoutes);
    chargerPlanning();
  } catch (e) { toast(e.message, false); }
  btn.disabled = false;
}

if (localStorage.getItem('sous_recettes') === 'r_idees') sousRecettes('r_idees');
