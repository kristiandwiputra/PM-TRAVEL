# PM_19 — Panduan Sinkronisasi Kanban dan Checklist Laporan Akhir (NEXUS Tracker)

**Versi Dokumen:** 1.0 (25 Desember 2026)  
**PIC Pengelola Proyek:** Maulana Rizki Ramadhani (`Maulanaaar`)  
**Acuan:** Draf Sementara Laporan Akhir (template TRI v2.0), User Manual NEXUS Tracker v1.0, repositori aktual (`f26edfe` + penyelarasan `PM_03`, `PM_04`, `PM_11`, `PM_12`, `PM_13–PM_15`).

> **Catatan:** Rincian harga/RAB/nota/BEP sengaja **ditunda ke tahap khusus Lampiran K** sesuai arahan tim.

---

## 1. Matriks Status & Rekomendasi Seluruh Kartu Kanban (GitHub Issues)

| Issue | Kartu | PIC / Assignee | Status GitHub Saat Ini | Rekomendasi Status Baru | Bukti Repo / Catatan Penyelarasan |
| :---: | --- | --- | :---: | :---: | --- |
| `#1` | **PM_01** — Repositori & Kanban | Semua tim | `CLOSED` | Tetap **`CLOSED`** | Semua `12/12` checklist `[x]`; README sudah selaras ke NEXUS (`bcaaffa`) |
| `#2` | **PM_02** — Kebutuhan & batasan | `Maulanaaar` | `CLOSED` | Tetap **`CLOSED`** | Centang butir ke-12 di UI GitHub (`11/12` → `12/12`; sudah diisi di [PM_02_Kebutuhan_dan_Batasan.md](PM_02_Kebutuhan_dan_Batasan.md)) |
| `#3` | **PM_03** — Arsitektur & format data | `Maulanaaar` | `CLOSED` | Tetap **`CLOSED`** | Tautkan commit **`ca52344`** & **`85b96b9`** ([PM_03_Arsitektur_Sistem.md](PM_03_Arsitektur_Sistem.md)) |
| `#4` | **PM_04** — Perangkat prototipe | `Maulanaaar` | `OPEN` | **`In review`** | Tautkan commit **`b4e72dd`** & **`e0ae1a6`** ([PM_04_Pemeriksaan_Perangkat_Prototipe.md](PM_04_Pemeriksaan_Perangkat_Prototipe.md)); tunggu foto perakitan, wiring fisik, & bukti recovery relay |
| `#5` | **PM_05** — Baca data GPS ESP32 | `Maulanaaar`, `Arielivanpermana1` | `OPEN` | **`In review`** | Assignee kini 2 orang (`Maulanaaar` ditambahkan bersama `Arielivanpermana1`); pinout `GPIO16/17` & firmware aman `SEMHAS` sudah ada di `firmware/`, tinggal bukti log serial mentah valid/invalid & versi pustaka |
| `#6` | **MEET_01** — Judul & konsep awal | Semua tim | `CLOSED` | Tetap **`CLOSED`** | — |
| `#7` | **PM_06** — Broker MQTT & koneksi | `kristiandwiputra` | `CLOSED` | Tetap **`CLOSED`** | — |
| `#8` | **PM_07** — ESP32 → GSM/MQTT | `sendiaryadita` | `OPEN` | **`In review`** | Update ke **SIM800L V2 + Relay GPIO23**, tautkan `firmware/SIM800L_Diagnostic/`, bukti 15 trip lokal & keterbatasan lag 2G |
| `#9` | **PM_08** — Backend, DB, GPS | Sendi, Kristian, Arinal, Ariel | `CLOSED` | Tetap **`CLOSED`** | — |
| `#10` | **PM_09** — Buffer, retry, dedup | Kristian, Ariel | `OPEN` | **`In review`** | Catat jujur **FIFO 60 pesan / `DROP_OLDEST`**: uji ~30 mnt = 180 masuk antre, **117 dibuang** |
| `#11` | **PM_10** — API lokasi & perjalanan | Sendi, Kristian, Arinal | `CLOSED` | Tetap **`CLOSED`** | — |
| `#12` | **PM_11** — Alur & rancangan dashboard | Semua tim | `CLOSED` | Tetap **`CLOSED`** | Tautkan commit **`18c6b8a`** ([PM_11_Alur_dan_Rancangan_Dashboard.md](PM_11_Alur_dan_Rancangan_Dashboard.md)) |
| `#13` | **PM_12** — Dashboard & panel operator | Sendi, `Maulanaaar` | `CLOSED` | Tetap **`CLOSED`** | Tautkan commit **`18c6b8a`** ([PM_12_Integrasi_Dashboard_dan_Operator.md](PM_12_Integrasi_Dashboard_dan_Operator.md)) |
| `#14` | **PM_13** — Dataset lokal & label ETA | Semua tim | `OPEN` | **`In review`** | Tautkan commit **`eac3a9b`** ([PM_13_PM14_PM15_Dataset_Model_dan_Integrasi_ETA.md](PM_13_PM14_PM15_Dataset_Model_dan_Integrasi_ETA.md)); tunggu alasan 13 titik & ID Hiace ke-2 |
| `#15` | **PM_14** — Latih & bandingkan model | Sendi, Kristian | `OPEN` | **`In review`** | Tautkan commit **`eac3a9b`**; tinggal salin hasil Gradient Boosting ke Tabel 8.3 Draf Laporan |
| `#16` | **PM_15** — Integrasi ETA backend/UI | `Maulanaaar`, Kristian, Ariel | `OPEN` | **`In review`** | Semua 10 checkbox sudah `[x]`; tinggal bukti model aktif produksi di AWS |
| `#17` | **PM_16** — Server deployment AWS | Kristian, Arinal | `OPEN` | **`In progress`** | Update dari Biznet Gio/Cloudflare Pages ke **AWS (akun student Polinela)** + `https://nexus-tracker.duckdns.org`; tunggu spek EC2, retensi 90 hari, & bukti backup/restore |
| `#18` | **PM_17** — Uji integrasi & gangguan | Semua tim | `OPEN` | **`In progress`** | Tambahkan uji 3 peran, kode 6 digit, rute dua arah `H↔TK`, dan pisahkan unit test/replay dari uji fisik |
| `#19` | **PM_18** — Uji lapangan, daya & UAT | Semua tim | `OPEN` | **`To do` / `In progress`** | Ganti powerbank → aki Yuasa; isi hasil UAT & kuesioner **SUS asli** (target rata-rata `≥68`) |
| `#20` | **PM_19** — Dokumentasi & demo | Semua tim | `OPEN` | **`In progress`** | Lampiran A–L, User Manual v1.0, Filosofi & Logo NEXUS, Draf Laporan Akhir |
| `#21` | **MEET_02** *(duplikat kosong)* | *(kosong)* | `OPEN` | **`CLOSED` (Duplicate)** | Duplikat dari **`#22`** — tutup sebagai duplikat |
| `#22` | **MEET_02** *(terisi 13 Okt 2026)* | Semua tim | `CLOSED` | Tetap **`CLOSED`** | `13/13` checklist `[x]`; sudah berisi keputusan & peserta 13 Oktober 2026 |
| `#23–#29` | **MEET_03** s.d. **MEET_09** | Semua tim | `OPEN` | Sesuai rapat aktual | Draf notulen siap-copas tersedia di [MEET_03_sd_09_Notulen_dan_Rekap_Rapat.md](MEET_03_sd_09_Notulen_dan_Rekap_Rapat.md) (`d0d0083`); konfirmasi tanggal aktual |
| `#31` | **PM_08 / NFR-12** — Live MQTT Admin | `sendiaryadita` | `CLOSED` | Tetap **`CLOSED`** | Portal `/backend` sudah aktif |

---

## 2. Catatan Penting Tentang `PM_05` (Issue #5)

- **Assignee di GitHub (per pemeriksaan live 25 Des 2026):** **`Maulanaaar`** dan **`Arielivanpermana1`**.
- **Status di repo:** Pembacaan GPS NEO-6M (`GPIO16/17`, 9600 baud) sudah ada pada `firmware/PM_TRAVEL_ESP32_PM08_FINAL.ino` dan `firmware/PM_TRAVEL_Firmware_Recovery_SEMHAS.ino` (`e0ae1a6`), menghasilkan **1.186 titik GPS mentah di 15 perjalanan** (serta log `I05`: 1.800 monitor `GPS VALID`).
- **Yang belum ada sebelum `Done`:** Tautan **log serial mentah contoh valid/invalid/belum fix** dan daftar **versi pustaka** Arduino (`TinyGPSPlus`, `TinyGsm`, `ArduinoMqttClient`, dll.).
- **Tindak lanjut:** Koordinasikan dengan Ariel untuk menautkan log serial mentah tersebut, lalu centang butir yang sesuai di Issue `#5`.

---

## 3. Teks Komentar Siap-Copas untuk GitHub Issues

### Komentar untuk `#4` (`PM_04`)
```text
Penyelarasan dokumen PM_04 ke Draf Laporan Akhir terbaru sudah di-push pada commit b4e72dd:
docs/PM_04_Pemeriksaan_Perangkat_Prototipe.md (v2.0).

Perubahan perangkat aktual yang dicatat:
- Catu daya: Aki Yuasa YTZ6V 12 V 5 Ah (portabel, tidak terhubung ke kelistrikan kendaraan)
- Regulator: step-down digital keluaran 5 V
- Modem: SIM800L V2 + antena GSM paket
- Pengaman/kontrol: sekring 5 A, saklar ON/OFF, selongsong sambungan solder
- Recovery: Relay IN1 (GPIO23)
- Casing: Box X6 + tutup akrilik (+ cable ties milik pribadi)

Yang masih ditunggu sebelum pindah ke Done:
1. Foto perakitan final & konfirmasi wiring fisik
2. Bukti sukses recovery otomatis fisik
3. Upload file PM_TRAVEL_Firmware_Recovery_SEMHAS.ino ke folder firmware/
4. Rekonsiliasi harga/nota (tahap Lampiran K)
```

### Komentar untuk `#14`, `#15`, `#16` (`PM_13`, `PM_14`, `PM_15`)
```text
Ringkasan penyelarasan dataset lokal (15 perjalanan / 1.186 titik GPS), evaluasi model (Baseline vs Random Forest V1 vs Gradient Boosting), dan integrasi ETA dua arah (H <-> TK) sudah di-push pada commit eac3a9b:
docs/PM_13_PM14_PM15_Dataset_Model_dan_Integrasi_ETA.md.

Sisa bukti sebelum Done:
- PM_13: alasan 13 sampel training dikeluarkan & konfirmasi ID unit Hiace Karona kedua
- PM_14: salin hasil Gradient Boosting ke Tabel 8.3 Draf Laporan Akhir
- PM_15: bukti tangkapan layar/log versi model aktif produksi di AWS
```

### Komentar untuk `#21` (Duplikat `MEET_02`)
```text
Ditutup sebagai duplikat dari issue #22 (MEET_02 yang sudah memiliki assignee lengkap dan keputusan meeting 13 Oktober 2026).
```

---

## 4. Checklist Penyelesaian Draf Laporan Akhir (Template TRI v2.0)

- [ ] **Bagian awal:** Pernyataan Keaslian, Lembar Pengesahan, Kata Pengantar, Abstrak (150–250 kata), Supervisor Mahasiswa, Daftar Isi/Tabel/Gambar/Lampiran otomatis.
- [ ] **Dokumen 1–6:** Salin utuh dari naskah proposal yang disetujui (perubahan dicatat di 7.2, bukan ditulis ulang).
- [ ] **Bab 7 (SID):** Foto perakitan Box X6/akrilik, skematik wiring final + relay, upload `PM_TRAVEL_Firmware_Recovery_SEMHAS.ino`, ERD lengkap 8 tabel, screenshot desktop/mobile, **spesifikasi instance AWS & commit final**, alasan 13 titik training dibuang, foto 2 pengujian Hiace Karona + ID Hiace ke-2, isi Tabel 7.7 (`FR-01`–`FR-18`, `NFR-01`–`NFR-12`).
- [ ] **Bab 8 (STR):** Hasil uji formal fungsional/integrasi/kinerja/keamanan, bukti recovery fisik modem, **hasil UAT & kuesioner SUS responden asli**, tambahkan baris **Gradient Boosting** di Tabel 8.3, lengkapi matriks keterlacakan Tabel 8.4.
- [ ] **Bab 9 (PCD):** Sinkronkan Tabel 9.1 (Realisasi Backlog & Kanban), lengkapi nota & biaya transportasi (9.3 / Lampiran K), isi kontribusi aktual anggota (9.6), kesimpulan & saran (9.7–9.8), serta Daftar Pustaka APA 7.
- [ ] **Lampiran A–L:** Salin/tautkan User Manual NEXUS Tracker v1.0 (**A**), Poster A3 (**B**), Video Dokumentasi 5–7 mnt (**C**), Video Demo 2–3 mnt (**D**), PPTX 10–15 slide (**E**), Skematik/BOM (**F**), Source code + README (**G**), Dataset & artefak RF V1 (**H**), Data hasil uji & SUS (**I**), Kanban/Standup/Retro/Logbook (**J**), Realisasi anggaran (**K**), Surat izin Karona 7 Des 2026 (**L**).
