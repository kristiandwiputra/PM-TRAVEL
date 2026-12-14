# Audit overfitting ETA (tanpa training ulang model utama)

## Perbandingan selaras

Semua angka berikut adalah MAE detik pada paket usia <=60 detik untuk live dan agregasi per perjalanan bobot sama. Training adalah prediksi **in-sample** dari artefak refit dan secara alami optimistis. LOGO memakai perjalanan utuh yang ditahan dari fit fold. Uji independen dini hari dan sore memakai model refit beku yang sama; sore mencakup empat perjalanan, dini hari dua. Karena filter usia <=60 detik ini diterapkan ulang pada semua tahap, sebagian angka dini hari berbeda dari laporan awal yang juga menghitung paket lebih tua (misalnya RF TK→H menjadi 19,8 dtk, bukan 18,0 dtk).

| Arah | Metode | Waktu | Training | LOGO | Dini hari | Sore |
|---|---|---|---:|---:|---:|---:|
| Hajimena -> Tanjung Karang | median_duration_baseline | observed | 58.0 | 96.7 | 0.0 | 88.5 |
| Hajimena -> Tanjung Karang | median_duration_baseline | live | 57.9 | 96.6 | 0.0 | 87.6 |
| Hajimena -> Tanjung Karang | random_forest | observed | 18.4 | 46.2 | 11.3 | 40.9 |
| Hajimena -> Tanjung Karang | random_forest | live | 18.1 | 44.4 | 11.3 | 40.9 |
| Hajimena -> Tanjung Karang | gradient_boosting | observed | 8.3 | 52.1 | 13.4 | 42.5 |
| Hajimena -> Tanjung Karang | gradient_boosting | live | 8.3 | 50.7 | 13.4 | 42.5 |
| Tanjung Karang -> Hajimena | median_duration_baseline | observed | 58.3 | 118.3 | 60.0 | 137.4 |
| Tanjung Karang -> Hajimena | median_duration_baseline | live | 58.7 | 118.7 | 60.0 | 137.0 |
| Tanjung Karang -> Hajimena | random_forest | observed | 25.0 | 78.4 | 18.0 | 87.9 |
| Tanjung Karang -> Hajimena | random_forest | live | 25.3 | 82.0 | 19.8 | 88.1 |
| Tanjung Karang -> Hajimena | gradient_boosting | observed | 10.0 | 98.1 | 24.0 | 82.1 |
| Tanjung Karang -> Hajimena | gradient_boosting | live | 10.1 | 101.0 | 25.5 | 82.0 |

## Interpretasi

- Hajimena -> Tanjung Karang, random_forest: gap LOGO - training = +26.3 detik; MAE sore 40.9 detik. Gap positif menunjukkan performa pada trip baru lebih lemah daripada pada baris training, tetapi dengan hanya tiga trip training per arah, ini **indikasi**, bukan estimasi overfitting yang presisi.
- Hajimena -> Tanjung Karang, gradient_boosting: gap LOGO - training = +42.4 detik; MAE sore 42.5 detik. Gap positif menunjukkan performa pada trip baru lebih lemah daripada pada baris training, tetapi dengan hanya tiga trip training per arah, ini **indikasi**, bukan estimasi overfitting yang presisi.
- Tanjung Karang -> Hajimena, random_forest: gap LOGO - training = +56.7 detik; MAE sore 88.1 detik. Gap positif menunjukkan performa pada trip baru lebih lemah daripada pada baris training, tetapi dengan hanya tiga trip training per arah, ini **indikasi**, bukan estimasi overfitting yang presisi.
- Tanjung Karang -> Hajimena, gradient_boosting: gap LOGO - training = +90.8 detik; MAE sore 82.0 detik. Gap positif menunjukkan performa pada trip baru lebih lemah daripada pada baris training, tetapi dengan hanya tiga trip training per arah, ini **indikasi**, bukan estimasi overfitting yang presisi.

Tidak ditemukan penggunaan waktu finis atau titik tujuan yang diambil dari trip testing sebagai fitur. Rolling/cumulative memakai riwayat yang sudah diterima; pembagian berdasarkan trip mencegah baris GPS satu perjalanan bocor ke train dan test. `elapsed_seconds` adalah fitur waktu yang berpotensi menghafal durasi khas rute; ablation terpisah pada data training lama ada di `ablation.csv`. Koordinat lintasan juga dapat bertindak sebagai proksi progres rute; feature importance impurity bukan bukti kausal.
RF pada TK→H memberi importance LOGO rata-rata sekitar 0,244 untuk `elapsed_seconds`, sementara H→TK sekitar 0,002. Dalam ablation eksploratif data training lama, menghilangkan elapsed menurunkan MAE LOGO RF TK→H dari 78,4 ke 61,5 detik; H→TK hampir sama (46,2 vs 46,1). Ini mendukung hipotesis ketergantungan durasi pada arah TK→H, **bukan** izin mengubah model dari uji terbaru.
Learning curve menggunakan clone eksperimen pada data training **lama saja**, dengan 1 atau 2 perjalanan training dan perjalanan lain holdout. Model produksi/refit tidak disentuh dan tidak ada tuning dari uji independen. Dengan tiga trip training per arah, tren kurva tidak cukup untuk menentukan jumlah data optimum.
Keterlambatan SIM800L menurunkan ketersediaan ETA; model hanya bisa dievaluasi live saat posisi sampai sebelum finis dan usia <=60 detik. Perbandingan kualitas model dan kualitas komunikasi harus dipisahkan.
Kesimpulan: gap training-LOGO RF sebesar 26,3 detik (H→TK) dan 56,7 detik (TK→H) serta kekalahan AI dari baseline pada sebagian trip sore merupakan **indikasi overfitting/generalisasi terbatas**. Tidak ada bukti langsung data leakage dari audit fitur dan pemisahan trip. Namun semua empat trip sore punya gap GPS besar dan waktu kedatangan hanya diketahui sampai menit; bukti belum cukup untuk menyatakan overfitting definitif atau menentukan retraining. Pertahankan model sebagai prototipe beku; kumpulkan perjalanan berlabel detik, GPS lebih lengkap, dan kondisi lebih beragam sebelum keputusan retraining.
