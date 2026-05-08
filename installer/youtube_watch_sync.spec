# PyInstaller spec for YouTube Watch Sync.
# Build via: pyinstaller installer\youtube_watch_sync.spec --noconfirm
#
# Produces dist/YouTubeWatchSync/ (onedir layout). The build.ps1 wrapper
# downloads ffmpeg.exe + ffprobe.exe and copies them into that folder
# afterwards so yt-dlp can find them next to sys.executable.

block_cipher = None

a = Analysis(
    ['..\\main.py'],
    pathex=['..'],
    binaries=[],
    datas=[],
    hiddenimports=[
        'sv_ttk',
        'mutagen.id3',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='YouTubeWatchSync',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='YouTubeWatchSync',
)
