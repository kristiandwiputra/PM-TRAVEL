# Hasil evaluasi AI ETA untuk dosen

**Ini hasil pengujian out-of-fold, bukan akurasi pada data training.** Script ini hanya menghitung ulang metrik dari `outputs/oof_predictions.csv`; tidak ada training ulang, perubahan dataset, atau perubahan sistem produksi.

SHA-256 file prediksi sumber: `7ea414dce6d6960f53630ad1bc42bb3a99b86ae587dc7b87f1161e6e79b67ca0`. Terdapat 2.559 baris prediksi = (257 + 258 + 338) snapshot × 3 metode. Varian utama dan varian `day-1` **beririsan**, sehingga barisnya tidak digabung menjadi satu klaim akurasi umum.

## Metode dan makna angka

- Setiap prediksi berasal dari fold `LeaveOneGroupOut(run_id)`: seluruh satu perjalanan ditahan untuk testing. Model Random Forest, Gradient Boosting, dan baseline median durasi dibandingkan pada perjalanan yang sama.
- **Per sampel:** setiap titik GPS testing berbobot sama. **Setara per perjalanan:** hitung metrik masing-masing perjalanan, kemudian rata-ratakan sehingga perjalanan yang panjang tidak mendominasi. R² setara/run adalah rerata R² per perjalanan dan lebih tidak stabil.
- MAE/RMSE disajikan dalam menit dan detik. R² adalah koefisien determinasi, **bukan persentase akurasi**; R² × 100 tidak boleh disebut accuracy.
- **Persentase dalam toleransi** = jumlah snapshot dengan error absolut ≤ batas / jumlah snapshot yang dievaluasi × 100. Ini satu-satunya persentase yang dapat disebut tingkat prediksi dalam batas tertentu; bukan jaminan perjalanan mendatang.
- **MAPE dilaporkan hanya untuk target aktual ≥ 60 detik.** Target 0 dan target positif <60 detik dikecualikan dari penyebut MAPE karena pembagian nol/tiny denominator membuat persentase tidak terdefinisi atau meledak. MAE, RMSE, R², dan persentase toleransi tetap menghitung semua snapshot. Jumlah yang dikecualikan ditampilkan di bawah.
- **Pengurangan MAE terhadap baseline** = (MAE baseline − MAE model) / MAE baseline × 100 pada varian, jam, dan cara pembobotan yang sama. Nilai negatif berarti model lebih buruk.
- `Waktu GPS` menilai sisa waktu pada `observed_wib`. `Waktu server` menilai sisa waktu pada `available_at_wib` menggunakan koreksi umur posisi yang sudah dihitung dalam prediksi OOF sebelumnya; ini simulasi offline, bukan uji live perangkat.

## Ringkasan utama: galat dan MAPE

| Varian | Jam | Bobot | Metode | n | MAE mnt | MAE dtk | RMSE mnt | RMSE dtk | R² | MAPE* % | Δ MAE vs baseline % |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Hajimena → Tanjung Karang (utama) | Waktu GPS diamati | sampel | Baseline median | 257 | 1.63 | 98.02 | 1.84 | 110.54 | 0.81 | 31.08 | 0.00 |
| Hajimena → Tanjung Karang (utama) | Waktu GPS diamati | sampel | Random Forest | 257 | 0.78 | 46.86 | 0.96 | 57.56 | 0.95 | 12.18 | 52.19 |
| Hajimena → Tanjung Karang (utama) | Waktu GPS diamati | sampel | Gradient Boosting | 257 | 0.88 | 52.99 | 1.02 | 61.15 | 0.94 | 13.43 | 45.94 |
| Hajimena → Tanjung Karang (utama) | Waktu GPS diamati | perjalanan | Baseline median | 257 | 1.61 | 96.71 | 1.63 | 97.65 | 0.81 | 30.87 | 0.00 |
| Hajimena → Tanjung Karang (utama) | Waktu GPS diamati | perjalanan | Random Forest | 257 | 0.77 | 46.19 | 0.89 | 53.22 | 0.95 | 12.11 | 52.24 |
| Hajimena → Tanjung Karang (utama) | Waktu GPS diamati | perjalanan | Gradient Boosting | 257 | 0.87 | 52.13 | 0.97 | 58.41 | 0.94 | 13.35 | 46.10 |
| Hajimena → Tanjung Karang (utama) | Waktu diterima server | sampel | Baseline median | 257 | 1.63 | 97.88 | 1.84 | 110.48 | 0.80 | 31.69 | 0.00 |
| Hajimena → Tanjung Karang (utama) | Waktu diterima server | sampel | Random Forest | 257 | 0.78 | 46.86 | 0.96 | 57.56 | 0.95 | 12.49 | 52.12 |
| Hajimena → Tanjung Karang (utama) | Waktu diterima server | sampel | Gradient Boosting | 257 | 0.88 | 52.99 | 1.02 | 61.15 | 0.94 | 13.75 | 45.86 |
| Hajimena → Tanjung Karang (utama) | Waktu diterima server | perjalanan | Baseline median | 257 | 1.61 | 96.58 | 1.63 | 97.61 | 0.79 | 31.52 | 0.00 |
| Hajimena → Tanjung Karang (utama) | Waktu diterima server | perjalanan | Random Forest | 257 | 0.77 | 46.19 | 0.89 | 53.22 | 0.95 | 12.44 | 52.18 |
| Hajimena → Tanjung Karang (utama) | Waktu diterima server | perjalanan | Gradient Boosting | 257 | 0.87 | 52.13 | 0.97 | 58.41 | 0.94 | 13.69 | 46.03 |
| Tanjung Karang → Hajimena (utama) | Waktu GPS diamati | sampel | Baseline median | 258 | 2.02 | 120.97 | 2.14 | 128.12 | 0.75 | 35.06 | 0.00 |
| Tanjung Karang → Hajimena (utama) | Waktu GPS diamati | sampel | Random Forest | 258 | 1.35 | 80.91 | 1.71 | 102.75 | 0.84 | 19.32 | 33.11 |
| Tanjung Karang → Hajimena (utama) | Waktu GPS diamati | sampel | Gradient Boosting | 258 | 1.68 | 100.69 | 2.09 | 125.59 | 0.76 | 26.90 | 16.76 |
| Tanjung Karang → Hajimena (utama) | Waktu GPS diamati | perjalanan | Baseline median | 258 | 1.97 | 118.33 | 1.98 | 118.62 | 0.76 | 34.48 | 0.00 |
| Tanjung Karang → Hajimena (utama) | Waktu GPS diamati | perjalanan | Random Forest | 258 | 1.31 | 78.41 | 1.45 | 87.00 | 0.85 | 18.57 | 33.74 |
| Tanjung Karang → Hajimena (utama) | Waktu GPS diamati | perjalanan | Gradient Boosting | 258 | 1.64 | 98.10 | 1.82 | 109.32 | 0.77 | 26.13 | 17.10 |
| Tanjung Karang → Hajimena (utama) | Waktu diterima server | sampel | Baseline median | 258 | 1.95 | 117.05 | 2.08 | 124.88 | 0.78 | 32.04 | 0.00 |
| Tanjung Karang → Hajimena (utama) | Waktu diterima server | sampel | Random Forest | 258 | 1.34 | 80.52 | 1.71 | 102.50 | 0.85 | 18.94 | 31.21 |
| Tanjung Karang → Hajimena (utama) | Waktu diterima server | sampel | Gradient Boosting | 258 | 1.66 | 99.30 | 2.08 | 124.67 | 0.78 | 25.23 | 15.16 |
| Tanjung Karang → Hajimena (utama) | Waktu diterima server | perjalanan | Baseline median | 258 | 1.91 | 114.75 | 1.94 | 116.45 | 0.79 | 31.82 | 0.00 |
| Tanjung Karang → Hajimena (utama) | Waktu diterima server | perjalanan | Random Forest | 258 | 1.30 | 78.05 | 1.45 | 86.85 | 0.86 | 18.66 | 31.98 |
| Tanjung Karang → Hajimena (utama) | Waktu diterima server | perjalanan | Gradient Boosting | 258 | 1.61 | 96.83 | 1.81 | 108.69 | 0.79 | 24.99 | 15.61 |
| Tanjung Karang → Hajimena (+ day-1) | Waktu GPS diamati | sampel | Baseline median | 338 | 1.53 | 91.98 | 1.76 | 105.82 | 0.82 | 25.89 | 0.00 |
| Tanjung Karang → Hajimena (+ day-1) | Waktu GPS diamati | sampel | Random Forest | 338 | 1.17 | 70.03 | 1.36 | 81.55 | 0.89 | 17.63 | 23.86 |
| Tanjung Karang → Hajimena (+ day-1) | Waktu GPS diamati | sampel | Gradient Boosting | 338 | 1.33 | 79.89 | 1.58 | 94.78 | 0.86 | 22.83 | 13.14 |
| Tanjung Karang → Hajimena (+ day-1) | Waktu GPS diamati | perjalanan | Baseline median | 338 | 1.48 | 88.75 | 1.48 | 88.96 | 0.85 | 25.04 | 0.00 |
| Tanjung Karang → Hajimena (+ day-1) | Waktu GPS diamati | perjalanan | Random Forest | 338 | 1.14 | 68.70 | 1.25 | 75.00 | 0.90 | 17.32 | 22.59 |
| Tanjung Karang → Hajimena (+ day-1) | Waktu GPS diamati | perjalanan | Gradient Boosting | 338 | 1.31 | 78.75 | 1.44 | 86.40 | 0.86 | 22.72 | 11.26 |
| Tanjung Karang → Hajimena (+ day-1) | Waktu diterima server | sampel | Baseline median | 338 | 1.48 | 88.92 | 1.71 | 102.79 | 0.84 | 23.73 | 0.00 |
| Tanjung Karang → Hajimena (+ day-1) | Waktu diterima server | sampel | Random Forest | 338 | 1.17 | 70.03 | 1.36 | 81.55 | 0.90 | 17.57 | 21.24 |
| Tanjung Karang → Hajimena (+ day-1) | Waktu diterima server | sampel | Gradient Boosting | 338 | 1.33 | 79.72 | 1.58 | 94.66 | 0.87 | 21.40 | 10.35 |
| Tanjung Karang → Hajimena (+ day-1) | Waktu diterima server | perjalanan | Baseline median | 338 | 1.43 | 85.98 | 1.45 | 87.26 | 0.87 | 23.40 | 0.00 |
| Tanjung Karang → Hajimena (+ day-1) | Waktu diterima server | perjalanan | Random Forest | 338 | 1.14 | 68.69 | 1.25 | 74.99 | 0.91 | 17.46 | 20.11 |
| Tanjung Karang → Hajimena (+ day-1) | Waktu diterima server | perjalanan | Gradient Boosting | 338 | 1.31 | 78.60 | 1.44 | 86.31 | 0.87 | 21.44 | 8.59 |

*MAPE memakai target aktual ≥60 detik saja; lihat cakupan di bawah. `n` pada baris bobot perjalanan tetap jumlah snapshot, sedangkan metrik adalah rerata antar-run.*

## Persentase prediksi dalam batas toleransi

| Varian | Jam | Bobot | Metode | ≤30 dtk | ≤1 mnt | ≤2 mnt | ≤3 mnt |
|---|---|---|---|---|---|---|---|
| Hajimena → Tanjung Karang (utama) | Waktu GPS diamati | sampel | Baseline median | 33.5% | 34.6% | 67.3% | 100.0% |
| Hajimena → Tanjung Karang (utama) | Waktu GPS diamati | sampel | Random Forest | 35.0% | 66.1% | 97.3% | 99.6% |
| Hajimena → Tanjung Karang (utama) | Waktu GPS diamati | sampel | Gradient Boosting | 22.2% | 62.6% | 96.5% | 99.6% |
| Hajimena → Tanjung Karang (utama) | Waktu GPS diamati | perjalanan | Baseline median | 34.0% | 35.1% | 70.5% | 100.0% |
| Hajimena → Tanjung Karang (utama) | Waktu GPS diamati | perjalanan | Random Forest | 35.3% | 67.0% | 97.5% | 99.6% |
| Hajimena → Tanjung Karang (utama) | Waktu GPS diamati | perjalanan | Gradient Boosting | 22.0% | 64.2% | 96.8% | 99.6% |
| Hajimena → Tanjung Karang (utama) | Waktu diterima server | sampel | Baseline median | 33.5% | 34.6% | 67.3% | 100.0% |
| Hajimena → Tanjung Karang (utama) | Waktu diterima server | sampel | Random Forest | 35.0% | 66.1% | 97.3% | 99.6% |
| Hajimena → Tanjung Karang (utama) | Waktu diterima server | sampel | Gradient Boosting | 22.2% | 62.6% | 96.5% | 99.6% |
| Hajimena → Tanjung Karang (utama) | Waktu diterima server | perjalanan | Baseline median | 34.0% | 35.1% | 70.5% | 100.0% |
| Hajimena → Tanjung Karang (utama) | Waktu diterima server | perjalanan | Random Forest | 35.3% | 67.0% | 97.5% | 99.6% |
| Hajimena → Tanjung Karang (utama) | Waktu diterima server | perjalanan | Gradient Boosting | 22.0% | 64.2% | 96.8% | 99.6% |
| Tanjung Karang → Hajimena (utama) | Waktu GPS diamati | sampel | Baseline median | 0.0% | 0.0% | 65.1% | 100.0% |
| Tanjung Karang → Hajimena (utama) | Waktu GPS diamati | sampel | Random Forest | 33.3% | 45.0% | 65.9% | 96.9% |
| Tanjung Karang → Hajimena (utama) | Waktu GPS diamati | sampel | Gradient Boosting | 32.6% | 37.6% | 55.4% | 79.8% |
| Tanjung Karang → Hajimena (utama) | Waktu GPS diamati | perjalanan | Baseline median | 0.0% | 0.0% | 68.1% | 100.0% |
| Tanjung Karang → Hajimena (utama) | Waktu GPS diamati | perjalanan | Random Forest | 34.2% | 46.5% | 68.1% | 97.0% |
| Tanjung Karang → Hajimena (utama) | Waktu GPS diamati | perjalanan | Gradient Boosting | 33.7% | 38.7% | 57.4% | 80.5% |
| Tanjung Karang → Hajimena (utama) | Waktu diterima server | sampel | Baseline median | 0.0% | 3.9% | 67.8% | 100.0% |
| Tanjung Karang → Hajimena (utama) | Waktu diterima server | sampel | Random Forest | 33.3% | 46.9% | 65.9% | 96.9% |
| Tanjung Karang → Hajimena (utama) | Waktu diterima server | sampel | Gradient Boosting | 32.6% | 40.3% | 56.2% | 79.8% |
| Tanjung Karang → Hajimena (utama) | Waktu diterima server | perjalanan | Baseline median | 0.0% | 3.5% | 70.6% | 100.0% |
| Tanjung Karang → Hajimena (utama) | Waktu diterima server | perjalanan | Random Forest | 34.2% | 48.2% | 68.1% | 97.0% |
| Tanjung Karang → Hajimena (utama) | Waktu diterima server | perjalanan | Gradient Boosting | 33.7% | 41.2% | 58.1% | 80.5% |
| Tanjung Karang → Hajimena (+ day-1) | Waktu GPS diamati | sampel | Baseline median | 0.0% | 72.2% | 73.4% | 100.0% |
| Tanjung Karang → Hajimena (+ day-1) | Waktu GPS diamati | sampel | Random Forest | 21.6% | 47.3% | 82.0% | 99.7% |
| Tanjung Karang → Hajimena (+ day-1) | Waktu GPS diamati | sampel | Gradient Boosting | 23.7% | 46.4% | 68.6% | 99.4% |
| Tanjung Karang → Hajimena (+ day-1) | Waktu GPS diamati | perjalanan | Baseline median | 0.0% | 75.0% | 76.1% | 100.0% |
| Tanjung Karang → Hajimena (+ day-1) | Waktu GPS diamati | perjalanan | Random Forest | 22.1% | 48.4% | 83.4% | 99.7% |
| Tanjung Karang → Hajimena (+ day-1) | Waktu GPS diamati | perjalanan | Gradient Boosting | 24.3% | 47.6% | 69.8% | 99.5% |
| Tanjung Karang → Hajimena (+ day-1) | Waktu diterima server | sampel | Baseline median | 0.0% | 75.1% | 75.4% | 100.0% |
| Tanjung Karang → Hajimena (+ day-1) | Waktu diterima server | sampel | Random Forest | 21.6% | 47.3% | 82.0% | 99.7% |
| Tanjung Karang → Hajimena (+ day-1) | Waktu diterima server | sampel | Gradient Boosting | 23.7% | 47.3% | 68.6% | 99.4% |
| Tanjung Karang → Hajimena (+ day-1) | Waktu diterima server | perjalanan | Baseline median | 0.0% | 77.7% | 77.9% | 100.0% |
| Tanjung Karang → Hajimena (+ day-1) | Waktu diterima server | perjalanan | Random Forest | 22.1% | 48.4% | 83.4% | 99.7% |
| Tanjung Karang → Hajimena (+ day-1) | Waktu diterima server | perjalanan | Gradient Boosting | 24.3% | 48.4% | 69.8% | 99.5% |

Grafik: `outputs/accuracy_evaluation/tolerance_per_sample.png` dan `tolerance_equal_run.png`. Garis grafik memakai **prediksi testing out-of-fold**, bukan model refit pada data training.

## Cakupan MAPE dan target mendekati nol

| Varian | Jam | Total snapshot | MAPE dipakai (≥60 dtk) | Dikecualikan (<60 dtk) | Target tepat 0 | Target 0–<60 dtk |
|---|---|---|---|---|---|---|
| Hajimena → Tanjung Karang (utama) | Waktu GPS diamati | 257 | 240 | 17 | 0 | 17 |
| Hajimena → Tanjung Karang (utama) | Waktu diterima server | 257 | 240 | 17 | 0 | 17 |
| Tanjung Karang → Hajimena (utama) | Waktu GPS diamati | 258 | 250 | 8 | 0 | 8 |
| Tanjung Karang → Hajimena (utama) | Waktu diterima server | 258 | 237 | 21 | 0 | 21 |
| Tanjung Karang → Hajimena (+ day-1) | Waktu GPS diamati | 338 | 330 | 8 | 0 | 8 |
| Tanjung Karang → Hajimena (+ day-1) | Waktu diterima server | 338 | 315 | 23 | 0 | 23 |

## Rata-rata kesalahan tiap perjalanan

Tabel rinci tiap run, model, dan jam tersedia di `outputs/accuracy_evaluation/per_run_accuracy_metrics.csv`. Ini membantu melihat apakah hasil gabungan disebabkan satu perjalanan yang sangat mudah/sulit. `day-1` adalah kandidat bersyarat, bukan uji pada hari baru yang independen.

## Kesimpulan yang aman disampaikan

- **Hajimena → Tanjung Karang (utama):** Random Forest MAE setara/run 46.2 detik; baseline 96.7 detik; pengurangan 52.2%. Baca juga persentase toleransi pada tabel, bukan menyebut R² sebagai accuracy.
- **Tanjung Karang → Hajimena (utama):** Random Forest MAE setara/run 78.4 detik; baseline 118.3 detik; pengurangan 33.7%. Baca juga persentase toleransi pada tabel, bukan menyebut R² sebagai accuracy.
- **Tanjung Karang → Hajimena (+ day-1):** Random Forest MAE setara/run 68.7 detik; baseline 88.8 detik; pengurangan 22.6%. Baca juga persentase toleransi pada tabel, bukan menyebut R² sebagai accuracy.

**Keterbatasan utama:** hanya tiga perjalanan malam per arah, dan keempat perjalanan pada varian `day-1` tetap sedikit; data uji per fold masih berasal dari koridor/sesi yang berkaitan. Koordinat tujuan dan waktu tiba manual belum menjadi standar lapangan yang terverifikasi. Persentase toleransi, MAPE, dan pengurangan MAE di sini adalah hasil historis out-of-fold; tidak menjamin akurasi sistem live atau hari baru. Pengujian akhir tetap memerlukan perjalanan yang dikumpulkan kemudian dan tidak dipakai memilih model.

File yang dihasilkan: `accuracy_summary.csv`, `per_run_accuracy_metrics.csv`, dua grafik PNG, dan laporan ini. Seluruh keluaran berada di `outputs/accuracy_evaluation/` kecuali laporan Markdown ini di folder eksperimen.
