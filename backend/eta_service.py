"""Layanan inferensi ETA real-time (PM_15) dengan kontrak fitur, guardrail, dan fallback aman."""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

try:
    import joblib
    import numpy as np
except ImportError:  # pragma: no cover - fallback tetap jalan bila library ML belum ada
    joblib = None
    np = None

logger = logging.getLogger("pmtravel.eta")

WIB = ZoneInfo("Asia/Jakarta")
DEFAULT_ARTIFACTS_DIR = Path(__file__).resolve().parents[1] / "ml" / "artifacts"
DEFAULT_MANIFEST_PATH = Path(
    os.environ.get("PMTRAVEL_ETA_MANIFEST") or (DEFAULT_ARTIFACTS_DIR / "eta_active_manifest.json")
)

EXPECTED_FEATURES = [
    "remaining_straight_km",
    "distance_traveled_so_far_km",
    "elapsed_time_sec",
    "avg_speed_so_far_kmh",
    "recent_speed_kmh",
    "recent_avg_speed_3_kmh",
    "jam_mulai",
    "menit_mulai",
    "hari_dalam_minggu",
]

DEFAULT_CALIBRATION = {
    "detour_factor": 1.25,
    "default_corridor_speed_kmh": 42.0,
    "hajimena_speed_kmh": 36.0,
    "kotabumi_speed_kmh": 45.0,
}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Jarak garis lurus (great-circle) dalam kilometer."""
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


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class ETARegistry:
    """Menjaga model aktif, manifest, checksum, dan mendukung hot-reload aman."""

    def __init__(self, manifest_path: Path | None = None):
        self._lock = threading.RLock()
        self.manifest_path = Path(manifest_path) if manifest_path else DEFAULT_MANIFEST_PATH
        self.model: Any = None
        self.manifest: dict[str, Any] = {}
        self.load_error: str | None = None
        self.reload()

    def reload(self, manifest_path: Path | None = None) -> bool:
        with self._lock:
            target_manifest = Path(manifest_path) if manifest_path else self.manifest_path
            self.manifest_path = target_manifest
            self.model = None
            self.manifest = {}
            self.load_error = None

            if not target_manifest.exists():
                self.load_error = "model_manifest_missing"
                return False

            try:
                with target_manifest.open("r", encoding="utf-8") as f:
                    manifest = json.load(f)
            except Exception as exc:
                logger.warning("Gagal membaca manifest ETA: %s", exc)
                self.load_error = "model_manifest_invalid"
                return False

            features = manifest.get("features")
            if features != EXPECTED_FEATURES:
                logger.warning("Skema fitur manifest ETA tidak cocok: %s", features)
                self.manifest = manifest
                self.load_error = "model_schema_mismatch"
                return False

            artifact_rel = manifest.get("artifact_path")
            if not artifact_rel:
                self.manifest = manifest
                self.load_error = "model_artifact_missing"
                return False

            artifact_path = Path(artifact_rel)
            if not artifact_path.is_absolute():
                artifact_path = target_manifest.parent / artifact_path

            if not artifact_path.exists():
                logger.warning("File artefak model ETA tidak ditemukan: %s", artifact_path)
                self.manifest = manifest
                self.load_error = "model_artifact_missing"
                return False

            expected_sha = manifest.get("sha256")
            if expected_sha and _sha256_file(artifact_path) != expected_sha:
                logger.error("Checksum artefak ETA tidak cocok: %s", artifact_path)
                self.manifest = manifest
                self.load_error = "model_checksum_mismatch"
                return False

            if joblib is None or np is None:
                self.manifest = manifest
                self.load_error = "ml_runtime_unavailable"
                return False

            try:
                loaded = joblib.load(artifact_path)
                # Sanity probe sebelum melayani request
                probe = np.array([[8.0, 2.0, 300.0, 24.0, 30.0, 28.0, 9.0, 0.0, 1.0]], dtype=np.float32)
                out = loaded.predict(probe)
                if not np.all(np.isfinite(out)):
                    raise ValueError("Model mengembalikan non-finite saat startup probe")
            except Exception as exc:
                logger.error("Gagal memuat model ETA: %s", exc)
                self.manifest = manifest
                self.load_error = "model_load_failed"
                return False

            self.model = loaded
            self.manifest = manifest
            self.load_error = None
            logger.info(
                "Model ETA aktif dimuat: %s (%s)",
                manifest.get("model_version"),
                artifact_path.name,
            )
            return True

    def status_snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "loaded": self.model is not None,
                "load_error": self.load_error,
                "model_version": self.manifest.get("model_version"),
                "local_lampung_calibrated": bool(self.manifest.get("local_lampung_calibrated", False)),
                "local_trips_count": int(self.manifest.get("local_trips_count", 0)),
                "calibration": {**DEFAULT_CALIBRATION, **(self.manifest.get("lampung_calibration") or {})},
            }

    def predict_seconds(self, features: list[float]) -> tuple[float | None, dict[str, Any]]:
        with self._lock:
            info = {
                "loaded": self.model is not None,
                "load_error": self.load_error,
                "model_version": self.manifest.get("model_version"),
                "local_lampung_calibrated": bool(self.manifest.get("local_lampung_calibrated", False)),
                "calibration": {**DEFAULT_CALIBRATION, **(self.manifest.get("lampung_calibration") or {})},
            }
            if self.model is None or np is None:
                return None, info
            arr = np.array([features], dtype=np.float32)
            pred = float(self.model.predict(arr)[0])
            if not math.isfinite(pred):
                return None, info
            return max(0.0, pred), info


_registry: ETARegistry | None = None
_registry_lock = threading.Lock()


def get_eta_registry() -> ETARegistry:
    global _registry
    with _registry_lock:
        if _registry is None:
            _registry = ETARegistry()
        return _registry


def parse_iso_utc(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    return None


def compute_dynamic_features(
    *,
    location: dict[str, Any],
    target: dict[str, Any],
    started_at: datetime | None,
    gps_history: list[dict[str, Any]],
) -> tuple[list[float], dict[str, float]]:
    """Hitung tepat 9 fitur universal dari riwayat GPS & posisi terkini."""
    cur_lat = float(location["latitude"])
    cur_lon = float(location["longitude"])
    tgt_lat = float(target["latitude"])
    tgt_lon = float(target["longitude"])

    rem_m = target.get("remaining_straight_line_m")
    remaining_km = (
        max(0.0, float(rem_m) / 1000.0)
        if rem_m is not None
        else haversine_km(cur_lat, cur_lon, tgt_lat, tgt_lon)
    )

    traveled_km = 0.0
    segment_speeds: list[float] = []
    if len(gps_history) >= 2:
        for i in range(len(gps_history) - 1):
            p1, p2 = gps_history[i], gps_history[i + 1]
            dist_km = haversine_km(
                float(p1["latitude"]),
                float(p1["longitude"]),
                float(p2["latitude"]),
                float(p2["longitude"]),
            )
            traveled_km += dist_km
            dt_sec = (p2["observed_at"] - p1["observed_at"]).total_seconds()
            if dt_sec > 0:
                seg_spd = dist_km / (dt_sec / 3600.0)
                if 0.0 <= seg_spd <= 160.0:
                    segment_speeds.append(seg_spd)

    observed_dt = parse_iso_utc(location.get("observed_at"))
    start_dt = parse_iso_utc(started_at) or observed_dt

    elapsed_sec = 0.0
    if observed_dt and start_dt:
        elapsed_sec = max(0.0, (observed_dt - start_dt).total_seconds())

    avg_speed_kmh = (traveled_km / (elapsed_sec / 3600.0)) if elapsed_sec >= 5.0 and traveled_km > 0 else 0.0
    reported_speed = location.get("speed_kmh")
    reported_speed_f = max(0.0, float(reported_speed)) if reported_speed is not None else 0.0

    recent_speed_kmh = reported_speed_f if reported_speed is not None else (
        segment_speeds[-1] if segment_speeds else avg_speed_kmh
    )
    if segment_speeds:
        recent_avg_3 = sum(segment_speeds[-3:]) / len(segment_speeds[-3:])
        if reported_speed is not None and len(segment_speeds) < 3:
            recent_avg_3 = (recent_avg_3 + reported_speed_f) / 2.0
    else:
        recent_avg_3 = recent_speed_kmh

    ref_local = (start_dt or datetime.now(timezone.utc)).astimezone(WIB)
    features = [
        float(remaining_km),
        float(traveled_km),
        float(elapsed_sec),
        float(avg_speed_kmh),
        float(recent_speed_kmh),
        float(recent_avg_3),
        float(ref_local.hour),
        float(ref_local.minute),
        float(ref_local.weekday()),
    ]
    summary = {
        "remaining_km": remaining_km,
        "traveled_km": traveled_km,
        "elapsed_sec": elapsed_sec,
        "avg_speed_kmh": avg_speed_kmh,
        "recent_speed_kmh": recent_speed_kmh,
        "recent_avg_3_kmh": recent_avg_3,
    }
    return features, summary


def unavailable_eta(
    reason: str,
    *,
    include_internal: bool = False,
    source_message_id: str | None = None,
) -> dict[str, Any]:
    res: dict[str, Any] = {
        "status": "unavailable",
        "predicted_arrival_at": None,
        "predicted_duration_seconds": None,
        "generated_at": None,
        "method": None,
        "model_version": None,
        "reason": reason,
    }
    if include_internal:
        res["source_message_id"] = source_message_id
    return res


def predict_target_eta(
    *,
    trip: dict[str, Any],
    target: dict[str, Any],
    location: dict[str, Any],
    gps_history: list[dict[str, Any]],
    include_internal: bool = False,
    registry: ETARegistry | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Hitung ETA satu target dengan validasi status trip, usia GPS, dan fallback koridor."""
    current_now = now or datetime.now(timezone.utc)
    source_msg_id = location.get("source_message_id") if include_internal else None

    if trip.get("status") != "active":
        return unavailable_eta("trip_not_active", include_internal=include_internal, source_message_id=source_msg_id)

    seq = int(target.get("sequence_no", 0))
    if (seq == 1 and trip.get("arrived_hajimena_at") is not None) or trip.get("ended_at") is not None:
        return unavailable_eta("target_already_reached", include_internal=include_internal, source_message_id=source_msg_id)

    loc_status = location.get("location_status")
    if loc_status == "no_location" or location.get("latitude") is None or location.get("longitude") is None:
        return unavailable_eta("no_valid_gps", include_internal=include_internal, source_message_id=source_msg_id)
    if loc_status == "invalid_timestamp":
        return unavailable_eta("invalid_gps_timestamp", include_internal=include_internal, source_message_id=source_msg_id)
    if loc_status == "no_update":
        return unavailable_eta("gps_no_update", include_internal=include_internal, source_message_id=source_msg_id)
    if loc_status != "fresh":
        return unavailable_eta("gps_data_stale", include_internal=include_internal, source_message_id=source_msg_id)

    observed_dt = parse_iso_utc(location.get("observed_at"))
    if observed_dt is None:
        return unavailable_eta("invalid_gps_timestamp", include_internal=include_internal, source_message_id=source_msg_id)

    started_dt = parse_iso_utc(trip.get("started_at"))
    features, summary = compute_dynamic_features(
        location=location,
        target=target,
        started_at=started_dt,
        gps_history=gps_history,
    )

    reg = registry or get_eta_registry()
    ml_pred_sec, model_info = reg.predict_seconds(features)
    cal = model_info["calibration"]

    rem_km = summary["remaining_km"]
    detour = float(cal.get("detour_factor", 1.25))
    road_km = rem_km * detour

    default_spd = float(cal.get("hajimena_speed_kmh", 36.0) if seq == 1 else cal.get("kotabumi_speed_kmh", 45.0))
    # Kecepatan representatif untuk fallback bila kendaraan sedang melaju wajar atau berhenti sesaat
    if summary["recent_avg_3_kmh"] >= 8.0:
        rep_speed = max(15.0, min(85.0, summary["recent_avg_3_kmh"]))
        speed_note = None
    elif summary["avg_speed_kmh"] >= 8.0:
        rep_speed = max(15.0, min(85.0, summary["avg_speed_kmh"]))
        speed_note = None
    else:
        rep_speed = default_spd
        speed_note = "vehicle_stationary_corridor_speed"

    fallback_sec = max(0.0, (road_km / rep_speed) * 3600.0) if rem_km > 0.05 else 0.0

    # Batas kewajaran koridor Lampung (kecepatan efektif 12 - 95 km/jam pada jarak jalan)
    min_plausible_sec = (road_km / 95.0) * 3600.0 if road_km > 0.1 else 0.0
    max_plausible_sec = max(300.0, (road_km / 12.0) * 3600.0)

    is_calibrated = bool(model_info.get("local_lampung_calibrated"))
    model_version = model_info.get("model_version")

    if ml_pred_sec is not None:
        in_plausible_range = min_plausible_sec <= ml_pred_sec <= max_plausible_sec
        if is_calibrated and in_plausible_range:
            raw_duration_sec = ml_pred_sec
            status = "predicted"
            method = "ml_calibrated_local"
            reason = speed_note
        elif not is_calibrated and in_plausible_range and rem_km <= 15.0:
            raw_duration_sec = ml_pred_sec
            status = "predicted"
            method = "ml_random_forest"
            reason = speed_note or "base_model_short_range"
        else:
            raw_duration_sec = fallback_sec
            status = "fallback"
            method = "fallback_corridor_speed"
            reason = speed_note or "awaiting_local_lampung_calibration"
    else:
        raw_duration_sec = fallback_sec
        status = "fallback"
        method = "fallback_corridor_speed"
        reason = model_info.get("load_error") or "model_unavailable_fallback"

    raw_duration_int = max(0, int(round(raw_duration_sec)))
    arrival_dt = observed_dt + timedelta(seconds=raw_duration_int)
    remaining_from_now = max(0, int(round((arrival_dt - current_now).total_seconds())))

    res: dict[str, Any] = {
        "status": status,
        "predicted_arrival_at": arrival_dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "predicted_duration_seconds": remaining_from_now,
        "generated_at": current_now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "method": method,
        "model_version": model_version,
        "reason": reason,
    }
    if include_internal:
        res["source_message_id"] = source_msg_id
    return res
