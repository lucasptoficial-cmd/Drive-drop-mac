#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Drive Drop - macOS Ventura (Intel), Python + Tkinter. PT-PT.
Arrasta ficheiro -> escolhe destino -> enviar. Login por SMS (demo/provider).
"""
import threading
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext

from core import (load_config, save_config, SmsLogin, load_session, logout,
                  DESTINATIONS, test_destination, get_space, space_text,
                  format_bytes, check_fits)

try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    HAS_DND = True
except Exception:
    HAS_DND = False

HELP = """COMO LIGAR CADA DESTINO (tokens sao teus, nunca partilhes)

TELEGRAM (gratis)
1. No Telegram fala com @BotFather -> /newbot -> copia o token.
2. Fala com o teu bot (manda /start). Depois abre:
   https://api.telegram.org/bot<TOKEN>/getUpdates
   e copia o chat id (numero).
3. Cola token + chat_id nas Definicoes. Limite 50 MB/ficheiro. Sem espaco total.

DROPBOX (conta gratis chega)
1. dropbox.com/developers -> Create app -> Scoped access -> Full Dropbox ou App folder.
2. Permissions: files.content.write + account_info.read (para espaco). Submit.
3. Settings -> Generate access token (ou OAuth). Cola nas Definicoes.
Nota: token gerado assim pode expirar; se der 401, gera outro.

GOOGLE DRIVE
Precisas de access token OAuth com scope drive.file.
Forma rapida de teste: developers.google.com/oauthplayground
-> Drive API v3 -> https://www.googleapis.com/auth/drive.file
-> autoriza a tua conta -> Exchange -> copia access token (expira ~1h).
Para uso serio: cria projeto Google Cloud + OAuth proprio.

WEBDAV (Nextcloud/ownCloud etc)
URL da pasta + utilizador + password/app-password.

SMS REAL (pago, nao ha gratis fiavel)
DEMO nao envia SMS nenhum: mostra codigo local so para testar.
Para SMS real precisas provider (Twilio, Vonage...) + servidor teu
com endpoints POST /send {phone} e POST /verify {phone,code} -> {ok:true}.
Poe URL+key nas Definicoes e muda modo para provider.
Nunca ponhas a key do Twilio direto na app para distribuir.
"""

class App:
    def __init__(self, root):
        self.root = root
        self.cfg = load_config()
        self.sms = SmsLogin(self.cfg)
        self.files = []
        root.title("Drive Drop — arrasta, escolhe, envia")
        root.geometry("780x720")
        self.space_cache = {}
        self.build_login()
        self.build_main()
        if load_session():
            self.show_main()
        else:
            self.show_login()

    # ---------- login ----------
    def build_login(self):
        f = self.login_frame = ttk.Frame(self.root, padding=24)
        ttk.Label(f, text="Drive Drop", font=("Helvetica", 26, "bold")).pack(pady=8)
        ttk.Label(f, text="Login por SMS", font=("Helvetica", 15)).pack()
        self.sms_mode_label = ttk.Label(f, text="", foreground="#b00")
        self.sms_mode_label.pack(pady=6)
        ttk.Label(f, text="Telemovel (ex: +351912345678)").pack(anchor="w")
        self.phone = ttk.Entry(f, width=32); self.phone.pack(fill="x", pady=4)
        ttk.Button(f, text="Enviar codigo", command=self.send_code).pack(fill="x", pady=4)
        ttk.Label(f, text="Codigo recebido").pack(anchor="w")
        self.code = ttk.Entry(f, width=32); self.code.pack(fill="x", pady=4)
        ttk.Button(f, text="Entrar", command=self.verify).pack(fill="x", pady=4)
        ttk.Button(f, text="Definicoes SMS / tokens", command=self.settings).pack(fill="x", pady=10)
        self.login_msg = ttk.Label(f, text="", wraplength=640)
        self.login_msg.pack(pady=8)
        self.refresh_sms_label()

    def refresh_sms_label(self):
        if self.cfg.get("sms_mode") == "provider":
            self.sms_mode_label.config(text="Modo PROVIDER: SMS real pelo teu servidor/provider (pago).")
        else:
            self.sms_mode_label.config(text="Modo DEMO: NAO envia SMS real. O codigo aparece aqui so para testar.")

    def send_code(self):
        try:
            self.sms = SmsLogin(self.cfg)
            r = self.sms.send_code(self.phone.get())
            if r["mode"] == "demo":
                self.login_msg.config(text=f"{r['message']}\nCodigo DEMO: {r['code']} (valido 5 min)")
                self.code.delete(0, "end"); self.code.insert(0, r["code"])
            else:
                self.login_msg.config(text=r["message"])
        except Exception as e:
            messagebox.showerror("SMS", str(e))

    def verify(self):
        try:
            s = self.sms.verify(self.phone.get(), self.code.get())
            self.login_msg.config(text=f"Login OK: {s['phone']}")
            self.show_main()
        except Exception as e:
            messagebox.showerror("Login", str(e))

    # ---------- main ----------
    def build_main(self):
        f = self.main_frame = ttk.Frame(self.root, padding=16)
        top = ttk.Frame(f); top.pack(fill="x")
        ttk.Label(top, text="1) Arrasta ficheiros para aqui", font=("Helvetica", 14, "bold")).pack(side="left")
        ttk.Button(top, text="Sair", command=self.do_logout).pack(side="right")
        ttk.Button(top, text="Definicoes / Ligar drives", command=self.settings).pack(side="right", padx=6)

        self.drop = tk.Label(f, text=("ARRASTA FICHEIROS PARA AQUI" if HAS_DND else
            "Arrastar precisa de tkinterdnd2 (pip install tkinterdnd2).\nSem ele: usa o botao Escolher ficheiros."),
            relief="ridge", height=5, bg="#eef4ff")
        self.drop.pack(fill="x", pady=8)
        if HAS_DND:
            self.drop.drop_target_register(DND_FILES)
            self.drop.dnd_bind("<<Drop>>", self.on_drop)

        row = ttk.Frame(f); row.pack(fill="x")
        ttk.Button(row, text="Escolher ficheiros...", command=self.pick).pack(side="left")
        ttk.Button(row, text="Limpar lista", command=self.clear).pack(side="left", padx=6)
        self.file_list = tk.Listbox(f, height=6); self.file_list.pack(fill="x", pady=6)

        ttk.Label(f, text="2) Escolhe para onde vai", font=("Helvetica", 14, "bold")).pack(anchor="w")
        self.dest = ttk.Combobox(f, values=list(DESTINATIONS.keys()), state="readonly")
        self.dest.set("Pasta local"); self.dest.pack(fill="x", pady=4)
        self.dest.bind("<<ComboboxSelected>>", lambda e: self.refresh_space(self.dest.get()))
        self.space_labels = {}
        for name in DESTINATIONS:
            rowd = ttk.Frame(f); rowd.pack(fill="x")
            ttk.Label(rowd, text=name + ":", width=24).pack(side="left")
            lab = ttk.Label(rowd, text="espaco: carrega Atualizar espaco", wraplength=520)
            lab.pack(side="left", fill="x", expand=True)
            self.space_labels[name] = lab
        row2 = ttk.Frame(f); row2.pack(fill="x", pady=4)
        ttk.Button(row2, text="Atualizar espaco (todos)", command=self.refresh_all_space).pack(side="left")
        ttk.Button(row2, text="Testar ligacao", command=self.test_dest).pack(side="left", padx=6)
        ttk.Button(row2, text="3) ENVIAR", command=self.send).pack(side="left", padx=8)
        self.progress = ttk.Progressbar(f, maximum=100); self.progress.pack(fill="x", pady=6)
        self.log = scrolledtext.ScrolledText(f, height=10); self.log.pack(fill="both", expand=True)
        self.say("Pronto. Login SMS mantido. Pasta local funciona ja; outros precisam tokens. Espaco total/usado/livre aparece por destino.")

    def say(self, msg):
        self.log.insert("end", msg + "\n"); self.log.see("end"); self.root.update_idletasks()

    def show_login(self):
        self.main_frame.pack_forget(); self.login_frame.pack(fill="both", expand=True)
    def show_main(self):
        self.login_frame.pack_forget(); self.main_frame.pack(fill="both", expand=True)
        self.refresh_space("Pasta local"); self.refresh_space("Telegram")
    def do_logout(self):
        logout(); self.show_login()

    def add_files(self, paths):
        for p in paths:
            p = str(p).strip().strip("{}")
            if p and Path(p).is_file() and p not in self.files:
                self.files.append(p)
                self.file_list.insert("end", f"{Path(p).name}  ({format_bytes(Path(p).stat().st_size)})")
    def on_drop(self, event):
        self.add_files(self.root.tk.splitlist(event.data))
    def pick(self):
        self.add_files(filedialog.askopenfilenames(title="Escolher ficheiros"))
    def clear(self):
        self.files = []; self.file_list.delete(0, "end")

    def refresh_space(self, name):
        def work():
            try:
                info = get_space(name, self.cfg); self.space_cache[name] = info
                txt = space_text(info)
            except Exception as e:
                txt = f"liga nas Definicoes ({e})"
            self.root.after(0, lambda: self.space_labels[name].config(text=txt))
        threading.Thread(target=work, daemon=True).start()
    def refresh_all_space(self):
        for name in DESTINATIONS: self.refresh_space(name)

    def test_dest(self):
        name = self.dest.get()
        def work():
            try:
                self.say(f"[{name}] " + test_destination(name, self.cfg)); self.refresh_space(name)
            except Exception as e: self.say(f"[{name}] ERRO: {e}")
        threading.Thread(target=work, daemon=True).start()

    def send(self):
        if not self.files:
            messagebox.showinfo("Drive Drop", "Primeiro arrasta ou escolhe um ficheiro."); return
        name = self.dest.get(); fn = DESTINATIONS[name]; files = list(self.files)
        total = sum(Path(p).stat().st_size for p in files)
        info = self.space_cache.get(name)
        if info:
            ok, msg = check_fits(info, total); self.say(msg)
            if ok is False and not messagebox.askyesno("Falta de espaco?", msg + "\nEnviar na mesma?"):
                return
        if name == "Telegram" and any(Path(p).stat().st_size > 50*1024*1024 for p in files):
            messagebox.showwarning("Telegram", "Telegram: limite 50 MB por ficheiro, sem espaco total."); return
        def work():
            for i, p in enumerate(files, 1):
                self.say(f"A enviar {Path(p).name} -> {name} ...")
                try:
                    msg = fn(p, self.cfg, progress=lambda v: self.progress.config(value=v))
                    self.say("OK: " + msg)
                except Exception as e:
                    self.say(f"ERRO em {Path(p).name}: {e}")
                self.progress.config(value=int(i * 100 / len(files)))
            self.say("Terminado.")
        threading.Thread(target=work, daemon=True).start()

    # ---------- settings ----------
    def settings(self):
        win = tk.Toplevel(self.root); win.title("Definicoes — ligar drives e SMS")
        win.geometry("720x720")
        canvas = tk.Canvas(win); frame = ttk.Frame(canvas, padding=14)
        sb = ttk.Scrollbar(win, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True); sb.pack(side="right", fill="y")
        canvas.create_window((0, 0), window=frame, anchor="nw")
        frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))

        fields = [
            ("sms_mode", "SMS modo: demo ou provider"),
            ("sms_provider_url", "SMS provider URL (servidor teu)"),
            ("sms_provider_key", "SMS provider key"),
            ("telegram_bot_token", "Telegram bot token"),
            ("telegram_chat_id", "Telegram chat_id"),
            ("dropbox_access_token", "Dropbox access token"),
            ("dropbox_folder", "Dropbox pasta"),
            ("gdrive_access_token", "Google Drive access token"),
            ("gdrive_folder_id", "Google Drive folder_id (opcional)"),
            ("local_folder", "Pasta local"),
            ("webdav_url", "WebDAV URL da pasta"),
            ("webdav_user", "WebDAV utilizador"),
            ("webdav_pass", "WebDAV password/app-password"),
        ]
        entries = {}
        ttk.Label(frame, text="Tokens guardados so neste Mac em ~/.drive-drop/config.json (permissoes 600). Nunca partilhes.",
                  wraplength=660, foreground="#b00").pack(anchor="w", pady=6)
        for key, label in fields:
            ttk.Label(frame, text=label).pack(anchor="w")
            e = ttk.Entry(frame, width=80, show="*" if any(s in key for s in ("token", "key", "pass")) else "")
            e.insert(0, str(self.cfg.get(key, ""))); e.pack(fill="x", pady=2)
            entries[key] = e

        def save():
            for k, e in entries.items(): self.cfg[k] = e.get().strip()
            if self.cfg["sms_mode"] not in ("demo", "provider"):
                messagebox.showerror("SMS", "Modo tem de ser demo ou provider."); return
            save_config(self.cfg); self.refresh_sms_label()
            messagebox.showinfo("Drive Drop", "Guardado neste Mac.")
            win.destroy()
        ttk.Button(frame, text="Guardar", command=save).pack(fill="x", pady=10)
        txt = scrolledtext.ScrolledText(frame, height=22, width=86)
        txt.insert("1.0", HELP); txt.config(state="disabled"); txt.pack(fill="both", expand=True)

def main():
    root = TkinterDnD.Tk() if HAS_DND else tk.Tk()
    App(root)
    root.mainloop()

if __name__ == "__main__":
    main()
