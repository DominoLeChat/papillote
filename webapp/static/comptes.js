/* ═══════════ Comptes ═══════════
   Pastille du compte en haut, « Mon compte » (mot de passe, appareils
   connectés, jetons d'accès) et gestion des comptes pour les administrateurs. */
let MOI = null;

const quand = t => t ? new Date(t * 1000).toLocaleString('fr-FR',
  { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : 'jamais';
const appareil = ua => {
  ua = ua || '';
  const os = /iPhone/.test(ua) ? 'iPhone' : /iPad/.test(ua) ? 'iPad' : /Android/.test(ua) ? 'Android'
    : /Mac OS X/.test(ua) ? 'Mac' : /Windows/.test(ua) ? 'Windows' : /Linux/.test(ua) ? 'Linux' : '';
  const nav = /Edg\//.test(ua) ? 'Edge' : /Firefox\//.test(ua) ? 'Firefox' : /Chrome\//.test(ua) ? 'Chrome'
    : /Safari\//.test(ua) ? 'Safari' : '';
  return [nav, os].filter(Boolean).join(' sur ') || 'Appareil inconnu';
};

async function chargerMoi() {
  MOI = await api('/api/moi');
  const admin = MOI.user.admin;
  document.body.classList.toggle('non-admin', !admin);
  if (!MOI.auth) return MOI;                       // connexion désactivée (développement)
  $('#moi').hidden = false;
  $('#moi').textContent = `👤 ${MOI.user.nom}`;
  rendreMonCompte();
  if (admin) chargerComptes();
  return MOI;
}

/* ---------- Mon compte ---------- */
function rendreMonCompte() {
  const z = $('#monCompte'); z.hidden = false;
  z.innerHTML = `
    <div class="titre-section"><h2>👤 Mon compte · ${esc(MOI.user.nom)}</h2>
      <button class="btn sec" onclick="seDeconnecter()">Se déconnecter</button></div>
    <h3>Mot de passe</h3>
    <div class="ligne2">
      <div><label>Mot de passe actuel</label><input type="password" id="mc_ancien" autocomplete="current-password"></div>
      <div><label>Nouveau (8 caractères min.)</label><input type="password" id="mc_nouveau" autocomplete="new-password"></div>
    </div>
    <p><button class="btn" id="mc_ok">Changer le mot de passe</button> <span class="aide" id="mc_msg"></span></p>
    <h3>Appareils connectés</h3>
    <div class="liste-comptes">${MOI.sessions.map(s => `
      <div class="ligne-compte"><strong>${esc(appareil(s.appareil))}${s.courante ? ' · cet appareil' : ''}</strong>
        <small>${esc(s.ip || '')} · depuis le ${quand(s.cree_le)}</small></div>`).join('')}</div>
    ${MOI.sessions.length > 1 ? '<button class="btn sec petit" onclick="deconnecterAutres(this)">Déconnecter les autres appareils</button>' : ''}
    <h3>Jetons d'accès</h3>
    <p class="aide">Pour Home Assistant, un raccourci iOS ou un script : envoyez l'en-tête
      <code>Authorization: Bearer &lt;jeton&gt;</code>. Le jeton n'est affiché qu'une fois.</p>
    <div class="liste-comptes">${MOI.jetons.map(j => `
      <div class="ligne-compte"><strong>${esc(j.nom)}</strong>
        <small><code>${esc(j.debut)}…</code> · créé le ${quand(j.cree_le)} · utilisé ${quand(j.dernier_usage)}</small>
        <button class="btn danger petit" onclick="revoquerJeton(${j.id})">Révoquer</button></div>`).join('')
      || '<p class="aide">Aucun jeton.</p>'}</div>
    <div id="mc_jeton"></div>
    <p><input id="mc_jeton_nom" placeholder="Nom du jeton (ex. Home Assistant)" style="max-width:280px">
      <button class="btn sec" onclick="creerJeton()">＋ Créer un jeton</button></p>`;
  $('#mc_ok').onclick = async () => {
    try {
      await api('/api/moi/mdp', { method: 'POST', json: { ancien: $('#mc_ancien').value, nouveau: $('#mc_nouveau').value } });
      $('#mc_ancien').value = $('#mc_nouveau').value = '';
      $('#mc_msg').textContent = '✅ Changé. Vos autres appareils ont été déconnectés.';
      chargerMoi();
    } catch (e) { $('#mc_msg').textContent = '❌ ' + e.message; }
  };
}

async function seDeconnecter() {
  await fetch('/api/deconnexion', { method: 'POST' });
  location.href = '/connexion';
}
async function deconnecterAutres(btn) {
  btn.disabled = true;
  const j = await api('/api/moi/deconnecter-autres', { method: 'POST' });
  toast(`${j.n} appareil(s) déconnecté(s)`); chargerMoi();
}
async function creerJeton() {
  const j = await api('/api/moi/jetons', { method: 'POST', json: { nom: $('#mc_jeton_nom').value || 'Jeton' } });
  await chargerMoi();
  $('#mc_jeton').innerHTML = `<p class="aide">Copiez-le maintenant, il ne sera plus affiché :</p>
    <div class="jeton-cree">${esc(j.jeton)}</div>`;
}
async function revoquerJeton(id) {
  if (!confirm('Révoquer ce jeton ? Ce qui l\'utilise ne pourra plus imprimer.')) return;
  await api('/api/moi/jetons/' + id, { method: 'DELETE' }); chargerMoi();
}

/* ---------- Gestion des comptes (administrateurs) ---------- */
async function chargerComptes() {
  const j = await api('/api/comptes'), z = $('#gestionComptes');
  z.hidden = false;
  z.innerHTML = `
    <div class="titre-section"><h2>👥 Comptes</h2></div>
    <div class="liste-comptes">${j.comptes.map(c => `
      <div class="ligne-compte">
        <strong>${esc(c.nom)}${c.id === MOI.user.id ? ' (vous)' : ''}</strong>
        <small>dernière connexion : ${quand(c.derniere_connexion)}</small>
        <label class="coche"><input type="checkbox" ${c.admin ? 'checked' : ''} ${c.id === MOI.user.id ? 'disabled' : ''}
          onchange="modifierCompte(${c.id}, { admin: this.checked }, this)"> administrateur</label>
        <button class="btn sec petit" onclick="reinitialiserMdp(${c.id}, '${esc(c.nom)}')">Nouveau mot de passe</button>
        ${c.id === MOI.user.id ? '' : `<button class="btn danger petit" onclick="supprimerCompte(${c.id}, '${esc(c.nom)}')">Supprimer</button>`}
      </div>`).join('')}</div>
    <h3>Ajouter un compte</h3>
    <div class="ligne2">
      <div><label>Nom</label><input id="gc_nom" autocomplete="off"></div>
      <div><label>Mot de passe (8 caractères min.)</label><input id="gc_mdp" type="password" autocomplete="new-password"></div>
    </div>
    <label class="coche"><input type="checkbox" id="gc_admin"> Administrateur (imprimantes, réglages, comptes)</label>
    <p><button class="btn" id="gc_ok">Créer le compte</button> <span class="aide" id="gc_msg"></span></p>`;
  $('#gc_ok').onclick = async () => {
    try {
      await api('/api/comptes', { method: 'POST', json: { nom: $('#gc_nom').value, mdp: $('#gc_mdp').value, admin: $('#gc_admin').checked } });
      toast('Compte créé'); chargerComptes();
    } catch (e) { $('#gc_msg').textContent = '❌ ' + e.message; }
  };
}
async function modifierCompte(id, champs, el) {
  try { await api('/api/comptes/' + id, { method: 'PATCH', json: champs }); toast('Enregistré'); }
  catch (e) { toast(e.message, false); if (el) el.checked = !el.checked; }
}
async function reinitialiserMdp(id, nom) {
  const mdp = prompt(`Nouveau mot de passe pour ${nom} (8 caractères min.) :`);
  if (!mdp) return;
  await modifierCompte(id, { mdp });
}
async function supprimerCompte(id, nom) {
  if (!confirm(`Supprimer le compte ${nom} ?`)) return;
  try { await api('/api/comptes/' + id, { method: 'DELETE' }); chargerComptes(); }
  catch (e) { toast(e.message, false); }
}

/* Démarrage : configuration + compte, puis l'assistant au premier lancement (admin) */
Promise.all([chargerConfig(), chargerMoi()])
  .then(([c, moi]) => {
    if (!moi?.user?.admin) return;
    chargerMaj();
    if (!c.bienvenue) ouvrirBienvenue();
  }).catch(() => {});
