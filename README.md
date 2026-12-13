# PM-TRAVEL

**Sistem Pemantauan Lokasi dan Estimasi Waktu Tiba Kendaraan Travel Berbasis IoT**

PM-TRAVEL merupakan proyek pengembangan prototipe sistem pemantauan kendaraan travel untuk mendukung kebutuhan agen atau operator travel di Bandar Lampung. Sistem dirancang untuk mengirimkan data lokasi kendaraan secara berkala dan menampilkan estimasi waktu tiba atau Estimated Time of Arrival (ETA) melalui dashboard web.

[Arsitektur](docs/PM_03_Arsitektur_Sistem.md) · [Rancangan dasbor](docs/PM_11_Alur_dan_Rancangan_Dashboard.md) · [OpenAPI](docs/PM10_openapi.json) · [Contoh respons](docs/PM10_contoh_respons.json)

## Dari GPS ke dasbor

Perangkat mengirim koordinat dan kecepatan melalui jaringan GSM. Penerima MQTT di server memproses pesan untuk memperbarui posisi kendaraan. Operator dapat memantau armada yang menjadi tanggung jawabnya. Penumpang dapat melihat ringkasan perjalanan aktif melalui kode perjalanan.

```mermaid
flowchart TD
  GPS[Perangkat GPS] -->|GSM| MQ[Broker MQTT]
  MQ --> SUB[Penerima telemetri]
  SUB --> DB[(PostgreSQL dan PostGIS)]
  DB --> API[FastAPI]
  ETA[Estimasi waktu tiba] --> API
  API --> OPS[Dasbor operator]
  API --> PUB[Halaman penumpang]
```

**Batasan pengukuran.** Jarak antartitik GPS merupakan perkiraan garis lurus. Jika data belum cukup untuk menghitung ETA, waktu tiba bisa berstatus `unavailable`. Lihat [kontrak telemetri](docs/PM_03_Kontrak_Telemetri.md) dan [batasan MQTT](docs/PM_06_Catatan_Keterbatasan_MQTT.md).

## Peta repositori

| Bagian | Isi |
| --- | --- |
| [firmware](firmware/) | Pembacaan GPS dan pengiriman telemetri |
| [backend](backend/) | API FastAPI, database, penerima MQTT, dan layanan ETA |
| [frontend](frontend/) | Dasbor React dan Vite, peta Leaflet, serta proyek Android dan iOS |
| [ml](ml/) | Pengembangan model ETA |
| [docs](docs/) | Kebutuhan, rancangan, kontrak API, dan pengujian |
| [backend/tests](backend/tests/) · [frontend/tests](frontend/tests/) | Pengujian masing-masing layanan |

## Menjalankan proyek di Windows

Gunakan PowerShell, Python, Node.js dengan npm, Git, dan PostgreSQL dengan PostGIS. Siapkan database lokal dan konfigurasi broker untuk pengujian telemetri. Gunakan [.env.example](.env.example) sebagai acuan konfigurasi lokal. Simpan kredensial di luar Git.

### 1. Siapkan backend

```powershell
git clone https://github.com/kristiandwiputra/PM-TRAVEL.git
cd PM-TRAVEL
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements_pm10.txt
```

Sebelum menjalankan layanan, periksa [migrasi database](backend/migrations/) dan [panduan backend](backend/README.md). Pastikan skema dan konfigurasi lokal sudah sesuai.

```powershell
.\.venv\Scripts\python.exe run_live.py
```

Periksa alamat API di terminal. Pastikan proses penerima MQTT aktif ketika menguji data langsung. Hindari menjalankan dua penerima dengan ID klien yang sama.

### 2. Jalankan antarmuka

Buka terminal kedua dari direktori utama repositori. Sesuaikan `PM12_BACKEND_ORIGIN` di `frontend/.env.local` dengan alamat API. Panduan PM12 menggunakan `http://127.0.0.1:8001` sebagai nilai awal.

```powershell
cd frontend
npm ci
npm run dev
```

Buka alamat yang ditampilkan Vite, biasanya `http://localhost:5173/`. Gunakan akun pengujian yang sesuai dengan peran yang ingin diperiksa. [Panduan integrasi frontend](frontend/PM12_PETUNJUK.md)

## Referensi API

| Metode dan jalur | Akses | Kegunaan |
| --- | --- | --- |
| `GET /api/auth/me` | Pengguna terautentikasi | Memeriksa profil sesi |
| `GET /api/vehicles/` | Admin atau operator sesuai hak akses | Melihat daftar kendaraan |
| `GET /api/vehicles/{id}/location/latest` | Admin atau operator pemilik | Memeriksa posisi valid terakhir |
| `GET /api/trips/{id}/positions` | Admin atau operator penanggung jawab | Meninjau riwayat posisi perjalanan |
| `GET /api/public/trips/{code}` | Kode perjalanan aktif | Melihat ringkasan penumpang |

[Dokumentasi API dan skenario pengujian](docs/PM_10_API_dan_Pengujian.md)

## Pemeriksaan hasil

1. Pastikan layanan API merespons dan pengguna melihat kendaraan sesuai perannya.
2. Bandingkan waktu pesan MQTT dengan waktu posisi terakhir di dasbor. Jika posisi tidak berubah, periksa [pengujian MQTT](docs/PM_06_Pengujian_MQTT.md).
3. Dari folder `frontend`, jalankan `npm run lint` dan `npm run build`. Ikuti petunjuk [pengujian backend](backend/README.md) untuk uji kontrak API.

## Anggota Tim
- Ariel Ivan Permana
- Kristian Dwi Putra
- Maulana Rizki Ramadhani
- Muhammad Arinal Haq
- Sendi Aryadita
