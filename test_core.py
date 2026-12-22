#!/usr/bin/env python3
import tempfile, os
from pathlib import Path
import core

with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    # config save/load
    cfgp = td / "config.json"
    cfg = dict(core.DEFAULT_CONFIG); cfg["local_folder"] = str(td / "out")
    core.save_config(cfg, cfgp)
    assert core.load_config(cfgp)["local_folder"] == str(td / "out")
    assert oct(os.stat(cfgp).st_mode)[-3:] == "600"
    # demo SMS
    sms = core.SmsLogin(cfg)
    r = sms.send_code("+351912345678")
    assert r["mode"] == "demo" and len(r["code"]) == 6
    try:
        sms.verify("+351912345678", "000000" if r["code"] != "000000" else "111111")
        raise AssertionError("codigo errado devia falhar")
    except ValueError:
        pass
    # verify needs fresh session path monkeypatch
    orig = core.SESSION_FILE; core.SESSION_FILE = td / "session.json"
    try:
        s = sms.verify("+351912345678", r["code"])
        assert s["phone"] == "+351912345678" and core.load_session()
    finally:
        core.SESSION_FILE = orig
    # local copy
    src = td / "ola.txt"; src.write_text("ola drive drop", encoding="utf-8")
    msg = core.upload_local(src, cfg)
    assert (td / "out" / "ola.txt").read_text(encoding="utf-8") == "ola drive drop"
    assert "Copiado" in msg
    # destinations without tokens fail clearly, not fake success
    for fn in (core.upload_telegram, core.upload_dropbox, core.upload_gdrive, core.upload_webdav):
        try:
            fn(src, dict(core.DEFAULT_CONFIG)); raise AssertionError(fn.__name__)
        except ValueError:
            pass
    # espaco: formatacao, local, mocks Drive/Dropbox/WebDAV, Telegram, check_fits
    assert core.format_bytes(0) == "0 B" and core.format_bytes(1536) == "1,5 KB"
    assert core.format_bytes(15 * 1024**3) == "15,0 GB" and core.format_bytes(None) == "?"
    loc = core.get_space("Pasta local", cfg)
    assert loc["total"] > 0 and loc["free"] >= 0 and loc["used"] >= 0
    assert "Total" in core.space_text(loc) and "Livre" in core.space_text(loc)
    g = core.parse_gdrive_quota({"storageQuota": {"limit": str(15*1024**3), "usage": str(5*1024**3)}})
    assert g["free"] == 10 * 1024**3
    assert core.parse_gdrive_quota({"storageQuota": {"usage": "123"}})["total"] is None
    d = core.parse_dropbox_usage({"used": 2*1024**3, "allocation": {".tag": "individual", "allocated": 2*1024**3}})
    assert d["free"] == 0
    w = core.parse_webdav_quota("<d:quota-available-bytes>1000</d:quota-available-bytes><d:quota-used-bytes>500</d:quota-used-bytes>")
    assert (w["total"], w["used"], w["free"]) == (1500, 500, 1000)
    assert "não disponível" in core.space_text(core.parse_webdav_quota("<x/>"))
    t = core.get_space("Telegram", cfg)
    assert t["total"] is None and "50 MB" in core.space_text(t)
    assert core.check_fits(g, 11*1024**3)[0] is False
    assert core.check_fits(g, 1024)[0] is True
    assert core.check_fits(t, 1024)[0] is None
    for name in ("Dropbox", "Google Drive", "WebDAV (Nextcloud etc)"):
        try:
            core.get_space(name, dict(core.DEFAULT_CONFIG)); raise AssertionError(name)
        except ValueError:
            pass
print("TESTES OK: config, SMS demo, sessao, copia local, erros sem token, espaco total/usado/livre")
