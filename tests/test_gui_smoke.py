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
