# Dokumentasi Proyek — NEXUS Tracker (`PM-TRAVEL`)

Indeks resmi seluruh dokumen kebutuhan, arsitektur, perangkat keras, deployment AWS, dataset/ETA, pengujian, dan notulen rapat.  
*(Diselaraskan terakhir: 25 Desember 2026 — **tidak memuat kredensial, password, atau skor UAT fiktif**.)*

---

## Daftar Dokumen Utama

| Kode / Kartu | Berkas | Ringkasan Isi |
| :---: | --- | --- |
| **PM_02** | [PM_02_Kebutuhan_dan_Batasan.md](PM_02_Kebutuhan_dan_Batasan.md) | Kebutuhan fungsional (`FR-01`–`FR-19`), non-fungsional (`NFR-01`–`NFR-15`), & batasan awal proposal |
| **PM_03** | [PM_03_Arsitektur_Sistem.md](PM_03_Arsitektur_Sistem.md) · [PM_03_Kontrak_Telemetri.md](PM_03_Kontrak_Telemetri.md) | Arsitektur terbaru **NEXUS Tracker** (AWS EC2, aki Yuasa, SIM800L V2, relay `GPIO23`, RF V1, Capacitor) & kontrak payload MQTT |
| **PM_04** | [PM_04_Pemeriksaan_Perangkat_Prototipe.md](PM_04_Pemeriksaan_Perangkat_Prototipe.md) | Inventaris aktual (aki Yuasa 12 V 5 Ah, step-down digital 5 V, sekring 5 A, Box X6/akrilik, relay `GPIO23`), pinout, & firmware aman `SEMHAS` |
| **PM_06** | [PM_06_Pengujian_MQTT.md](PM_06_Pengujian_MQTT.md) · [PM_06_Catatan_Keterbatasan_MQTT.md](PM_06_Catatan_Keterbatasan_MQTT.md) | Dokumentasi pengujian awal MQTT lokal & HiveMQ *(catatan: audit `M02` menandai perbedaan status checklist lokal)* |
| **PM_10** | [PM_10_API_dan_Pengujian.md](PM_10_API_dan_Pengujian.md) · [PM10_openapi.json](PM10_openapi.json) · [PM10_contoh_respons.json](PM10_contoh_respons.json) | Dokumentasi REST API FastAPI & contoh respons |
| **PM_11** | [PM_11_Alur_dan_Rancangan_Dashboard.md](PM_11_Alur_dan_Rancangan_Dashboard.md) | Alur pengguna & rancangan UI (+ Revisi 25 Des: **3 peran**, **kode tiket 6 digit**, **ETA dua arah**) |
| **PM_12** | [PM_12_Integrasi_Dashboard_dan_Operator.md](PM_12_Integrasi_Dashboard_dan_Operator.md) · [FRONTEND_ETA_INTEGRATION.md](FRONTEND_ETA_INTEGRATION.md) | Implementasi frontend operator/penumpang, Capacitor mobile, & integrasi ETA dua arah |
| **PM_13–PM_15** | [PM_13_PM14_PM15_Dataset_Model_dan_Integrasi_ETA.md](PM_13_PM14_PM15_Dataset_Model_dan_Integrasi_ETA.md) | Dataset 15 perjalanan (1.186 titik), evaluasi **Baseline vs RF V1 vs Gradient Boosting**, & integrasi ETA `H ↔ TK` |
| **PM_16** | [PM_16_Deployment_AWS.md](PM_16_Deployment_AWS.md) | Konfigurasi aktual **AWS EC2** (`c7i-flex.large`, **EBS** 20 GB terenkripsi, `3.24.114.164`, SG port `22/443/8883`, **DuckDNS**, verifikasi Visa Bank Jago) |
| **PM_17–PM_18** | [PM_17_PM18_Rencana_Uji_dan_Form_UAT_SUS.md](PM_17_PM18_Rencana_Uji_dan_Form_UAT_SUS.md) | Checklist uji integrasi, ringkasan log historis (`I05`, `I07`, `M06–M10`, `D03–D04`), & formulir UAT/SUS kosong |
| **PM_19** | [PM_19_Checklist_Kanban_dan_Laporan_Akhir.md](PM_19_Checklist_Kanban_dan_Laporan_Akhir.md) | Matriks status seluruh kartu Kanban, teks komentar siap-copas, & checklist Lampiran A–L |
| **PM_19** | [PM_19_Realisasi_FR_NFR_dan_Keterlacakan.md](PM_19_Realisasi_FR_NFR_dan_Keterlacakan.md) | Draf **Tabel 7.7** (`FR-01`–`FR-19`, `NFR-01`–`NFR-15`) & **Tabel 8.4** Matriks Keterlacakan |
| **MEET_03–09** | [MEET_03_sd_09_Notulen_dan_Rekap_Rapat.md](MEET_03_sd_09_Notulen_dan_Rekap_Rapat.md) | Rekap notulen rapat siap-copas (tanggal `~perkiraan` perlu konfirmasi chat WA) |

---

## Ringkasan Cepat Infrastruktur Produksi (Terkonfirmasi dari Screenshot)

- **Layanan cloud:** **AWS EC2** (`nexus-server`, `i-071e91e86bd1a35ac`, `c7i-flex.large`, `ap-southeast-2b`) — *bukan* Amazon Lightsail.
- **Penyimpanan:** **Amazon EBS** (`vol-0304d3dedbb9cbdb2`), **20 GB**, terenkripsi.
- **Jaringan & domain:** Elastic IP **`3.24.114.164`** (`nexus-elastic-ip`), domain **DuckDNS** **`https://nexus-tracker.duckdns.org`** *(IP lama `13.239.253.8` sudah digantikan)*.
- **Layanan aplikasi:** **PostgreSQL + PostGIS**, **Eclipse Mosquitto** (MQTT over TLS port `8883`), **FastAPI** (+ `/backend` admin), **React/Vite/Leaflet** (+ Capacitor Android/iOS).
- **Skema biaya:** Gratis melalui *free tier*/kredit AWS (verifikasi kartu **Visa Bank Jago**).
