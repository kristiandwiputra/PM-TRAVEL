# Eksperimen ETA V2

Jalankan dari root proyek menggunakan environment proyek:

```powershell
& '.\.venv\Scripts\python.exe' backend/experiments/eta_model_v2/run_v2.py
& '.\.venv\Scripts\python.exe' backend/experiments/eta_model_v2/finalize_v2.py
```

Input adalah dataset preprocessing lama dan dua eksperimen 14 Desember (lihat `dataset_manifest.csv`). Dataset GPS dan hasil prediksi per titik berisi jejak waktu/perangkat, sehingga disimpan lokal dan tidak di-push. Grafik/metric agregat dan script dapat dibagikan. `run_v2.py` menggunakan nested LOGO per arah, 10 kandidat plus baseline, serta uji sore setelah keputusan pengembangan dibekukan. Hasil V1 tidak ditimpa. Baca `MODEL_V2_REPORT.md`, `OVERFITTING_COMPARISON.md`, dan `FINAL_MODEL_DECISION.md`.
