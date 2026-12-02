"""Latih model ETA awal yang ramping dan bebas koordinat wilayah dari train.csv.

Mengikuti alur fitur dinamis H14 pada travel_dataset.ipynb tanpa 4 koordinat absolut
Porto maupun call_type, sehingga artefak berukuran kecil (< 5 MB) dan dapat
dipakai lintas wilayah sambil menunggu data perjalanan lokal Lampung (PM_13/PM_14).
"""

from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.model_selection import GroupShuffleSplit

ROOT_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = ROOT_DIR / "feature_schema.json"
ARTIFACTS_DIR = ROOT_DIR / "artifacts"

DEFAULT_TRAIN_CSV = Path(
    r"G:\My Drive\Laptop\TUGAS SMESTER 5\Proyek Mandiri\melatih model AI untuk memprediksi ETA\train.csv"
)

SNAPSHOT_FRACTIONS = (0.25, 0.50, 0.75)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Hitung jarak garis lurus dua titik (lat, lon) dalam kilometer."""
    r = 6371.0
    lat1_r, lon1_r = math.radians(lat1), math.radians(lon1)
    lat2_r, lon2_r = math.radians(lat2), math.radians(lon2)
    dlat = lat2_r - lat1_r
    dlon = lon2_r - lon1_r
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1_r) * math.cos(lat2_r) * math.sin(dlon / 2) ** 2
    )
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def load_schema() -> dict:
    with SCHEMA_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def build_snapshots_from_csv(
    csv_path: Path, max_trips: int = 50000
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Baca train.csv dan bentuk snapshot 9 fitur universal + target (detik)."""
    rows_x: list[list[float]] = []
    rows_y: list[float] = []
    groups: list[str] = []

    valid_trips = 0
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if valid_trips >= max_trips:
                break
            if row.get("MISSING_DATA", "").strip().lower() == "true":
                continue

            raw_poly = row.get("POLYLINE", "")
            if not raw_poly or raw_poly == "[]":
                continue
            try:
                points = ast.literal_eval(raw_poly)
            except (ValueError, SyntaxError):
                continue

            n_points = len(points)
            if not isinstance(points, list) or n_points < 4:
                continue

            try:
                ts = int(row["TIMESTAMP"])
            except (TypeError, ValueError, KeyError):
                continue
            dt = datetime.fromtimestamp(ts, tz=timezone.utc)
            jam_mulai = float(dt.hour)
            menit_mulai = float(dt.minute)
            hari_minggu = float(dt.weekday())

            # Polyline Porto berformat [longitude, latitude] per 15 detik.
            segment_distances = np.empty(n_points - 1, dtype=np.float64)
            bad_point = False
            for i in range(n_points - 1):
                p1, p2 = points[i], points[i + 1]
                if (
                    not isinstance(p1, list)
                    or not isinstance(p2, list)
                    or len(p1) < 2
                    or len(p2) < 2
                ):
                    bad_point = True
                    break
                segment_distances[i] = haversine_km(p1[1], p1[0], p2[1], p2[0])
            if bad_point:
                continue

            segment_speeds = segment_distances / (15.0 / 3600.0)
            # Saring loncatan GPS ekstrem tidak wajar (> 160 km/jam).
            if np.any(segment_speeds > 160.0):
                continue

            cumulative_dist = np.concatenate(([0.0], np.cumsum(segment_distances)))
            dest_lon, dest_lat = float(points[-1][0]), float(points[-1][1])
            trip_id = str(row.get("TRIP_ID") or valid_trips)

            for frac in SNAPSHOT_FRACTIONS:
                idx = int(round(frac * (n_points - 1)))
                idx = max(1, min(n_points - 2, idx))
                cur_lon, cur_lat = float(points[idx][0]), float(points[idx][1])

                remaining_km = haversine_km(cur_lat, cur_lon, dest_lat, dest_lon)
                traveled_km = float(cumulative_dist[idx])
                elapsed_sec = float(idx * 15)
                avg_speed = (traveled_km / (elapsed_sec / 3600.0)) if elapsed_sec > 0 else 0.0
                recent_speed = float(segment_speeds[idx - 1])
                start_idx = max(0, idx - 3)
                recent_avg_3 = float(segment_speeds[start_idx:idx].mean())
                remaining_sec = float((n_points - 1 - idx) * 15)

                if remaining_sec <= 0:
                    continue

                rows_x.append([
                    remaining_km,
                    traveled_km,
                    elapsed_sec,
                    avg_speed,
                    recent_speed,
                    recent_avg_3,
                    jam_mulai,
                    menit_mulai,
                    hari_minggu,
                ])
                rows_y.append(remaining_sec)
                groups.append(trip_id)

            valid_trips += 1

    return (
        np.asarray(rows_x, dtype=np.float32),
        np.asarray(rows_y, dtype=np.float32),
        np.asarray(groups),
    )


def evaluate_baseline(x_train: np.ndarray, y_train: np.ndarray, x_test: np.ndarray) -> np.ndarray:
    """Baseline kecepatan jarak lurus yang dipelajari hanya dari data latih."""
    # Hitung rasio waktu per km jarak lurus pada data latih (median aman terhadap outlier)
    dist_train = np.maximum(x_train[:, 0], 0.1)
    sec_per_km = float(np.median(y_train / dist_train))
    sec_per_km = max(30.0, min(600.0, sec_per_km))

    preds = np.empty(len(x_test), dtype=np.float64)
    for i in range(len(x_test)):
        rem_km = max(0.0, float(x_test[i, 0]))
        speed_kmh = float(x_test[i, 5])  # recent_avg_speed_3_kmh
        if speed_kmh >= 8.0:
            # Gunakan kecepatan terkini dengan faktor belokan jalan 1.25
            preds[i] = (rem_km * 1.25 / speed_kmh) * 3600.0
        else:
            preds[i] = rem_km * sec_per_km
    return np.maximum(0.0, preds)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Latih model ETA awal ramping untuk PM-TRAVEL.")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_TRAIN_CSV)
    parser.add_argument("--max-trips", type=int, default=50000)
    args = parser.parse_args(argv)

    if not args.dataset.exists():
        print(f"Dataset tidak ditemukan: {args.dataset}", file=sys.stderr)
        return 1

    schema = load_schema()
    print(f"Memuat hingga {args.max_trips:,} trip dari: {args.dataset}")
    t0 = time.time()
    x_all, y_all, groups = build_snapshots_from_csv(args.dataset, max_trips=args.max_trips)
    print(
        f"Selesai memproses {len(x_all):,} snapshot dari {len(np.unique(groups)):,} trip "
        f"dalam {time.time() - t0:.1f} dtk"
    )

    # Split 80/20 berdasarkan TRIP_ID (anti leakage), plus split validasi 20% di train
    outer = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=42)
    train_idx, test_idx = next(outer.split(x_all, y_all, groups))
    x_train, y_train, g_train = x_all[train_idx], y_all[train_idx], groups[train_idx]
    x_test, y_test = x_all[test_idx], y_all[test_idx]

    inner = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=42)
    tr_sub, val_sub = next(inner.split(x_train, y_train, g_train))

    # Evaluasi kandidat pada validasi sebelum memilih model final
    rf_val = RandomForestRegressor(
        n_estimators=50,
        max_depth=12,
        min_samples_leaf=8,
        max_features=0.8,
        random_state=42,
        n_jobs=-1,
    )
    rf_val.fit(x_train[tr_sub], y_train[tr_sub])
    rf_val_pred = rf_val.predict(x_train[val_sub])
    rf_val_mae = float(mean_absolute_error(y_train[val_sub], rf_val_pred))

    gb_val = GradientBoostingRegressor(
        n_estimators=100,
        max_depth=4,
        learning_rate=0.08,
        random_state=42,
    )
    gb_val.fit(x_train[tr_sub], y_train[tr_sub])
    gb_val_pred = gb_val.predict(x_train[val_sub])
    gb_val_mae = float(mean_absolute_error(y_train[val_sub], gb_val_pred))

    base_val_pred = evaluate_baseline(x_train[tr_sub], y_train[tr_sub], x_train[val_sub])
    base_val_mae = float(mean_absolute_error(y_train[val_sub], base_val_pred))

    print(
        f"Validasi MAE -> Baseline: {base_val_mae:.1f}s | "
        f"RF(50, depth=12): {rf_val_mae:.1f}s | GB(100): {gb_val_mae:.1f}s"
    )

    selected_kind = "RandomForestRegressor" if rf_val_mae <= gb_val_mae else "GradientBoostingRegressor"
    if selected_kind == "RandomForestRegressor":
        final_model = RandomForestRegressor(
            n_estimators=50,
            max_depth=12,
            min_samples_leaf=8,
            max_features=0.8,
            random_state=42,
            n_jobs=-1,
        )
    else:
        final_model = GradientBoostingRegressor(
            n_estimators=100,
            max_depth=4,
            learning_rate=0.08,
            random_state=42,
        )

    t1 = time.time()
    final_model.fit(x_train, y_train)
    train_sec = time.time() - t1

    test_pred = np.maximum(0.0, final_model.predict(x_test))
    base_test_pred = evaluate_baseline(x_train, y_train, x_test)

    final_mae = float(mean_absolute_error(y_test, test_pred))
    final_rmse = float(math.sqrt(mean_squared_error(y_test, test_pred)))
    base_mae = float(mean_absolute_error(y_test, base_test_pred))
    base_rmse = float(math.sqrt(mean_squared_error(y_test, base_test_pred)))

    print(
        f"Uji Akhir (Porto holdout {len(x_test):,} snapshot) -> "
        f"{selected_kind} MAE: {final_mae:.1f}s ({final_mae/60:.2f}m) vs "
        f"Baseline MAE: {base_mae:.1f}s ({base_mae/60:.2f}m)"
    )

    # Sanity check: finite & non-negative
    sanity_sample = np.array([
        [8.5, 4.0, 420.0, 34.0, 38.0, 36.0, 9.0, 30.0, 2.0],
        [75.0, 12.0, 1200.0, 36.0, 45.0, 42.0, 10.0, 15.0, 4.0],
    ], dtype=np.float32)
    sanity_pred = final_model.predict(sanity_sample)
    assert np.all(np.isfinite(sanity_pred)) and np.all(sanity_pred >= 0), "Sanity check gagal!"

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    artifact_file = ARTIFACTS_DIR / "eta_base_rf.joblib"
    joblib.dump(final_model, artifact_file, compress=3)
    size_mb = artifact_file.stat().st_size / (1024 * 1024)
    digest = sha256_file(artifact_file)

    manifest = {
        "model_version": "porto-base-rf-v1.0",
        "model_class": selected_kind,
        "artifact_path": "eta_base_rf.joblib",
        "sha256": digest,
        "artifact_size_mb": round(size_mb, 3),
        "schema_version": schema["schema_version"],
        "features": schema["features"],
        "trained_on": "porto_train_csv_domain_base",
        "local_lampung_calibrated": False,
        "local_trips_count": 0,
        "train_snapshots": int(len(x_train)),
        "test_snapshots": int(len(x_test)),
        "unique_trips": int(len(np.unique(groups))),
        "training_seconds": round(train_sec, 2),
        "sklearn_version": sklearn.__version__,
        "metrics_porto_holdout": {
            "model_mae_seconds": round(final_mae, 2),
            "model_rmse_seconds": round(final_rmse, 2),
            "baseline_mae_seconds": round(base_mae, 2),
            "baseline_rmse_seconds": round(base_rmse, 2),
        },
        "lampung_calibration": {
            "detour_factor": 1.25,
            "default_corridor_speed_kmh": 42.0,
            "hajimena_speed_kmh": 36.0,
            "kotabumi_speed_kmh": 45.0,
        },
        "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }

    manifest_file = ARTIFACTS_DIR / "eta_active_manifest.json"
    with manifest_file.open("w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    print(f"Artefak tersimpan: {artifact_file} ({size_mb:.2f} MB), SHA256: {digest[:16]}...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
