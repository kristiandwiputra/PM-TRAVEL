# Independent testing ETA — perjalanan 14 Desember 2026

## Metode dan integritas

- CSV mentah diekspor baca-saja dari PostgreSQL berdasarkan `observed_at` UTC 13 Des 18:46–19:31 (WIB 14 Des 01:46–02:31), termasuk paket yang diterima terlambat. SHA-256: `b32a002a42b0cb67362166c8faae05120ce611da1f7ddf4ed86f335af4bc35b8`; 209 baris konteks.
- Waktu manual WIB 01:51–02:05 dan 02:11–02:26 dikonversi ke UTC 18:51–19:05 dan 19:11–19:26 pada **tanggal UTC sebelumnya**. Jam berangkat/tiba hanya akurat hingga menit; seluruh skor memakai titik menit sebagai *label nominal*, bukan kebenaran detik.
- Koordinat tujuan, Haversine, rolling enam titik, cumulative distance, delapan fitur dan urutannya dipakai dari script preprocessing lama. Fitur hanya menggunakan paket saat ini dan paket yang sudah diterima di detik sebelumnya; `finish` hanya untuk label, bukan fitur.
- Model Joblib `base_H_to_TK` dan `base_TK_to_H` yang sudah di-*refit* hanya dimuat dan diprediksi. SHA model dan sumber training diverifikasi; **tidak ada fit/tuning/penimpaan model**. Baseline adalah median durasi seluruh perjalanan training lama per arah, dikurangi elapsed.
- Hanya paket yang diterima **sebelum finis nominal** dipakai untuk prediksi live; paket setelah finis tetap ada di CSV mentah untuk audit. Usia GPS dikurangkan dari prediksi dan target pada evaluasi waktu server. Tidak ada paket masa depan yang digunakan.

## Validasi perjalanan

| Arah | GPS / ekspektasi 10 dtk | Boot | Jeda GPS maks | Lag maks | Datang setelah finis | Jarak titik terakhir ke referensi | Keputusan |
|---|---:|---:|---:|---:|---:|---:|---|
| Hajimena -> Tanjung Karang | 58/84 | 3 | 220 dtk | 58.6 dtk | 0 | 595 m | conditional_incomplete_arrival_and_gps_gap |
| Tanjung Karang -> Hajimena | 90/90 | 1 | 10 dtk | 221.1 dtk | 16 | 160 m | primary_minute_precision_arrival |

**Perjalanan H→TK:** titik awal dekat referensi Hajimena, tetapi beberapa boot dan celah tengah membuat lintasan tidak lengkap; tidak ada GPS yang memverifikasi kedatangan pada menit finis. Angka model untuk arah ini **eksplorasi saja**, bukan bukti generalisasi akhir.
**Perjalanan TK→H:** titik awal dekat referensi TK; GPS berlanjut sampai menit 02:26 dan mencapai sekitar referensi Hajimena di dalam menit kedatangan manual. Tidak ada celah GPS besar, tetapi paket sekitar 02:22 tertunda beberapa menit. Ini kandidat **pengujian utama bersyarat pada label menit**.
Kecepatan >40 km/jam tidak otomatis dianggap rusak; pemeriksaan hanya menandai nilai mustahil (>120 km/jam). `boot_id` berubah berarti sesi perangkat berubah, tetapi sebab reset tidak bisa disimpulkan dari DB saja.

## Kelayakan snapshot dan prediksi real-time

| Arah | Paket nominal | Snapshot sebelum finis | Paket diterima setelah finis | Tick 10 dtk GPS segar ≤30 dtk |
|---|---:|---:|---:|---:|
| Hajimena -> Tanjung Karang | 84 tick / 58 GPS | 58 | 0 | 53/84 (63.1%) |
| Tanjung Karang -> Hajimena | 90 tick / 90 GPS | 74 | 16 | 63/90 (70.0%) |

Persentase tick segar mengukur *ketersediaan posisi* pada jadwal 10 detik, bukan akurasi ETA atau jumlah paket tersimpan. Saat posisi terlambat, dashboard tidak boleh menyajikan ETA lama sebagai lokasi real-time tanpa penanda usia data.

## Hasil model (label menit nominal)

| Arah / status | Waktu | Metode | n | MAE dtk (mnt) | RMSE dtk | R² | MAPE* % | ≤30 dtk | ≤1 mnt | ≤2 mnt | ≤3 mnt |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Hajimena -> Tanjung Karang / eksplorasi | GPS | median_duration_baseline | 58 | 0.0 (0.00) | 0.0 | 1.000 | 0.0 | 100.0% | 100.0% | 100.0% | 100.0% |
| Hajimena -> Tanjung Karang / eksplorasi | GPS | random_forest | 58 | 11.3 (0.19) | 16.9 | 0.996 | 2.7 | 87.9% | 100.0% | 100.0% | 100.0% |
| Hajimena -> Tanjung Karang / eksplorasi | GPS | gradient_boosting | 58 | 13.4 (0.22) | 17.4 | 0.996 | 3.7 | 87.9% | 100.0% | 100.0% | 100.0% |
| Hajimena -> Tanjung Karang / eksplorasi | server | median_duration_baseline | 58 | 0.0 (0.00) | 0.0 | 1.000 | 0.0 | 100.0% | 100.0% | 100.0% | 100.0% |
| Hajimena -> Tanjung Karang / eksplorasi | server | random_forest | 58 | 11.3 (0.19) | 16.9 | 0.996 | 2.7 | 87.9% | 100.0% | 100.0% | 100.0% |
| Hajimena -> Tanjung Karang / eksplorasi | server | gradient_boosting | 58 | 13.4 (0.22) | 17.4 | 0.996 | 3.8 | 87.9% | 100.0% | 100.0% | 100.0% |
| Tanjung Karang -> Hajimena / utama | GPS | median_duration_baseline | 74 | 60.0 (1.00) | 60.0 | 0.921 | 14.1 | 0.0% | 100.0% | 100.0% | 100.0% |
| Tanjung Karang -> Hajimena / utama | GPS | random_forest | 74 | 18.0 (0.30) | 27.1 | 0.984 | 3.2 | 73.0% | 91.9% | 100.0% | 100.0% |
| Tanjung Karang -> Hajimena / utama | GPS | gradient_boosting | 74 | 24.0 (0.40) | 28.4 | 0.982 | 4.8 | 68.9% | 98.6% | 100.0% | 100.0% |
| Tanjung Karang -> Hajimena / utama | server | median_duration_baseline | 74 | 54.2 (0.90) | 56.7 | 0.948 | 12.2 | 10.8% | 98.6% | 100.0% | 100.0% |
| Tanjung Karang -> Hajimena / utama | server | random_forest | 74 | 18.0 (0.30) | 27.1 | 0.988 | 3.4 | 73.0% | 91.9% | 100.0% | 100.0% |
| Tanjung Karang -> Hajimena / utama | server | gradient_boosting | 74 | 23.4 (0.39) | 28.2 | 0.987 | 4.8 | 68.9% | 98.6% | 100.0% | 100.0% |

*MAPE dihitung hanya saat sisa waktu aktual ≥60 detik, sama dengan evaluasi lama; nilai mendekati nol dikecualikan. R² bukan persentase akurasi. Error absolut <60 detik sangat sensitif pada label kedatangan yang hanya dicatat sampai menit.*

## Perbandingan dengan OOF lama

Perbandingan ada di `old_vs_new_mae.csv` dan grafik. OOF lama memakai rerata MAE antar-perjalanan berbobot sama; uji baru hanya satu perjalanan per arah sehingga MAE per-sampel = MAE per-perjalanan. Model lama di sini adalah artefak **refit** dari seluruh training lama, sedangkan OOF lama dibuat dari fold yang lebih kecil: pembandingan ini deskriptif, bukan uji statistik sebab-akibat.

## Batasan dan tindak lanjut

- Dua perjalanan pada satu malam belum cukup untuk klaim generalisasi luas. Perjalanan H→TK tidak layak dijadikan dasar kesimpulan final karena celah dan kedatangan yang tidak terverifikasi GPS.
- Label waktu menit menyebabkan ketidakpastian hingga sekitar 60 detik pada start dan finish; fitur elapsed dan target ikut berubah jika detik sebenarnya berbeda. Titik referensi tujuan lama juga belum menjadi geofence operasional yang disepakati.
- Untuk ETA live, aplikasi perlu event start asli, arah rute, dan usia GPS; `trip_id` sumber masih kosong. Jangan integrasikan model ke website berdasarkan eksperimen ini saja.
- Kumpulkan lagi perjalanan independen dengan start/finish berstempel detik dan verifikasi titik tujuan; utamakan H→TK yang lengkap dan catat kualitas koneksi, ACK, dan `dropped`.

## Berkas

`gps_raw_context_2026-12-14.csv`, `raw_*.csv`, `validation_summary.csv`, `preprocessing_diagnostics.csv`, `features.csv`, `predictions.csv`, `metrics.csv`, `live_availability_10s.csv`, `old_vs_new_mae.csv`, `model_hashes.json`, `baseline_training_durations.json`, lima PNG pada `figures/`, dan script ini.

Jalankan ulang tanpa akses produksi: `python backend/experiments/eta_independent_2026-12-14/run_independent_test.py` dari root proyek (gunakan interpreter `.venv`).


## Kejadian keterlambatan yang dilaporkan

- Sekitar 01:54 WIB (H ke TK), paket GPS 01:54:28 baru diterima 01:55:26.644: lag 58.6 detik. Paket 01:54:38 dan 01:54:48 berturut-turut terlambat 50.2 dan 41.9 detik. Ini mengurangi ketersediaan ETA live; tidak boleh menggunakan posisi tersebut sebelum received_at.
- Sekitar 02:22 WIB (TK ke H), paket GPS 02:22:07 baru diterima 02:25:48.104: lag 221.1 detik. Paket hingga 02:22:57 menyusul sekitar 02:25:50-56. Setelah dikoreksi usia GPS, ETA untuk paket 02:22:07 baru tersedia saat sisa waktu aktual nominal hanya 11.9 detik. Kesalahan kecil pada paket terlambat ini tidak berarti prediksi sudah tersedia pada 02:22.
- Ada paket GPS yang diamati sebelum finis tetapi baru diterima sesudah finis (lihat tabel). Paket itu tidak masuk pengujian live; tetap disimpan dalam ekspor mentah untuk audit.

## OOF lama dibandingkan uji independen (MAE waktu server, detik)

| Arah | Metode | OOF lama, rerata per perjalanan | Uji baru, satu perjalanan |
|---|---|---:|---:|
| Hajimena -> Tanjung Karang | median_duration_baseline | 96.6 | 0.0 |
| Hajimena -> Tanjung Karang | random_forest | 46.2 | 11.3 |
| Hajimena -> Tanjung Karang | gradient_boosting | 52.1 | 13.4 |
| Tanjung Karang -> Hajimena | median_duration_baseline | 114.7 | 54.2 |
| Tanjung Karang -> Hajimena | random_forest | 78.0 | 18.0 |
| Tanjung Karang -> Hajimena | gradient_boosting | 96.8 | 23.4 |

## Contoh ETA dan interpretasi

- Pada paket pertama TK ke H, GPS 2026-12-14T02:11:07+07:00 diterima 2026-12-14T02:11:13.632884+07:00; Random Forest memperkirakan tiba 2026-12-14T02:24:55.748476+07:00, dibanding label tiba nominal 02:26 WIB. Perkiraan awal ini sekitar 64 detik terlalu cepat.
- Di perjalanan TK ke H yang lebih lengkap, Random Forest memperoleh MAE live 18.0 detik, Gradient Boosting 23.4 detik, dan baseline 54.2 detik. Random Forest terbaik **untuk satu perjalanan ini saja**, bukan pemenang yang sudah terbukti secara umum.
- Pada H ke TK, baseline MAE 0 terjadi karena median durasi training lama kebetulan tepat 14 menit, sama dengan label nominal baru. Dengan lintasan yang putus dan kedatangan belum terverifikasi GPS, hasil sempurna ini tidak membuktikan generalisasi.
- R2 tinggi pada sampel berurutan dalam satu perjalanan tidak boleh ditafsirkan sebagai accuracy persentase atau 74 pengujian independen. Unit independen di sini adalah perjalanan, bukan setiap titik GPS.
- Selisih MAE RF dan GB hanya beberapa detik, lebih kecil daripada ketidakpastian timestamp manual berketelitian menit. Perlu tambahan perjalanan independen dengan waktu tiba berketelitian detik untuk memilih model secara tegas.

## Kesimpulan untuk integrasi

Model lama bisa menghasilkan ETA dari perjalanan baru tanpa training ulang, dan pada perjalanan TK ke H Random Forest mengungguli baseline menurut label nominal. Namun satu perjalanan utama dan satu perjalanan eksploratif yang tidak lengkap belum membuktikan kemampuan generalisasi yang andal. Belum layak dijadikan dasar integrasi ETA produksi. Untuk website, siapkan indikator usia GPS, jangan keluarkan ETA dari paket yang belum tiba, dan validasi lagi pada banyak perjalanan utuh di hari/jam berbeda dengan start/finish berstempel detik.