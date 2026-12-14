# AI ETA V2 — laporan akhir prototipe

Eksperimen ini offline; tidak mengubah V1 atau database produksi. Kode dapat diulang dengan `python run_v2.py` lalu `python finalize_v2.py` dari folder ini.

## Data dan pemisahan

12 perjalanan, 863 snapshot fitur: enam malam (515) untuk pengembangan utama, dua dini hari (132) hanya untuk analisis perluasan, empat sore (216) sebagai holdout final eksploratif. Enam perjalanan/arah. GPS asli tidak disalin. `dataset_manifest.csv` memuat hash, jumlah baris, arah, dan gap. Empat perjalanan sore memiliki gap 118–279 detik serta label tiba manual sampai menit; metrik bukan akurasi terjamin.

Tidak ada pembagian acak per baris. Inner LOGO memilih parameter/fitur tanpa trip outer. Outer LOGO menilai trip utuh yang tidak dilatih; kedua arah dipisah. Kualitas utama dipilih tanpa melihat error. Pool diperluas adalah analisis sensitivitas, bukan uji independen V2. Empat trip sore dibaca hanya setelah keputusan pengembangan disimpan. Namun karena dipakai untuk mengecek keputusan akhir, tidak ada uji independen baru setelah keputusan prototipe.

Konfigurasi A delapan fitur semula; B membuang `elapsed_seconds`; C memakai jarak tujuan, jam, rolling speed, dan jarak kumulatif. Koordinat tujuan tetap. Target `remaining_time_seconds` tidak menjadi fitur; rolling dan kumulatif hanya dari GPS terdahulu yang sudah diterima. Model dicoba RF, GB, Linear, Ridge, dan baseline median durasi **perjalanan training**. Rincian parameter aktual ada di `run_v2.py`. MAPE hanya target ≥60 detik, R² bukan persentase akurasi.

## Uji sore (dua trip per arah, bobot trip sama)

| Arah | Metode | MAE live (detik) | RMSE | R² rata-rata per trip | MAPE (%) | ±30d | ±60d | ±120d |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| H_to_TK | V1_RF_clone | 40.901 | 48.032 | 0.9668 | 11.5 | 52.23% | 69.5% | 100.0% |
| H_to_TK | baseline | 87.596 | 88.352 | 0.8562 | 43.684 | 4.03% | 28.23% | 73.53% |
| TK_to_H | V1_RF_clone | 88.053 | 102.686 | 0.7851 | 20.602 | 13.2% | 36.69% | 76.45% |
| TK_to_H | baseline | 136.953 | 141.16 | 0.7161 | 34.27 | 0.69% | 24.52% | 57.64% |

V1 RF mengurangi MAE baseline 53.3% pada H→TK dan 35.7% pada TK→H, tetapi kalah dari baseline pada sebagian perjalanan individual. Persentase ketersediaan **tick 10 detik**, berbeda dari persentase paket yang layak dinilai, terdapat pada `live_tick_availability.csv`. Keterlambatan/missing GPS membuat ETA tidak muncul walaupun error model pada paket tersedia kecil.

## Keputusan dan keterbatasan

Tidak ada kandidat V2 yang terpilih di ≥2 dari 3 outer fold kualitas utama pada salah satu arah. Oleh karena itu kedua arah mempertahankan **Random Forest V1** sebagai model final prototipe; kandidat Linear C disimpan hanya untuk riset. Ini bukan bukti V1 bebas overfitting. Generalization gap historis V1 adalah +26,3 detik H→TK dan +56,7 detik TK→H (training vs LOGO). Model berbeda tidak dipaksakan hanya karena training score. Empat trip sore eksploratif karena kehilangan GPS dan label menit; data tidak memadai untuk klaim generalisasi kuat atau model produksi. Perlu label keberangkatan/kedatangan presisi detik dan trip dari hari berbeda untuk studi lanjutan.

Backend memakai model V1 yang telah terpasang. Tidak ada training saat request API. Kualitas komunikasi SIM800L dan error AI harus ditampilkan terpisah.

## Perbandingan nested LOGO yang selaras

| Arah | V1 RF training | V1 RF outer | V2 nested outer | Baseline outer |
|---|---:|---:|---:|---:|
| H→TK | 18.136 | 44.4 | 55.894 | 96.58 |
| TK→H | 25.321 | 82.011 | 99.374 | 118.687 |

Semua angka MAE live detik, agregasi trip bobot sama; V2 nested memilih konfigurasi lewat inner fold dalam setiap outer split. Model V1 pada tabel outer adalah clone hyperparameter, bukan artefak refit yang diuji sore.
