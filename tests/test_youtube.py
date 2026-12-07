"""Tes modul YouTube: validasi URL dan penolakan link bukan YouTube.

Tidak ada akses jaringan di tes ini: download sungguhan hanya terjadi
di aplikasi, bukan di pytest.
"""
import pytest

from app.youtube import (
    clean_downloads,
    cleanup_part_files,
    default_download_dir,
    download_audio,
    is_youtube_url,
)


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


def test_cleanup_part_files_hapus_sisa_gagal(tmp_path):
    (tmp_path / "mix.mp3").write_bytes(b"x" * 100)
    (tmp_path / "mix.mp3.part").write_bytes(b"x" * 50)
    (tmp_path / "mix.webm.ytdl").write_bytes(b"x")
    (tmp_path / "mix.mp3.part-Frag1").write_bytes(b"x")
    removed = cleanup_part_files(tmp_path)
    assert len(removed) == 3
    assert (tmp_path / "mix.mp3").exists()
    assert not (tmp_path / "mix.mp3.part").exists()
    assert not (tmp_path / "mix.webm.ytdl").exists()


def test_clean_downloads_hapus_semua_dan_hitung_bytes(tmp_path):
    (tmp_path / "a.mp3").write_bytes(b"x" * 1000)
    (tmp_path / "b.mp3").write_bytes(b"x" * 500)
    count, freed = clean_downloads(tmp_path)
    assert count == 2
    assert freed == 1500
    assert list(tmp_path.iterdir()) == []


def test_default_download_dir():
    d = default_download_dir()
    assert d.name == "Downloads"
    assert d.parent.name == "AudioSplitter"
