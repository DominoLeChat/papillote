/* ═══════════ Courses en ligne : panier drive et dernières courses → frigo ═══════════ */

/* ---------- Panier drive (onglet Courses, bouton 🚗 Drive) ---------- */
async function basculerDrive() {
  if (CO.drive) { CO.drive = null; localStorage.removeItem('drive_ouvert'); }
  else { await chargerDrive(false); localStorage.setItem('drive_ouvert', '1'); }
  $('#co_drive_btn').classList.toggle('actif', !!CO.drive);
  rendreCourses();
}
async function chargerDrive(rendre = true) {
  const j = await api('/api/drive');
  CO.drive = { ...j, parId: Object.fromEntries(j.articles.map(a => [a.id, a])) };
  $('#co_drive_btn')?.classList.add('actif');
  if (rendre) rendreCourses();
}
const enseigneDrive = () => CO.drive.enseignes.find(e => e.id === CO.drive.reglages.enseigne);

function barreDrive() {
  const d = CO.drive, e = enseigneDrive();
  const choix = `<select onchange="reglerDrive({ enseigne: this.value })">
      <option value="">Choisir le drive…</option>
      ${d.enseignes.map(x => `<option value="${x.id}" ${x.id === d.reglages.enseigne ? 'selected' : ''}>${esc(x.nom)}</option>`).join('')}</select>`;
  let aide = '';
  if (!e) aide = 'Choisissez votre drive : chaque article ouvrira sa recherche, vous n\'aurez plus qu\'à l\'ajouter au panier.';
  else if (e.magasin && !d.reglages.magasin)
    aide = `<form onsubmit="event.preventDefault(); reglerDrive({ magasin: this.m.value })" class="ajout-course">
      <input name="m" placeholder="Collez l'adresse de votre magasin Leclerc Drive (ouvrez-le, copiez l'adresse)"><button class="btn">OK</button></form>`;
  else aide = `🛒 ouvre l'article sur ${esc(e.nom)} : ajoutez-le au panier et revenez. 📌 retient votre produit habituel.`;
  return `<div class="barre-drive">${choix}
      ${e ? `<button class="lien" onclick="reglagesDrive()">Réglages</button>` : ''}
      ${d.accueil ? `<a class="lien" href="${esc(d.accueil)}" target="papillote_drive" rel="noopener">Ouvrir ${esc(e.nom)} ↗</a>` : ''}
    </div><p class="aide">${aide}</p>`;
}

function boutonDrive(x) {
  const a = CO.drive.parId[x.id];
  if (!a && !CO.drive.recharge) {             // article ajouté depuis : on relit les liens
    CO.drive.recharge = true; setTimeout(() => chargerDrive().catch(() => {}), 0);
  }
  if (!a || !enseigneDrive()) return '';
  const url = a.produit?.url || a.lien;
  if (!url) return '';
  return `<a class="btn sec petit drive-lien ${a.produit ? 'retenu' : ''}" href="${esc(url)}" target="papillote_drive" rel="noopener"
      onclick="setTimeout(() => cocherCourse(${x.id}, true), 400)"
      title="${a.produit ? 'Votre produit habituel' : 'Chercher « ' + esc(a.terme) + ' »'}">🛒<span> ${a.produit ? 'Mon produit' : 'Chercher'}</span> ↗</a>
    <button class="suppr" onclick="retenirProduit(${x.id})" title="Retenir un produit précis">📌</button>`;
}

async function reglerDrive(champs) {
  try { await api('/api/drive/reglages', { method: 'POST', json: champs }); await chargerDrive(); }
  catch (e) { toast(e.message, false); }
}

function retenirProduit(id) {
  const a = CO.drive.parId[id], e = enseigneDrive();
  petite('📌 Produit habituel', `
    <p class="aide">Sur ${esc(e.nom)}, ouvrez la fiche du produit que vous prenez d'habitude pour « ${esc(a.texte)} »,
      copiez son adresse et collez-la ici. Le bouton ouvrira directement ce produit.</p>
    <input id="pe_url" type="url" value="${esc(a.produit?.url || '')}" placeholder="https://…">
    <p><button class="btn" id="pe_ok">Retenir</button>
      ${a.produit ? '<button class="btn sec" id="pe_oubli">Oublier</button>' : ''}</p>`);
  const envoyer = async url => {
    try { await api('/api/drive/produit', { method: 'POST', json: { cle: a.cle, url, nom: a.texte } });
          fermer('d_petit'); chargerDrive(); }
    catch (err) { toast(err.message, false); }
  };
  $('#pe_ok').onclick = () => envoyer($('#pe_url').value.trim());
  if (a.produit) $('#pe_oubli').onclick = () => envoyer('');
}

function reglagesDrive() {
  const d = CO.drive, e = enseigneDrive();
  petite(`🚗 ${e.nom}`, `
    ${e.magasin ? `<label>Adresse de votre magasin</label>
      <input id="dr_mag" value="${esc(d.reglages.magasin)}" placeholder="https://fdXX-courses.leclercdrive.fr/magasin-…">` : ''}
    <label>Adresse de recherche <small class="aide">({q} = le produit ; à changer seulement si le site a changé)</small></label>
    <input id="dr_mod" value="${esc(e.modele)}">
    <p><button class="btn" id="pe_ok">Enregistrer</button></p>
    <p class="aide">Papillote ne se connecte jamais à votre compte drive : les liens s'ouvrent dans votre navigateur,
      où vous êtes déjà connecté.</p>`);
  $('#pe_ok').onclick = async () => {
    const champs = { modeles: { [e.id]: $('#dr_mod').value.trim() } };
    if (e.magasin) champs.magasin = $('#dr_mag').value.trim();
    await reglerDrive(champs); fermer('d_petit');
  };
}

if (localStorage.getItem('drive_ouvert')) chargerDrive(false).catch(() => {});

/* ---------- Dernières courses → frigo (Idées, carte du frigo) ---------- */
const AC = { produits: [] };

async function ouvrirAchats() {
  const m = await api('/api/achats/mail');
  const r = m.reglages;
  petite('📥 Ranger mes dernières courses', `
    <p class="aide">Collez le détail d'une commande drive (sur le site, page « Mes commandes »),
      ou déposez la facture PDF ou l'e-mail de confirmation : Papillote repère les produits et les range au frigo.</p>
    <textarea id="ac_texte" rows="5" placeholder="Lait demi-écrémé 6x1L&#10;Tomates cerises 250 g&#10;…"></textarea>
    <p style="display:flex;gap:.6rem;align-items:center;flex-wrap:wrap">
      <button class="btn" id="ac_lire">Lire</button>
      <label class="btn sec">📄 Facture ou e-mail<input type="file" accept=".pdf,.eml,.html,.htm,.txt,application/pdf,message/rfc822" hidden onchange="lireAchats(this)"></label></p>
    <div id="ac_res"></div>
    <details class="ac-mail" ${r.utilisateur ? 'open' : ''}><summary>✉️ Automatique avec ma boîte mail</summary>
      <p class="aide">Papillote relève toutes les 6 heures les e-mails de commande d'Intermarché, Leclerc et Auchan.
        Utilisez un <b>mot de passe d'application</b> (Gmail, iCloud, Outlook : réglages de sécurité du compte),
        jamais votre mot de passe habituel. La boîte est lue sans rien modifier.</p>
      <div class="ligne2">
        <div><label>Adresse e-mail</label><input id="ac_user" type="email" value="${esc(r.utilisateur)}" autocomplete="off"></div>
        <div><label>Mot de passe d'application ${r.mot_de_passe_defini ? '(✅ enregistré)' : ''}</label>
          <input id="ac_mdp" type="password" autocomplete="new-password" placeholder="${r.mot_de_passe_defini ? '••••••••' : ''}"></div>
        <div><label>Serveur IMAP <small class="aide">(deviné d'après l'adresse)</small></label>
          <input id="ac_serveur" value="${esc(r.serveur)}" placeholder="imap.gmail.com"></div>
      </div>
      <label class="coche"><input type="checkbox" id="ac_auto" ${r.auto ? 'checked' : ''}> Relever automatiquement</label>
      <p style="display:flex;gap:.6rem;align-items:center;flex-wrap:wrap">
        <button class="btn sec" id="ac_relever">Enregistrer et relever</button>
        ${r.utilisateur ? '<button class="lien" id="ac_oublier">Oublier cette boîte</button>' : ''}
        <span class="aide" id="ac_msg">${esc(m.etat.message || (m.dernier ? 'Dernière relève : ' + new Date(m.dernier * 1000).toLocaleString('fr-FR') : ''))}</span></p>
    </details>`);
  $('#ac_lire').onclick = () => lireAchats();
  $('#ac_relever').onclick = releverMail;
  if ($('#ac_oublier')) $('#ac_oublier').onclick = async () => {
    await api('/api/achats/mail', { method: 'POST', json: { oublier: true } }); fermer('d_petit'); };
  if (m.etat.en_cours) suivreMail();
}

async function lireAchats(input) {
  let j;
  try {
    if (input) {
      const fd = new FormData(); fd.append('file', input.files[0]); input.value = '';
      j = await api('/api/achats/lire', { method: 'POST', body: fd });
    } else {
      const t = $('#ac_texte').value.trim(); if (!t) return $('#ac_texte').focus();
      j = await api('/api/achats/lire', { method: 'POST', json: { texte: t } });
    }
  } catch (e) { return toast(e.message, false); }
  AC.produits = j.produits;
  $('#ac_res').innerHTML = !j.produits.length
    ? '<p class="aide">Aucun produit alimentaire reconnu dans ce document.</p>'
    : `<div class="frigo-puces">${j.produits.map((p, i) => `
        <label class="puce-frigo ac-choix" title="${esc(p.ligne)}"><input type="checkbox" data-i="${i}" ${p.deja ? '' : 'checked'}>
          ${esc(p.texte)}${p.deja ? ' <small>(déjà là)</small>' : ''}</label>`).join('')}</div>
       <p><button class="btn" onclick="rangerAchats(this)">🧊 Ranger au frigo</button></p>`;
}
async function rangerAchats(btn) {
  const choisis = [...document.querySelectorAll('.ac-choix input:checked')].map(c => AC.produits[+c.dataset.i]);
  btn.disabled = true;
  try {
    const j = await api('/api/achats/ranger', { method: 'POST', json: { produits: choisis } });
    toast(`🧊 ${j.ajoutes} produit${j.ajoutes > 1 ? 's' : ''} rangé${j.ajoutes > 1 ? 's' : ''} au frigo`);
    fermer('d_petit'); if (typeof chargerIdees === 'function') chargerIdees();
  } catch (e) { toast(e.message, false); btn.disabled = false; }
}
async function releverMail() {
  try {
    await api('/api/achats/mail', { method: 'POST', json: {
      utilisateur: $('#ac_user').value.trim(), mot_de_passe: $('#ac_mdp').value,
      serveur: $('#ac_serveur').value.trim(), auto: $('#ac_auto').checked, relever: true } });
    suivreMail();
  } catch (e) { $('#ac_msg').textContent = '❌ ' + e.message; }
}
async function suivreMail() {
  $('#ac_relever').disabled = true;
  while (true) {
    const { etat } = await api('/api/achats/mail');
    if ($('#ac_msg')) $('#ac_msg').innerHTML = etat.en_cours ? '<span class="spinner"></span> ' + esc(etat.message) : esc(etat.message);
    if (!etat.en_cours) break;
    await new Promise(r => setTimeout(r, 1500));
  }
  if ($('#ac_relever')) $('#ac_relever').disabled = false;
  if (typeof chargerIdees === 'function' && $('#r_idees').classList.contains('actif')) chargerIdees();
}
