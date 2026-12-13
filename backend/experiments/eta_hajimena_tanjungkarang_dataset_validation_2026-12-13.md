# Validasi dataset GPS untuk eksperimen ETA Hajimena–Tanjung Karang

Sumber: `eta_hajimena_tanjungkarang_2026-12-09_10_all_gps.csv`. Pemeriksaan dijalankan dengan Python `csv`, `datetime`, dan perhitungan Haversine; tidak ada perubahan pada CSV asli dan belum ada training. Semua waktu pada tabel adalah WIB. Jarak lintasan ialah jumlah jarak lurus antar-sampel GPS berturut-turut, **bukan** jarak jalan hasil map matching. Kecepatan rata-rata ialah rata-rata pembacaan `speed_kmh` per sampel, bukan jarak lintasan dibagi durasi manual.

## Struktur dan kelengkapan

| Kelompok kolom | Kolom |
|---|---|
| Label perjalanan dan sesi | `run_id`, `collection_session_id`, `session_date_wib`, `trip_order_in_session`, `roundtrip_group`, `direction`, `start_wib`, `finish_wib`, `vehicle_plate`, `label_review_status` |
| Identitas dan relasi | `gps_id`, `message_id`, `device_id`, `boot_id`, `sequence_id`, `trip_id`, `gps_source` |
| Waktu dan keterlambatan | `observed_wib`, `received_wib`, `receive_lag_seconds`, `delivery_mode`, `delay_seconds` |
| GPS | `latitude`, `longitude`, `speed_kmh`, `gps_valid`, `satellites`, `hdop` |

Total **28 kolom, 792 baris, 9 perjalanan**: 4 Hajimena → Tanjung Karang (330 sampel) dan 5 Tanjung Karang → Hajimena (462 sampel). Enam perjalanan malam memiliki 528 sampel; tiga perjalanan siang memiliki 264 sampel. Semua baris berstatus GPS valid.

**Penegasan sesi:** `day-1`, `day-2`, dan `day-3` adalah **urutan tiga perjalanan dalam satu sesi siang tanggal 10 Desember 2026**, bukan hari pengambilan pertama, kedua, dan ketiga. `day-1` (12:08–12:23) dan `day-2` (12:25–12:37) membentuk satu perjalanan bolak-balik; `day-3` (13:00–13:18) adalah satu perjalanan tambahan TK→H, masih pada tanggal yang sama. Ada jeda 2 menit dan 23 menit antarperjalanan, jadi “beruntun” bermakna urutan pengambilan dalam satu sesi, bukan bergerak tanpa berhenti. Sesi malam dimulai 9 Desember pukul 23:41 dan berlanjut melewati tengah malam hingga 10 Desember pukul 01:32; enam perjalanannya merupakan tiga bolak-balik.

| Pemeriksaan | Hasil |
|---|---|
| Kosong | `trip_id`: 792; `delivery_mode`: 792; `delay_seconds`: 792; `vehicle_plate`: 618. Kolom lainnya tidak kosong. |
| Duplikat | 0 `gps_id`, 0 `message_id`, 0 kombinasi `(device_id, boot_id, sequence_id)`, dan 0 timestamp GPS berulang di dalam perjalanan. |
| Koordinat | 0 kosong atau di luar rentang latitude −90…90 / longitude −180…180. |
| Waktu | Semua `observed_wib` berada dalam rentang start–finish masing-masing; tidak ada urutan waktu GPS atau penerimaan server yang mundur. |
| Interval GPS | Median dan maksimum **10 detik** pada setiap perjalanan; tidak ada gap internal >10 detik. Ini tidak membuktikan sampel di luar rentang label juga lengkap. |
| Kecepatan | Tidak ada nilai negatif atau >80 km/jam; maksimum 58,93 km/jam. Ada **68 sampel >40 km/jam**; ini penyimpangan dari target pengambilan <40 km/jam yang pernah disampaikan, bukan otomatis kesalahan sensor atau pelanggaran jalan. |
| Keterlambatan | Tidak ada `received_wib` sebelum `observed_wib`. Lag median per perjalanan 1,3–1,6 detik, tetapi beberapa sampel tertunda jauh lebih lama. |

## Ringkasan per perjalanan

| Run | Arah | Start–finis manual | Durasi (menit) | GPS pertama–terakhir | Titik | Lintasan (km) | Rerata GPS (km/j) | Maks (km/j) | Gap maks (dtk) | Lag median/maks (dtk) | >40 km/j | Penilaian |
|---|---|---|---:|---|---:|---:|---:|---:|---:|---|---:|---|
| 1.1 | H→TK | 09/12 23:41–23:55 | 14 | 23:41:02–23:54:52 | 84 | 7,451 | 31,1 | 35,9 | 10 | 1,3 / 82,8 | 0 | Kandidat eksplorasi |
| 1.2 | TK→H | 09/12 23:57–10/12 00:11 | 14 | 23:57:02–00:10:52 | 84 | 7,257 | 29,8 | 40,2 | 10 | 1,4 / 77,3 | 1 | Kandidat; definisi finis H perlu disepakati |
| 2.1 | H→TK | 10/12 00:21–00:37 | 16 | 00:21:02–00:36:52 | 96 | 7,440 | 26,8 | 33,3 | 10 | 1,4 / 40,7 | 0 | Kandidat eksplorasi |
| 2.2 | TK→H | 10/12 00:41–00:58 | 17 | 00:41:02–00:57:52 | 102 | 7,572 | 25,5 | 33,2 | 10 | 1,5 / 127,3 | 0 | Kandidat; definisi finis H perlu disepakati |
| 3.1 | H→TK | 10/12 01:00–01:13 | 13 | 01:00:02–01:12:52 | 78 | 7,235 | 33,0 | 40,5 | 10 | 1,6 / 142,2 | 1 | Kandidat; titik finis 202 m dari median finis TK |
| 3.2 | TK→H | 10/12 01:18–01:32 | 14 | 01:18:02–01:31:52 | 84 | 7,415 | 31,6 | 37,9 | 10 | 1,5 / 42,1 | 0 | Kandidat; definisi finis H perlu disepakati |
| day-1 | TK→H | 10/12 12:08–12:23 | 15 | 12:08:08–12:22:58 | 90 | 7,393 | 29,4 | 52,3 | 10 | 1,6 / 108,5 | 16 | Kandidat **bersyarat**: konfirmasi titik finis dan protokol <40 |
| day-2 | H→TK | 10/12 12:25–12:37 | 12 | 12:25:08–12:36:58 | 72 | 7,541 | 36,7 | 58,9 | 10 | 1,5 / 103,9 | 40 | **Tahan untuk klarifikasi** pelat kendaraan dan protokol <40 |
| day-3 | TK→H | 10/12 13:00–13:18 | 18 | 13:00:08–13:16:58 | 102 | 6,725 | 22,9 | 54,8 | 10 | 1,4 / 33,4 | 10 | **Jangan latih dahulu**: akhir perjalanan tidak terekam |

`H` = Hajimena; `TK` = Tanjung Karang. Satu perjalanan ialah satu kelompok independen; 792 titik bukan 792 perjalanan independen.

## Validasi titik finis khusus

Koordinat target Hajimena pada konfigurasi rute yang sebelumnya diperiksa ialah sekitar **−5,361936, 105,225394**. Ini belum tentu sama dengan lokasi fisik pengguna menandai “tiba”. Median titik GPS terakhir **tiga perjalanan malam TK→H** ialah **−5,363763, 105,227075**. Perbandingan dengan pola lapangan ini lebih relevan untuk menemukan penyimpangan daripada langsung menganggap target operasional sebagai titik finis uji.

| Run TK→H | Jarak titik terakhir ke target operasional H | Jarak ke median finis tiga uji malam | Jeda titik terakhir ke waktu finis manual | Tafsir |
|---|---:|---:|---:|---|
| 1.2 | 490 m | 196 m | 8 dtk | Finis manual tidak tepat pada target operasional |
| 2.2 | 181 m | 114 m | 8 dtk | Finis manual tidak tepat pada target operasional |
| 3.2 | 276 m | 0 m (titik median) | 8 dtk | Acuan pola lapangan |
| day-1 | 314 m | **39 m** | 2 dtk | **Konsisten dengan pola finis lapangan**; masalah sebelumnya terutama muncul bila memakai titik target operasional. Konfirmasi lokasi fisik finis tetap diperlukan. |
| day-3 | **1.022 m** | **753 m** | **62 dtk** | Sampel sebelum finis terputus; waktu tiba 13:18 belum didukung titik GPS. |

`day-3` tidak mempunyai titik GPS selama 62 detik terakhir sebelum label finis. Nilai kecepatan terakhir 47,89 km/jam dan posisi masih jauh dari pola finis; kedatangan pada 13:18 **mungkin** tetapi tidak terbukti dari CSV. Jangan mengisi titik atau waktu kedatangan yang hilang secara imajinatif.

## Keterlambatan penerimaan dan kesiapan fitur

| Run | Sampel dengan lag >20 dtk | Lag maksimum | Sampel diterima setelah waktu finis manual |
|---|---:|---:|---:|
| 1.1 | 13 | 82,8 dtk | 0 |
| 1.2 | 13 | 77,3 dtk | 4 |
| 2.1 | 3 | 40,7 dtk | 0 |
| 2.2 | 23 | 127,3 dtk | 8 |
| 3.1 | 20 | 142,2 dtk | 0 |
| 3.2 | 6 | 42,1 dtk | 0 |
| day-1 | 27 | 108,5 dtk | 10 |
| day-2 | 22 | 103,9 dtk | 0 |
| day-3 | 5 | 33,4 dtk | 0 |

`observed_wib` adalah waktu GPS; `received_wib` adalah saat server menerima paket. Untuk evaluasi **ETA live**, sebuah sampel baru boleh dipakai pada atau setelah `received_wib`, bukan sejak `observed_wib` jika paket belum diterima. Waktu GPS tetap diperlukan untuk menghitung umur posisi. `delivery_mode` dan `delay_seconds` kosong seluruhnya, sehingga sumber keterlambatan per paket tidak dapat disimpulkan dari kedua kolom itu.

| Boleh dipertimbangkan pada waktu prediksi | Kondisi |
|---|---|
| Latitude/longitude, kecepatan GPS, satelit/HDOP | Tersedia setelah paket diterima; validasi nilai dan umur posisi. |
| Jarak ke **titik tujuan yang didefinisikan sebelum prediksi**, waktu dalam hari | Boleh dihitung tanpa memakai data masa depan. Titik finis historis dari perjalanan uji tidak boleh dipakai sebagai tujuan untuk perjalanan itu. |
| Waktu sejak start | Hanya jika aplikasi live benar-benar mencatat event start yang dapat diakses saat prediksi; `trip_id` pada seluruh CSV ini kosong. |
| Lag `received_wib - observed_wib` / umur posisi | Dapat dihitung saat paket diterima jika jam GPS dan server tepercaya; perlu dibedakan dari `delay_seconds` yang kosong. |

| Jangan dijadikan fitur model | Alasan |
|---|---|
| `finish_wib`, durasi total, sisa waktu menuju finis | Langsung mengungkap target ETA (**label leakage**). |
| Jarak lintasan total, kecepatan rata-rata seluruh perjalanan, titik GPS sesudah saat prediksi | Memakai masa depan. |
| `run_id`, `message_id`, `gps_id`, `boot_id`, `sequence_id` | Identitas/urutan rekaman dapat menjadi jalan pintas yang tidak stabil, bukan kondisi lalu lintas yang dapat digeneralisasi. |
| `label_review_status`, `gps_source`, `vehicle_plate` yang tidak lengkap | Metadata kualitas/sumber dataset, bukan masukan ETA operasional saat ini. |

**Keputusan tahap validasi:** enam perjalanan malam dapat menjadi kandidat eksperimen awal, `day-1` kandidat bersyarat setelah lokasi finis/protokol kecepatan dikonfirmasi, `day-2` ditahan sementara untuk klarifikasi identitas kendaraan dan target kecepatan, dan `day-3` tidak digunakan untuk training sampai bukti waktu/titik tiba ditemukan. Semua label waktu masih berasal dari pencatatan manual; status “kandidat” bukan jaminan akurasi model. Setelah klarifikasi, pisahkan evaluasi berdasarkan **perjalanan utuh dan arah**, bukan acak per baris GPS.
