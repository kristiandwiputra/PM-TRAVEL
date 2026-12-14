# Laporan preprocessing ETA dan pemeriksaan data leakage

SHA-256 sumber: `189efc27bf1166789fbff343f18db87c8534e7e6cf364c1422c4a5b4f88d09b0`. CSV sumber hanya dibaca. Belum ada model yang dilatih.

## Koordinat tujuan tetap dan keterbatasan label tiba

- Tanjung Karang: `(-5.4092744, 105.2577497)`; Hajimena: `(-5.3619361, 105.2253941)`. Keduanya berasal dari referensi perencanaan yang sudah ada di `docs/PM_02_Kebutuhan_dan_Batasan.md`, bukan dari titik finis perjalanan pengujian.
- Koordinat tersebut **belum diverifikasi sebagai geofence kedatangan di lapangan**. Label manual `finish_wib` mungkin merujuk tempat berhenti yang berbeda, khususnya di Hajimena. Samakan definisi tiba sebelum menganggap model siap dipakai operasional.
- Arah H→TK dan TK→H dipisah. `day-1` hanya kandidat pembanding; `day-2` ditahan menunggu klarifikasi kendaraan/target kecepatan; `day-3` ditahan karena kedatangannya belum terbukti oleh GPS.

## Varian dataset

| Nama CSV | Perjalanan | Baris snapshot |
|---|---|---:|
| `base_H_to_TK` | 1.1, 2.1, 3.1 | 257 |
| `base_TK_to_H` | 1.2, 2.2, 3.2 | 258 |
| `with_day1_TK_to_H` | 1.2, 2.2, 3.2, day-1 | 338 |
| `base_all` | 1.1, 1.2, 2.1, 2.2, 3.1, 3.2 | 515 |
| `with_day1_all` | 1.1, 1.2, 2.1, 2.2, 3.1, 3.2, day-1 | 595 |

## Jumlah per perjalanan

| Run | Snapshot yang dapat dipakai | Diterima saat/setelah finis | Paket usang tidak berurutan |
|---|---:|---:|---:|
| 1.1 | 84 | 0 | 0 |
| 1.2 | 80 | 4 | 0 |
| 2.1 | 95 | 1 | 0 |
| 2.2 | 94 | 8 | 0 |
| 3.1 | 78 | 0 | 0 |
| 3.2 | 84 | 0 | 0 |
| day-1 | 80 | 10 | 0 |
| day-2 | 0 | — | Ditahan sebelum preprocessing |
| day-3 | 0 | — | Ditahan sebelum preprocessing |

## Fitur model

| Fitur | Arti saat prediksi live |
|---|---|
| `latitude` | Latitude titik GPS yang sudah diterima server. |
| `longitude` | Longitude titik GPS yang sudah diterima server. |
| `speed_kmh` | Kecepatan GPS saat itu; nilai >40 km/jam tetap disimpan dan tidak otomatis dianggap rusak. |
| `distance_to_destination_m` | Jarak garis lurus Haversine ke koordinat tujuan referensi tetap, bukan jarak rute jalan. |
| `elapsed_seconds` | Waktu GPS dikurangi waktu start manual; bisa dipakai live hanya jika aplikasi mencatat event start nyata. |
| `hour_of_day` | Jam lokal WIB dalam angka pecahan pada saat GPS mengamati posisi. |
| `rolling_avg_speed` | Rata-rata kecepatan titik kini dan maksimal lima titik yang diterima pada detik-detik sebelumnya; tanpa titik masa depan. |
| `cumulative_distance_m` | Total jarak antar-titik GPS yang sudah diterima sejak start ditambah langkah titik saat ini; tanpa titik masa depan. |

## Pemeriksaan data leakage dan ketersediaan saat live

- Target **satu-satunya** ialah `remaining_time_seconds = finish_wib - observed_wib`. `finish_wib` dan durasi total tidak masuk fitur model.
- Target ini menyatakan sisa waktu **pada saat GPS diamati**, bukan sisa waktu saat paket sampai server. Untuk ETA live yang ditampilkan saat `available_at_wib`, keterlambatan/umur posisi harus diperhitungkan pada evaluasi atau penyesuaian prediksi berikutnya; jangan menyamakan kedua waktu tersebut.
- `available_at_wib` adalah waktu paket diterima server. Snapshot yang diterima saat/setelah finis manual dikeluarkan. Paket dengan detik penerimaan sama dianggap tidak memiliki urutan pasti; satu paket baru masuk riwayat paket lain pada detik penerimaan berikutnya.
- Rolling speed dan cumulative distance hanya menggunakan titik **yang sudah diterima** pada perjalanan yang sama ditambah titik kini. Tidak memakai perjalanan lain atau GPS masa depan.
- `run_id`, `message_id`, `collection_session_id`, `label_review_status`, nama/koordinat tujuan, `observed_wib`, `available_at_wib`, dan `position_age_seconds` adalah metadata keluaran, bukan anggota `FEATURES`.
- `elapsed_seconds` mengasumsikan aplikasi live mengetahui event start; seluruh `trip_id` pada CSV asal kosong. Jangan pasang fitur ini ke produksi sampai event start tersedia.
- `position_age_seconds` adalah metadata dari lag sumber yang lebih presisi. Berguna untuk audit posisi usang, tetapi bukan fitur model tahap ini.
- Evaluasi nanti harus memisahkan train/test berdasarkan **seluruh `run_id` dan arah**. Perjalanan dalam sesi yang sama juga berkorelasi; evaluasi lintas sesi/hari akan lebih ketat tetapi saat ini hanya ada dua sesi dan data sangat terbatas.
- Tidak ada koordinat tujuan yang dihitung dari titik finis perjalanan testing. Koordinat referensi tetap masih perlu verifikasi lapangan.

Statistik fitur tersedia di `feature_statistics.csv`; sepuluh contoh dari beberapa perjalanan ada di `sample_10_rows.csv`.
