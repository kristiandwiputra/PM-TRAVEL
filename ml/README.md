# Modul Model ETA PM-TRAVEL (PM_13 / PM_14 / PM_15)

Direktori ini berisi skema fitur, skrip pelatihan model awal ramping, dan artefak model aktif untuk layanan prediksi ETA backend (`backend/eta_service.py` & `backend/eta_trainer.py`).

## Struktur File
- `feature_schema.json` — 9 fitur universal turunan `travel_dataset.ipynb` tanpa koordinat absolut Porto (`remaining_straight_km`, `distance_traveled_so_far_km`, `elapsed_time_sec`, `avg_speed_so_far_kmh`, `recent_speed_kmh`, `recent_avg_speed_3_kmh`, `jam_mulai`, `menit_mulai`, `hari_dalam_minggu`).
- `train_eta_model.py` — Skrip pelatihan ulang model awal ramping (`< 5 MB`) dari `train.csv` dengan pemisahan berbasis `TRIP_ID`.
- `artifacts/eta_base_rf.joblib` — Model awal `RandomForestRegressor` hasil `train.csv` (ukuran ~2.31 MB).
- `artifacts/eta_active_manifest.json` — Manifest versi model aktif, daftar fitur, checksum SHA-256, dan parameter kalibrasi koridor Lampung.

## Rollback Artefak
Jika hasil auto-retrain lokal (`eta_lampung_local_v*.joblib`) bermasalah:
1. Salin `artifacts/eta_previous_manifest.json` kembali menimpa `artifacts/eta_active_manifest.json` (atau arahkan `artifact_path` ke `eta_base_rf.joblib`).
2. Restart backend atau tunggu siklus reload berikutnya.
