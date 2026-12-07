"""GUI AudioSplitter - PySide6.

Alur pakai:
1. Pilih / drag-drop file mix (MP3/WAV/FLAC)
2. Pilih mode deteksi, atur parameter, klik 'Deteksi Potongan'
3. Cek & edit tabel (nama, mulai, akhir) kalau ada yang meleset
4. Pilih folder output + format, klik 'Export Semua'
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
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


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AudioSplitter - Potong Mix Jadi Lagu Satuan")
        self.resize(900, 700)
        self.setAcceptDrops(True)

        self.input_path: Path | None = None
        self.duration: float = 0.0
        self.segments: list[Segment] = []
        self.worker: ExportWorker | None = None

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        # --- File input ---
        file_row = QHBoxLayout()
        self.file_label = QLabel("Belum ada file. Drag-drop file mix ke sini, atau klik Pilih File.")
        self.file_label.setWordWrap(True)
        btn_file = QPushButton("Pilih File...")
        btn_file.clicked.connect(self.pick_file)
        file_row.addWidget(self.file_label, stretch=1)
        file_row.addWidget(btn_file)
        layout.addLayout(file_row)

        self.info_label = QLabel("")
        layout.addWidget(self.info_label)

        # --- Mode deteksi ---
        mode_box = QGroupBox("1. Cara memotong")
        mode_layout = QVBoxLayout(mode_box)
        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Mode:"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItems([
            "Otomatis - jeda sunyi (silence)",
            "Manual - daftar timestamp",
            "Bagi rata - jumlah lagu",
            "Bagi rata - per menit",
        ])
        self.mode_combo.currentIndexChanged.connect(self._update_mode_ui)
        mode_row.addWidget(self.mode_combo, stretch=1)
        mode_layout.addLayout(mode_row)

        # Pengaturan silence
        silence_row = QHBoxLayout()
        silence_row.addWidget(QLabel("Ambang sunyi (dB):"))
        self.noise_spin = QDoubleSpinBox()
        self.noise_spin.setRange(-60, -10)
        self.noise_spin.setValue(-35)
        self.noise_spin.setSingleStep(1)
        silence_row.addWidget(self.noise_spin)
        silence_row.addWidget(QLabel("Min. jeda (detik):"))
        self.min_silence_spin = QDoubleSpinBox()
        self.min_silence_spin.setRange(0.3, 5.0)
        self.min_silence_spin.setValue(1.0)
        self.min_silence_spin.setSingleStep(0.5)
        silence_row.addWidget(self.min_silence_spin)
        silence_row.addWidget(QLabel("Min. durasi lagu (detik):"))
        self.min_track_spin = QSpinBox()
        self.min_track_spin.setRange(5, 600)
        self.min_track_spin.setValue(30)
        silence_row.addWidget(self.min_track_spin)
        silence_row.addStretch()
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
        equal_row.addWidget(QLabel("Jumlah lagu:"))
        self.count_spin = QSpinBox()
        self.count_spin.setRange(2, 200)
        self.count_spin.setValue(20)
        equal_row.addWidget(self.count_spin)
        equal_row.addWidget(QLabel("atau menit per lagu:"))
        self.minutes_spin = QDoubleSpinBox()
        self.minutes_spin.setRange(1, 60)
        self.minutes_spin.setValue(5)
        equal_row.addWidget(self.minutes_spin)
        equal_row.addStretch()
        self.equal_widget = QWidget()
        self.equal_widget.setLayout(equal_row)
        mode_layout.addWidget(self.equal_widget)

        btn_detect = QPushButton("Deteksi Potongan")
        btn_detect.clicked.connect(self.detect_segments)
        mode_layout.addWidget(btn_detect)
        layout.addWidget(mode_box)
        self._update_mode_ui()

        # --- Tabel hasil ---
        layout.addWidget(QLabel("2. Hasil potongan - klik nama / waktu untuk mengedit:"))
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["No", "Nama", "Mulai", "Akhir", "Durasi"])
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, stretch=1)

        # --- Export ---
        export_box = QGroupBox("3. Export")
        export_layout = QVBoxLayout(export_box)
        out_row = QHBoxLayout()
        out_row.addWidget(QLabel("Folder output:"))
        self.output_edit = QLineEdit(str(Path.home() / "Music" / "AudioSplitter"))
        out_row.addWidget(self.output_edit, stretch=1)
        btn_out = QPushButton("Pilih...")
        btn_out.clicked.connect(self.pick_output_dir)
        out_row.addWidget(btn_out)
        out_row.addWidget(QLabel("Format:"))
        self.format_combo = QComboBox()
        self.format_combo.addItems(["mp3", "wav", "flac", "m4a"])
        out_row.addWidget(self.format_combo)
        export_layout.addLayout(out_row)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        export_layout.addWidget(self.progress)

        btn_export = QPushButton("Export Semua Lagu")
        btn_export.clicked.connect(self.export_segments)
        export_layout.addWidget(btn_export)
        layout.addWidget(export_box)

        # --- Log ---
        layout.addWidget(QLabel("Log:"))
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(110)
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
    window = MainWindow()
    window.show()
    app.exec()


if __name__ == "__main__":
    main()
