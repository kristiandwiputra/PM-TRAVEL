"""Read-only independent ETA test on the 14 Dec 2026 journeys.

The trusted local Joblib artifacts are loaded, never fitted or overwritten.
Only files inside this independent experiment directory are written.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import statistics
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

import sys

ROOT = Path(__file__).resolve().parent
EXPERIMENTS = ROOT.parent
sys.path.insert(0, str(EXPERIMENTS))
import eta_hajimena_tanjungkarang_preprocess as prior  # noqa: E402

RAW = ROOT / "gps_raw_context_2026-12-14.csv"
OLD = EXPERIMENTS / "eta_hajimena_tanjungkarang_training" / "outputs"
MODELS = OLD / "models"
FIGURES = ROOT / "figures"
WIB = timezone(timedelta(hours=7))
UTC = timezone.utc
RUNS = {
    "2026-12-14_H_to_TK": {
        "direction": prior.H_TO_TK, "variant": "base_H_to_TK",
        "start": datetime(2026, 12, 14, 1, 51, tzinfo=WIB),
        "finish": datetime(2026, 12, 14, 2, 5, tzinfo=WIB),
        "status": "conditional_incomplete_arrival_and_gps_gap",
    },
    "2026-12-14_TK_to_H": {
        "direction": prior.TK_TO_H, "variant": "base_TK_to_H",
        "start": datetime(2026, 12, 14, 2, 11, tzinfo=WIB),
        "finish": datetime(2026, 12, 14, 2, 26, tzinfo=WIB),
        "status": "primary_minute_precision_arrival",
    },
}
MODELS_SPEC = ("median_duration_baseline", "random_forest", "gradient_boosting")
FEATURES = prior.FEATURES
PRED_FIELDS = (
    "run_id", "status", "direction", "model", "message_id", "observed_wib",
    "available_at_wib", "position_age_seconds", "phase", "elapsed_seconds",
    "actual_observed_seconds", "predicted_observed_seconds", "error_observed_seconds",
    "actual_live_seconds", "predicted_live_seconds", "error_live_seconds",
    "predicted_arrival_observed_wib", "predicted_arrival_live_wib",
)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, object]], fields: list[str] | tuple[str, ...]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def raw_datetime(value: str) -> datetime:
    result = datetime.fromisoformat(value)
    if result.tzinfo is None:
        raise ValueError(f"Naive database timestamp: {value}")
    return result.astimezone(WIB)


def load_raw() -> list[dict[str, object]]:
    rows = read_csv(RAW)
    required = {"message_id", "boot_id", "sequence_id", "observed_at", "received_at",
                "latitude", "longitude", "speed_kmh", "gps_valid", "satellites", "hdop"}
    if not rows or not required.issubset(rows[0]):
        raise ValueError("Raw export missing required columns")
    result: list[dict[str, object]] = []
    for row in rows:
        parsed: dict[str, object] = dict(row)
        parsed["observed"] = raw_datetime(row["observed_at"])
        parsed["received"] = raw_datetime(row["received_at"])
        for field in ("latitude", "longitude", "speed_kmh"):
            parsed[field] = float(row[field]) if row[field] else float("nan")
        parsed["sequence_id"] = int(row["sequence_id"])
        parsed["gps_valid"] = row["gps_valid"].lower() in {"t", "true", "1"}
        result.append(parsed)
    return result


def run_rows(raw: list[dict[str, object]], run: dict[str, object], after_seconds: int = 0) -> list[dict[str, object]]:
    start, finish = run["start"], run["finish"]
    assert isinstance(start, datetime) and isinstance(finish, datetime)
    return sorted((r for r in raw if start <= r["observed"] < finish + timedelta(seconds=after_seconds)),
                  key=lambda r: (r["observed"], r["sequence_id"]))


def validate(raw: list[dict[str, object]]) -> tuple[list[dict[str, object]], dict[str, list[dict[str, object]]]]:
    summary: list[dict[str, object]] = []
    selected: dict[str, list[dict[str, object]]] = {}
    original_rows = read_csv(RAW)
    original_by_id = {row["message_id"]: row for row in original_rows}
    for run_id, run in RUNS.items():
        rows = run_rows(raw, run)
        context = run_rows(raw, run, after_seconds=60)
        if not rows:
            raise ValueError(f"No GPS for {run_id}")
        selected[run_id] = rows
        write_csv(ROOT / f"raw_{run_id}.csv",
                  [original_by_id[str(row["message_id"])] for row in context],
                  list(original_rows[0]))
        start, finish = run["start"], run["finish"]
        assert isinstance(start, datetime) and isinstance(finish, datetime)
        destination = prior.DESTINATIONS[run["direction"]][1]
        origin = prior.HAJIMENA if run["direction"] == prior.H_TO_TK else prior.TANJUNG_KARANG
        gaps = [(b["observed"] - a["observed"]).total_seconds() for a, b in zip(rows, rows[1:])]
        seq_missing = 0
        out_of_order = 0
        by_boot: dict[str, list[int]] = defaultdict(list)
        for r in rows:
            by_boot[str(r["boot_id"])].append(int(r["sequence_id"]))
        for seqs in by_boot.values():
            seqs.sort()
            seq_missing += sum(max(0, b - a - 1) for a, b in zip(seqs, seqs[1:]))
            out_of_order += sum(b <= a for a, b in zip(seqs, seqs[1:]))
        lags = [(r["received"] - r["observed"]).total_seconds() for r in rows]
        coord_bad = sum(not (-90 <= r["latitude"] <= 90 and -180 <= r["longitude"] <= 180)
                        or not (math.isfinite(r["latitude"]) and math.isfinite(r["longitude"])) for r in rows)
        speeds_bad = sum(not math.isfinite(r["speed_kmh"]) or r["speed_kmh"] < 0 or r["speed_kmh"] > 120 for r in rows)
        later = [r for r in context if r["observed"] >= finish]
        reference_reached = any(prior.distance_m((r["latitude"], r["longitude"]), destination) <= 100
                                for r in later if r["observed"] < finish + timedelta(seconds=60))
        summary.append({
            "run_id": run_id, "direction": run["direction"], "status": run["status"],
            "manual_start_wib": start.isoformat(), "manual_finish_wib": finish.isoformat(),
            "duration_minutes": (finish - start).total_seconds() / 60,
            "gps_points_nominal": len(rows), "expected_points_at_10s": int((finish - start).total_seconds() / 10),
            "first_observed_wib": rows[0]["observed"].isoformat(),
            "last_observed_wib": rows[-1]["observed"].isoformat(),
            "first_origin_distance_m": round(prior.distance_m((rows[0]["latitude"], rows[0]["longitude"]), origin), 1),
            "last_destination_distance_m": round(prior.distance_m((rows[-1]["latitude"], rows[-1]["longitude"]), destination), 1),
            "reference_reached_in_finish_minute": reference_reached,
            "max_observed_gap_seconds": max(gaps, default=0),
            "gaps_over_20_seconds": sum(g > 20 for g in gaps),
            "boot_ids": len(by_boot), "boot_id_list": "|".join(by_boot),
            "sequence_missing_within_boot": seq_missing, "sequence_duplicates_within_boot": out_of_order,
            "message_id_duplicates": len(rows) - len({str(r["message_id"]) for r in rows}),
            "invalid_gps": sum(not r["gps_valid"] for r in rows),
            "invalid_coordinates": coord_bad, "implausible_speed_over_120": speeds_bad,
            "max_speed_kmh": round(max(r["speed_kmh"] for r in rows), 1),
            "median_receive_lag_seconds": round(statistics.median(lags), 1),
            "max_receive_lag_seconds": round(max(lags), 1),
            "lag_over_30_seconds": sum(lag > 30 for lag in lags),
            "lag_over_60_seconds": sum(lag > 60 for lag in lags),
            "received_after_nominal_finish": sum(r["received"] >= finish for r in rows),
            "observed_in_finish_minute_after_nominal_finish": len(later),
        })
    write_csv(ROOT / "validation_summary.csv", summary, list(summary[0]))
    return summary, selected


def make_snapshots(selected: dict[str, list[dict[str, object]]]) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    snapshots: list[dict[str, object]] = []
    diagnostics: list[dict[str, object]] = []
    for run_id, rows in selected.items():
        run = RUNS[run_id]
        start, finish = run["start"], run["finish"]
        assert isinstance(start, datetime) and isinstance(finish, datetime)
        buckets: dict[datetime, list[dict[str, object]]] = defaultdict(list)
        for row in rows:
            buckets[row["received"].replace(microsecond=0)].append(row)
        seen: list[tuple[datetime, tuple[float, float], float]] = []
        walked = 0.0
        skipped_finish = skipped_stale = 0
        for available_second in sorted(buckets):
            bucket = sorted(buckets[available_second], key=lambda r: r["observed"])
            eligible: list[tuple[datetime, tuple[float, float], float]] = []
            for row in bucket:
                observed, received = row["observed"], row["received"]
                if received >= finish:
                    skipped_finish += 1
                    continue
                if seen and observed < seen[-1][0]:
                    skipped_stale += 1
                    continue
                point = (float(row["latitude"]), float(row["longitude"]))
                speed = float(row["speed_kmh"])
                target = prior.DESTINATIONS[run["direction"]][1]
                previous = [item[2] for item in seen[-(prior.ROLLING_WINDOW - 1):]]
                cumulative = walked + (prior.distance_m(seen[-1][1], point) if seen else 0)
                elapsed = (observed - start).total_seconds()
                remaining = (finish - observed).total_seconds()
                if elapsed < 0 or remaining <= 0:
                    raise ValueError("Invalid label window")
                snap: dict[str, object] = {
                    "run_id": run_id, "direction": run["direction"], "status": run["status"],
                    "message_id": row["message_id"], "observed_wib": observed.isoformat(),
                    "available_at_wib": received.isoformat(),
                    "position_age_seconds": max(0.0, (received - observed).total_seconds()),
                    "latitude": point[0], "longitude": point[1], "speed_kmh": speed,
                    "distance_to_destination_m": round(prior.distance_m(point, target), 3),
                    "elapsed_seconds": elapsed,
                    "hour_of_day": round(observed.hour + observed.minute / 60 + observed.second / 3600, 6),
                    "rolling_avg_speed": round(statistics.mean((*previous, speed)), 3),
                    "cumulative_distance_m": round(cumulative, 3),
                    "remaining_time_seconds": remaining,
                }
                snapshots.append(snap)
                eligible.append((observed, point, speed))
            # Preserve the old preprocessing rule: same receipt second does not
            # contribute to another snapshot in that same second.
            for observed, point, speed in sorted(eligible):
                if seen and observed < seen[-1][0]:
                    continue
                if seen:
                    walked += prior.distance_m(seen[-1][1], point)
                seen.append((observed, point, speed))
        diagnostics.append({"run_id": run_id, "raw_nominal_points": len(rows),
                            "usable_before_finish": sum(s["run_id"] == run_id for s in snapshots),
                            "received_after_finish": skipped_finish, "stale_out_of_order": skipped_stale})
    write_csv(ROOT / "features.csv", snapshots, list(snapshots[0]))
    write_csv(ROOT / "preprocessing_diagnostics.csv", diagnostics, list(diagnostics[0]))
    return snapshots, diagnostics


def baseline_durations() -> dict[str, float]:
    result: dict[str, float] = {}
    for variant in ("base_H_to_TK", "base_TK_to_H"):
        rows = read_csv(EXPERIMENTS / "eta_preprocessed" / f"{variant}.csv")
        by_run: dict[str, float] = {}
        for row in rows:
            duration = float(row["elapsed_seconds"]) + float(row["remaining_time_seconds"])
            old = by_run.setdefault(row["run_id"], duration)
            if not math.isclose(old, duration, abs_tol=0.001):
                raise ValueError("Inconsistent old training duration")
        result[variant] = float(statistics.median(by_run.values()))
    return result


def load_models() -> tuple[dict[tuple[str, str], object], dict[str, str]]:
    models: dict[tuple[str, str], object] = {}
    hashes: dict[str, str] = {}
    for variant in ("base_H_to_TK", "base_TK_to_H"):
        source = EXPERIMENTS / "eta_preprocessed" / f"{variant}.csv"
        source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
        for name in ("random_forest", "gradient_boosting"):
            path = MODELS / f"{variant}_{name}_refit.joblib"
            hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
            obj = joblib.load(path)
            meta = obj["metadata"]
            if (meta["variant"] != variant or meta["algorithm"] != name
                    or tuple(meta["features_in_order"]) != FEATURES
                    or meta["source_preprocessed_sha256"] != source_hash
                    or meta["artifact_type"] != "refit_all_eligible_runs_not_a_cv_fold"):
                raise ValueError(f"Model metadata mismatch: {path.name}")
            models[(variant, name)] = obj["estimator"]
    return models, hashes


def predict(snapshots: list[dict[str, object]]) -> list[dict[str, object]]:
    models, model_hashes = load_models()
    baselines = baseline_durations()
    (ROOT / "model_hashes.json").write_text(json.dumps(model_hashes, indent=2), encoding="utf-8")
    (ROOT / "baseline_training_durations.json").write_text(json.dumps(baselines, indent=2), encoding="utf-8")
    predictions: list[dict[str, object]] = []
    for snap in snapshots:
        run_id = str(snap["run_id"])
        variant = str(RUNS[run_id]["variant"])
        feature_values = np.asarray([[float(snap[f]) for f in FEATURES]], dtype=float)
        if not np.isfinite(feature_values).all():
            raise ValueError(f"Non-finite feature for {snap['message_id']}")
        observed = datetime.fromisoformat(str(snap["observed_wib"]))
        received = datetime.fromisoformat(str(snap["available_at_wib"]))
        finish = RUNS[run_id]["finish"]
        assert isinstance(finish, datetime)
        actual_observed = float(snap["remaining_time_seconds"])
        age = float(snap["position_age_seconds"])
        actual_live = max(0.0, (finish - received).total_seconds())
        if received >= finish:
            raise AssertionError("Packet after arrival entered live evaluation")
        elapsed = float(snap["elapsed_seconds"])
        duration = (finish - RUNS[run_id]["start"]).total_seconds()
        phase = "awal" if elapsed / duration < 1 / 3 else "tengah" if elapsed / duration < 2 / 3 else "akhir"
        for name in MODELS_SPEC:
            if name == "median_duration_baseline":
                predicted = max(0.0, baselines[variant] - elapsed)
            else:
                predicted = max(0.0, float(models[(variant, name)].predict(feature_values)[0]))
            predicted_live = max(0.0, predicted - age)
            predictions.append({
                "run_id": run_id, "status": snap["status"], "direction": snap["direction"],
                "model": name, "message_id": snap["message_id"],
                "observed_wib": observed.isoformat(), "available_at_wib": received.isoformat(),
                "position_age_seconds": age, "phase": phase, "elapsed_seconds": elapsed,
                "actual_observed_seconds": actual_observed,
                "predicted_observed_seconds": predicted,
                "error_observed_seconds": predicted - actual_observed,
                "actual_live_seconds": actual_live, "predicted_live_seconds": predicted_live,
                "error_live_seconds": predicted_live - actual_live,
                "predicted_arrival_observed_wib": (observed + timedelta(seconds=predicted)).isoformat(),
                "predicted_arrival_live_wib": (received + timedelta(seconds=predicted_live)).isoformat(),
            })
    write_csv(ROOT / "predictions.csv", predictions, PRED_FIELDS)
    return predictions


def metrics(predictions: list[dict[str, object]]) -> list[dict[str, object]]:
    result: list[dict[str, object]] = []
    for run_id in RUNS:
        for name in MODELS_SPEC:
            rows = [p for p in predictions if p["run_id"] == run_id and p["model"] == name]
            for clock in ("observed", "live"):
                actual = np.asarray([float(p[f"actual_{clock}_seconds"]) for p in rows], dtype=float)
                pred = np.asarray([float(p[f"predicted_{clock}_seconds"]) for p in rows], dtype=float)
                errors = np.abs(pred - actual)
                eligible = actual >= 60.0  # Identical to the old accuracy_report.py.
                result.append({
                    "run_id": run_id, "status": RUNS[run_id]["status"],
                    "direction": RUNS[run_id]["direction"], "model": name, "clock": clock,
                    "samples": len(rows), "mae_seconds": float(mean_absolute_error(actual, pred)),
                    "mae_minutes": float(mean_absolute_error(actual, pred)) / 60,
                    "rmse_seconds": float(np.sqrt(mean_squared_error(actual, pred))),
                    "r2": float(r2_score(actual, pred)) if len(actual) > 1 and np.var(actual) > 0 else "",
                    "mape_percent": float(100 * np.mean(errors[eligible] / actual[eligible])) if eligible.any() else "",
                    "mape_eligible": int(eligible.sum()), "mape_excluded": int((~eligible).sum()),
                    **{f"within_{threshold}s_percent": float(100 * np.mean(errors <= threshold))
                       for threshold in (30, 60, 120, 180)},
                })
    write_csv(ROOT / "metrics.csv", result, list(result[0]))
    return result


def availability(selected: dict[str, list[dict[str, object]]]) -> list[dict[str, object]]:
    ticks: list[dict[str, object]] = []
    for run_id, rows in selected.items():
        start, finish = RUNS[run_id]["start"], RUNS[run_id]["finish"]
        assert isinstance(start, datetime) and isinstance(finish, datetime)
        received = sorted((r for r in rows if r["received"] < finish), key=lambda r: r["received"])
        for i in range(int((finish - start).total_seconds() // 10)):
            at = start + timedelta(seconds=10 * i)
            known = [r for r in received if r["received"] <= at and r["observed"] <= at]
            newest = max(known, key=lambda r: r["observed"]) if known else None
            age = (at - newest["observed"]).total_seconds() if newest else None
            ticks.append({"run_id": run_id, "tick_wib": at.isoformat(),
                          "has_packet": bool(newest), "gps_age_seconds": age if age is not None else "",
                          "fresh_within_30s": age is not None and age <= 30,
                          "latest_message_id": newest["message_id"] if newest else ""})
    write_csv(ROOT / "live_availability_10s.csv", ticks, list(ticks[0]))
    return ticks


def compare_old(metrics_rows: list[dict[str, object]]) -> list[dict[str, object]]:
    old = read_csv(OLD / "aggregate_metrics.csv")
    result: list[dict[str, object]] = []
    for row in metrics_rows:
        match = next(r for r in old if r["variant"] == RUNS[row["run_id"]]["variant"]
                     and r["direction"] == row["direction"] and r["model"] == row["model"]
                     and r["clock"] == row["clock"] and r["run_id"] == "ALL")
        result.append({"run_id": row["run_id"], "status": row["status"],
                       "direction": row["direction"], "clock": row["clock"], "model": row["model"],
                       "old_oof_equal_run_mae_seconds": float(match["equal_run_mae_seconds"]),
                       "old_oof_sample_mae_seconds": float(match["mae_seconds"]),
                       "new_independent_mae_seconds": row["mae_seconds"],
                       "new_minus_old_equal_run_mae_seconds": float(row["mae_seconds"]) - float(match["equal_run_mae_seconds"])})
    write_csv(ROOT / "old_vs_new_mae.csv", result, list(result[0]))
    return result


def figures(raw: list[dict[str, object]], predictions: list[dict[str, object]],
            metrics_rows: list[dict[str, object]], comparisons: list[dict[str, object]]) -> None:
    FIGURES.mkdir(exist_ok=True)
    colors = {"median_duration_baseline": "#6e8390", "random_forest": "#2375a6",
              "gradient_boosting": "#d9872a"}
    labels = {"median_duration_baseline": "Baseline", "random_forest": "Random Forest",
              "gradient_boosting": "Gradient Boosting"}
    plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white", "font.size": 9})

    fig, axes = plt.subplots(2, 1, figsize=(11, 8), sharex=False)
    for ax, run_id in zip(axes, RUNS, strict=True):
        base = [p for p in predictions if p["run_id"] == run_id and p["model"] == "median_duration_baseline"]
        x = [float(p["elapsed_seconds"]) / 60 for p in base]
        ax.plot(x, [float(p["actual_observed_seconds"]) / 60 for p in base], color="black", lw=2, label="Aktual")
        for name in MODELS_SPEC:
            part = [p for p in predictions if p["run_id"] == run_id and p["model"] == name]
            ax.plot(x, [float(p["predicted_observed_seconds"]) / 60 for p in part],
                    label=labels[name], color=colors[name], alpha=.9)
        ax.set(title=f"{RUNS[run_id]['direction']} ({'bersyarat' if 'conditional' in RUNS[run_id]['status'] else 'utama'})",
               xlabel="Menit sejak berangkat", ylabel="Sisa waktu (menit)")
        ax.grid(alpha=.2)
    axes[0].legend(ncol=4, fontsize=8)
    fig.suptitle("ETA pada paket yang tersedia sebelum finis (waktu GPS)")
    fig.tight_layout()
    fig.savefig(FIGURES / "01_eta_vs_aktual.png", dpi=220)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
    for ax, run_id in zip(axes, RUNS, strict=True):
        x = np.arange(4)
        for j, name in enumerate(MODELS_SPEC):
            row = next(r for r in metrics_rows if r["run_id"] == run_id and r["model"] == name and r["clock"] == "live")
            vals = [float(row[f"within_{t}s_percent"]) for t in (30, 60, 120, 180)]
            ax.bar(x + (j - 1) * .23, vals, width=.22, color=colors[name], label=labels[name])
        ax.set_xticks(x, ["30 dtk", "1 mnt", "2 mnt", "3 mnt"])
        ax.set_ylim(0, 100)
        ax.set(title=RUNS[run_id]["direction"], ylabel="Prediksi dalam toleransi (%)")
        ax.grid(axis="y", alpha=.2)
    axes[0].legend(fontsize=7)
    fig.suptitle("Ketepatan ETA waktu server (per paket tersedia)")
    fig.tight_layout()
    fig.savefig(FIGURES / "02_ketepatan_toleransi.png", dpi=220)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
    for ax, run_id in zip(axes, RUNS, strict=True):
        for j, clock in enumerate(("observed", "live")):
            values = [float(next(r for r in metrics_rows if r["run_id"] == run_id and r["model"] == name and r["clock"] == clock)["mae_seconds"])
                      for name in MODELS_SPEC]
            x = np.arange(3) + (j - .5) * .35
            ax.bar(x, values, width=.32, label="GPS" if clock == "observed" else "Server")
        ax.set_xticks(np.arange(3), ["Baseline", "RF", "GB"])
        ax.set(title=RUNS[run_id]["direction"], ylabel="MAE (detik)")
        ax.grid(axis="y", alpha=.2)
    axes[0].legend()
    fig.suptitle("MAE independent testing")
    fig.tight_layout()
    fig.savefig(FIGURES / "03_mae_metode.png", dpi=220)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
    for ax, run_id in zip(axes, RUNS, strict=True):
        part = [r for r in comparisons if r["run_id"] == run_id and r["clock"] == "live"]
        x = np.arange(3)
        ax.bar(x - .18, [float(next(r for r in part if r["model"] == name)["old_oof_equal_run_mae_seconds"])
                         for name in MODELS_SPEC], width=.35, label="OOF lama")
        ax.bar(x + .18, [float(next(r for r in part if r["model"] == name)["new_independent_mae_seconds"])
                         for name in MODELS_SPEC], width=.35, label="Uji baru")
        ax.set_xticks(x, ["Baseline", "RF", "GB"])
        ax.set(title=RUNS[run_id]["direction"], ylabel="MAE (detik)")
        ax.grid(axis="y", alpha=.2)
    axes[0].legend()
    fig.suptitle("OOF lama (rerata per perjalanan) vs uji independen baru (satu perjalanan)")
    fig.tight_layout()
    fig.savefig(FIGURES / "04_mae_lama_vs_baru.png", dpi=220)
    plt.close(fig)

    fig, axes = plt.subplots(2, 1, figsize=(11, 7), sharex=False)
    for ax, run_id in zip(axes, RUNS, strict=True):
        rows = run_rows(raw, RUNS[run_id])
        start = RUNS[run_id]["start"]
        assert isinstance(start, datetime)
        x = [(r["observed"] - start).total_seconds() / 60 for r in rows]
        y = [(r["received"] - r["observed"]).total_seconds() for r in rows]
        ax.scatter(x, y, s=14, color="#2375a6")
        ax.axhline(30, color="#d9872a", linestyle="--", lw=1, label="30 detik")
        ax.set(title=RUNS[run_id]["direction"], xlabel="Menit sejak berangkat", ylabel="GPS ke server (detik)")
        ax.grid(alpha=.2)
    fig.suptitle("Keterlambatan pengiriman GPS menurut waktu observasi")
    fig.tight_layout()
    fig.savefig(FIGURES / "05_delay_gps_server.png", dpi=220)
    plt.close(fig)


def make_report(validation: list[dict[str, object]], diagnostics: list[dict[str, object]],
                metrics_rows: list[dict[str, object]], ticks: list[dict[str, object]],
                comparisons: list[dict[str, object]], predictions: list[dict[str, object]]) -> None:
    source_hash = hashlib.sha256(RAW.read_bytes()).hexdigest()
    lines = ["# Independent testing ETA — perjalanan 14 Desember 2026", "",
             "## Metode dan integritas", "",
             f"- CSV mentah diekspor baca-saja dari PostgreSQL berdasarkan `observed_at` UTC 13 Des 18:46–19:31 (WIB 14 Des 01:46–02:31), termasuk paket yang diterima terlambat. SHA-256: `{source_hash}`; 209 baris konteks.",
             "- Waktu manual WIB 01:51–02:05 dan 02:11–02:26 dikonversi ke UTC 18:51–19:05 dan 19:11–19:26 pada **tanggal UTC sebelumnya**. Jam berangkat/tiba hanya akurat hingga menit; seluruh skor memakai titik menit sebagai *label nominal*, bukan kebenaran detik.",
             "- Koordinat tujuan, Haversine, rolling enam titik, cumulative distance, delapan fitur dan urutannya dipakai dari script preprocessing lama. Fitur hanya menggunakan paket saat ini dan paket yang sudah diterima di detik sebelumnya; `finish` hanya untuk label, bukan fitur.",
             "- Model Joblib `base_H_to_TK` dan `base_TK_to_H` yang sudah di-*refit* hanya dimuat dan diprediksi. SHA model dan sumber training diverifikasi; **tidak ada fit/tuning/penimpaan model**. Baseline adalah median durasi seluruh perjalanan training lama per arah, dikurangi elapsed.",
             "- Hanya paket yang diterima **sebelum finis nominal** dipakai untuk prediksi live; paket setelah finis tetap ada di CSV mentah untuk audit. Usia GPS dikurangkan dari prediksi dan target pada evaluasi waktu server. Tidak ada paket masa depan yang digunakan.", "",
             "## Validasi perjalanan", "",
             "| Arah | GPS / ekspektasi 10 dtk | Boot | Jeda GPS maks | Lag maks | Datang setelah finis | Jarak titik terakhir ke referensi | Keputusan |",
             "|---|---:|---:|---:|---:|---:|---:|---|" ]
    for v in validation:
        lines.append(f"| {v['direction']} | {v['gps_points_nominal']}/{v['expected_points_at_10s']} | {v['boot_ids']} | {v['max_observed_gap_seconds']:.0f} dtk | {v['max_receive_lag_seconds']:.1f} dtk | {v['received_after_nominal_finish']} | {v['last_destination_distance_m']:.0f} m | {v['status']} |")
    lines += ["", "**Perjalanan H→TK:** titik awal dekat referensi Hajimena, tetapi beberapa boot dan celah tengah membuat lintasan tidak lengkap; tidak ada GPS yang memverifikasi kedatangan pada menit finis. Angka model untuk arah ini **eksplorasi saja**, bukan bukti generalisasi akhir.",
              "**Perjalanan TK→H:** titik awal dekat referensi TK; GPS berlanjut sampai menit 02:26 dan mencapai sekitar referensi Hajimena di dalam menit kedatangan manual. Tidak ada celah GPS besar, tetapi paket sekitar 02:22 tertunda beberapa menit. Ini kandidat **pengujian utama bersyarat pada label menit**.",
              "Kecepatan >40 km/jam tidak otomatis dianggap rusak; pemeriksaan hanya menandai nilai mustahil (>120 km/jam). `boot_id` berubah berarti sesi perangkat berubah, tetapi sebab reset tidak bisa disimpulkan dari DB saja.", "",
              "## Kelayakan snapshot dan prediksi real-time", "",
              "| Arah | Paket nominal | Snapshot sebelum finis | Paket diterima setelah finis | Tick 10 dtk GPS segar ≤30 dtk |",
              "|---|---:|---:|---:|---:|"]
    for v in validation:
        run_id = v["run_id"]
        d = next(item for item in diagnostics if item["run_id"] == run_id)
        relevant = [t for t in ticks if t["run_id"] == run_id]
        fresh = sum(bool(t["fresh_within_30s"]) for t in relevant)
        lines.append(f"| {v['direction']} | {len([t for t in relevant])} tick / {v['gps_points_nominal']} GPS | {d['usable_before_finish']} | {d['received_after_finish']} | {fresh}/{len(relevant)} ({100*fresh/len(relevant):.1f}%) |")
    lines += ["", "Persentase tick segar mengukur *ketersediaan posisi* pada jadwal 10 detik, bukan akurasi ETA atau jumlah paket tersimpan. Saat posisi terlambat, dashboard tidak boleh menyajikan ETA lama sebagai lokasi real-time tanpa penanda usia data.", "",
              "## Hasil model (label menit nominal)", "",
              "| Arah / status | Waktu | Metode | n | MAE dtk (mnt) | RMSE dtk | R² | MAPE* % | ≤30 dtk | ≤1 mnt | ≤2 mnt | ≤3 mnt |",
              "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for run_id in RUNS:
        for clock in ("observed", "live"):
            for name in MODELS_SPEC:
                r = next(row for row in metrics_rows if row["run_id"] == run_id and row["clock"] == clock and row["model"] == name)
                r2 = f"{r['r2']:.3f}" if isinstance(r["r2"], float) else "—"
                mape = f"{r['mape_percent']:.1f}" if isinstance(r["mape_percent"], float) else "—"
                lines.append(f"| {r['direction']} / {'eksplorasi' if 'conditional' in r['status'] else 'utama'} | {'GPS' if clock == 'observed' else 'server'} | {name} | {r['samples']} | {r['mae_seconds']:.1f} ({r['mae_minutes']:.2f}) | {r['rmse_seconds']:.1f} | {r2} | {mape} | {r['within_30s_percent']:.1f}% | {r['within_60s_percent']:.1f}% | {r['within_120s_percent']:.1f}% | {r['within_180s_percent']:.1f}% |")
    lines += ["", "*MAPE dihitung hanya saat sisa waktu aktual ≥60 detik, sama dengan evaluasi lama; nilai mendekati nol dikecualikan. R² bukan persentase akurasi. Error absolut <60 detik sangat sensitif pada label kedatangan yang hanya dicatat sampai menit.*", "",
              "## Perbandingan dengan OOF lama", "",
              "Perbandingan ada di `old_vs_new_mae.csv` dan grafik. OOF lama memakai rerata MAE antar-perjalanan berbobot sama; uji baru hanya satu perjalanan per arah sehingga MAE per-sampel = MAE per-perjalanan. Model lama di sini adalah artefak **refit** dari seluruh training lama, sedangkan OOF lama dibuat dari fold yang lebih kecil: pembandingan ini deskriptif, bukan uji statistik sebab-akibat.", "",
              "## Batasan dan tindak lanjut", "",
              "- Dua perjalanan pada satu malam belum cukup untuk klaim generalisasi luas. Perjalanan H→TK tidak layak dijadikan dasar kesimpulan final karena celah dan kedatangan yang tidak terverifikasi GPS.",
              "- Label waktu menit menyebabkan ketidakpastian hingga sekitar 60 detik pada start dan finish; fitur elapsed dan target ikut berubah jika detik sebenarnya berbeda. Titik referensi tujuan lama juga belum menjadi geofence operasional yang disepakati.",
              "- Untuk ETA live, aplikasi perlu event start asli, arah rute, dan usia GPS; `trip_id` sumber masih kosong. Jangan integrasikan model ke website berdasarkan eksperimen ini saja.",
              "- Kumpulkan lagi perjalanan independen dengan start/finish berstempel detik dan verifikasi titik tujuan; utamakan H→TK yang lengkap dan catat kualitas koneksi, ACK, dan `dropped`.", "",
              "## Berkas", "",
              "`gps_raw_context_2026-12-14.csv`, `raw_*.csv`, `validation_summary.csv`, `preprocessing_diagnostics.csv`, `features.csv`, `predictions.csv`, `metrics.csv`, `live_availability_10s.csv`, `old_vs_new_mae.csv`, `model_hashes.json`, `baseline_training_durations.json`, lima PNG pada `figures/`, dan script ini.", "",
              "Jalankan ulang tanpa akses produksi: `python backend/experiments/eta_independent_2026-12-14/run_independent_test.py` dari root proyek (gunakan interpreter `.venv`).", ""]
    lines += ["", "## Kejadian keterlambatan yang dilaporkan", "",
              "- Sekitar 01:54 WIB (H ke TK), paket GPS 01:54:28 baru diterima 01:55:26.644: lag 58.6 detik. Paket 01:54:38 dan 01:54:48 berturut-turut terlambat 50.2 dan 41.9 detik. Ini mengurangi ketersediaan ETA live; tidak boleh menggunakan posisi tersebut sebelum received_at.",
              "- Sekitar 02:22 WIB (TK ke H), paket GPS 02:22:07 baru diterima 02:25:48.104: lag 221.1 detik. Paket hingga 02:22:57 menyusul sekitar 02:25:50-56. Setelah dikoreksi usia GPS, ETA untuk paket 02:22:07 baru tersedia saat sisa waktu aktual nominal hanya 11.9 detik. Kesalahan kecil pada paket terlambat ini tidak berarti prediksi sudah tersedia pada 02:22.",
              "- Ada paket GPS yang diamati sebelum finis tetapi baru diterima sesudah finis (lihat tabel). Paket itu tidak masuk pengujian live; tetap disimpan dalam ekspor mentah untuk audit.",
              "", "## OOF lama dibandingkan uji independen (MAE waktu server, detik)", "",
              "| Arah | Metode | OOF lama, rerata per perjalanan | Uji baru, satu perjalanan |",
              "|---|---|---:|---:|"]
    for run_id in RUNS:
        for name in MODELS_SPEC:
            c = next(row for row in comparisons if row["run_id"] == run_id and row["model"] == name and row["clock"] == "live")
            lines.append(f"| {c['direction']} | {name} | {c['old_oof_equal_run_mae_seconds']:.1f} | {c['new_independent_mae_seconds']:.1f} |")
    tk_run = "2026-12-14_TK_to_H"
    first_rf = next(p for p in predictions if p["run_id"] == tk_run and p["model"] == "random_forest")
    lines += ["", "## Contoh ETA dan interpretasi", "",
              f"- Pada paket pertama TK ke H, GPS {first_rf['observed_wib']} diterima {first_rf['available_at_wib']}; Random Forest memperkirakan tiba {first_rf['predicted_arrival_live_wib']}, dibanding label tiba nominal 02:26 WIB. Perkiraan awal ini sekitar 64 detik terlalu cepat.",
              "- Di perjalanan TK ke H yang lebih lengkap, Random Forest memperoleh MAE live 18.0 detik, Gradient Boosting 23.4 detik, dan baseline 54.2 detik. Random Forest terbaik **untuk satu perjalanan ini saja**, bukan pemenang yang sudah terbukti secara umum.",
              "- Pada H ke TK, baseline MAE 0 terjadi karena median durasi training lama kebetulan tepat 14 menit, sama dengan label nominal baru. Dengan lintasan yang putus dan kedatangan belum terverifikasi GPS, hasil sempurna ini tidak membuktikan generalisasi.",
              "- R2 tinggi pada sampel berurutan dalam satu perjalanan tidak boleh ditafsirkan sebagai accuracy persentase atau 74 pengujian independen. Unit independen di sini adalah perjalanan, bukan setiap titik GPS.",
              "- Selisih MAE RF dan GB hanya beberapa detik, lebih kecil daripada ketidakpastian timestamp manual berketelitian menit. Perlu tambahan perjalanan independen dengan waktu tiba berketelitian detik untuk memilih model secara tegas.",
              "", "## Kesimpulan untuk integrasi", "",
              "Model lama bisa menghasilkan ETA dari perjalanan baru tanpa training ulang, dan pada perjalanan TK ke H Random Forest mengungguli baseline menurut label nominal. Namun satu perjalanan utama dan satu perjalanan eksploratif yang tidak lengkap belum membuktikan kemampuan generalisasi yang andal. Belum layak dijadikan dasar integrasi ETA produksi. Untuk website, siapkan indikator usia GPS, jangan keluarkan ETA dari paket yang belum tiba, dan validasi lagi pada banyak perjalanan utuh di hari/jam berbeda dengan start/finish berstempel detik."]
    (ROOT / "report.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    raw = load_raw()
    validation, selected = validate(raw)
    snapshots, diagnostics = make_snapshots(selected)
    predictions = predict(snapshots)
    metric_rows = metrics(predictions)
    ticks = availability(selected)
    comparisons = compare_old(metric_rows)
    figures(raw, predictions, metric_rows, comparisons)
    make_report(validation, diagnostics, metric_rows, ticks, comparisons, predictions)
    print(f"raw={len(raw)} snapshots={len(snapshots)} predictions={len(predictions)}")
    for v in validation:
        print(v["run_id"], v["gps_points_nominal"], v["status"], "max_gap_s", v["max_observed_gap_seconds"])
    for m in metric_rows:
        if m["clock"] == "live":
            print(m["run_id"], m["model"], "live MAE", round(float(m["mae_seconds"]), 1))


if __name__ == "__main__":
    main()
