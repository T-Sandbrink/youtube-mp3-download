import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from mutagen.id3 import ID3, ID3NoHeaderError, TIT1, TIT2, TPE1, GRP1, TALB, TRCK
from yt_dlp import YoutubeDL

from config import MP3_BITRATE, WATCH_TAG


CRUFT_RE = re.compile(
    r"\s*[\(\[]\s*(official\s*(music\s*)?(video|audio|lyric\s*video|visualizer)?"
    r"|hd|hq|4k|lyrics?|audio|m/v|mv|explicit)\s*[\)\]]",
    re.IGNORECASE,
)
TRAILING_PIPE_RE = re.compile(r"\s*\|\s*official.*$", re.IGNORECASE)
VEVO_RE = re.compile(r"\s*VEVO\s*$", re.IGNORECASE)


@dataclass
class DownloadResult:
    mp3_path: Path
    artist: str
    title: str


def _clean_title(raw: str) -> str:
    s = CRUFT_RE.sub("", raw)
    s = TRAILING_PIPE_RE.sub("", s)
    return s.strip(" -—–")


def _split_artist_title(video_title: str, channel: str) -> tuple[str, str]:
    cleaned = _clean_title(video_title)
    for sep in (" - ", " – ", " — "):
        if sep in cleaned:
            left, right = cleaned.split(sep, 1)
            return left.strip(), right.strip()
    artist = VEVO_RE.sub("", channel).strip() or "Unknown Artist"
    return artist, cleaned


def _write_tags(
    mp3_path: Path,
    artist: str,
    title: str,
    album: str | None = None,
    track_number: int | None = None,
    total_tracks: int | None = None,
) -> None:
    try:
        tags = ID3(mp3_path)
    except ID3NoHeaderError:
        tags = ID3()
    tags["TPE1"] = TPE1(encoding=3, text=artist)
    tags["TIT2"] = TIT2(encoding=3, text=title)
    tags["TIT1"] = TIT1(encoding=3, text=WATCH_TAG)
    tags["GRP1"] = GRP1(encoding=3, text=WATCH_TAG)
    if album:
        tags["TALB"] = TALB(encoding=3, text=album)
    if track_number:
        trck = f"{track_number}/{total_tracks}" if total_tracks else str(track_number)
        tags["TRCK"] = TRCK(encoding=3, text=trck)
    tags.save(mp3_path, v2_version=3)


def download(
    url: str,
    workdir: Path | None = None,
    progress: Callable[[str], None] | None = None,
    album: str | None = None,
    track_number: int | None = None,
    total_tracks: int | None = None,
) -> DownloadResult:
    """Download a YouTube URL as MP3 with embedded album-art and Watch tag.

    Returns a DownloadResult pointing at the finished MP3 inside workdir.
    Caller is responsible for moving it to the Apple Music auto-import folder.
    """
    tmp = workdir or Path(tempfile.mkdtemp(prefix="ytmp3_"))
    tmp.mkdir(parents=True, exist_ok=True)

    def hook(d: dict) -> None:
        if not progress:
            return
        if d.get("status") == "downloading":
            pct = d.get("_percent_str", "").strip()
            progress(f"Downloaden... {pct}")
        elif d.get("status") == "finished":
            progress("Converteren naar MP3...")

    opts = {
        "format": "bestaudio/best",
        "outtmpl": str(tmp / "%(id)s.%(ext)s"),
        "writethumbnail": True,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": MP3_BITRATE,
            },
            {"key": "FFmpegMetadata"},
            {"key": "EmbedThumbnail", "already_have_thumbnail": False},
        ],
        "progress_hooks": [hook],
        "postprocessor_args": {"FFmpegExtractAudio": ["-id3v2_version", "3"]},
    }

    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)

    video_id = info["id"]
    mp3_path = tmp / f"{video_id}.mp3"
    if not mp3_path.exists():
        raise FileNotFoundError(f"Expected MP3 not found: {mp3_path}")

    artist, title = _split_artist_title(
        info.get("title") or "",
        info.get("channel") or info.get("uploader") or "",
    )
    _write_tags(mp3_path, artist, title, album=album,
                track_number=track_number, total_tracks=total_tracks)

    return DownloadResult(mp3_path=mp3_path, artist=artist, title=title)
