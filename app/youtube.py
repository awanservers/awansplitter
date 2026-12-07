"""Download audio dari YouTube pakai yt-dlp, lalu konversi ke MP3 via ffmpeg.

Dipakai di halaman 1 sebagai pilihan kedua selain ambil file dari PC:
user tempel link video YouTube, yt-dlp download audio terbaiknya, ffmpeg
yang sudah dibundel mengubahnya jadi MP3 192 kbps, lalu file itu langsung
masuk ke wizard seperti file dari PC.

Catatan jujur: download dari YouTube melanggar aturan YouTube, jadi fitur
ini sebaiknya dipakai untuk video milik sendiri atau konten yang memang
boleh di-download. yt-dlp juga bisa gagal kalau video dibatasi umur /
wilayah, atau kalau YouTube berubah dan yt-dlp belum di-update.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Callable

from .ffmpeg_utils import find_ffmpeg

_YOUTUBE_RE = re.compile(
    r"^https?://(www\.|music\.|m\.)?"
    r"(youtube\.com/(watch(\?|/|$)|shorts/|live/|embed/|v/)|youtu\.be/)"
)


def is_youtube_url(url: str) -> bool:
    """Cek apakah `url` terlihat seperti link video YouTube."""
    return bool(_YOUTUBE_RE.match(url.strip()))


def default_download_dir() -> Path:
    """Folder tempat MP3 hasil download YouTube disimpan."""
    return Path.home() / "Music" / "AudioSplitter" / "Downloads"


# Pola file sisa download yang gagal / terputus. File-file ini bukan
# hasil download yang utuh, jadi aman dihapus kapan saja.
_PART_PATTERNS = ("*.part", "*.part-Frag*", "*.ytdl", "*.temp")


def cleanup_part_files(out_dir: str | Path) -> list[Path]:
    """Hapus sisa file download yang gagal/terputus di `out_dir`.

    Mengembalikan daftar file yang dihapus. File MP3 yang sudah jadi
    tidak disentuh.
    """
    removed: list[Path] = []
    out_dir = Path(out_dir)
    if not out_dir.is_dir():
        return removed
    for pattern in _PART_PATTERNS:
        for path in out_dir.glob(pattern):
            try:
                path.unlink()
                removed.append(path)
            except OSError:
                pass
    return removed


def clean_downloads(out_dir: str | Path) -> tuple[int, int]:
    """Hapus semua file di folder download, kembalikan (jumlah, byte)."""
    out_dir = Path(out_dir)
    count = 0
    freed = 0
    if not out_dir.is_dir():
        return count, freed
    for path in out_dir.iterdir():
        if not path.is_file():
            continue
        try:
            freed += path.stat().st_size
            path.unlink()
            count += 1
        except OSError:
            pass
    return count, freed


def download_audio(
    url: str,
    out_dir: str | Path,
    progress_callback: Callable[[float, str], None] | None = None,
) -> Path:
    """Download audio dari `url` sebagai MP3 192 kbps ke `out_dir`.

    Mengembalikan path file MP3 hasil download. `progress_callback`
    dipanggil dengan (persen 0-100, status) selama download berjalan.
    """
    import yt_dlp

    url = url.strip()
    if not is_youtube_url(url):
        raise ValueError(
            "Link bukan link video YouTube. Contoh: "
            "https://www.youtube.com/watch?v=..."
        )
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    # Bersihkan dulu sisa download gagal sebelumnya, supaya tidak numpuk.
    cleanup_part_files(out_dir)

    downloaded: list[Path] = []

    def hook(d: dict) -> None:
        if progress_callback is None:
            return
        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            done = d.get("downloaded_bytes") or 0
            pct = (done / total * 100) if total else 0.0
            progress_callback(min(100.0, pct), "Mengunduh dari YouTube...")
        elif status == "finished":
            downloaded.append(Path(d["filename"]))
            progress_callback(100.0, "Mengubah ke MP3...")

    try:
        ffmpeg_path = find_ffmpeg()
    except FileNotFoundError:
        ffmpeg_path = None
    opts: dict = {
        "format": "bestaudio/best",
        "outtmpl": str(out_dir / "%(title)s.%(ext)s"),
        "postprocessors": [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }],
        "progress_hooks": [hook],
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
    }
    if ffmpeg_path is not None:
        opts["ffmpeg_location"] = str(Path(ffmpeg_path).parent)

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    except Exception:
        # Download gagal/terputus: jangan tinggalkan file .part.
        cleanup_part_files(out_dir)
        raise

    if downloaded:
        mp3 = downloaded[0].with_suffix(".mp3")
        if mp3.exists():
            return mp3
    # Fallback: MP3 terbaru di folder download.
    mp3s = sorted(out_dir.glob("*.mp3"), key=lambda p: p.stat().st_mtime)
    if mp3s:
        return mp3s[-1]
    raise RuntimeError("Download selesai tapi file MP3 tidak ditemukan.")
