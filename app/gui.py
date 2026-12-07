"""GUI AudioSplitter - PySide6, tema dark modern deep blue.

Alur pakai:
1. Pilih / drag-drop file mix (MP3/WAV/FLAC)
2. Pilih mode deteksi, atur parameter, klik 'Deteksi Potongan'
3. Cek & edit tabel (nama, mulai, akhir) kalau ada yang meleset
4. Pilih folder output + format, klik 'Export Semua'

v0.1.4: tema dark deep blue eksplisit (#0b1220 / #16213a, aksen #3b82f6).
Tetap jaga perbaikan v0.1.3: spinbox lebar tetap 96px supaya nilai tidak
terpotong, dan kolom tabel proporsional.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .ffmpeg_utils import (
    check_ffmpeg_available,
    detect_silences,
    format_time,
    get_duration,
    parse_timestamp_list,
)
from .splitter import (
    Segment,
    export_all,
    segments_equal,
    segments_from_silences,
    segments_from_timestamps,
)

# Tema dark modern deep blue, eksplisit. Palet: latar #0b1220, kartu #16213a,
# input #0f1b33, garis #2b3a55, teks #e2e8f0, teks redup #94a3b8,
# aksen biru #3b82f6. Jangan biarkan Qt mengikuti tema Windows apa adanya,
# itu yang membuat v0.1.2 jadi gepeng dan terpotong.
STYLE = """
QWidget { font-family: "Segoe UI", sans-serif; font-size: 10pt; color: #e2e8f0; }
QMainWindow { background: #0b1220; }
QGroupBox {
    background: #16213a; border: 1px solid #2b3a55; border-radius: 12px;
    margin-top: 10px; padding: 14px 14px 12px 14px; font-weight: 600; color: #f1f5f9;
}
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: #f8fafc; }
QLabel { color: #e2e8f0; }
QLabel#muted { color: #94a3b8; }
QLabel#title { font-size: 16pt; font-weight: 700; color: #f8fafc; }
QLabel#subtitle { color: #94a3b8; font-size: 9pt; }
QFrame#dropZone {
    background: #16213a; border: 2px dashed #3b82f6; border-radius: 12px;
}
QPushButton {
    background: #1e293b; border: 1px solid #334155; border-radius: 8px;
    padding: 8px 16px; min-height: 32px; color: #e2e8f0;
}
QPushButton:hover { background: #273449; border-color: #475569; }
QPushButton#primary {
    background: #2563eb; border: 1px solid #2563eb; color: white;
    font-weight: 600; min-height: 38px;
}
QPushButton#primary:hover { background: #3b82f6; border-color: #3b82f6; }
QPushButton#primary:disabled { background: #1e3a5f; border-color: #1e3a5f; color: #94a3b8; }
QComboBox, QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox {
    background: #0f1b33; border: 1px solid #334155; border-radius: 8px;
    padding: 6px 8px; min-height: 32px; color: #f1f5f9;
    selection-background-color: #2563eb; selection-color: white;
}
QComboBox:focus, QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border: 1px solid #60a5fa;
}
QComboBox QAbstractItemView {
    background: #16213a; color: #e2e8f0; border: 1px solid #334155;
    selection-background-color: #2563eb;
}
QSpinBox, QDoubleSpinBox { padding-right: 4px; }
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    background: #1e293b; border: none; width: 18px;
}
QTableWidget {
    background: #16213a; border: 1px solid #2b3a55; border-radius: 12px;
    gridline-color: #2b3a55; alternate-background-color: #1b2947; color: #e2e8f0;
}
QTableWidget::item:selected { background: #2563eb; color: white; }
QHeaderView::section {
    background: #0f1b33; color: #cbd5e1; font-weight: 600;
    border: none; border-bottom: 1px solid #2b3a55; padding: 8px;
}
QProgressBar {
    border: 1px solid #334155; border-radius: 8px; background: #0f1b33;
    text-align: center; min-height: 18px; color: #e2e8f0;
}
QProgressBar::chunk { background: #3b82f6; border-radius: 7px; }
QScrollBar:vertical { background: #0f1b33; width: 12px; border: none; }
QScrollBar::handle:vertical { background: #334155; border-radius: 6px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #475569; }
QMessageBox { background: #16213a; }
"""


class ExportWorker(QThread):
    progress = Signal(int, int, str)
    finished_ok = Signal(list)
    failed = Signal(str)

    def __init__(self, input_path, segments, output_dir, output_format):
        super().__init__()
        self.input_path = input_path
        self.segments = segments
        self.output_dir = output_dir
        self.output_format = output_format

    def run(self):
        try:
            def _cb(i, total, seg, out):
                self.progress.emit(i, total, str(out.name))

            results = export_all(
                self.input_path, self.segments, self.output_dir,
                self.output_format, on_progress=_cb,
            )
            self.finished_ok.emit([str(p) for p in results])
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


def _spin_width(spin, width=96):
    # Lebar tetap: ini perbaikan utama v0.1.3. Sebelumnya spinbox menyusut
    # mengikuti layout dan nilai -35 / 1.0 / 30 jadi terpotong di layar.
    spin.setFixedWidth(width)
    spin.setFixedHeight(34)
    spin.setAlignment(Qt.AlignRight)
    return spin


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AudioSplitter - Potong Mix Jadi Lagu Satuan")
        self.resize(1020, 780)
        self.setMinimumSize(920, 680)
        self.setAcceptDrops(True)
        self.setStyleSheet(STYLE)

        self.input_path: Path | None = None
        self.duration: float = 0.0
        self.segments: list[Segment] = []
        self.worker: ExportWorker | None = None

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)

        # --- Header ---
        title = QLabel("AudioSplitter")
        title.setObjectName("title")
        subtitle = QLabel("Potong file mix jadi lagu per lagu  •  MP3 / WAV / FLAC / M4A")
        subtitle.setObjectName("subtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        # --- File input: kartu drop zone ---
        drop = QFrame()
        drop.setObjectName("dropZone")
        file_row = QHBoxLayout(drop)
        file_row.setContentsMargins(14, 12, 14, 12)
        file_row.setSpacing(12)
        self.file_label = QLabel("Belum ada file. Drag-drop file mix ke sini, atau klik Pilih File.")
        self.file_label.setWordWrap(True)
        btn_file = QPushButton("Pilih File...")
        btn_file.setObjectName("primary")
        btn_file.setFixedWidth(130)
        btn_file.clicked.connect(self.pick_file)
        file_row.addWidget(self.file_label, stretch=1)
        file_row.addWidget(btn_file)
        layout.addWidget(drop)

        self.info_label = QLabel("")
        self.info_label.setObjectName("muted")
        layout.addWidget(self.info_label)

        # --- Mode deteksi ---
        mode_box = QGroupBox("1.  Cara memotong")
        mode_layout = QVBoxLayout(mode_box)
        mode_layout.setSpacing(10)
        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Mode:"))
        self.mode_combo = QComboBox()
        self.mode_combo.setFixedHeight(34)
        self.mode_combo.addItems([
            "Otomatis - jeda sunyi (silence)",
            "Manual - daftar timestamp",
            "Bagi rata - jumlah lagu",
            "Bagi rata - per menit",
        ])
        self.mode_combo.currentIndexChanged.connect(self._update_mode_ui)
        mode_row.addWidget(self.mode_combo, stretch=1)
        mode_layout.addLayout(mode_row)

        # Pengaturan silence: tiap pengaturan dibuat kolom sendiri supaya
        # label dan angkanya tidak berdesakan dalam satu baris.
        silence_row = QHBoxLayout()
        silence_row.setSpacing(20)
        for label_text, spin in [
            ("Ambang sunyi (dB)", _spin_width(QDoubleSpinBox())),
            ("Min. jeda (detik)", _spin_width(QDoubleSpinBox())),
            ("Min. durasi lagu (detik)", _spin_width(QSpinBox())),
        ]:
            col = QVBoxLayout()
            col.setSpacing(4)
            col.addWidget(QLabel(label_text))
            col.addWidget(spin)
            silence_row.addLayout(col)
            if label_text.startswith("Ambang"):
                self.noise_spin = spin
            elif label_text.startswith("Min. jeda"):
                self.min_silence_spin = spin
            else:
                self.min_track_spin = spin
        silence_row.addStretch()
        self.noise_spin.setRange(-60, -10)
        self.noise_spin.setValue(-35)
        self.noise_spin.setSingleStep(1)
        self.min_silence_spin.setRange(0.3, 5.0)
        self.min_silence_spin.setValue(1.0)
        self.min_silence_spin.setSingleStep(0.5)
        self.min_silence_spin.setDecimals(1)
        self.min_track_spin.setRange(5, 600)
        self.min_track_spin.setValue(30)
        self.silence_widget = QWidget()
        self.silence_widget.setLayout(silence_row)
        mode_layout.addWidget(self.silence_widget)

        # Timestamp manual
        self.timestamp_edit = QPlainTextEdit()
        self.timestamp_edit.setPlaceholderText(
            "Satu waktu per baris, contoh:\n00:00\n04:32\n08:15\n12:40\n\n"
            "Boleh juga: 00:00 - Judul Lagu"
        )
        self.timestamp_edit.setMaximumHeight(110)
        mode_layout.addWidget(self.timestamp_edit)

        # Bagi rata
        equal_row = QHBoxLayout()
        equal_row.setSpacing(20)
        for label_text, spin in [
            ("Jumlah lagu", _spin_width(QSpinBox())),
            ("Menit per lagu", _spin_width(QDoubleSpinBox())),
        ]:
            col = QVBoxLayout()
            col.setSpacing(4)
            col.addWidget(QLabel(label_text))
            col.addWidget(spin)
            equal_row.addLayout(col)
            if label_text == "Jumlah lagu":
                self.count_spin = spin
            else:
                self.minutes_spin = spin
        equal_row.addStretch()
        self.count_spin.setRange(2, 200)
        self.count_spin.setValue(20)
        self.minutes_spin.setRange(1, 60)
        self.minutes_spin.setValue(5)
        self.equal_widget = QWidget()
        self.equal_widget.setLayout(equal_row)
        mode_layout.addWidget(self.equal_widget)

        btn_detect = QPushButton("Deteksi Potongan")
        btn_detect.setObjectName("primary")
        btn_detect.clicked.connect(self.detect_segments)
        mode_layout.addWidget(btn_detect)
        layout.addWidget(mode_box)
        self._update_mode_ui()

        # --- Tabel hasil ---
        section = QLabel("2.  Hasil potongan - klik nama / waktu untuk mengedit:")
        section.setStyleSheet("font-weight: 600;")
        layout.addWidget(section)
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
        self.table.setColumnWidth(2, 120)
        self.table.setColumnWidth(3, 120)
        self.table.setColumnWidth(4, 120)
        layout.addWidget(self.table, stretch=1)

        # --- Export ---
        export_box = QGroupBox("3.  Export")
        export_layout = QVBoxLayout(export_box)
        export_layout.setSpacing(10)
        out_row = QHBoxLayout()
        out_row.setSpacing(10)
        out_row.addWidget(QLabel("Folder output:"))
        self.output_edit = QLineEdit(str(Path.home() / "Music" / "AudioSplitter"))
        self.output_edit.setFixedHeight(34)
        out_row.addWidget(self.output_edit, stretch=1)
        btn_out = QPushButton("Pilih...")
        btn_out.setFixedWidth(90)
        btn_out.clicked.connect(self.pick_output_dir)
        out_row.addWidget(btn_out)
        out_row.addWidget(QLabel("Format:"))
        self.format_combo = QComboBox()
        self.format_combo.setFixedHeight(34)
        self.format_combo.setFixedWidth(96)
        self.format_combo.addItems(["mp3", "wav", "flac", "m4a"])
        out_row.addWidget(self.format_combo)
        export_layout.addLayout(out_row)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        export_layout.addWidget(self.progress)

        btn_export = QPushButton("Export Semua Lagu")
        btn_export.setObjectName("primary")
        btn_export.clicked.connect(self.export_segments)
        export_layout.addWidget(btn_export)
        layout.addWidget(export_box)

        # --- Log ---
        log_label = QLabel("Log:")
        log_label.setObjectName("muted")
        layout.addWidget(log_label)
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(84)
        layout.addWidget(self.log)

        ok, msg = check_ffmpeg_available()
        if ok:
            self._log(f"ffmpeg OK: {msg}")
        else:
            self._log(f"PERINGATAN: {msg}")
            QMessageBox.warning(
                self, "ffmpeg tidak ditemukan",
                "ffmpeg tidak ditemukan di komputer ini.\n\n"
                "Aplikasi butuh ffmpeg untuk memotong audio. "
                "Install ffmpeg dulu, atau letakkan ffmpeg.exe di folder ffmpeg/bin/.",
            )

    # --- drag & drop ---
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if urls:
            self.set_input_file(Path(urls[0].toLocalFile()))

    # --- helpers ---
    def _log(self, text: str):
        self.log.append(text)

    def _update_mode_ui(self):
        mode = self.mode_combo.currentIndex()
        self.silence_widget.setVisible(mode == 0)
        self.timestamp_edit.setVisible(mode == 1)
        self.equal_widget.setVisible(mode in (2, 3))

    def pick_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Pilih file mix",
            "", "Audio (*.mp3 *.wav *.flac *.m4a *.ogg *.aac)",
        )
        if path:
            self.set_input_file(Path(path))

    def pick_output_dir(self):
        path = QFileDialog.getExistingDirectory(self, "Pilih folder output")
        if path:
            self.output_edit.setText(path)

    def set_input_file(self, path: Path):
        if not path.exists():
            QMessageBox.warning(self, "File tidak ada", str(path))
            return
        self.input_path = path
        self.file_label.setText(f"File: {path.name}")
        try:
            self.duration = get_duration(path)
            self.info_label.setText(
                f"Durasi: {format_time(self.duration)}  |  "
                f"Ukuran: {path.stat().st_size / 1024 / 1024:.1f} MB"
            )
            self._log(f"Dibuka: {path} ({format_time(self.duration)})")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Gagal membaca file", str(exc))

    def detect_segments(self):
        if not self.input_path:
            QMessageBox.warning(self, "Belum ada file", "Pilih file mix dulu.")
            return
        mode = self.mode_combo.currentIndex()
        try:
            if mode == 0:
                self._log("Mendeteksi jeda sunyi... (ini butuh waktu untuk file 2 jam)")
                QApplication.processEvents()
                silences = detect_silences(
                    self.input_path,
                    noise_db=self.noise_spin.value(),
                    min_duration=self.min_silence_spin.value(),
                )
                self._log(f"Ditemukan {len(silences)} jeda sunyi.")
                self.segments = segments_from_silences(
                    self.duration, silences,
                    min_track_length=float(self.min_track_spin.value()),
                )
            elif mode == 1:
                timestamps = parse_timestamp_list(self.timestamp_edit.toPlainText())
                if len(timestamps) < 1:
                    QMessageBox.warning(self, "Timestamp kosong", "Isi minimal 1 waktu.")
                    return
                self.segments = segments_from_timestamps(self.duration, timestamps)
            elif mode == 2:
                self.segments = segments_equal(self.duration, count=self.count_spin.value())
            else:
                self.segments = segments_equal(
                    self.duration, minutes_per_part=self.minutes_spin.value()
                )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Gagal deteksi", str(exc))
            return

        self._fill_table()
        self._log(f"Hasil: {len(self.segments)} lagu terdeteksi.")
        if mode == 0 and len(self.segments) <= 1:
            self._log(
                "Tips: hanya 1 lagu terdeteksi. Coba naikkan ambang sunyi "
                "(misal -30 dB) atau turunkan min. jeda, atau pakai mode timestamp manual."
            )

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
            QMessageBox.warning(self, "Belum ada file", "Pilih file mix dulu.")
            return
        if self.table.rowCount() == 0:
            QMessageBox.warning(self, "Belum ada potongan", "Klik 'Deteksi Potongan' dulu.")
            return
        try:
            segments = self._read_table_segments()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Waktu tidak valid", str(exc))
            return

        output_dir = self.output_edit.text().strip()
        if not output_dir:
            QMessageBox.warning(self, "Folder output kosong", "Pilih folder output.")
            return

        self.progress.setVisible(True)
        self.progress.setMaximum(len(segments))
        self.progress.setValue(0)
        self.worker = ExportWorker(
            self.input_path, segments, Path(output_dir), self.format_combo.currentText()
        )
        self.worker.progress.connect(self._on_export_progress)
        self.worker.finished_ok.connect(self._on_export_done)
        self.worker.failed.connect(self._on_export_failed)
        self.worker.start()
        self._log(f"Mengexport {len(segments)} lagu ke {output_dir} ...")

    def _on_export_progress(self, i, total, name):
        self.progress.setMaximum(total)
        self.progress.setValue(i)
        self._log(f"[{i}/{total}] {name}")

    def _on_export_done(self, results):
        self.progress.setVisible(False)
        self._log(f"Selesai! {len(results)} file berhasil dibuat.")
        QMessageBox.information(
            self, "Selesai",
            f"Berhasil export {len(results)} lagu ke:\n{self.output_edit.text()}",
        )

    def _on_export_failed(self, msg):
        self.progress.setVisible(False)
        self._log(f"Gagal: {msg}")
        QMessageBox.warning(self, "Export gagal", msg)


def main():
    app = QApplication([])
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    window = MainWindow()
    window.show()
    app.exec()


if __name__ == "__main__":
    main()
