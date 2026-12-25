# PM_16 — Konfigurasi Deployment AWS EC2 (`nexus-server`)

**Versi Dokumen:** 1.0 (25 Desember 2026)  
**Sumber Bukti:** Screenshot Konsol AWS EC2 (`ap-southeast-2`) per 25 Desember 2026  
**Acuan Issue:** [Issue #17 — PM_16](https://github.com/kristiandwiputra/PM-TRAVEL/issues/17)

---

## 1. Spesifikasi Aktual Instans AWS EC2

| Parameter | Nilai Aktual |
| --- | --- |
| **Nama Instans** | `nexus-server` |
| **ID Instans** | `i-071e91e86bd1a35ac` |
| **Tipe Instans** | `c7i-flex.large` |
| **Region / Availability Zone** | `ap-southeast-2` (Sydney) / `ap-southeast-2b` (`apse2-az3`) |
| **ID Akun / Pemilik** | `605618941605` (IAM user: `5B_Maulana rizki`) |
| **Waktu Peluncuran** | `23 Des 2026, 12:58:59 WIB` |
| **Status Saat Screenshot** | `Menghentikan` (*Stopping*) |
| **Elastic IP / IPv4 Publik** | `3.24.114.164` (`nexus-elastic-ip`, `eipalloc-0e0396c402f6b49af`) |
| **IPv4 Privat** | `172.31.41.143` |
| **DNS Publik EC2** | `ec2-3-24-114-164.ap-southeast-2.compute.amazonaws.com` |
| **Domain Produksi** | `https://nexus-tracker.duckdns.org` |
| **VPC / Subnet** | `vpc-074e521f30218bd79` / `subnet-0494ec91f9c7d8999` |
| **Root Volume (EBS)** | `vol-0304d3dedbb9cbdb2` (`/dev/sda1`), **20 GB**, **terenkripsi (Ya)**, *EBS optimization* aktif, dilampirkan `10 Des 2026, 04:45 WIB` |
| **IAM Role** | Tidak ada (`-`) |
| **Biaya / Skema Akun** | **Gratis** (free tier/kredit AWS dengan verifikasi kartu **Visa Bank Jago**) |

> **Koreksi terhadap Draf Sementara Laporan Akhir:** Draf sebelumnya menyebut *"akun student Polinela"*. Berdasarkan konfirmasi pemilik proyek & screenshot konsol AWS (`605618941605`), penggunaan AWS berstatus **gratis dengan verifikasi kartu Visa Bank Jago**.

---

## 2. Aturan Firewall (*Security Group*: `sg-0d0c5fc45fa817cb8` / `launch-wizard-1`)

| Port | Protokol | Sumber (*Source*) | Keterangan |
| :---: | :---: | --- | --- |
| **22** | TCP | `103.151.63.4/32` | SSH dibatasi ke 1 alamat IP tertentu |
| **8883** | TCP | `0.0.0.0/0` | Broker **MQTT over TLS** (sesuai konfigurasi firmware `nexus-tracker.duckdns.org:8883`) |
| **443** | TCP | `0.0.0.0/0` | HTTPS (frontend, REST API `/api/`, dan portal admin `/backend`) |

---

## 3. Penjelasan Temuan *Timeout* SSH & HTTPS Sebelumnya

Audit lokal pada 21–22 Desember 2026 mencatat koneksi SSH (`port 22`) dan HTTPS (`port 443`) ke `nexus-tracker.duckdns.org` mengalami *timeout*. Dari screenshot konsol AWS, ditemukan **dua penyebab pasti yang perlu diperhatikan**:
1. **Aturan SSH (`port 22`)** hanya mengizinkan IP **`103.151.63.4/32`**, sehingga koneksi dari IP/jaringan lain otomatis tertahan.
2. **Status instans saat screenshot** berada pada posisi **`Menghentikan` (*Stopping*)**, sehingga layanan web/API/MQTT tidak dapat merespons sebelum instans dihidupkan kembali.

---

## 4. Checklist & Sisa Pekerjaan `PM_16` (Issue #17)

- [x] Spesifikasi instans AWS, Elastic IP, region, EBS 20 GB terenkripsi, dan Security Group (`22/443/8883`) terdokumentasi.
- [x] Port **8883 (MQTT over TLS)** dan **443 (HTTPS)** terbuka di firewall AWS.
- [x] Koreksi keterangan sumber akun gratis (Visa Bank Jago, bukan akun student Polinela).
- [ ] Pastikan instans `nexus-server` berstatus **`Running`** saat pengujian live/demonstrasi.
- [ ] Jalankan verifikasi SSH untuk memastikan **versi model RF V1 & SHA-256 aktif di proses backend AWS** (sesuai protokol `Konfirmasi_Model_Aktif_AWS.md`).
- [ ] Lengkapi bukti **mekanisme retensi 90 hari** data GPS mentah (`TC-S04`) dan **backup/restore** database produksi.
- [ ] Perbarui **Draf Laporan Akhir** (Tabel 7.1, 7.2, 7.6.5, dan 9.3) agar mengganti keterangan *"akun student Polinela"* menjadi *"gratis (verifikasi Visa Bank Jago)"*.

**Rekomendasi Status Kanban `PM_16` (Issue #17):** **`In progress`**
