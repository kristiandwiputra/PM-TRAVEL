# Dokumentasi Integrasi Frontend ETA Dua Arah (NEXUS / PM-TRAVEL)

Integrasi antarmuka **Two-Way Random Forest ETA** ke frontend NEXUS (`frontend/`) mengacu pada kontrak API PR #32 (`FRONTEND_ETA_HANDOVER.md`) dengan mempertahankan seluruh desain, palet forest-green/mint, navigasi Floating Glass, titik peta Karona, dan fitur operasional sebelumnya.

---

## Ringkasan Perubahan

### 1. API Client (`frontend/src/api.js`)
- **`ETA_POLL_INTERVAL_MS = 10000`**: Konstanta interval polling 10 detik untuk trip dua arah aktif.
- **`request(...)` + External `AbortSignal` & Offline Guard**:
  - Mendukung pembatalan permintaan via `AbortSignal` eksternal di samping timeout bawaan 10 detik.
  - Memeriksa kondisi jaringan (`navigator.onLine === false`) dan membedakan timeout vs pembatalan komponen.
- **`createTrip(token, vehicleId, { etaRouteDirection })`**:
  - Mengirim `eta_route_direction: 'TK_to_H'` atau `'H_to_TK'` ke `POST /api/trips/` saat dipilih operator, dan tetap menghilangkan field tersebut (`null`) untuk koridor penuh Kotabumi.
- **`getTripEta(token, tripId, { signal })`**:
  - Memanggil `GET /api/trips/{trip_id}/eta` menggunakan autentikasi JWT `Bearer`.
  - Memvalidasi payload non-null agar respons kosong/corrupt melempar `ApiError` dan memicu tampilan error + tombol coba lagi.
- **`normalizeTrip` & `listTrips`**: Menyertakan properti rute/siklus trip secara lengkap tanpa mengganggu respons endpoint lama.

### 2. Logika UI, Polling & Siklus Trip (`frontend/src/App.jsx`)
- **Hook `useTwoWayEta`**:
  - Melakukan polling otomatis setiap **10 detik** selama trip dua arah berstatus `active`.
  - Menghentikan interval dan membatalkan permintaan berjalan (`AbortController.abort()`) otomatis saat komponen ditutup, modal ditutup, atau trip mencapai `arrived` / `unsupported_route` / selesai / dibatalkan.
  - Membersihkan prediksi lama secara langsung setiap kali status berubah menjadi non-prediktif (`offline`, `invalid_gps`, `unavailable`, `error`, `arrived`, `no_active_trip`) atau saat terjadi galat HTTP/jaringan — **tidak pernah menampilkan ETA lama saat GPS offline**.
  - Menangani HTTP `401` melalui `handleAuthExpired()` (menghapus sesi tersimpan dan mengarahkan ke halaman login) serta menyediakan tombol **Coba Lagi** untuk galat jaringan/server.
- **Komponen `TwoWayEtaPanel` & Ringkasan KPI Dashboard**:
  - Menjaga kartu ringkasan **`Estimasi tiba`** tetap numerik saja (tanpa simbol `±`) untuk rute dua arah aktif maupun koridor lama.
  - Menampilkan sisa waktu dalam menit, perkiraan waktu kedatangan dalam **WIB (`Asia/Jakarta`)**, usia & waktu pembaruan GPS, serta informasi model **Random Forest** hanya saat `eta_status` bernilai `available` atau `delayed`.
  - Menangani seluruh **9 status API**: `available`, `delayed` (dengan peringatan keterlambatan GPS >30 detik), `offline`, `invalid_gps`, `no_active_trip`, `unsupported_route`, `unavailable`, `arrived`, dan `error`.
- **Manajemen Perjalanan (`CreateTripModal`, `TripDetailModal`, `TripManagementPage`)**:
  - Menambahkan pemilih arah rute pada modal pembuatan trip (`Tanjung Karang ➔ Hajimena`, `Hajimena ➔ Tanjung Karang`, dan koridor penuh `Tanjung Karang ➔ Hajimena ➔ Kotabumi`).
  - Untuk rute dua arah (`TK_to_H` / `H_to_TK`): alur berjalan langsung `planned -> active (start) -> completed (complete)` tanpa tombol `Catat Tiba di Hajimena` (menghindari HTTP 409 dari backend).
  - Untuk rute koridor Kotabumi: tetap mempertahankan 3 tahap koridor dan **tidak pernah menampilkan panel model ETA dua arah Random Forest**.
- **Halaman Penumpang (`PassengerTrackPage`)**:
  - Tetap memakai endpoint publik `GET /api/public/trips/{code}` tanpa token operator dan tanpa memanggil `/api/trips/{trip_id}/eta`.

### 3. Styling (`frontend/src/App.css`)
- Menambahkan kelas `.eta-panel-card*`, `.eta-panel-notice*`, dan `.eta-retry-btn` yang menggunakan token warna NEXUS yang sudah ada serta responsif penuh untuk layar desktop dan seluler.

---

## Hasil Pengujian & Verifikasi

| Pemeriksaan | Perintah / Lingkup | Hasil |
| :--- | :--- | :--- |
| Linter ESLint | `npm --prefix frontend run lint` | Lolos (`0` error, `0` warning) |
| Unit Test API Client | `node --test frontend/tests/live-api.test.mjs` | Lolos `11/11` kasus uji (dashboard error handling, 9 `eta_status`, `createTrip` arah rute, null payload, `401`/`403`/`404`/`500`, `AbortSignal`, isolasi token publik) |
| Production Build | `npm --prefix frontend run build` | Lolos (`vite build` selesai membangun `dist/`) |
| Verifikasi Browser Lokal | Vite dev server + mock HTTP API lokal pada `1280×800` dan `390×844` | Terverifikasi: KPI `Estimasi tiba` & panel ETA tampil saat `available` (`8 menit`, `17.25 WIB`, `Random Forest (v1)`), berubah bersih ke `GPS Offline` tanpa ETA lama setelah polling 10 detik, dropdown arah rute lengkap, tombol `Catat Tiba di Hajimena` tersembunyi pada trip dua arah, rute Kotabumi tetap terpisah, dan layout seluler rapi |
