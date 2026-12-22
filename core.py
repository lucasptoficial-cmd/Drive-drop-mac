#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Drive Drop - logica (sem interface). PT-PT.
Sem segredos hardcoded. Tokens sao do utilizador, guardados localmente.
"""
import hashlib, json, os, random, shutil, time
from pathlib import Path

APP_NAME = "Drive Drop"
CONFIG_DIR = Path.home() / ".drive-drop"
CONFIG_FILE = CONFIG_DIR / "config.json"
SESSION_FILE = CONFIG_DIR / "session.json"

DEFAULT_CONFIG = {
    "sms_mode": "demo",            # demo | provider
    "sms_provider_url": "",        # ex: https://o-teu-servidor.pt/sms
    "sms_provider_key": "",
    "telegram_bot_token": "",
    "telegram_chat_id": "",
    "dropbox_access_token": "",
    "dropbox_folder": "/DriveDrop",
    "gdrive_access_token": "",
    "gdrive_folder_id": "",
    "local_folder": str(Path.home() / "DriveDrop"),
    "webdav_url": "",
    "webdav_user": "",
    "webdav_pass": "",
}

def load_config(path=None):
    p = Path(path) if path else CONFIG_FILE
    cfg = dict(DEFAULT_CONFIG)
    if p.exists():
        try:
            cfg.update(json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            pass
    return cfg

def save_config(cfg, path=None):
    p = Path(path) if path else CONFIG_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    data = {k: cfg.get(k, v) for k, v in DEFAULT_CONFIG.items()}
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    try:
        os.chmod(p, 0o600)
    except Exception:
        pass
    return p

# ---------- SMS login ----------
class SmsLogin:
    """demo: codigo gerado localmente e MOSTRADO (so teste, nao e SMS real).
       provider: POST {url}/send {phone} e POST {url}/verify {phone,code}
                 com header Authorization: Bearer <key> se existir.
                 Precisas de um servico SMS teu (Twilio/Vonage/etc, pago).
    """
    def __init__(self, cfg):
        self.cfg = cfg
        self._code = None
        self._phone = None
        self._expires = 0

    def send_code(self, phone):
        phone = (phone or "").strip()
        if len(phone) < 9:
            raise ValueError("Numero invalido. Ex: +351912345678")
        self._phone = phone
        if self.cfg.get("sms_mode") == "provider":
            url = (self.cfg.get("sms_provider_url") or "").strip().rstrip("/")
            if not url:
                raise ValueError("Modo provider sem URL. Poe o URL nas Definicoes ou usa DEMO.")
            import requests
            headers = {}
            if self.cfg.get("sms_provider_key"):
                headers["Authorization"] = "Bearer " + self.cfg["sms_provider_key"]
            r = requests.post(url + "/send", json={"phone": phone}, headers=headers, timeout=20)
            if r.status_code >= 300:
                raise RuntimeError(f"Provider SMS respondeu {r.status_code}: {r.text[:200]}")
            return {"mode": "provider", "message": "Codigo enviado por SMS pelo teu provider."}
        # DEMO
        self._code = f"{random.randint(0, 999999):06d}"
        self._expires = time.time() + 300
        return {"mode": "demo", "code": self._code,
                "message": "DEMO (sem SMS real): codigo de teste mostrado localmente."}

    def verify(self, phone, code):
        phone = (phone or "").strip(); code = (code or "").strip()
        if self.cfg.get("sms_mode") == "provider":
            url = (self.cfg.get("sms_provider_url") or "").strip().rstrip("/")
            import requests
            headers = {}
            if self.cfg.get("sms_provider_key"):
                headers["Authorization"] = "Bearer " + self.cfg["sms_provider_key"]
            r = requests.post(url + "/verify", json={"phone": phone, "code": code},
                              headers=headers, timeout=20)
            if r.status_code >= 300:
                raise RuntimeError(f"Provider SMS respondeu {r.status_code}: {r.text[:200]}")
            ok = bool(r.json().get("ok", True)) if r.text else True
            if not ok:
                raise ValueError("Codigo errado.")
        else:
            if not self._code or phone != self._phone:
                raise ValueError("Pede primeiro um codigo DEMO para este numero.")
            if time.time() > self._expires:
                raise ValueError("Codigo DEMO expirou (5 min). Pede outro.")
            if code != self._code:
                raise ValueError("Codigo errado.")
        self._code = None
        return save_session(phone)

def save_session(phone, path=None):
    p = Path(path) if path else SESSION_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    token = hashlib.sha256(f"{phone}:{time.time()}:{random.random()}".encode()).hexdigest()
    data = {"phone": phone, "token_hash": hashlib.sha256(token.encode()).hexdigest(),
            "login_at": int(time.time())}
    p.write_text(json.dumps(data, indent=2), encoding="utf-8")
    try: os.chmod(p, 0o600)
    except Exception: pass
    return data

def load_session(path=None):
    p = Path(path) if path else SESSION_FILE
    if p.exists():
        try: return json.loads(p.read_text(encoding="utf-8"))
        except Exception: return None
    return None

def logout(path=None):
    p = Path(path) if path else SESSION_FILE
    if p.exists(): p.unlink()

# ---------- Destinos ----------
def upload_local(filepath, cfg, progress=None):
    src = Path(filepath)
    if not src.is_file(): raise FileNotFoundError(f"Ficheiro nao existe: {src}")
    dest_dir = Path(cfg.get("local_folder") or (Path.home() / "DriveDrop"))
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    if dest.resolve() == src.resolve():
        return f"Ja esta na pasta local: {dest}"
    shutil.copy2(src, dest)
    if progress: progress(100)
    return f"Copiado para {dest} ({dest.stat().st_size} bytes)"

def upload_telegram(filepath, cfg, progress=None):
    token = (cfg.get("telegram_bot_token") or "").strip()
    chat = (cfg.get("telegram_chat_id") or "").strip()
    if not token or not chat:
        raise ValueError("Falta bot token ou chat_id do Telegram (Definicoes).")
    src = Path(filepath)
    if src.stat().st_size > 50 * 1024 * 1024:
        raise ValueError("Telegram Bot API: limite 50 MB por ficheiro.")
    import requests
    with src.open("rb") as f:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendDocument",
                          data={"chat_id": chat, "caption": f"Drive Drop: {src.name}"},
                          files={"document": (src.name, f)}, timeout=300)
    if r.status_code >= 300 or not r.json().get("ok"):
        raise RuntimeError(f"Telegram erro {r.status_code}: {r.text[:300]}")
    if progress: progress(100)
    return f"Enviado para Telegram chat {chat}: {src.name}"

def upload_dropbox(filepath, cfg, progress=None):
    token = (cfg.get("dropbox_access_token") or "").strip()
    if not token: raise ValueError("Falta access token do Dropbox (Definicoes).")
    src = Path(filepath)
    folder = (cfg.get("dropbox_folder") or "/DriveDrop").rstrip("/")
    if folder and not folder.startswith("/"): folder = "/" + folder
    import requests
    args = {"path": f"{folder}/{src.name}", "mode": "add", "autorename": True, "mute": False}
    with src.open("rb") as f:
        r = requests.post("https://content.dropboxapi.com/2/files/upload",
            headers={"Authorization": f"Bearer {token}",
                     "Dropbox-API-Arg": json.dumps(args),
                     "Content-Type": "application/octet-stream"},
            data=f, timeout=600)
    if r.status_code >= 300:
        raise RuntimeError(f"Dropbox erro {r.status_code}: {r.text[:300]}")
    if progress: progress(100)
    return f"Enviado para Dropbox {folder}/{src.name}"

def upload_gdrive(filepath, cfg, progress=None):
    token = (cfg.get("gdrive_access_token") or "").strip()
    if not token: raise ValueError("Falta access token do Google Drive (Definicoes).")
    src = Path(filepath)
    import requests
    meta = {"name": src.name}
    if cfg.get("gdrive_folder_id"):
        meta["parents"] = [cfg["gdrive_folder_id"].strip()]
    with src.open("rb") as f:
        r = requests.post(
            "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart",
            headers={"Authorization": f"Bearer {token}"},
            files={"metadata": (None, json.dumps(meta), "application/json"),
                   "file": (src.name, f)}, timeout=600)
    if r.status_code >= 300:
        raise RuntimeError(f"Google Drive erro {r.status_code}: {r.text[:300]}")
    if progress: progress(100)
    return f"Enviado para Google Drive: {src.name} (id {r.json().get('id','?')})"

def upload_webdav(filepath, cfg, progress=None):
    url = (cfg.get("webdav_url") or "").strip().rstrip("/")
    if not url: raise ValueError("Falta URL WebDAV (Definicoes). Ex: https://servidor/remote.php/dav/files/user/DriveDrop")
    src = Path(filepath)
    import requests
    from urllib.parse import quote
    auth = (cfg.get("webdav_user") or "", cfg.get("webdav_pass") or "") if cfg.get("webdav_user") else None
    with src.open("rb") as f:
        r = requests.put(f"{url}/{quote(src.name)}", data=f, auth=auth, timeout=600)
    if r.status_code >= 300:
        raise RuntimeError(f"WebDAV erro {r.status_code}: {r.text[:300]}")
    if progress: progress(100)
    return f"Enviado por WebDAV: {src.name}"

DESTINATIONS = {
    "Pasta local": upload_local,
    "Telegram": upload_telegram,
    "Dropbox": upload_dropbox,
    "Google Drive": upload_gdrive,
    "WebDAV (Nextcloud etc)": upload_webdav,
}

def test_destination(name, cfg):
    if name == "Pasta local":
        d = Path(cfg.get("local_folder") or (Path.home() / "DriveDrop"))
        d.mkdir(parents=True, exist_ok=True)
        return f"OK, pasta local: {d} · " + space_text(get_space(name, cfg))
    if name == "Telegram":
        token = (cfg.get("telegram_bot_token") or "").strip()
        if not token: raise ValueError("Falta bot token.")
        import requests
        r = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=20)
        if not r.json().get("ok"): raise RuntimeError(r.text[:200])
        return "OK, bot @" + r.json()["result"].get("username", "?") + " · " + space_text(get_space(name, cfg))
    if name == "Dropbox":
        token = (cfg.get("dropbox_access_token") or "").strip()
        if not token: raise ValueError("Falta access token.")
        import requests
        r = requests.post("https://api.dropboxapi.com/2/users/get_current_account",
                          headers={"Authorization": f"Bearer {token}"}, timeout=20)
        if r.status_code >= 300: raise RuntimeError(f"{r.status_code}: {r.text[:200]}")
        return "OK, Dropbox: " + r.json().get("email", "?") + " · " + space_text(get_space(name, cfg))
    if name == "Google Drive":
        token = (cfg.get("gdrive_access_token") or "").strip()
        if not token: raise ValueError("Falta access token.")
        import requests
        r = requests.get("https://www.googleapis.com/drive/v3/about?fields=storageQuota,user",
                         headers={"Authorization": f"Bearer {token}"}, timeout=20)
        if r.status_code >= 300: raise RuntimeError(f"{r.status_code}: {r.text[:200]}")
        return "OK, Drive: " + r.json().get("user", {}).get("emailAddress", "?") + " · " + space_text(parse_gdrive_quota(r.json()))
    if name.startswith("WebDAV"):
        url = (cfg.get("webdav_url") or "").strip()
        if not url: raise ValueError("Falta URL WebDAV.")
        import requests
        auth = (cfg.get("webdav_user") or "", cfg.get("webdav_pass") or "") if cfg.get("webdav_user") else None
        r = requests.request("PROPFIND", url, auth=auth, headers={"Depth": "0"}, timeout=20)
        if r.status_code >= 300: raise RuntimeError(f"{r.status_code}: {r.text[:200]}")
        return f"OK, WebDAV respondeu {r.status_code} · " + space_text(get_space(name, cfg))
    raise ValueError(name)

# ---------- Espaço total / usado / livre ----------
def format_bytes(n):
    """Formata bytes PT-PT: B, KB, MB, GB, TB. None -> '?'"""
    if n is None:
        return "?"
    try:
        n = float(n)
    except Exception:
        return "?"
    for unit in ("B", "KB", "MB", "GB", "TB", "PB"):
        if abs(n) < 1024 or unit == "PB":
            if unit == "B":
                return f"{int(n)} B"
            return f"{n:.1f} {unit}".replace(".", ",")
        n /= 1024

def _space(total=None, used=None, free=None, note=""):
    if total is not None and used is not None and free is None:
        free = max(total - used, 0)
    if total is not None and free is not None and used is None:
        used = max(total - free, 0)
    return {"total": total, "used": used, "free": free, "note": note}

def space_text(info):
    if not info or (info.get("total") is None and info.get("used") is None and info.get("free") is None):
        return info.get("note") or "espaço não disponível" if info else "espaço não disponível"
    parts = []
    if info.get("total") is not None: parts.append(f"Total {format_bytes(info['total'])}")
    if info.get("used") is not None: parts.append(f"Usado {format_bytes(info['used'])}")
    if info.get("free") is not None: parts.append(f"Livre {format_bytes(info['free'])}")
    if info.get("total"):
        pct = 100 * (info.get("used") or 0) / info["total"]
        parts.append(f"({pct:.0f}% usado)")
    txt = " · ".join(parts)
    return txt + (f" — {info['note']}" if info.get("note") else "")

def parse_gdrive_quota(data):
    q = (data or {}).get("storageQuota") or {}
    def _int(v):
        try: return int(v)
        except Exception: return None
    total, used = _int(q.get("limit")), _int(q.get("usage"))
    if total is None:
        return _space(used=used, note="sem limite indicado (conta pode ser ilimitada/workspace)")
    return _space(total=total, used=used)

def parse_dropbox_usage(data):
    data = data or {}
    used = data.get("used")
    alloc = data.get("allocation") or {}
    total = alloc.get("allocated")
    if total is None and isinstance(alloc.get("team"), dict):
        total = alloc["team"].get("allocated")
    return _space(total=total, used=used)

def parse_webdav_quota(xml_text):
    """quota-available-bytes / quota-used-bytes (RFC 4331). Muitos servidores nao dao."""
    import re
    def _find(tag):
        m = re.search(rf"<[^>]*{tag}[^>]*>\s*(\d+)\s*<", xml_text or "")
        return int(m.group(1)) if m else None
    free, used = _find("quota-available-bytes"), _find("quota-used-bytes")
    if free is None and used is None:
        return _space(note="espaço não disponível neste servidor WebDAV")
    total = (free + used) if (free is not None and used is not None) else None
    return _space(total=total, used=used, free=free)

def get_space(name, cfg):
    """Devolve dict total/used/free/note. Erro claro se falta token."""
    if name == "Pasta local":
        d = Path(cfg.get("local_folder") or (Path.home() / "DriveDrop"))
        p = d
        while not p.exists() and p.parent != p:
            p = p.parent
        u = shutil.disk_usage(p)
        return _space(total=u.total, used=u.used, free=u.free, note=str(d))
    if name == "Telegram":
        return _space(note="sem espaço total (bot/chat) · limite 50 MB por ficheiro")
    if name == "Dropbox":
        token = (cfg.get("dropbox_access_token") or "").strip()
        if not token: raise ValueError("Falta access token do Dropbox para ver o espaço.")
        import requests
        r = requests.post("https://api.dropboxapi.com/2/users/get_space_usage",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            data="null", timeout=20)
        if r.status_code >= 300: raise RuntimeError(f"Dropbox espaço erro {r.status_code}: {r.text[:200]}")
        return parse_dropbox_usage(r.json())
    if name == "Google Drive":
        token = (cfg.get("gdrive_access_token") or "").strip()
        if not token: raise ValueError("Falta access token do Google Drive para ver o espaço.")
        import requests
        r = requests.get("https://www.googleapis.com/drive/v3/about?fields=storageQuota,user",
                         headers={"Authorization": f"Bearer {token}"}, timeout=20)
        if r.status_code >= 300: raise RuntimeError(f"Google Drive espaço erro {r.status_code}: {r.text[:200]}")
        return parse_gdrive_quota(r.json())
    if name.startswith("WebDAV"):
        url = (cfg.get("webdav_url") or "").strip()
        if not url: raise ValueError("Falta URL WebDAV para ver o espaço.")
        import requests
        auth = (cfg.get("webdav_user") or "", cfg.get("webdav_pass") or "") if cfg.get("webdav_user") else None
        body = ('<?xml version="1.0"?><propfind xmlns="DAV:"><prop>'
                '<quota-available-bytes/><quota-used-bytes/></prop></propfind>')
        r = requests.request("PROPFIND", url, auth=auth, data=body.encode(),
            headers={"Depth": "0", "Content-Type": "application/xml"}, timeout=20)
        if r.status_code >= 300: raise RuntimeError(f"WebDAV espaço erro {r.status_code}: {r.text[:200]}")
        return parse_webdav_quota(r.text)
    raise ValueError(name)

def check_fits(info, total_bytes):
    """(ok, mensagem). ok=None se espaco desconhecido."""
    free = (info or {}).get("free")
    if free is None:
        return None, "Espaço livre desconhecido neste destino."
    if total_bytes > free:
        return False, (f"AVISO: ficheiros {format_bytes(total_bytes)} > livre "
                       f"{format_bytes(free)}. Pode falhar por falta de espaço.")
    return True, f"Cabe: {format_bytes(total_bytes)} de {format_bytes(free)} livres."
