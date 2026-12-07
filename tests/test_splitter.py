"""Tes logika tanpa GUI. Jalankan: python -m pytest tests/ -v
Tes integrasi ffmpeg (butuh ffmpeg terinstall) ditandai, lewati dengan -m 'not ffmpeg'.
"""
import subprocess

import pytest

from app.ffmpeg_utils import (
    build_preview_command,
    detect_volume_valleys,
    format_time,
    get_audio_info,
    get_rms_series,
    parse_timestamp,
    parse_timestamp_list,
)
from app.splitter import (
    segments_equal,
    segments_from_cut_points,
    segments_from_silences,
    segments_from_timestamps,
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
