"""Add professor-facing ETA evaluation from saved out-of-fold predictions only.

No model fitting, joblib loading, preprocessing, or production access occurs here.
"""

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


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "outputs" / "oof_predictions.csv"
OUT = ROOT / "outputs" / "accuracy_evaluation"
VARIANTS = ("base_H_to_TK", "base_TK_to_H", "with_day1_TK_to_H")
VARIANT_LABELS = {"base_H_to_TK": "Hajimena → Tanjung Karang (utama)",
                  "base_TK_to_H": "Tanjung Karang → Hajimena (utama)",
                  "with_day1_TK_to_H": "Tanjung Karang → Hajimena (+ day-1)"}
MODELS = ("median_duration_baseline", "random_forest", "gradient_boosting")
MODEL_LABELS = {"median_duration_baseline": "Baseline median",
                "random_forest": "Random Forest", "gradient_boosting": "Gradient Boosting"}
CLOCKS = ("observed", "live")
CLOCK_LABELS = {"observed": "Waktu GPS diamati", "live": "Waktu diterima server"}
THRESHOLDS = (30, 60, 120, 180)
MAPE_MIN_ACTUAL_SECONDS = 60.0
FIELDS = ("variant", "direction", "clock", "model", "weighting", "run_id", "samples",
          "runs", "mae_seconds", "mae_minutes", "rmse_seconds", "rmse_minutes",
          "r2", "mape_percent", "mape_eligible_samples", "mape_excluded_samples",
          "actual_zero_samples", "actual_near_zero_samples",
          "within_30s_percent", "within_60s_percent", "within_120s_percent",
          "within_180s_percent", "mae_reduction_vs_baseline_percent")


def read_input() -> tuple[list[dict[str, str]], str]:
    before = SOURCE.read_bytes()
    with SOURCE.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
    needed = {"variant", "direction", "held_out_run", "model", "message_id",
              "actual_observed_seconds", "predicted_observed_seconds",
              "actual_live_seconds", "predicted_live_seconds"}
    if not needed.issubset(reader.fieldnames or ()) or len(rows) != 2559:
        raise ValueError("OOF CSV schema or row count differs from the completed experiment")
    if len({(r["variant"], r["model"], r["message_id"]) for r in rows}) != len(rows):
        raise ValueError("Duplicate out-of-fold prediction")
    if {r["variant"] for r in rows} != set(VARIANTS) or {r["model"] for r in rows} != set(MODELS):
        raise ValueError("Unexpected variant or model in out-of-fold CSV")
    return rows, hashlib.sha256(before).hexdigest()


def metrics(rows: list[dict[str, str]], clock: str) -> dict[str, float | int | None]:
    actual = [float(r[f"actual_{clock}_seconds"]) for r in rows]
    predicted = [float(r[f"predicted_{clock}_seconds"]) for r in rows]
    if not rows or any(not math.isfinite(v) or v < 0 for v in actual + predicted):
        raise ValueError("Empty or non-finite/negative OOF values")
    errors = [abs(p - a) for a, p in zip(actual, predicted, strict=True)]
    n = len(rows)
    mae = statistics.mean(errors)
    rmse = math.sqrt(statistics.mean(e * e for e in errors))
    mean_actual = statistics.mean(actual)
    total_variance = sum((a - mean_actual) ** 2 for a in actual)
    r2 = (1 - sum(e * e for e in errors) / total_variance) if total_variance > 0 else None
    # Exclude both actual=0 and near-zero targets: otherwise APE explodes or is undefined.
    eligible = [(a, e) for a, e in zip(actual, errors, strict=True) if a >= MAPE_MIN_ACTUAL_SECONDS]
    mape = 100 * statistics.mean(e / a for a, e in eligible) if eligible else None
    return {"samples": n, "mae_seconds": mae, "mae_minutes": mae / 60,
            "rmse_seconds": rmse, "rmse_minutes": rmse / 60, "r2": r2,
            "mape_percent": mape, "mape_eligible_samples": len(eligible),
            "mape_excluded_samples": n - len(eligible),
            "actual_zero_samples": sum(a == 0 for a in actual),
            "actual_near_zero_samples": sum(0 < a < MAPE_MIN_ACTUAL_SECONDS for a in actual),
            **{f"within_{limit}s_percent": 100 * sum(e <= limit + 1e-9 for e in errors) / n
               for limit in THRESHOLDS}}


def compute(rows: list[dict[str, str]]) -> tuple[list[dict[str, object]], list[dict[str, object]], list[dict[str, object]]]:
    by_key: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        by_key[(row["variant"], row["model"])].append(row)
    per_run: list[dict[str, object]] = []
    summary: list[dict[str, object]] = []
    for variant in VARIANTS:
        for clock in CLOCKS:
            for model in MODELS:
                part = by_key[(variant, model)]
                runs = sorted({r["held_out_run"] for r in part})
                base = {"variant": variant, "direction": part[0]["direction"],
                        "clock": clock, "model": model, "runs": len(runs)}
                run_values = []
                for run in runs:
                    subset = [r for r in part if r["held_out_run"] == run]
                    result = {**base, "weighting": "one_run", "run_id": run, **metrics(subset, clock)}
                    per_run.append(result)
                    run_values.append(result)
                pooled = {**base, "weighting": "per_sample", "run_id": "ALL",
                          **metrics(part, clock)}
                summary.append(pooled)
                # Every journey has equal weight, independent of its GPS sample count.
                macro: dict[str, object] = {**base, "weighting": "equal_run", "run_id": "ALL",
                                            "samples": len(part)}
                for field in ("mae_seconds", "mae_minutes", "rmse_seconds", "rmse_minutes", "r2",
                              "mape_percent", *(f"within_{t}s_percent" for t in THRESHOLDS)):
                    values = [float(r[field]) for r in run_values if r[field] is not None]
                    macro[field] = statistics.mean(values) if values else None
                for field in ("mape_eligible_samples", "mape_excluded_samples",
                              "actual_zero_samples", "actual_near_zero_samples"):
                    macro[field] = sum(int(r[field]) for r in run_values)
                summary.append(macro)
    # Baseline reductions are computed within the exact same variant, clock,
    # weighting (and run for per-run rows); no mixing observed and live clocks.
    for result_set in (summary, per_run):
        baseline_mae = {(r["variant"], r["clock"], r["weighting"], r["run_id"]): float(r["mae_seconds"])
                        for r in result_set if r["model"] == "median_duration_baseline"}
        for row in result_set:
            key = (row["variant"], row["clock"], row["weighting"], row["run_id"])
            b = baseline_mae[key]
            row["mae_reduction_vs_baseline_percent"] = (100 * (b - float(row["mae_seconds"])) / b
                                                        if b > 0 else None)
    return summary, per_run, rows


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def fmt(value: object, digits: int = 2) -> str:
    return "—" if value is None else f"{float(value):.{digits}f}"


def md_table(headers: list[str], body: list[list[object]]) -> str:
    return "\n".join(["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"] +
                     ["| " + " | ".join(str(cell) for cell in row) + " |" for row in body])


def make_charts(summary: list[dict[str, object]]) -> None:
    colors = {"median_duration_baseline": "#719f68", "random_forest": "#456b91",
              "gradient_boosting": "#ce8c38"}
    for weighting, filename, title in (("per_sample", "tolerance_per_sample.png", "Persentase prediksi dalam toleransi — per sampel"),
                                       ("equal_run", "tolerance_equal_run.png", "Persentase prediksi dalam toleransi — rerata setara per perjalanan")):
        fig, axes = plt.subplots(2, 3, figsize=(17, 9), sharex=True, sharey=True)
        for i, clock in enumerate(CLOCKS):
            for j, variant in enumerate(VARIANTS):
                ax = axes[i, j]
                for model in MODELS:
                    row = next(r for r in summary if r["variant"] == variant and r["clock"] == clock and
                               r["weighting"] == weighting and r["model"] == model)
                    values = [float(row[f"within_{limit}s_percent"]) for limit in THRESHOLDS]
                    ax.plot([.5, 1, 2, 3], values, marker="o", label=MODEL_LABELS[model], color=colors[model])
                ax.set_title(VARIANT_LABELS[variant] + "\n" + CLOCK_LABELS[clock], fontsize=10)
                ax.set_xticks([.5, 1, 2, 3], ["30 dtk", "1 mnt", "2 mnt", "3 mnt"])
                ax.set_ylim(0, 103)
                ax.grid(alpha=.25)
                if j == 0:
                    ax.set_ylabel("Prediksi dalam batas (%)")
                if i == 0 and j == 2:
                    ax.legend(loc="lower right", fontsize=8)
        fig.suptitle(title, fontsize=14)
        fig.tight_layout()
        fig.savefig(OUT / filename, dpi=170, bbox_inches="tight")
        plt.close(fig)


def make_report(summary: list[dict[str, object]], per_run: list[dict[str, object]], source_hash: str) -> None:
    lines = ["# Hasil evaluasi AI ETA untuk dosen", "",
             "**Ini hasil pengujian out-of-fold, bukan akurasi pada data training.** Script ini hanya menghitung ulang metrik dari `outputs/oof_predictions.csv`; tidak ada training ulang, perubahan dataset, atau perubahan sistem produksi.", "",
             f"SHA-256 file prediksi sumber: `{source_hash}`. Terdapat 2.559 baris prediksi = (257 + 258 + 338) snapshot × 3 metode. Varian utama dan varian `day-1` **beririsan**, sehingga barisnya tidak digabung menjadi satu klaim akurasi umum.", "",
             "## Metode dan makna angka", "",
             "- Setiap prediksi berasal dari fold `LeaveOneGroupOut(run_id)`: seluruh satu perjalanan ditahan untuk testing. Model Random Forest, Gradient Boosting, dan baseline median durasi dibandingkan pada perjalanan yang sama.",
             "- **Per sampel:** setiap titik GPS testing berbobot sama. **Setara per perjalanan:** hitung metrik masing-masing perjalanan, kemudian rata-ratakan sehingga perjalanan yang panjang tidak mendominasi. R² setara/run adalah rerata R² per perjalanan dan lebih tidak stabil.",
             "- MAE/RMSE disajikan dalam menit dan detik. R² adalah koefisien determinasi, **bukan persentase akurasi**; R² × 100 tidak boleh disebut accuracy.",
             "- **Persentase dalam toleransi** = jumlah snapshot dengan error absolut ≤ batas / jumlah snapshot yang dievaluasi × 100. Ini satu-satunya persentase yang dapat disebut tingkat prediksi dalam batas tertentu; bukan jaminan perjalanan mendatang.",
             f"- **MAPE dilaporkan hanya untuk target aktual ≥ {MAPE_MIN_ACTUAL_SECONDS:.0f} detik.** Target 0 dan target positif <60 detik dikecualikan dari penyebut MAPE karena pembagian nol/tiny denominator membuat persentase tidak terdefinisi atau meledak. MAE, RMSE, R², dan persentase toleransi tetap menghitung semua snapshot. Jumlah yang dikecualikan ditampilkan di bawah.",
             "- **Pengurangan MAE terhadap baseline** = (MAE baseline − MAE model) / MAE baseline × 100 pada varian, jam, dan cara pembobotan yang sama. Nilai negatif berarti model lebih buruk.",
             "- `Waktu GPS` menilai sisa waktu pada `observed_wib`. `Waktu server` menilai sisa waktu pada `available_at_wib` menggunakan koreksi umur posisi yang sudah dihitung dalam prediksi OOF sebelumnya; ini simulasi offline, bukan uji live perangkat.", "",
             "## Ringkasan utama: galat dan MAPE", "",
             md_table(["Varian", "Jam", "Bobot", "Metode", "n", "MAE mnt", "MAE dtk", "RMSE mnt", "RMSE dtk", "R²", "MAPE* %", "Δ MAE vs baseline %"], [
                 [VARIANT_LABELS[v], CLOCK_LABELS[c], "sampel" if w == "per_sample" else "perjalanan",
                  MODEL_LABELS[m], int(r["samples"]), fmt(r["mae_minutes"]), fmt(r["mae_seconds"]),
                  fmt(r["rmse_minutes"]), fmt(r["rmse_seconds"]), fmt(r["r2"]),
                  fmt(r["mape_percent"]), fmt(r["mae_reduction_vs_baseline_percent"])]
                 for v in VARIANTS for c in CLOCKS for w in ("per_sample", "equal_run") for m in MODELS
                 for r in [next(x for x in summary if (x["variant"], x["clock"], x["weighting"], x["model"]) == (v,c,w,m))]
             ]), "",
             "*MAPE memakai target aktual ≥60 detik saja; lihat cakupan di bawah. `n` pada baris bobot perjalanan tetap jumlah snapshot, sedangkan metrik adalah rerata antar-run.*", "",
             "## Persentase prediksi dalam batas toleransi", "",
             md_table(["Varian", "Jam", "Bobot", "Metode", "≤30 dtk", "≤1 mnt", "≤2 mnt", "≤3 mnt"], [
                 [VARIANT_LABELS[v], CLOCK_LABELS[c], "sampel" if w == "per_sample" else "perjalanan",
                  MODEL_LABELS[m], *(fmt(r[f"within_{limit}s_percent"], 1) + "%" for limit in THRESHOLDS)]
                 for v in VARIANTS for c in CLOCKS for w in ("per_sample", "equal_run") for m in MODELS
                 for r in [next(x for x in summary if (x["variant"], x["clock"], x["weighting"], x["model"]) == (v,c,w,m))]
             ]), "",
             "Grafik: `outputs/accuracy_evaluation/tolerance_per_sample.png` dan `tolerance_equal_run.png`. Garis grafik memakai **prediksi testing out-of-fold**, bukan model refit pada data training.", "",
             "## Cakupan MAPE dan target mendekati nol", "",
             md_table(["Varian", "Jam", "Total snapshot", "MAPE dipakai (≥60 dtk)", "Dikecualikan (<60 dtk)", "Target tepat 0", "Target 0–<60 dtk"], [
                 [VARIANT_LABELS[v], CLOCK_LABELS[c], int(r["samples"]), int(r["mape_eligible_samples"]),
                  int(r["mape_excluded_samples"]), int(r["actual_zero_samples"]), int(r["actual_near_zero_samples"])]
                 for v in VARIANTS for c in CLOCKS
                 for r in [next(x for x in summary if (x["variant"],x["clock"],x["weighting"],x["model"]) == (v,c,"per_sample","random_forest"))]
             ]), "",
             "## Rata-rata kesalahan tiap perjalanan", "",
             "Tabel rinci tiap run, model, dan jam tersedia di `outputs/accuracy_evaluation/per_run_accuracy_metrics.csv`. Ini membantu melihat apakah hasil gabungan disebabkan satu perjalanan yang sangat mudah/sulit. `day-1` adalah kandidat bersyarat, bukan uji pada hari baru yang independen.", "",
             "## Kesimpulan yang aman disampaikan", "",
    ]
    for variant in VARIANTS:
        base = next(r for r in summary if r["variant"]==variant and r["clock"]=="observed" and r["weighting"]=="equal_run" and r["model"]=="median_duration_baseline")
        ai = sorted((r for r in summary if r["variant"]==variant and r["clock"]=="observed" and r["weighting"]=="equal_run" and r["model"] != "median_duration_baseline"), key=lambda r:float(r["mae_seconds"]))[0]
        lines.append(f"- **{VARIANT_LABELS[variant]}:** {MODEL_LABELS[str(ai['model'])]} MAE setara/run {float(ai['mae_seconds']):.1f} detik; baseline {float(base['mae_seconds']):.1f} detik; pengurangan {float(ai['mae_reduction_vs_baseline_percent']):.1f}%. Baca juga persentase toleransi pada tabel, bukan menyebut R² sebagai accuracy.")
    lines += ["", "**Keterbatasan utama:** hanya tiga perjalanan malam per arah, dan keempat perjalanan pada varian `day-1` tetap sedikit; data uji per fold masih berasal dari koridor/sesi yang berkaitan. Koordinat tujuan dan waktu tiba manual belum menjadi standar lapangan yang terverifikasi. Persentase toleransi, MAPE, dan pengurangan MAE di sini adalah hasil historis out-of-fold; tidak menjamin akurasi sistem live atau hari baru. Pengujian akhir tetap memerlukan perjalanan yang dikumpulkan kemudian dan tidak dipakai memilih model.", "",
              "File yang dihasilkan: `accuracy_summary.csv`, `per_run_accuracy_metrics.csv`, dua grafik PNG, dan laporan ini. Seluruh keluaran berada di `outputs/accuracy_evaluation/` kecuali laporan Markdown ini di folder eksperimen.", ""]
    (ROOT / "accuracy_report_for_dosen.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    rows, before_hash = read_input()
    summary, per_run, _ = compute(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    write_csv(OUT / "accuracy_summary.csv", summary)
    write_csv(OUT / "per_run_accuracy_metrics.csv", per_run)
    make_charts(summary)
    make_report(summary, per_run, before_hash)
    if hashlib.sha256(SOURCE.read_bytes()).hexdigest() != before_hash:
        raise RuntimeError("OOF predictions changed during evaluation")
    print("OOF SHA-256:", before_hash)
    for variant in VARIANTS:
        for clock in CLOCKS:
            base = next(r for r in summary if r["variant"]==variant and r["clock"]==clock and r["weighting"]=="equal_run" and r["model"]=="median_duration_baseline")
            rf = next(r for r in summary if r["variant"]==variant and r["clock"]==clock and r["weighting"]=="equal_run" and r["model"]=="random_forest")
            print(variant,clock,"baseline MAE",round(float(base["mae_seconds"]),2),"RF MAE",round(float(rf["mae_seconds"]),2),"reduction %",round(float(rf["mae_reduction_vs_baseline_percent"]),2))
    print("Wrote",len(summary),"summary rows,",len(per_run),"per-run rows, 2 PNG charts")


if __name__ == "__main__":
    main()
