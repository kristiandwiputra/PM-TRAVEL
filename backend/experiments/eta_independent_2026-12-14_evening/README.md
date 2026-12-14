# Independent testing ETA sore, 14 Desember 2026

Dataset mentah adalah ekspor baca-saja 425 baris GPS PMT-001 berdasarkan `observed_at` UTC 09:58–11:38. Query persisnya ada di [export_gps_readonly.sql](./export_gps_readonly.sql). CSV tersebut mencakup paket yang diterima setelah finis. Tidak ada perubahan pada database atau model utama.

Jalankan ulang dari root proyek menggunakan interpreter `.venv`:

```powershell
& '.\.venv\Scripts\python.exe' 'backend\experiments\eta_independent_2026-12-14_evening\run_evening.py'
```

Script memerlukan `gps_raw_context_2026-12-14_evening.csv` di folder ini dan memuat artefak Joblib lama tanpa memodifikasinya. Clone model terpisah pada `learning_curve.csv` dan `ablation.csv` hanya dilatih dari data training **lama**, bukan dari perjalanan baru. `report.md` dan `OVERFITTING_AUDIT.md` menjelaskan hasil dan batasannya.

CSV mentah, titik GPS, dan prediksi per titik mengandung riwayat lokasi perangkat. Jangan unggah ke repositori publik tanpa keputusan berbagi data yang jelas.
