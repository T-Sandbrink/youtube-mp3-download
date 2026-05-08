# YouTube → Apple Watch (offline muziek tool)

Een kleine Windows-tool waarmee je YouTube-nummers (en hele playlists / albums)
downloadt als MP3 en automatisch in je Apple Music bibliotheek krijgt — getagd
zodat ze via een slimme afspeellijst doorsyncen naar je Apple Watch voor offline
luisteren tijdens het hardlopen.

## Belangrijk om te weten

**Een PC kan niet rechtstreeks naar de Apple Watch syncen.** Er bestaat geen
Windows-tool of USB-verbinding voor. De keten is altijd:

```
PC  →  Apple Music (Windows)  →  iPhone (sync)  →  Watch (bij oplader)
```

Deze tool automatiseert de PC → Apple Music stap volledig. De rest gebeurt
automatisch zodra je éénmalig een slimme afspeellijst op je iPhone aanmaakt
(zie [Eerste-keer setup](#eerste-keer-setup)).

## Wat doet het programma?

- **Zoeken** op YouTube en top-5 resultaten kiezen
- **Plak een YouTube-link** voor één video, een **playlist**, of een
  **YouTube Music album** — alle tracks worden uitgeklapt
- **Downloaden** als MP3 (192 kbps) met ingebedde album-art
- **Automatisch taggen**: artiest/titel uit de video parsen, `Grouping` op
  `"WatchSync"` zetten zodat je smart playlist het oppikt
- **Album-tag bij playlists**: tracks van een playlist krijgen automatisch
  album-naam = playlist titel + track-nummer
- **Duplicaten overslaan**: gedownloade YouTube-IDs worden bijgehouden, een
  tweede download wordt overgeslagen
- **Bestaande map importeren**: scant een map met losse MP3s, tagt ze met
  album = submap-naam, voegt WatchSync grouping toe, en zet een kopie in je
  Apple Music bibliotheek

## Vereisten

- Windows 10/11
- Python 3.11+ (getest op 3.14)
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) en
  [ffmpeg](https://ffmpeg.org/) — handigste via winget:
  ```powershell
  winget install yt-dlp.yt-dlp
  ```
  (yt-dlp via winget brengt ffmpeg mee als dependency)
- [Apple Music voor Windows](https://apps.microsoft.com/detail/9pfhdd62mxs1)

## Installatie

```powershell
git clone <repo-url> youtube_mp3_download
cd youtube_mp3_download
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Eerste-keer setup

Stel **één keer** een slimme afspeellijst in op je iPhone — dat is de schakel
die nieuwe downloads doorzet naar je Watch.

1. Open op je iPhone de **Apple Music** app → tabblad **Bibliotheek** →
   **Afspeellijsten** → rechtsboven `+` → **Nieuwe slimme afspeellijst**
2. Regel: **Groep is "WatchSync"** (let op: hoofdlettergevoelig)
3. Geef hem een naam, bv. *"Watch Run"*
4. Open de **Watch app** op je iPhone → **Mijn Watch** → **Muziek** →
   **Voeg muziek toe** → kies *"Watch Run"*
5. Leg je Watch op de oplader. Eerste sync gebeurt automatisch.

Vanaf nu: elke download via deze tool → smart playlist update vanzelf →
volgende keer dat de Watch aan de oplader ligt + iPhone in de buurt is, krijg
je het nummer offline op je Watch.

## Gebruik

Start het programma:

```powershell
.\.venv\Scripts\pythonw.exe main.py
```

Of maak een snelkoppeling met dat commando voor dubbelklik vanaf je
bureaublad.

### Een nummer zoeken en downloaden

1. Type een zoekterm in (bv. `video killed the radio star buggles`)
2. Klik **Zoek / Open** of druk Enter → top-5 resultaten verschijnen
3. Selecteer het juiste resultaat
4. Klik **Download geselecteerd** (of dubbelklik op het resultaat)
5. Status onderaan toont voortgang. Bij "Klaar:" staat het nummer in je
   Apple Music auto-import map en wordt binnen seconden geïmporteerd.

### Een playlist of album downloaden

1. Plak een YouTube link in het zoekveld:
   - Video: `https://www.youtube.com/watch?v=...`
   - Playlist: `https://www.youtube.com/playlist?list=...`
   - YouTube Music album: `https://music.youtube.com/playlist?list=OLAK5uy_...`
2. Klik **Zoek / Open**. Als de link een playlist heeft, zie je een header
   *"📀 Album/playlist: ... (N tracks)"* en alle tracks in de lijst.
3. Klik **Download alles** → tracks worden sequentieel binnengehaald, met
   `Album` = playlist-titel en track-nummers.
4. Bij grote playlists: status toont `[i/N] titel — voortgang`. Als er een
   track al in je geschiedenis staat, wordt hij overgeslagen.

### Een bestaande map MP3s importeren

Heb je al een map met MP3s die nog niet in Apple Music staan?

1. Klik **Importeer map…**
2. Kies de hoofdmap (bv. `C:\Users\Jij\Music\Mijn collectie`)
3. Het programma loopt recursief door alle `*.mp3`:
   - **Album-tag** wordt gezet naar de naam van de **submap** (loose MP3s in
     de hoofdmap krijgen geen album)
   - **WatchSync grouping** wordt gezet zodat je smart playlist ze oppikt
   - Artiest/titel worden alleen ingevuld als ze nog leeg zijn (bestaande
     ID3-tags blijven intact). Ontbrekende info wordt geparseerd uit de
     bestandsnaam (`Artist - Title.mp3` of `01 - Title.mp3`).
4. **Originele bestanden blijven staan.** Een getagde kopie gaat naar de
   Apple Music auto-import map. Geen risico op verlies.

## Hoe duplicaten worden vermeden

- Elke succesvolle download wordt vastgelegd in:
  `%LOCALAPPDATA%\youtube_mp3_download\history.json` (op YouTube video-ID)
- Re-download van een bekende ID → status: *"Al gedownload, overgeslagen"*
- Werkt ook in bulk: "Download alles" toont aan het eind
  `X toegevoegd, Y overgeslagen, Z mislukt`
- Verwijder de `history.json` file om de history te resetten.

## Locaties

- **Apple Music auto-import map**:
  `~\Music\Apple Music\Media\Automatically Add to Apple Music\`
  (alles hier wordt automatisch geïmporteerd door de Apple Music app)
- **History bestand**: `%LOCALAPPDATA%\youtube_mp3_download\history.json`
- **Configuratie**: `config.py` in de project-map (paden, MP3 bitrate,
  WATCH_TAG constant)

## Tests draaien

Twee smoke-tests die de echte Apple Music bibliotheek niet aanraken:

```powershell
# Basis: zoek + download + tag-check
.\.venv\Scripts\python.exe _smoke_test.py

# Nieuwe features: dedup history + folder-import (gebruikt mock library)
.\.venv\Scripts\python.exe _smoke_test_features.py
```

Beide scripts moeten met `EXIT=0` / `ALL OK` eindigen.

## Project layout

```
youtube_mp3_download/
├── main.py                    # entrypoint, start GUI
├── gui.py                     # Tkinter venster
├── youtube_search.py          # yt-dlp search + URL/playlist expand
├── downloader.py              # download + ffmpeg → mp3 + ID3 tagging
├── library.py                 # move tagged MP3 naar auto-import map
├── folder_import.py           # bulk-import bestaande map met album-tags
├── history.py                 # JSON-based dedup van YouTube video-IDs
├── config.py                  # paden + constanten
├── requirements.txt           # mutagen, yt-dlp
├── _smoke_test.py             # E2E test (echt download, geen lib-write)
└── _smoke_test_features.py    # dedup + folder-import test (mock lib)
```

## Disclaimer

Voor persoonlijk gebruik (bv. backup van content waar je YouTube Premium voor
hebt). Respecteer copyright en de YouTube Terms of Service.
