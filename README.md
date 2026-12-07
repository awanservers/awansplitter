# AudioSplitter

Aplikasi Windows untuk memotong file audio mix (misal 1 file 2 jam berisi 20 lagu) menjadi lagu per lagu secara otomatis.

![Windows](https://img.shields.io/badge/Windows-10%2F11-blue) ![Python](https://img.shields.io/badge/Python-3.11-green)

## Download (user)

1. Buka tab **Releases** di repo ini.
2. Download `AudioSplitter.exe` dari release terbaru.
3. Jalankan, tidak perlu install. Pertama kali Windows mungkin menampilkan SmartScreen, klik **More info > Run anyway**.

> Catatan: file exe cukup besar (80-100 MB) karena sudah berisi Python + ffmpeg di dalamnya.

## Cara pakai

1. Pilih atau drag-drop file mix (MP3 / WAV / FLAC / M4A).
2. Pilih mode potong:
   - **Otomatis - jeda sunyi**: cocok kalau antar lagu ada jeda hening 0,5-2 detik. Atur ambang sunyi (default -35 dB) dan min. jeda (default 1 detik).
   - **Manual - daftar timestamp**: paste daftar waktu, satu per baris. Contoh:
     ```
     00:00
     04:32
     08:15
     ```
   - **Bagi rata**: bagi jadi N lagu, atau potong tiap X menit.
3. Klik **Deteksi Potongan**, lalu cek tabel. Nama, waktu mulai, dan waktu akhir bisa diklik untuk diedit.
4. Pilih folder output dan format (MP3 / WAV / FLAC / M4A), klik **Export Semua Lagu**.
5. Hasilnya: `01 - Lagu 1.mp3`, `02 - Lagu 2.mp3`, dst.

### Tips kalau hasil deteksi meleset

- Hanya 1 lagu terdeteksi: naikkan ambang sunyi (misal -30 dB) atau turunkan min. jeda.
- Satu lagu terpotong jadi 2: naikkan **Min. durasi lagu** (misal 60 detik).
- DJ mix yang nyambung terus tanpa jeda: mode otomatis tidak akan akurat. Pakai mode timestamp manual, itu paling bisa diandalkan.

## Jalankan dari source (developer)

Butuh Python 3.11+ dan ffmpeg di PATH.

```bash
git clone https://github.com/<username>/audio-splitter.git
cd audio-splitter
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Tes logika:

```bash
pip install pytest
python -m pytest tests/ -v
```

## Build EXE lokal (Windows)

```bash
pip install -r requirements.txt
# letakkan ffmpeg.exe + ffprobe.exe di folder ffmpeg/bin/
pyinstaller --noconfirm --clean --windowed --onefile --name AudioSplitter --add-binary "ffmpeg/bin/ffmpeg.exe;." --add-binary "ffmpeg/bin/ffprobe.exe;." main.py
# hasil di dist/AudioSplitter.exe
```

## Build otomatis via GitHub Actions

Workflow ada di `.github/workflows/build-windows.yml`.

- Setiap push tag `v*` (contoh `v0.1.0`) akan build EXE di `windows-latest` dan membuat GitHub Release otomatis dengan file `AudioSplitter.exe` terlampir.
- Bisa juga dijalankan manual dari tab **Actions > Build Windows EXE > Run workflow**, hasilnya ada di Artifacts.

```bash
git tag v0.1.0
git push origin v0.1.0
```

## Struktur proyek

```
audio-splitter/
  main.py                  # entry point
  app/
    gui.py                 # tampilan PySide6
    splitter.py            # logika segmen + export
    ffmpeg_utils.py        # durasi, silencedetect, parsing waktu
  tests/
    test_splitter.py
  .github/workflows/
    build-windows.yml      # build EXE + Release otomatis
```

## Teknologi

- Python 3.11, PySide6 (Qt) untuk GUI
- ffmpeg / ffprobe untuk deteksi sunyi dan pemotongan audio
- PyInstaller untuk packaging jadi EXE
- GitHub Actions untuk CI/CD Windows

## Lisensi

MIT. ffmpeg dilisensikan terpisah (GPL/LGPL tergantung build yang dipakai, lihat gyan.dev).
