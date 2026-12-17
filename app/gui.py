"""GUI AudioSplitter - wizard 4 halaman, PySide6.
Layout tetap wizard kita. Warna dan font hanya mencontoh SATSET JOINER PRO:
latar hampir hitam, kartu gelap, aksen cyan-teal, tombol gradasi teal ke
ungu, log teks cyan monospace. Font utama Segoe UI, bersih seperti referensi.

Halaman:
  1. Pilih Lagu    - drag-drop / pilih file, tampilkan metadata lagu
  2. Pengaturan Split - mode, parameter, deteksi, tabel hasil (bisa diedit)
  3. Lokasi Simpan - folder output, format, preview nama file hasil
  4. Proses        - progress besar, persen, file yang sedang diproses, log

Kenapa wizard: di tampilan satu halaman sebelumnya semua kontrol menumpuk,
spinbox terpotong dan tabel terlalu lebar. Di wizard tiap halaman hanya
punya satu tugas, jadi kontrol bisa dibuat besar dan jelas.

Pengaturan angka TIDAK lagi pakai QSpinBox. Di build Windows sebelumnya
nilai spinbox tidak kelihatan (kotak kosong). Semua angka sekarang pakai
QComboBox preset, yang sudah terbukti tampil dengan benar di Windows.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal, QTimer
from PySide6.QtGui import QFont, QIcon, QPixmap

from . import __version__
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .ffmpeg_utils import (
    check_ffmpeg_available,
    detect_silences,
    detect_volume_valleys,
    format_time,
    get_audio_info,
    no_window_kwargs,
    parse_timestamp_list,
)
from .splitter import (
    Segment,
    export_all,
    resplit_segment,
    segments_from_cut_points,
    segments_equal,
    segments_from_silences,
    segments_from_timestamps,
    segments_whole,
)

STYLE = """
/* Palet SATSET JOINER PRO: latar hampir hitam #0e1015, kartu #171a21,
   input #0a0d12, garis #262b36, aksen cyan-teal #22d3ee, tombol utama
   gradasi teal ke ungu, log teks cyan monospace di atas hitam. */
QWidget { font-family: "Segoe UI", sans-serif; font-size: 10pt; color: #e6e9ef; }
QMainWindow { background: #0e1015; }
QGroupBox {
    background: #171a21; border: 1px solid #262b36; border-radius: 16px;
    margin-top: 12px; padding: 18px; font-weight: 600; color: #f1f5f9;
}
QFrame#summaryCard {
    background: #0f2a33; border: 1px solid #22d3ee; border-radius: 12px;
}
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: #f8fafc; }
QLabel { color: #e6e9ef; }
QLabel#muted { color: #8b93a5; }
QLabel#title { font-size: 18pt; font-weight: 700; color: #ffffff; }
QLabel#subtitle { color: #8b93a5; font-size: 9pt; }
QLabel#bigPercent { font-size: 32pt; font-weight: 700; color: #22d3ee; }
QLabel#statusBig { font-size: 13pt; font-weight: 700; color: #f8fafc; }
/* Stepper: tiap langkah adalah pill yang melebar sama rata sampai
   pojok kanan. Aktif = gradasi teal-ungu + teks putih, selesai =
   teal dengan centang, belum = abu gelap. Jadi jelas di langkah berapa. */
QLabel#stepActive {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0d9488, stop:1 #6366f1);
    color: white; font-weight: 700; border-radius: 8px; padding: 8px 10px;
}
QLabel#stepDone {
    background: #0f2a33; color: #2dd4bf; font-weight: 700;
    border: 1px solid #2dd4bf; border-radius: 8px; padding: 8px 10px;
}
QLabel#stepTodo {
    background: #1c2029; color: #8b93a5;
    border: 1px solid #262b36; border-radius: 8px; padding: 8px 10px;
}
QFrame#dropZone { background: #171a21; border: 2px dashed #22d3ee; border-radius: 12px; }
/* Pembeda zona: header kartu gelap + garis bawah, body latar paling
   gelap, footer sedikit lebih terang + garis atas. Sebelumnya ketiganya
   satu latar #0e1015 yang sama, jadi mata tidak tahu harus fokus ke mana. */
QFrame#appHeader { background: #171a21; border: none; border-bottom: 1px solid #2e3442; border-radius: 0; }
QFrame#stepperBar { background: #0e1015; border: none; border-bottom: 1px solid #262b36; border-radius: 0; }
QFrame#appFooter { background: #12161f; border: none; border-top: 1px solid #2e3442; border-radius: 0; }
QFrame#card { background: #171a21; border: 1px solid #262b36; border-radius: 12px; }
QPushButton {
    background: #1c2029; border: 1px solid #2e3442; border-radius: 8px;
    padding: 8px 16px; min-height: 34px; color: #67e8f9;
}
QPushButton:hover { background: #232833; border-color: #22d3ee; }
QPushButton:disabled { background: #171a21; border-color: #262b36; color: #5b6474; }
QPushButton#primary {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0d9488, stop:1 #6366f1);
    border: 1px solid #0d9488; color: white;
    font-weight: 700; min-height: 40px;
}
QPushButton#primary:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #14b8a6, stop:1 #818cf8);
    border-color: #14b8a6;
}
QComboBox, QLineEdit, QPlainTextEdit, QTextEdit {
    background: #0a0d12; border: 1px solid #2e3442; border-radius: 8px;
    padding: 6px 10px; min-height: 36px; color: #f1f5f9;
    selection-background-color: #0e7490; selection-color: white;
}
QComboBox:focus, QLineEdit:focus, QPlainTextEdit:focus { border: 1px solid #22d3ee; }
QComboBox QAbstractItemView {
    background: #171a21; color: #e6e9ef; border: 1px solid #2e3442;
    selection-background-color: #0e7490;
}
QTableWidget {
    background: #171a21; border: 1px solid #262b36; border-radius: 12px;
    gridline-color: #262b36; alternate-background-color: #1c2029; color: #e6e9ef;
}
QTableWidget::item:selected { background: #0e7490; color: white; }
QHeaderView::section {
    background: #0a0d12; color: #aab2c0; font-weight: 600;
    border: none; border-bottom: 1px solid #262b36; padding: 8px;
}
QProgressBar {
    border: 1px solid #2e3442; border-radius: 10px; background: #0a0d12;
    text-align: center; min-height: 22px; color: #e6e9ef;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #14b8a6, stop:1 #6366f1);
    border-radius: 9px;
}
QTextEdit#logBox {
    background: #05070a; color: #22d3ee; border: 1px solid #262b36;
    font-family: "Consolas", monospace; font-size: 9pt; border-radius: 10px;
}
QScrollBar:vertical { background: #0a0d12; width: 12px; border: none; }
QScrollBar::handle:vertical { background: #2e3442; border-radius: 6px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #22d3ee; }
"""


def app_icon_path() -> Path:
    """Lokasi icon.png: di dalam exe ikut dibundel, dari source di app/."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", ".")) / "icon.png"
    return Path(__file__).resolve().parent / "icon.png"


class ExportWorker(QThread):
    progress = Signal(int, int, str)
    finished_ok = Signal(list)
    failed = Signal(str)

    def __init__(self, input_path, segments, output_dir, output_format,
                 bitrate="192k", copy_whole=False):
        super().__init__()
        self.input_path = input_path
        self.segments = segments
        self.output_dir = output_dir
        self.output_format = output_format
        self.bitrate = bitrate
        self.copy_whole = copy_whole
        self._stop_requested = False

    def request_stop(self):
        """Minta export berhenti; ffmpeg yang sedang jalan dimatikan."""
        self._stop_requested = True

    def run(self):
        try:
            def _cb(i, total, seg, out):
                self.progress.emit(i, total, str(out.name))

            results = export_all(
                self.input_path, self.segments, self.output_dir,
                self.output_format, bitrate=self.bitrate, on_progress=_cb,
                stop_check=lambda: self._stop_requested,
                copy_whole=self.copy_whole,
            )
            self.finished_ok.emit([str(p) for p in results])
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class DownloadWorker(QThread):
    """Download MP3 dari YouTube di thread sendiri, supaya UI tidak beku."""
    progress = Signal(int, str)
    finished = Signal(str)
    failed = Signal(str)

    def __init__(self, url: str, out_dir: str, parent=None):
        super().__init__(parent)
        self.url = url
        self.out_dir = out_dir

    def run(self):
        from .youtube import download_audio

        try:
            def cb(pct, status):
                self.progress.emit(int(pct), status)

            path = download_audio(self.url, self.out_dir, cb)
            self.finished.emit(str(path))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class YouTubeDialog(QDialog):
    """Overlay untuk masukkan link YouTube: tempel link, download MP3,
    selesai langsung masuk ke wizard. Download jalan di thread sendiri."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.downloaded_path: str | None = None
        self.worker: DownloadWorker | None = None
        self.setWindowTitle("Download dari YouTube")
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        hint = QLabel("Tempel link video YouTube, nanti di-download jadi MP3 lalu langsung masuk ke wizard.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("https://www.youtube.com/watch?v=...")
        layout.addWidget(self.url_edit)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setVisible(False)
        layout.addWidget(self.progress)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        btns = QHBoxLayout()
        self.btn_download = QPushButton("Download MP3")
        self.btn_download.setObjectName("primary")
        self.btn_download.clicked.connect(self._start_download)
        btn_cancel = QPushButton("Batal")
        btn_cancel.clicked.connect(self.reject)
        btns.addStretch()
        btns.addWidget(btn_cancel)
        btns.addWidget(self.btn_download)
        layout.addLayout(btns)
        # File MP3 hasil download menumpuk di folder Downloads kalau tidak
        # pernah dibersihkan. Tombol ini menghapusnya setelah konfirmasi.
        clean_row = QHBoxLayout()
        btn_clean = QPushButton("Bersihkan file unduhan...")
        btn_clean.setObjectName("muted")
        btn_clean.clicked.connect(self._clean_downloads)
        clean_row.addStretch()
        clean_row.addWidget(btn_clean)
        layout.addLayout(clean_row)

    def _clean_downloads(self):
        from .youtube import clean_downloads, default_download_dir

        out_dir = default_download_dir()
        files = [p for p in out_dir.iterdir() if p.is_file()] if out_dir.is_dir() else []
        if not files:
            show_dialog(self, "info", "Folder unduhan sudah kosong",
                        f"Tidak ada file di:\n{out_dir}")
            return
        total_mb = sum(p.stat().st_size for p in files) / 1024 / 1024
        if not show_dialog(
            self, "warning", "Hapus semua file unduhan?",
            f"Ada {len(files)} file ({total_mb:.1f} MB) di:\n{out_dir}\n\n"
            "File yang sudah di-split tetap aman di folder output kamu, "
            "yang dihapus hanya file mix hasil download di sini.",
            secondary_text="Hapus Semua",
        ):
            return
        count, freed = clean_downloads(out_dir)
        self.status.setText(f"Dibersihkan: {count} file ({freed / 1024 / 1024:.1f} MB).")

    def _start_download(self):
        from .youtube import default_download_dir, is_youtube_url

        url = self.url_edit.text().strip()
        if not url:
            show_dialog(self, "warning", "Link kosong", "Tempel dulu link video YouTube-nya.")
            return
        if not is_youtube_url(url):
            show_dialog(
                self, "warning", "Link bukan video YouTube",
                "Link harus link video YouTube, contoh:\nhttps://www.youtube.com/watch?v=...",
            )
            return
        self.btn_download.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.status.setText("Mulai download...")
        out_dir = str(default_download_dir())
        self.worker = DownloadWorker(url, out_dir, self)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished.connect(self._on_finished)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _on_progress(self, pct: int, status: str):
        self.progress.setValue(pct)
        self.status.setText(status)

    def _on_finished(self, path: str):
        self.downloaded_path = path
        self.accept()

    def _on_failed(self, message: str):
        self.btn_download.setEnabled(True)
        self.progress.setVisible(False)
        self.status.setText("Download gagal.")
        show_dialog(
            self, "warning", "Download gagal",
            "Tidak bisa download video ini.\n"
            "Coba link lain, atau download manual lalu pilih dari PC.\n\n"
            f"Detail: {message[:300]}",
        )

    def closeEvent(self, event):
        if self.worker is not None and self.worker.isRunning():
            self.worker.terminate()
            self.worker.wait(2000)
        super().closeEvent(event)


class ModernDialog(QDialog):
    """Dialog notifikasi modern, menggantikan QMessageBox bawaan Windows.

    QMessageBox itu dialog standar Windows, tampilannya tidak ikut
    stylesheet aplikasi, makanya kelihatan jadul. Dialog ini dibuat
    sendiri dengan PySide6: tanpa frame Windows, kartu gelap membulat,
    ikon lingkaran warna, tombol gradasi teal-ungu. Bisa digeser dengan
    cara menarik bagian atasnya.
    """

    KINDS = {
        "success": ("✓", "#2dd4bf"),
        "warning": ("!", "#f59e0b"),
        "error": ("✕", "#ef4444"),
        "info": ("i", "#22d3ee"),
    }

    def __init__(self, parent, kind, title, message, secondary_text=None,
                 primary_text="OK"):
        super().__init__(parent)
        self.kind = kind
        self.secondary_text = secondary_text
        self.secondary_clicked = False
        self.primary_text = primary_text
        self._drag_pos = None
        symbol, color = self.KINDS.get(kind, self.KINDS["info"])
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)
        self.setFixedWidth(440)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)
        card = QFrame()
        card.setObjectName("dialogCard")
        card.setStyleSheet(
            "QFrame#dialogCard { background: #171a21; border: 1px solid #2e3442;"
            " border-radius: 16px; }"
            "QLabel#dialogTitle { font-size: 14pt; font-weight: 700; color: #ffffff; }"
            "QLabel#dialogMsg { color: #aab2c0; font-size: 10pt; }"
            "QPushButton#dialogClose { background: transparent; border: none;"
            " color: #8b93a5; font-size: 14pt; min-height: 24px; padding: 0 8px; }"
            "QPushButton#dialogClose:hover { color: #ffffff; }"
            "QPushButton#primary { background: qlineargradient(x1:0, y1:0, x2:1, y2:0,"
            " stop:0 #0d9488, stop:1 #6366f1); border: 1px solid #0d9488;"
            " color: white; font-weight: 700; min-height: 40px; border-radius: 8px;"
            " padding: 8px 16px; }"
            "QPushButton#secondary { background: #1c2029; border: 1px solid #2e3442;"
            " border-radius: 8px; padding: 8px 16px; min-height: 40px; color: #67e8f9; }"
        )
        layout = QVBoxLayout(card)
        layout.setContentsMargins(24, 16, 24, 24)
        layout.setSpacing(12)

        close_row = QHBoxLayout()
        close_row.addStretch()
        btn_close = QPushButton("✕")
        btn_close.setObjectName("dialogClose")
        btn_close.clicked.connect(self.reject)
        close_row.addWidget(btn_close)
        layout.addLayout(close_row)

        icon = QLabel(symbol)
        icon.setAlignment(Qt.AlignCenter)
        icon.setFixedSize(64, 64)
        icon.setStyleSheet(
            f"background: {color}; color: #0e1015; font-size: 28pt; font-weight: 700;"
            " border-radius: 32px;"
        )
        icon_wrap = QHBoxLayout()
        icon_wrap.addStretch()
        icon_wrap.addWidget(icon)
        icon_wrap.addStretch()
        layout.addLayout(icon_wrap)

        title_label = QLabel(title)
        title_label.setObjectName("dialogTitle")
        title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(title_label)

        msg_label = QLabel(message)
        msg_label.setObjectName("dialogMsg")
        msg_label.setAlignment(Qt.AlignCenter)
        msg_label.setWordWrap(True)
        layout.addWidget(msg_label)

        layout.addSpacing(6)
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        if secondary_text:
            btn_secondary = QPushButton(secondary_text)
            btn_secondary.setObjectName("secondary")
            btn_secondary.clicked.connect(self._on_secondary)
            btn_row.addWidget(btn_secondary, stretch=1)
        btn_ok = QPushButton(self.primary_text)
        btn_ok.setObjectName("primary")
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(self.accept)
        btn_row.addWidget(btn_ok, stretch=1)
        layout.addLayout(btn_row)

        outer.addWidget(card)

    def _on_secondary(self):
        self.secondary_clicked = True
        self.accept()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)


def show_dialog(parent, kind, title, message, secondary_text=None,
                primary_text="OK"):
    """Tampilkan ModernDialog, kembalikan True kalau tombol kedua diklik."""
    dialog = ModernDialog(parent, kind, title, message, secondary_text,
                          primary_text)
    dialog.exec()
    return dialog.secondary_clicked


def _combo(items, current=None, width=None):
    box = QComboBox()
    for item in items:
        if isinstance(item, tuple):
            box.addItem(item[0], item[1])
        else:
            box.addItem(str(item), item)
    if current is not None:
        idx = box.findData(current)
        if idx >= 0:
            box.setCurrentIndex(idx)
    if width:
        box.setFixedWidth(width)
    return box


class MainWindow(QMainWindow):
    STEPS = ["1. Pilih Lagu", "2. Pengaturan Split", "3. Lokasi Simpan", "4. Proses"]

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"AudioSplitter v{__version__} - Potong Mix Jadi Lagu Satuan")
        self.setWindowIcon(QIcon(str(app_icon_path())))
        # Window bisa diubah ukurannya bebas, dan bisa dikecilkan sampai
        # 720x540. Sebelumnya minimum 920x700, jadi terasa tidak bisa dikecilkan.
        self.resize(1080, 700)
        self.setMinimumSize(960, 540)
        self.setAcceptDrops(True)
        self.setStyleSheet(STYLE)

        self.input_path: Path | None = None
        self.duration: float = 0.0
        self.audio_info: dict = {}
        self.segments: list[Segment] = []
        self.worker: ExportWorker | None = None
        self.preview_process = None
        self._preview_stop_timer = None
        self.preview_row = None
        self._save_action_buttons = {}
        self.exported_results: list[str] = []
        # _closing: aplikasi sedang ditutup (jangan tampilkan dialog gagal
        # export saat worker yang dibatalkan melapor). _dirty: sudah ada
        # hasil deteksi yang belum di-export (rugi kalau tertutup).
        self._closing = False
        self._dirty = False
        # Pilihan centang halaman 3 per segmen, kunci (start, end).
        # Tanpa ini, tiap _refresh_page3 (pilih folder, balik halaman,
        # edit nama) mengisi ulang tabel dan semua lagu tercentang lagi,
        # jadi yang ke-export semua lagu, bukan yang dipilih user.
        self._save_checked: dict[tuple[float, float], bool] = {}
        self.current_page = 0
        self._spin_timer = QTimer(self)
        self._spin_timer.timeout.connect(self._tick_spinner)
        self._spin_dots = 0

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # HEADER: logo di kiri, lalu judul + keterangan aplikasi.
        header = QFrame()
        header.setObjectName("appHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(16, 12, 16, 12)
        header_layout.setSpacing(14)
        logo_label = QLabel()
        logo_pixmap = QPixmap(str(app_icon_path()))
        if not logo_pixmap.isNull():
            logo_label.setPixmap(
                logo_pixmap.scaled(48, 48, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
        header_layout.addWidget(logo_label)
        title_box = QVBoxLayout()
        title_box.setSpacing(4)
        title = QLabel("AudioSplitter")
        title.setObjectName("title")
        title_box.addWidget(title)
        subtitle = QLabel(
            f"Potong file mix jadi lagu per lagu  •  MP3 / WAV / FLAC / M4A  •  v{__version__}"
        )
        subtitle.setObjectName("subtitle")
        title_box.addWidget(subtitle)
        header_layout.addLayout(title_box, stretch=1)
        layout.addWidget(header)

        # STEPPER: bar sendiri di bawah header, latar berbeda + garis
        # bawah, supaya tidak nyatu dengan judul/keterangan. Pill-nya
        # melebar sama rata sampai pojok kanan.
        stepper_bar = QFrame()
        stepper_bar.setObjectName("stepperBar")
        stepper_layout = QHBoxLayout(stepper_bar)
        stepper_layout.setContentsMargins(16, 10, 16, 10)
        stepper_layout.setSpacing(6)
        self.step_labels: list[QLabel] = []
        for i, name in enumerate(self.STEPS):
            lab = QLabel(name)
            lab.setObjectName("stepTodo")
            lab.setAlignment(Qt.AlignCenter)
            self.step_labels.append(lab)
            stepper_layout.addWidget(lab, stretch=1)
            if i < len(self.STEPS) - 1:
                arrow = QLabel("›")
                arrow.setObjectName("muted")
                stepper_layout.addWidget(arrow)
        layout.addWidget(stepper_bar)

        # BODY: area kerja wizard, latar paling gelap, dengan margin.
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(16, 14, 16, 14)
        body_layout.setSpacing(12)
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_page1())
        self.stack.addWidget(self._build_page2())
        self.stack.addWidget(self._build_page3())
        self.stack.addWidget(self._build_page4())
        body_layout.addWidget(self.stack, stretch=1)
        layout.addWidget(body, stretch=1)

        # FOOTER: frame sendiri, latar sedikit lebih terang + garis atas.
        footer = QFrame()
        footer.setObjectName("appFooter")
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(16, 12, 16, 12)
        footer_layout.setSpacing(8)
        nav = QHBoxLayout()
        self.btn_back = QPushButton("‹  Kembali")
        self.btn_back.clicked.connect(self._go_back)
        self.btn_next = QPushButton("Lanjut  ›")
        self.btn_next.setObjectName("primary")
        self.btn_next.clicked.connect(self._go_next)
        nav.addWidget(self.btn_back)
        nav.addStretch()
        nav.addWidget(self.btn_next)
        footer_layout.addLayout(nav)

        # Footer hanya navigasi (Kembali / Lanjut). Log sudah pindah
        # ke dalam halaman 4, di kolom kanan, jadi tidak ada di footer lagi.
        layout.addWidget(footer)

        # Overlay "sedang proses" untuk deteksi: menutupi seluruh aplikasi
        # dengan latar gelap + kartu di tengah, supaya user tahu ada proses
        # yang sedang berjalan saat klik Deteksi Potongan.
        self.process_overlay = QFrame(self)
        self.process_overlay.setObjectName("processOverlay")
        self.process_overlay.setStyleSheet(
            "QFrame#processOverlay { background: rgba(14, 16, 21, 0.88);"
            " border: none; border-radius: 0; }"
            "QFrame#overlayCard { background: #171a21; border: 1px solid #22d3ee;"
            " border-radius: 16px; }"
        )
        overlay_layout = QVBoxLayout(self.process_overlay)
        overlay_layout.setAlignment(Qt.AlignCenter)
        overlay_card = QFrame()
        overlay_card.setObjectName("overlayCard")
        overlay_card.setFixedWidth(420)
        card_layout = QVBoxLayout(overlay_card)
        card_layout.setContentsMargins(28, 24, 28, 24)
        card_layout.setSpacing(10)
        self.overlay_title = QLabel("Mendeteksi potongan...")
        self.overlay_title.setObjectName("statusBig")
        self.overlay_title.setAlignment(Qt.AlignCenter)
        card_layout.addWidget(self.overlay_title)
        overlay_sub = QLabel("ffmpeg sedang membaca jeda sunyi di file kamu.\nMohon tunggu sebentar...")
        overlay_sub.setObjectName("muted")
        overlay_sub.setAlignment(Qt.AlignCenter)
        overlay_sub.setWordWrap(True)
        card_layout.addWidget(overlay_sub)
        overlay_layout.addWidget(overlay_card)
        self.process_overlay.hide()

        self._go_to_page(0)
        ok, msg = check_ffmpeg_available()
        if ok:
            self._log(f"ffmpeg OK: {msg}")
        else:
            self._log(f"PERINGATAN: {msg}")
            self._show_dialog(
                "warning", "ffmpeg tidak ditemukan",
                "ffmpeg tidak ditemukan di komputer ini.\n\n"
                "Aplikasi butuh ffmpeg untuk memotong audio. "
                "Install ffmpeg dulu, atau letakkan ffmpeg.exe di folder ffmpeg/bin/.",
            )

    def resizeEvent(self, event):
        if hasattr(self, "process_overlay"):
            self.process_overlay.setGeometry(self.rect())
        super().resizeEvent(event)

    def _show_process_overlay(self, title="Mendeteksi potongan..."):
        self.overlay_title.setText(title)
        self.process_overlay.setGeometry(self.rect())
        self.process_overlay.raise_()
        self.process_overlay.show()
        QApplication.processEvents()

    def _hide_process_overlay(self):
        self.process_overlay.hide()

    # ---------- Halaman 1: Pilih Lagu ----------
    def _build_page1(self):
        # Drop zone lebar penuh seperti semula, dengan 2 tombol di dalamnya:
        # kiri ambil file lokal, kanan download dari YouTube (buka overlay
        # untuk masukkan link). Sebelumnya sempat dibuat 2 kolom, tapi
        # drop zone lebar penuh ini yang paling enak dilihat.
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(14)

        drop = QFrame()
        drop.setObjectName("dropZone")
        drop.setMinimumHeight(200)
        drop_layout = QVBoxLayout(drop)
        drop_layout.setContentsMargins(20, 20, 20, 20)
        drop_hint = QLabel("Seret file mix ke sini")
        drop_hint.setStyleSheet("font-size: 14pt; font-weight: 700; color: #f8fafc;")
        drop_hint.setAlignment(Qt.AlignCenter)
        drop_sub = QLabel("MP3, WAV, FLAC, M4A, OGG  •  contoh: mix 2 jam berisi 20 lagu")
        drop_sub.setObjectName("muted")
        drop_sub.setAlignment(Qt.AlignCenter)
        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)
        btn_row.addStretch()
        btn_file = QPushButton("Pilih File Mix...")
        btn_file.setObjectName("primary")
        btn_file.setFixedWidth(200)
        btn_file.clicked.connect(self.pick_file)
        btn_row.addWidget(btn_file)
        btn_yt = QPushButton("Download dari YouTube...")
        btn_yt.setFixedWidth(220)
        btn_yt.clicked.connect(self._open_yt_dialog)
        btn_row.addWidget(btn_yt)
        btn_row.addStretch()
        drop_layout.addWidget(drop_hint)
        drop_layout.addWidget(drop_sub)
        drop_layout.addLayout(btn_row)
        layout.addWidget(drop)

        # Kartu metadata
        self.meta_box = QGroupBox("Info lagu")
        meta_layout = QGridLayout(self.meta_box)
        meta_layout.setColumnStretch(1, 1)
        meta_layout.setColumnStretch(3, 1)
        self.meta_values: dict[str, QLabel] = {}
        fields = [
            ("Nama file", "name"), ("Judul", "title"), ("Artis", "artist"),
            ("Album", "album"), ("Durasi", "duration"), ("Format", "format"),
            ("Codec", "codec"), ("Bitrate", "bitrate"),
            ("Sample rate", "sample_rate"), ("Channel", "channels"),
            ("Ukuran file", "size"), ("Perkiraan lagu", "estimate"),
        ]
        for i, (label, key) in enumerate(fields):
            row, col = divmod(i, 2)
            meta_layout.addWidget(QLabel(f"{label}:"), row, col * 2)
            val = QLabel("-")
            val.setStyleSheet("font-weight: 600; color: #f8fafc;")
            val.setWordWrap(True)
            meta_layout.addWidget(val, row, col * 2 + 1)
            self.meta_values[key] = val
        self.meta_box.setVisible(False)
        layout.addWidget(self.meta_box)
        layout.addStretch()
        return page

    def _update_meta(self):
        if not self.input_path or not self.audio_info:
            self.meta_box.setVisible(False)
            return
        info = self.audio_info
        size_mb = self.input_path.stat().st_size / 1024 / 1024
        # Perkiraan kasar: lagu rata-rata 4 menit, hanya untuk gambaran awal.
        est = max(1, round(self.duration / 240)) if self.duration else 0
        values = {
            "name": self.input_path.name,
            "title": info.get("title") or "-",
            "artist": info.get("artist") or "-",
            "album": info.get("album") or "-",
            "duration": format_time(self.duration),
            "format": str(info.get("format_name") or "-"),
            "codec": str(info.get("codec") or "-"),
            "bitrate": f"{info.get('bitrate_kbps') or 0} kbps" if info.get("bitrate_kbps") else "-",
            "sample_rate": f"{info.get('sample_rate_hz') or 0:,} Hz" if info.get("sample_rate_hz") else "-",
            "channels": str(info.get("channels") or "-"),
            "size": f"{size_mb:.1f} MB",
            "estimate": f"~{est} lagu (kalau rata-rata 4 menit/lagu)",
        }
        for key, text in values.items():
            self.meta_values[key].setText(text)
        self.meta_box.setVisible(True)

    # ---------- Halaman 2: Pengaturan Split ----------
    def _build_page2(self):
        # Layout berdampingan: kiri pengaturan (lebar tetap 400), kanan
        # tabel hasil (melebar). Sebelumnya vertikal, jadi saat window
        # dikecilkan tabel menekan grup pengaturan dan combo kepotong.
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setSpacing(14)

        left = QWidget()
        left.setFixedWidth(400)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(12)

        box = QGroupBox("Pengaturan split")
        box_layout = QVBoxLayout(box)
        box_layout.setSpacing(12)

        box_layout.addWidget(QLabel("Mode:"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItems([
            "Otomatis - jeda sunyi (silence)",
            "Manual - daftar timestamp",
            "Bagi rata - jumlah lagu",
            "Bagi rata - per menit",
            "Otomatis - lembah volume (untuk mix DJ)",
            "Tanpa potong (satu lagu utuh)",
        ])
        self.mode_combo.currentIndexChanged.connect(self._update_mode_ui)
        box_layout.addWidget(self.mode_combo)

        # Silence: combo ditumpuk vertikal, lebar penuh, bukan 3 kolom.
        # Tiga kolom sempit + tinggi paksa = teks kepotong di Windows.
        silence_layout = QVBoxLayout()
        silence_layout.setSpacing(6)
        silence_layout.addWidget(QLabel("Ambang sunyi (dB)"))
        self.noise_combo = _combo(
            [("-25 dB (ketat)", -25.0), ("-30 dB", -30.0), ("-35 dB", -35.0),
             ("-40 dB", -40.0), ("-45 dB (sensitif)", -45.0)], current=-35.0)
        silence_layout.addWidget(self.noise_combo)
        silence_layout.addWidget(QLabel("Min. jeda (detik)"))
        self.min_silence_combo = _combo(
            [("0,5 detik", 0.5), ("1 detik", 1.0), ("1,5 detik", 1.5), ("2 detik", 2.0)],
            current=1.0)
        silence_layout.addWidget(self.min_silence_combo)
        silence_layout.addWidget(QLabel("Min. durasi lagu"))
        self.min_track_combo = _combo(
            [("15 detik", 15), ("30 detik", 30), ("60 detik", 60), ("90 detik", 90)],
            current=30)
        silence_layout.addWidget(self.min_track_combo)
        self.silence_widget = QWidget()
        self.silence_widget.setLayout(silence_layout)
        box_layout.addWidget(self.silence_widget)

        # Lembah volume: untuk mix DJ yang tidak pernah sunyi. Potong di
        # titik volume paling rendah dibanding sekitarnya. Pakai min.
        # durasi lagu yang sama dengan mode sunyi.
        valley_layout = QVBoxLayout()
        valley_layout.setSpacing(6)
        valley_layout.addWidget(QLabel("Sensitivitas lembah"))
        self.valley_combo = _combo(
            [("Tinggi (2 dB) - lebih banyak potongan", 2.0),
             ("Sedang (3 dB)", 3.0),
             ("Rendah (5 dB) - hanya lembah yang jelas", 5.0)],
            current=3.0)
        valley_layout.addWidget(self.valley_combo)
        valley_layout.addWidget(QLabel("Min. durasi lagu"))
        self.valley_track_combo = _combo(
            [("15 detik", 15), ("30 detik", 30), ("60 detik", 60), ("90 detik", 90)],
            current=30)
        valley_layout.addWidget(self.valley_track_combo)
        valley_hint = QLabel("Cari titik volume paling rendah di sekitarnya. Cocok untuk mix DJ yang lagunya crossfade dan tidak pernah sunyi.")
        valley_hint.setObjectName("muted")
        valley_hint.setWordWrap(True)
        valley_layout.addWidget(valley_hint)
        self.valley_widget = QWidget()
        self.valley_widget.setLayout(valley_layout)
        box_layout.addWidget(self.valley_widget)

        self.timestamp_edit = QPlainTextEdit()
        self.timestamp_edit.setPlaceholderText(
            "Satu waktu per baris, contoh:\n00:00\n04:32\n08:15\n12:40\n\n"
            "Boleh juga: 00:00 - Judul Lagu"
        )
        self.timestamp_edit.setMaximumHeight(120)
        box_layout.addWidget(self.timestamp_edit)

        equal_layout = QVBoxLayout()
        equal_layout.setSpacing(6)
        equal_layout.addWidget(QLabel("Jumlah lagu"))
        self.count_combo = _combo(
            [("10 lagu", 10), ("15 lagu", 15), ("20 lagu", 20), ("25 lagu", 25),
             ("30 lagu", 30), ("40 lagu", 40)], current=20)
        equal_layout.addWidget(self.count_combo)
        equal_layout.addWidget(QLabel("Menit per lagu"))
        self.minutes_combo = _combo(
            [("3 menit", 3.0), ("4 menit", 4.0), ("5 menit", 5.0),
             ("6 menit", 6.0), ("10 menit", 10.0)], current=5.0)
        equal_layout.addWidget(self.minutes_combo)
        self.equal_widget = QWidget()
        self.equal_widget.setLayout(equal_layout)
        box_layout.addWidget(self.equal_widget)

        # Tanpa potong: tidak ada pengaturan. File diexport utuh, disalin
        # apa adanya (format + kualitas asli). Cocok untuk lagu hasil
        # download YouTube yang mau disimpan utuh, tidak dipotong.
        self.no_cut_hint = QLabel(
            "File tidak dipotong sama sekali. Saat export, file disalin "
            "apa adanya (format dan kualitas asli, tanpa re-encode), "
            "jadi hasilnya persis sama seperti file yang dipilih/didownload."
        )
        self.no_cut_hint.setObjectName("muted")
        self.no_cut_hint.setWordWrap(True)
        box_layout.addWidget(self.no_cut_hint)

        self.btn_detect = QPushButton("Deteksi Potongan")
        self.btn_detect.setObjectName("primary")
        self.btn_detect.clicked.connect(self.detect_segments)
        box_layout.addWidget(self.btn_detect)

        self.detect_status = QLabel("Belum dideteksi. Pilih file di halaman 1, lalu klik Deteksi Potongan.")
        self.detect_status.setObjectName("muted")
        self.detect_status.setWordWrap(True)
        box_layout.addWidget(self.detect_status)
        box_layout.addStretch()
        # Box kiri dibuat melebar vertikal (stretch=1), sama tinggi dengan
        # box hasil di kanan. Sebelumnya ada addStretch di bawah box kiri,
        # jadi box kiri pendek dan box kanan lebih tinggi.
        left_layout.addWidget(box, stretch=1)
        layout.addWidget(left)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)
        results_box = QGroupBox("Hasil potongan - klik nama / waktu untuk mengedit")
        results_layout = QVBoxLayout(results_box)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["No", "Nama", "Mulai", "Akhir", "Durasi"])
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(30)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.Fixed)
        header.setSectionResizeMode(3, QHeaderView.Fixed)
        header.setSectionResizeMode(4, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 56)
        self.table.setColumnWidth(2, 110)
        self.table.setColumnWidth(3, 110)
        self.table.setColumnWidth(4, 110)
        results_layout.addWidget(self.table, stretch=1)
        right_layout.addWidget(results_box, stretch=1)
        layout.addWidget(right, stretch=1)
        self._update_mode_ui()
        return page

    # ---------- Halaman 3: Lokasi Simpan ----------
    def _build_page3(self):
        # 2 kolom saja: kiri lokasi + format, kanan pilih lagu.
        # Tanpa kartu ringkasan dan preview nama file, supaya fokus.
        # Margin 0 supaya kotak mentok ke tepi body, tidak ada celah.
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        left = QWidget()
        left.setFixedWidth(420)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(12)

        box = QGroupBox("Lokasi penyimpanan")
        box_layout = QVBoxLayout(box)
        box_layout.setSpacing(12)
        box_layout.addWidget(QLabel("Folder output:"))
        out_row = QHBoxLayout()
        # Default sengaja kosong: user yang pilih sendiri foldernya, supaya
        # tidak lupa hasil export-nya tersimpan di mana.
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("Belum dipilih – klik Pilih... untuk memilih folder")
        out_row.addWidget(self.output_edit, stretch=1)
        btn_out = QPushButton("Pilih...")
        btn_out.setFixedWidth(90)
        btn_out.clicked.connect(self.pick_output_dir)
        out_row.addWidget(btn_out)
        box_layout.addLayout(out_row)

        # Nama file hasil export. Mode tanpa potong: nama file-nya
        # (terisi otomatis dari nama file asli). Mode potong: nama dasar
        # untuk lagu yang belum diganti namanya (01 - <nama>, dst).
        box_layout.addWidget(QLabel("Nama file hasil:"))
        self.output_name_edit = QLineEdit()
        self.output_name_edit.editingFinished.connect(self._sync_save_table_names)
        box_layout.addWidget(self.output_name_edit)
        self.output_name_hint = QLabel()
        self.output_name_hint.setObjectName("muted")
        self.output_name_hint.setWordWrap(True)
        box_layout.addWidget(self.output_name_hint)

        fmt_row = QHBoxLayout()
        fmt_row.setSpacing(12)
        fmt_label = QLabel("Format:")
        fmt_label.setFixedWidth(52)
        fmt_row.addWidget(fmt_label)
        self.format_combo = QComboBox()
        self.format_combo.setFixedWidth(110)
        self.format_combo.addItems(["mp3", "wav", "flac", "m4a"])
        fmt_row.addWidget(self.format_combo)
        fmt_row.addStretch()
        kualitas_label = QLabel("Kualitas MP3:")
        kualitas_label.setFixedWidth(92)
        fmt_row.addWidget(kualitas_label)
        self.bitrate_combo = _combo(
            [("128 kbps", "128k"), ("192 kbps", "192k"), ("320 kbps", "320k")],
            current="192k", width=110)
        fmt_row.addWidget(self.bitrate_combo)
        box_layout.addLayout(fmt_row)
        # Mode tanpa potong: format/kualitas tidak berlaku (file disalin).
        self.no_cut_format_hint = QLabel(
            "Mode tanpa potong: format dan kualitas asli dipertahankan, "
            "file disalin apa adanya.")
        self.no_cut_format_hint.setObjectName("muted")
        self.no_cut_format_hint.setWordWrap(True)
        self.no_cut_format_hint.hide()
        box_layout.addWidget(self.no_cut_format_hint)
        left_layout.addWidget(box)

        left_layout.addStretch()
        layout.addWidget(left)

        pick_box = QGroupBox("Pilih lagu yang mau disimpan")
        pick_layout = QVBoxLayout(pick_box)
        pick_hint = QLabel("Centang lagu yang mau disimpan.")
        pick_hint.setObjectName("muted")
        pick_layout.addWidget(pick_hint)
        self.save_table = QTableWidget(0, 5)
        self.save_table.setHorizontalHeaderLabels(["Simpan", "No", "Nama", "Durasi", "Aksi"])
        self.save_table.setAlternatingRowColors(True)
        self.save_table.setSelectionBehavior(QTableWidget.SelectRows)
        # Nama/waktu diedit di halaman 2; di sini hanya centang + pilih baris.
        self.save_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.save_table.verticalHeader().setVisible(False)
        self.save_table.verticalHeader().setDefaultSectionSize(52)
        _save_font = self.save_table.font()
        _save_font.setPointSize(12)
        self.save_table.setFont(_save_font)
        save_header = self.save_table.horizontalHeader()
        save_header.setSectionResizeMode(0, QHeaderView.Fixed)
        save_header.setSectionResizeMode(1, QHeaderView.Fixed)
        # Nama Stretch supaya tabel mengisi lebar panel (tidak ada ruang
        # kosong besar di kanan). Kolom lain Fixed dengan lebar cukup,
        # jadi Nama tidak menyedot semuanya sendiri.
        save_header.setSectionResizeMode(2, QHeaderView.Stretch)
        save_header.setSectionResizeMode(3, QHeaderView.Fixed)
        save_header.setSectionResizeMode(4, QHeaderView.Fixed)
        self.save_table.setColumnWidth(0, 60)
        self.save_table.setColumnWidth(1, 50)
        self.save_table.setColumnWidth(3, 110)
        self.save_table.setColumnWidth(4, 250)
        self.save_table.itemChanged.connect(self._on_save_table_changed)
        self.save_table.doubleClicked.connect(lambda _: self._play_selected_preview())
        pick_layout.addWidget(self.save_table, stretch=1)
        pick_btns = QHBoxLayout()
        btn_select_all = QPushButton("Pilih Semua")
        btn_select_all.clicked.connect(self._select_all_save)
        btn_deselect_all = QPushButton("Batalkan Semua")
        btn_deselect_all.clicked.connect(self._deselect_all_save)
        self.btn_delete_save = QPushButton("Hapus yang dipilih")
        self.btn_delete_save.clicked.connect(self._delete_selected_save)
        pick_btns.addWidget(btn_select_all)
        pick_btns.addWidget(btn_deselect_all)
        pick_btns.addStretch()
        pick_btns.addWidget(self.btn_delete_save)
        pick_layout.addLayout(pick_btns)
        layout.addWidget(pick_box, stretch=1)
        return page

    def _refresh_page3(self):
        # Mode tanpa potong: format/kualitas dikunci (file disalin asli).
        no_cut = self.mode_combo.currentIndex() == 5
        self.format_combo.setEnabled(not no_cut)
        self.bitrate_combo.setEnabled(not no_cut)
        self.no_cut_format_hint.setVisible(no_cut)
        # Ambil editan nama/waktu dari tabel halaman 2, kalau ada.
        if self.table.rowCount():
            try:
                self.segments = self._read_table_segments()
            except Exception:  # noqa: BLE001 - biarkan segmen lama dipakai
                pass
        # Kolom nama hasil: penjelasan + isian otomatis per mode.
        if no_cut:
            self.output_name_edit.setPlaceholderText("Nama file hasil export")
            self.output_name_hint.setText(
                "Nama file hasil export, tanpa ekstensi. "
                "Kosong = nama file asli.")
            if self.segments:
                label = self.segments[0].label
                current = self.output_name_edit.text()
                # Isi otomatis dari nama asli, kecuali user sudah
                # mengetik nama sendiri (jangan ditimpa).
                if not current.strip() or current == getattr(
                        self, "_auto_output_name", None):
                    self.output_name_edit.setText(label)
                    self._auto_output_name = label
        else:
            self.output_name_edit.setPlaceholderText(
                "Kosong = nama bawaan (01 - Lagu 1, 02 - Lagu 2, ...)")
            self.output_name_hint.setText(
                "Nama dasar untuk lagu yang belum diganti namanya: "
                "01 - <nama>, 02 - <nama>, dan seterusnya. Nama yang "
                "sudah diedit per lagu tidak berubah.")
        if not self.segments:
            self.save_table.setRowCount(0)
            return
        self._fill_save_table()
        self._sync_save_table_names()

    def _apply_output_name(self, segments):
        """Terapkan kolom 'Nama file hasil' ke segmen yang akan di-export."""
        import re

        text = self.output_name_edit.text().strip()
        if not text or not segments:
            return
        if self.mode_combo.currentIndex() == 5:
            if len(segments) == 1:
                segments[0].name = text
            return
        old_base = getattr(self, "_applied_base_name", None)
        for seg in segments:
            if (not seg.name or re.fullmatch(r"Lagu \d+", seg.name)
                    or seg.name == old_base):
                seg.name = text
        self._applied_base_name = text

    def _sync_save_table_names(self):
        """Samakan kolom Nama di tabel halaman 3 dengan kolom nama hasil,
        supaya yang terlihat = nama file yang akan dibuat."""
        import re

        if not hasattr(self, "save_table") or not self.segments:
            return
        text = self.output_name_edit.text().strip()
        no_cut = self.mode_combo.currentIndex() == 5
        old_base = getattr(self, "_applied_base_name", None)
        self.save_table.blockSignals(True)
        for row, seg in enumerate(self.segments):
            if row >= self.save_table.rowCount():
                break
            item = self.save_table.item(row, 2)
            if item is None:
                continue
            if no_cut:
                item.setText(text or seg.label)
            elif text and (re.fullmatch(r"Lagu \d+", seg.label)
                           or seg.label == old_base):
                item.setText(text)
            elif not text and old_base and item.text() == old_base:
                item.setText(seg.label)
        self.save_table.blockSignals(False)
        if text and not no_cut:
            self._applied_base_name = text

    @staticmethod
    def _segment_key(seg) -> tuple[float, float]:
        return (round(seg.start, 3), round(seg.end, 3))

    def _on_save_table_changed(self, item):
        # Centang di kolom Simpan menentukan lagu yang di-export; simpan
        # pilihannya supaya tidak kereset saat tabel diisi ulang.
        if item.column() != 0 or item.row() >= len(self.segments):
            return
        seg = self.segments[item.row()]
        self._save_checked[self._segment_key(seg)] = (
            item.checkState() == Qt.Checked)

    def _fill_save_table(self):
        self.save_table.blockSignals(True)
        self.save_table.setRowCount(len(self.segments))
        self._save_action_buttons = {}
        for i, seg in enumerate(self.segments):
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            # Hormati pilihan centang user sebelumnya; segmen baru
            # (hasil deteksi/pecah) default tercentang.
            checked = self._save_checked.get(self._segment_key(seg), True)
            check.setCheckState(Qt.Checked if checked else Qt.Unchecked)
            self.save_table.setItem(i, 0, check)
            self.save_table.setItem(i, 1, QTableWidgetItem(str(seg.index)))
            self.save_table.setItem(i, 2, QTableWidgetItem(seg.label))
            self.save_table.setItem(i, 3, QTableWidgetItem(format_time(seg.duration)))
            self.save_table.setCellWidget(i, 4, self._make_action_widget(i))
        self.save_table.blockSignals(False)

    def _make_action_widget(self, row):
        """Kolom Aksi per lagu: 4 ikon saja - putar/stop, pecah lagi,
        edit, hapus.

        Ikon saja, tanpa kotak tombol besar: tombol biasa ikut stylesheet
        aplikasi (min-height 38px, border membulat) sehingga di dalam
        baris tabel 30px jadi numpuk dan terlihat seperti pil kosong.
        Di sini min-height/padding ditimpa dan font ikon diperbesar.
        """
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(10)
        layout.setAlignment(Qt.AlignCenter)

        def icon_btn(text, tip):
            btn = QPushButton(text)
            btn.setFlat(True)
            btn.setFixedSize(44, 44)
            btn.setToolTip(tip)
            font = btn.font()
            font.setPointSize(19)
            btn.setFont(font)
            btn.setStyleSheet(
                "QPushButton { min-height: 0px; min-width: 0px; padding: 0px;"
                " border: none; background: transparent; color: #22d3ee; }"
                "QPushButton:hover { background: #262b36; border-radius: 6px; }"
            )
            return btn

        # Satu tombol putar yang berubah jadi stop saat lagu itu diputar.
        btn_toggle = icon_btn("▶", "Putar 15 detik pertama lagu ini")
        btn_toggle.clicked.connect(lambda _=False, r=row: self._toggle_preview_row(r))
        btn_split = icon_btn("✂", "Pecah lagi lagu ini (deteksi ulang di bagian ini)")
        btn_split.clicked.connect(lambda _=False, r=row: self._resplit_row(r))
        btn_edit = icon_btn("✏", "Edit nama lagu")
        btn_edit.clicked.connect(lambda _=False, r=row: self._edit_save_name(r))
        btn_del = icon_btn("✕", "Hapus lagu ini")
        btn_del.clicked.connect(lambda _=False, r=row: self._delete_save_row(r))
        for btn in (btn_toggle, btn_split, btn_edit, btn_del):
            layout.addWidget(btn)
        self._save_action_buttons[row] = {"toggle": btn_toggle}
        return widget

    def _toggle_preview_row(self, row):
        """Klik ikon putar: kalau lagu itu sedang diputar, berhenti."""
        if getattr(self, "preview_row", None) == row:
            self._stop_preview()
        else:
            self._play_preview_row(row)

    def _set_preview_icons(self):
        """Ikon putar jadi ■ di baris yang sedang diputar, ▶ di baris lain."""
        for r, btns in getattr(self, "_save_action_buttons", {}).items():
            playing = (r == getattr(self, "preview_row", None))
            btns["toggle"].setText("■" if playing else "▶")
            btns["toggle"].setToolTip("Berhenti memutar" if playing else "Putar 15 detik pertama lagu ini")

    def _delete_save_row(self, row):
        if 0 <= row < len(self.segments):
            del self.segments[row]
            self._fill_table()
            self._refresh_page3()
            self._log("Dihapus 1 lagu dari daftar.")

    def _ask_resplit_settings(self, seg):
        """Dialog pengaturan pecah ulang: min. durasi lagu + sensitivitas.

        Default sengaja lebih ketat dari deteksi halaman 2 (min. lagu
        2 menit, hanya lembah yang jelas 5 dB). Dengan setting halaman 2
        (30 detik, 3 dB) setiap intro/breakdown di dalam satu lagu ikut
        jadi potongan, hasilnya serpihan 30-60 detik, bukan lagu utuh.
        Kembalikan (min_track, prominence) atau None kalau dibatalkan.
        """
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Pecah lagi '{seg.label}'")
        dlg.setMinimumWidth(380)
        layout = QVBoxLayout(dlg)
        layout.addWidget(QLabel(
            f"{seg.label}  •  {format_time(seg.duration)}\n"
            "Deteksi lembah volume hanya di bagian lagu ini."
        ))
        layout.addWidget(QLabel("Min. durasi lagu"))
        min_combo = _combo(
            [("1 menit", 60), ("2 menit", 120), ("3 menit", 180),
             ("5 menit", 300)],
            current=120)
        layout.addWidget(min_combo)
        layout.addWidget(QLabel("Sensitivitas"))
        sens_combo = _combo(
            [("Sensitif (2 dB) - banyak potongan", 2.0),
             ("Sedang (3 dB)", 3.0),
             ("Ketat (5 dB) - hanya lembah yang jelas", 5.0)],
            current=5.0)
        layout.addWidget(sens_combo)
        hint = QLabel(
            "Min. durasi lebih panjang + sensitivitas ketat = potongan "
            "lebih sedikit tapi lebih akurat (lagu utuh, bukan serpihan).")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        btns = QHBoxLayout()
        btn_ok = QPushButton("Pecah")
        btn_ok.setObjectName("primary")
        btn_ok.clicked.connect(dlg.accept)
        btn_cancel = QPushButton("Batal")
        btn_cancel.clicked.connect(dlg.reject)
        btns.addStretch()
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_ok)
        layout.addLayout(btns)
        if dlg.exec() != QDialog.Accepted:
            return None
        return (float(min_combo.currentData()),
                float(sens_combo.currentData()))

    def _resplit_row(self, row):
        """Pecah ulang satu lagu yang kecurigaan masih berisi beberapa lagu.

        Contoh: satu baris 27 menit sendiri di antara lagu 3-9 menit.
        Deteksi ulang (mode lembah volume, karena segmen yang miss biasanya
        mix DJ tanpa jeda sunyi) hanya di rentang lagu itu, jadi cepat dan
        tidak mengulang deteksi seluruh file.
        """
        if row < 0 or row >= len(self.segments) or not self.input_path:
            return
        seg = self.segments[row]
        if seg.duration < 60:
            self._show_dialog(
                "info", "Terlalu pendek",
                f"'{seg.label}' cuma {format_time(seg.duration)}, "
                "terlalu pendek untuk dipecah lagi.",
            )
            return
        settings = self._ask_resplit_settings(seg)
        if settings is None:
            return
        self._resplit_row_index = row
        self._resplit_min_track, self._resplit_prominence = settings
        self._show_process_overlay(f"Memecah '{seg.label}'...")
        QTimer.singleShot(80, self._do_resplit_row)

    def _do_resplit_row(self):
        row = getattr(self, "_resplit_row_index", -1)
        if row < 0 or row >= len(self.segments):
            self._hide_process_overlay()
            return
        seg = self.segments[row]
        min_track = getattr(self, "_resplit_min_track", 120.0)
        prominence = getattr(self, "_resplit_prominence", 5.0)
        try:
            valleys = detect_volume_valleys(
                self.input_path,
                min_track_length=min_track,
                prominence_db=prominence,
                start=seg.start,
                end=seg.end,
            )
        except Exception as exc:  # noqa: BLE001
            self._hide_process_overlay()
            self._show_dialog("warning", "Gagal memecah", str(exc))
            return
        self._hide_process_overlay()
        # Simpan salinan daftar lama supaya pecahan bisa diurungkan.
        before = [Segment(s.index, s.start, s.end, name=s.name)
                  for s in self.segments]
        new_segments = resplit_segment(
            self.segments, row, valleys, min_track_length=min_track,
        )
        if new_segments is self.segments:
            self._show_dialog(
                "info", "Tidak ada potongan baru",
                f"Tidak ditemukan potongan tambahan di '{seg.label}' "
                f"({format_time(seg.duration)}).\n\n"
                "Coba min. durasi 1 menit + sensitivitas Sensitif (2 dB), "
                "atau pecah manual pakai mode timestamp.",
            )
            return
        n_new = len(new_segments) - len(self.segments)
        self.segments = new_segments
        self._dirty = True
        self._fill_table()
        self._refresh_page3()
        self._log(
            f"'{seg.label}' dipecah jadi {n_new + 1} lagu "
            f"(min. {int(min_track // 60)} mnt, {prominence:g} dB).")
        undo = self._show_dialog(
            "success", "Berhasil dipecah",
            f"'{seg.label}' ternyata berisi {n_new + 1} lagu.\n"
            f"Total sekarang {len(self.segments)} lagu.",
            secondary_text="Urungkan pecah",
            primary_text="OK",
        )
        if undo:
            self.segments = before
            self._dirty = True
            self._fill_table()
            self._refresh_page3()
            self._log("Pecah diurungkan, daftar lagu dikembalikan.")

    def _edit_save_name(self, row):
        if not (0 <= row < len(self.segments)):
            return
        seg = self.segments[row]
        dlg = QDialog(self)
        dlg.setWindowTitle("Edit nama lagu")
        dlg.setMinimumWidth(360)
        layout = QVBoxLayout(dlg)
        layout.addWidget(QLabel(f"Lagu {seg.index}  •  {format_time(seg.duration)}"))
        name_edit = QLineEdit(seg.label)
        name_edit.selectAll()
        layout.addWidget(name_edit)
        btns = QHBoxLayout()
        btn_ok = QPushButton("Simpan")
        btn_ok.setObjectName("primary")
        btn_ok.clicked.connect(dlg.accept)
        btn_cancel = QPushButton("Batal")
        btn_cancel.clicked.connect(dlg.reject)
        btns.addStretch()
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_ok)
        layout.addLayout(btns)
        if dlg.exec() == QDialog.Accepted:
            new_name = name_edit.text().strip()
            if new_name and new_name != seg.label:
                self.segments[row].name = new_name
                self._fill_table()
                self._refresh_page3()
                self._log(f"Nama lagu {seg.index} diubah jadi '{new_name}'.")

    def _play_selected_preview(self):
        """Putar lagu di baris yang sedang dipilih (double-klik)."""
        row = self.save_table.currentRow()
        if row < 0 or not self.segments:
            self._show_dialog("warning", "Belum ada lagu dipilih", "Klik dulu baris lagu yang mau didengar.")
            return
        self._play_preview_row(row)

    def _play_preview_row(self, row):
        """Putar 15 detik pertama lagu di baris `row`."""
        from .ffmpeg_utils import build_preview_command, find_ffplay

        if row < 0 or row >= len(self.segments):
            return
        try:
            segs = self._read_table_segments()
            seg = segs[row]
        except Exception as exc:  # noqa: BLE001
            self._show_dialog("warning", "Tidak bisa diputar", str(exc))
            return
        try:
            ffplay = find_ffplay()
        except FileNotFoundError as exc:
            self._show_dialog("warning", "ffplay tidak ditemukan", str(exc))
            return
        self._stop_preview()
        seconds = min(15.0, seg.duration)
        cmd = build_preview_command(ffplay, self.input_path, seg.start, seconds)
        try:
            import subprocess

            self.preview_process = subprocess.Popen(
                cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                **no_window_kwargs(),
            )
        except Exception as exc:  # noqa: BLE001
            self._show_dialog("warning", "Tidak bisa diputar", str(exc))
            return
        self.preview_row = row
        self._set_preview_icons()
        self._preview_stop_timer = QTimer(self)
        self._preview_stop_timer.setSingleShot(True)
        self._preview_stop_timer.timeout.connect(self._stop_preview)
        self._preview_stop_timer.start(int(seconds * 1000))

    def _stop_preview(self):
        proc = getattr(self, "preview_process", None)
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except Exception:  # noqa: BLE001
                try:
                    proc.kill()
                except Exception:  # noqa: BLE001
                    pass
        self.preview_process = None
        self.preview_row = None
        timer = getattr(self, "_preview_stop_timer", None)
        if timer is not None:
            timer.stop()
        self._set_preview_icons()

    def _get_export_segments(self) -> list[Segment]:
        """Hanya lagu yang dicentang di halaman 3 yang ikut di-export."""
        if not hasattr(self, "save_table") or self.save_table.rowCount() == 0:
            chosen = self._read_table_segments()
            self._apply_output_name(chosen)
            return chosen
        all_segs = self._read_table_segments()
        chosen = []
        for row in range(self.save_table.rowCount()):
            item = self.save_table.item(row, 0)
            if item is not None and item.checkState() == Qt.Checked:
                chosen.append(all_segs[row])
        self._apply_output_name(chosen)
        return chosen

    def _set_all_save_checked(self, checked: bool):
        for row in range(self.save_table.rowCount()):
            item = self.save_table.item(row, 0)
            if item is not None:
                item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
            if row < len(self.segments):
                self._save_checked[self._segment_key(self.segments[row])] = checked

    def _select_all_save(self):
        self._set_all_save_checked(True)

    def _deselect_all_save(self):
        self._set_all_save_checked(False)

    def _delete_selected_save(self):
        rows = sorted({item.row() for item in self.save_table.selectedItems()}, reverse=True)
        if not rows:
            self._show_dialog("warning", "Belum ada yang dipilih", "Klik dulu baris lagu yang mau dihapus.")
            return
        for row in rows:
            del self.segments[row]
        self._fill_table()
        self._refresh_page3()
        self._log(f"Dihapus {len(rows)} lagu dari daftar.")

    # ---------- Halaman 4: Proses ----------
    def _build_page4(self):
        # Dibagi 2 kolom: kiri export, kanan log. Sebelumnya export
        # membentang sendiri selebar window, jadi terlihat kebesaran dan
        # log terpisah di footer bawah. Log dibuat di sini, jadi log hanya
        # ada di halaman ini (halaman 1-3 tidak punya log).
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setSpacing(14)

        left_box = QGroupBox("Export")
        left_layout = QVBoxLayout(left_box)
        left_layout.setSpacing(12)

        self.status_big = QLabel("Siap export")
        self.status_big.setObjectName("statusBig")
        self.status_big.setAlignment(Qt.AlignCenter)
        left_layout.addWidget(self.status_big)

        self.spinner_label = QLabel("")
        self.spinner_label.setAlignment(Qt.AlignCenter)
        self.spinner_label.setObjectName("muted")
        left_layout.addWidget(self.spinner_label)

        self.percent_label = QLabel("0%")
        self.percent_label.setObjectName("bigPercent")
        self.percent_label.setAlignment(Qt.AlignCenter)
        left_layout.addWidget(self.percent_label)

        self.big_progress = QProgressBar()
        self.big_progress.setFixedHeight(22)
        self.big_progress.setRange(0, 100)
        self.big_progress.setValue(0)
        left_layout.addWidget(self.big_progress)

        # Persen, bar progress, dan spinner disembunyikan sampai user
        # menekan "Mulai Export". Sebelum export, halaman ini hanya
        # menampilkan ringkasan ("Siap export N lagu" + format/folder).
        self._hide_export_progress_widgets()

        self.current_file_label = QLabel("")
        self.current_file_label.setAlignment(Qt.AlignCenter)
        self.current_file_label.setObjectName("muted")
        self.current_file_label.setWordWrap(True)
        left_layout.addWidget(self.current_file_label)

        self.btn_start_export = QPushButton("Mulai Export")
        self.btn_start_export.setObjectName("primary")
        self.btn_start_export.setMinimumHeight(44)
        self.btn_start_export.clicked.connect(self.export_segments)
        left_layout.addWidget(self.btn_start_export)

        row = QHBoxLayout()
        self.btn_open_folder = QPushButton("Buka Folder Hasil")
        self.btn_open_folder.setEnabled(False)
        self.btn_open_folder.clicked.connect(self._open_output_folder)
        self.btn_again = QPushButton("Potong Lagu Lain")
        self.btn_again.clicked.connect(self._reset_wizard)
        row.addWidget(self.btn_open_folder, stretch=1)
        row.addWidget(self.btn_again, stretch=1)
        left_layout.addLayout(row)
        left_layout.addStretch()
        layout.addWidget(left_box, stretch=3)

        right_box = QGroupBox("Log")
        right_layout = QVBoxLayout(right_box)
        self.log_label = QLabel("Proses deteksi dan export tercatat di sini:")
        self.log_label.setObjectName("muted")
        self.log_label.setWordWrap(True)
        right_layout.addWidget(self.log_label)
        self.log = QTextEdit()
        self.log.setObjectName("logBox")
        self.log.setReadOnly(True)
        right_layout.addWidget(self.log, stretch=1)
        layout.addWidget(right_box, stretch=2)
        return page

    # ---------- Navigasi wizard ----------
    def _go_to_page(self, index):
        self.current_page = index
        if hasattr(self, "_stop_preview"):
            self._stop_preview()
        self.stack.setCurrentIndex(index)
        for i, lab in enumerate(self.step_labels):
            if i < index:
                lab.setObjectName("stepDone")
                lab.setText(f"✓ {self.STEPS[i]}")
            elif i == index:
                lab.setObjectName("stepActive")
                lab.setText(self.STEPS[i])
            else:
                lab.setObjectName("stepTodo")
                lab.setText(self.STEPS[i])
            lab.setStyleSheet("")  # paksa Qt baca ulang objectName
        self.btn_back.setEnabled(index > 0)
        self.btn_next.setVisible(index < 3)
        self.btn_next.setText("Lanjut  ›" if index < 2 else "Ke Proses  ›")
        if index == 2:
            self._refresh_page3()
        if index == 3:
            self._refresh_page4_summary()

    def _hide_export_progress_widgets(self):
        """Sembunyikan persen, bar progress, dan spinner (keadaan idle)."""
        self.spinner_label.hide()
        self.percent_label.hide()
        self.big_progress.hide()

    def _show_export_progress_widgets(self):
        """Tampilkan persen, bar progress, dan spinner (export berjalan)."""
        self.spinner_label.show()
        self.percent_label.show()
        self.big_progress.show()

    def _refresh_page4_summary(self):
        # Saat idle (belum export / belum ada hasil), persen dan bar
        # disembunyikan. Kalau export sedang jalan atau sudah selesai,
        # biarkan tampil (persen berjalan / 100%).
        export_running = self.worker is not None and self.worker.isRunning()
        if not export_running and not getattr(self, "exported_results", []):
            self._hide_export_progress_widgets()
        if not self.segments:
            self.status_big.setText("Belum ada potongan")
            self.current_file_label.setText("Kembali ke halaman 2 dan klik Deteksi Potongan.")
            self.btn_start_export.setEnabled(False)
            return
        self.btn_start_export.setEnabled(True)
        chosen = self._get_export_segments() if self.save_table.rowCount() else self.segments
        if len(chosen) != len(self.segments):
            self.status_big.setText(f"Siap export {len(chosen)} dari {len(self.segments)} lagu")
        else:
            self.status_big.setText(f"Siap export {len(self.segments)} lagu")
        if self.mode_combo.currentIndex() == 5:
            self.current_file_label.setText(
                f"Tanpa potong (file asli)  •  ke {self.output_edit.text()}"
            )
        else:
            self.current_file_label.setText(
                f"Format {self.format_combo.currentText().upper()}  •  ke {self.output_edit.text()}"
            )

    def _go_back(self):
        if self.current_page > 0:
            self._go_to_page(self.current_page - 1)

    def _go_next(self):
        if self.current_page == 0 and not self.input_path:
            self._show_dialog("warning", "Belum ada file", "Pilih file mix dulu di halaman 1.")
            return
        if self.current_page == 1 and not self.segments:
            self._show_dialog(
                "warning", "Belum ada potongan",
                "Klik 'Deteksi Potongan' dulu di halaman 2, baru lanjut.",
            )
            return
        if self.current_page == 2 and not self.output_edit.text().strip():
            self._show_dialog("warning", "Folder output kosong", "Pilih folder output dulu.")
            return
        if self.current_page < 3:
            self._go_to_page(self.current_page + 1)

    def _reset_wizard(self):
        self.input_path = None
        self.duration = 0.0
        self.audio_info = {}
        self.segments = []
        self.exported_results = []
        self._dirty = False
        self.table.setRowCount(0)
        if hasattr(self, "save_table"):
            self.save_table.setRowCount(0)
        self.detect_status.setText("Belum dideteksi. Pilih file di halaman 1, lalu klik Deteksi Potongan.")
        self.big_progress.setValue(0)
        self.percent_label.setText("0%")
        self._hide_export_progress_widgets()
        self.status_big.setText("Siap export")
        self.btn_open_folder.setEnabled(False)
        self.btn_start_export.setEnabled(True)
        self._update_meta()
        self._go_to_page(0)

    # ---------- drag & drop ----------
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if urls:
            self.set_input_file(Path(urls[0].toLocalFile()))

    # ---------- helpers ----------
    def _show_dialog(self, kind, title, message, secondary_text=None,
                     primary_text="OK"):
        return show_dialog(self, kind, title, message, secondary_text,
                           primary_text)

    def closeEvent(self, event):
        """Konfirmasi sebelum menutup, supaya tidak sengaja kepencet.

        - Export sedang jalan: menutup akan membatalkan export dan
          mematikan ffmpeg (tanpa ini ffmpeg terus jalan sendiri di
          belakang dan CPU 100%).
        - Sudah ada hasil deteksi tapi belum di-export: menutup akan
          membuang hasil deteksi, harus deteksi ulang.
        - Selain itu (tidak ada proses / tidak ada hasil): langsung tutup.
        Preview yang sedang diputar selalu dimatikan saat menutup.
        """
        if self.worker is not None and self.worker.isRunning():
            tutup = self._show_dialog(
                "warning", "Export sedang berjalan",
                "Menutup aplikasi akan membatalkan export dan mematikan "
                "ffmpeg. Lagu yang belum selesai tidak akan tersimpan.\n\n"
                "Yakin mau menutup?",
                secondary_text="Tutup & Batalkan",
                primary_text="Tetap di Sini",
            )
            if not tutup:
                event.ignore()
                return
            self._closing = True
            self.worker.request_stop()
            self.worker.wait(5000)
            if self.worker.isRunning():
                self.worker.terminate()
                self.worker.wait(2000)
            self._stop_preview()
            event.accept()
            return
        if self._dirty and self.segments:
            tutup = self._show_dialog(
                "warning", "Belum di-export",
                f"Kamu sudah mendeteksi {len(self.segments)} lagu tapi "
                "belum export. Menutup akan membuang hasil deteksi dan "
                "kamu harus deteksi ulang.\n\nYakin mau menutup?",
                secondary_text="Tutup Saja",
                primary_text="Tetap di Sini",
            )
            if not tutup:
                event.ignore()
                return
        self._stop_preview()
        event.accept()

    def _log(self, text: str):
        self.log.append(text)

    def _tick_spinner(self):
        self._spin_dots = (self._spin_dots + 1) % 4
        self.spinner_label.setText("Memproses" + "." * self._spin_dots)

    def _update_mode_ui(self):
        mode = self.mode_combo.currentIndex()
        self.silence_widget.setVisible(mode == 0)
        self.timestamp_edit.setVisible(mode == 1)
        self.equal_widget.setVisible(mode in (2, 3))
        self.valley_widget.setVisible(mode == 4)
        self.no_cut_hint.setVisible(mode == 5)
        self.btn_detect.setText(
            "Pakai Lagu Utuh" if mode == 5 else "Deteksi Potongan")

    def pick_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Pilih file mix",
            "", "Audio (*.mp3 *.wav *.flac *.m4a *.ogg *.aac)",
        )
        if path:
            self.set_input_file(Path(path))

    def _open_yt_dialog(self):
        dlg = YouTubeDialog(self)
        if dlg.exec() == QDialog.Accepted and dlg.downloaded_path:
            self._log(f"Download YouTube selesai: {dlg.downloaded_path}")
            self.set_input_file(Path(dlg.downloaded_path))

    def pick_output_dir(self):
        path = QFileDialog.getExistingDirectory(self, "Pilih folder output")
        if path:
            self.output_edit.setText(path)
            self._refresh_page3()

    def _open_output_folder(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        if not self.output_edit.text().strip():
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.output_edit.text()))

    def set_input_file(self, path: Path):
        if not path.exists():
            self._show_dialog("warning", "File tidak ada", str(path))
            return
        self.input_path = path
        self.segments = []
        self._dirty = False
        self._save_checked = {}
        self.table.setRowCount(0)
        self.detect_status.setText("Belum dideteksi. Klik Deteksi Potongan di halaman 2.")
        try:
            self.audio_info = get_audio_info(path)
            self.duration = self.audio_info["duration"]
            self._update_meta()
            self._log(f"Dibuka: {path} ({format_time(self.duration)})")
        except Exception as exc:  # noqa: BLE001
            self._show_dialog("warning", "Gagal membaca file", str(exc))

    def detect_segments(self):
        if not self.input_path:
            self._show_dialog("warning", "Belum ada file", "Pilih file mix dulu di halaman 1.")
            return
        self.btn_detect.setEnabled(False)
        self._show_process_overlay()
        # Tunda kerja 80ms supaya overlay sempat tampil di layar sebelum
        # ffmpeg memblokir UI thread.
        QTimer.singleShot(80, self._do_detect_segments)

    def _do_detect_segments(self):
        mode = self.mode_combo.currentIndex()
        self.detect_status.setText("Mendeteksi... (file 2 jam butuh waktu sebentar)")
        try:
            if mode == 0:
                self._log("Mendeteksi jeda sunyi...")
                silences = detect_silences(
                    self.input_path,
                    noise_db=float(self.noise_combo.currentData()),
                    min_duration=float(self.min_silence_combo.currentData()),
                )
                self._log(f"Ditemukan {len(silences)} jeda sunyi.")
                self.segments = segments_from_silences(
                    self.duration, silences,
                    min_track_length=float(self.min_track_combo.currentData()),
                )
            elif mode == 1:
                timestamps = parse_timestamp_list(self.timestamp_edit.toPlainText())
                if len(timestamps) < 1:
                    self._hide_process_overlay()
                    self.btn_detect.setEnabled(True)
                    self._show_dialog("warning", "Timestamp kosong", "Isi minimal 1 waktu.")
                    return
                self.segments = segments_from_timestamps(self.duration, timestamps)
            elif mode == 2:
                self.segments = segments_equal(self.duration, count=int(self.count_combo.currentData()))
            elif mode == 4:
                self._log("Mendeteksi lembah volume (untuk mix DJ)...")
                valleys = detect_volume_valleys(
                    self.input_path,
                    min_track_length=float(self.valley_track_combo.currentData()),
                    prominence_db=float(self.valley_combo.currentData()),
                )
                self._log(f"Ditemukan {len(valleys)} lembah volume.")
                self.segments = segments_from_cut_points(
                    self.duration, valleys,
                    min_track_length=float(self.valley_track_combo.currentData()),
                )
            elif mode == 5:
                # Tanpa potong: satu segmen utuh, nama dari nama file asli.
                self.segments = segments_whole(
                    self.duration, name=Path(self.input_path).stem)
                self._log("Mode tanpa potong: lagu dipakai utuh.")
            else:
                self.segments = segments_equal(
                    self.duration, minutes_per_part=float(self.minutes_combo.currentData())
                )
        except Exception as exc:  # noqa: BLE001
            self.detect_status.setText(f"Gagal deteksi: {exc}")
            self._hide_process_overlay()
            self.btn_detect.setEnabled(True)
            self._show_dialog("warning", "Gagal deteksi", str(exc))
            return

        try:
            self._fill_table()
            self._dirty = True
            # Hasil deteksi baru: semua lagu default tercentang lagi.
            self._save_checked = {}
            if mode == 5:
                self.detect_status.setText(
                    "Lagu utuh siap, tanpa potong. Export nanti menyalin "
                    "file apa adanya. Klik Lanjut."
                )
            else:
                self.detect_status.setText(
                    f"Ditemukan {len(self.segments)} lagu. Cek tabel di bawah, edit kalau ada yang meleset, lalu klik Lanjut."
                )
            self._log(f"Hasil: {len(self.segments)} lagu terdeteksi.")
            if mode == 0 and len(self.segments) <= 1:
                self._log(
                    "Tips: hanya 1 lagu terdeteksi. Coba ambang sunyi -30 dB atau "
                    "min. jeda lebih kecil, atau pakai mode timestamp manual."
                )
            if mode == 4 and len(self.segments) <= 1:
                self._log(
                    "Tips: hanya 1 lagu terdeteksi. Coba sensitivitas Tinggi (2 dB), "
                    "atau pakai mode timestamp manual."
                )
        finally:
            self._hide_process_overlay()
            self.btn_detect.setEnabled(True)

    def _fill_table(self):
        self.table.setRowCount(len(self.segments))
        for i, seg in enumerate(self.segments):
            self.table.setItem(i, 0, QTableWidgetItem(str(seg.index)))
            self.table.setItem(i, 1, QTableWidgetItem(seg.label))
            self.table.setItem(i, 2, QTableWidgetItem(format_time(seg.start)))
            self.table.setItem(i, 3, QTableWidgetItem(format_time(seg.end)))
            self.table.setItem(i, 4, QTableWidgetItem(format_time(seg.duration)))

    def _read_table_segments(self) -> list[Segment]:
        from .ffmpeg_utils import parse_timestamp

        segments: list[Segment] = []
        for row in range(self.table.rowCount()):
            name = self.table.item(row, 1).text().strip() if self.table.item(row, 1) else ""
            start = parse_timestamp(self.table.item(row, 2).text())
            end = parse_timestamp(self.table.item(row, 3).text())
            segments.append(Segment(index=row + 1, start=start, end=end, name=name or f"Lagu {row + 1}"))
        return segments

    def export_segments(self):
        if not self.input_path:
            self._show_dialog("warning", "Belum ada file", "Pilih file mix dulu.")
            return
        if self.table.rowCount() == 0:
            self._show_dialog("warning", "Belum ada potongan", "Klik 'Deteksi Potongan' dulu di halaman 2.")
            return
        try:
            segments = self._get_export_segments()
        except Exception as exc:  # noqa: BLE001
            self._show_dialog("warning", "Waktu tidak valid", str(exc))
            return
        if not segments:
            self._show_dialog("warning", "Belum ada lagu dipilih", "Centang minimal 1 lagu di halaman 3.")
            return

        output_dir = self.output_edit.text().strip()
        if not output_dir:
            self._show_dialog(
                "warning", "Folder output belum dipilih",
                "Pilih dulu folder penyimpanannya, misal D:\\Audio Splitter, "
                "supaya hasil export-nya tidak hilang entah di mana.",
            )
            return

        self._go_to_page(3)
        self.status_big.setText("Mengexport...")
        self._show_export_progress_widgets()
        self.spinner_label.setText("Memproses")
        self._spin_timer.start(400)
        self.big_progress.setValue(0)
        self.percent_label.setText("0%")
        self.btn_start_export.setEnabled(False)
        self.btn_open_folder.setEnabled(False)
        # Salin apa adanya hanya kalau mode tanpa potong DAN segmennya
        # memang satu lagu utuh. Kalau user sempat mengubah mode/tabel
        # setelah deteksi, kembali ke export biasa supaya tidak salah
        # menyalin file utuh berkali-kali.
        copy_whole = (
            self.mode_combo.currentIndex() == 5
            and len(segments) == 1
            and segments[0].start <= 0.5
            and segments[0].end >= self.duration - 0.5
        )
        self.worker = ExportWorker(
            self.input_path, segments, Path(output_dir),
            self.format_combo.currentText(), bitrate=self.bitrate_combo.currentData(),
            copy_whole=copy_whole,
        )
        self.worker.progress.connect(self._on_export_progress)
        self.worker.finished_ok.connect(self._on_export_done)
        self.worker.failed.connect(self._on_export_failed)
        self.worker.start()
        self._log(f"Mengexport {len(segments)} lagu ke {output_dir} ...")

    def _on_export_progress(self, i, total, name):
        pct = int(i * 100 / total) if total else 100
        self.big_progress.setValue(pct)
        self.percent_label.setText(f"{pct}%")
        self.current_file_label.setText(f"[{i}/{total}]  {name}")
        self._log(f"[{i}/{total}] {name}")

    def _on_export_done(self, results):
        self._spin_timer.stop()
        self.spinner_label.setText("")
        self.big_progress.setValue(100)
        self.percent_label.setText("100%")
        self.exported_results = results
        self._dirty = False
        self.status_big.setText(f"Selesai! {len(results)} lagu berhasil dibuat.")
        self.current_file_label.setText(f"Disimpan di: {self.output_edit.text()}")
        self.btn_open_folder.setEnabled(True)
        self.btn_start_export.setEnabled(True)
        self._log(f"Selesai! {len(results)} file berhasil dibuat.")
        if self._show_dialog(
            "success", "Selesai",
            f"Berhasil export {len(results)} lagu ke:\n{self.output_edit.text()}",
            secondary_text="Buka Folder",
        ):
            self._open_output_folder()

    def _on_export_failed(self, msg):
        self._spin_timer.stop()
        self.spinner_label.setText("")
        self.status_big.setText("Export gagal")
        self.current_file_label.setText(msg)
        self.btn_start_export.setEnabled(True)
        self._log(f"Gagal: {msg}")
        # Kalau gagal karena user membatalkan lewat konfirmasi tutup,
        # jangan tampilkan dialog error lagi (aplikasi sedang ditutup).
        if self._closing or msg == "Export dibatalkan":
            return
        self._show_dialog("error", "Export gagal", msg)


def main():
    app = QApplication([])
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    window = MainWindow()
    window.show()
    app.exec()


if __name__ == "__main__":
    main()
