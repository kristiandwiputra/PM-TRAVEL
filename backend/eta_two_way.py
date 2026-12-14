"""Frozen, direction-specific ETA inference. No fitting or database writes."""
from __future__ import annotations

import hashlib
import math
import statistics
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import joblib
import numpy as np

FEATURES = ("latitude", "longitude", "speed_kmh", "distance_to_destination_m",
            "elapsed_seconds", "hour_of_day", "rolling_avg_speed", "cumulative_distance_m")
DESTINATIONS = {"H_to_TK": (-5.4092744, 105.2577497), "TK_to_H": (-5.3619361, 105.2253941)}
MODEL_DIR = Path(__file__).resolve().parent / "experiments/eta_hajimena_tanjungkarang_training/outputs/models"
WIB = ZoneInfo("Asia/Jakarta")


def distance_m(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 2 * 6371000 * math.asin(math.sqrt(h))


@lru_cache(maxsize=1)
def models():
    loaded = {}
    for direction, variant in (("H_to_TK", "base_H_to_TK"), ("TK_to_H", "base_TK_to_H")):
        path = MODEL_DIR / f"{variant}_random_forest_refit.joblib"
        artifact = joblib.load(path)
        meta = artifact["metadata"]
        if (meta["variant"] != variant or meta["algorithm"] != "random_forest"
                or tuple(meta["features_in_order"]) != FEATURES
                or meta["artifact_type"] != "refit_all_eligible_runs_not_a_cv_fold"):
            raise ValueError(f"ETA artifact contract mismatch: {path.name}")
        loaded[direction] = (artifact["estimator"], meta, hashlib.sha256(path.read_bytes()).hexdigest()[:12])
    return loaded


def _aware(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("ETA timestamp must be timezone-aware")
    return value.astimezone(timezone.utc)


def features_for(history, started_at, direction):
    """Receipt-ordered fixes belonging to one trip, ending at current fix."""
    if direction not in DESTINATIONS or not history:
        raise ValueError("Unsupported direction or empty history")
    started = _aware(started_at)
    current = history[-1]
    current_observed = _aware(current['observed_at'])
    current_second = _aware(current.get('received_at', current['observed_at'])).replace(microsecond=0)
    seen = []
    walked = 0.0
    buckets = {}
    for row in history[:-1]:
        received_second = _aware(row.get('received_at', row['observed_at'])).replace(microsecond=0)
        if received_second < current_second:
            buckets.setdefault(received_second, []).append(row)
    for second in sorted(buckets):
        for row in sorted(buckets[second], key=lambda r: _aware(r['observed_at'])):
            observed = _aware(row['observed_at'])
            if observed < started or observed > current_observed or (seen and observed < seen[-1][0]):
                continue
            point = (float(row['latitude']), float(row['longitude']))
            speed = float(row['speed_kmh'])
            if not all(map(math.isfinite, (*point, speed))) or speed < 0:
                continue
            if seen:
                walked += distance_m(seen[-1][1], point)
            seen.append((observed, point, speed))
    point = (float(current['latitude']), float(current['longitude']))
    speed = float(current['speed_kmh'])
    if (current_observed < started or (seen and current_observed < seen[-1][0])
            or not all(map(math.isfinite, (*point, speed))) or speed < 0):
        raise ValueError('Current GPS invalid or older than known history')
    previous = [item[2] for item in seen[-5:]]
    cumulative = walked + (distance_m(seen[-1][1], point) if seen else 0.0)
    local = current_observed.astimezone(WIB)
    return [point[0], point[1], speed,
            round(distance_m(point, DESTINATIONS[direction]), 3),
            (current_observed-started).total_seconds(),
            round(local.hour + local.minute/60 + local.second/3600, 6),
            round(statistics.mean((*previous, speed)), 3), round(cumulative, 3)]


def predict(history, started_at, direction, now=None):
    now = _aware(now or datetime.now(timezone.utc))
    latest = history[-1]
    observed = _aware(latest["observed_at"])
    age = max(0.0, (now-observed).total_seconds())
    values = features_for(history, started_at, direction)
    model, meta, version = models()[direction]
    predicted_observed = max(0.0, float(model.predict(np.asarray([values], dtype=float))[0]))
    remaining = max(0.0, predicted_observed-age)
    return {"features": values, "predicted_remaining_seconds": round(remaining, 1),
            "estimated_arrival_time": (now + timedelta(seconds=remaining)).isoformat(),
            "gps_age_seconds": round(age, 1), "model_name": "RandomForestRegressor",
            "model_version": f"{meta['variant']}-{version}"}
