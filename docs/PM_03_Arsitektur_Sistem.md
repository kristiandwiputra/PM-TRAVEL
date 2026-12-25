# Arsitektur Sistem NEXUS Tracker (PM-TRAVEL)

> **Catatan Revisi (25 Desember 2026):** Dokumen ini diselaraskan dengan Draf Sementara Laporan Akhir, User Manual NEXUS Tracker v1.0, dan implementasi repositori aktual (`f26edfe`). Rencana awal pada proposal tetap dicatat sebagai pembanding historis; penyesuaian rincian harga/RAB dilakukan pada tahap terpisah.

## 1. Gambaran Umum

**NEXUS Tracker** (*Track With The Journey!* — kode proyek **PM-TRAVEL**) merupakan prototipe sistem pelacakan kendaraan travel dan estimasi waktu kedatangan (ETA) berbasis data lokasi, *Internet of Things* (IoT), dan *Machine Learning* (*Cyber-Physical System*).

Sistem menggunakan **ESP32**, **GPS GY-NEO6M**, **SIM800L V2**, dan **relay recovery (GPIO23)** dengan catu daya portabel **aki Yuasa YTZ6V 12 V, 5 Ah** untuk mengirimkan lokasi kendaraan melalui MQTT setiap 10 detik.

Pada rencana proposal awal, layanan pusat direncanakan berjalan pada VPS Biznet Gio. Pada realisasi aktual, layanan pusat di-deploy pada **AWS (akun student Politeknik Negeri Lampung)** dengan domain HTTPS **`https://nexus-tracker.duckdns.org`**.

## 2. Arsitektur Perangkat dan Komunikasi

```mermaid
flowchart LR
    A["GPS GY-NEO6M"] -->|"UART (GPIO16/17)"| B["ESP32"]
    B -->|"UART (GPIO18/19)"| C["SIM800L V2 / GPRS"]
    B -.->|"Recovery (GPIO23)"| R["Relay IN1"]
    R -.->|"Putus/Nyalakan Daya"| C
    C -->|"MQTT"| D["Mosquitto MQTT Broker (AWS)"]
```

Penjelasan:

1. GPS GY-NEO6M membaca posisi, waktu, dan kecepatan kendaraan.
2. ESP32 memproses data GPS, membentuk telemetri JSON, dan mengelola antrean FIFO.
3. SIM800L V2 menyediakan koneksi data seluler GSM/GPRS melalui antena GSM paket.
4. Relay IN1 pada GPIO23 disiapkan dalam firmware untuk *recovery* modem otomatis (deteksi gagal respons AT 3×, pemutusan daya 5 detik, tunggu *boot* 8 detik, dan koneksi ulang). *Bukti sukses recovery otomatis fisik masih perlu diverifikasi.*
5. Mosquitto menerima pesan MQTT dari perangkat.

Pengiriman GPS nominal dilakukan setiap **10 detik**.

## 3. Arsitektur Pemrosesan Data

```mermaid
flowchart TB
    A["Mosquitto MQTT Broker"] -->|Telemetri| B["Subscriber FastAPI"]
    B -->|Validasi dan simpan| C["PostgreSQL / PostGIS"]
    B -->|ACK setelah transaksi| A
    C --> D["Layanan ETA (Random Forest V1)"]
    D --> E["REST API FastAPI"]
    E --> F["Nginx HTTPS (nexus-tracker.duckdns.org)"]
    F --> G["Frontend React + Vite + Leaflet / Capacitor"]
```

Penjelasan:

1. Subscriber backend menerima pesan dari broker MQTT.
2. Backend memvalidasi identitas perangkat, `message_id`, dan validitas GPS.
3. Data valid disimpan ke **PostgreSQL/PostGIS** (8 tabel ORM: `users`, `vehicles`, `devices`, `trips`, `targets`, `gps_positions`, `eta_predictions`, `route_targets`).
4. ACK aplikasi dikirim setelah transaksi penyimpanan berhasil.
5. Layanan ETA memuat model **Random Forest Regressor V1** dua arah untuk rute **Hajimena ↔ Tanjung Karang** (`H_to_TK` dan `TK_to_H`). Rute penuh ke Kotabumi tetap dipertahankan tanpa prediksi model baru.
6. FastAPI menyediakan REST API (`/api/...`) serta portal administrasi/pemantauan `/backend` (termasuk *Live Telemetry Stream MQTT*).
7. Nginx melayani HTTPS melalui domain **`nexus-tracker.duckdns.org`** dan meneruskan permintaan API.
8. Dashboard web (React + Vite + Leaflet) dan aplikasi mobile (Capacitor Android/iOS, `id.nexustrack.app`) menampilkan lokasi kendaraan, status GPS, dan ETA untuk 3 peran: **Admin HQ**, **Operator Agen**, dan **Penumpang** (kode tiket 6 digit).

## 4. Infrastruktur Cloud (Perubahan dari Rencana Awal)

| Aspek | Rencana Proposal | Realisasi Aktual |
| --- | --- | --- |
| Penyedia cloud | VPS Biznet Gio (NEO Lite MS 4.2: 2 vCPU, RAM 4 GB, SSD 60 GB) | **AWS** (akun student Polinela) |
| Domain | Domain `.my.id` | **`nexus-tracker.duckdns.org`** (HTTPS) |
| Hosting frontend | Nginx pada VPS (dokumen lain sempat menyebut Cloudflare Pages) | Dilayani melalui HTTPS di server produksi AWS + build mobile Capacitor |
| Spesifikasi instance | 2 vCPU, RAM 4 GB, SSD 60 GB | *Menyusul (perlu dilengkapi bukti konfigurasi instance AWS)* |

Layanan inti:
- Mosquitto MQTT Broker.
- FastAPI Backend (+ portal `/backend` & Live MQTT monitor).
- PostgreSQL/PostGIS.
- Layanan ETA dua arah (Random Forest V1).
- Nginx HTTPS.
- Frontend React + Leaflet (Web & Capacitor Android/iOS).

## 5. Pemisahan Jalur Komunikasi

### 5.1 Jalur Telemetri

ESP32 → SIM800L V2 → MQTT → Backend → PostgreSQL/PostGIS.

### 5.2 Jalur ACK

Backend → MQTT → SIM800L V2 → ESP32.

### 5.3 Jalur Dashboard

Browser / Aplikasi NEXUS → HTTPS (`nexus-tracker.duckdns.org`) → Nginx → Frontend React.

### 5.4 Jalur API

Browser / Aplikasi NEXUS → HTTPS (`nexus-tracker.duckdns.org/api/...`) → Nginx → FastAPI → Database / Layanan ETA.

### 5.5 Jalur Portal Teknis

Browser Admin → HTTPS (`nexus-tracker.duckdns.org/backend`) → FastAPI Admin Portal / Live Telemetry Stream (MQTT).

## 6. Penanganan Gangguan

Jika jaringan GPRS terputus:
- ESP32 menampung pesan dalam antrean **FIFO maksimal 60 pesan** di RAM dengan kebijakan **`DROP_OLDEST`**.
- Perangkat mencoba melakukan koneksi ulang (termasuk mekanisme *relay recovery* di firmware pada GPIO23).
- Pesan dikirim ulang menggunakan identitas asli (`message_id`, `observed_at`).
- Backend mencegah penyimpanan pesan duplikat.
- *Catatan bukti historis:* pada salah satu pengujian ~30 menit, 180 data masuk antrean dan 117 data dibuang (`DROP_OLDEST`). Keterbatasan ini dicatat terbuka sebagai risiko jaringan 2G/GPRS.

Jika data GPS tidak valid atau terlambat:
- Backend mencatat status data (`available` ≤30 dtk, `delayed` 30–60 dtk, `offline` >60 dtk, `invalid_gps`, `unavailable`, `arrived`, `no_active_trip`, `unsupported_route`, `error`).
- Posisi terakhir yang valid tetap dipertahankan dengan penanda usia data.
- ETA tidak dihitung atau disembunyikan menggunakan koordinat tidak valid atau GPS >60 detik pada jalur dua arah.

## 7. Status Implementasi (Per 25 Desember 2026)

- Pengiriman GPS melalui MQTT (ESP32 + SIM800L V2): **terimplementasi**; 15 perjalanan lokal (1.186 titik GPS mentah) tercatat.
- Kontrak data dan arsitektur: **diperbarui** mengikuti implementasi aktual (`f26edfe`).
- Broker Mosquitto & backend FastAPI + portal `/backend`: **berjalan** pada server produksi AWS (`nexus-tracker.duckdns.org`).
- PostgreSQL/PostGIS (8 tabel ORM + migrasi `f3b8c901`): **berjalan**.
- Layanan ETA dua arah (Random Forest V1, `H_to_TK` & `TK_to_H`): **terintegrasi** di backend dan frontend; *bukti versi model aktif produksi di AWS masih perlu dilengkapi*.
- Frontend web & mobile (Capacitor Android/iOS, 3 peran, kode tiket 6 digit): **terimplementasi** dan terdokumentasi di User Manual NEXUS Tracker v1.0.
- *Relay recovery* otomatis fisik & spesifikasi detail instance AWS: **masih perlu verifikasi bukti aktual**.
