import os
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from mutagen.id3 import ID3, ID3NoHeaderError, TIT1, TIT2, TPE1, GRP1, TALB, TRCK

from config import MP3_BITRATE, WATCH_TAG


def _find_bundled_ffmpeg() -> Path | None:
    """Look for ffmpeg next to sys.executable (PyInstaller bundle case).

    PyInstaller's onedir layout drops ffmpeg.exe into the same directory as
    the launcher .exe. Outside of a PyInstaller build this returns None and
    yt-dlp falls back to PATH lookup as usual.
    """
    if not getattr(sys, "frozen", False):
        return None
    bundle_dir = Path(sys.executable).parent
    exe_name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    candidate = bundle_dir / exe_name
    return candidate if candidate.exists() else None


_FFMPEG_LOCATION = _find_bundled_ffmpeg()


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


@dataclass
class VideoResult:
    path: Path
    title: str


def _make_hook(
    progress: Callable[[str], None] | None,
    on_pct: Callable[[float | None], None] | None,
    finish_msg: str,
):
    """Build a yt-dlp progress hook shared by audio and video downloads."""

    def hook(d: dict) -> None:
        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            done = d.get("downloaded_bytes") or 0
            pct = (done / total * 100.0) if total else None
            if on_pct and pct is not None:
                on_pct(pct)
            if progress:
                pct_str = d.get("_percent_str", "").strip()
                progress(f"Downloaden... {pct_str}")
        elif status == "finished":
            if on_pct:
                on_pct(None)  # signal "indeterminate" phase
            if progress:
                progress(finish_msg)

    return hook


def _video_format(resolution: str) -> str:
    """Map a resolution choice ('best'|'1080'|'720'|'480') to a yt-dlp format."""
    if resolution == "best":
        return "bestvideo+bestaudio/best"
    return (
        f"bestvideo[height<={resolution}]+bestaudio/best[height<={resolution}]/best"
    )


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
    on_pct: Callable[[float | None], None] | None = None,
    album: str | None = None,
    track_number: int | None = None,
    total_tracks: int | None = None,
    cookies: dict | None = None,
) -> DownloadResult:
    """Download a YouTube URL as MP3 with embedded album-art and Watch tag.

    Returns a DownloadResult pointing at the finished MP3 inside workdir.
    Caller is responsible for moving it to the Apple Music auto-import folder.
    """
    from yt_dlp import YoutubeDL  # lazy: keeps app startup fast

    tmp = workdir or Path(tempfile.mkdtemp(prefix="ytmp3_"))
    tmp.mkdir(parents=True, exist_ok=True)

    hook = _make_hook(progress, on_pct, "Converteren naar MP3...")

    opts = {
        "format": "bestaudio/best",
        "outtmpl": str(tmp / "%(id)s.%(ext)s"),
        "writethumbnail": True,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        **({"ffmpeg_location": str(_FFMPEG_LOCATION.parent)} if _FFMPEG_LOCATION else {}),
        **(cookies or {}),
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


def probe_max_height(url: str, cookies: dict | None = None) -> int | None:
    """Return the highest video height available for `url`, or None if unknown.

    Lightweight metadata-only fetch (no download) used to warn when the chosen
    resolution isn't actually offered by the source.
    """
    from yt_dlp import YoutubeDL  # lazy: keeps app startup fast

    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        **(cookies or {}),
    }
    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)

    if not info:
        return None
    heights = [f.get("height") for f in (info.get("formats") or []) if f.get("height")]
    if info.get("height"):
        heights.append(info["height"])
    return max(heights) if heights else None


def download_video(
    url: str,
    workdir: Path | None = None,
    resolution: str = "best",
    progress: Callable[[str], None] | None = None,
    on_pct: Callable[[float | None], None] | None = None,
    cookies: dict | None = None,
) -> VideoResult:
    """Download a YouTube URL as an MP4 video at the requested resolution.

    Returns a VideoResult pointing at the finished MP4 inside workdir. Caller is
    responsible for moving it to the destination folder.
    """
    from yt_dlp import YoutubeDL  # lazy: keeps app startup fast

    tmp = workdir or Path(tempfile.mkdtemp(prefix="ytmp4_"))
    tmp.mkdir(parents=True, exist_ok=True)

    hook = _make_hook(progress, on_pct, "Samenvoegen naar MP4...")

    opts = {
        "format": _video_format(resolution),
        "outtmpl": str(tmp / "%(id)s.%(ext)s"),
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        **({"ffmpeg_location": str(_FFMPEG_LOCATION.parent)} if _FFMPEG_LOCATION else {}),
        **(cookies or {}),
        "progress_hooks": [hook],
    }

    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)

    video_id = info["id"]
    mp4_path = tmp / f"{video_id}.mp4"
    if not mp4_path.exists():
        # Some sources won't remux to mp4 (e.g. already-mkv); fall back to whatever
        # single video file landed in the temp dir.
        candidates = [p for p in tmp.iterdir() if p.is_file()]
        if not candidates:
            raise FileNotFoundError(f"Expected video not found: {mp4_path}")
        mp4_path = max(candidates, key=lambda p: p.stat().st_size)

    title = info.get("title") or video_id
    return VideoResult(path=mp4_path, title=title)
