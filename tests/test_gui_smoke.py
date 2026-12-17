"""Smoke test GUI: bangun MainWindow beneran dalam mode offscreen.

Crash v0.3.2 (`QBoxLayout.addLayout(..., alignment=...)` di halaman 1)
lolos ke rilis karena tahap tes di GitHub Actions cuma menjalankan tes
logika, GUI tidak pernah dibangun. Tes ini membangun MainWindow lengkap
(keempat halaman wizard + dialog YouTube) tanpa jendela tampil, jadi
kesalahan API Qt saat membangun halaman langsung ketahuan sebelum rilis.

Di mesin tanpa plugin platform Qt (misal VM Linux ini tanpa libEGL),
tes di-skip, bukan gagal. Di GitHub Actions (windows-latest) tes ini
jalan beneran dengan QT_QPA_PLATFORM=offscreen.
"""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytestmark = pytest.mark.gui


def _qapp():
    try:
        from PySide6.QtWidgets import QApplication
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"PySide6 tidak bisa diimport: {exc}")
    app = QApplication.instance()
    if app is None:
        try:
            app = QApplication(sys.argv)
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"QApplication tidak bisa dibuat (tanpa plugin platform): {exc}")
    return app


def test_main_window_terbangun_dan_semua_halaman_bisa_dibuka():
    _qapp()
    from PySide6.QtWidgets import QLabel, QPushButton

    from app import __version__
    from app.gui import MainWindow

    win = MainWindow()
    try:
        win.show()
        # Versi harus kelihatan di dalam aplikasi, supaya mudah dikenali.
        assert f"v{__version__}" in win.windowTitle()
        subtitle = win.findChild(QLabel, "subtitle")
        assert subtitle is not None
        assert f"v{__version__}" in subtitle.text()
        assert win.stack.count() == 4
        # Buka semua halaman satu per satu, pastikan tidak crash.
        for i in range(4):
            win._go_to_page(i)
            assert win.stack.currentIndex() == i
        # Halaman 1: 2 tombol di dalam drop zone.
        labels = {b.text() for b in win.findChildren(QPushButton)}
        assert "Pilih File Mix..." in labels
        assert "Download dari YouTube..." in labels
        # Halaman 3: folder output default harus kosong.
        assert win.output_edit.text() == ""
    finally:
        win.close()


def test_youtube_dialog_terbangun():
    _qapp()
    from app.gui import YouTubeDialog

    dlg = YouTubeDialog()
    try:
        assert dlg.url_edit is not None
        assert dlg.btn_download is not None
    finally:
        dlg.close()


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


def _click_dialog_button(text):
    """Klik tombol ModernDialog yang sedang tampil (dipakai dari QTimer)."""
    from PySide6.QtWidgets import QApplication, QPushButton

    for w in QApplication.topLevelWidgets():
        if w.__class__.__name__ == "ModernDialog":
            for b in w.findChildren(QPushButton):
                if b.text() == text:
                    b.click()
                    return True
    return False


class _StubWorker:
    """Pengganti ExportWorker yang 'sedang jalan' untuk tes closeEvent."""

    def __init__(self):
        self.stop_requested = False

    def isRunning(self):  # noqa: N802 - nama Qt
        return True

    def request_stop(self):
        self.stop_requested = True

    def wait(self, ms):  # noqa: ARG002
        return True

    def terminate(self):
        pass


def test_close_tanpa_proses_langsung_tutup():
    _qapp()
    from app.gui import MainWindow

    win = MainWindow()
    win.show()
    assert win.close()
    assert not win.isVisible()


def test_close_saat_export_minta_konfirmasi():
    _qapp()
    from PySide6.QtCore import QTimer

    from app.gui import MainWindow

    win = MainWindow()
    win.show()
    stub = _StubWorker()
    win.worker = stub
    # Pilih "Tetap di Sini": aplikasi tidak boleh tertutup.
    QTimer.singleShot(150, lambda: _click_dialog_button("Tetap di Sini"))
    assert not win.close()
    assert win.isVisible()
    assert not stub.stop_requested
    # Pilih "Tutup & Batalkan": aplikasi tutup dan worker diminta berhenti.
    QTimer.singleShot(150, lambda: _click_dialog_button("Tutup & Batalkan"))
    assert win.close()
    assert not win.isVisible()
    assert stub.stop_requested


def test_tombol_aksi_ada_empat_termasuk_pecah():
    _qapp()
    from PySide6.QtWidgets import QPushButton

    from app.gui import MainWindow
    from app.splitter import Segment

    win = MainWindow()
    try:
        win.show()
        win.segments = [Segment(1, 0.0, 60.0), Segment(2, 60.0, 120.0)]
        win._fill_save_table()
        widget = win.save_table.cellWidget(0, 4)
        assert widget is not None
        texts = {b.text() for b in widget.findChildren(QPushButton)}
        assert texts == {"▶", "✂", "✏", "✕"}
    finally:
        win.close()


@pytest.mark.ffmpeg
def test_pecah_ulang_segmen_dan_urungkan(tmp_path):
    """Tombol ✂ memecah satu segmen (dipakai setting sensitif 1 dtk/3 dB
    di sini), dan 'Urungkan pecah' mengembalikan daftar semula."""
    _qapp()
    import time

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from app.gui import MainWindow
    from app.splitter import Segment

    wav = tmp_path / "dip.wav"
    _make_dip_wav(wav)
    win = MainWindow()
    try:
        win.show()
        win.input_path = str(wav)
        win._ask_resplit_settings = lambda seg: (1.0, 3.0)

        def _tunggu_sampai(pred, detik=10):
            for _ in range(int(detik * 20)):
                QApplication.processEvents()
                if pred():
                    return True
                time.sleep(0.05)
            return False

        # Pecah, klik OK di dialog sukses.
        poll = QTimer()
        poll.setInterval(100)
        poll.timeout.connect(
            lambda: _click_dialog_button("OK") and poll.stop())
        poll.start()
        win.segments = [Segment(1, 0.0, 200.0)]
        win._resplit_row(0)
        assert _tunggu_sampai(lambda: len(win.segments) == 2), "tidak terpecah"
        poll.stop()
        # Lembah di 3-4 detik; titik potong persisnya bisa geser ±1 detik
        # antar-build ffmpeg, jadi terima rentang, bukan angka pasti.
        assert win.segments[0].start == 0.0
        assert 2.0 <= win.segments[1].start <= 4.5

        # Pecah lagi, klik 'Urungkan pecah' -> daftar kembali seperti semula.
        # (Predikat pakai flag klik, bukan len==1, karena len sudah 1
        # sebelum deteksi selesai.)
        state = {"clicked": False}

        def _poll_undo():
            if _click_dialog_button("Urungkan pecah"):
                state["clicked"] = True
                poll2.stop()

        poll2 = QTimer()
        poll2.setInterval(100)
        poll2.timeout.connect(_poll_undo)
        poll2.start()
        win.segments = [Segment(1, 0.0, 200.0)]
        win._resplit_row(0)
        assert _tunggu_sampai(
            lambda: state["clicked"] and len(win.segments) == 1
        ), "tidak terurungkan"
        poll2.stop()
        assert [(s.start, s.end) for s in win.segments] == [(0.0, 200.0)]
    finally:
        # Resplit menyalakan _dirty; tanpa reset ini win.close() membuka
        # dialog modal "Belum di-export" yang menunggu klik selamanya
        # di CI (penyebab build v0.3.12 macet 20+ menit di step tes).
        win._dirty = False
        win.segments = []
        win.close()


def test_persen_dan_progress_tersembunyi_sebelum_export():
    """Halaman export (idle) hanya tampilkan ringkasan; persen, bar, dan
    spinner baru muncul saat export dimulai."""
    _qapp()
    from app.gui import MainWindow
    from app.splitter import Segment

    win = MainWindow()
    try:
        win.show()
        win.segments = [Segment(1, 0.0, 60.0)]
        win._refresh_page4_summary()
        assert win.status_big.text().startswith("Siap export")
        assert win.percent_label.isHidden()
        assert win.big_progress.isHidden()
        assert win.spinner_label.isHidden()
        win._show_export_progress_widgets()
        assert not win.percent_label.isHidden()
        assert not win.big_progress.isHidden()
        assert not win.spinner_label.isHidden()
    finally:
        win.close()


def test_mode_tanpa_potong():
    """Mode ke-6 'Tanpa potong': hint tampil, tombol berubah, format +
    kualitas di halaman 3 dikunci (file disalin apa adanya)."""
    _qapp()
    from app.gui import MainWindow

    win = MainWindow()
    try:
        win.show()
        assert win.mode_combo.count() == 6
        assert "Tanpa potong" in win.mode_combo.itemText(5)
        win.mode_combo.setCurrentIndex(5)
        assert not win.no_cut_hint.isHidden()
        assert win.silence_widget.isHidden()
        assert win.valley_widget.isHidden()
        assert win.btn_detect.text() == "Pakai Lagu Utuh"
        win._refresh_page3()
        assert not win.format_combo.isEnabled()
        assert not win.bitrate_combo.isEnabled()
        assert not win.no_cut_format_hint.isHidden()
        # Kembali ke mode lain: format/kualitas aktif lagi.
        win.mode_combo.setCurrentIndex(0)
        assert win.btn_detect.text() == "Deteksi Potongan"
        win._refresh_page3()
        assert win.format_combo.isEnabled()
        assert win.bitrate_combo.isEnabled()
        assert win.no_cut_format_hint.isHidden()
    finally:
        win.close()


def test_kolom_nama_file_hasil():
    """Kolom 'Nama file hasil' di halaman 3: mode tanpa potong terisi
    nama asli dan bisa diganti; mode potong jadi nama dasar untuk lagu
    yang belum diganti namanya, nama custom tidak berubah."""
    _qapp()
    from app.gui import MainWindow
    from app.splitter import Segment

    win = MainWindow()
    try:
        win.show()
        # Tanpa potong: terisi otomatis dari nama asli.
        win.mode_combo.setCurrentIndex(5)
        win.segments = [Segment(1, 0.0, 200.0, name="Lagu Asli")]
        win._fill_table()
        win._refresh_page3()
        assert win.output_name_edit.text() == "Lagu Asli"
        win.output_name_edit.setText("Nama Baru")
        chosen = win._get_export_segments()
        assert [s.name for s in chosen] == ["Nama Baru"]
        # Nama ketikan user tidak ditimpa isian otomatis saat refresh.
        win._refresh_page3()
        assert win.output_name_edit.text() == "Nama Baru"

        # Mode potong: nama dasar hanya untuk nama bawaan.
        win.mode_combo.setCurrentIndex(0)
        win.segments = [
            Segment(1, 0.0, 200.0),
            Segment(2, 200.0, 400.0),
            Segment(3, 400.0, 600.0, name="Judul Custom"),
        ]
        win._fill_table()
        win.output_name_edit.setText("Deep House")
        win._refresh_page3()
        chosen = win._get_export_segments()
        assert [s.name for s in chosen] == ["Deep House", "Deep House", "Judul Custom"]
        assert chosen[0].display_name() == "01 - Deep House"
        # Tabel halaman 3 ikut menampilkan nama hasil.
        assert win.save_table.item(0, 2).text() == "Deep House"
        assert win.save_table.item(2, 2).text() == "Judul Custom"
        # Kolom dikosongkan: kembali ke nama bawaan.
        win.output_name_edit.setText("")
        win._sync_save_table_names()
        assert win.save_table.item(0, 2).text() == "Lagu 1"
        chosen = win._get_export_segments()
        assert [s.name for s in chosen] == ["Lagu 1", "Lagu 2", "Judul Custom"]
    finally:
        win.segments = []
        win.close()


def test_centang_tidak_kereset_saat_refresh_halaman3():
    """Regresi bug 2026-12-17: lagu yang tidak dicentang ikut ke-export
    karena _fill_save_table selalu mencentang semua baris tiap refresh
    (pilih folder output, balik halaman, edit nama). Pilihan centang
    user harus bertahan melewati refresh."""
    _qapp()
    from PySide6.QtCore import Qt

    from app.gui import MainWindow
    from app.splitter import Segment

    win = MainWindow()
    try:
        win.show()
        win.segments = [
            Segment(1, 0.0, 200.0),
            Segment(2, 200.0, 400.0),
            Segment(3, 400.0, 600.0),
        ]
        win._fill_table()
        win._refresh_page3()
        # User hanya mau lagu 2: hilangkan centang lagu 1 dan 3.
        win.save_table.item(0, 0).setCheckState(Qt.Unchecked)
        win.save_table.item(2, 0).setCheckState(Qt.Unchecked)
        assert [s.index for s in win._get_export_segments()] == [2]
        # Refresh seperti saat pilih folder / kembali ke halaman 3:
        # centang tidak boleh balik semua.
        win._refresh_page3()
        states = [win.save_table.item(r, 0).checkState() == Qt.Checked
                  for r in range(3)]
        assert states == [False, True, False]
        assert [s.index for s in win._get_export_segments()] == [2]
        # Batalkan Semua lalu refresh: tetap tidak ada yang tercentang.
        win._deselect_all_save()
        win._refresh_page3()
        assert win._get_export_segments() == []
    finally:
        win._dirty = False
        win.segments = []
        win.close()


def test_close_saat_belum_export_minta_konfirmasi():
    _qapp()
    from PySide6.QtCore import QTimer

    from app.gui import MainWindow
    from app.splitter import Segment

    win = MainWindow()
    win.show()
    win.segments = [Segment(1, 0.0, 10.0)]
    win._dirty = True
    QTimer.singleShot(150, lambda: _click_dialog_button("Tetap di Sini"))
    assert not win.close()
    assert win.isVisible()
    QTimer.singleShot(150, lambda: _click_dialog_button("Tutup Saja"))
    assert win.close()
    assert not win.isVisible()
