# PM_17 & PM_18 — Checklist Uji Integrasi, Lapangan, dan Form UAT/SUS (NEXUS Tracker)

**Versi Dokumen:** 1.0 (25 Desember 2026)  
**PIC Pengelola Proyek:** Maulana Rizki Ramadhani (`Maulanaaar`) — bersama seluruh tim  
**Acuan:** Issue [`#18` (PM_17)](https://github.com/kristiandwiputra/PM-TRAVEL/issues/18), Issue [`#19` (PM_18)](https://github.com/kristiandwiputra/PM-TRAVEL/issues/19), dan Draf Sementara Laporan Akhir (Bab 8.1–8.6 & Lampiran I).

> **Catatan Kejujuran Pengujian:** Seluruh hasil uji responden, pengukuran daya aki, uji beban 20 pengguna, dan bukti *recovery* fisik yang **belum dilaksanakan** tetap dibiarkan kosong `[isi aktual]`. Keberadaan kode atau pengujian *unit/mock/replay* tidak otomatis berarti lulus uji produksi/lapangan.

---

## 1. PM_17 — Uji Integrasi dan Penanganan Gangguan (Issue #18)

### 1.1 Pengujian Otomatis yang Sudah Ada di Repositori *(Unit/Mock/Fixture)*

| Lingkup | Berkas Uji | Perintah | Status di Repo |
| --- | --- | --- | --- |
| Backend: penerimaan MQTT, ACK, launcher | `backend/tests/test_pm08_live.py` | `python -m unittest discover -s tests -p 'test_pm08_*.py' -v` | Tersedia (bukan uji fisik produksi) |
| Backend: API, hak akses, kontrak `PM_10` | `backend/tests/test_pm10_contract.py`, `test_pm10_api.py` | `python -m unittest discover -s tests -p 'test_pm10_*.py' -v` | Tersedia |
| Backend: ETA dua arah `H ↔ TK` | `backend/tests/test_eta_two_way.py` | `python -m unittest discover -s tests -p 'test_eta_*.py' -v` | Tersedia |
| Backend: 3 peran, cabang & kode tiket 6 digit | `backend/tests/test_three_roles.py` | `python -m unittest discover -s tests -p 'test_three_roles.py' -v` | Tersedia |
| Frontend: API client & 9 `eta_status` | `frontend/tests/live-api.test.mjs` | `node --test frontend/tests/live-api.test.mjs` | Tersedia |

### 1.2 Checklist Uji Integrasi Produksi / End-to-End *(Perlu Bukti Aktual)*

- [ ] **Jalur penuh (`TC-I01`):** Telusuri minimal 10 pesan unik (`GPS → ESP32 → SIM800L V2 → MQTT → PostgreSQL → ACK → API → UI`) dengan `message_id` & timestamp.
- [ ] **Siklus 2 arah & kode tiket 6 digit:** Buat trip `TK_to_H` / `H_to_TK` → *Generate Kode 6 Digit* → *Mulai Perjalanan* → cek pelacakan penumpang → *Selesaikan* → pastikan kode otomatis tidak berlaku (`HTTP 404`).
- [ ] **Siklus koridor penuh:** `planned → start → arrive-hajimena → complete` (pastikan tidak menampilkan prediksi model dua arah RF V1 untuk Kotabumi).
- [ ] **Hak akses 3 peran (`TC-F09`, `TC-S01–S03`):**
  - Admin HQ dapat mengelola operator & armada.
  - Operator Agen tidak dapat membaca/mengubah trip cabang/operator lain.
  - Penumpang tanpa login hanya dapat mengakses `GET /api/public/trips/{code}` dengan kode aktif (tanpa riwayat GPS mentah).
- [ ] **Kondisi gangguan & batas waktu (`TC-I02`, `TC-I03`, `TC-I05`):**
  - GPS belum fix / invalid / `available` (≤30 dtk) / `delayed` (30–60 dtk) / `offline` (>60 dtk — pastikan ETA lama **tidak** ditampilkan).
  - Duplikasi pesan, data terlambat (*out-of-order*), ACK hilang, restart layanan.
  - Bukti **FIFO 60 pesan / `DROP_OLDEST`** *(catatan historis sudah ada: 180 masuk antre, 117 dibuang pada uji ~30 mnt)*.
- [ ] **Recovery modem fisik (`GPIO23`):** Bukti gagal AT 3× → putus daya 5 dtk → boot 8 dtk → reconnect berhasil pada perangkat fisik.
- [ ] **Retensi 90 hari (`TC-S04`):** Verifikasi prosedur penghapusan GPS mentah berumur >90 hari (gunakan data uji berumur).
- [ ] **Keamanan & konfigurasi:** HTTPS `nexus-tracker.duckdns.org`, kredensial MQTT & JWT tidak disimpan di repositori publik.

**Rekomendasi Status Kanban `PM_17` (Issue #18):** **`In progress`**

---

## 2. PM_18 — Uji Lapangan, Daya, Kapasitas, dan UAT/SUS (Issue #19)

### 2.1 Daftar Pengukuran Lapangan & Layanan *(Isi Setelah Diuji)*

| Metrik | Target Rencana | Hasil Aktual | Bukti / Keterangan |
| --- | --- | --- | --- |
| **Freshness lokasi** (`observed_at` → UI) | ≥95% tampil ≤30 dtk (jaringan stabil) | `[isi aktual]` | Catat kondisi jaringan 2G/GPRS terpisah |
| **Beban API (`TC-P02`)** | p95 ≤2 dtk pada 20 pengguna (polling 5 dtk) | `[isi aktual]` | Uji bertahap 1 / 5 / 10 / 20 pengguna |
| **Ketersediaan layanan (`TC-P03`)** | ≥95% selama 24 jam | `[isi aktual]` | Pisahkan gangguan server AWS dari seluler |
| **Daya aki Yuasa YTZ6V 12 V 5 Ah (`TC-P04`)** | Kontinu & 1 perjalanan aktual tanpa brownout | `[isi aktual]` | Jangan menyimpulkan durasi hanya dari kapasitas 5 Ah |
| **Kompatibilitas layar (`TC-P06`)** | ≥2 browser & lebar mulai 360 px | `[isi aktual]` | Desktop + ponsel (termasuk web/Capacitor bila diuji) |
| **Evaluasi ETA (`H ↔ TK`)** | RF V1 vs GB vs baseline | Sebagian tersedia ([PM_13–PM_15](PM_13_PM14_PM15_Dataset_Model_dan_Integrasi_ETA.md)) | 15 trip lokal; tambahkan bukti ketelitian detik bila tersedia |

### 2.2 Skenario Tugas UAT (Untuk Calon Pengguna Asli)

| Kode | Peran | Tugas | Selesai Tanpa Bantuan? | Catatan / Kendala |
| :---: | --- | --- | :---: | --- |
| **T-01** | Penumpang | Buka `nexus-tracker.duckdns.org` → pilih **Cek Tiket Penumpang** → masukkan kode 6 digit → baca lokasi & tujuan | `[Ya / Tidak]` | `[isi]` |
| **T-02** | Penumpang | Identifikasi status kesegaran GPS (*Segar / Terlambat / Tidak ada pembaruan*) & waktu update WIB | `[Ya / Tidak]` | `[isi]` |
| **T-03** | Operator | Login akun operator → cek Dashboard & pilih armada pada peta | `[Ya / Tidak]` | `[isi]` |
| **T-04** | Operator | Buat trip baru dua arah (`TK → H` / `H → TK`) → *Generate Kode 6 Digit* → salin kode | `[Ya / Tidak]` | `[isi]` |
| **T-05** | Operator | Mulai perjalanan, pantau ETA, lalu akhiri perjalanan sesuai rute | `[Ya / Tidak]` | `[isi]` |
| **T-06** | Operator | Buka riwayat perjalanan & periksa detail titik telemetri | `[Ya / Tidak]` | `[isi]` |

### 2.3 Kuesioner SUS (*System Usability Scale* — Target Rata-Rata `≥68`)

*Skala: 1 = Sangat Tidak Setuju s.d. 5 = Sangat Setuju. Jangan mengisi skor fiktif.*

- **Kode Peserta:** `[P-01]` · **Peran:** `[Penumpang / Operator]` · **Tanggal:** `[isi]`

| No | Pernyataan SUS | Skor (1–5) |
| :---: | --- | :---: |
| 1 | Saya merasa ingin sering menggunakan sistem ini. | `[isi]` |
| 2 | Saya merasa sistem ini terlalu rumit. | `[isi]` |
| 3 | Saya merasa sistem ini mudah digunakan. | `[isi]` |
| 4 | Saya merasa membutuhkan bantuan orang teknis untuk menggunakan sistem ini. | `[isi]` |
| 5 | Saya merasa berbagai fungsi dalam sistem ini terintegrasi dengan baik. | `[isi]` |
| 6 | Saya merasa ada terlalu banyak ketidakkonsistenan pada sistem ini. | `[isi]` |
| 7 | Saya membayangkan kebanyakan orang akan cepat belajar menggunakan sistem ini. | `[isi]` |
| 8 | Saya merasa sistem ini sangat merepotkan untuk digunakan. | `[isi]` |
| 9 | Saya merasa sangat percaya diri menggunakan sistem ini. | `[isi]` |
| 10 | Saya perlu mempelajari banyak hal sebelum dapat menggunakan sistem ini. | `[isi]` |

**Rumus Skor SUS:**
\[
\text{SUS} = 2{,}5 \times \left(\sum_{i\text{ ganjil}} (x_i - 1) + \sum_{i\text{ genap}} (5 - x_i)\right)
\]

- **Skor SUS Peserta:** `[isi setelah diisi responden]`

**Rekomendasi Status Kanban `PM_18` (Issue #19):** **`To do` / `In progress`** (menunggu data responden asli & pengukuran lapangan).
