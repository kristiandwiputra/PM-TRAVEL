# PM_19 — Draf Tabel Realisasi Kebutuhan (Tabel 7.7) dan Matriks Keterlacakan (Tabel 8.4)

**Versi Dokumen:** 1.0 (25 Desember 2026)  
**Sumber Kebutuhan:** [PM_02_Kebutuhan_dan_Batasan.md](PM_02_Kebutuhan_dan_Batasan.md) (`FR-01`–`FR-19`, `NFR-01`–`NFR-15`)  
**Sumber Realisasi:** Repositori `NEXUS Tracker` (`f26edfe` + penyelarasan `ca52344`–`bcaaffa`), User Manual v1.0, dan Draf Sementara Laporan Akhir.

> **Catatan Kejujuran Audit:** Status *"Terimplementasi"* berarti kode/artefak ada di repositori, **bukan** otomatis lulus seluruh uji formal lapangan/produksi. Kolom *Hasil Uji* membedakan dengan tegas antara **bukti repo / unit test** dan **uji formal yang masih kosong**.

---

## 1. Tabel 7.7 — Status Realisasi Kebutuhan Fungsional (`FR-01`–`FR-19`)

| ID | Uraian Singkat Kebutuhan (SRS / `PM_02`) | Prioritas | Status Realisasi | Bukti Aktual / Catatan Perubahan |
| :---: | --- | :---: | :---: | --- |
| **FR-01** | ESP32 membaca koordinat, waktu, kecepatan, dan validitas GPS GY-NEO6M | Must | **Terimplementasi** | `firmware/PM_TRAVEL_ESP32_PM08_FINAL.ino` (`GPIO16/17`); 1.186 titik GPS mentah di 15 perjalanan |
| **FR-02** | Identitas unik tiap pesan & simpan sementara saat koneksi putus | Must | **Sebagian** | `message_id` & antrean FIFO 60 pesan / `DROP_OLDEST`; uji historis ~30 mnt: 180 antre, 117 dibuang |
| **FR-03** | Kirim telemetri berkala via GSM/GPRS SIM800L & MQTT + kirim ulang | Must | **Terimplementasi (Berubah Modul)** | Menggunakan **SIM800L V2** + Relay `GPIO23` (logika recovery di firmware; bukti fisik belum ada) |
| **FR-04** | Backend verifikasi perangkat, validasi telemetri, tangani pesan invalid | Must | **Terimplementasi** | `backend/mqtt_subscriber.py`, `backend/tests/test_pm08_live.py` |
| **FR-05** | Simpan `observed_at` & `received_at`, cegah duplikat & pemunduran posisi | Must | **Terimplementasi** | `backend/models.py`, `backend/mqtt_subscriber.py`, `backend/tests/test_pm08_live.py` |
| **FR-06** | Kelola kendaraan, perangkat, rute, target; akun teknis oleh admin | Must | **Terimplementasi** | `backend/vehicles_api.py`, `devices_api.py`, `route_targets_api.py`, `admin_api.py` (`f26edfe`) |
| **FR-07** | Mulai, perbarui, dan akhiri perjalanan (1 trip aktif per kendaraan) | Must | **Terimplementasi** | `backend/trips_api.py`, `trip_core.py`, `backend/tests/test_pm10_api.py` |
| **FR-08** | Penumpang akses info trip aktif via tautan/kode tanpa login | Must | **Terimplementasi (Berubah Format Kode)** | `backend/public_api.py`, `frontend/src/App.jsx`; menggunakan **kode tiket 6 digit** (`f26edfe`) |
| **FR-09** | Dashboard tampilkan posisi terakhir di peta, status trip, waktu update | Must | **Terimplementasi** | `frontend/src/App.jsx`, Leaflet + mode Jalan/Satelit/Medan + Capacitor (`id.nexustrack.app`) |
| **FR-10** | Estimasi ETA menuju **Hajimena** | Must | **Terimplementasi (Berubah Arah)** | Model **Random Forest V1** untuk `TK_to_H` & `H_to_TK` (`backend/eta_two_way.py`, PR `#32`) |
| **FR-11** | Estimasi ETA menuju **Kotabumi** | Must | **Belum / Di Luar Model V1** | Alur koridor penuh tetap ada di API/UI, namun model RF V1 hanya untuk `H ↔ TK` |
| **FR-12** | Status perjalanan (belum berangkat, berlangsung, tiba target, selesai) | Must | **Terimplementasi** | `backend/trips_api.py`, `frontend/src/App.jsx`, User Manual v1.0 |
| **FR-13** | Penanda belum ada lokasi, GPS invalid, terlambat, tidak ada pembaruan | Must | **Terimplementasi** | 9 status API ETA & indikator kesegaran GPS di `frontend/src/App.jsx` & `api.js` |
| **FR-14** | Periksa validitas masukan/model; fallback atau nyatakan `unavailable` | Must | **Terimplementasi** | `backend/eta_two_way.py`, `frontend/tests/live-api.test.mjs` (sembunyikan ETA saat GPS >60 dtk) |
| **FR-15** | Log teknis kesalahan penerimaan, komunikasi, pengolahan, dan layanan | Must | **Sebagian** | Log backend & portal `/backend` Live MQTT (`backend/backend_ui.py`); audit log formal belum dirangkum |
| **FR-16** | Admin dapat menjalankan pengelolaan/penghapusan data sesuai retensi | Must | **Belum Ada Bukti Uji Formal** | Kebijakan retensi 90 hari tercatat; bukti eksekusi `TC-S04` pada data uji berumur belum tersedia |
| **FR-17** | Ekspor data perjalanan sederhana untuk pengujian/evaluasi model | Should | **Sebagian** | Query baca-saja `export_gps_readonly.sql` (commit `1d04c00`) & CSV di `backend/experiments/` |
| **FR-18** | Autentikasi & RBAC membedakan Admin HQ, Operator Agen, & Penumpang | Must | **Terimplementasi** | `backend/auth.py`, `admin_api.py`, migrasi `f3b8c901`, `backend/tests/test_three_roles.py` |
| **FR-19** | Operator melihat riwayat perjalanan tersimpan | Must | **Terimplementasi** | `GET /api/trips/`, `GET /api/trips/{id}/positions`, halaman Riwayat di User Manual v1.0 |

---

## 2. Tabel 7.7 (lanjutan) — Status Realisasi Kebutuhan Non-Fungsional (`NFR-01`–`NFR-15`)

| ID | Aspek | Target `PM_02` | Status Aktual / Bukti |
| :---: | --- | --- | --- |
| **NFR-01** | Kesegaran data | ≥95% tampil ≤30 dtk (jaringan stabil) | **Belum diuji formal** (indikator `≤30`/`30–60`/`>60 dtk` sudah ada di UI/API; uji jaringan 2G mencatat delay & gap) |
| **NFR-02** | Kinerja API | p95 ≤2 dtk pada 20 pengguna | **Belum diuji beban** |
| **NFR-03** | Ketersediaan | ≥95% selama 24 jam | **Belum diuji formal 24 jam** |
| **NFR-04** | Keandalan buffer | ≥95% tersimpan dalam 10 mnt (putus 5 mnt) | **Terbatas / Belum memenuhi** (bukti historis ~30 mnt: 180 masuk antre, 117 dibuang `DROP_OLDEST`) |
| **NFR-05** | Keamanan | HTTPS, JWT, RBAC, kredensial privat, MQTT aman | **Sebagian** (HTTPS `nexus-tracker.duckdns.org`, JWT & RBAC ada; bukti audit formal TLS MQTT belum dilampirkan) |
| **NFR-06** | Privasi | Kode sulit ditebak, tanpa riwayat publik, retensi 90 hari | **Sebagian** (riwayat tidak terbuka ke publik; kode berubah ke 6 digit angka; bukti uji retensi `TC-S04` belum ada) |
| **NFR-07** | Kompatibilitas | ≥2 browser modern & layar mulai 360 px | **Sebagian** (UI responsif desktop + seluler terverifikasi di browser lokal `1280×800` & `390×844`; uji formal lintas browser menyusul) |
| **NFR-08** | Pemeliharaan | Health check, env config, log teknis | **Terimplementasi** (endpoint `/health`, `/health/db`, `.env.example`, portal `/backend`) |
| **NFR-09** | Kemudahan penggunaan | UAT & SUS (target ≥68) | **Belum dilaksanakan** (formulir siap di [PM_17_PM18](PM_17_PM18_Rencana_Uji_dan_Form_UAT_SUS.md); belum ada responden asli) |
| **NFR-10** | Portabilitas | Dapat dijalankan ulang di Linux lain | **Sebagian** (sudah berpindah ke AWS dengan konfigurasi Linux; dokumentasi Docker Compose/instance AWS belum lengkap) |
| **NFR-11** | Integritas data | Idempoten & tidak mundur saat out-of-order | **Terimplementasi (unit test)** (`test_pm08_live.py`, `test_pm10_api.py`) |
| **NFR-12** | Pemantauan teknis | Status layanan, `last_seen`, log kesalahan | **Terimplementasi** (`backend/backend_ui.py`, Issue `#31` closed) |
| **NFR-13** | Kestabilan catu daya | Kontinu ≥4 jam & 1 perjalanan aktual | **Berubah spesifikasi / Belum diuji formal** (berubah dari powerbank → **aki Yuasa YTZ6V 12 V 5 Ah**; hasil pengukuran durasi belum ada) |
| **NFR-14** | Validitas keluaran ETA | Durasi ≥0, konsisten, fallback/unavailable | **Terimplementasi** (`backend/eta_two_way.py`, `test_eta_two_way.py`, `live-api.test.mjs`) |
| **NFR-15** | Akurasi prediksi ETA | MAE ≤5/≤10 mnt & ≥10% lebih baik dari baseline | **Sebagian (eksploratif `H ↔ TK`)** — RF V1 unggul pada rerata uji dini hari/sore `H→TK`, tetapi kalah dari baseline pada trip sore 2.1/2.2; Kotabumi belum diuji ([PM_13–PM_15](PM_13_PM14_PM15_Dataset_Model_dan_Integrasi_ETA.md)) |

---

## 3. Tabel 8.4 — Matriks Keterlacakan (`ID SRS → Modul/Berkas → ID STP → Status`)

| ID SRS | Modul / Berkas Utama | ID Uji STP | Bukti Pengujian / Catatan | Status |
| :---: | --- | :---: | --- | :---: |
| FR-01 | `firmware/PM_TRAVEL_ESP32_PM08_FINAL.ino` | TC-F01 | 1.186 titik GPS mentah; log serial belum ditautkan | Sebagian bukti |
| FR-02 / NFR-04 | Firmware FIFO 60 (`DROP_OLDEST`) | TC-I02 | Uji historis ~30 mnt: 180 antre, 117 dibuang | Terbatas |
| FR-03 | `SIM800L V2` + `Relay_GPIO23_Diagnostic` | TC-I01 | Data masuk AWS; bukti recovery fisik belum ada | Sebagian bukti |
| FR-04 / FR-05 / NFR-11 | `backend/mqtt_subscriber.py` | TC-S01 / TC-I03 | `backend/tests/test_pm08_live.py` | Lulus unit test |
| FR-06 / FR-07 / FR-12 / FR-19 | `backend/trips_api.py`, `admin_api.py`, `vehicles_api.py` | TC-F02 / F03 / F06 / F09 | `test_pm10_api.py`, `test_three_roles.py` | Lulus unit test |
| FR-08 / FR-18 / NFR-05 | `backend/public_api.py`, `auth.py` | TC-F04 / TC-S02 / TC-S03 | `test_three_roles.py`; uji formal TLS MQTT menyusul | Sebagian bukti |
| FR-09 / FR-13 / NFR-07 | `frontend/src/App.jsx`, `api.js` | TC-F05 / TC-F07 / TC-P06 | `frontend/tests/live-api.test.mjs`, User Manual v1.0 | Sebagian bukti |
| FR-10 / FR-14 / NFR-14 / NFR-15 | `backend/eta_two_way.py`, `backend/experiments/` | TC-I04 / TC-ML01–ML04 | `test_eta_two_way.py`, `report.md` (dini hari & sore) | Eksploratif `H ↔ TK` |
| FR-11 | Koridor penuh Kotabumi | TC-ML03 | Di luar cakupan model RF V1 | Belum tersedia |
| FR-15 / NFR-08 / NFR-12 | `backend/backend_ui.py`, `/health` | TC-I05 | Issue `#31` closed | Terimplementasi |
| FR-16 / NFR-06 | Kebijakan retensi 90 hari | TC-S04 | Belum ada bukti eksekusi data uji berumur | Belum diuji |
| FR-17 | `export_gps_readonly.sql` | TC-F08 | Commit `1d04c00` | Tersedia (Should) |
| NFR-01 / NFR-02 / NFR-03 | AWS (`nexus-tracker.duckdns.org`) | TC-P01 / P02 / P03 / P05 | Belum ada hasil uji beban 20 user / 24 jam | Belum diuji |
| NFR-09 | Form UAT & SUS ([PM_17_PM18](PM_17_PM18_Rencana_Uji_dan_Form_UAT_SUS.md)) | TC-U01 | Belum ada responden asli | Belum diuji |
| NFR-10 | Deployment Linux AWS | TC-P06 | Spesifikasi instance & dokumentasi restore menyusul | Sebagian bukti |
| NFR-13 | Aki Yuasa YTZ6V 12 V 5 Ah | TC-P04 | Pengukuran durasi aktual belum tersedia | Belum diuji |
