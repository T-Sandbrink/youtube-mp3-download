"""Offline unit tests for the pure (no network / no ffmpeg) helpers."""
import tempfile
from pathlib import Path

import pytest

import config
import history
import settings as settings_mod
from downloader import _clean_title, _split_artist_title, _video_format
from folder_import import _filename_artist_title
from library import _safe_filename, add_video_to_target
from youtube_search import _has_playlist, is_youtube_url


# ----- downloader._clean_title ----------------------------------------------

@pytest.mark.parametrize("raw, expected", [
    ("Song (Official Video)", "Song"),
    ("Song (Official Music Video)", "Song"),
    ("Artist - Song [Official Audio]", "Artist - Song"),
    ("Song (Lyrics)", "Song"),
    ("Song (HD)", "Song"),
    ("Song | Official Music Video", "Song"),
    ("Plain Title", "Plain Title"),
    ("  - Song -  ", "Song"),
])
def test_clean_title(raw, expected):
    assert _clean_title(raw) == expected


# ----- downloader._split_artist_title ---------------------------------------

def test_split_on_dash():
    assert _split_artist_title("Artist - Song", "Chan") == ("Artist", "Song")


def test_split_on_en_dash():
    assert _split_artist_title("Artist – Song", "Chan") == ("Artist", "Song")


def test_split_falls_back_to_channel_and_strips_vevo():
    assert _split_artist_title("Just A Song", "ArtistVEVO") == ("Artist", "Just A Song")


def test_split_unknown_artist_when_no_channel():
    assert _split_artist_title("Just A Song", "") == ("Unknown Artist", "Just A Song")


def test_split_strips_cruft_before_splitting():
    assert _split_artist_title("Artist - Song (Official Video)", "Chan") == ("Artist", "Song")


# ----- library._safe_filename -----------------------------------------------

def test_safe_filename_basic():
    assert _safe_filename("Artist", "Song") == "Artist - Song.mp3"


def test_safe_filename_sanitizes_invalid_chars():
    assert _safe_filename("AC/DC", "Song?") == "AC_DC - Song_.mp3"


def test_safe_filename_keeps_extension_when_truncating():
    name = _safe_filename("A", "x" * 500)
    assert name.endswith(".mp3")
    assert len(name) == 240


# ----- folder_import._filename_artist_title ---------------------------------

def test_filename_strips_leading_track_number():
    assert _filename_artist_title("01 - Artist - Song") == ("Artist", "Song")


def test_filename_track_number_then_title_only():
    assert _filename_artist_title("1. Track Name") == (None, "Track Name")


def test_filename_no_separator():
    assert _filename_artist_title("Just A Title") == (None, "Just A Title")


# ----- youtube_search.is_youtube_url ----------------------------------------

@pytest.mark.parametrize("url", [
    "https://www.youtube.com/watch?v=abc",
    "https://youtu.be/abc",
    "https://music.youtube.com/watch?v=abc",
    "http://m.youtube.com/watch?v=abc",
])
def test_is_youtube_url_true(url):
    assert is_youtube_url(url) is True


@pytest.mark.parametrize("url", [
    "https://vimeo.com/123",
    "ftp://youtube.com/watch?v=abc",
    "not a url",
    "",
])
def test_is_youtube_url_false(url):
    assert is_youtube_url(url) is False


# ----- youtube_search._has_playlist -----------------------------------------

def test_has_playlist_true():
    assert _has_playlist("https://www.youtube.com/watch?v=x&list=PL123") is True


def test_has_playlist_excludes_radio_mix():
    assert _has_playlist("https://www.youtube.com/watch?v=x&list=RD123") is False


def test_has_playlist_false_without_list():
    assert _has_playlist("https://www.youtube.com/watch?v=x") is False


# ----- downloader._video_format ---------------------------------------------

def test_video_format_best():
    assert _video_format("best") == "bestvideo+bestaudio/best"


@pytest.mark.parametrize("res", ["2160", "1440", "1080", "720", "480"])
def test_video_format_capped(res):
    fmt = _video_format(res)
    assert f"height<={res}" in fmt
    assert fmt.endswith("/best")


# ----- library.add_video_to_target ------------------------------------------

def test_add_video_to_target_names_after_title_and_keeps_ext():
    src_dir = Path(tempfile.mkdtemp())
    dst_dir = Path(tempfile.mkdtemp())
    src = src_dir / "abc123.mp4"
    src.write_bytes(b"x")
    landed = add_video_to_target(src, 'My Video: "Best"/Take', dst_dir)
    assert landed.parent == dst_dir
    assert landed.suffix == ".mp4"
    assert ":" not in landed.name and "/" not in landed.stem


def test_add_video_to_target_dedupes():
    src_dir = Path(tempfile.mkdtemp())
    dst_dir = Path(tempfile.mkdtemp())
    for _ in range(2):
        s = src_dir / f"{_}.mp4"
        s.write_bytes(b"x")
        add_video_to_target(s, "Same Title", dst_dir)
    names = sorted(p.name for p in dst_dir.glob("*.mp4"))
    assert names == ["Same Title (2).mp4", "Same Title.mp4"]


# ----- history audio/video namespacing --------------------------------------

def test_history_audio_and_video_are_independent(tmp_path, monkeypatch):
    hist_file = tmp_path / "history.json"
    monkeypatch.setattr(config, "APP_STATE_DIR", tmp_path)
    monkeypatch.setattr(history, "HISTORY_FILE", hist_file)
    monkeypatch.setattr(history, "APP_STATE_DIR", tmp_path)

    history.mark_done("VID1", "T", "A")  # audio (default kind)
    assert history.is_known("VID1") is True
    assert history.is_known("VID1", kind="video") is False

    history.mark_done("VID1", "T", "", kind="video")
    assert history.is_known("VID1", kind="video") is True


# ----- settings.clamp_search_results ----------------------------------------

@pytest.mark.parametrize("value, expected", [
    (10, 10),
    (0, settings_mod.MIN_SEARCH_RESULTS),
    (-5, settings_mod.MIN_SEARCH_RESULTS),
    (999, settings_mod.MAX_SEARCH_RESULTS),
    ("7", 7),
    ("junk", config.SEARCH_RESULTS),
    (None, config.SEARCH_RESULTS),
])
def test_clamp_search_results(value, expected):
    assert settings_mod.clamp_search_results(value) == expected


# ----- settings.cookie_opts -------------------------------------------------

def test_cookie_opts_none_is_empty():
    s = settings_mod.Settings(cookie_source="none")
    assert settings_mod.cookie_opts(s) == {}


def test_cookie_opts_browser():
    s = settings_mod.Settings(cookie_source="browser", cookie_browser="chrome")
    assert settings_mod.cookie_opts(s) == {"cookiesfrombrowser": ("chrome",)}


def test_cookie_opts_file():
    s = settings_mod.Settings(cookie_source="file", cookie_file="C:/cookies.txt")
    assert settings_mod.cookie_opts(s) == {"cookiefile": "C:/cookies.txt"}


def test_cookie_opts_file_empty_path_disabled():
    s = settings_mod.Settings(cookie_source="file", cookie_file="")
    assert settings_mod.cookie_opts(s) == {}
