# Laporan akhir eksperimen AI ETA PM-TRAVEL

**Status: eksperimen offline, belum terintegrasi ke website/produksi.** Semua angka evaluasi berasal dari prediksi out-of-fold pada perjalanan yang tidak dipakai melatih fold tersebut. Model `.joblib` adalah **refit terpisah** sesudah evaluasi, bukan model fold uji.

## 1. Dataset dan alur

Sumber ialah CSV di `../eta_preprocessed/`. Script membaca seluruh lima dataset, laporan preprocessing, statistik fitur, dan contoh baris; hash tiap input tercatat di `input_hashes.json`. Tidak ada preprocessing ulang, query AWS, data sintetis, atau perubahan CSV sumber.

| Varian | Arah | Run | Snapshot |
|---|---|---|---|
| H→TK utama | Hajimena -> Tanjung Karang | 1.1, 2.1, 3.1 | 257 |
| TK→H utama | Tanjung Karang -> Hajimena | 1.2, 2.2, 3.2 | 258 |
| TK→H + day-1 | Tanjung Karang -> Hajimena | 1.2, 2.2, 3.2, day-1 | 338 |

Kandidat utama: `1.1`, `2.1`, `3.1` untuk H→TK dan `1.2`, `2.2`, `3.2` untuk TK→H. `day-1` hanya perbandingan bersyarat. `day-2` ditahan (identitas kendaraan/protokol kecepatan), `day-3` dikeluarkan (tiba tidak terverifikasi). Perjalanan malam saling berdekatan dalam satu sesi; snapshot GPS bukan observasi independen.

## 2. Delapan fitur dan satu target

| Fitur | Sumber/arti |
|---|---|
| latitude, longitude | Koordinat GPS yang telah sampai server |
| speed_kmh | Kecepatan GPS saat itu |
| distance_to_destination_m | Jarak garis lurus ke koordinat referensi tujuan yang sudah ada sebelum uji |
| elapsed_seconds | Waktu GPS sejak start manual; memerlukan event start jika kelak dipakai live |
| hour_of_day | Jam WIB saat GPS diamati |
| rolling_avg_speed | Rata-rata kecepatan titik saat ini dan riwayat yang sudah diterima |
| cumulative_distance_m | Jarak kumulatif dari titik yang sudah diterima pada perjalanan itu |

Target: `remaining_time_seconds = finish_wib − observed_wib`. `finish_wib`, durasi penuh, `run_id`, dan metadata identitas **bukan fitur model**. Satu run utuh menjadi testing pada setiap fold `LeaveOneGroupOut`, terpisah per arah. Tidak ada scaler/transformasi yang dipelajari dari testing; pohon menerima fitur numerik langsung.

## 3. Model dan parameter

- **Random Forest Regressor:** banyak pohon keputusan belajar dari bootstrap data; prediksi adalah rerata hasil pohon. Parameter: `n_estimators=150`, `max_depth=4`, `min_samples_leaf=8`, `max_features=0.75`, `random_state=42`, `n_jobs=1`.
- **Gradient Boosting Regressor:** pohon kecil ditambahkan bertahap untuk memperbaiki residual prediksi sebelumnya. Parameter: `n_estimators=100`, `learning_rate=0.05`, `max_depth=2`, `min_samples_leaf=8`, `subsample=1.0`, `random_state=42`.
- **Baseline tanpa AI:** median **durasi unik per perjalanan training** dikurangi `elapsed_seconds`, minimum nol. Perjalanan testing tidak ikut menentukan median. Parameter dipilih sebelum melihat hasil, tanpa tuning/hyperparameter search.

## 4. Evaluasi out-of-fold

MAE/RMSE/median/max ditampilkan dalam **menit**; R² dihitung atas snapshot dalam varian tersebut dan mudah menyesatkan karena titik per perjalanan saling berkorelasi. `MAE setara/run` ialah rata-rata MAE perjalanan dengan bobot yang sama, metrik utama untuk perbandingan awal.

| Varian | Jam | Metode | MAE | RMSE | MedAE | MaksAE | R² | MAE setara/run |
|---|---|---|---|---|---|---|---|---|
| H→TK utama | server | Gradient Boosting | 0.88 | 1.02 | 0.75 | 3.02 | 0.940 | 0.87 |
| H→TK utama | server | Baseline median | 1.63 | 1.84 | 2.00 | 2.50 | 0.803 | 1.61 |
| H→TK utama | server | Random Forest | 0.78 | 0.96 | 0.76 | 3.13 | 0.947 | 0.77 |
| H→TK utama | GPS | Gradient Boosting | 0.88 | 1.02 | 0.75 | 3.02 | 0.942 | 0.87 |
| H→TK utama | GPS | Baseline median | 1.63 | 1.84 | 2.00 | 2.50 | 0.809 | 1.61 |
| H→TK utama | GPS | Random Forest | 0.78 | 0.96 | 0.76 | 3.13 | 0.948 | 0.77 |
| TK→H utama | server | Gradient Boosting | 1.66 | 2.08 | 1.49 | 3.64 | 0.778 | 1.61 |
| TK→H utama | server | Baseline median | 1.95 | 2.08 | 1.50 | 3.00 | 0.777 | 1.91 |
| TK→H utama | server | Random Forest | 1.34 | 1.71 | 1.09 | 3.73 | 0.850 | 1.30 |
| TK→H utama | GPS | Gradient Boosting | 1.68 | 2.09 | 1.53 | 3.64 | 0.761 | 1.64 |
| TK→H utama | GPS | Baseline median | 2.02 | 2.14 | 1.50 | 3.00 | 0.751 | 1.97 |
| TK→H utama | GPS | Random Forest | 1.35 | 1.71 | 1.15 | 3.73 | 0.840 | 1.31 |
| TK→H + day-1 | server | Gradient Boosting | 1.33 | 1.58 | 1.37 | 3.26 | 0.867 | 1.31 |
| TK→H + day-1 | server | Baseline median | 1.48 | 1.71 | 1.00 | 3.00 | 0.843 | 1.43 |
| TK→H + day-1 | server | Random Forest | 1.17 | 1.36 | 1.05 | 3.04 | 0.901 | 1.14 |
| TK→H + day-1 | GPS | Gradient Boosting | 1.33 | 1.58 | 1.37 | 3.26 | 0.857 | 1.31 |
| TK→H + day-1 | GPS | Baseline median | 1.53 | 1.76 | 1.00 | 3.00 | 0.822 | 1.48 |
| TK→H + day-1 | GPS | Random Forest | 1.17 | 1.36 | 1.05 | 3.04 | 0.894 | 1.14 |

### MAE setiap perjalanan (waktu GPS)

| Varian | Run uji | Baseline | RF | GBR |
|---|---|---|---|---|
| H→TK utama | 1.1 | 0.50 | 0.31 | 0.67 |
| H→TK utama | 2.1 | 2.34 | 1.10 | 1.16 |
| H→TK utama | 3.1 | 2.00 | 0.90 | 0.78 |
| TK→H utama | 1.2 | 1.50 | 1.28 | 1.75 |
| TK→H utama | 2.2 | 2.92 | 2.37 | 2.79 |
| TK→H utama | 3.2 | 1.50 | 0.26 | 0.36 |
| TK→H + day-1 | 1.2 | 1.00 | 1.15 | 1.82 |
| TK→H + day-1 | 2.2 | 2.92 | 1.86 | 1.99 |
| TK→H + day-1 | 3.2 | 1.00 | 0.52 | 0.55 |
| TK→H + day-1 | day-1 | 1.00 | 1.05 | 0.90 |

### Awal, tengah, akhir perjalanan

Fase dibagi menurut proporsi waktu perjalanan aktual **hanya untuk pelaporan**, bukan fitur model. Rincian semua model dan dua jam ada di `phase_metrics.csv`.

| Varian | Metode | Awal | Tengah | Akhir |
|---|---|---|---|---|
| H→TK utama | Baseline median | 1.67 | 1.67 | 1.50 |
| H→TK utama | Random Forest | 1.09 | 0.75 | 0.46 |
| H→TK utama | Gradient Boosting | 1.27 | 0.84 | 0.49 |
| TK→H utama | Baseline median | 2.00 | 2.00 | 1.90 |
| TK→H utama | Random Forest | 1.50 | 1.41 | 0.92 |
| TK→H utama | Gradient Boosting | 1.57 | 1.86 | 1.41 |
| TK→H + day-1 | Baseline median | 1.50 | 1.50 | 1.42 |
| TK→H + day-1 | Random Forest | 1.20 | 1.31 | 0.87 |
| TK→H + day-1 | Gradient Boosting | 1.19 | 1.48 | 1.23 |

### Contoh ETA aktual vs prediksi pada perjalanan yang ditahan

| Varian | Run | Fase | GPS WIB | Aktual (menit) | Baseline | RF | GBR |
|---|---|---|---|---|---|---|---|
| H→TK utama | 1.1 | awal | 2026-12-09 23:41:02 | 13.97 | 14.47 | 12.29 | 12.07 |
| H→TK utama | 1.1 | tengah | 2026-12-09 23:45:42 | 9.30 | 9.80 | 9.06 | 8.94 |
| H→TK utama | 1.1 | akhir | 2026-12-09 23:50:22 | 4.63 | 5.13 | 4.75 | 4.18 |
| TK→H utama | 1.2 | awal | 2026-12-09 23:57:02 | 13.97 | 15.47 | 13.82 | 13.60 |
| TK→H utama | 1.2 | tengah | 2026-12-10 00:01:42 | 9.30 | 10.80 | 11.32 | 12.64 |
| TK→H utama | 1.2 | akhir | 2026-12-10 00:06:22 | 4.63 | 6.13 | 5.59 | 5.92 |

## 5. Simulasi ETA live saat paket diterima

Hanya snapshot dengan `available_at_wib` **sebelum finis** yang ada di dataset. Pada tiap paket, target live = `max(0, remaining_time_seconds − position_age_seconds)` dan prediksi live = `max(0, prediksi pada waktu GPS − position_age_seconds)`. Seluruh fitur rolling/kumulatif telah dihitung saat preprocessing dari titik yang sudah diterima, bukan GPS masa depan. Hasil `clock=server` pada tabel dan `oof_predictions.csv` adalah simulasi penerimaan server, bukan uji online nyata.

**Keterbatasan live:** timestamp penerimaan pada CSV hanya presisi detik, sementara umur posisi menyimpan pecahan detik; tidak ada jejak seluruh state dashboard, event start trip aktual, atau posisi kendaraan selama jeda pengiriman. Koreksi umur posisi sederhana tidak memprediksi pergerakan selama paket tertunda. Jika umur posisi dan target sama-sama masih positif, koreksi ini dapat membuat MAE live mirip MAE observed; jangan tafsirkan sebagai bukti sistem live stabil.

## 6. Feature importance dan kandidat

Grafik importance memakai **rerata importance model training di fold CV**, tidak memakai label testing untuk memilih fitur. Nilai importance model refit ada di metadata JSON; importance bersifat asosiasi model, bukan hubungan sebab-akibat, dan fitur posisi/jarak/kumulatif saling berkorelasi.

| Varian | Model | Tiga importance CV terbesar |
|---|---|---|
| H→TK utama | Random Forest | latitude (0.255), distance_to_destination_m (0.243), longitude (0.243) |
| H→TK utama | Gradient Boosting | latitude (0.348), cumulative_distance_m (0.305), distance_to_destination_m (0.181) |
| TK→H utama | Random Forest | latitude (0.246), elapsed_seconds (0.244), distance_to_destination_m (0.220) |
| TK→H utama | Gradient Boosting | elapsed_seconds (0.333), distance_to_destination_m (0.232), latitude (0.224) |
| TK→H + day-1 | Random Forest | latitude (0.313), distance_to_destination_m (0.289), cumulative_distance_m (0.243) |
| TK→H + day-1 | Gradient Boosting | latitude (0.358), distance_to_destination_m (0.293), cumulative_distance_m (0.153) |

Perbandingan kandidat berdasarkan MAE setara/run waktu GPS:

- **H→TK utama:** terendah Random Forest (0.77 menit); baseline 1.61 menit. Ini hanya kandidat eksplorasi, bukan bukti siap produksi.
- **TK→H utama:** terendah Random Forest (1.31 menit); baseline 1.97 menit. Ini hanya kandidat eksplorasi, bukan bukti siap produksi.
- **TK→H + day-1:** terendah Random Forest (1.14 menit); baseline 1.48 menit. Ini hanya kandidat eksplorasi, bukan bukti siap produksi.

Dengan hanya 3 perjalanan utama per arah (4 pada pembanding), **tidak ada pemenang AI operasional yang dapat dipastikan**. Jangan memilih parameter/model hanya dari fold uji ini lalu mengklaim estimasi tak bias; kumpulkan hari/sesi baru untuk uji final yang benar-benar terpisah.

## 7. Artefak, keterbatasan, dan tindak lanjut

- `oof_predictions.csv`: setiap prediksi held-out pada waktu GPS dan saat diterima server, termasuk error bertanda.
- `per_run_metrics.csv`, `aggregate_metrics.csv`, `phase_metrics.csv`, `training_folds.csv`: rincian evaluasi yang dapat diaudit.
- `fold_feature_importance.csv`: importance tiap model fold dan fitur.
- `figures/`: sembilan grafik PNG. Grafik evaluasi hanya memakai prediksi out-of-fold; grafik importance dari model fold training.
- `models/`: enam file `.joblib` **refit** plus enam metadata `.json`. Tidak ada model CV yang disamarkan sebagai model final. Joblib hanya boleh dimuat dari file tepercaya.
- `input_hashes.json`: bukti versi input; `README.md` menjelaskan perintah menjalankan ulang.

**Batasan:** tujuan geografis adalah koordinat perencanaan, belum geofence kedatangan fisik; label tiba dicatat manual; trip_id asli kosong; `day-1` bersyarat; `day-2` belum jelas identitas kendaraan/protokol <40 km/jam; `day-3` tidak ada bukti GPS pada akhir perjalanan. Semua perjalanan utama berasal dari sesi malam yang sama sehingga Leave-One-Run-Out masih dapat optimistis untuk hari/lalu lintas berbeda. R² snapshot bukan ukuran utama generalisasi. `hour_of_day` linear memiliki diskontinuitas di tengah malam; uji encoding siklik hanya pada pengembangan berikutnya tanpa menyentuh data uji final.

**Data berikutnya:** verifikasi koordinat/geofence dan prosedur mencatat tiba; catat event start yang dapat dibaca sistem; kumpulkan perjalanan kedua arah pada beberapa hari/jam dan kondisi lalu lintas berbeda; simpan satu atau lebih hari yang belum pernah dipakai untuk pemilihan model sebagai tes akhir; pastikan ACK dan waktu GPS/server tersinkron; klarifikasi pelat kendaraan day-2 serta ambang 40 km/jam; cari bukti tiba day-3 tanpa mengarang posisi yang hilang.
