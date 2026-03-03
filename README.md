# Perfumer Studio

App Python (Streamlit) per profumieri con:

- importazione catalogo oli essenziali/solventi da file (`csv`, `xlsx/xls`, `json`, `txt`, `docx` con tabella);
- aggiunta manuale ingredienti direttamente in app (senza import file);
- gestione inventario ingredienti con **dimensione boccetta (ml)**, giacenza aggiornata e bollino stato;
- classificazione ingredienti per **nota olfattiva** (testa/cuore/fondo) e **famiglia olfattiva**;
- colore dedicato per ogni famiglia olfattiva nei grafici a torta e nelle barre famiglie;
- creazione della fragranza in **parti per mille oppure ml** con grafico a torta dinamico;
- conversione finale in **ml** e **drops** (`1 drop = 0.05 ml`);
- generazione e salvataggio di un **PDF** con grafico, dettagli ingredienti e costi, scegliendo l'unità di export;
- tasto **Salva fragranza** nella creazione con archivio dedicato in **Le mie fragranze**;
- in **Le mie fragranze** puoi selezionare una formula per analizzarla e generare PDF nei report salvati;
- nelle fragranze salvate consulti una fragranza alla volta (vista più ordinata).
- nuova sezione **Elenco profumi preferiti** per tracciare profumi commerciali con valutazioni (generale, scia, diffusione) e stagionalità multi-selezione.
- raggruppamento ingredienti per famiglie con evidenza colore (vista più leggibile e meno tabellare).
- sezione Ingredienti con classificazione visiva immediata per famiglia olfattiva.
- sezione archivio per scaricare i PDF generati e anteprima grafici da fragranze salvate.
- in Report PDF scegli il file per nome e lo scarichi/visualizzi subito.
- nel PDF sono inclusi anche grafici a barre orizzontali per note e famiglie olfattive.
- interfaccia resa più user-friendly: overview sintetiche + dettaglio tabellare solo in espansione.
- banner build in alto per confermare subito che stai vedendo l'ultima versione della GUI.
- colori grafici allineati alle famiglie olfattive classiche (agrumata giallo, acquatica blu, legnosa marrone, ecc.).

## Requisiti

- Python **3.10+** (consigliato 3.11)
- pip aggiornato
- Connessione internet per installare dipendenze

## Avvio rapido (locale)

### macOS / Linux (bash)

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

### Windows (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\streamlit run app.py
```

> `source` funziona solo su shell Unix (bash/zsh). In PowerShell usa i comandi del blocco Windows.

Apri: `http://localhost:8501`

### Windows PowerShell (comandi pronti da copiare)

```powershell
cd C:\percorso\del\progetto
py -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\streamlit run app.py
```

Oppure con script già pronto:

```powershell
cd C:\percorso\del\progetto
powershell -ExecutionPolicy Bypass -File .\scripts\run_windows.ps1
```

## Uso con Visual Studio Code (consigliato per te)

1. Apri la cartella del progetto in VS Code (`File > Open Folder...`).
2. Installa le estensioni consigliate (Python + Pylance) quando VS Code lo propone.
3. Apri `Terminale` integrato e lancia il task:
   - `Terminal > Run Task... > Create venv + install deps`
4. Avvia l'app in uno di questi due modi:
   - `Run and Debug` → `Perfumer Studio (Streamlit)`
   - oppure `Terminal > Run Task... > Run Streamlit`
5. Apri il browser su `http://localhost:8501`.

File VS Code già pronti nel progetto:
- `.vscode/launch.json` per eseguire Streamlit dal debugger
- `.vscode/tasks.json` per setup e avvio rapido
- `.vscode/settings.json` per usare automaticamente `.venv`

## Avvio con Docker (consigliato se hai problemi con Python locale)

```bash
docker compose up --build
```

Apri: `http://localhost:8501`

I dati restano persistenti grazie ai volumi:
- `./data` → utenti, ingredienti, fragranze, report PDF per utente


## Pubblicazione online (modo consigliato)

### 1) Deploy con Docker su VPS/Cloud

```bash
docker compose up --build -d
```

### 2) Variabili ambiente produzione

Imposta nel server (o nel provider cloud):

- `DEFAULT_ADMIN_USERNAME`
- `DEFAULT_ADMIN_PASSWORD`
- `LOGIN_MAX_ATTEMPTS` (default 5)
- `LOGIN_LOCK_SECONDS` (default 300)
- `SESSION_TIMEOUT_MINUTES` (default 60)
- `ALLOW_SELF_SIGNUP` (`true` di default; puoi disabilitarlo impostando `false`)

Esempio:

```bash
export DEFAULT_ADMIN_USERNAME=admin
export DEFAULT_ADMIN_PASSWORD='cambia-subito-questa-password'
export LOGIN_MAX_ATTEMPTS=5
export LOGIN_LOCK_SECONDS=300
export SESSION_TIMEOUT_MINUTES=60
export ALLOW_SELF_SIGNUP=true
# Storage cloud stateless (Render-friendly)
export STORAGE_BACKEND=supabase
export SUPABASE_URL='https://<project>.supabase.co'
export SUPABASE_SERVICE_ROLE_KEY='<service_role_key>'
export DAILY_BACKUP_ENABLED=true
```


- `DEFAULT_ADMIN_PASSWORD` deve rispettare policy forte (min 10, maiuscole, minuscole, numeri, simboli).
- Al primo avvio, se non esiste alcun admin, la UI mostra la creazione dell'account amministratore (una sola volta).
- Dopo la creazione dell'admin, la schermata torna al login standard e non propone più la creazione admin.

### 3) Reverse proxy + HTTPS

Metti davanti Nginx/Caddy con certificato Let's Encrypt e pubblica su dominio.

### Configurazione Render (campo per campo)

Nel pannello Render (come nei tuoi screenshot) usa questi valori:

- **Plan**: `free` (se vuoi restare gratuito)

- **Docker Build Context Directory**: `.`
- **Dockerfile Path**: `./Dockerfile`
- **Docker Command**: lascia vuoto (usa il `CMD` del Dockerfile, già compatibile con `PORT` di Render)
- **Pre-Deploy Command**: vuoto
- **Health Check Path**: `/_stcore/health` (**non** `/healthz`)
- **Auto-Deploy**: `On Commit`

Variabili ambiente minime da impostare su Render:

- `STORAGE_BACKEND=supabase`
- `SUPABASE_URL=...`
- `SUPABASE_SERVICE_ROLE_KEY=...`
- `ALLOW_SELF_SIGNUP=true`
- `DAILY_BACKUP_ENABLED=true`
- `DEFAULT_ADMIN_PASSWORD=...` (forte)

Se `SUPABASE_*` non sono configurate, l'app in Render va in modalità protetta e blocca l'avvio per evitare perdita dati.

### 4) Persistenza e backup

Per Render (istanze stateless) usa backend cloud:

- `STORAGE_BACKEND=supabase` (oppure ometti: viene auto-selezionato se SUPABASE_* sono presenti)
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`

Con questa configurazione, utenti/vault/report vengono salvati su Supabase e **non dipendono dal filesystem locale**.

Nota tecnica: le chiamate upsert verso Supabase usano `Prefer: resolution=merge-duplicates` per evitare conflitti 409 su `on_conflict`.

Anche gli account creati dalla registrazione pubblica vengono salvati in modo persistente (stato `data/users.json` su `app_state`).

In ambiente Render, se non configuri storage cloud, l'app blocca l'avvio in modalità protetta per evitare perdita dati al riavvio del servizio.

Backup giornaliero:

- `DAILY_BACKUP_ENABLED=true` abilita un backup automatico 1 volta al giorno.
- `BACKUP_RETENTION_DAYS=14` mantiene solo gli ultimi N giorni (consigliato su piani free).
- In cloud, l'app salva snapshot su tabella `app_backups` con retention automatica.
- In locale, continua a creare file backup locali con retention.

Per backup rapido locale manuale:

```bash
./scripts/backup_data.sh
```

Nota: i PDF sono salvati in DB come base64 (semplice da deployare, ma su free tier può saturare spazio). Per produzione evoluta usa Supabase Storage bucket e salva in DB solo la chiave file.

**Tabelle richieste su Supabase (SQL editor):**

```sql
create table if not exists app_state (
  key text primary key,
  payload jsonb not null,
  updated_at timestamptz default now()
);

create table if not exists app_blobs (
  key text primary key,
  content_b64 text not null,
  size bigint default 0,
  updated_at timestamptz default now()
);

create table if not exists app_backups (
  backup_date text primary key,
  payload jsonb not null,
  created_at timestamptz default now()
);
```


### 5) Note multiutente

L'app salva i dati per utente in `data/users/<username>/...`, separando catalogo, fragranze e PDF.


### 6) Hardening SaaS già implementato in app

- Separazione dati per utente (`data/users/<username>/...`) per ingredienti, fragranze e report.
- Throttling login persistente con lock progressivo su tentativi falliti.
- Password policy forte (maiuscole/minuscole/numero/simbolo, minimo 10).
- Session timeout automatico per inattività (configurabile con `SESSION_TIMEOUT_MINUTES`).
- Vault cifrato per utente (OpenSSL AES-256 + PBKDF2) con passphrase conosciuta solo dall'utente.
- Senza passphrase corretta, server/admin vedono solo blob cifrati.

## Inventario e report

- Le scorte ingredienti vengono scalate **solo** quando salvi una fragranza.
- Esportare o eliminare un report PDF **non** modifica le scorte.
- Eliminare una fragranza ripristina automaticamente le quantità sottratte in inventario.

## Dove salva i dati

- **Modalità locale**: filesystem (`data/users.json`, vault utente, report PDF per utente).
- **Modalità cloud (`STORAGE_BACKEND=supabase`)**:
  - stato JSON in tabella `app_state`
  - report PDF (base64) in tabella `app_blobs`
  - backup giornalieri in tabella `app_backups`

## Struttura dati import

Colonne consigliate (nomi supportati automaticamente):

- `nome` (o `name`, `ingredient`)
- `tipo` (o `category`, `categoria`) — valori attesi: `olio essenziale` o `solvente`
- `costo_ml` (o `cost`, `costo`, `prezzo`)
- `descrizione` (o `description`)
- `boccetta_ml` (o `bottle_ml`, `boccetta`)
- `giacenza_ml` (o `stock_ml`, `giacenza`)
- `nota_olfattiva` (o `nota`, `note`) — valori: `testa`, `cuore`, `fondo`
- `famiglia_olfattiva` (o `famiglia`, `family`) — una tra:
  - Esperidata (Agrumata)
  - Fiorita (Floreale)
  - Fougère
  - Chypre (Cipriata)
  - Legnosa (Boisé)
  - Ambrata (Orientale)
  - Cuoiata
  - Gourmand
  - Acquatica (Marina)
  - Fruttata
  - Verde
  - Aromatica

Per file `.docx`, l'app legge la **prima riga come header** delle tabelle presenti.

## Troubleshooting

### 1) `No module named streamlit`
Non sono state installate le dipendenze:

```bash
source .venv/bin/activate
pip install -r requirements.txt
```

### 2) Errore `403` durante `pip install`
Se sei dietro proxy aziendale imposta il proxy prima dell'install:

```bash
export HTTPS_PROXY=http://utente:password@proxy:porta
export HTTP_PROXY=http://utente:password@proxy:porta
pip install -r requirements.txt
```

In alternativa usa Docker (`docker compose up --build`) in una rete senza blocchi.

### 3) Il PDF non si genera
Verifica che `kaleido` sia installato (serve per esportare il grafico):

```bash
python -c "import kaleido; print('kaleido ok')"
```

Se fallisce:

```bash
pip install kaleido
```

### 4) Errore PowerShell: `The Setup command may only be used inside a Describe block`
Questo succede se in PowerShell viene scritto a mano `Setup ...` (comando riservato di Pester).

Soluzione corretta in VS Code:
- non digitare `Setup ...` nel terminale;
- usa **Run Task** e seleziona `Create venv + install deps`.

Oppure esegui direttamente questi comandi PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\streamlit run app.py
```


### 5) Errore `Could not open requirements file: [Errno 2] No such file or directory: 'requirements.txt'`
Stai eseguendo `pip install -r requirements.txt` nella cartella sbagliata.

In VS Code:
- apri proprio la cartella del progetto (`/workspace/test` o la tua cartella locale equivalente);
- poi usa `Terminal > Run Task... > Create venv + install deps`.

Da terminale manuale:

```powershell
cd C:\percorso\del\progetto
py -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

Su macOS/Linux:

```bash
cd /percorso/del/progetto
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```


### 6) PowerShell blocca `Activate.ps1` (ExecutionPolicy)
Se vedi errori tipo `running scripts is disabled on this system`, evita l'attivazione e usa direttamente i binari del venv:

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\streamlit run app.py
```

In VS Code i task sono già configurati in questo modo, quindi non serve `Activate.ps1`.

### 7) Errore `source : Termine 'source' non riconosciuto...`
Stai usando un comando Linux/macOS (`source`) dentro PowerShell.

Usa questi comandi PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\streamlit run app.py
```


### 8) Errore `git : Termine 'git' non riconosciuto...`
Git non è installato (o non è nel `PATH`) su Windows.

Installa Git (metodo 1 - winget):

```powershell
winget install --id Git.Git -e --source winget
```

Se `winget` non è disponibile, usa uno di questi metodi alternativi:

- **Installer ufficiale Git for Windows**: https://git-scm.com/download/win
- **Chocolatey** (se installato):

```powershell
choco install git -y
```

- **Scoop** (se installato):

```powershell
scoop install git
```

Dopo l'installazione chiudi e riapri PowerShell, poi verifica:

```powershell
git --version
```

Dopo l'installazione puoi aggiornare il progetto senza riscaricare tutto:

```powershell
cd C:\percorso\del\progetto
git pull
```

Se non puoi installare Git, usa workaround manuale: scarica ZIP solo quando serve e sovrascrivi la cartella progetto.


### 9) Errore `winget : Termine 'winget' non riconosciuto...`
Il tuo Windows non ha `winget` disponibile (tipico su versioni vecchie o immagini aziendali bloccate).

Soluzioni:
1. Installa **Git for Windows** dal sito ufficiale: https://git-scm.com/download/win
2. Oppure usa `choco install git -y` / `scoop install git` se hai già Chocolatey/Scoop.
3. Riapri PowerShell e controlla:

```powershell
git --version
```


### 10) Errore `fatal: not a git repository (or any of the parent directories): .git`
Sei in una cartella che non è una clone Git (es. cartella estratta da ZIP).

Soluzioni:
1. **Metodo consigliato**: clona il repository con Git in una nuova cartella:

```powershell
cd C:\Users\marcoc\Downloads
git clone https://github.com/marcocorrente23-cmyk/test.git
cd test
```

2. Se vuoi restare nella cartella attuale (ZIP), non usare `git pull`: scarica una nuova ZIP quando serve aggiornare.

### 11) Errore con testo tipo ```:codex-file-citation[...]`
Quel testo è metadato/citazione generata in chat, **non è un comando PowerShell**.

Usa solo comandi puliti (senza blocchi markdown e senza testo `codex-file-citation`), ad esempio:

```powershell
cd C:\Users\marcoc\Downloads\test-main\test-main
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\streamlit run app.py
```


### 12) Streamlit si apre ma non vedi le novità
Possibili cause: stai avviando una cartella diversa, processo vecchio ancora attivo, o cache browser.

Checklist rapida (PowerShell):

```powershell
cd C:\percorso\del\progetto
Get-Location
.\.venv\Scripts\streamlit cache clear
.\.venv\Scripts\streamlit run app.py
```

Poi nel browser fai hard refresh (`Ctrl+F5`).

Nella sidebar dell'app ora trovi **Debug versione in esecuzione** con:
- commit corrente
- data/ora ultimo update del file `app.py`
- path assoluto del file in esecuzione

Se il path non è quello atteso, stai lanciando la cartella sbagliata.
