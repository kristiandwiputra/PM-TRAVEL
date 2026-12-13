"""Build causal, per-direction ETA experiment snapshots from the local GPS CSV.

This is an offline experiment only: it does not train a model or access production.
Arrival labels are manual; destination coordinates are pre-existing planning
references, NOT the end points of any held-out/test journey.
"""

from __future__ import annotations

import csv
import hashlib
import math
import statistics
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


HERE = Path(__file__).resolve().parent
SOURCE = HERE / "eta_hajimena_tanjungkarang_2026-12-09_10_all_gps.csv"
OUTPUT = HERE / "eta_preprocessed"

# Documented before these trips in docs/PM_02_Kebutuhan_dan_Batasan.md §1.3.
# Planning reference points, not yet physically verified arrival geofences.
HAJIMENA = (-5.3619361, 105.2253941)
TANJUNG_KARANG = (-5.4092744, 105.2577497)
H_TO_TK = "Hajimena -> Tanjung Karang"
TK_TO_H = "Tanjung Karang -> Hajimena"
DESTINATIONS = {H_TO_TK: ("Tanjung Karang", TANJUNG_KARANG), TK_TO_H: ("Hajimena", HAJIMENA)}
MAIN_RUNS = frozenset({"1.1", "1.2", "2.1", "2.2", "3.1", "3.2"})
CONDITIONAL_RUN = "day-1"
EXCLUDED_RUNS = {"day-2": "vehicle identity and <40 km/h protocol need clarification",
                 "day-3": "GPS does not verify the manually recorded arrival"}
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
ROLLING_WINDOW = 6  # Current fix plus at most five previously received fixes.
FEATURES = (
    "latitude", "longitude", "speed_kmh", "distance_to_destination_m",
    "elapsed_seconds", "hour_of_day", "rolling_avg_speed", "cumulative_distance_m",
)
OUTPUT_FIELDS = (
    "run_id", "direction", "collection_session_id", "destination_name",
    "destination_latitude", "destination_longitude", "observed_wib",
    "available_at_wib", "message_id", "position_age_seconds", *FEATURES,
    "remaining_time_seconds", "label_review_status",
)


def distance_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle distance between WGS84 latitude/longitude pairs, in metres."""
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + (
        math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * 6_371_000 * math.asin(math.sqrt(h))


def load_source() -> tuple[list[dict[str, str]], str]:
    original = SOURCE.read_bytes()
    digest = hashlib.sha256(original).hexdigest()
    with SOURCE.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
    if len(rows) != 792 or len({r["message_id"] for r in rows}) != len(rows):
        raise ValueError("Unexpected source row count or duplicate message_id")
    if {r["run_id"] for r in rows} != MAIN_RUNS | {CONDITIONAL_RUN, *EXCLUDED_RUNS}:
        raise ValueError("Unexpected journey IDs")
    for row in rows:
        if row["direction"] not in DESTINATIONS or row["gps_valid"].lower() not in {"t", "true"}:
            raise ValueError(f"Unexpected direction or invalid GPS: {row['message_id']}")
        start = datetime.strptime(row["start_wib"], TIME_FORMAT)
        finish = datetime.strptime(row["finish_wib"], TIME_FORMAT)
        observed = datetime.strptime(row["observed_wib"], TIME_FORMAT)
        if not start <= observed < finish:
            raise ValueError(f"GPS outside label window: {row['message_id']}")
        lat, lon, speed = (float(row[k]) for k in ("latitude", "longitude", "speed_kmh"))
        if not (-90 <= lat <= 90 and -180 <= lon <= 180 and speed >= 0):
            raise ValueError(f"Invalid GPS value: {row['message_id']}")
    return rows, digest


def make_snapshots(rows: list[dict[str, str]]) -> tuple[list[dict[str, object]], dict[str, Counter[str]]]:
    """Replay each journey in server-receipt order, never using future packets.

    Records sharing a second-level received timestamp are evaluated against only
    earlier seconds plus themselves. This avoids inventing an order that the CSV
    (which omits receipt milliseconds) cannot prove.
    """
    by_run: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        if row["run_id"] in MAIN_RUNS | {CONDITIONAL_RUN}:
            by_run[row["run_id"]].append(row)
    snapshots: list[dict[str, object]] = []
    diagnostics: dict[str, Counter[str]] = {}
    for run_id, run_rows in by_run.items():
        event_buckets: dict[datetime, list[dict[str, str]]] = defaultdict(list)
        for row in run_rows:
            event_buckets[datetime.strptime(row["received_wib"], TIME_FORMAT)].append(row)
        seen: list[tuple[datetime, tuple[float, float], float]] = []
        walked_m = 0.0
        diag: Counter[str] = Counter()
        diagnostics[run_id] = diag
        for available_at in sorted(event_buckets):
            bucket = sorted(event_buckets[available_at], key=lambda row: row["observed_wib"])
            eligible: list[tuple[dict[str, str], datetime, tuple[float, float], float]] = []
            for row in bucket:
                start = datetime.strptime(row["start_wib"], TIME_FORMAT)
                finish = datetime.strptime(row["finish_wib"], TIME_FORMAT)
                observed = datetime.strptime(row["observed_wib"], TIME_FORMAT)
                if available_at >= finish:
                    diag["arrived_after_finish"] += 1
                    continue
                if seen and observed < seen[-1][0]:
                    diag["stale_out_of_order"] += 1
                    continue
                point = (float(row["latitude"]), float(row["longitude"]))
                speed = float(row["speed_kmh"])
                name, target = DESTINATIONS[row["direction"]]
                previous_speeds = [item[2] for item in seen[-(ROLLING_WINDOW - 1):]]
                cumulative = walked_m + (distance_m(seen[-1][1], point) if seen else 0.0)
                elapsed = (observed - start).total_seconds()
                remaining = (finish - observed).total_seconds()
                if elapsed < 0 or remaining <= 0:
                    raise ValueError(f"Invalid start/finish label: {row['message_id']}")
                snapshots.append({
                    "run_id": run_id,
                    "direction": row["direction"],
                    "collection_session_id": row["collection_session_id"],
                    "destination_name": name,
                    "destination_latitude": target[0],
                    "destination_longitude": target[1],
                    "observed_wib": row["observed_wib"],
                    "available_at_wib": row["received_wib"],
                    "message_id": row["message_id"],
                    "position_age_seconds": float(row["receive_lag_seconds"]),
                    "latitude": point[0],
                    "longitude": point[1],
                    "speed_kmh": speed,
                    "distance_to_destination_m": round(distance_m(point, target), 3),
                    "elapsed_seconds": elapsed,
                    "hour_of_day": round(observed.hour + observed.minute / 60 + observed.second / 3600, 6),
                    "rolling_avg_speed": round(statistics.mean((*previous_speeds, speed)), 3),
                    "cumulative_distance_m": round(cumulative, 3),
                    "remaining_time_seconds": remaining,
                    "label_review_status": row["label_review_status"],
                })
                eligible.append((row, observed, point, speed))
            # Only after all snapshots at this rounded receipt second are built
            # may that second's fixes enter the history of later receipt times.
            for _, observed, point, speed in sorted(eligible, key=lambda item: item[1]):
                if seen and observed < seen[-1][0]:
                    diag["stale_same_second"] += 1
                    continue
                if seen:
                    walked_m += distance_m(seen[-1][1], point)
                seen.append((observed, point, speed))
        diag["snapshots"] = sum(item["run_id"] == run_id for item in snapshots)
    return snapshots, diagnostics


def write_csv(path: Path, rows: list[dict[str, object]], fields: tuple[str, ...]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_outputs(rows: list[dict[str, object]], diagnostics: dict[str, Counter[str]], source_hash: str) -> None:
    OUTPUT.mkdir(exist_ok=True)
    by_run = lambda row: (row["observed_wib"], row["run_id"], row["message_id"])
    variants = {
        "base_H_to_TK": sorted((r for r in rows if r["run_id"] in MAIN_RUNS and r["direction"] == H_TO_TK), key=by_run),
        "base_TK_to_H": sorted((r for r in rows if r["run_id"] in MAIN_RUNS and r["direction"] == TK_TO_H), key=by_run),
        "with_day1_TK_to_H": sorted((r for r in rows if r["direction"] == TK_TO_H), key=by_run),
        "base_all": sorted((r for r in rows if r["run_id"] in MAIN_RUNS), key=by_run),
        "with_day1_all": sorted(rows, key=by_run),
    }
    for name, data in variants.items():
        write_csv(OUTPUT / f"{name}.csv", data, OUTPUT_FIELDS)

    stat_fields = ("variant", "feature", "count", "min", "mean", "median", "max")
    stats = []
    for name, data in variants.items():
        for feature in FEATURES:
            values = [float(row[feature]) for row in data]
            stats.append({
                "variant": name, "feature": feature, "count": len(values),
                "min": round(min(values), 3), "mean": round(statistics.mean(values), 3),
                "median": round(statistics.median(values), 3), "max": round(max(values), 3),
            })
    write_csv(OUTPUT / "feature_statistics.csv", stats, stat_fields)
    # Show both directions and all admitted runs, not ten adjacent fixes from
    # the first journey alone.
    ordered_runs = ("1.1", "1.2", "2.1", "2.2", "3.1", "3.2", "day-1")
    examples = [next(r for r in variants["with_day1_all"] if r["run_id"] == run) for run in ordered_runs]
    examples += [next(r for r in reversed(variants["with_day1_all"]) if r["run_id"] == run)
                 for run in ("1.1", "1.2", "day-1")]
    write_csv(OUTPUT / "sample_10_rows.csv", examples, OUTPUT_FIELDS)

    lines = [
        "# Laporan preprocessing ETA dan pemeriksaan data leakage", "",
        f"SHA-256 sumber: `{source_hash}`. CSV sumber hanya dibaca. Belum ada model yang dilatih.", "",
        "## Koordinat tujuan tetap dan keterbatasan label tiba", "",
        f"- Tanjung Karang: `{TANJUNG_KARANG}`; Hajimena: `{HAJIMENA}`. Keduanya berasal dari referensi perencanaan yang sudah ada di `docs/PM_02_Kebutuhan_dan_Batasan.md`, bukan dari titik finis perjalanan pengujian.",
        "- Koordinat tersebut **belum diverifikasi sebagai geofence kedatangan di lapangan**. Label manual `finish_wib` mungkin merujuk tempat berhenti yang berbeda, khususnya di Hajimena. Samakan definisi tiba sebelum menganggap model siap dipakai operasional.",
        "- Arah H→TK dan TK→H dipisah. `day-1` hanya kandidat pembanding; `day-2` ditahan menunggu klarifikasi kendaraan/target kecepatan; `day-3` ditahan karena kedatangannya belum terbukti oleh GPS.", "",
        "## Varian dataset", "",
        "| Nama CSV | Perjalanan | Baris snapshot |", "|---|---|---:|",
    ]
    for name, data in variants.items():
        lines.append(f"| `{name}` | {', '.join(sorted({r['run_id'] for r in data}))} | {len(data)} |")
    lines += ["", "## Jumlah per perjalanan", "", "| Run | Snapshot yang dapat dipakai | Diterima saat/setelah finis | Paket usang tidak berurutan |", "|---|---:|---:|---:|"]
    for run_id in sorted(diagnostics):
        d = diagnostics[run_id]
        lines.append(f"| {run_id} | {d['snapshots']} | {d['arrived_after_finish']} | {d['stale_out_of_order'] + d['stale_same_second']} |")
    lines += ["| day-2 | 0 | — | Ditahan sebelum preprocessing |", "| day-3 | 0 | — | Ditahan sebelum preprocessing |", "",
              "## Fitur model", "", "| Fitur | Arti saat prediksi live |", "|---|---|"]
    descriptions = {
        "latitude": "Latitude titik GPS yang sudah diterima server.",
        "longitude": "Longitude titik GPS yang sudah diterima server.",
        "speed_kmh": "Kecepatan GPS saat itu; nilai >40 km/jam tetap disimpan dan tidak otomatis dianggap rusak.",
        "distance_to_destination_m": "Jarak garis lurus Haversine ke koordinat tujuan referensi tetap, bukan jarak rute jalan.",
        "elapsed_seconds": "Waktu GPS dikurangi waktu start manual; bisa dipakai live hanya jika aplikasi mencatat event start nyata.",
        "hour_of_day": "Jam lokal WIB dalam angka pecahan pada saat GPS mengamati posisi.",
        "rolling_avg_speed": "Rata-rata kecepatan titik kini dan maksimal lima titik yang diterima pada detik-detik sebelumnya; tanpa titik masa depan.",
        "cumulative_distance_m": "Total jarak antar-titik GPS yang sudah diterima sejak start ditambah langkah titik saat ini; tanpa titik masa depan.",
    }
    lines += [f"| `{name}` | {descriptions[name]} |" for name in FEATURES]
    lines += ["", "## Pemeriksaan data leakage dan ketersediaan saat live", "",
              "- Target **satu-satunya** ialah `remaining_time_seconds = finish_wib - observed_wib`. `finish_wib` dan durasi total tidak masuk fitur model.",
              "- Target ini menyatakan sisa waktu **pada saat GPS diamati**, bukan sisa waktu saat paket sampai server. Untuk ETA live yang ditampilkan saat `available_at_wib`, keterlambatan/umur posisi harus diperhitungkan pada evaluasi atau penyesuaian prediksi berikutnya; jangan menyamakan kedua waktu tersebut.",
              "- `available_at_wib` adalah waktu paket diterima server. Snapshot yang diterima saat/setelah finis manual dikeluarkan. Paket dengan detik penerimaan sama dianggap tidak memiliki urutan pasti; satu paket baru masuk riwayat paket lain pada detik penerimaan berikutnya.",
              "- Rolling speed dan cumulative distance hanya menggunakan titik **yang sudah diterima** pada perjalanan yang sama ditambah titik kini. Tidak memakai perjalanan lain atau GPS masa depan.",
              "- `run_id`, `message_id`, `collection_session_id`, `label_review_status`, nama/koordinat tujuan, `observed_wib`, `available_at_wib`, dan `position_age_seconds` adalah metadata keluaran, bukan anggota `FEATURES`.",
              "- `elapsed_seconds` mengasumsikan aplikasi live mengetahui event start; seluruh `trip_id` pada CSV asal kosong. Jangan pasang fitur ini ke produksi sampai event start tersedia.",
              "- `position_age_seconds` adalah metadata dari lag sumber yang lebih presisi. Berguna untuk audit posisi usang, tetapi bukan fitur model tahap ini.",
              "- Evaluasi nanti harus memisahkan train/test berdasarkan **seluruh `run_id` dan arah**. Perjalanan dalam sesi yang sama juga berkorelasi; evaluasi lintas sesi/hari akan lebih ketat tetapi saat ini hanya ada dua sesi dan data sangat terbatas.",
              "- Tidak ada koordinat tujuan yang dihitung dari titik finis perjalanan testing. Koordinat referensi tetap masih perlu verifikasi lapangan.", "",
              "Statistik fitur tersedia di `feature_statistics.csv`; sepuluh contoh dari beberapa perjalanan ada di `sample_10_rows.csv`.", ""]
    (OUTPUT / "preprocessing_report.md").write_text("\n".join(lines), encoding="utf-8")
    print("Source SHA-256:", source_hash)
    for name, data in variants.items():
        print(f"{name}: {len(data)} rows, runs={','.join(sorted({r['run_id'] for r in data}))}")
    for run_id in sorted(diagnostics):
        print(f"{run_id}: {dict(diagnostics[run_id])}")


def main() -> None:
    source_rows, before_hash = load_source()
    snapshots, diagnostics = make_snapshots(source_rows)
    write_outputs(snapshots, diagnostics, before_hash)
    if hashlib.sha256(SOURCE.read_bytes()).hexdigest() != before_hash:
        raise RuntimeError("Source CSV changed during preprocessing")


if __name__ == "__main__":
    main()
