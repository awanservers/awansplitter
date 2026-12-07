"""Tes modul YouTube: validasi URL dan penolakan link bukan YouTube.

Tidak ada akses jaringan di tes ini: download sungguhan hanya terjadi
di aplikasi, bukan di pytest.
"""
import pytest

from app.youtube import download_audio, is_youtube_url


def test_is_youtube_url_ok():
    assert is_youtube_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert is_youtube_url("https://youtu.be/dQw4w9WgXcQ")
    assert is_youtube_url("https://music.youtube.com/watch?v=dQw4w9WgXcQ")
    assert is_youtube_url("https://www.youtube.com/shorts/dQw4w9WgXcQ")
    assert is_youtube_url("  https://www.youtube.com/watch?v=dQw4w9WgXcQ  ")


def test_is_youtube_url_rejected():
    assert not is_youtube_url("https://www.google.com/")
    assert not is_youtube_url("https://www.youtube.com/")
    assert not is_youtube_url("https://www.youtube.com/playlist?list=PL123")
    assert not is_youtube_url("bukan link")
    assert not is_youtube_url("")


def test_download_audio_rejects_non_youtube_url(tmp_path):
    with pytest.raises(ValueError, match="bukan link video YouTube"):
        download_audio("https://www.google.com/", tmp_path)
