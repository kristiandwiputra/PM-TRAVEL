# Eksperimen offline AI ETA Hajimena–Tanjung Karang

Folder ini terpisah dari backend produksi. **Tidak ada integrasi ke website, MQTT, database, atau firmware.** Data input berasal dari `../eta_preprocessed/`; script hanya membacanya. Tidak ada preprocessing ulang atau data sintetis.

## Jalankan ulang

Dari PowerShell, dengan direktori kerja `D:\Proyek Mandiri\PM-TRAVEL` dan environment lokal yang dependensinya sudah terpasang:

```powershell
& '.\.venv\Scripts\python.exe' '.\backend\experiments\eta_hajimena_tanjungkarang_training\run_experiment.py'
```

Dependensi eksperimen tercatat di `requirements.txt`. Jika environment baru belum memilikinya, instal dependensi tersebut di environment yang dipilih sebelum menjalankan perintah di atas. Script deterministik (`random_state=42`) dan menulis ulang **hanya** file hasil di `outputs/` serta `final_report.md`.

## Desain evaluasi

- Pisah arah. Data utama: tiga perjalanan malam H→TK dan tiga perjalanan malam TK→H. `day-1` hanya perbandingan tambahan pada arah TK→H. `day-2` dan `day-3` dikecualikan.
- `LeaveOneGroupOut(run_id)`: satu perjalanan utuh testing; durasi baseline dihitung hanya dari perjalanan training fold tersebut.
- Tiga metode: baseline median durasi perjalanan training, Random Forest Regressor, dan Gradient Boosting Regressor. Parameter tetap; tidak ada tuning pada hasil uji.
- Dua jam evaluasi: `observed_wib` dan `available_at_wib`. Paket yang baru diterima saat/setelah finis sudah dibuang oleh preprocessing. Saat diterima server, ETA prediksi dan target dikurangi usia posisi GPS dengan batas minimum nol.
- Kesalahan dihitung per sampel dan per perjalanan; MAE setara per perjalanan adalah ukuran utama yang dilaporkan, sementara R² snapshot hanya pelengkap.

## Hasil

| File/folder | Isi |
|---|---|
| `final_report.md` | Laporan lengkap, tabel metrik, contoh ETA, keterbatasan, rekomendasi |
| `outputs/oof_predictions.csv` | Seluruh prediksi out-of-fold dan error observed/live |
| `outputs/training_folds.csv` | Pembagian run training/testing tiap fold |
| `outputs/per_run_metrics.csv` | MAE, RMSE, R², median/max error tiap perjalanan |
| `outputs/aggregate_metrics.csv` | Metrik gabungan dan MAE setara per perjalanan |
| `outputs/phase_metrics.csv` | Metrik fase awal, tengah, akhir |
| `outputs/fold_feature_importance.csv` | Importance pada model training tiap fold |
| `outputs/figures/` | Sembilan grafik PNG dari prediksi held-out dan importance fold |
| `outputs/models/` | Enam model **refit** `.joblib` beserta metadata JSON; bukan model cross-validation |
| `outputs/input_hashes.json` | SHA-256 input yang digunakan |

Model refit hanya kandidat eksperimen. **Jangan deploy** sebelum definisi titik tiba, event start perjalanan, dan evaluasi pada hari baru diverifikasi. File Joblib hanya boleh dimuat dari sumber tepercaya.

## Laporan metrik untuk dosen tanpa training ulang

Setelah `outputs/oof_predictions.csv` tersedia, jalankan hanya perhitungan metrik tambahan berikut:

```powershell
& '.\.venv\Scripts\python.exe' '.\backend\experiments\eta_hajimena_tanjungkarang_training\accuracy_report.py'
```

Perintah ini **tidak melatih model**. Hasilnya: `accuracy_report_for_dosen.md`, `outputs/accuracy_evaluation/accuracy_summary.csv`, `per_run_accuracy_metrics.csv`, dan dua grafik persentase dalam batas toleransi. MAPE memakai target aktual minimal 60 detik; jumlah target yang dikecualikan dilaporkan.
