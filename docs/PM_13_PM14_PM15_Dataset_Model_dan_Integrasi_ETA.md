# PM_13, PM_14, PM_15 — Dataset Lokal, Evaluasi Model, dan Integrasi ETA Dua Arah

**Versi Dokumen:** 1.0 (25 Desember 2026)  
**Acuan:** Draf Sementara Laporan Akhir (Bagian 7.7 & 8.7), [FINAL_MODEL_DECISION.md](../backend/experiments/eta_model_v2/FINAL_MODEL_DECISION.md), [report.md (dini hari 14 Des)](../backend/experiments/eta_independent_2026-12-14/report.md), [report.md (sore 14 Des)](../backend/experiments/eta_independent_2026-12-14_evening/report.md), [FRONTEND_ETA_HANDOVER.md](../FRONTEND_ETA_HANDOVER.md), dan [FRONTEND_ETA_INTEGRATION.md](FRONTEND_ETA_INTEGRATION.md).

---

## 1. PM_13 — Dataset Lokal dan Label ETA (Issue #14)

### 1.1 Perubahan dari Rencana Awal
- **Koridor data lokal:** berubah dari usulan *Tanjung Karang → Hajimena → Kotabumi* menjadi **Hajimena ↔ Tanjung Karang dua arah** (`H_to_TK` dan `TK_to_H`).
- **Objek uji:** bukan 1 kendaraan dengan 3 trip, melainkan **15 perjalanan** — dua perjalanan **Toyota Hiace Karona** berbeda (secara bergantian) dan sisanya menggunakan **sepeda motor pribadi** menurut keterangan tim. *ID Hiace kedua dan kepastian masuknya ke 15 data masih perlu dikonfirmasi.*
- **Izin mitra:** surat permohonan izin bertanggal **7 Desember 2026**; pengambilan data lokal berlangsung **9–14 Desember 2026**.

### 1.2 Ringkasan Dataset Lokal (Tabel 7.4 Draf Laporan)

| Sesi Pengambilan Data | Jumlah Perjalanan | Titik GPS Mentah |
| --- | :---: | :---: |
| Malam 9–10 Desember 2026 | 6 | 528 |
| Siang 10 Desember 2026 | 3 | 264 |
| Dini hari 14 Desember 2026 | 2 | 154 |
| Sore 14 Desember 2026 | 4 | 240 |
| **Jumlah** | **15** | **1.186** |

### 1.3 Distribusi Penggunaan Data V1 (Tabel 7.5 Draf Laporan)

| Kategori | Jumlah Titik |
| --- | :---: |
| Training V1 (6 perjalanan: 257 `H→TK`, 258 `TK→H`) | 515 |
| Data mentah pengujian independen | 394 |
| Eksperimen pembanding | 90 |
| Data dikeluarkan (13 training + 174 perjalanan lain) | 187 |
| **Total** | **1.186** |

*Catatan keterbatasan:* Dataset *UCI Porto* hanya dipakai sebagai eksperimen awal sesuai proposal, dan *NYC TLC* hanya disebut sebagai referensi. **Penjelasan rinci 13 sampel training yang dikeluarkan** dan verifikasi akhir ID Hiace kedua masih perlu dilengkapi.

### 1.4 Checklist & Rekomendasi Kanban `PM_13`
- [x] Data lokal terkumpul (15 perjalanan / 1.186 titik GPS) dan tersimpan di [backend/experiments/](../backend/experiments/).
- [x] Pembagian data training, pengujian independen, dan pembanding terdokumentasi.
- [x] Validasi awal dataset & laporan uji independen tersedia di repositori.
- [ ] Lengkapi penjelasan alasan 13 sampel dikeluarkan dari 528 titik training.
- [ ] Konfirmasi ID & tanggal perjalanan unit Hiace kedua beserta foto 2 pengujian Karona.
- **Rekomendasi Status Kanban (`#14`):** **`In review`**

---

## 2. PM_14 — Pelatihan dan Perbandingan Model ETA (Issue #15)

### 2.1 Fitur dan Target (Bagian 7.7.3 Draf)
- **8 fitur:** `latitude`, `longitude`, `speed_kmh`, `distance_to_destination_m`, `elapsed_seconds`, `hour_of_day`, `rolling_avg_speed`, `cumulative_distance_m`.
- **Target:** `remaining_time_seconds`.

### 2.2 Konfigurasi Random Forest Regressor V1 (Tabel 7.6 Draf)

| Hyperparameter | Nilai |
| --- | :---: |
| `n_estimators` | 150 |
| `max_depth` | 4 |
| `min_samples_leaf` | 8 |
| `max_features` | 0,75 |
| `random_state` | 42 |

### 2.3 Perbandingan Model (Baseline vs Random Forest vs Gradient Boosting)

Seluruh angka di bawah diverifikasi langsung dari [report.md dini hari](../backend/experiments/eta_independent_2026-12-14/report.md) dan [report.md sore](../backend/experiments/eta_independent_2026-12-14_evening/report.md) (*waktu server / live, usia GPS ≤60 dtk*):

| Evaluasi | Arah | Baseline Median (MAE dtk) | Random Forest V1 (MAE dtk) | Gradient Boosting (MAE dtk) | Catatan |
| --- | :---: | :---: | :---: | :---: | --- |
| **OOF LOGO (training lama, rerata trip)** | `H → TK` | 96,6 | **46,2** | 52,1 | Protokol *Leave-One-Group-Out* antarperjalanan |
| **OOF LOGO (training lama, rerata trip)** | `TK → H` | 114,7 | **78,0** | 96,8 | Protokol *Leave-One-Group-Out* antarperjalanan |
| **Uji independen dini hari 14 Des** | `H → TK` | 0,0 *(kebetulan)* | **11,3** (RMSE 16,9; R² 0,996) | 13,4 (RMSE 17,4; R² 0,996) | **Eksploratif** (celah GPS & akhir tidak terverifikasi GPS) |
| **Uji independen dini hari 14 Des** | `TK → H` | 54,2 | **18,0** (RMSE 27,1; R² 0,988) | 23,4 (RMSE 28,2; R² 0,987) | **Uji utama bersyarat** (label ketelitian menit) |
| **Uji independen sore 14 Des (2 trip, bobot sama)** | `H → TK` | 87,6 | **40,9** | 42,5 | **Eksploratif** (gap 118–279 dtk) |
| **Uji independen sore 14 Des (2 trip, bobot sama)** | `TK → H` | 137,0 | 88,1 | **82,0** | **Eksploratif** (RF & GB kalah dari baseline di trip 2.1/2.2) |

*Catatan:* `R²` bukan persentase akurasi. Seluruh pengujian baru menggunakan label waktu manual berketelitian **menit** (sensitivitas dibahas pada `label_sensitivity.csv`).

### 2.4 Keputusan Model Final ([FINAL_MODEL_DECISION.md](../backend/experiments/eta_model_v2/FINAL_MODEL_DECISION.md))
- Kedua arah **tetap menggunakan Random Forest V1 refit** karena kandidat V2 tidak memenuhi aturan konservatif (tiga pemenang berbeda pada tiga outer fold).
- Artefak tersimpan di `backend/experiments/eta_hajimena_tanjungkarang_training/outputs/models/`.

### 2.5 Checklist & Rekomendasi Kanban `PM_14`
- [x] Membangun baseline median durasi, Random Forest Regressor, dan Gradient Boosting Regressor pada grup trip/fitur yang sama.
- [x] Evaluasi LOGO, uji independen dini hari, dan uji independen sore terdokumentasi di repositori.
- [x] Audit overfitting dan keputusan model final V1 dibekukan (`FINAL_MODEL_DECISION.md`).
- [x] Artefak model, skema fitur, dan hash checksum tersimpan.
- [ ] Tambahkan baris hasil **Gradient Boosting** ke Tabel 8.3 pada dokumen Draf Laporan Akhir.
- **Rekomendasi Status Kanban (`#15`):** **`In review`** (siap **`Done`** begitu Tabel 8.3 di Draf Laporan dilengkapi).

---

## 3. PM_15 — Integrasi ETA dengan Backend dan Dashboard (Issue #16)

### 3.1 Realisasi Integrasi
- **Lingkup berubah** dari *dua target Hajimena & Kotabumi* menjadi **ETA dua arah Random Forest V1 (`H_to_TK` dan `TK_to_H`)**. Rute penuh ke **Kotabumi** tetap dipisahkan tanpa prediksi model baru.
- **Backend (PR `#32`):** [backend/eta_two_way.py](../backend/eta_two_way.py), endpoint `GET /api/trips/{trip_id}/eta`, migrasi `e14a1202_eta_route_direction.py`, pengujian `backend/tests/test_eta_two_way.py`.
- **Frontend:** commit `e6cae30` dan `f26edfe` — polling ETA otomatis setiap **10 detik**, mendukung **9 status API** (`available`, `delayed`, `offline`, `invalid_gps`, `no_active_trip`, `unsupported_route`, `unavailable`, `arrived`, `error`), dan membersihkan prediksi lama saat GPS `offline` / `invalid_gps`.
- **Penumpang:** rute dua arah juga terhubung ke alur publik kode **6 digit** (`f26edfe`).

### 3.2 Checklist & Rekomendasi Kanban `PM_15`
- [x] Keseluruhan 10 butir teknis pada Issue `#16` sudah tercentang dan terintegrasi pada repositori (`PR #32`, `e6cae30`, `f26edfe`).
- [ ] **Bukti versi model aktif produksi di AWS** (tangkapan layar / log respons live) masih perlu dilampirkan sesuai catatan Bagian 7.7.5 Draf Laporan.
- **Rekomendasi Status Kanban (`#16`):** **`In review`** (siap **`Done`** setelah bukti produksi live AWS dilampirkan).
