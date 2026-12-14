# Handover API ETA dua arah (prototipe)

Base URL API produksi: `https://nexus-tracker.duckdns.org` (path API diawali `/api/`). Path `/backend` adalah portal, **bukan** prefix API. Secara lokal: jalankan backend sebagaimana `backend/README.md`, lalu gunakan `http://127.0.0.1:8001`.

Untuk menjalankan lokal dari root proyek (PowerShell), pastikan PostgreSQL lokal dan konfigurasi backend aktif, lalu:

```powershell
& '.\.venv\Scripts\python.exe' -c "from alembic.config import Config; from alembic import command; c=Config(); c.set_main_option('script_location','backend/migrations'); command.upgrade(c,'head')"
cd backend
& '..\.venv\Scripts\python.exe' -m uvicorn main:app --host 127.0.0.1 --port 8001
```

## Alur operator

Semua endpoint di bawah memerlukan `Authorization: Bearer <JWT>` dari `POST /api/auth/login`. Admin dan operator boleh mengakses trip sesuai kepemilikan; operator tidak bisa membaca trip milik operator lain.

1. `POST /api/trips/` dengan JSON `{"vehicle_id":"<UUID>","eta_route_direction":"H_to_TK"}` atau `"TK_to_H"`. Nilai null/tidak dikirim mempertahankan perjalanan lama Hajimena-Kotabumi (tanpa model baru).
2. `POST /api/trips/{trip_id}/start` **saat kendaraan benar-benar berangkat**. Waktu server yang dicatat pada `started_at` dipakai untuk `elapsed_seconds`. Jangan menekan start jauh sebelum bergerak. Simpan kode publik jika dibutuhkan alur penumpang.
3. Baca `GET /api/trips/{trip_id}/eta` setiap 10 detik. Tidak perlu menghitung fitur di frontend. GPS harus terkait `trip_id` yang aktif melalui subscriber MQTT.
4. `POST /api/trips/{trip_id}/complete` **saat benar-benar tiba**, bukan ketika ETA mencapai nol. Ini mencatat kedatangan operasional dan menghentikan ETA. Perjalanan lama tetap memerlukan `arrive-hajimena` sebelum `complete`.

## Respons `GET /api/trips/{trip_id}/eta`

```json
{
  "device_id": "QA-PM10-6109a70787a0",
  "trip_id": "TRIP-20261214-667BE9F5303C",
  "origin": "Tanjung Karang",
  "destination": "Hajimena",
  "route_direction": "TK_to_H",
  "predicted_remaining_seconds": 683.8,
  "predicted_remaining_minutes": 11.4,
  "estimated_arrival_time": "2026-12-14T16:48:28.593061Z",
  "model_name": "RandomForestRegressor",
  "model_version": "base_TK_to_H-5538273841ac",
  "gps_observed_at": "2026-12-14T16:37:04.795871Z",
  "gps_received_at": "2026-12-14T16:37:04.795871Z",
  "gps_age_seconds": 0.0,
  "prediction_generated_at": "2026-12-14T16:37:04.841599Z",
  "eta_status": "available",
  "message": "ETA tersedia"
}
```

JSON di atas adalah **respons aktual pengujian integrasi lokal** (HTTP 200, fixture QA yang di-rollback), bukan prediksi dari kendaraan produksi. Di domain AWS, endpoint terautentikasi terverifikasi HTTP 200; belum ada trip baru dua arah untuk menghasilkan prediksi live produksi. Timestamp menggunakan ISO 8601 berzona; tampilkan `estimated_arrival_time` di zona WIB pada UI. `predicted_remaining_seconds` adalah sisa waktu sejak `prediction_generated_at`; `gps_age_seconds` dihitung dari **waktu observasi** GPS. `model_version` mengikat varian dan hash artefak. `device_id`, `trip_id`, `origin`, `destination`, dan `route_direction` mengidentifikasi sumber prediksi.

Status: `available` (GPS <=30 dtk), `delayed` (30-60 dtk; tampilkan peringatan usia), `offline` (>60 dtk; sembunyikan ETA), `invalid_gps`, `no_active_trip`, `unsupported_route`, `unavailable` (belum ada GPS/perangkat), `arrived` (trip diselesaikan operator), `error` (inferensi gagal; coba lagi). Untuk semua status selain available/delayed, prediksi numerik dan waktu tiba bernilai null. Jangan menyebut prediksi nol sebagai arrived. Jika koneksi kembali, polling berikutnya otomatis memakai GPS terbaru.

## Contoh integrasi frontend

```javascript
async function ambilEta(tripId, token, signal) {
  const response = await fetch(`https://nexus-tracker.duckdns.org/api/trips/${encodeURIComponent(tripId)}/eta`, {
    headers: { Authorization: `Bearer ${token}` }, signal,
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`); // 401: login ulang; 403/404: akses trip
  const eta = await response.json();
  if (!['available', 'delayed'].includes(eta.eta_status)) return { status: eta.eta_status, text: eta.message };
  return {
    status: eta.eta_status,
    remaining: `${Math.ceil(eta.predicted_remaining_seconds / 60)} menit`,
    arrival: new Intl.DateTimeFormat('id-ID', { timeZone: 'Asia/Jakarta', hour: '2-digit', minute: '2-digit' })
      .format(new Date(eta.estimated_arrival_time)),
    warning: eta.eta_status === 'delayed' ? `GPS terlambat ${Math.round(eta.gps_age_seconds)} detik` : null,
  };
}
// Panggil saat trip aktif, lalu ulangi setiap 10 detik; batalkan request saat komponen ditutup.
```

Tampilkan loading pada permintaan pertama; saat HTTP/network error tampilkan pesan gagal dan beri kesempatan retry. Jangan simpan JWT dalam log. Contoh JSON sebelumnya berasal dari fixture QA, bukan telemetri produksi.

Keputusan penelitian terbaru: kedua arah **tetap Random Forest V1** sebagai model prototipe sementara karena kandidat V2 belum stabil antarfold. Artefak V1 tersimpan di `backend/experiments/eta_hajimena_tanjungkarang_training/outputs/models/`; hash dan penjelasan keputusan di `backend/experiments/eta_model_v2/FINAL_MODEL_DECISION.md`. Format API tidak berubah.

Rute model yang didukung hanya Hajimena -> Tanjung Karang dan Tanjung Karang -> Hajimena. Jangan menampilkan prediksi model ini untuk Kotabumi. Perjalanan lama Hajimena-Kotabumi tetap pada endpoint/ETA sebelumnya.

## Bukti evaluasi dan batasan

Independent testing 14 Desember (MAE waktu server): RF H->TK 11,3 detik, MAPE 2,71%, toleransi 1/2 menit 100%/100%; **eksploratif** karena GPS tidak lengkap. RF TK->H 18,0 detik, MAPE 3,43%, toleransi 1/2 menit 91,9%/100%; **uji utama bersyarat**. Hanya satu perjalanan baru per arah dan waktu tiba manual berketelitian menit; ini validasi prototipe, bukan jaminan akurasi produksi. Lihat `backend/experiments/eta_independent_2026-12-14/report.md`.
