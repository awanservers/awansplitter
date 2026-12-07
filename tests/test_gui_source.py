"""Pemeriksaan statis kode GUI.

Render PySide6 tidak bisa dites di VM (butuh libEGL), tapi kesalahan API
seperti `QBoxLayout.addLayout(..., alignment=...)` yang bikin aplikasi
crash saat startup (v0.3.2) bisa ditangkap dengan memeriksa sumbernya.
"""

import re
from pathlib import Path

GUI = Path(__file__).resolve().parent.parent / "app" / "gui.py"


def test_addlayout_tanpa_alignment():
    # QBoxLayout.addLayout(layout, stretch) tidak menerima keyword alignment.
    src = GUI.read_text(encoding="utf-8")
    bad = [
        line.strip()
        for line in src.splitlines()
        if "addLayout(" in line and "alignment" in line
    ]
    assert not bad, f"addLayout dengan alignment tidak didukung Qt: {bad}"


def test_tidak_ada_spinbox():
    # Spinbox tidak tampil benar di build Windows, semua angka pakai combo.
    src = GUI.read_text(encoding="utf-8")
    assert "QSpinBox(" not in src
    assert "QDoubleSpinBox(" not in src
