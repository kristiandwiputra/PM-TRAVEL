"""Pipeline Auto-Learning & Kalibrasi Lokal Lampung (PM_13 / PM_14 / PM_15).

Berjalan otomatis di latar belakang setiap kali trip selesai di Kotabumi (status='completed'):
1. Mengambil riwayat gps_positions yang valid untuk seluruh trip completed.
2. Membentuk snapshot berlabel (actual_arrival_at - observed_at) untuk target Hajimena & Kotabumi
   tanpa kebocoran masa depan (pengamatan setelah target tiba dikecualikan).
3. Menghitung profil jalan nyata koridor Lampung (detour factor & kecepatan segmen).
4. Jika sampel lokal mencukupi (>= 2 trip selesai & >= 15 snapshot valid), melatih model
   RandomForestRegressor lokal ramping, memvalidasi sanity & checksum, lalu melakukan hot-reload
   model aktif tanpa mengganggu layanan web.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import joblib
import numpy as np
import sklearn
from sklearn.ensemble import RandomForestRegressor
from sqlalchemy import text

from database import engine
from eta_service import (
    DEFAULT_ARTIFACTS_DIR,
    DEFAULT_CALIBRATION,
    DEFAULT_MANIFEST_PATH,
    EXPECTED_FEATURES,
    get_eta_registry,
    haversine_km,
)

logger = logging.getLogger("pmtravel.eta_trainer")
WIB = ZoneInfo("Asia/Jakarta")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def collect_local_labeled_snapshots(conn) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    """Ekstrak snapshot berlabel & statistik koridor dari seluruh trip completed di DB."""
    trips = conn.execute(text("""
        SELECT trip_id, started_at, arrived_hajimena_at, ended_at
        FROM trips
        WHERE status = 'completed'
          AND started_at IS NOT NULL
          AND ended_at IS NOT NULL
        ORDER BY ended_at ASC
    """)).mappings().all()

    rows_x: list[list[float]] = []
    rows_y: list[float] = []
    detour_ratios: list[float] = []
    hajimena_speeds: list[float] = []
    kotabumi_speeds: list[float] = []
    valid_trips = 0

    for trip in trips:
        trip_id = trip["trip_id"]
        started_at = trip["started_at"]
        arrived_hajimena_at = trip["arrived_hajimena_at"]
        ended_at = trip["ended_at"]
        if ended_at <= started_at:
            continue

        targets = conn.execute(text("""
            SELECT sequence_no, name, ST_Y(location) AS latitude, ST_X(location) AS longitude
            FROM targets
            WHERE trip_id = :trip_id
            ORDER BY sequence_no ASC
        """), {"trip_id": trip_id}).mappings().all()
        if not targets:
            continue

        fixes = conn.execute(text("""
            SELECT observed_at, latitude, longitude, speed_kmh
            FROM gps_positions
            WHERE trip_id = :trip_id
              AND gps_valid = TRUE
              AND observed_at IS NOT NULL
              AND latitude BETWEEN -90 AND 90
              AND longitude BETWEEN -180 AND 180
              AND observed_at >= :started_at
              AND observed_at <= :ended_at
            ORDER BY observed_at ASC, id ASC
        """), {
            "trip_id": trip_id,
            "started_at": started_at,
            "ended_at": ended_at,
        }).mappings().all()

        if len(fixes) < 3:
            continue

        # Hitung jarak segmen & kecepatan antar fix
        cum_dist_km = [0.0]
        seg_speeds: list[float] = []
        outlier = False
        for i in range(len(fixes) - 1):
            p1, p2 = fixes[i], fixes[i + 1]
            dkm = haversine_km(
                float(p1["latitude"]), float(p1["longitude"]),
                float(p2["latitude"]), float(p2["longitude"]),
            )
            cum_dist_km.append(cum_dist_km[-1] + dkm)
            dt_sec = (p2["observed_at"] - p1["observed_at"]).total_seconds()
            spd = (dkm / (dt_sec / 3600.0)) if dt_sec > 0 else 0.0
            if spd > 160.0:
                outlier = True
                break
            seg_speeds.append(spd)

        if outlier:
            continue

        # Kalibrasi faktor belokan jalan nyata (jarak tempuh GPS / jarak lurus awal-akhir)
        straight_span = haversine_km(
            float(fixes[0]["latitude"]), float(fixes[0]["longitude"]),
            float(fixes[-1]["latitude"]), float(fixes[-1]["longitude"]),
        )
        if straight_span >= 0.5 and cum_dist_km[-1] >= straight_span:
            ratio = cum_dist_km[-1] / straight_span
            if 1.0 <= ratio <= 2.2:
                detour_ratios.append(ratio)

        total_hours = (ended_at - started_at).total_seconds() / 3600.0
        if total_hours > 0.02 and cum_dist_km[-1] > 0.5:
            avg_trip_spd = cum_dist_km[-1] / total_hours
            if 10.0 <= avg_trip_spd <= 95.0:
                kotabumi_speeds.append(avg_trip_spd)

        if arrived_hajimena_at and arrived_hajimena_at > started_at:
            h_hours = (arrived_hajimena_at - started_at).total_seconds() / 3600.0
            h_fixes = [idx for idx, fx in enumerate(fixes) if fx["observed_at"] <= arrived_hajimena_at]
            if h_hours > 0.01 and h_fixes:
                h_dist = cum_dist_km[h_fixes[-1]]
                if h_dist > 0.3:
                    h_spd = h_dist / h_hours
                    if 10.0 <= h_spd <= 90.0:
                        hajimena_speeds.append(h_spd)

        start_wib = started_at.astimezone(WIB)
        jam_mulai = float(start_wib.hour)
        menit_mulai = float(start_wib.minute)
        hari_minggu = float(start_wib.weekday())

        trip_had_label = False
        for target in targets:
            seq = int(target["sequence_no"])
            actual_arrival = arrived_hajimena_at if seq == 1 else ended_at
            if actual_arrival is None or actual_arrival <= started_at:
                continue

            tgt_lat, tgt_lon = float(target["latitude"]), float(target["longitude"])
            for idx in range(1, len(fixes)):
                fx = fixes[idx]
                obs = fx["observed_at"]
                # Kecualikan pengamatan setelah target tercapai (PM_02 Bagian 6.2)
                if obs >= actual_arrival:
                    continue

                remaining_sec = (actual_arrival - obs).total_seconds()
                if remaining_sec <= 0:
                    continue

                traveled_km = cum_dist_km[idx]
                elapsed_sec = max(0.0, (obs - started_at).total_seconds())
                avg_spd = (traveled_km / (elapsed_sec / 3600.0)) if elapsed_sec >= 5.0 else 0.0
                rep_spd = float(fx["speed_kmh"]) if fx["speed_kmh"] is not None else seg_speeds[idx - 1]
                recent_3 = sum(seg_speeds[max(0, idx - 3):idx]) / max(1, len(seg_speeds[max(0, idx - 3):idx]))
                rem_km = haversine_km(float(fx["latitude"]), float(fx["longitude"]), tgt_lat, tgt_lon)

                rows_x.append([
                    rem_km,
                    traveled_km,
                    elapsed_sec,
                    avg_spd,
                    rep_spd,
                    recent_3,
                    jam_mulai,
                    menit_mulai,
                    hari_minggu,
                ])
                rows_y.append(remaining_sec)
                trip_had_label = True

        if trip_had_label:
            valid_trips += 1

    calibration = {
        "detour_factor": round(
            float(sum(detour_ratios) / len(detour_ratios)) if detour_ratios else DEFAULT_CALIBRATION["detour_factor"],
            3,
        ),
        "default_corridor_speed_kmh": round(
            float(sum(kotabumi_speeds) / len(kotabumi_speeds))
            if kotabumi_speeds
            else DEFAULT_CALIBRATION["default_corridor_speed_kmh"],
            2,
        ),
        "hajimena_speed_kmh": round(
            float(sum(hajimena_speeds) / len(hajimena_speeds))
            if hajimena_speeds
            else DEFAULT_CALIBRATION["hajimena_speed_kmh"],
            2,
        ),
        "kotabumi_speed_kmh": round(
            float(sum(kotabumi_speeds) / len(kotabumi_speeds))
            if kotabumi_speeds
            else DEFAULT_CALIBRATION["kotabumi_speed_kmh"],
            2,
        ),
    }

    stats = {
        "completed_trips_total": len(trips),
        "valid_labeled_trips": valid_trips,
        "valid_snapshots": len(rows_x),
        "calibration": calibration,
    }
    if not rows_x:
        return np.empty((0, len(EXPECTED_FEATURES)), dtype=np.float32), np.empty((0,), dtype=np.float32), stats
    return np.asarray(rows_x, dtype=np.float32), np.asarray(rows_y, dtype=np.float32), stats


def retrain_from_completed_trips(
    trigger_trip_id: str | None = None,
    *,
    manifest_path: Path | None = None,
) -> dict[str, Any]:
    """Perbarui kalibrasi koridor & latih ulang model lokal bila sampel trip cukup."""
    target_manifest = Path(manifest_path) if manifest_path else DEFAULT_MANIFEST_PATH
    artifacts_dir = target_manifest.parent
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    current_manifest: dict[str, Any] = {}
    if target_manifest.exists():
        try:
            with target_manifest.open("r", encoding="utf-8") as f:
                current_manifest = json.load(f)
        except Exception as exc:
            logger.warning("Manifest sebelumnya tidak terbaca saat auto-retrain: %s", exc)

    with engine.connect() as conn:
        x_local, y_local, stats = collect_local_labeled_snapshots(conn)

    valid_trips = stats["valid_labeled_trips"]
    valid_snaps = stats["valid_snapshots"]
    calibration = stats["calibration"]

    if valid_trips == 0 or valid_snaps == 0:
        logger.info(
            "Auto-learning dilewati (trigger=%s): belum ada trip completed dengan GPS valid.",
            trigger_trip_id,
        )
        return {"updated": False, "reason": "no_valid_local_trips", **stats}

    # Simpan backup manifest sebelum mengubah apa pun (untuk rollback)
    if target_manifest.exists():
        backup_path = artifacts_dir / "eta_previous_manifest.json"
        with backup_path.open("w", encoding="utf-8") as f:
            json.dump(current_manifest, f, indent=2, ensure_ascii=False)

    # Jika sampel trip >= 2 dan snapshot >= 15, latih model RandomForest lokal khusus Lampung.
    # Bila baru 1 trip, perbarui kalibrasi kecepatan & detour koridor di manifest aktif.
    new_manifest = dict(current_manifest)
    new_manifest["features"] = EXPECTED_FEATURES
    new_manifest["schema_version"] = current_manifest.get("schema_version", "eta_dynamic_universal_v1")
    new_manifest["lampung_calibration"] = calibration
    new_manifest["local_trips_count"] = valid_trips
    new_manifest["last_trigger_trip_id"] = trigger_trip_id
    new_manifest["updated_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    retrained_model = False
    if valid_trips >= 2 and valid_snaps >= 15:
        model = RandomForestRegressor(
            n_estimators=60,
            max_depth=10,
            min_samples_leaf=3,
            random_state=42,
            n_jobs=-1,
        )
        model.fit(x_local, y_local)

        # Sanity check sebelum mengaktifkan model baru
        pred_train = model.predict(x_local)
        probe = np.array([[8.0, 2.0, 300.0, 24.0, 30.0, 28.0, 9.0, 0.0, 1.0]], dtype=np.float32)
        probe_out = model.predict(probe)
        if not (
            np.all(np.isfinite(pred_train))
            and np.all(pred_train >= 0)
            and np.all(np.isfinite(probe_out))
            and np.all(probe_out >= 0)
        ):
            logger.error("Auto-retrain gagal sanity check; mempertahankan model aktif.")
            return {"updated": False, "reason": "sanity_check_failed", **stats}

        artifact_name = f"eta_lampung_local_v{valid_trips}.joblib"
        artifact_path = artifacts_dir / artifact_name
        joblib.dump(model, artifact_path, compress=3)
        digest = _sha256_file(artifact_path)

        new_manifest.update({
            "model_version": f"lampung-local-rf-v{valid_trips}",
            "model_class": "RandomForestRegressor",
            "artifact_path": artifact_name,
            "sha256": digest,
            "artifact_size_mb": round(artifact_path.stat().st_size / (1024 * 1024), 4),
            "trained_on": "lampung_completed_trips",
            "local_lampung_calibrated": True,
            "local_snapshots_count": valid_snaps,
            "sklearn_version": sklearn.__version__,
        })
        retrained_model = True
    else:
        # 1 trip pertama: tetap gunakan model dasar saat ini, tapi catat kalibrasi koridor Lampung
        if not new_manifest.get("model_version"):
            new_manifest["model_version"] = "corridor-calibrated-v1"
        new_manifest["local_lampung_calibrated"] = False

    tmp_manifest = artifacts_dir / "eta_active_manifest.json.tmp"
    with tmp_manifest.open("w", encoding="utf-8") as f:
        json.dump(new_manifest, f, indent=2, ensure_ascii=False)
    tmp_manifest.replace(target_manifest)

    reloaded = get_eta_registry().reload(target_manifest)
    logger.info(
        "Auto-learning selesai (trigger=%s, trips=%d, snapshots=%d, retrained=%s, reloaded=%s)",
        trigger_trip_id, valid_trips, valid_snaps, retrained_model, reloaded,
    )
    return {
        "updated": True,
        "retrained_model": retrained_model,
        "reloaded": reloaded,
        "model_version": new_manifest.get("model_version"),
        **stats,
    }
