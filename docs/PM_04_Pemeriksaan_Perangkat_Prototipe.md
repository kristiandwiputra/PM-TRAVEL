# PM_04 — Pemeriksaan Perangkat Keras Prototipe (NEXUS Tracker)

**Versi Dokumen:** 2.0 (Diselaraskan dengan Draf Sementara Laporan Akhir, 25 Desember 2026)  
**PIC Pengelola Proyek & Analis Sistem:** Maulana Rizki Ramadhani (`Maulanaaar`)  
**PIC Perangkat Keras / Embedded:** Ariel Ivan Permana (`Arielivanpermana1`)  
**Status Kartu Kanban (Issue #4):** *In review* — inventaris & konfigurasi pin sudah selaras dengan draf terbaru; **menunggu bukti foto perakitan final, konfirmasi wiring fisik, dan bukti *recovery* otomatis relay** sebelum dipindahkan ke *Done*.

> **Catatan Revisi:** Pada versi 1.0 (27 November 2026), dokumen ini masih mengikuti rencana awal (powerbank 20.000 mAh, LM2596, SIM800L EVB tanpa relay). Versi 2.0 ini diselaraskan dengan **realisasi perangkat aktual pada Draf Sementara Laporan Akhir**. Rincian harga/nota/RAB sengaja **ditahan pada tahap terpisah** agar tidak mencampur angka lama dengan realisasi akhir.

---

## 1. Perbandingan Rencana Awal vs Realisasi Aktual

| Aspek | Rencana Proposal (v1.0) | Realisasi Aktual (Draf Laporan Akhir) |
| --- | --- | --- |
| Nama produk | PM-TRAVEL | **NEXUS Tracker** (*Track With The Journey!*) |
| Catu daya | Powerbank 20.000 mAh + kabel USB | **Aki Yuasa YTZ6V 12 V, 5 Ah** (portabel, tidak terhubung ke kelistrikan kendaraan) |
| Regulator | Step-down LM2596 (keluaran awal ~4,08 V) | **Step-down digital keluaran 5 V** (display tegangan aki tercatat 12,1 V menurut pengguna) |
| Modul seluler | SIM800L (EVB) | **SIM800L V2** + antena GSM paket |
| Pengaman & kontrol daya | Belum tercantum | **Sekring 5 A**, **saklar ON/OFF**, dan **selongsong penutup sambungan solder** |
| Pemulihan modem (*recovery*) | Belum tercantum | **Modul Relay (IN1 → GPIO23)** untuk memutus/menyalakan daya modem dari firmware |
| Casing | Project box ABS standar | **Box X6 + tutup akrilik** |
| Pengikat kabel | Belum tercantum | **Cable ties** (barang milik pribadi, tanpa biaya pembelian proyek) |

---

## 2. Inventaris Komponen Aktual

| No | Kelompok | Komponen | Keterangan Teknis Aktual |
| :---: | --- | --- | --- |
| 1 | Inti | **ESP32** | Mikrokontroler utama, pengolahan GPS/antrean FIFO/MQTT |
| 2 | Lokasi | **GPS GY-NEO6M** + antena | Pembacaan koordinat, waktu, kecepatan, validitas fix |
| 3 | Komunikasi | **SIM800L V2** + antena GSM | Komunikasi GSM/GPRS (antena termasuk paket SIM800L) |
| 4 | Pemulihan modem | **Relay 1-channel (IN1)** | Dipicu oleh `GPIO23` untuk reset daya modem otomatis |
| 5 | Catu daya | **Aki Yuasa YTZ6V 12 V, 5 Ah** | Sumber daya portabel, tidak terhubung ke kelistrikan kendaraan |
| 6 | Regulator | **Step-down digital 5 V** | Menurunkan tegangan aki 12 V ke keluaran 5 V |
| 7 | Pengaman & saklar | **Sekring 5 A** & **saklar ON/OFF** | Proteksi arus lebih dan pemutus daya manual |
| 8 | Perakitan | **Breadboard**, **kabel jumper**, **selongsong solder**, **cable ties** | Perakitan & isolasi sambungan solder (*cable ties* milik pribadi) |
| 9 | Casing | **Box X6** + **tutup akrilik** | Rumah perangkat prototipe portabel |
| 10 | Konektivitas | **Kartu SIM Telkomsel** | Jalur data seluler GPRS |

*Catatan: Rekonsiliasi harga, nota pembelian, estimasi aki, dan nilai relay copotan (Rp20.000) dikelola pada tahap finalisasi anggaran / Lampiran K terpisah.*

---

## 3. Konfigurasi Pin (Berdasarkan Firmware)

Mengacu pada Tabel 7.3 Draf Laporan Akhir serta direktori diagnostik di repo ([firmware/Relay_GPIO23_Diagnostic](file:///c:/Users/A%20C%20E%20R/Documents/KULIAH/PROYEK%20MANDIRI/PM-TRAVEL/firmware/Relay_GPIO23_Diagnostic) dan [firmware/SIM800L_Diagnostic](file:///c:/Users/A%20C%20E%20R/Documents/KULIAH/PROYEK%20MANDIRI/PM-TRAVEL/firmware/SIM800L_Diagnostic)):

| Modul | Pin ESP32 | Fungsi |
| --- | --- | --- |
| GPS TX | **GPIO16** | Input serial (RX2) dari GPS GY-NEO6M |
| GPS RX | **GPIO17** | Output serial (TX2) ke GPS GY-NEO6M |
| SIM800L TX | **GPIO18** | Input serial (RX1) dari SIM800L V2 |
| SIM800L RX | **GPIO19** | Output serial (TX1) ke SIM800L V2 |
| Relay IN1 | **GPIO23** | Kontrol pemutusan/penyambungan daya modem (*recovery*) |

> [!WARNING]
> **Perlu Konfirmasi Fisik:** Tabel pin di atas bersumber dari firmware. *Wiring fisik* final dan skematik lengkap (termasuk posisi sekring 5 A, saklar ON/OFF, step-down digital 5 V, dan relay) masih perlu dikonfirmasi dengan foto aktual sebelum ditandai selesai sepenuhnya.

---

## 4. Mekanisme *Recovery* Modem (Bagian 7.4.4 Draf Laporan)

Alur logika *recovery* pada firmware:
1. Deteksi kegagalan respons AT sebanyak **3 kali**.
2. Pemutusan daya modem melalui relay **GPIO23** selama **5 detik**.
3. Penyambungan kembali daya dengan waktu tunggu *boot* **8 detik**.
4. Upaya koneksi ulang GSM/GPRS dan MQTT.

**Status verifikasi:** Logika tersedia pada rancangan firmware & kode diagnostik ([firmware/Relay_GPIO23_Diagnostic/Relay_GPIO23_Diagnostic.ino](file:///c:/Users/A%20C%20E%20R/Documents/KULIAH/PROYEK%20MANDIRI/PM-TRAVEL/firmware/Relay_GPIO23_Diagnostic/Relay_GPIO23_Diagnostic.ino)). **Bukti sukses *recovery* otomatis fisik belum tersedia.** Selain itu, file firmware lengkap `PM_TRAVEL_Firmware_Recovery_SEMHAS.ino` yang disebut pada draf belum diunggah ke folder `firmware/`.

---

## 5. Checklist Keselarasan Kanban `PM_04` (Issue #4)

- [x] Mendata komponen inti dan komponen tambahan aktual (ESP32, GPS GY-NEO6M, SIM800L V2 + antena, step-down digital 5 V, aki Yuasa YTZ6V 12 V 5 Ah, sekring 5 A, saklar ON/OFF, selongsong solder, relay IN1 GPIO23, Box X6 + tutup akrilik, cable ties).
- [x] Mencatat perubahan dari powerbank/LM2596 (rencana awal) ke aki Yuasa/step-down digital 5 V (realisasi aktual).
- [x] Mencatat pemetaan pin firmware (`GPIO16`, `GPIO17`, `GPIO18`, `GPIO19`, `GPIO23`).
- [x] Menyimpan sketsa diagnostik relay & SIM800L di repositori (`firmware/Relay_GPIO23_Diagnostic/`, `firmware/SIM800L_Diagnostic/`).
- [ ] **Konfirmasi *wiring* fisik** dan unggah skematik wiring final.
- [ ] **Dokumentasi foto perakitan lengkap**: breadboard, pemasangan GPS/ESP32/SIM800L V2, relay, Box X6, tutup akrilik, antena, dan foto akhir.
- [ ] **Bukti uji kelistrikan & *recovery* otomatis fisik** pada konfigurasi aki Yuasa + relay *(jangan menyimpulkan durasi tahan aki hanya dari kapasitas 5 Ah tanpa pengukuran)*.
- [ ] **Unggah file firmware final** (`PM_TRAVEL_Firmware_Recovery_SEMHAS.ino`) ke repositori `firmware/`.
- [ ] **Rekonsiliasi harga/nota/RAB** *(ditunda ke tahap khusus anggaran / Lampiran K)*.

**Rekomendasi Status Kanban `PM_04` (Issue #4):** **`In review`** (belum dipindah ke *Done* sampai bukti foto, wiring fisik, dan uji *recovery* otomatis tersedia).
