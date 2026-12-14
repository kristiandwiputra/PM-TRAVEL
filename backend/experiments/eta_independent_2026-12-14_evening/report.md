# Independent testing kedua: ETA sore 14 Desember 2026

## Provenance dan metode

- PostgreSQL produksi dibaca **read-only** pada `observed_at` UTC 09:58-11:38 (WIB 16:58-18:38). CSV konteks: 425 baris, SHA-256 `d4d2bec71c896f799e57c5dace43d3be23830b4bf7778187ead648774275038b`. Paket yang baru diterima setelah finis tetap berada di ekspor.
- Empat waktu start/finish manual hanya berketelitian menit. Label nominal dipakai untuk angka utama; `label_sensitivity.csv` menguji beberapa kemungkinan detiknya. Ini bukan pembuktian waktu tiba tepat pada detik 00.
- Snapshot memakai fungsi preprocessing yang sama dari eksperimen dini hari: tujuan tetap, Haversine, rolling enam fix, jarak kumulatif dari paket yang tersedia sebelum prediksi, dan urutan delapan fitur sama. `finish` hanya untuk target.
- Model Joblib RF/GB refit dimuat untuk inferensi saja; tidak ada fit/tuning dengan data baru. Baseline median durasi berasal dari perjalanan training lama.
- Evaluasi observed dan live memakai snapshot yang diterima server **sebelum finis** agar perbandingan adil dengan eksperimen pertama. Paket diterima sesudah finis diaudit di CSV mentah, bukan dihitung sebagai prediksi live. Metrik live hanya untuk posisi usia <=60 detik.
- R² adalah koefisien determinasi, bukan persentase accuracy. MAPE mengecualikan target <60 detik agar tidak didominasi pembagian mendekati nol. Unit independen adalah *perjalanan*, bukan setiap titik GPS.

## Validasi perjalanan

| Trip | Arah | GPS/ekspektasi | Lengkap | Gap maks | Boot/berganti | Lag maks | >30 dtk | Segar <=30 dtk | Diterima seusai finis | Duplikat / OOO / invalid | Awal/akhir dari referensi | Kelas |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1.1 | Hajimena -> Tanjung Karang | 34/72 | 47.2% | 279 dtk | 4/3 | 25.2 dtk | 0 | 100.0% | 0 | 0/0/0 | 93/339 m | exploratory_network_gaps |
| 1.2 | Tanjung Karang -> Hajimena | 74/108 | 68.5% | 155 dtk | 4/3 | 40.4 dtk | 4 | 94.6% | 2 | 0/0/0 | 100/151 m | exploratory_network_gaps |
| 2.1 | Hajimena -> Tanjung Karang | 62/90 | 68.9% | 118 dtk | 4/3 | 59.9 dtk | 10 | 83.9% | 0 | 0/0/0 | 38/36 m | exploratory_network_gaps |
| 2.2 | Tanjung Karang -> Hajimena | 48/78 | 61.5% | 130 dtk | 3/2 | 70.0 dtk | 11 | 77.1% | 0 | 0/0/0 | 28/1729 m | exploratory_network_gaps |

Kelas ditentukan **tanpa melihat prediksi model**: kandidat utama bila start/finish dekat referensi (<=500 m atau GPS pada menit finis mencapai <=100 m), kelengkapan >=70%, gap <=90 detik, dan GPS valid. Yang tidak memenuhi tetap dievaluasi eksploratif, bukan dibuang karena error model. Titik referensi adalah koordinat perencanaan, bukan geofence kedatangan yang diverifikasi fisik.
Keempat perjalanan saat ini **eksploratif** akibat gap GPS 118–279 detik dan kelengkapan 47–69%. Pada trip 2.2 titik terakhir *sebelum* 18:23:00 masih sekitar 1,7 km dari referensi Hajimena, tetapi GPS yang kembali pada 18:23:26–56 mencapai dekat referensi **di dalam menit kedatangan**. Jadi catatan 18:23 masuk akal pada resolusi menit, namun detik sebenarnya tidak diketahui; skor sensitif pada label nominal 18:23:00 dan paket setelahnya tidak dihitung live.
Duplikat `message_id`, sequence duplikat, GPS invalid, dan out-of-order tersedia per trip di `validation_summary.csv`. Pergantian boot adalah bukti sesi perangkat berubah, **bukan** bukti sebab reset tanpa log serial.

## Catatan keterlambatan manual vs database

| Trip | Menit catatan | GPS diamati/ekspektasi | Kekurangan nominal | Gap terpanjang | Lag >30 dtk | Lag maks |
|---|---|---:|---:|---:|---:|---:|
| 1.1 | 17:14-17:19 | 8/36 | 28 | 279 dtk | 0 | 11.3 |
| 1.1 | 17:20-17:22 | 10/18 | 8 | 91 dtk | 0 | 25.2 |
| 1.2 | 17:27-17:27 | 2/6 | 4 | 45 dtk | 0 | 21.8 |
| 1.2 | 17:33-17:35 | 7/18 | 11 | 84 dtk | 0 | 26.5 |
| 1.2 | 17:36-17:37 | 1/12 | 11 | 114 dtk | 0 | 12.5 |
| 2.1 | 17:57-17:59 | 8/18 | 10 | 118 dtk | 0 | 22.7 |
| 2.1 | 18:00-18:02 | 5/18 | 13 | 104 dtk | 0 | 25.1 |
| 2.1 | 18:03-18:04 | 7/12 | 5 | 55 dtk | 0 | 12.5 |
| 2.2 | 18:14-18:15 | 4/12 | 8 | 85 dtk | 0 | 2.0 |
| 2.2 | 18:19-18:22 | 2/24 | 22 | 123 dtk | 0 | 22.8 |

Rentang manual adalah perkiraan menit kejadian. `17:27-17:27` berarti kejadian dalam menit 17:27, bukan jeda 0 detik. Banyak jendela menunjukkan **kekurangan titik/gap**, bukan paket tersimpan dengan lag >30 detik; database saja tidak membuktikan apakah paket hilang, tertahan di FIFO perangkat, atau belum pernah dihasilkan. Ekspektasi 10 detik adalah nominal, sehingga offset sampling dapat memengaruhi hitungan satu titik.

## Metrik pengujian baru per perjalanan

| Trip | Waktu | Metode | n | MAE dtk | RMSE dtk | R² | MAPE % | Median AE | Bias dtk | <=30 dtk | <=60 dtk | <=120 dtk | ETA live tersedia |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1.1 | observed | median_duration_baseline | 34 | 120.0 | 120.0 | 0.748 | 66.6 | 120.0 | +120.0 | 0.0% | 0.0% | 100.0% | 58.3% |
| 1.1 | live | median_duration_baseline | 34 | 120.0 | 120.0 | 0.749 | 69.1 | 120.0 | +120.0 | 0.0% | 0.0% | 91.2% | 58.3% |
| 1.1 | observed | random_forest | 34 | 22.1 | 27.1 | 0.987 | 9.0 | 20.7 | +21.6 | 70.6% | 97.1% | 100.0% | 58.3% |
| 1.1 | live | random_forest | 34 | 22.1 | 27.1 | 0.987 | 9.3 | 20.7 | +21.6 | 70.6% | 97.1% | 100.0% | 58.3% |
| 1.1 | observed | gradient_boosting | 34 | 23.4 | 27.4 | 0.987 | 13.0 | 20.5 | +22.8 | 67.6% | 100.0% | 100.0% | 58.3% |
| 1.1 | live | gradient_boosting | 34 | 23.4 | 27.4 | 0.987 | 13.4 | 20.5 | +22.8 | 67.6% | 100.0% | 100.0% | 58.3% |
| 1.2 | observed | median_duration_baseline | 72 | 214.8 | 222.8 | 0.526 | 51.9 | 240.0 | -214.8 | 1.4% | 5.6% | 13.9% | 74.1% |
| 1.2 | live | median_duration_baseline | 72 | 213.9 | 222.3 | 0.532 | 52.8 | 240.0 | -213.9 | 1.4% | 5.6% | 15.3% | 74.1% |
| 1.2 | observed | random_forest | 72 | 69.5 | 93.6 | 0.916 | 13.2 | 55.9 | -36.2 | 26.4% | 62.5% | 83.3% | 74.1% |
| 1.2 | live | random_forest | 72 | 69.5 | 93.6 | 0.917 | 13.6 | 55.9 | -36.2 | 26.4% | 62.5% | 83.3% | 74.1% |
| 1.2 | observed | gradient_boosting | 72 | 76.8 | 104.3 | 0.896 | 15.1 | 58.0 | -42.1 | 27.8% | 50.0% | 83.3% | 74.1% |
| 1.2 | live | gradient_boosting | 72 | 76.8 | 104.3 | 0.897 | 15.5 | 58.0 | -42.1 | 27.8% | 50.0% | 83.3% | 74.1% |
| 2.1 | observed | median_duration_baseline | 62 | 57.1 | 58.0 | 0.962 | 20.2 | 60.0 | -57.1 | 4.8% | 100.0% | 100.0% | 76.7% |
| 2.1 | live | median_duration_baseline | 62 | 55.2 | 56.7 | 0.964 | 18.2 | 60.0 | -55.2 | 8.1% | 96.8% | 100.0% | 76.7% |
| 2.1 | observed | random_forest | 62 | 59.7 | 69.0 | 0.947 | 14.0 | 67.6 | -57.8 | 33.9% | 41.9% | 100.0% | 76.7% |
| 2.1 | live | random_forest | 62 | 59.7 | 69.0 | 0.946 | 13.7 | 67.6 | -57.8 | 33.9% | 41.9% | 100.0% | 76.7% |
| 2.1 | observed | gradient_boosting | 62 | 61.5 | 74.1 | 0.939 | 12.8 | 60.5 | -58.3 | 32.3% | 48.4% | 98.4% | 76.7% |
| 2.1 | live | gradient_boosting | 62 | 61.5 | 74.1 | 0.938 | 13.3 | 60.5 | -58.3 | 32.3% | 48.4% | 98.4% | 76.7% |
| 2.2 | observed | median_duration_baseline | 48 | 60.0 | 60.0 | 0.891 | 14.7 | 60.0 | +60.0 | 0.0% | 100.0% | 100.0% | 69.2% |
| 2.2 | live | median_duration_baseline | 46 | 60.0 | 60.0 | 0.900 | 15.7 | 60.0 | +60.0 | 0.0% | 95.7% | 100.0% | 69.2% |
| 2.2 | observed | random_forest | 48 | 106.3 | 111.3 | 0.625 | 25.9 | 108.5 | +106.3 | 0.0% | 10.4% | 70.8% | 69.2% |
| 2.2 | live | random_forest | 46 | 106.6 | 111.8 | 0.653 | 27.6 | 108.9 | +106.6 | 0.0% | 10.9% | 69.6% | 69.2% |
| 2.2 | observed | gradient_boosting | 48 | 87.3 | 93.7 | 0.735 | 21.4 | 87.8 | +87.3 | 4.2% | 25.0% | 85.4% | 69.2% |
| 2.2 | live | gradient_boosting | 46 | 87.3 | 93.9 | 0.755 | 22.8 | 88.4 | +87.3 | 4.3% | 26.1% | 84.8% | 69.2% |

Akurasi prediksi dihitung **hanya saat ETA tersedia**; kolom terakhir adalah persentase tick 10 detik yang punya posisi usia <=60 detik. Nilai ini bukan accuracy. Grafik 10 memperlihatkan periode tanpa ETA. Paket usia >60 dtk tidak menghasilkan ETA live.

## Agregasi arah (perjalanan bobot sama)

| Arah | Metode | Waktu | Scope | Trip | MAE rata-rata trip | MAE berbobot titik |
|---|---|---|---|---:|---:|---:|
| Hajimena -> Tanjung Karang | median_duration_baseline | observed | all | 2 | 88.5 | 79.4 |
| Hajimena -> Tanjung Karang | median_duration_baseline | live | all | 2 | 87.6 | 78.1 |
| Hajimena -> Tanjung Karang | random_forest | observed | all | 2 | 40.9 | 46.4 |
| Hajimena -> Tanjung Karang | random_forest | live | all | 2 | 40.9 | 46.4 |
| Hajimena -> Tanjung Karang | gradient_boosting | observed | all | 2 | 42.5 | 48.0 |
| Hajimena -> Tanjung Karang | gradient_boosting | live | all | 2 | 42.5 | 48.0 |
| Tanjung Karang -> Hajimena | median_duration_baseline | observed | all | 2 | 137.4 | 152.9 |
| Tanjung Karang -> Hajimena | median_duration_baseline | live | all | 2 | 137.0 | 153.9 |
| Tanjung Karang -> Hajimena | random_forest | observed | all | 2 | 87.9 | 84.3 |
| Tanjung Karang -> Hajimena | random_forest | live | all | 2 | 88.1 | 84.0 |
| Tanjung Karang -> Hajimena | gradient_boosting | observed | all | 2 | 82.1 | 81.0 |
| Tanjung Karang -> Hajimena | gradient_boosting | live | all | 2 | 82.0 | 80.9 |

## Sensitivitas label menit

Skenario menggeser detik start dan finis dalam menit yang dicatat, lalu membangun ulang snapshot dan inferensi tanpa mengubah artefak. Hasil adalah **rentang sensitivitas**, bukan klaim bahwa salah satu detik benar-benar terjadi.
| Trip | Metode | MAE live minimum–maksimum lintas skenario |
|---|---|---:|
| 1.1 | median_duration_baseline | 61.0–179.0 detik |
| 1.1 | random_forest | 13.0–43.3 detik |
| 1.1 | gradient_boosting | 17.2–54.4 detik |
| 1.2 | median_duration_baseline | 164.2–248.0 detik |
| 1.2 | random_forest | 63.6–88.7 detik |
| 1.2 | gradient_boosting | 69.9–97.4 detik |
| 2.1 | median_duration_baseline | 1.0–106.2 detik |
| 2.1 | random_forest | 56.2–107.8 detik |
| 2.1 | gradient_boosting | 61.5–108.9 detik |
| 2.2 | median_duration_baseline | 1.0–119.0 detik |
| 2.2 | random_forest | 49.3–118.1 detik |
| 2.2 | gradient_boosting | 36.5–93.0 detik |

## Kesimpulan dan tindak lanjut

RF unggul dari baseline pada rerata dua trip H→TK (40,9 vs 87,6 detik) dan TK→H (88,1 vs 137,0 detik), tetapi **kalah dari baseline pada trip 2.1 dan 2.2**. GB sedikit lebih baik daripada RF pada rerata TK→H sore (82,0 vs 88,1 detik). Karena semua trip sore bersifat eksploratif dan waktu tiba berketelitian menit, hasil ini belum cukup untuk memilih atau mengganti model produksi.
Perbandingan training, LOGO, uji dini hari, dan uji sore ada di `OVERFITTING_AUDIT.md` serta `overfitting_analysis.csv`. Jangan memilih hyperparameter dari uji baru. Pengumpulan berikutnya perlu waktu start/finis berketelitian detik, verifikasi geofence tujuan, dan pengujian pada hari/jam berbeda; catat log jaringan/ACK untuk memisahkan kegagalan model dari keterlambatan SIM800L.

## Berkas

`gps_raw_context_2026-12-14_evening.csv`, `raw_*.csv`, `features.csv`, `predictions.csv`, `validation_summary.csv`, `manual_delay_evidence.csv`, `metrics.csv`, `aggregate_metrics.csv`, `live_availability.csv`, `overfitting_analysis.csv`, `label_sensitivity.csv`, `learning_curve.csv`, `ablation.csv`, `model_hashes_before_after.json`, 12 PNG di `figures/`, dan script ini.

Jalankan ulang: `python backend/experiments/eta_independent_2026-12-14_evening/run_evening.py` memakai `.venv` proyek, setelah CSV mentah tersedia lokal. Tidak mengakses atau menulis database.
