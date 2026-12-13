"""Reproducible, offline ETA experiment. No production imports or database access."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import statistics
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import sklearn
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, median_absolute_error, r2_score
from sklearn.model_selection import LeaveOneGroupOut


ROOT = Path(__file__).resolve().parent
INPUT = ROOT.parent / "eta_preprocessed"
OUTPUT = ROOT / "outputs"
MODELS = OUTPUT / "models"
FIGURES = OUTPUT / "figures"
FEATURES = (
    "latitude", "longitude", "speed_kmh", "distance_to_destination_m",
    "elapsed_seconds", "hour_of_day", "rolling_avg_speed", "cumulative_distance_m",
)
VARIANTS = {
    "base_H_to_TK": ("base_H_to_TK.csv", "Hajimena -> Tanjung Karang", 257, 3),
    "base_TK_to_H": ("base_TK_to_H.csv", "Tanjung Karang -> Hajimena", 258, 3),
    "with_day1_TK_to_H": ("with_day1_TK_to_H.csv", "Tanjung Karang -> Hajimena", 338, 4),
}
MODELS_SPEC = {
    "random_forest": (RandomForestRegressor, {
        "n_estimators": 150, "max_depth": 4, "min_samples_leaf": 8,
        "max_features": 0.75, "random_state": 42, "n_jobs": 1,
    }),
    "gradient_boosting": (GradientBoostingRegressor, {
        "n_estimators": 100, "learning_rate": 0.05, "max_depth": 2,
        "min_samples_leaf": 8, "subsample": 1.0, "random_state": 42,
    }),
}
PREPROCESSED_FIELDS = {
    "run_id", "direction", "collection_session_id", "observed_wib",
    "available_at_wib", "message_id", "position_age_seconds", "remaining_time_seconds",
    *FEATURES,
}
PREDICTION_FIELDS = (
    "variant", "direction", "held_out_run", "model", "message_id", "observed_wib",
    "available_at_wib", "phase", "elapsed_seconds", "position_age_seconds",
    "actual_observed_seconds", "predicted_observed_seconds", "error_observed_seconds",
    "actual_live_seconds", "predicted_live_seconds", "error_live_seconds",
)
METRIC_FIELDS = ("variant", "direction", "model", "clock", "run_id", "samples",
                 "mae_seconds", "rmse_seconds", "r2", "median_absolute_error_seconds",
                 "maximum_absolute_error_seconds", "equal_run_mae_seconds")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, object]], fields: tuple[str, ...]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def load_inputs() -> tuple[dict[str, list[dict[str, str]]], dict[str, str]]:
    # Read every existing preprocessing output, not just the three model inputs.
    expected = {"base_H_to_TK.csv": 257, "base_TK_to_H.csv": 258,
                "with_day1_TK_to_H.csv": 338, "base_all.csv": 515,
                "with_day1_all.csv": 595, "sample_10_rows.csv": 10,
                "feature_statistics.csv": 40}
    tables = {name: read_csv(INPUT / name) for name in expected}
    for name, count in expected.items():
        if len(tables[name]) != count:
            raise ValueError(f"Unexpected {name}: {len(tables[name])} rows, expected {count}")
    report = (INPUT / "preprocessing_report.md").read_text(encoding="utf-8")
    script = (ROOT.parent / "eta_hajimena_tanjungkarang_preprocess.py").read_text(encoding="utf-8")
    if "day-3" not in report or "remaining_time_seconds" not in script:
        raise ValueError("Preprocessing documentation/script is inconsistent")
    if len({row["feature"] for row in tables["feature_statistics.csv"]}) != len(FEATURES):
        raise ValueError("Feature statistics do not match the expected feature list")
    for name in ("base_H_to_TK.csv", "base_TK_to_H.csv", "with_day1_TK_to_H.csv", "base_all.csv", "with_day1_all.csv"):
        rows = tables[name]
        if not PREPROCESSED_FIELDS.issubset(rows[0]):
            raise ValueError(f"Missing columns in {name}")
        if len({r["message_id"] for r in rows}) != len(rows):
            raise ValueError(f"Duplicate message_id in {name}")
        if any(r["run_id"] in {"day-2", "day-3"} for r in rows):
            raise ValueError(f"Excluded journey found in {name}")
        for row in rows:
            if datetime.fromisoformat(row["available_at_wib"]) >= datetime.fromisoformat(row["observed_wib"]) + timedelta(seconds=float(row["remaining_time_seconds"])):
                raise ValueError(f"Packet arrived at/after finish: {row['message_id']}")
            if not all(math.isfinite(float(row[feature])) for feature in FEATURES):
                raise ValueError(f"Non-finite feature: {row['message_id']}")
    if {r["message_id"] for r in tables["base_all.csv"]} != (
        {r["message_id"] for r in tables["base_H_to_TK.csv"]} |
        {r["message_id"] for r in tables["base_TK_to_H.csv"]}
    ):
        raise ValueError("Base combined data does not equal the two directions")
    if {r["message_id"] for r in tables["with_day1_all.csv"]} != (
        {r["message_id"] for r in tables["base_H_to_TK.csv"]} |
        {r["message_id"] for r in tables["with_day1_TK_to_H.csv"]}
    ):
        raise ValueError("Comparison combined data does not match directional data")
    hashes = {name: hashlib.sha256((INPUT / name).read_bytes()).hexdigest() for name in expected}
    hashes["preprocessing_report.md"] = hashlib.sha256((INPUT / "preprocessing_report.md").read_bytes()).hexdigest()
    return {variant: tables[filename] for variant, (filename, _, _, _) in VARIANTS.items()}, hashes


def arrays(rows: list[dict[str, str]]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    features = np.asarray([[float(row[f]) for f in FEATURES] for row in rows], dtype=float)
    target = np.asarray([float(row["remaining_time_seconds"]) for row in rows], dtype=float)
    groups = np.asarray([row["run_id"] for row in rows])
    return features, target, groups


def trip_durations(rows: list[dict[str, str]]) -> dict[str, float]:
    result: dict[str, float] = {}
    for row in rows:
        duration = float(row["elapsed_seconds"]) + float(row["remaining_time_seconds"])
        prior = result.setdefault(row["run_id"], duration)
        if not math.isclose(prior, duration, abs_tol=0.001):
            raise ValueError(f"Inconsistent duration in {row['run_id']}")
    return result


def score(actual: np.ndarray, predicted: np.ndarray) -> dict[str, float]:
    errors = np.abs(predicted - actual)
    return {
        "mae_seconds": float(mean_absolute_error(actual, predicted)),
        "rmse_seconds": float(np.sqrt(mean_squared_error(actual, predicted))),
        "r2": float(r2_score(actual, predicted)) if len(actual) > 1 and np.var(actual) > 0 else float("nan"),
        "median_absolute_error_seconds": float(median_absolute_error(actual, predicted)),
        "maximum_absolute_error_seconds": float(np.max(errors)),
    }


def phase_for(row: dict[str, str], duration: float) -> str:
    fraction = float(row["elapsed_seconds"]) / duration
    return "awal" if fraction < 1 / 3 else "tengah" if fraction < 2 / 3 else "akhir"


def evaluate(data: dict[str, list[dict[str, str]]]) -> tuple[list[dict[str, object]], list[dict[str, object]], list[dict[str, object]], list[dict[str, object]], list[dict[str, object]]]:
    predictions: list[dict[str, object]] = []
    folds: list[dict[str, object]] = []
    importance: list[dict[str, object]] = []
    for variant, rows in data.items():
        X, y, groups = arrays(rows)
        durations = trip_durations(rows)
        logo = LeaveOneGroupOut()
        expected_runs = VARIANTS[variant][3]
        if len(durations) != expected_runs:
            raise ValueError(f"Unexpected number of journeys in {variant}")
        for train_idx, test_idx in logo.split(X, y, groups):
            train_runs = sorted(set(groups[train_idx]))
            held_out = str(groups[test_idx[0]])
            if set(groups[test_idx]) != {held_out} or held_out in train_runs:
                raise AssertionError("Journey-level split failed")
            baseline_duration = float(statistics.median(durations[r] for r in train_runs))
            folds.append({"variant": variant, "held_out_run": held_out,
                          "train_runs": "|".join(train_runs), "train_rows": len(train_idx),
                          "test_rows": len(test_idx), "baseline_train_duration_seconds": baseline_duration})
            predictions_by_model: dict[str, np.ndarray] = {
                "median_duration_baseline": np.maximum(0, baseline_duration - X[test_idx, FEATURES.index("elapsed_seconds")]),
            }
            for model_name, (class_, params) in MODELS_SPEC.items():
                model = class_(**params)
                model.fit(X[train_idx], y[train_idx])
                predictions_by_model[model_name] = np.maximum(0, model.predict(X[test_idx]))
                for feature, weight in zip(FEATURES, model.feature_importances_, strict=True):
                    importance.append({"variant": variant, "held_out_run": held_out,
                                       "model": model_name, "feature": feature, "importance": float(weight)})
            for model_name, values in predictions_by_model.items():
                for index, predicted_observed in zip(test_idx, values, strict=True):
                    row = rows[int(index)]
                    age = max(0.0, float(row["position_age_seconds"]))
                    actual_observed = float(y[index])
                    actual_live = max(0.0, actual_observed - age)
                    predicted_live = max(0.0, float(predicted_observed) - age)
                    if datetime.fromisoformat(row["available_at_wib"]) >= datetime.fromisoformat(row["observed_wib"]) + timedelta(seconds=actual_observed):
                        raise AssertionError("Live prediction would use a packet after arrival")
                    predictions.append({
                        "variant": variant, "direction": row["direction"],
                        "held_out_run": held_out, "model": model_name,
                        "message_id": row["message_id"], "observed_wib": row["observed_wib"],
                        "available_at_wib": row["available_at_wib"],
                        "phase": phase_for(row, durations[held_out]),
                        "elapsed_seconds": float(row["elapsed_seconds"]),
                        "position_age_seconds": age,
                        "actual_observed_seconds": actual_observed,
                        "predicted_observed_seconds": float(predicted_observed),
                        "error_observed_seconds": float(predicted_observed - actual_observed),
                        "actual_live_seconds": actual_live,
                        "predicted_live_seconds": predicted_live,
                        "error_live_seconds": float(predicted_live - actual_live),
                    })
    per_run, aggregate, phases = summarize(predictions)
    return predictions, folds, importance, per_run, aggregate + phases


def summarize(predictions: list[dict[str, object]]) -> tuple[list[dict[str, object]], list[dict[str, object]], list[dict[str, object]]]:
    per_run: list[dict[str, object]] = []
    aggregate: list[dict[str, object]] = []
    phases: list[dict[str, object]] = []
    keys = sorted({(str(r["variant"]), str(r["direction"]), str(r["model"])) for r in predictions})
    for variant, direction, model in keys:
        subset = [r for r in predictions if (r["variant"], r["direction"], r["model"]) == (variant, direction, model)]
        runs = sorted({str(r["held_out_run"]) for r in subset})
        for clock in ("observed", "live"):
            actual_key, pred_key = f"actual_{clock}_seconds", f"predicted_{clock}_seconds"
            run_mae = []
            for run in runs:
                part = [r for r in subset if r["held_out_run"] == run]
                metrics = score(np.asarray([r[actual_key] for r in part], float), np.asarray([r[pred_key] for r in part], float))
                run_mae.append(metrics["mae_seconds"])
                per_run.append({"variant": variant, "direction": direction, "model": model,
                                "clock": clock, "run_id": run, "samples": len(part),
                                **metrics, "equal_run_mae_seconds": ""})
            metrics = score(np.asarray([r[actual_key] for r in subset], float), np.asarray([r[pred_key] for r in subset], float))
            aggregate.append({"variant": variant, "direction": direction, "model": model,
                              "clock": clock, "run_id": "ALL", "samples": len(subset),
                              **metrics, "equal_run_mae_seconds": float(statistics.mean(run_mae))})
            for phase in ("awal", "tengah", "akhir"):
                part = [r for r in subset if r["phase"] == phase]
                metric = score(np.asarray([r[actual_key] for r in part], float), np.asarray([r[pred_key] for r in part], float))
                # Equal weight per journey *within this phase*.
                phase_run_mae = [score(np.asarray([r[actual_key] for r in part if r["held_out_run"] == run], float),
                                       np.asarray([r[pred_key] for r in part if r["held_out_run"] == run], float))["mae_seconds"]
                                 for run in runs if any(r["held_out_run"] == run for r in part)]
                phases.append({"variant": variant, "direction": direction, "model": model,
                               "clock": clock, "phase": phase, "samples": len(part),
                               **metric, "equal_run_mae_seconds": float(statistics.mean(phase_run_mae))})
    return per_run, aggregate, phases


def refit(data: dict[str, list[dict[str, str]]], metrics: list[dict[str, object]], hashes: dict[str, str]) -> list[dict[str, object]]:
    MODELS.mkdir(parents=True, exist_ok=True)
    outputs: list[dict[str, object]] = []
    for variant, rows in data.items():
        X, y, _ = arrays(rows)
        direction = VARIANTS[variant][1]
        for model_name, (class_, params) in MODELS_SPEC.items():
            model = class_(**params)
            model.fit(X, y)
            observed = next(r for r in metrics if r["variant"] == variant and r["model"] == model_name and r["clock"] == "observed")
            live = next(r for r in metrics if r["variant"] == variant and r["model"] == model_name and r["clock"] == "live")
            metadata = {
                "artifact_type": "refit_all_eligible_runs_not_a_cv_fold",
                "variant": variant, "direction": direction, "features_in_order": list(FEATURES),
                "target": "remaining_time_seconds_at_observed_wib", "fit_samples": len(rows),
                "fit_runs": sorted({r["run_id"] for r in rows}), "algorithm": model_name,
                "hyperparameters": params, "random_state": 42,
                "source_preprocessed_sha256": hashes[VARIANTS[variant][0]],
                "python_libraries": {"scikit_learn": sklearn.__version__, "numpy": np.__version__,
                                     "matplotlib": matplotlib.__version__, "joblib": joblib.__version__},
                "leave_one_journey_out_equal_run_mae_observed_seconds": observed["equal_run_mae_seconds"],
                "leave_one_journey_out_equal_run_mae_live_seconds": live["equal_run_mae_seconds"],
                "feature_importances_refit": {feature: float(value) for feature, value in zip(FEATURES, model.feature_importances_, strict=True)},
                "limitations": [
                    "Manual arrival labels and reference destination coordinates are not field-verified geofences.",
                    "Only three main journeys per direction; day-1 is conditional comparison data.",
                    "elapsed_seconds requires an operational start event, absent from the source trip_id.",
                    "Refit performance is NOT held-out performance; use CV out-of-fold scores for evaluation.",
                    "Do not integrate this exploratory artifact into production.",
                ],
            }
            basename = f"{variant}_{model_name}_refit"
            joblib.dump({"estimator": model, "metadata": metadata}, MODELS / f"{basename}.joblib")
            (MODELS / f"{basename}.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
            outputs.append(metadata)
    return outputs


def save_fig(name: str) -> None:
    plt.tight_layout()
    plt.savefig(FIGURES / name, dpi=170, bbox_inches="tight")
    plt.close()


def make_figures(pred: list[dict[str, object]], aggregate: list[dict[str, object]], importance: list[dict[str, object]]) -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    base = [r for r in pred if r["variant"] in {"base_H_to_TK", "base_TK_to_H"}]
    labels = ["Baseline", "Random Forest", "Gradient Boosting"]
    model_names = ["median_duration_baseline", "random_forest", "gradient_boosting"]
    colors = ["#719f68", "#456b91", "#ce8c38"]

    plt.figure(figsize=(7, 6))
    for model, label, color in zip(model_names, labels, colors, strict=True):
        part = [r for r in base if r["model"] == model]
        plt.scatter([r["actual_observed_seconds"] / 60 for r in part],
                    [r["predicted_observed_seconds"] / 60 for r in part],
                    s=10, alpha=0.38, label=label, color=color)
    plt.plot([0, 20], [0, 20], "k--", linewidth=1)
    plt.xlabel("Aktual, menit pada waktu GPS")
    plt.ylabel("Prediksi out-of-fold, menit")
    plt.title("Actual vs Predicted (enam perjalanan utama)")
    plt.legend()
    save_fig("01_actual_vs_predicted.png")

    variant_names = list(VARIANTS)
    for metric, filename, title in (("equal_run_mae_seconds", "02_mae_comparison.png", "MAE setara per perjalanan"),
                                    ("rmse_seconds", "03_rmse_comparison.png", "RMSE out-of-fold")):
        fig, ax = plt.subplots(figsize=(9, 5))
        x = np.arange(len(variant_names))
        for offset, model, label, color in zip((-.25, 0, .25), model_names, labels, colors, strict=True):
            vals = [next(r[metric] for r in aggregate if r["variant"] == v and r["model"] == model and r["clock"] == "observed") / 60 for v in variant_names]
            ax.bar(x + offset, vals, .24, label=label, color=color)
        ax.set_xticks(x, ["H→TK malam", "TK→H malam", "TK→H + day-1"])
        ax.set_ylabel("Menit")
        ax.set_title(title)
        ax.legend()
        ax.grid(axis="y", alpha=.25)
        save_fig(filename)

    fig, axes = plt.subplots(2, 1, figsize=(11, 8), sharex=False)
    for ax, variant, run in zip(axes, ("base_H_to_TK", "base_TK_to_H"), ("1.1", "1.2"), strict=True):
        part = [r for r in pred if r["variant"] == variant and r["held_out_run"] == run]
        actual = sorted((r for r in part if r["model"] == "median_duration_baseline"), key=lambda r: r["elapsed_seconds"])
        ax.plot([r["elapsed_seconds"] / 60 for r in actual], [r["actual_observed_seconds"] / 60 for r in actual], "k-", label="Aktual", linewidth=2)
        for model, label, color in zip(model_names, labels, colors, strict=True):
            points = sorted((r for r in part if r["model"] == model), key=lambda r: r["elapsed_seconds"])
            ax.plot([r["elapsed_seconds"] / 60 for r in points], [r["predicted_observed_seconds"] / 60 for r in points], label=label, color=color, alpha=.85)
        ax.set_title(f"Perjalanan uji {run} (tidak dipakai melatih fold ini)")
        ax.set_ylabel("Sisa waktu, menit")
        ax.grid(alpha=.25)
        ax.legend()
    axes[-1].set_xlabel("Menit sejak berangkat")
    save_fig("04_eta_along_trip.png")

    plt.figure(figsize=(8, 5))
    for model, label, color in zip(model_names, labels, colors, strict=True):
        errors = [r["error_observed_seconds"] / 60 for r in base if r["model"] == model]
        plt.hist(errors, bins=30, alpha=.45, label=label, color=color)
    plt.axvline(0, color="black", linestyle="--")
    plt.xlabel("Prediksi - aktual (menit)")
    plt.ylabel("Jumlah snapshot")
    plt.title("Distribusi kesalahan out-of-fold")
    plt.legend()
    save_fig("05_error_distribution.png")

    for model, number, label in (("random_forest", "06", "Random Forest"), ("gradient_boosting", "07", "Gradient Boosting")):
        fig, ax = plt.subplots(figsize=(10, 5))
        x = np.arange(len(FEATURES))
        for offset, variant, title, color in ((-.2, "base_H_to_TK", "H→TK", "#456b91"), (.2, "base_TK_to_H", "TK→H", "#ce8c38")):
            weights = [statistics.mean(r["importance"] for r in importance if r["variant"] == variant and r["model"] == model and r["feature"] == feature) for feature in FEATURES]
            ax.bar(x + offset, weights, .38, label=title, color=color)
        ax.set_xticks(x, FEATURES, rotation=35, ha="right")
        ax.set_ylabel("Rerata importance model pada fold training")
        ax.set_title(f"Feature importance {label} (bukan sebab-akibat)")
        ax.legend()
        save_fig(f"{number}_importance_{model}.png")

    fig, ax = plt.subplots(figsize=(8, 5))
    x = np.arange(2)
    for offset, model, label, color in zip((-.25, 0, .25), model_names, labels, colors, strict=True):
        vals = [next(r["equal_run_mae_seconds"] for r in aggregate if r["variant"] == v and r["model"] == model and r["clock"] == "observed") / 60 for v in ("base_H_to_TK", "base_TK_to_H")]
        ax.bar(x + offset, vals, .24, label=label, color=color)
    ax.set_xticks(x, ["H→TK", "TK→H"])
    ax.set_ylabel("MAE setara per perjalanan, menit")
    ax.set_title("Perbandingan berdasarkan arah (data utama)")
    ax.legend()
    ax.grid(axis="y", alpha=.25)
    save_fig("08_direction_comparison.png")

    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    for ax, variant, title in zip(axes, ("base_H_to_TK", "base_TK_to_H"), ("H→TK", "TK→H"), strict=True):
        vals_obs = [next(r["equal_run_mae_seconds"] for r in aggregate if r["variant"] == variant and r["model"] == model and r["clock"] == "observed") / 60 for model in model_names]
        vals_live = [next(r["equal_run_mae_seconds"] for r in aggregate if r["variant"] == variant and r["model"] == model and r["clock"] == "live") / 60 for model in model_names]
        x = np.arange(3)
        ax.bar(x - .18, vals_obs, .35, label="Saat GPS diamati", color="#456b91")
        ax.bar(x + .18, vals_live, .35, label="Saat diterima server", color="#ce8c38")
        ax.set_xticks(x, labels, rotation=18)
        ax.set_title(title)
        ax.set_ylabel("MAE setara per perjalanan, menit")
        ax.legend(fontsize=8)
        ax.grid(axis="y", alpha=.25)
    save_fig("09_ai_vs_baseline_observed_live.png")


def md_table(headers: list[str], rows: list[list[object]]) -> str:
    return "\n".join(["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"] +
                     ["| " + " | ".join(str(v) for v in row) + " |" for row in rows])


def report(data: dict[str, list[dict[str, str]]], hashes: dict[str, str], pred: list[dict[str, object]], folds: list[dict[str, object]], importance: list[dict[str, object]], per_run: list[dict[str, object]], aggregate: list[dict[str, object]], phases: list[dict[str, object]], refit_models: list[dict[str, object]]) -> None:
    model_display = {"median_duration_baseline": "Baseline median", "random_forest": "Random Forest", "gradient_boosting": "Gradient Boosting"}
    variant_display = {"base_H_to_TK": "H→TK utama", "base_TK_to_H": "TK→H utama", "with_day1_TK_to_H": "TK→H + day-1"}
    lines = ["# Laporan akhir eksperimen AI ETA PM-TRAVEL", "",
             "**Status: eksperimen offline, belum terintegrasi ke website/produksi.** Semua angka evaluasi berasal dari prediksi out-of-fold pada perjalanan yang tidak dipakai melatih fold tersebut. Model `.joblib` adalah **refit terpisah** sesudah evaluasi, bukan model fold uji.", "",
             "## 1. Dataset dan alur", "",
             "Sumber ialah CSV di `../eta_preprocessed/`. Script membaca seluruh lima dataset, laporan preprocessing, statistik fitur, dan contoh baris; hash tiap input tercatat di `input_hashes.json`. Tidak ada preprocessing ulang, query AWS, data sintetis, atau perubahan CSV sumber.", "",
             md_table(["Varian", "Arah", "Run", "Snapshot"], [[variant_display[v], VARIANTS[v][1], ", ".join(sorted({r["run_id"] for r in rows})), len(rows)] for v, rows in data.items()]), "",
             "Kandidat utama: `1.1`, `2.1`, `3.1` untuk H→TK dan `1.2`, `2.2`, `3.2` untuk TK→H. `day-1` hanya perbandingan bersyarat. `day-2` ditahan (identitas kendaraan/protokol kecepatan), `day-3` dikeluarkan (tiba tidak terverifikasi). Perjalanan malam saling berdekatan dalam satu sesi; snapshot GPS bukan observasi independen.", "",
             "## 2. Delapan fitur dan satu target", "",
             md_table(["Fitur", "Sumber/arti"], [
                 ["latitude, longitude", "Koordinat GPS yang telah sampai server"],
                 ["speed_kmh", "Kecepatan GPS saat itu"],
                 ["distance_to_destination_m", "Jarak garis lurus ke koordinat referensi tujuan yang sudah ada sebelum uji"],
                 ["elapsed_seconds", "Waktu GPS sejak start manual; memerlukan event start jika kelak dipakai live"],
                 ["hour_of_day", "Jam WIB saat GPS diamati"],
                 ["rolling_avg_speed", "Rata-rata kecepatan titik saat ini dan riwayat yang sudah diterima"],
                 ["cumulative_distance_m", "Jarak kumulatif dari titik yang sudah diterima pada perjalanan itu"],
             ]), "",
             "Target: `remaining_time_seconds = finish_wib − observed_wib`. `finish_wib`, durasi penuh, `run_id`, dan metadata identitas **bukan fitur model**. Satu run utuh menjadi testing pada setiap fold `LeaveOneGroupOut`, terpisah per arah. Tidak ada scaler/transformasi yang dipelajari dari testing; pohon menerima fitur numerik langsung.", "",
             "## 3. Model dan parameter", "",
             "- **Random Forest Regressor:** banyak pohon keputusan belajar dari bootstrap data; prediksi adalah rerata hasil pohon. Parameter: `n_estimators=150`, `max_depth=4`, `min_samples_leaf=8`, `max_features=0.75`, `random_state=42`, `n_jobs=1`.",
             "- **Gradient Boosting Regressor:** pohon kecil ditambahkan bertahap untuk memperbaiki residual prediksi sebelumnya. Parameter: `n_estimators=100`, `learning_rate=0.05`, `max_depth=2`, `min_samples_leaf=8`, `subsample=1.0`, `random_state=42`.",
             "- **Baseline tanpa AI:** median **durasi unik per perjalanan training** dikurangi `elapsed_seconds`, minimum nol. Perjalanan testing tidak ikut menentukan median. Parameter dipilih sebelum melihat hasil, tanpa tuning/hyperparameter search.", "",
             "## 4. Evaluasi out-of-fold", "",
             "MAE/RMSE/median/max ditampilkan dalam **menit**; R² dihitung atas snapshot dalam varian tersebut dan mudah menyesatkan karena titik per perjalanan saling berkorelasi. `MAE setara/run` ialah rata-rata MAE perjalanan dengan bobot yang sama, metrik utama untuk perbandingan awal.", "",
             md_table(["Varian", "Jam", "Metode", "MAE", "RMSE", "MedAE", "MaksAE", "R²", "MAE setara/run"], [
                 [variant_display[str(r["variant"])], "GPS" if r["clock"] == "observed" else "server", model_display[str(r["model"])],
                  f"{r['mae_seconds']/60:.2f}", f"{r['rmse_seconds']/60:.2f}",
                  f"{r['median_absolute_error_seconds']/60:.2f}", f"{r['maximum_absolute_error_seconds']/60:.2f}",
                  f"{r['r2']:.3f}", f"{r['equal_run_mae_seconds']/60:.2f}"]
                 for r in sorted(aggregate, key=lambda x:(str(x["variant"]), str(x["clock"]), str(x["model"])))
             ]), "",
             "### MAE setiap perjalanan (waktu GPS)", "",
             md_table(["Varian", "Run uji", "Baseline", "RF", "GBR"], [
                 [variant_display[v], run] + [f"{next(r['mae_seconds'] for r in per_run if r['variant']==v and r['run_id']==run and r['model']==m and r['clock']=='observed')/60:.2f}"
                                             for m in ("median_duration_baseline", "random_forest", "gradient_boosting")]
                 for v in VARIANTS for run in sorted({str(r["run_id"]) for r in per_run if r["variant"]==v})
             ]), "",
             "### Awal, tengah, akhir perjalanan", "",
             "Fase dibagi menurut proporsi waktu perjalanan aktual **hanya untuk pelaporan**, bukan fitur model. Rincian semua model dan dua jam ada di `phase_metrics.csv`.", "",
             md_table(["Varian", "Metode", "Awal", "Tengah", "Akhir"], [
                 [variant_display[v], model_display[m]] + [f"{next(r['equal_run_mae_seconds'] for r in phases if r['variant']==v and r['model']==m and r['clock']=='observed' and r['phase']==p)/60:.2f}"
                                                      for p in ("awal", "tengah", "akhir")]
                 for v in VARIANTS for m in ("median_duration_baseline", "random_forest", "gradient_boosting")
             ]), "",
             "### Contoh ETA aktual vs prediksi pada perjalanan yang ditahan", "",
             md_table(["Varian", "Run", "Fase", "GPS WIB", "Aktual (menit)", "Baseline", "RF", "GBR"], [
                 [variant_display[v], run, phase, anchor["observed_wib"], f"{anchor['actual_observed_seconds']/60:.2f}"] +
                 [f"{next(r['predicted_observed_seconds'] for r in pred if r['variant']==v and r['held_out_run']==run and r['phase']==phase and r['observed_wib']==anchor['observed_wib'] and r['model']==m)/60:.2f}"
                  for m in ("median_duration_baseline", "random_forest", "gradient_boosting")]
                 for v, run in (("base_H_to_TK", "1.1"), ("base_TK_to_H", "1.2"))
                 for phase in ("awal", "tengah", "akhir")
                 for anchor in [next(r for r in pred if r['variant']==v and r['held_out_run']==run and r['model']=="median_duration_baseline" and r['phase']==phase)]
             ]), "",
             "## 5. Simulasi ETA live saat paket diterima", "",
             "Hanya snapshot dengan `available_at_wib` **sebelum finis** yang ada di dataset. Pada tiap paket, target live = `max(0, remaining_time_seconds − position_age_seconds)` dan prediksi live = `max(0, prediksi pada waktu GPS − position_age_seconds)`. Seluruh fitur rolling/kumulatif telah dihitung saat preprocessing dari titik yang sudah diterima, bukan GPS masa depan. Hasil `clock=server` pada tabel dan `oof_predictions.csv` adalah simulasi penerimaan server, bukan uji online nyata.", "",
             "**Keterbatasan live:** timestamp penerimaan pada CSV hanya presisi detik, sementara umur posisi menyimpan pecahan detik; tidak ada jejak seluruh state dashboard, event start trip aktual, atau posisi kendaraan selama jeda pengiriman. Koreksi umur posisi sederhana tidak memprediksi pergerakan selama paket tertunda. Jika umur posisi dan target sama-sama masih positif, koreksi ini dapat membuat MAE live mirip MAE observed; jangan tafsirkan sebagai bukti sistem live stabil.", "",
             "## 6. Feature importance dan kandidat", "",
             "Grafik importance memakai **rerata importance model training di fold CV**, tidak memakai label testing untuk memilih fitur. Nilai importance model refit ada di metadata JSON; importance bersifat asosiasi model, bukan hubungan sebab-akibat, dan fitur posisi/jarak/kumulatif saling berkorelasi.", "",
             md_table(["Varian", "Model", "Tiga importance CV terbesar"], [
                 [variant_display[v], model_display[m], ", ".join(f"{f} ({w:.3f})" for f,w in sorted(
                     ((f, statistics.mean(float(r["importance"]) for r in importance if r["variant"]==v and r["model"]==m and r["feature"]==f)) for f in FEATURES),
                     key=lambda item:item[1], reverse=True)[:3])]
                 for v in VARIANTS for m in ("random_forest", "gradient_boosting")
             ]), "",
             "Perbandingan kandidat berdasarkan MAE setara/run waktu GPS:", "",
    ]
    for v in VARIANTS:
        scores = [(str(r["model"]), float(r["equal_run_mae_seconds"])) for r in aggregate if r["variant"]==v and r["clock"]=="observed"]
        winner, value = min(scores, key=lambda item:item[1])
        baseline = next(value for name,value in scores if name == "median_duration_baseline")
        lines.append(f"- **{variant_display[v]}:** terendah {model_display[winner]} ({value/60:.2f} menit); baseline {baseline/60:.2f} menit. " +
                     ("Model AI belum mengalahkan baseline pada metrik ini." if winner == "median_duration_baseline" else "Ini hanya kandidat eksplorasi, bukan bukti siap produksi."))
    lines += ["", "Dengan hanya 3 perjalanan utama per arah (4 pada pembanding), **tidak ada pemenang AI operasional yang dapat dipastikan**. Jangan memilih parameter/model hanya dari fold uji ini lalu mengklaim estimasi tak bias; kumpulkan hari/sesi baru untuk uji final yang benar-benar terpisah.", "",
              "## 7. Artefak, keterbatasan, dan tindak lanjut", "",
              "- `oof_predictions.csv`: setiap prediksi held-out pada waktu GPS dan saat diterima server, termasuk error bertanda.",
              "- `per_run_metrics.csv`, `aggregate_metrics.csv`, `phase_metrics.csv`, `training_folds.csv`: rincian evaluasi yang dapat diaudit.",
              "- `fold_feature_importance.csv`: importance tiap model fold dan fitur.",
              "- `figures/`: sembilan grafik PNG. Grafik evaluasi hanya memakai prediksi out-of-fold; grafik importance dari model fold training.",
              "- `models/`: enam file `.joblib` **refit** plus enam metadata `.json`. Tidak ada model CV yang disamarkan sebagai model final. Joblib hanya boleh dimuat dari file tepercaya.",
              "- `input_hashes.json`: bukti versi input; `README.md` menjelaskan perintah menjalankan ulang.", "",
              "**Batasan:** tujuan geografis adalah koordinat perencanaan, belum geofence kedatangan fisik; label tiba dicatat manual; trip_id asli kosong; `day-1` bersyarat; `day-2` belum jelas identitas kendaraan/protokol <40 km/jam; `day-3` tidak ada bukti GPS pada akhir perjalanan. Semua perjalanan utama berasal dari sesi malam yang sama sehingga Leave-One-Run-Out masih dapat optimistis untuk hari/lalu lintas berbeda. R² snapshot bukan ukuran utama generalisasi. `hour_of_day` linear memiliki diskontinuitas di tengah malam; uji encoding siklik hanya pada pengembangan berikutnya tanpa menyentuh data uji final.", "",
              "**Data berikutnya:** verifikasi koordinat/geofence dan prosedur mencatat tiba; catat event start yang dapat dibaca sistem; kumpulkan perjalanan kedua arah pada beberapa hari/jam dan kondisi lalu lintas berbeda; simpan satu atau lebih hari yang belum pernah dipakai untuk pemilihan model sebagai tes akhir; pastikan ACK dan waktu GPS/server tersinkron; klarifikasi pelat kendaraan day-2 serta ambang 40 km/jam; cari bukti tiba day-3 tanpa mengarang posisi yang hilang.", ""]
    (ROOT / "final_report.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    data, hashes = load_inputs()
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / "input_hashes.json").write_text(json.dumps(hashes, indent=2), encoding="utf-8")
    pred, folds, importance, per_run, rest = evaluate(data)
    aggregate = [r for r in rest if "run_id" in r]
    phases = [r for r in rest if "phase" in r]
    write_csv(OUTPUT / "oof_predictions.csv", pred, PREDICTION_FIELDS)
    write_csv(OUTPUT / "training_folds.csv", folds, ("variant", "held_out_run", "train_runs", "train_rows", "test_rows", "baseline_train_duration_seconds"))
    write_csv(OUTPUT / "per_run_metrics.csv", per_run, METRIC_FIELDS)
    write_csv(OUTPUT / "aggregate_metrics.csv", aggregate, METRIC_FIELDS)
    write_csv(OUTPUT / "phase_metrics.csv", phases, ("variant", "direction", "model", "clock", "phase", "samples", "mae_seconds", "rmse_seconds", "r2", "median_absolute_error_seconds", "maximum_absolute_error_seconds", "equal_run_mae_seconds"))
    write_csv(OUTPUT / "fold_feature_importance.csv", importance, ("variant", "held_out_run", "model", "feature", "importance"))
    refit_models = refit(data, aggregate, hashes)
    make_figures(pred, aggregate, importance)
    report(data, hashes, pred, folds, importance, per_run, aggregate, phases, refit_models)
    for variant in VARIANTS:
        print(variant)
        for model in ("median_duration_baseline", "random_forest", "gradient_boosting"):
            obs = next(r for r in aggregate if r["variant"]==variant and r["model"]==model and r["clock"]=="observed")
            live = next(r for r in aggregate if r["variant"]==variant and r["model"]==model and r["clock"]=="live")
            print(f"  {model}: equal-run MAE observed={obs['equal_run_mae_seconds']/60:.3f} min; live={live['equal_run_mae_seconds']/60:.3f} min")
    print(f"Wrote {len(pred)} out-of-fold prediction rows, {len(refit_models)} refit model bundles, {len(list(FIGURES.glob('*.png')))} PNGs")


if __name__ == "__main__":
    main()
