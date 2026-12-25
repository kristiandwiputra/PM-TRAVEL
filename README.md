# NEXUS Tracker (PM-TRAVEL)

**Track With The Journey!** — *IoT-Based Vehicle Tracking System*  
Sistem Pelacakan Kendaraan Travel dan Estimasi Waktu Kedatangan Berbasis Data Lokasi dan *Machine Learning*

**NEXUS Tracker** (kode repositori **PM-TRAVEL**) merupakan prototipe proyek mandiri Program Studi Teknologi Rekayasa Internet, Politeknik Negeri Lampung. Sistem ini mengirimkan posisi kendaraan secara berkala melalui jaringan seluler GSM/GPRS dan MQTT, lalu menyajikan lokasi, status kesegaran GPS, dan estimasi waktu tiba (ETA) melalui aplikasi web dan mobile.

- **Aplikasi produksi:** `https://nexus-tracker.duckdns.org`
- **Portal teknis (Admin):** `https://nexus-tracker.duckdns.org/backend`

[Arsitektur](docs/PM_03_Arsitektur_Sistem.md) · [Perangkat aktual](docs/PM_04_Pemeriksaan_Perangkat_Prototipe.md) · [Rancangan dasbor](docs/PM_11_Alur_dan_Rancangan_Dashboard.md) · [Integrasi dasbor](docs/PM_12_Integrasi_Dashboard_dan_Operator.md) · [Dataset & ETA](docs/PM_13_PM14_PM15_Dataset_Model_dan_Integrasi_ETA.md) · [Uji & UAT/SUS](docs/PM_17_PM18_Rencana_Uji_dan_Form_UAT_SUS.md) · [Checklist Kanban & laporan](docs/PM_19_Checklist_Kanban_dan_Laporan_Akhir.md)

## Dari GPS ke dasbor

Perangkat portabel (**ESP32 + GPS GY-NEO6M + SIM800L V2 + relay recovery GPIO23**, catu daya **aki Yuasa YTZ6V 12 V 5 Ah**) mengirim koordinat dan kecepatan setiap 10 detik melalui GSM/GPRS ke broker MQTT. Server produksi di **AWS** (akun student Polinela) memproses pesan, menyimpannya ke PostgreSQL/PostGIS, dan melayani tiga peran pengguna: **Admin HQ**, **Operator Agen**, dan **Penumpang** (menggunakan **kode tiket 6 digit** tanpa login).

```mermaid
flowchart TD
  GPS["GPS GY-NEO6M"] --> ESP["ESP32 + Relay GPIO23"]
  ESP -->|"SIM800L V2 / GPRS"| MQ["Broker MQTT (AWS)"]
  MQ --> SUB["Penerima telemetri"]
  SUB --> DB[("PostgreSQL / PostGIS")]
  DB --> API["FastAPI + Portal /backend"]
  ETA["ETA Random Forest V1 (H <-> TK)"] --> API
  API --> OPS["Dasbor Operator & Admin HQ"]
  API --> PUB["Halaman Penumpang (Kode 6 Digit)"]
```

**Batasan saat ini.** Model **Random Forest Regressor V1** aktif untuk rute dua arah **Hajimena ↔ Tanjung Karang** (`H_to_TK` dan `TK_to_H`); rute penuh ke Kotabumi tetap dipertahankan tanpa model ETA baru. Pada kondisi jaringan 2G/GPRS terlambat (>60 detik), prediksi ETA dua arah disembunyikan agar tidak menampilkan angka lama. Lihat [kontrak telemetri](docs/PM_03_Kontrak_Telemetri.md), [handover ETA](FRONTEND_ETA_HANDOVER.md), dan [batasan MQTT](docs/PM_06_Catatan_Keterbatasan_MQTT.md).

## Peta repositori

| Bagian | Isi |
| --- | --- |
| [firmware](firmware/) | Firmware ESP32 serta sketsa diagnostik `Relay_GPIO23_Diagnostic` dan `SIM800L_Diagnostic` |
| [backend](backend/) | API FastAPI, portal `/backend` (Live MQTT), migrasi database, subscriber MQTT, dan layanan ETA dua arah |
| [backend/experiments](backend/experiments/) | Dataset lokal (15 perjalanan / 1.186 titik GPS), evaluasi model RF V1 vs GB, audit overfitting, dan keputusan model final |
| [frontend](frontend/) | Dasbor React + Vite + Leaflet serta proyek mobile **Capacitor Android & iOS** (`id.nexustrack.app`) |
| [ml](ml/) | Skrip pelatihan dan skema fitur model ETA |
| [docs](docs/) | Dokumentasi kebutuhan, arsitektur, perangkat, API, dashboard, dataset/ETA, pengujian, dan checklist laporan akhir |
| [backend/tests](backend/tests/) · [frontend/tests](frontend/tests/) | Pengujian unit/kontrak/integrasi masing-masing layanan |
| [.github/workflows](.github/workflows/) | Otomasi build aplikasi mobile Capacitor |

## Menjalankan proyek secara lokal (Windows)

Gunakan PowerShell, Python, Node.js dengan npm, Git, dan PostgreSQL dengan PostGIS. Gunakan [.env.example](.env.example) sebagai acuan konfigurasi lokal dan simpan kredensial di luar Git.

### 1. Siapkan backend

```powershell
git clone https://github.com/kristiandwiputra/PM-TRAVEL.git
cd PM-TRAVEL\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements_pm10.txt
```

Periksa [migrasi database](backend/migrations/) dan [panduan backend](backend/README.md) sebelum menjalankan layanan:

```powershell
.\.venv\Scripts\python.exe run_live.py
```

Pastikan tidak menjalankan dua penerima MQTT dengan ID klien yang sama.

### 2. Jalankan antarmuka

Buka terminal kedua dari direktori utama repositori. Sesuaikan `PM12_BACKEND_ORIGIN` di `frontend/.env.local` dengan alamat API lokal (bawaan `http://127.0.0.1:8001`).

```powershell
cd frontend
npm ci
npm run dev
```

Buka alamat yang ditampilkan Vite (biasanya `http://localhost:5173/`). Lihat [panduan integrasi frontend](frontend/PM12_PETUNJUK.md) dan [integrasi ETA dua arah](docs/FRONTEND_ETA_INTEGRATION.md).

## Referensi API utama

| Metode dan jalur | Akses | Kegunaan |
| --- | --- | --- |
| `POST /api/auth/login` · `GET /api/auth/me` | Publik / Terautentikasi | Login JWT dan memeriksa profil/peran sesi |
| `GET /api/vehicles/` | Admin HQ atau Operator | Melihat daftar kendaraan sesuai hak akses |
| `GET /api/vehicles/{id}/location/latest` | Admin HQ atau Operator pemilik | Memeriksa posisi valid terakhir & usia GPS |
| `POST /api/trips/` · `POST /api/trips/{id}/start` | Admin HQ atau Operator | Membuat & memulai perjalanan (`TK_to_H`, `H_to_TK`, atau koridor penuh) |
| `GET /api/trips/{id}/eta` | Admin HQ atau Operator | Prediksi ETA dua arah Random Forest V1 (polling 10 detik) |
| `GET /api/trips/{id}/positions` | Admin HQ atau Operator | Meninjau riwayat titik posisi perjalanan |
| `GET /api/public/trips/{code}` | Kode tiket 6 digit aktif | Ringkasan perjalanan untuk penumpang tanpa login |

[Dokumentasi API](docs/PM_10_API_dan_Pengujian.md) · [OpenAPI](docs/PM10_openapi.json) · [Contoh respons](docs/PM10_contoh_respons.json)

## Pemeriksaan cepat

1. **Frontend:** dari `frontend/`, jalankan `npm run lint`, `npm run build`, dan `node --test tests/live-api.test.mjs`.
2. **Backend:** dari `backend/`, jalankan pengujian unit/kontrak (`test_pm08_*.py`, `test_pm10_*.py`, `test_eta_*.py`, `test_three_roles.py`) sesuai [panduan backend](backend/README.md).
3. Bandingkan waktu pesan MQTT dengan waktu posisi terakhir di dasbor atau portal `/backend` bila posisi tidak berubah.

## Anggota Tim
- Ariel Ivan Permana (NPM: 24782038) — Embedded/IoT
- Kristian Dwi Putra (NPM: 24782047) — Backend, Cloud & Network
- Maulana Rizki Ramadhani (NPM: 24782050) — Project Manager & System Analyst
- Muhammad Arinal Haq (NPM: 24782052) — Frontend, UI/UX & QA
- Sendi Aryadita (NPM: 24782063) — Data & Machine Learning
