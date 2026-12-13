"""Presentation-ready PNG charts from saved out-of-fold ETA predictions only."""

from __future__ import annotations

import csv
import hashlib
import math
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


HERE = Path(__file__).resolve().parent
PREDICTIONS = HERE / "outputs" / "oof_predictions.csv"
SUMMARY = HERE / "outputs" / "accuracy_evaluation" / "accuracy_summary.csv"
OUTPUT = HERE / "outputs" / "accuracy_evaluation"
DIRECTIONS = (
    ("base_H_to_TK", "Hajimena → Tanjung Karang"),
    ("base_TK_to_H", "Tanjung Karang → Hajimena"),
)
MODELS = (
    ("median_duration_baseline", "Baseline median", "#638C66"),
    ("random_forest", "Random Forest", "#315D8C"),
    ("gradient_boosting", "Gradient Boosting", "#D28B38"),
)
CLOCKS = (("observed", "waktu GPS diamati", "gps"),
          ("live", "waktu diterima server", "server"))


def load_metrics() -> tuple[dict[tuple[str, str, str], dict[str, float]], str]:
    source_bytes = PREDICTIONS.read_bytes()
    with PREDICTIONS.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    with SUMMARY.open(encoding="utf-8-sig", newline="") as handle:
        expected = list(csv.DictReader(handle))
    if len(rows) != 2559:
        raise ValueError("OOF prediction count changed; refusing to draw misleading charts")
    by_group: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        by_group[(row["variant"], row["model"])].append(row)
    results = {}
    for variant, _ in DIRECTIONS:
        for model, _, _ in MODELS:
            group = by_group[(variant, model)]
            for clock, _, _ in CLOCKS:
                errors = [abs(float(r[f"predicted_{clock}_seconds"]) -
                              float(r[f"actual_{clock}_seconds"])) for r in group]
                values = {
                    "samples": len(group),
                    "mae_seconds": statistics.mean(errors),
                    "within_60s_percent": 100 * sum(error <= 60 + 1e-9 for error in errors) / len(errors),
                    "within_120s_percent": 100 * sum(error <= 120 + 1e-9 for error in errors) / len(errors),
                }
                previous = next(r for r in expected if r["variant"] == variant and
                                r["model"] == model and r["clock"] == clock and
                                r["weighting"] == "per_sample")
                for key, value in values.items():
                    if not math.isclose(value, float(previous[key]), abs_tol=1e-8):
                        raise ValueError(f"Chart value does not match earlier evaluation: {variant}/{model}/{clock}/{key}")
                results[(variant, model, clock)] = values
    return results, hashlib.sha256(source_bytes).hexdigest()


def style() -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 11,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.titleweight": "bold", "figure.facecolor": "white",
        "axes.facecolor": "white", "savefig.facecolor": "white",
    })


def draw_tolerance(values: dict[tuple[str, str, str], dict[str, float]], clock: str,
                   clock_label: str, suffix: str) -> Path:
    fig, axes = plt.subplots(1, 2, figsize=(14.5, 6.5), sharey=True)
    x = np.arange(2)
    width = 0.24
    for ax, (variant, direction) in zip(axes, DIRECTIONS, strict=True):
        for offset, (model, label, color) in zip((-width, 0, width), MODELS, strict=True):
            item = values[(variant, model, clock)]
            heights = [item["within_60s_percent"], item["within_120s_percent"]]
            bars = ax.bar(x + offset, heights, width, label=label, color=color, zorder=3)
            for bar, height in zip(bars, heights, strict=True):
                ax.text(bar.get_x() + bar.get_width() / 2, height + 1.2,
                        f"{height:.1f}%", ha="center", va="bottom", fontsize=9,
                        color="#27343A", clip_on=False)
        ax.set_title(f"{direction}\n{int(values[(variant, MODELS[0][0], clock)]['samples'])} titik GPS uji")
        ax.set_xticks(x, ("Toleransi ≤1 menit", "Toleransi ≤2 menit"))
        ax.set_ylim(0, 100)
        ax.set_yticks(range(0, 101, 20))
        ax.grid(axis="y", color="#D9E1E5", alpha=0.8, zorder=0)
        ax.set_axisbelow(True)
    axes[0].set_ylabel("Prediksi dalam batas toleransi (%)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 0.88), ncol=3, frameon=False)
    fig.suptitle(f"Ketepatan prediksi ETA berdasarkan batas kesalahan\nPenilaian pada {clock_label}",
                 fontsize=16, fontweight="bold", y=0.99)
    fig.text(0.5, 0.04,
             "Persentase = bagian prediksi perjalanan uji dengan galat absolut ≤ batas; bukan akurasi umum atau nilai R².",
             ha="center", fontsize=9.5, color="#4C5961")
    fig.subplots_adjust(top=0.73, bottom=0.16, left=0.07, right=0.98, wspace=0.12)
    path = OUTPUT / f"grafik_ketepatan_{suffix}_300dpi.png"
    fig.savefig(path, dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    return path


def draw_mae(values: dict[tuple[str, str, str], dict[str, float]], clock: str,
             clock_label: str, suffix: str) -> Path:
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 6.3), sharey=True)
    max_value = max(values[(variant, model, clock)]["mae_seconds"]
                    for variant, _ in DIRECTIONS for model, _, _ in MODELS)
    for ax, (variant, direction) in zip(axes, DIRECTIONS, strict=True):
        names = [label for _, label, _ in MODELS]
        heights = [values[(variant, model, clock)]["mae_seconds"] for model, _, _ in MODELS]
        bars = ax.bar(names, heights, color=[color for _, _, color in MODELS], width=0.58, zorder=3)
        for bar, height in zip(bars, heights, strict=True):
            ax.text(bar.get_x() + bar.get_width() / 2, height + max_value * 0.017,
                    f"{height:.1f} dtk", ha="center", va="bottom", fontsize=10,
                    fontweight="bold", color="#27343A")
        ax.set_title(f"{direction}\n{int(values[(variant, MODELS[0][0], clock)]['samples'])} titik GPS uji")
        ax.set_ylim(0, max_value * 1.17)
        ax.grid(axis="y", color="#D9E1E5", alpha=0.8, zorder=0)
        ax.set_axisbelow(True)
        ax.tick_params(axis="x", labelrotation=10)
    axes[0].set_ylabel("MAE (detik; lebih kecil lebih baik)")
    fig.suptitle(f"Rata-rata kesalahan absolut ETA (MAE)\nPenilaian pada {clock_label}",
                 fontsize=16, fontweight="bold", y=0.98)
    fig.text(0.5, 0.04,
             "MAE dihitung per titik GPS dari prediksi out-of-fold: perjalanan uji tidak ikut melatih model pada fold-nya.",
             ha="center", fontsize=9.5, color="#4C5961")
    fig.subplots_adjust(top=0.75, bottom=0.17, left=0.08, right=0.98, wspace=0.12)
    path = OUTPUT / f"grafik_mae_{suffix}_300dpi.png"
    fig.savefig(path, dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    return path


def main() -> None:
    values, source_hash = load_metrics()
    style()
    OUTPUT.mkdir(exist_ok=True)
    paths = []
    for clock, label, suffix in CLOCKS:
        paths.append(draw_tolerance(values, clock, label, suffix))
        paths.append(draw_mae(values, clock, label, suffix))
    if hashlib.sha256(PREDICTIONS.read_bytes()).hexdigest() != source_hash:
        raise RuntimeError("OOF source changed during plotting")
    print("OOF SHA-256:", source_hash)
    for path in paths:
        print(path)


if __name__ == "__main__":
    main()
