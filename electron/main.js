'use strict';
/* Drive Drop — Electron main. PT-PT.
   Sem segredos hardcoded: tokens sao do utilizador, guardados em userData.
   AVISO: config.json em userData guarda tokens em texto simples (permissoes 600).
   Nao partilhes esse ficheiro. Para distribuir a serio, usa keychain/OAuth. */
const { app, BrowserWindow, ipcMain, dialog } = require('electron');
const fs = require('fs');
const path = require('path');
const os = require('os');
const crypto = require('crypto');

const DEFAULT_CONFIG = {
  sms_mode: 'demo', sms_provider_url: '', sms_provider_key: '',
  telegram_bot_token: '', telegram_chat_id: '',
  dropbox_access_token: '', dropbox_folder: '/DriveDrop',
  gdrive_access_token: '', gdrive_folder_id: '',
  local_folder: path.join(os.homedir(), 'DriveDrop'),
  webdav_url: '', webdav_user: '', webdav_pass: '',
};
let win = null;
let demo = { phone: null, code: null, expires: 0 };

function configPath() { return path.join(app.getPath('userData'), 'config.json'); }
function sessionPath() { return path.join(app.getPath('userData'), 'session.json'); }
function loadJson(p, fallback) {
  try { return JSON.parse(fs.readFileSync(p, 'utf8')); } catch { return fallback; }
}
function saveJson(p, data) {
  fs.mkdirSync(path.dirname(p), { recursive: true });
  fs.writeFileSync(p, JSON.stringify(data, null, 2), { mode: 0o600 });
  try { fs.chmodSync(p, 0o600); } catch {}
}
function loadConfig() { return { ...DEFAULT_CONFIG, ...loadJson(configPath(), {}) }; }
function saveConfig(cfg) {
  const clean = {};
  for (const k of Object.keys(DEFAULT_CONFIG)) clean[k] = String(cfg?.[k] ?? DEFAULT_CONFIG[k]);
  saveJson(configPath(), clean);
  return clean;
}
function formatBytes(n) {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return '?';
  let v = Number(n);
  for (const u of ['B', 'KB', 'MB', 'GB', 'TB', 'PB']) {
    if (Math.abs(v) < 1024 || u === 'PB') return u === 'B' ? `${Math.trunc(v)} B` : `${v.toFixed(1).replace('.', ',')} ${u}`;
    v /= 1024;
  }
}
function space(total = null, used = null, free = null, note = '') {
  if (total !== null && used !== null && free === null) free = Math.max(total - used, 0);
  if (total !== null && free !== null && used === null) used = Math.max(total - free, 0);
  const info = { total, used, free, note };
  info.text = spaceText(info);
  return info;
}
function spaceText(i) {
  if (!i || (i.total === null && i.used === null && i.free === null)) return i?.note || 'espaço não disponível';
  const p = [];
  if (i.total !== null) p.push(`Total ${formatBytes(i.total)}`);
  if (i.used !== null) p.push(`Usado ${formatBytes(i.used)}`);
  if (i.free !== null) p.push(`Livre ${formatBytes(i.free)}`);
  if (i.total) p.push(`(${Math.round(100 * (i.used || 0) / i.total)}% usado)`);
  return p.join(' · ') + (i.note ? ` — ${i.note}` : '');
}
async function fetchOk(url, opts = {}) {
  const r = await fetch(url, opts);
  const text = await r.text();
  let json = null; try { json = JSON.parse(text); } catch {}
  if (r.status >= 300) throw new Error(`HTTP ${r.status}: ${text.slice(0, 300)}`);
  return { r, text, json };
}
function webdavAuth(cfg) {
  return cfg.webdav_user ? { Authorization: 'Basic ' + Buffer.from(`${cfg.webdav_user}:${cfg.webdav_pass}`).toString('base64') } : {};
}

// ---------- SMS ----------
async function smsSend(phone) {
  phone = String(phone || '').trim();
  if (phone.length < 9) throw new Error('Número inválido. Ex: +351912345678');
  const cfg = loadConfig();
  if (cfg.sms_mode === 'provider') {
    const url = cfg.sms_provider_url.trim().replace(/\/$/, '');
    if (!url) throw new Error('Modo provider sem URL. Põe o URL nas Definições ou usa DEMO.');
    await fetchOk(url + '/send', { method: 'POST', headers: { 'Content-Type': 'application/json', ...(cfg.sms_provider_key ? { Authorization: 'Bearer ' + cfg.sms_provider_key } : {}) }, body: JSON.stringify({ phone }) });
    return { mode: 'provider', message: 'Código enviado por SMS pelo teu provider.' };
  }
  demo = { phone, code: String(crypto.randomInt(0, 1000000)).padStart(6, '0'), expires: Date.now() + 300000 };
  return { mode: 'demo', code: demo.code, message: 'DEMO (sem SMS real): código de teste mostrado localmente.' };
}
async function smsVerify(phone, code) {
  phone = String(phone || '').trim(); code = String(code || '').trim();
  const cfg = loadConfig();
  if (cfg.sms_mode === 'provider') {
    const url = cfg.sms_provider_url.trim().replace(/\/$/, '');
    if (!url) throw new Error('Modo provider sem URL.');
    const { json } = await fetchOk(url + '/verify', { method: 'POST', headers: { 'Content-Type': 'application/json', ...(cfg.sms_provider_key ? { Authorization: 'Bearer ' + cfg.sms_provider_key } : {}) }, body: JSON.stringify({ phone, code }) });
    if (json && json.ok === false) throw new Error('Código errado.');
  } else {
    if (!demo.code || phone !== demo.phone) throw new Error('Pede primeiro um código DEMO para este número.');
    if (Date.now() > demo.expires) throw new Error('Código DEMO expirou (5 min). Pede outro.');
    if (code !== demo.code) throw new Error('Código errado.');
  }
  demo.code = null;
  const session = { phone, login_at: Math.floor(Date.now() / 1000) };
  saveJson(sessionPath(), session);
  return session;
}

// ---------- Espaço ----------
async function getSpace(dest) {
  const cfg = loadConfig();
  if (dest === 'local') {
    let p = cfg.local_folder || DEFAULT_CONFIG.local_folder;
    while (!fs.existsSync(p) && path.dirname(p) !== p) p = path.dirname(p);
    const s = fs.statfsSync(p);
    const total = s.blocks * s.bsize, free = s.bfree * s.bsize;
    return space(total, total - free, free, cfg.local_folder);
  }
  if (dest === 'telegram') return space(null, null, null, 'sem espaço total (bot/chat) · limite 50 MB por ficheiro');
  if (dest === 'dropbox') {
    if (!cfg.dropbox_access_token) throw new Error('Falta access token do Dropbox para ver o espaço.');
    const { json } = await fetchOk('https://api.dropboxapi.com/2/users/get_space_usage', { method: 'POST', headers: { Authorization: `Bearer ${cfg.dropbox_access_token}`, 'Content-Type': 'application/json' }, body: 'null' });
    const total = json.allocation?.allocated ?? json.allocation?.team?.allocated ?? null;
    return space(total, json.used ?? null);
  }
  if (dest === 'gdrive') {
    if (!cfg.gdrive_access_token) throw new Error('Falta access token do Google Drive para ver o espaço.');
    const { json } = await fetchOk('https://www.googleapis.com/drive/v3/about?fields=storageQuota,user', { headers: { Authorization: `Bearer ${cfg.gdrive_access_token}` } });
    const q = json.storageQuota || {};
    const total = q.limit !== undefined ? Number(q.limit) : null;
    const used = q.usage !== undefined ? Number(q.usage) : null;
    return total === null ? space(null, used, null, 'sem limite indicado (conta pode ser ilimitada/workspace)') : space(total, used);
  }
  if (dest === 'webdav') {
    if (!cfg.webdav_url) throw new Error('Falta URL WebDAV para ver o espaço.');
    const body = '<?xml version="1.0"?><propfind xmlns="DAV:"><prop><quota-available-bytes/><quota-used-bytes/></prop></propfind>';
    const { text } = await fetchOk(cfg.webdav_url, { method: 'PROPFIND', headers: { ...webdavAuth(cfg), Depth: '0', 'Content-Type': 'application/xml' }, body });
    const find = (t) => { const m = text.match(new RegExp(`<[^>]*${t}[^>]*>\\s*(\\d+)\\s*<`)); return m ? Number(m[1]) : null; };
    const free = find('quota-available-bytes'), used = find('quota-used-bytes');
    if (free === null && used === null) return space(null, null, null, 'espaço não disponível neste servidor WebDAV');
    return space(free !== null && used !== null ? free + used : null, used, free);
  }
  throw new Error('Destino desconhecido: ' + dest);
}
async function testDest(dest) {
  const cfg = loadConfig();
  if (dest === 'local') { fs.mkdirSync(cfg.local_folder, { recursive: true }); return `OK, pasta local: ${cfg.local_folder} · ${(await getSpace(dest)).text}`; }
  if (dest === 'telegram') {
    if (!cfg.telegram_bot_token) throw new Error('Falta bot token.');
    const { json } = await fetchOk(`https://api.telegram.org/bot${cfg.telegram_bot_token}/getMe`);
    if (!json.ok) throw new Error(JSON.stringify(json).slice(0, 200));
    return `OK, bot @${json.result.username || '?'} · ${(await getSpace(dest)).text}`;
  }
  if (dest === 'dropbox') {
    if (!cfg.dropbox_access_token) throw new Error('Falta access token.');
    const { json } = await fetchOk('https://api.dropboxapi.com/2/users/get_current_account', { method: 'POST', headers: { Authorization: `Bearer ${cfg.dropbox_access_token}` } });
    return `OK, Dropbox: ${json.email || '?'} · ${(await getSpace(dest)).text}`;
  }
  if (dest === 'gdrive') {
    if (!cfg.gdrive_access_token) throw new Error('Falta access token.');
    const { json } = await fetchOk('https://www.googleapis.com/drive/v3/about?fields=storageQuota,user', { headers: { Authorization: `Bearer ${cfg.gdrive_access_token}` } });
    return `OK, Drive: ${json.user?.emailAddress || '?'} · ${(await getSpace(dest)).text}`;
  }
  if (dest === 'webdav') {
    if (!cfg.webdav_url) throw new Error('Falta URL WebDAV.');
    const { r } = await fetchOk(cfg.webdav_url, { method: 'PROPFIND', headers: { ...webdavAuth(cfg), Depth: '0' } });
    return `OK, WebDAV respondeu ${r.status} · ${(await getSpace(dest)).text}`;
  }
  throw new Error('Destino desconhecido: ' + dest);
}

// ---------- Uploads (código real, tokens do utilizador) ----------
async function uploadOne(dest, file) {
  const cfg = loadConfig();
  if (!fs.existsSync(file) || !fs.statSync(file).isFile()) throw new Error('Ficheiro não existe: ' + file);
  const name = path.basename(file), size = fs.statSync(file).size;
  if (dest === 'local') {
    fs.mkdirSync(cfg.local_folder, { recursive: true });
    const out = path.join(cfg.local_folder, name);
    if (path.resolve(out) !== path.resolve(file)) fs.copyFileSync(file, out);
    return `Copiado para ${out} (${size} bytes)`;
  }
  if (dest === 'telegram') {
    if (!cfg.telegram_bot_token || !cfg.telegram_chat_id) throw new Error('Falta bot token ou chat_id do Telegram (Definições).');
    if (size > 50 * 1024 * 1024) throw new Error('Telegram Bot API: limite 50 MB por ficheiro.');
    const form = new FormData();
    form.append('chat_id', cfg.telegram_chat_id);
    form.append('caption', 'Drive Drop: ' + name);
    form.append('document', new Blob([fs.readFileSync(file)]), name);
    const { json } = await fetchOk(`https://api.telegram.org/bot${cfg.telegram_bot_token}/sendDocument`, { method: 'POST', body: form });
    if (!json.ok) throw new Error('Telegram: ' + JSON.stringify(json).slice(0, 300));
    return `Enviado para Telegram chat ${cfg.telegram_chat_id}: ${name}`;
  }
  if (dest === 'dropbox') {
    if (!cfg.dropbox_access_token) throw new Error('Falta access token do Dropbox (Definições).');
    let folder = (cfg.dropbox_folder || '/DriveDrop').replace(/\/$/, '');
    if (folder && !folder.startsWith('/')) folder = '/' + folder;
    await fetchOk('https://content.dropboxapi.com/2/files/upload', {
      method: 'POST',
      headers: { Authorization: `Bearer ${cfg.dropbox_access_token}`, 'Dropbox-API-Arg': JSON.stringify({ path: `${folder}/${name}`, mode: 'add', autorename: true, mute: false }), 'Content-Type': 'application/octet-stream' },
      body: fs.createReadStream(file), duplex: 'half',
    });
    return `Enviado para Dropbox ${folder}/${name}`;
  }
  if (dest === 'gdrive') {
    if (!cfg.gdrive_access_token) throw new Error('Falta access token do Google Drive (Definições).');
    const meta = { name, ...(cfg.gdrive_folder_id ? { parents: [cfg.gdrive_folder_id.trim()] } : {}) };
    const boundary = 'drivedrop' + crypto.randomBytes(8).toString('hex');
    const body = Buffer.concat([
      Buffer.from(`--${boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n${JSON.stringify(meta)}\r\n--${boundary}\r\nContent-Type: application/octet-stream\r\n\r\n`),
      fs.readFileSync(file),
      Buffer.from(`\r\n--${boundary}--`),
    ]);
    const { json } = await fetchOk('https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart', { method: 'POST', headers: { Authorization: `Bearer ${cfg.gdrive_access_token}`, 'Content-Type': `multipart/related; boundary=${boundary}` }, body });
    return `Enviado para Google Drive: ${name} (id ${json.id || '?'})`;
  }
  if (dest === 'webdav') {
    if (!cfg.webdav_url) throw new Error('Falta URL WebDAV (Definições).');
    await fetchOk(cfg.webdav_url.replace(/\/$/, '') + '/' + encodeURIComponent(name), { method: 'PUT', headers: webdavAuth(cfg), body: fs.createReadStream(file), duplex: 'half' });
    return `Enviado por WebDAV: ${name}`;
  }
  throw new Error('Destino desconhecido: ' + dest);
}

function createWindow() {
  win = new BrowserWindow({
    width: 980, height: 760, title: 'Drive Drop',
    webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  win.loadFile(path.join(__dirname, 'renderer', 'index.html'));
}
app.whenReady().then(() => {
  ipcMain.handle('state', () => ({ config: loadConfig(), session: loadJson(sessionPath(), null), userData: app.getPath('userData') }));
  ipcMain.handle('save-config', (_e, cfg) => saveConfig(cfg));
  ipcMain.handle('sms-send', (_e, phone) => smsSend(phone));
  ipcMain.handle('sms-verify', (_e, phone, code) => smsVerify(phone, code));
  ipcMain.handle('logout', () => { try { fs.unlinkSync(sessionPath()); } catch {} return true; });
  ipcMain.handle('choose-files', async () => {
    const r = await dialog.showOpenDialog(win, { properties: ['openFile', 'multiSelections'] });
    return r.canceled ? [] : r.filePaths;
  });
  ipcMain.handle('choose-folder', async () => {
    const r = await dialog.showOpenDialog(win, { properties: ['openDirectory', 'createDirectory'] });
    return r.canceled ? '' : r.filePaths[0];
  });
  ipcMain.handle('file-info', (_e, files) => files.map((f) => { try { return { path: f, name: path.basename(f), size: fs.statSync(f).size }; } catch { return { path: f, name: path.basename(f), size: 0 }; } }));
  ipcMain.handle('space', (_e, dest) => getSpace(dest));
  ipcMain.handle('test', (_e, dest) => testDest(dest));
  ipcMain.handle('upload', async (e, dest, files) => {
    const results = [];
    for (let i = 0; i < files.length; i++) {
      try {
        const msg = await uploadOne(dest, files[i]);
        results.push({ ok: true, file: files[i], message: msg });
      } catch (err) {
        results.push({ ok: false, file: files[i], message: String(err.message || err) });
      }
      e.sender.send('upload-progress', { done: i + 1, total: files.length, result: results[i] });
    }
    return results;
  });
  createWindow();
  app.on('activate', () => { if (BrowserWindow.getAllWindows().length === 0) createWindow(); });
});
app.on('window-all-closed', () => { if (process.platform !== 'darwin') app.quit(); });
