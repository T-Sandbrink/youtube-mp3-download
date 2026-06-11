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


def _key(video_id: str, kind: str) -> str:
    # Audio keeps the bare video_id for backwards compatibility with existing
    # history files; other kinds (e.g. "video") get a namespaced key so the
    # same video can be fetched once per kind.
    return video_id if kind == "audio" else f"{kind}:{video_id}"


def is_known(video_id: str, kind: str = "audio") -> bool:
    if not video_id:
        return False
    with _lock:
        return _key(video_id, kind) in _read()


def mark_done(video_id: str, title: str, artist: str, kind: str = "audio") -> None:
    if not video_id:
        return
    with _lock:
        data = _read()
        data[_key(video_id, kind)] = {
            "title": title,
            "artist": artist,
            "ts": int(time.time()),
        }
        _write(data)
