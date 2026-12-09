"""Tes logika tanpa GUI. Jalankan: python -m pytest tests/ -v
Tes integrasi ffmpeg (butuh ffmpeg terinstall) ditandai, lewati dengan -m 'not ffmpeg'.
"""
import subprocess

import pytest

from app.ffmpeg_utils import (
    build_preview_command,
    detect_volume_valleys,
    find_ffmpeg,
    format_time,
    get_audio_info,
    get_duration,
    get_rms_series,
    parse_timestamp,
    parse_timestamp_list,
)
from app.splitter import (
    Segment,
    _run_cancellable,
    export_all,
    resplit_segment,
    segments_equal,
    segments_from_cut_points,
    segments_from_silences,
    segments_from_timestamps,
    segments_whole,
)


def test_parse_timestamp():
    assert parse_timestamp("90") == 90
    assert parse_timestamp("1:30") == 90
    assert parse_timestamp("01:02:30") == 3750


def test_parse_timestamp_list():
    text = "00:00\n04:32\n08:15 - Judul Lagu\n# komentar\n"
    assert parse_timestamp_list(text) == [0.0, 272.0, 495.0]


def test_format_time():
    assert format_time(90) == "01:30"
    assert format_time(3750) == "01:02:30"


def test_segments_from_silences():
    # Mix 600 detik, jeda di 100-102 dan 300-303 detik
    segs = segments_from_silences(600, [(100, 102), (300, 303)], min_track_length=30)
    assert len(segs) == 3
    assert segs[0].start == 0 and segs[0].end == 101
    assert segs[1].start == 101 and segs[1].end == 301.5
    assert segs[2].start == 301.5 and segs[2].end == 600


def test_segments_from_silences_skips_short_tracks():
    # Jeda terlalu dekat, harus dilewati supaya tidak jadi lagu 5 detik
    segs = segments_from_silences(600, [(10, 12), (300, 302)], min_track_length=30)
    assert len(segs) == 2


def test_segments_equal():
    segs = segments_equal(600, count=3)
    assert len(segs) == 3
    assert segs[0].duration == pytest.approx(200)


@pytest.mark.ffmpeg
def test_get_audio_info(tmp_path):
    if subprocess.run(["which", "ffmpeg"], capture_output=True).returncode != 0:
        pytest.skip("ffmpeg tidak tersedia di mesin ini")
    out = tmp_path / "tone.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=2", str(out)],
        check=True, capture_output=True,
    )
    info = get_audio_info(out)
    assert info["duration"] == pytest.approx(2.0, abs=0.1)
    assert info["sample_rate_hz"] > 0
    assert info["channels"] >= 1


@pytest.mark.ffmpeg
def test_detect_silences_integration(tmp_path):
    """Buat file test: nada 3 detik, sunyi 1,5 detik, nada 3 detik, lalu deteksi."""
    if subprocess.run(["which", "ffmpeg"], capture_output=True).returncode != 0:
        pytest.skip("ffmpeg tidak tersedia di mesin ini")
    out = tmp_path / "test.wav"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo:duration=1.5",
            "-f", "lavfi", "-i", "sine=frequency=880:duration=3",
            "-filter_complex",
            "[0:a][1:a][2:a]concat=n=3:v=0:a=1[out]",
            "-map", "[out]", str(out),
        ],
        check=True, capture_output=True,
    )
    from app.ffmpeg_utils import detect_silences, get_duration

    assert get_duration(out) == pytest.approx(7.5, abs=0.2)
    silences = detect_silences(out, noise_db=-35, min_duration=1.0)
    assert len(silences) == 1
    assert silences[0][0] == pytest.approx(3.0, abs=0.2)


def test_build_preview_command():
    cmd = build_preview_command("ffplay", "/tmp/mix.mp3", 225.0, 15.0)
    assert cmd[0] == "ffplay"
    assert "-nodisp" in cmd and "-autoexit" in cmd
    assert cmd[cmd.index("-ss") + 1] == "225.000"
    assert cmd[cmd.index("-t") + 1] == "15.000"
    assert cmd[-1] == "/tmp/mix.mp3"


def test_segments_from_cut_points():
    segs = segments_from_cut_points(600, [101, 301.5], min_track_length=30)
    assert len(segs) == 3
    assert segs[0].end == 101 and segs[1].end == 301.5 and segs[2].end == 600


def test_segments_from_cut_points_skips_short_tracks():
    # Potongan di 10 detik terlalu dekat dengan awal, di 590 terlalu dekat akhir
    segs = segments_from_cut_points(600, [10, 300, 590], min_track_length=30)
    assert len(segs) == 2
    assert segs[0].end == 300 and segs[1].end == 600


def _make_dip_wav(path):
    """WAV 7 detik: keras 3 detik, pelan 1 detik, keras 3 detik."""
    import math
    import wave

    rate = 8000
    frames = bytearray()
    for i in range(rate * 7):
        t = i / rate
        amp = 0.05 if 3.0 <= t < 4.0 else 0.9
        sample = int(amp * 32767 * math.sin(2 * math.pi * 440 * t))
        frames += sample.to_bytes(2, "little", signed=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))


def test_export_all_dibatalkan_sebelum_mulai(tmp_path):
    wav = tmp_path / "dip.wav"
    _make_dip_wav(wav)
    segments = segments_from_cut_points(7.0, [3.0], min_track_length=1.0)
    assert len(segments) == 2
    with pytest.raises(RuntimeError, match="dibatalkan"):
        export_all(wav, segments, tmp_path / "out", "mp3",
                   stop_check=lambda: True)


@pytest.mark.ffmpeg
def test_export_segment_dibatalkan_saat_ffmpeg_jalan(tmp_path):
    # stop_check baru True di panggilan ke-2 (setelah ffmpeg sempat jalan),
    # jadi yang diuji jalur terminate di dalam poll loop, bukan cuma cek
    # antar-segmen.
    wav = tmp_path / "dip.wav"
    _make_dip_wav(wav)
    calls = {"n": 0}

    def stop_check():
        calls["n"] += 1
        return calls["n"] >= 2

    segments = segments_from_cut_points(7.0, [3.0], min_track_length=1.0)
    with pytest.raises(RuntimeError, match="dibatalkan"):
        export_all(wav, segments, tmp_path / "out", "mp3",
                   stop_check=stop_check)
    assert calls["n"] >= 2


def test_resplit_segment():
    segs = [
        Segment(1, 0.0, 30.0),
        Segment(2, 30.0, 90.0, name="Favorit"),
        Segment(3, 90.0, 120.0),
    ]
    new = resplit_segment(segs, 1, [45.0, 60.0], min_track_length=10.0)
    assert len(new) == 5
    assert [(s.start, s.end) for s in new] == [
        (0.0, 30.0), (30.0, 45.0), (45.0, 60.0), (60.0, 90.0), (90.0, 120.0),
    ]
    assert [s.index for s in new] == [1, 2, 3, 4, 5]
    # Sub-segmen baru pakai nama default; nama custom segmen yang dipecah
    # ikut hilang karena barisnya diganti.
    assert new[1].name == "" and new[2].name == ""


def test_resplit_segment_tanpa_potongan_baru():
    segs = [Segment(1, 0.0, 30.0), Segment(2, 30.0, 60.0)]
    assert resplit_segment(segs, 0, [], min_track_length=10.0) is segs
    assert resplit_segment(segs, 0, [100.0], min_track_length=10.0) is segs
    # Titik terlalu dekat ujung (di bawah min durasi lagu) juga ditolak.
    assert resplit_segment(segs, 0, [25.0], min_track_length=10.0) is segs


def test_resplit_segment_hormati_min_durasi_lagu():
    # Potongan di 45 dan 60 detik ada, tapi min. lagu 120 detik -> tidak
    # jadi dipecah. Ini yang mencegah serpihan 30-60 detik di tombol ✂.
    segs = [Segment(1, 0.0, 30.0), Segment(2, 30.0, 90.0)]
    assert resplit_segment(segs, 1, [45.0, 60.0], min_track_length=120.0) is segs


@pytest.mark.ffmpeg
def test_detect_volume_valleys_rentang(tmp_path):
    wav = tmp_path / "dip.wav"
    _make_dip_wav(wav)
    # Lembah di 3-4 detik; batasi ke 1-6 detik, hasilnya harus absolut.
    valleys = detect_volume_valleys(
        wav, min_track_length=1.0, prominence_db=3.0, start=1.0, end=6.0,
    )
    assert len(valleys) == 1
    assert 2.5 <= valleys[0] <= 4.5
    # Rentang tanpa lembah -> kosong.
    assert detect_volume_valleys(
        wav, min_track_length=1.0, prominence_db=3.0, start=0.0, end=2.0,
    ) == []


def test_segments_whole():
    segs = segments_whole(215.0, name="Lagu Saya")
    assert len(segs) == 1
    assert (segs[0].start, segs[0].end) == (0.0, 215.0)
    assert segs[0].label == "Lagu Saya"


def test_export_tanpa_potong_salin_apa_adanya(tmp_path):
    src = tmp_path / "Lagu Saya.mp3"
    src.write_bytes(b"isi-audio-asli" * 1000)
    out_dir = tmp_path / "hasil"
    results = export_all(
        src, segments_whole(215.0, name="Lagu Saya"), out_dir,
        copy_whole=True,
    )
    assert len(results) == 1
    assert results[0].name == "Lagu Saya.mp3"
    assert results[0].read_bytes() == src.read_bytes()


def test_export_tanpa_potong_nama_diedit(tmp_path):
    src = tmp_path / "download-yt.mp3"
    src.write_bytes(b"x" * 500)
    out_dir = tmp_path / "hasil"
    results = export_all(
        src, segments_whole(200.0, name="Judul Baru"), out_dir,
        copy_whole=True,
    )
    assert results[0].name == "Judul Baru.mp3"
    assert results[0].read_bytes() == b"x" * 500


def test_export_tanpa_potong_folder_sama(tmp_path):
    # Folder output = folder sumber, nama sama: tidak error, file utuh.
    src = tmp_path / "Lagu Saya.mp3"
    src.write_bytes(b"tetap" * 100)
    results = export_all(
        src, segments_whole(215.0, name="Lagu Saya"), tmp_path,
        copy_whole=True,
    )
    assert results[0] == src
    assert src.read_bytes() == b"tetap" * 100


def test_run_cancellable_stderr_banjir_tidak_menggantung():
    """Regresi bug 'export stuck di 20%': proses yang menulis stderr
    sangat banyak (seperti ffmpeg export lagu panjang) tidak boleh
    menggantung karena pipe tidak dikuras."""
    import sys
    import threading

    cmd = [sys.executable, "-c",
           "import sys; sys.stderr.write('x' * 3_000_000); "
           "sys.stderr.write('SELESAI')"]
    hasil = {}

    def _jalan():
        hasil["rc"], hasil["err"] = _run_cancellable(cmd)

    t = threading.Thread(target=_jalan, daemon=True)
    t.start()
    t.join(timeout=20)
    assert not t.is_alive(), "_run_cancellable menggantung (deadlock pipe)"
    assert hasil["rc"] == 0
    assert hasil["err"].endswith("SELESAI")


def test_run_cancellable_bisa_dibatalkan():
    import sys
    import time

    mulai = time.monotonic()
    with pytest.raises(RuntimeError, match="dibatalkan"):
        _run_cancellable(
            [sys.executable, "-c", "import time; time.sleep(60)"],
            stop_check=lambda: time.monotonic() - mulai > 0.3,
        )
    assert time.monotonic() - mulai < 10


@pytest.mark.ffmpeg
def test_export_file_panjang(tmp_path):
    """Export dari file panjang (10 menit) harus selesai, tidak menggantung.

    Bug 'export stuck di 20%' (v0.3.9/v0.3.10) hanya muncul di file
    panjang: stderr ffmpeg menumpuk sampai pipe penuh. Tes file pendek
    tidak akan pernah menangkapnya, jadi tes ini sengaja memakai file
    10 menit dan segmen di awal/tengah/akhir. Guard timeout supaya
    regresi gagal sebagai tes, bukan menggantungkan CI selamanya.
    """
    import threading

    src = tmp_path / "mix-panjang.wav"
    subprocess.run(
        [find_ffmpeg(), "-y", "-f", "lavfi",
         "-i", "sine=frequency=440:sample_rate=8000",
         "-t", "600", "-ac", "1", str(src)],
        check=True, capture_output=True,
    )
    segments = [
        Segment(1, 0.0, 60.0),
        Segment(2, 300.0, 360.0),
        Segment(3, 540.0, 600.0),
    ]
    hasil = {}

    def _jalan():
        try:
            hasil["files"] = export_all(src, segments, tmp_path / "hasil")
        except Exception as e:  # noqa: BLE001 - diteruskan ke assert di bawah
            hasil["error"] = e

    t = threading.Thread(target=_jalan, daemon=True)
    t.start()
    t.join(timeout=180)
    assert not t.is_alive(), "export file panjang menggantung (deadlock pipe?)"
    assert "error" not in hasil, hasil.get("error")
    assert len(hasil["files"]) == 3
    for f in hasil["files"]:
        assert f.exists() and f.stat().st_size > 0
        assert abs(get_duration(f) - 60.0) < 2.0


@pytest.mark.ffmpeg
def test_detect_volume_valleys(tmp_path):
    wav = tmp_path / "dip.wav"
    _make_dip_wav(wav)
    series = get_rms_series(wav)
    assert len(series) == 7
    assert series[3] < series[1] - 10  # jendela pelan jauh lebih rendah
    valleys = detect_volume_valleys(wav, min_track_length=1.0, prominence_db=3.0)
    assert len(valleys) == 1
    assert 2.5 <= valleys[0] <= 4.5
