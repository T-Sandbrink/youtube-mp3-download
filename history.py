import json
import time
from threading import Lock

from config import APP_STATE_DIR, HISTORY_FILE


_lock = Lock()


def _read() -> dict:
    if not HISTORY_FILE.exists():
        return {}
    try:
        return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _write(data: dict) -> None:
    APP_STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = HISTORY_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(HISTORY_FILE)


def is_known(video_id: str) -> bool:
    if not video_id:
        return False
    with _lock:
        return video_id in _read()


def mark_done(video_id: str, title: str, artist: str) -> None:
    if not video_id:
        return
    with _lock:
        data = _read()
        data[video_id] = {
            "title": title,
            "artist": artist,
            "ts": int(time.time()),
        }
        _write(data)
