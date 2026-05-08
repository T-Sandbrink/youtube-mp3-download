#!/usr/bin/env bash
# Linux installer for YouTube Watch Sync.
#
# Idempotent: re-running just refreshes the venv and re-copies app files.
# Drops a venv + a copy of the source under ~/.local/share/youtube_mp3_download/,
# a launcher in ~/.local/bin/youtube-watch-sync, and a desktop entry so the
# app shows up in the application menu.
#
# Run from the repo root: bash installer/linux/install.sh

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
APP_DIR="${HOME}/.local/share/youtube_mp3_download/app"
VENV_DIR="${HOME}/.local/share/youtube_mp3_download/venv"
BIN_DIR="${HOME}/.local/bin"
DESKTOP_DIR="${HOME}/.local/share/applications"
LAUNCHER="${BIN_DIR}/youtube-watch-sync"
DESKTOP_FILE="${DESKTOP_DIR}/youtube-watch-sync.desktop"

color() { printf "\033[1;%sm%s\033[0m\n" "$1" "$2"; }
info() { color 36 "$1"; }
ok() { color 32 "$1"; }
warn() { color 33 "$1"; }
err() { color 31 "$1" >&2; }

# 1. Prereq detection
info "==> Checking prerequisites"
missing=()
command -v python3 >/dev/null 2>&1 || missing+=("python3 (>=3.11)")
command -v ffmpeg  >/dev/null 2>&1 || missing+=("ffmpeg")
python3 -c "import tkinter" 2>/dev/null || missing+=("python3-tk (Tkinter for Python)")

if [ ${#missing[@]} -ne 0 ]; then
    err "Missing prerequisites:"
    for m in "${missing[@]}"; do err "  - $m"; done
    echo
    if command -v apt >/dev/null 2>&1; then
        echo "Install via:"
        echo "  sudo apt install python3 python3-venv python3-tk ffmpeg"
    elif command -v dnf >/dev/null 2>&1; then
        echo "Install via:"
        echo "  sudo dnf install python3 python3-tkinter ffmpeg"
    elif command -v pacman >/dev/null 2>&1; then
        echo "Install via:"
        echo "  sudo pacman -S python tk ffmpeg"
    fi
    exit 1
fi
ok "    python3, ffmpeg, tkinter — all present"

# 2. Lay down a copy of the app
info "==> Copying app to $APP_DIR"
mkdir -p "$APP_DIR"
# rsync would be cleaner but we don't want to require it; use cp instead.
for f in main.py gui.py youtube_search.py downloader.py library.py \
         folder_import.py history.py settings.py config.py requirements.txt; do
    cp "$REPO_ROOT/$f" "$APP_DIR/$f"
done

# 3. Venv + dependencies
if [ ! -x "$VENV_DIR/bin/python" ]; then
    info "==> Creating venv at $VENV_DIR"
    python3 -m venv "$VENV_DIR"
fi
info "==> Installing Python dependencies"
"$VENV_DIR/bin/pip" install --upgrade pip --quiet
"$VENV_DIR/bin/pip" install -r "$APP_DIR/requirements.txt" --quiet
ok "    deps installed"

# 4. Launcher script
info "==> Writing launcher to $LAUNCHER"
mkdir -p "$BIN_DIR"
cat > "$LAUNCHER" <<EOF
#!/usr/bin/env bash
exec "$VENV_DIR/bin/python" "$APP_DIR/main.py" "\$@"
EOF
chmod +x "$LAUNCHER"

# 5. .desktop entry
info "==> Writing desktop entry to $DESKTOP_FILE"
mkdir -p "$DESKTOP_DIR"
cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=YouTube Watch Sync
Comment=Download YouTube songs as tagged MP3s
Exec=$LAUNCHER
Icon=audio-x-generic
Terminal=false
Categories=AudioVideo;Audio;Player;
StartupNotify=true
EOF

ok "==> Done."
echo
echo "Launch via:"
echo "  - terminal: youtube-watch-sync"
echo "  - app menu: search 'YouTube Watch Sync'"
echo
case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *) warn "Note: $BIN_DIR is not in your PATH. Add this to your shell rc:"
       warn '       export PATH="$HOME/.local/bin:$PATH"' ;;
esac
