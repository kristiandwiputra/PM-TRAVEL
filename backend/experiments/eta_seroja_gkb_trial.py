"""Exploratory RF/GBR ETA for six manually timed Seroja/GKB runs.

Reads GPS from PostgreSQL and saves local experimental models. Does not change
the database or the application's Hajimena/Kotabumi targets.
Times below come from screenshot log lines captured at physical start/finish
according to the user. They are provisional labels because MQTT receipt may lag.
"""

from __future__ import annotations

from datetime import datetime
from math import asin, cos, radians, sin, sqrt
from pathlib import Path
from statistics import mean, median
import sys

import joblib
import sklearn
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from database import engine  # noqa: E402

DEVICE_ID = "PMT-001"
# Approximate coordinates from field GPS; verify these physical endpoints.
SEROJA = (-5.35610, 105.23175)
GKB = (-5.35510, 105.22875)

# Each tuple: run ID, direction, actual start, actual finish, target.
RUNS = (
    ("1.1", "Seroja -> GKB", "17:35:32", "17:37:43", GKB),
    ("1.2", "GKB -> Seroja", "17:39:03", "17:41:04", SEROJA),
    ("2.1", "Seroja -> GKB", "17:45:02", "17:47:23", GKB),
    ("2.2", "GKB -> Seroja", "17:52:03", "17:54:43", SEROJA),
    ("3.1", "Seroja -> GKB", "17:56:03", "17:58:25", GKB),
    ("3.2", "GKB -> Seroja", "18:00:03", "18:02:12", SEROJA),
)


def local_time(clock: str) -> datetime:
    return datetime.fromisoformat(f"2026-12-07T{clock}+07:00")


def distance_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1 = map(radians, a)
    lat2, lon2 = map(radians, b)
    h = sin((lat2 - lat1) / 2) ** 2 + (
        cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * 6_371_000 * asin(sqrt(h))


def load_samples() -> dict[str, list[tuple[float, float, float]]]:
    """Return (distance metres, elapsed seconds, actual seconds left)."""
    result = {}
    with engine.connect() as conn:
        for name, _, start, finish, target in RUNS:
            end_at = local_time(finish)
            rows = conn.execute(text("""
                SELECT observed_at, latitude, longitude
                FROM gps_positions
                WHERE device_id = :device_id
                  AND observed_at >= :start_at AND observed_at < :finish_at
                  AND gps_valid = TRUE
                  AND latitude IS NOT NULL AND longitude IS NOT NULL
                ORDER BY observed_at, id
            """), {"device_id": DEVICE_ID, "start_at": local_time(start),
                   "finish_at": end_at}).mappings().all()
            result[name] = [
                (distance_m((row["latitude"], row["longitude"]), target),
                 (row["observed_at"] - local_time(start)).total_seconds(),
                 (end_at - row["observed_at"]).total_seconds())
                for row in rows
            ]
    return result


def build_models():
    # Fixed settings: no tuning against held-out runs.
    return {
        "random_forest": RandomForestRegressor(
            n_estimators=100, max_depth=3, min_samples_leaf=2,
            random_state=42, n_jobs=1,
        ),
        "gradient_boosting": GradientBoostingRegressor(
            n_estimators=60, learning_rate=0.05, max_depth=2,
            min_samples_leaf=2, random_state=42,
        ),
    }


def main() -> None:
    samples = load_samples()
    print("Exploratory ETA only; not the official Hajimena/Kotabumi model.")
    print("Run | Direction | Valid GPS | Duration (s)")
    for name, direction, start, finish, _ in RUNS:
        print(f"{name:3} | {direction:13} | {len(samples[name]):9} | "
              f"{(local_time(finish)-local_time(start)).total_seconds():.0f}")
    print("\nLeave-one-run-out MAE in seconds (equal weight per held-out run)")
    output_dir = Path(__file__).with_name("models")
    output_dir.mkdir(exist_ok=True)
    for direction in ("Seroja -> GKB", "GKB -> Seroja"):
        runs = [item for item in RUNS if item[1] == direction]
        errors = {"baseline": [], "random_forest": [], "gradient_boosting": []}
        for held_out in runs:
            name = held_out[0]
            train_runs = [item for item in runs if item[0] != name]
            train = [p for item in train_runs for p in samples[item[0]]]
            test = samples[name]
            if len(train) < 2 or not test:
                raise RuntimeError(f"Insufficient valid GPS for {name}")
            typical_duration = median(
                (local_time(item[3]) - local_time(item[2])).total_seconds()
                for item in train_runs
            )
            route_distance = distance_m(SEROJA, GKB)
            baseline_mae = mean(
                abs(typical_duration * distance / route_distance - actual)
                for distance, _, actual in test
            )
            errors["baseline"].append(baseline_mae)
            features_train = [[distance, elapsed] for distance, elapsed, _ in train]
            labels_train = [remaining for _, _, remaining in train]
            features_test = [[distance, elapsed] for distance, elapsed, _ in test]
            labels_test = [remaining for _, _, remaining in test]
            fold_scores = {"baseline": baseline_mae}
            for model_name, model in build_models().items():
                model.fit(features_train, labels_train)
                predictions = model.predict(features_test)
                mae = mean(
                    abs(max(0.0, float(predicted)) - actual)
                    for predicted, actual in zip(predictions, labels_test)
                )
                errors[model_name].append(mae)
                fold_scores[model_name] = mae
            print(f"{name}: " + ", ".join(
                f"{model_name}={score:.1f}"
                for model_name, score in fold_scores.items()
            ) + f", GPS={len(test)}")
        print(f"{direction}: " + ", ".join(
            f"{model_name}={mean(scores):.1f}"
            for model_name, scores in errors.items()
        ))

        # Fit both experimental candidates on all available runs in this
        # direction. The cross-validation scores above are NOT a final test.
        full = [point for item in runs for point in samples[item[0]]]
        features = [[distance, elapsed] for distance, elapsed, _ in full]
        labels = [remaining for _, _, remaining in full]
        slug = "seroja_to_gkb" if direction == "Seroja -> GKB" else "gkb_to_seroja"
        for model_name, model in build_models().items():
            model.fit(features, labels)
            artifact = {
                "model": model,
                "direction": direction,
                "target_lat_lon": GKB if slug == "seroja_to_gkb" else SEROJA,
                "features": ("distance_to_target_m", "elapsed_since_start_s"),
                "training_runs": tuple(item[0] for item in runs),
                "label_source": "screenshot log times at reported physical start/finish",
                "sklearn_version": sklearn.__version__,
                "exploratory_only": True,
            }
            joblib.dump(artifact, output_dir / f"{slug}_{model_name}.joblib")
    print(f"\nSaved 4 exploratory models in {output_dir}")


if __name__ == "__main__":
    main()
