# Rekap & Draf Notulen `MEET_03` s.d. `MEET_09` (Lampiran J)

**Proyek:** NEXUS Tracker (`PM-TRAVEL`)  
**Peserta Hadir (Seluruh Diskusi):** Maulana Rizki Ramadhani, Ariel Ivan Permana, Kristian Dwi Putra, Muhammad Arinal Haq, Sendi Aryadita  
**Status Tanggal:** Tanggal bertanda **`~`** adalah **perkiraan urutan mingguan yang diselaraskan dengan riwayat commit/repo** — *silakan cocokkan dengan riwayat chat WA/foto sebelum finalisasi laporan.*

> **Catatan Kejujuran:** Bagian **UAT & SUS** pada `MEET_08` tetap dibiarkan **belum terisi / direncanakan** sampai responden asli mengisi kuesioner. Draf laporan melarang keras pembuatan skor responden fiktif.

---

## `MEET_03` — Review Arsitektur Perangkat dan Rancangan Dashboard (Issue `#23`)
- **Tanggal (perkiraan):** `~20 Oktober 2026` *(M3–M4; +1 minggu setelah MEET_02)*
- **Kartu terkait:** `PM_03`, `PM_04`, `PM_11`, `PM_16`
- **Peserta hadir:** Seluruh tim (5 anggota)
- **Ringkasan hasil:**
  1. Arsitektur yang disepakati & di-deploy: **GPS GY-NEO6M → ESP32 (+ relay recovery GPIO23) → SIM800L V2 (GPRS/MQTT TLS port 8883) → AWS EC2 `nexus-server` (`c7i-flex.large`, `ap-southeast-2b`, `3.24.114.164`) → Mosquitto → FastAPI + PostgreSQL/PostGIS → Nginx HTTPS (`nexus-tracker.duckdns.org`) → React/Leaflet (+ Capacitor Android/iOS)**.
  2. Rancangan dashboard diselaraskan ke branding **NEXUS Tracker** (*Track With The Journey!*), 3 peran (**Admin HQ**, **Operator Agen**, **Penumpang**), dan kode tiket 6 digit.
  3. Perubahan perangkat catu daya (powerbank → aki Yuasa YTZ6V 12 V 5 Ah + step-down digital 5 V + Box X6/akrilik) dicatat sebagai penyesuaian pada `PM_04`.
- **Bukti repo:** [PM_03_Arsitektur_Sistem.md](PM_03_Arsitektur_Sistem.md) (`ca52344`, `85b96b9`), [PM_11_Alur_dan_Rancangan_Dashboard.md](PM_11_Alur_dan_Rancangan_Dashboard.md) (`18c6b8a`), [PM_16_Deployment_AWS.md](PM_16_Deployment_AWS.md).

---

## `MEET_04` — Review Progres Perangkat, Komunikasi, dan Backend (Issue `#24`)
- **Tanggal (perkiraan):** `~27 November 2026` *(disinkronkan dengan bukti penerimaan GPS lokal `PM_08/PM_12`)*
- **Kartu terkait:** `PM_04`, `PM_05`, `PM_06`, `PM_07`, `PM_08`, tahap awal `PM_16`
- **Peserta hadir:** Seluruh tim (5 anggota)
- **Ringkasan hasil:**
  1. Jalur GPS → ESP32 → MQTT → FastAPI → PostgreSQL/PostGIS lokal terbukti menerima telemetri alat `PMT-001` (50 pesan/10 mnt, 48 valid pada `27 Nov 2026`).
  2. **Kendala utama:** **sinyal modul GSM SIM800L V2 sering terputus/hilang karena masih bergantung pada jaringan 2G (belum 4G/5G)**, sehingga memicu *backlog* FIFO dan keterlambatan kirim.
  3. Tindak lanjut: penerapan antrean FIFO 60 pesan (`drop-oldest`), mekanisme *software restart* + *relay recovery* `GPIO23` pada firmware (`PM_TRAVEL_Firmware_Recovery_SEMHAS.ino`), serta pemantauan MQTT di portal `/backend`.
- **Bukti repo:** [PM_04_Pemeriksaan_Perangkat_Prototipe.md](PM_04_Pemeriksaan_Perangkat_Prototipe.md) (`b4e72dd`, `e0ae1a6`), [PM_12_Integrasi_Dashboard_dan_Operator.md](PM_12_Integrasi_Dashboard_dan_Operator.md) (`175a14e`, `4e323e5`).

---

## `MEET_05` — Review Kesiapan Jalur Data Dashboard dan Pengumpulan Lokal (Issue `#25`)
- **Tanggal (perkiraan):** `~3 Desember 2026` *(sebelum surat izin Karona `7 Des 2026`)*
- **Kartu terkait:** `PM_09`, `PM_10`, `PM_12`, `PM_13`, `PM_16`
- **Peserta hadir:** Seluruh tim (5 anggota)
- **Ringkasan hasil:**
  1. API `PM_10` dan dashboard `PM_12` siap digunakan untuk mencatat perjalanan dan memantau telemetri langsung.
  2. Pengambilan data lokal difokuskan pada koridor **Hajimena ↔ Tanjung Karang (dua arah)** dengan izin mitra **PT Putra Karomandiri (Karona Shuttle Bus)** bertanggal **7 Desember 2026**.
  3. Kendala jaringan 2G SIM800L dicatat untuk diperhatikan selama pengumpulan data (`9–14 Des 2026`), dengan pencatatan manual waktu berangkat/tiba sebagai label ground truth.
- **Bukti repo:** [PM_10_API_dan_Pengujian.md](PM_10_API_dan_Pengujian.md), [PM_12_Integrasi_Dashboard_dan_Operator.md](PM_12_Integrasi_Dashboard_dan_Operator.md), surat izin Karona (`7 Des 2026`, Lampiran L).

---

## `MEET_06` — Review Dataset, Model, dan Integrasi ETA (Issue `#26`)
- **Tanggal (perkiraan):** `~15 Desember 2026` *(setelah pengambilan data `14 Des 2026`, berdekatan dengan `PR #32` & `f26edfe`)*
- **Kartu terkait:** `PM_13`, `PM_14`, `PM_15`
- **Peserta hadir:** Seluruh tim (5 anggota)
- **Ringkasan hasil:**
  1. Dataset lokal terkumpul **15 perjalanan / 1.186 titik GPS mentah** (`515` training: `257 H→TK` + `258 TK→H`; `394` independen; `90` pembanding; `187` dikeluarkan).
  2. Keputusan model final: tetap **Random Forest Regressor V1** (`n_estimators=150`, `max_depth=4`, `min_samples_leaf=8`, `max_features=0.75`, `random_state=42`) karena kandidat V2 belum stabil antarfold.
  3. Integrasi ETA dua arah (`H ↔ TK`) selesai di backend (`PR #32`, `backend/eta_two_way.py`) dan frontend (`e6cae30`, `f26edfe`). Rute Kotabumi tetap tanpa model ETA baru.
  4. **Kendala yang masih tercatat:** sinyal 2G SIM800L sering putus sehingga muncul *gap* GPS pada beberapa trip sore (118–279 dtk).
- **Bukti repo:** [PM_13_PM14_PM15_Dataset_Model_dan_Integrasi_ETA.md](PM_13_PM14_PM15_Dataset_Model_dan_Integrasi_ETA.md) (`eac3a9b`), [FINAL_MODEL_DECISION.md](../backend/experiments/eta_model_v2/FINAL_MODEL_DECISION.md), [FRONTEND_ETA_HANDOVER.md](../FRONTEND_ETA_HANDOVER.md).

---

## `MEET_07` — Review Integrasi dan Kesiapan Pengujian Penerimaan (Issue `#27`)
- **Tanggal (perkiraan):** `~22 Desember 2026` *(sejajar dengan audit `21–22 Des` & sebelum User Manual `23 Des`)*
- **Kartu terkait:** `PM_15`, `PM_16`, `PM_17`, `PM_18`
- **Peserta hadir:** Seluruh tim (5 anggota)
- **Ringkasan hasil:**
  1. Audit bukti menunjukkan jalur `GPS → MQTT → DB → ACK` bekerja terbatas (`54 ACK` COM11), namun uji 30 mnt mengalami 24m43s tanpa kiriman dan **117 baris `DROP_OLDEST`** akibat keterbatasan sinyal 2G SIM800L.
  2. Bukti *recovery* otomatis relay fisik (`GPIO23`) belum terpicu pada log.
  3. `User Manual NEXUS Tracker v1.0` selesai disusun (`23 Des 2026`). Server AWS `nexus-server` dimatikan sementara saat tidak ada uji live untuk menghemat kredit.
  4. Tindak lanjut: menyusun checklist uji integrasi dan form UAT/SUS asli untuk pengguna Karona (`PM_17`, `PM_18`).
- **Bukti repo:** [PM_17_PM18_Rencana_Uji_dan_Form_UAT_SUS.md](PM_17_PM18_Rencana_Uji_dan_Form_UAT_SUS.md) (`b9706f2`, `6266a24`).

---

## `MEET_08` — Evaluasi Hasil Pengujian dan Perbaikan Prototipe (Issue `#28`)
- **Tanggal rencana:** `~29 Desember 2026` *(Direncanakan / Belum dilaksanakan)*
- **Kartu terkait:** `PM_17`, `PM_18`, `PM_19`
- **Agenda tertunda:**
  - [ ] Pelaksanaan & rekap **UAT (`T-01`–`T-06`) + kuesioner SUS** kepada pengguna **Karona** yang sesungguhnya *(belum ditanyakan; **tidak boleh diisi data dummy**)*.
  - [ ] Evaluasi akhir kendala sinyal 2G SIM800L dan *recovery* fisik relay.

---

## `MEET_09` — Review Laporan Keuangan dan Demonstrasi Akhir (Issue `#29`)
- **Tanggal rencana:** `~5 Januari 2027` *(Direncanakan / Belum dilaksanakan)*
- **Kartu terkait:** `PM_19` dan seluruh kartu tersisa
- **Agenda tertunda:**
  - [ ] Finalisasi nota/RAB/transportasi (Lampiran K) & rekonsiliasi angka proposal vs realisasi.
  - [ ] Finalisasi Dokumen 1–9, Lampiran A–L (Poster A3, Video Dokumentasi, Video Demo, PPTX).
  - [ ] Latihan demo akhir (nyalakan kembali `nexus-server` AWS sebelum demo).
