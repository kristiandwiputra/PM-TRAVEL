# Independent testing 14 Desember 2026

`report.md`, grafik, dan CSV agregat di folder ini berasal dari pengujian model refit pada dua perjalanan baru. Model tidak dilatih ulang.

CSV GPS mentah, fitur per titik, prediksi per titik, dan ketersediaan per 10 detik disimpan **lokal saja** karena merekam jejak lokasi dan pengenal perangkat. File tersebut tidak ikut commit/push. Script `run_independent_test.py` dapat dijalankan ulang setelah pemilik data menaruh ekspor baca-saja bernama `gps_raw_context_2026-12-14.csv` di folder ini. Jangan mengirim jejak lokasi mentah ke repositori tanpa persetujuan berbagi data yang jelas.

Hasil utama: perjalanan H->TK hanya eksploratif (GPS tidak lengkap); perjalanan TK->H bersyarat pada catatan waktu tiba berketelitian menit. Lihat `report.md` untuk metrik dan batasan.
