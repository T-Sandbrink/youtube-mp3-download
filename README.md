# YouTube → Apple Watch / PC (offline muziek tool)

Tool waarmee je YouTube-nummers (en hele playlists / albums) downloadt als
MP3 en óf automatisch in je Apple Music bibliotheek (→ Apple Watch) zet, óf
in een map op je PC. Bedoeld voor offline luisteren tijdens het hardlopen
zonder dat YouTube Premium downloads op de Watch toelaat.

## Voor wie?

| Situatie                                              | Modus    | Werkt op       |
|-------------------------------------------------------|----------|----------------|
| iPhone + Apple Watch + Apple Music voor Windows       | Watch    | Windows        |
| Wil gewoon MP3s in een map (PC, NAS, telefoon-sync)   | PC-map   | Windows, Linux |
| Linux gebruiker zonder Apple ecosysteem               | PC-map   | Linux          |

Schakel binnen de app tussen modi via de toggle bovenaan.

## Belangrijk om te weten

**Een PC kan niet rechtstreeks naar de Apple Watch syncen.** Er bestaat geen
Windows-tool of USB-verbinding voor. De keten in Watch-modus is altijd:

```
PC  →  Apple Music (Windows)  →  iPhone (sync)  →  Watch (bij oplader)
```

Deze tool automatiseert de PC → Apple Music stap. De rest gebeurt automatisch
zodra je éénmalig een slimme afspeellijst op je iPhone aanmaakt (zie
[Eerste-keer setup voor Watch-modus](#eerste-keer-setup-voor-watch-modus)).

**Linux + Apple Watch werkt niet schoon.** Apple Music bestaat niet op Linux,
dus op Linux is alleen PC-map modus zinvol. De toggle is daar verborgen.

## Wat doet het programma?

- **Zoeken** op YouTube met top-5 resultaten in een lijst
- **Plak een YouTube-link** voor één video, een **playlist**, of een
  **YouTube Music album** — alle tracks worden uitgeklapt
- **Toggle bestemming**: Apple Watch (via Apple Music auto-import) of een
  zelfgekozen PC-map
- **Downloaden** als MP3 (192 kbps) met ingebedde album-art
- **Automatisch taggen**: artiest/titel uit de video parsen, `Grouping` op
  `"WatchSync"` zetten zodat je smart playlist het oppikt
- **Album-tag bij playlists**: tracks van een playlist krijgen automatisch
  album-naam = playlist titel + track-nummer
- **Duplicaten overslaan**: gedownloade YouTube-IDs worden bijgehouden, een
  tweede download wordt overgeslagen
- **Map herstructureren**: scant een bestaande map met losse MP3s, tagt ze
  met album = submap-naam, voegt WatchSync grouping toe, en zet een kopie in
  de actieve bestemming
- **Donker / licht thema**: knop rechtsboven cycelt tussen Auto / Licht / Donker

## Installeren — voor vrienden (geen technische kennis)

### Windows

1. Ga naar de [Releases pagina](https://github.com/T-Sandbrink/youtube-mp3-download/releases)
2. Download `YouTubeWatchSync-Setup.exe` van de laatste release
3. Dubbelklik. Windows SmartScreen toont mogelijk *"Windows protected your PC"*
   (de installer is niet code-signed). Klik **More info** → **Run anyway**.
4. Doorloop de wizard. Snelkoppeling komt in Start Menu.
5. Open via Start Menu → "YouTube Watch Sync".

ffmpeg en Python zitten al in de installer — verder niets nodig.

### Linux (Debian/Ubuntu/Fedora/Arch)

```bash
# Eenmalig, install requirements:
sudo apt install python3 python3-venv python3-tk ffmpeg   # Debian/Ubuntu
# of: sudo dnf install python3 python3-tkinter ffmpeg     # Fedora
# of: sudo pacman -S python tk ffmpeg                     # Arch

git clone https://github.com/T-Sandbrink/youtube-mp3-download
cd youtube-mp3-download
bash installer/linux/install.sh
```

Daarna verschijnt **YouTube Watch Sync** in je app-menu, of start je via
`youtube-watch-sync` in de terminal.

## Voor ontwikkelaars — handmatig vanuit broncode

```powershell
git clone https://github.com/T-Sandbrink/youtube-mp3-download
cd youtube-mp3-download
python -m venv .venv
.\.venv\Scripts\Activate.ps1     # Windows
# source .venv/bin/activate      # Linux/Mac
pip install -r requirements.txt
.\.venv\Scripts\pythonw.exe main.py    # Windows
# .venv/bin/python main.py             # Linux/Mac
```

Vereist: Python 3.11+, ffmpeg in PATH (of via winget op Windows).

## Eerste-keer setup voor Watch-modus

Stel **één keer** een slimme afspeellijst in op je iPhone — dat is de schakel
die nieuwe downloads doorzet naar je Watch.

1. Open op je iPhone de **Apple Music** app → tabblad **Bibliotheek** →
   **Afspeellijsten** → rechtsboven `+` → **Nieuwe slimme afspeellijst**
2. Regel: **Groep is "WatchSync"** (let op: hoofdlettergevoelig)
3. Geef hem een naam, bv. *"Watch Run"*
4. Open de **Watch app** op je iPhone → **Mijn Watch** → **Muziek** →
   **Voeg muziek toe** → kies *"Watch Run"*
5. Leg je Watch op de oplader. Eerste sync gebeurt automatisch.

Vanaf nu: elke download in Watch-modus → smart playlist update vanzelf →
volgende keer dat de Watch aan de oplader ligt + iPhone in de buurt is, krijg
je het nummer offline op je Watch.

## Gebruik

### Een nummer zoeken en downloaden

1. Type een zoekterm of plak een YouTube link
2. Klik **Zoek / Open** of druk Enter → resultaten verschijnen in de lijst
3. Selecteer het juiste resultaat
4. Klik **↓ Download geselecteerd** (of dubbelklik)
5. Voortgangsbalk toont per-track progress; status onderaan toont details

### Een playlist of album downloaden

1. Plak een YouTube playlist of YouTube Music album link
2. Klik **Zoek / Open** → header toont *"📀 Albumnaam · N tracks"*
3. Klik **↓↓ Download alles** → tracks worden sequentieel gedownload met
   `Album` = playlist-titel en track-nummers gezet
4. Bij grote playlists: voortgang `[i/N] titel — voortgang`. Duplicaten worden
   overgeslagen.

### Bestaande map herstructureren

Heb je al een map met losse MP3s die je naar de Watch / PC-folder wilt sturen?

1. Klik **📁 Map herstructureren…**
2. Kies de hoofdmap (bv. `~/Music/Mijn collectie`)
3. Het programma loopt recursief door alle `*.mp3`:
   - **Album-tag** wordt gezet naar de naam van de **submap** (loose MP3s in
     de hoofdmap krijgen geen album)
   - **WatchSync grouping** wordt gezet voor de smart playlist
   - Artiest/titel alleen ingevuld als ze nog leeg zijn (bestaande
     ID3-tags blijven intact); anders parse uit `Artist - Title.mp3` of
     `01 - Title.mp3`
4. **Originele bestanden blijven staan.** Een getagde kopie gaat naar de
   actieve bestemming.

### Bestemming wisselen

- **Toggle bovenaan** (alleen op Windows): Apple Watch ↔ PC-map
- In PC-modus: het pad is zichtbaar onder de toggle, met **Wijzigen…** knop
- Default PC-map: `~/Music/YouTube Downloads/`
- Linux: alleen PC-modus, toggle verborgen
- Keuze blijft bewaard in `settings.json` (zie [Locaties](#locaties))

### Thema

Knop rechtsboven (☀ / 🌙 / 🌗) cycelt tussen Auto (volgt OS) / Licht / Donker.
Keuze persisteert.

## Hoe duplicaten worden vermeden

- Elke succesvolle download wordt vastgelegd in `history.json`
- Re-download van een bekende ID → status: *"Al gedownload, overgeslagen"*
- "Download alles" toont samenvatting: `X toegevoegd, Y overgeslagen, Z mislukt`
- Verwijder `history.json` om de history te resetten

## Locaties

| Wat                 | Windows                                                     | Linux                                       |
|---------------------|-------------------------------------------------------------|---------------------------------------------|
| Apple Music import  | `~\Music\Apple Music\Media\Automatically Add to Apple Music\` | _n.v.t._                                  |
| Default PC-map      | `~\Music\YouTube Downloads\`                                | `~/Music/YouTube Downloads/`                |
| State (history etc.)| `%LOCALAPPDATA%\youtube_mp3_download\`                      | `${XDG_DATA_HOME:-~/.local/share}/youtube_mp3_download/` |
| Settings            | `<state>\settings.json`                                     | `<state>/settings.json`                     |

## Tests draaien

```powershell
# Windows
.\.venv\Scripts\python.exe _smoke_test.py
.\.venv\Scripts\python.exe _smoke_test_features.py
```

```bash
# Linux
.venv/bin/python _smoke_test.py
.venv/bin/python _smoke_test_features.py
```

Beide moeten met `EXIT=0` / `ALL OK` eindigen.

## Project layout

```
youtube_mp3_download/
├── main.py                    # entrypoint, start GUI
├── gui.py                     # Tkinter venster + sv-ttk theme
├── youtube_search.py          # yt-dlp search + URL/playlist expand
├── downloader.py              # download + ffmpeg → mp3 + ID3 tagging
├── library.py                 # add_to_target: move MP3 naar bestemming
├── folder_import.py           # bulk-restructure bestaande map
├── history.py                 # JSON-based dedup van YouTube video-IDs
├── settings.py                # JSON user prefs (mode, pc_folder, theme)
├── config.py                  # platform-paden + constanten
├── requirements.txt           # mutagen, yt-dlp, sv-ttk
├── _smoke_test.py             # E2E test (echt download, geen lib-write)
├── _smoke_test_features.py    # dedup + folder + settings (mock paden)
└── installer/
    ├── build.ps1              # Windows installer build orchestrator
    ├── youtube_watch_sync.spec # PyInstaller spec
    ├── setup.iss              # Inno Setup wizard
    ├── vendor/                # ffmpeg.exe + ffprobe.exe (gegenereerd)
    └── linux/
        └── install.sh         # Linux install script
```

## Builden van de Windows installer (developer)

Vereist: Python 3.11+, [Inno Setup 6](https://jrsoftware.org/isdl.php).

```powershell
pwsh installer\build.ps1
```

Output: `installer\output\YouTubeWatchSync-Setup.exe` (~150 MB met ingebakken
ffmpeg). Upload naar GitHub Releases zodat vrienden 'm kunnen downloaden.

## Bekende beperkingen

- **Linux + Apple Watch**: niet werkbaar zonder Apple Music; uitsluitend
  Windows of macOS ondersteunt de Watch-keten.
- **Code-signing**: installer is niet gesigneerd. Windows SmartScreen waar-
  schuwt vrienden bij installatie. *More info → Run anyway* werkt.
- **Auto-update**: niet ingebouwd. Voor updates: opnieuw downloaden van Releases.
- **macOS native installer**: niet meegeleverd. Mac-gebruikers kunnen handmatig
  uit broncode draaien (zie ontwikkelaars-sectie).

## Disclaimer

Voor persoonlijk gebruik (bv. backup van content waar je YouTube Premium voor
hebt). Respecteer copyright en de YouTube Terms of Service.
