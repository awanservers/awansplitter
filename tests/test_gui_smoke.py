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
