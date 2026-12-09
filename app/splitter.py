"""Logika pemotongan: dari durasi + jeda/timestamp -> daftar segmen -> export."""
from __future__ import annotations

import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .ffmpeg_utils import find_ffmpeg, format_time, get_duration, no_window_kwargs


@dataclass
class Segment:
    index: int  # 1-based
    start: float
    end: float
    name: str = ""

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)

    @property
    def label(self) -> str:
        return self.name or f"Lagu {self.index}"

    def display_name(self) -> str:
        return f"{self.index:02d} - {self.label}"


def _make_segments(boundaries: list[float], duration: float) -> list[Segment]:
    """boundaries = titik potong di antara 0 dan durasi."""
    points = [0.0] + sorted(p for p in boundaries if 0 < p < duration) + [duration]
    segments: list[Segment] = []
    for i in range(len(points) - 1):
        segments.append(Segment(index=i + 1, start=points[i], end=points[i + 1]))
    return segments


def segments_from_cut_points(
    duration: float,
    cut_points: list[float],
    min_track_length: float = 30.0,
) -> list[Segment]:
    """Potong di titik-titik yang diberikan (lembah volume, dll).

    Titik yang terlalu dekat dengan potongan sebelumnya, atau yang akan
    menghasilkan lagu lebih pendek dari min_track_length, dilewati.
    """
    boundaries: list[float] = []
    last_cut = 0.0
    for cut in sorted(cut_points):
        if cut - last_cut < min_track_length:
            continue
        if duration - cut < min_track_length:
            continue
        boundaries.append(cut)
        last_cut = cut
    return _make_segments(boundaries, duration)


def resplit_segment(
    segments: list[Segment],
    index: int,
    cut_points: list[float],
    min_track_length: float = 30.0,
) -> list[Segment]:
    """Pecah ulang satu segmen jadi beberapa sub-segmen.

    `index` 0-based, `cut_points` waktu potong absolut (detik). Titik
    yang di luar segmen atau terlalu dekat dengan ujungnya dilewati.
    Kalau tidak ada potongan baru yang valid, daftar asli dikembalikan
    apa adanya (objek yang sama). Kalau berhasil, daftar baru dikembalikan
    dengan nomor lagu diurutkan ulang dari awal; nama yang sudah diedit
    user tetap dipertahankan, sub-segmen baru memakai nama default.
    """
    seg = segments[index]
    inner = [c - seg.start for c in cut_points if seg.start < c < seg.end]
    subs = segments_from_cut_points(seg.duration, inner, min_track_length)
    if len(subs) <= 1:
        return segments
    new_subs = [
        Segment(index=0, start=s.start + seg.start, end=s.end + seg.start)
        for s in subs
    ]
    merged = segments[:index] + new_subs + segments[index + 1:]
    for i, s in enumerate(merged, start=1):
        s.index = i
    return merged


def segments_from_silences(
    duration: float,
    silences: list[tuple[float, float]],
    min_track_length: float = 30.0,
) -> list[Segment]:
    """Potong di tengah setiap jeda sunyi.

    Jeda yang terlalu dekat dengan awal/akhir, atau yang akan menghasilkan
    lagu lebih pendek dari min_track_length, dilewati. Ini mencegah satu
    lagu terpecah jadi potongan kecil karena ada jeda di tengah lagu.
    """
    # Titik potong = tengah jeda
    return segments_from_cut_points(
        duration, [(s + e) / 2 for s, e in silences], min_track_length
    )


def segments_from_timestamps(
    duration: float, timestamps: list[float]
) -> list[Segment]:
    """Potong persis di timestamp yang diberikan user."""
    return _make_segments([t for t in timestamps if 0 < t < duration], duration)


def segments_equal(
    duration: float, count: int | None = None, minutes_per_part: float | None = None
) -> list[Segment]:
    """Bagi rata: berdasarkan jumlah bagian, atau durasi tiap bagian."""
    if count is not None:
        if count < 2:
            raise ValueError("Jumlah bagian minimal 2")
        step = duration / count
        boundaries = [step * i for i in range(1, count)]
    elif minutes_per_part is not None:
        step = minutes_per_part * 60
        if step <= 0:
            raise ValueError("Durasi per bagian harus > 0")
        boundaries = []
        t = step
        while t < duration:
            boundaries.append(t)
            t += step
    else:
        raise ValueError("Isi count atau minutes_per_part")
    return _make_segments(boundaries, duration)


def segments_whole(duration: float, name: str = "") -> list[Segment]:
    """Mode tanpa potong: seluruh file jadi satu segmen utuh.

    Dipakai untuk lagu yang didownload/dipilih dan mau disimpan apa
    adanya, tanpa dipotong. Export-nya menyalin file (lihat
    `copy_whole` di export_segment), bukan re-encode.
    """
    return [Segment(index=1, start=0.0, end=duration, name=name)]


def _safe_filename(name: str) -> str:
    bad = '<>:"/\\|?*'
    cleaned = "".join("_" if c in bad else c for c in name).strip()
    return cleaned or "Lagu"


def _run_cancellable(
    cmd: list[str],
    stop_check: Callable[[], bool] | None = None,
) -> tuple[int, str]:
    """Jalankan perintah, bisa dibatalkan lewat `stop_check`.

    Mengembalikan (returncode, ekor stderr). Kalau stop_check
    mengembalikan True, proses dimatikan dan
    RuntimeError("Export dibatalkan") dilempar.

    stderr WAJIB dibaca terus selama proses jalan (di thread terpisah).
    ffmpeg menulis status ke stderr tanpa henti; kalau pipe-nya tidak
    dikuras, buffer pipe penuh, ffmpeg berhenti menulis dan tidak
    pernah selesai, sementara kita menunggu selamanya di poll loop.
    Itulah bug "export stuck di 20%" v0.3.9/v0.3.10: poll loop lama
    tidak pernah membaca stderr sampai proses selesai.
    """
    proc = subprocess.Popen(
        cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE, text=True, **no_window_kwargs(),
    )
    tail: list[str] = []
    tail_len = 0

    def _drain_stderr() -> None:
        nonlocal tail_len
        assert proc.stderr is not None
        for chunk in proc.stderr:
            tail.append(chunk)
            tail_len += len(chunk)
            # Simpan ekornya saja (untuk pesan error), buang yang lama.
            while tail_len > 65536 and len(tail) > 1:
                tail_len -= len(tail.pop(0))

    drainer = threading.Thread(target=_drain_stderr, daemon=True)
    drainer.start()
    try:
        while proc.poll() is None:
            if stop_check is not None and stop_check():
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
                raise RuntimeError("Export dibatalkan")
            time.sleep(0.05)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
    drainer.join(timeout=5)
    return proc.returncode, "".join(tail)


def export_segment(
    input_path: str | Path,
    segment: Segment,
    output_dir: str | Path,
    output_format: str = "mp3",
    bitrate: str = "192k",
    stop_check: Callable[[], bool] | None = None,
    copy_whole: bool = False,
) -> Path:
    """Export satu segmen. Re-encode supaya titik potong akurat per detik.

    -ss ditaruh SETELAH -i (bukan sebelum) supaya akurat, dengan biaya
    proses sedikit lebih lama. Untuk mix 2 jam ini sepadan.

    `stop_check` dipanggil berkala selama ffmpeg jalan; kalau mengembalikan
    True, ffmpeg dimatikan dan RuntimeError("Export dibatalkan") dilempar.
    Tanpa ini, menutup aplikasi saat export jalan akan meninggalkan ffmpeg
    yang terus berjalan sendiri di belakang (CPU 100%).

    `copy_whole` (mode tanpa potong): file disalin apa adanya, tanpa
    re-encode, nama + ekstensi asli dipertahankan (nama boleh diedit
    user di halaman 3). Kualitas persis sama seperti file sumber.
    """
    input_path = Path(input_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if copy_whole:
        if stop_check is not None and stop_check():
            raise RuntimeError("Export dibatalkan")
        suffix = input_path.suffix or ".mp3"
        stem = segment.label
        if stem.lower().endswith(suffix.lower()):
            stem = stem[: -len(suffix)]
        output_path = output_dir / f"{_safe_filename(stem)}{suffix}"
        # Folder output = folder sumber dan nama sama: file sudah di
        # tempatnya, tidak perlu (dan tidak boleh) menyalin ke diri sendiri.
        try:
            same_file = output_path.resolve() == input_path.resolve()
        except OSError:
            same_file = False
        if not same_file:
            shutil.copyfile(input_path, output_path)
        return output_path

    ffmpeg = find_ffmpeg()
    ext = output_format.lower().lstrip(".")
    filename = f"{segment.display_name()}.{ext}"
    output_path = output_dir / _safe_filename(filename)

    if ext == "mp3":
        codec_args = ["-c:a", "libmp3lame", "-b:a", bitrate]
    elif ext == "wav":
        codec_args = ["-c:a", "pcm_s16le"]
    elif ext in ("flac", "m4a", "ogg"):
        codec_args = ["-c:a", "flac" if ext == "flac" else "aac" if ext == "m4a" else "libvorbis"]
    else:
        codec_args = ["-c:a", "libmp3lame", "-b:a", bitrate]
        output_path = output_path.with_suffix(".mp3")

    cmd = [
        ffmpeg, "-y", "-nostats", "-i", str(input_path),
        "-ss", f"{segment.start:.3f}", "-to", f"{segment.end:.3f}",
        *codec_args,
        str(output_path),
    ]
    returncode, stderr = _run_cancellable(cmd, stop_check=stop_check)
    if returncode != 0:
        raise RuntimeError(
            f"Gagal export {segment.display_name()}: {stderr[-500:]}"
        )
    return output_path


def export_all(
    input_path: str | Path,
    segments: list[Segment],
    output_dir: str | Path,
    output_format: str = "mp3",
    bitrate: str = "192k",
    on_progress: Callable[[int, int, Segment, Path], None] | None = None,
    stop_check: Callable[[], bool] | None = None,
    copy_whole: bool = False,
) -> list[Path]:
    results: list[Path] = []
    for i, seg in enumerate(segments, start=1):
        if stop_check is not None and stop_check():
            raise RuntimeError("Export dibatalkan")
        out = export_segment(
            input_path, seg, output_dir, output_format, bitrate,
            stop_check=stop_check, copy_whole=copy_whole,
        )
        results.append(out)
        if on_progress:
            on_progress(i, len(segments), seg, out)
    return results


def describe_segments(segments: list[Segment]) -> str:
    lines = []
    for seg in segments:
        lines.append(
            f"{seg.index:02d}. {format_time(seg.start)} - {format_time(seg.end)} "
            f"({format_time(seg.duration)})  {seg.label}"
        )
    return "\n".join(lines)
