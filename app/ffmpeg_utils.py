"""Utilitas ffmpeg / ffprobe.

Semua pemotongan dilakukan ffmpeg, modul ini hanya:
- mencari binary ffmpeg/ffprobe
- membaca durasi file
- mendeteksi jeda sunyi (silencedetect)
- parsing timestamp yang diketik user
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path


def no_window_kwargs() -> dict:
    """Kwargs supaya ffmpeg/ffprobe tidak membuka jendela console hitam
    di Windows. Tanpa ini, setiap kali export (dan deteksi) muncul kotak
    hitam `...\\Temp\\_MEI...\\ffmpeg.EXE` di atas aplikasi.

    Di Linux/macOS tidak ada efek, jadi aman dipakai di semua subprocess
    ffmpeg/ffprobe di proyek ini.
    """
    if sys.platform != "win32":
        return {}
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = subprocess.SW_HIDE
    return {
        "startupinfo": startupinfo,
        "creationflags": subprocess.CREATE_NO_WINDOW,
    }


def find_ffmpeg() -> str:
    """Cari ffmpeg: pertama di folder bundled, lalu di PATH."""
    candidates = [
        Path(__file__).resolve().parent.parent / "ffmpeg" / "bin" / "ffmpeg.exe",
        Path(__file__).resolve().parent.parent / "ffmpeg" / "bin" / "ffmpeg",
        Path(__file__).resolve().parent / "ffmpeg.exe",
    ]
    for cand in candidates:
        if cand.exists():
            return str(cand)
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise FileNotFoundError(
        "ffmpeg tidak ditemukan. Install ffmpeg dan pastikan ada di PATH, "
        "atau letakkan ffmpeg.exe di folder ffmpeg/bin/."
    )


def find_ffprobe() -> str:
    candidates = [
        Path(__file__).resolve().parent.parent / "ffmpeg" / "bin" / "ffprobe.exe",
        Path(__file__).resolve().parent.parent / "ffmpeg" / "bin" / "ffprobe",
    ]
    for cand in candidates:
        if cand.exists():
            return str(cand)
    found = shutil.which("ffprobe")
    if found:
        return found
    # Fallback: ffprobe biasanya satu paket dengan ffmpeg
    return "ffprobe"


def find_ffplay() -> str:
    """Cari ffplay (untuk preview audio), sama seperti find_ffmpeg."""
    candidates = [
        Path(__file__).resolve().parent.parent / "ffmpeg" / "bin" / "ffplay.exe",
        Path(__file__).resolve().parent.parent / "ffmpeg" / "bin" / "ffplay",
        Path(__file__).resolve().parent / "ffplay.exe",
    ]
    for cand in candidates:
        if cand.exists():
            return str(cand)
    found = shutil.which("ffplay")
    if found:
        return found
    raise FileNotFoundError(
        "ffplay tidak ditemukan. ffplay ikut dibundel di dalam exe, "
        "coba download ulang versi terbaru."
    )


def build_preview_command(
    ffplay: str, path: str | Path, start: float, seconds: float = 15.0,
) -> list[str]:
    """Perintah ffplay untuk memutar cuplikan lagu: mulai di `start`,
    main selama `seconds` detik, tanpa jendela video."""
    return [
        ffplay, "-nodisp", "-autoexit",
        "-ss", f"{float(start):.3f}", "-t", f"{float(seconds):.3f}",
        str(path),
    ]


def check_ffmpeg_available() -> tuple[bool, str]:
    try:
        ffmpeg = find_ffmpeg()
        out = subprocess.run(
            [ffmpeg, "-version"], capture_output=True, text=True, timeout=10,
            **no_window_kwargs(),
        )
        first_line = (out.stdout or "").splitlines()[0] if out.stdout else ffmpeg
        return True, first_line
    except Exception as exc:  # noqa: BLE001 - tampilkan apa adanya ke user
        return False, str(exc)


def get_duration(path: str | Path) -> float:
    """Durasi file audio dalam detik, via ffprobe."""
    return get_audio_info(path)["duration"]


def get_audio_info(path: str | Path) -> dict:
    """Metadata file audio via ffprobe, untuk halaman 1 wizard.

    Returns dict dengan kunci: duration, format_name, codec, bitrate_kbps,
    sample_rate_hz, channels, title, artist, album (judul/artis/album bisa
    kosong kalau file tidak punya tag metadata).
    """
    ffprobe = find_ffprobe()
    cmd = [
        ffprobe, "-v", "quiet", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ]
    result = subprocess.run(
        cmd, capture_output=True, text=True, timeout=60, **no_window_kwargs()
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe gagal membaca file: {result.stderr.strip()}")
    data = json.loads(result.stdout)
    fmt = data.get("format", {})
    tags = fmt.get("tags", {}) or {}
    # Normalisasi kunci tag: ffprobe bisa pakai "title" atau "TITLE".
    lower_tags = {str(k).lower(): v for k, v in tags.items()}
    stream = next(
        (s for s in data.get("streams", []) if s.get("codec_type") == "audio"),
        data.get("streams", [{}])[0] if data.get("streams") else {},
    )
    bitrate = fmt.get("bit_rate")
    return {
        "duration": float(fmt.get("duration", 0) or 0),
        "format_name": fmt.get("format_name", "-"),
        "codec": stream.get("codec_name", "-"),
        "bitrate_kbps": int(int(bitrate) // 1000) if bitrate else 0,
        "sample_rate_hz": int(stream.get("sample_rate", 0) or 0),
        "channels": int(stream.get("channels", 0) or 0),
        "title": lower_tags.get("title", ""),
        "artist": lower_tags.get("artist", ""),
        "album": lower_tags.get("album", ""),
    }


_SILENCE_START = re.compile(r"silence_start:\s*([0-9.]+)")
_SILENCE_END = re.compile(r"silence_end:\s*([0-9.]+)")


def detect_silences(
    path: str | Path,
    noise_db: float = -35.0,
    min_duration: float = 1.0,
) -> list[tuple[float, float]]:
    """Deteksi jeda sunyi dengan ffmpeg silencedetect.

    Returns: list (silence_start, silence_end) yang durasinya >= min_duration.
    noise_db makin kecil (misal -45) makin sensitif, makin besar (-25)
    makin ketat, hanya jeda yang benar-benar hening.
    """
    ffmpeg = find_ffmpeg()
    cmd = [
        ffmpeg, "-i", str(path),
        "-af", f"silencedetect=noise={noise_db}dB:d={min_duration}",
        "-f", "null", "-",
    ]
    result = subprocess.run(
        cmd, capture_output=True, text=True, timeout=3600, **no_window_kwargs()
    )
    output = result.stderr or ""

    silences: list[tuple[float, float]] = []
    current_start: float | None = None
    for line in output.splitlines():
        start_match = _SILENCE_START.search(line)
        if start_match:
            current_start = float(start_match.group(1))
            continue
        end_match = _SILENCE_END.search(line)
        if end_match and current_start is not None:
            end = float(end_match.group(1))
            if end - current_start >= min_duration:
                silences.append((current_start, end))
            current_start = None
    # Silence di akhir file kadang tidak ada silence_end, abaikan saja.
    return silences


def parse_timestamp(value: str) -> float:
    """Terima '90', '1:30', '01:02:30' -> detik (float)."""
    value = value.strip()
    if not value:
        raise ValueError("Timestamp kosong")
    if ":" not in value:
        return float(value)
    parts = [float(p) for p in value.split(":")]
    if len(parts) == 2:
        minutes, seconds = parts
        return minutes * 60 + seconds
    if len(parts) == 3:
        hours, minutes, seconds = parts
        return hours * 3600 + minutes * 60 + seconds
    raise ValueError(f"Format waktu tidak dikenal: {value!r}")


def parse_timestamp_list(text: str) -> list[float]:
    """Satu timestamp per baris, baris kosong dan baris # diabaikan."""
    result: list[float] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        # Izinkan format '00:00 - Judul Lagu' : ambil bagian sebelum '-'
        if " - " in line:
            line = line.split(" - ", 1)[0].strip()
        result.append(parse_timestamp(line))
    return sorted(set(result))


def format_time(seconds: float) -> str:
    """Detik -> 'MM:SS' atau 'HH:MM:SS' kalau >= 1 jam."""
    seconds = max(0.0, float(seconds))
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"
