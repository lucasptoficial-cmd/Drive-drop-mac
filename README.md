# Drive Drop — macOS Ventura (Intel)

App em Python + Tkinter: **arrasta ficheiro → escolhe destino → Enviar**.
Destinos: **Pasta local, Telegram, Dropbox, Google Drive, WebDAV (Nextcloud etc)**.
Login por **SMS** (mantido): modo DEMO para testar + modo provider para SMS real.
Cada destino mostra **espaço total / usado / livre** quando a API permite.

> Honesto: SMS real não é grátis nem mágico. DEMO **não envia SMS nenhum**,
> mostra o código localmente só para testares o fluxo. Telegram/Dropbox/Drive
> só funcionam com **os teus tokens** nas Definições. Pasta local funciona já.

## Arrancar no Ventura (passo a passo)

1. Descomprime o ZIP.
2. Duplo clique em `start_mac.command`.
   - Se o macOS bloquear: botão direito → Abrir → Abrir.
   - Ou no Terminal:
     ```bash
     cd ~/Downloads/drive-drop-mac
     chmod +x start_mac.command
     ./start_mac.command
     ```
3. Manual, se preferires:
   ```bash
   python3 -m pip install --user requests tkinterdnd2
   python3 app.py
   ```
   Sem `tkinterdnd2` a app abre na mesma, mas arrastar não funciona:
   usa **Escolher ficheiros...**. Com ele, arrasta para a caixa azul.

## Login por SMS

- **DEMO (defeito):** mete o número, carrega *Enviar código*, o código de
  teste aparece no ecrã e fica preenchido. Carrega *Entrar*. Válido 5 min.
- **SMS real:** precisas de provider pago (Twilio, Vonage, etc.) **e** de um
  servidor teu pequeno com:
  - `POST /send`  JSON `{"phone":"+351..."}` → envia SMS via provider
  - `POST /verify` JSON `{"phone":"+351...","code":"123456"}` → `{"ok":true}`
  Nas Definições: modo `provider`, URL do teu servidor, key. Nunca metas a
  key do Twilio dentro da app se a fores distribuir a outras pessoas.
- Sessão guardada em `~/.drive-drop/session.json`. *Sair* apaga-a.

## Ligar cada drive (Definições / Ligar drives)

Tokens guardados só neste Mac em `~/.drive-drop/config.json` (permissões 600).
Nunca partilhes tokens, passwords ou códigos.

### Telegram (grátis, limite 50 MB/ficheiro)
1. Telegram → `@BotFather` → `/newbot` → copia o **token**.
2. Manda `/start` ao teu bot. Abre
   `https://api.telegram.org/bot<TOKEN>/getUpdates` e copia o **chat id**.
3. Cola token + chat_id → *Testar ligação* → deve dizer `OK, bot @...`.

### Dropbox
1. `dropbox.com/developers` → Create app → Scoped access.
2. Permissions: `files.content.write` + `account_info.read` (espaço) → Submit.
3. Settings → Generate access token → cola nas Definições.
Token assim gerado pode expirar; erro 401 = gera outro / faz OAuth a sério.

### Google Drive
Precisas access token OAuth, scope `https://www.googleapis.com/auth/drive.file`.
Teste rápido: `developers.google.com/oauthplayground` → Drive API v3 →
autoriza a tua conta → Exchange authorization code → copia access token
(expira ~1 hora). Para uso sério: projeto Google Cloud + OAuth próprio.
`folder_id` opcional: ID da pasta no URL do Drive.

### WebDAV (Nextcloud/ownCloud/servidor teu)
URL da pasta (ex. `https://servidor/remote.php/dav/files/USER/DriveDrop`)
+ utilizador + password de app. *Testar ligação* faz PROPFIND.

### Pasta local
Escolhe a pasta nas Definições (defeito `~/DriveDrop`). Funciona sem contas.

## Espaço total / usado / livre
- **Pasta local:** disco real (`shutil.disk_usage`), aparece logo.
- **Google Drive:** `about?fields=storageQuota` → limite/usado/livre.
- **Dropbox:** `users/get_space_usage` → allocated/used/livre (precisa `account_info.read`).
- **WebDAV:** tenta `quota-available-bytes`/`quota-used-bytes`; muitos servidores
  não dão quota → mostra “espaço não disponível”.
- **Telegram:** sem espaço total (bot/chat); limite **50 MB por ficheiro**.
Botão **Atualizar espaço (todos)** e *Testar ligação* atualizam. Antes de enviar,
se o livre conhecido for menor que os ficheiros, a app avisa e pergunta.

## Usar
1. Login SMS. 2. Arrasta/escolhe ficheiros. 3. Escolhe destino e vê o espaço.
4. *Atualizar espaço / Testar ligação* (opcional). 5. **ENVIAR**. Vê o registo em baixo;
erros aparecem com a resposta real do serviço (401=token, 404=pasta/chat...).

## Fazer uma .app (opcional)
```bash
python3 -m pip install --user pyinstaller requests tkinterdnd2
pyinstaller --windowed --name "Drive Drop" app.py
open dist/"Drive Drop".app
```
App não assinada: no teu Mac abre com botão direito → Abrir. Para distribuir
a outros sem avisos precisas conta Apple Developer (paga) + notarização.

## Limitações
- Não testado no teu iMac Ventura — testado só a lógica (ver `test_core.py`).
- Uploads grandes: Telegram 50 MB; Dropbox/Drive aqui usam upload simples
  (ficheiros muito grandes podem falhar/timeout; ideal seria resumable/chunks).
- Tokens Drive/Dropbox expiram conforme o método; a app não faz refresh OAuth.
- Progresso é por ficheiro concluído, não percentagem real de bytes.

## Testes
```bash
python3 test_core.py
```

## Versão Electron + DMG (releases no GitHub)

A versão Python/Tkinter continua na raiz. A versão **Electron** está em
`electron/` (main + preload seguro com `contextIsolation` + renderer),
com as mesmas funções: login SMS demo/provider, arrastar ficheiros,
Telegram/Dropbox/Google Drive/WebDAV/pasta local, espaço
total/usado/livre e uploads reais com os teus tokens.

Tokens Electron: guardados em texto simples (permissões 600) em
`config.json` na pasta de dados da app (`userData`, mostrada nas
Definições). Nunca partilhes esse ficheiro nem os tokens.

### Correr em desenvolvimento (Mac)
```bash
cd electron
npm install
npm start
```

### Fazer o DMG
O DMG **não é construído aqui em Linux** — é construído no macOS pelo
GitHub Actions (`.github/workflows/release.yml`, `macos-latest`,
Electron Builder, alvo `dmg` **x64 Intel** para Ventura):

1. Push do código para o GitHub.
2. Cria uma tag, ex.: `git tag v1.0.0 && git push origin v1.0.0`
   — ou no GitHub: Actions → “Release Drive Drop (DMG macOS x64)” →
   Run workflow.
3. O workflow faz `npm install` em `electron/`, constrói o DMG e
   publica uma **GitHub Release** com o `.dmg` em anexo.
4. Download: separador **Releases** do repositório → abre o DMG →
   arrasta **Drive Drop** para Aplicações.

Localmente num Mac também dá: `cd electron && npm install && npm run dist`
(DMG em `electron/dist/`).

> DMG **não assinado/notarizado** (sem conta Apple Developer paga):
> na primeira abertura o Gatekeeper avisa — botão direito na app →
> Abrir → Abrir. Isto é esperado; não é vírus, é falta de assinatura.
