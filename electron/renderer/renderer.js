'use strict';
const $ = (id) => document.getElementById(id);
const DESTS = [
  ['local', 'Pasta local'], ['telegram', 'Telegram'], ['dropbox', 'Dropbox'],
  ['gdrive', 'Google Drive'], ['webdav', 'WebDAV (Nextcloud etc)'],
];
const FIELDS = [
  ['sms_mode', 'Modo SMS (demo ou provider)'], ['sms_provider_url', 'URL servidor SMS provider'],
  ['sms_provider_key', 'Key provider SMS', 'password'],
  ['telegram_bot_token', 'Telegram bot token', 'password'], ['telegram_chat_id', 'Telegram chat_id'],
  ['dropbox_access_token', 'Dropbox access token', 'password'], ['dropbox_folder', 'Pasta Dropbox'],
  ['gdrive_access_token', 'Google Drive access token', 'password'], ['gdrive_folder_id', 'Google Drive folder_id (opcional)'],
  ['local_folder', 'Pasta local'],
  ['webdav_url', 'URL WebDAV'], ['webdav_user', 'Utilizador WebDAV'], ['webdav_pass', 'Password app WebDAV', 'password'],
];
let files = [], spaces = {};
function log(t) { $('log').textContent += t + '\n'; }
function fmt(n) {
  let v = Number(n);
  for (const u of ['B','KB','MB','GB','TB']) { if (Math.abs(v) < 1024 || u === 'TB') return u === 'B' ? `${Math.trunc(v)} B` : `${v.toFixed(1).replace('.', ',')} ${u}`; v /= 1024; }
}
function selectedDest() { return document.querySelector('input[name=dest]:checked')?.value || 'local'; }
async function renderFiles() {
  const info = await window.driveDrop.fileInfo(files);
  $('files').innerHTML = info.map((f) => `<li>${f.name} — ${fmt(f.size)}</li>`).join('') || '<li>Sem ficheiros.</li>';
}
function addFiles(paths) { for (const p of paths) if (p && !files.includes(p)) files.push(p); renderFiles(); }
function renderDests() {
  $('dests').innerHTML = DESTS.map(([id, name], i) => `
    <label class="dest"><input type="radio" name="dest" value="${id}" ${i === 0 ? 'checked' : ''}>
    <span><b>${name}</b><small id="space-${id}">${spaces[id]?.text || 'espaço por atualizar'}</small></span></label>`).join('');
  document.querySelectorAll('input[name=dest]').forEach((r) => r.addEventListener('change', () => refreshSpace(selectedDest())));
}
async function refreshSpace(dest) {
  try { spaces[dest] = await window.driveDrop.space(dest); }
  catch (e) { spaces[dest] = { text: '⚠ ' + e.message }; }
  const el = $('space-' + dest); if (el) el.textContent = spaces[dest].text;
}
async function init() {
  const st = await window.driveDrop.state();
  $('userData').textContent = st.userData;
  $('settings').innerHTML = FIELDS.map(([k, label, type]) =>
    `<label>${label}<input id="cfg-${k}" type="${type || 'text'}" value="${String(st.config[k] ?? '').replace(/"/g, '&quot;')}"></label>`).join('');
  renderDests(); renderFiles();
  if (st.session) showApp(st.session.phone);
  refreshSpace('local'); refreshSpace('telegram');
}
function showApp(phone) {
  $('login').classList.add('hidden'); $('app').classList.remove('hidden');
  $('logout').classList.remove('hidden'); $('session').textContent = 'Sessão: ' + phone;
}
$('sendCode').onclick = async () => {
  try { const r = await window.driveDrop.smsSend($('phone').value);
    $('loginMsg').textContent = r.message + (r.code ? `\nCódigo DEMO: ${r.code}` : '');
    if (r.code) $('code').value = r.code;
  } catch (e) { $('loginMsg').textContent = '⚠ ' + e.message; }
};
$('verify').onclick = async () => {
  try { const s = await window.driveDrop.smsVerify($('phone').value, $('code').value); showApp(s.phone); }
  catch (e) { $('loginMsg').textContent = '⚠ ' + e.message; }
};
$('logout').onclick = async () => { await window.driveDrop.logout(); location.reload(); };
$('choose').onclick = async () => addFiles(await window.driveDrop.chooseFiles());
for (const ev of ['dragover', 'dragenter']) $('drop').addEventListener(ev, (e) => { e.preventDefault(); $('drop').classList.add('over'); });
for (const ev of ['dragleave', 'drop']) $('drop').addEventListener(ev, (e) => { e.preventDefault(); $('drop').classList.remove('over'); });
$('drop').addEventListener('drop', (e) => addFiles([...e.dataTransfer.files].map((f) => window.driveDrop.pathForFile(f))));
$('refreshSpace').onclick = async () => { for (const [id] of DESTS) await refreshSpace(id); };
$('testDest').onclick = async () => {
  try { $('spaceMsg').textContent = await window.driveDrop.test(selectedDest()); await refreshSpace(selectedDest()); }
  catch (e) { $('spaceMsg').textContent = '⚠ ' + e.message; }
};
$('pickFolder').onclick = async () => { const f = await window.driveDrop.chooseFolder(); if (f) $('cfg-local_folder').value = f; };
$('saveCfg').onclick = async () => {
  const cfg = {}; for (const [k] of FIELDS) cfg[k] = $('cfg-' + k).value;
  await window.driveDrop.saveConfig(cfg);
  $('cfgMsg').textContent = 'Guardado neste Mac. Nunca partilhes os tokens.';
  refreshSpace('local');
};
window.driveDrop.onProgress(({ done, total, result }) => {
  $('bar').value = Math.round(100 * done / total);
  log((result.ok ? '✅ ' : '❌ ') + result.message);
});
$('send').onclick = async () => {
  if (!files.length) { log('⚠ Escolhe/arrasta ficheiros primeiro.'); return; }
  const dest = selectedDest();
  await refreshSpace(dest);
  const info = await window.driveDrop.fileInfo(files);
  const total = info.reduce((a, f) => a + f.size, 0);
  const free = spaces[dest]?.free;
  if (free !== null && free !== undefined && total > free &&
      !confirm(`Ficheiros ${fmt(total)} > espaço livre ${fmt(free)}. Enviar na mesma?`)) return;
  if (dest === 'telegram' && info.some((f) => f.size > 50 * 1024 * 1024)) { log('❌ Telegram: limite 50 MB por ficheiro.'); return; }
  $('bar').value = 0; log(`A enviar ${files.length} ficheiro(s)…`);
  await window.driveDrop.upload(dest, files);
  log('Terminado.'); refreshSpace(dest);
};
init();
