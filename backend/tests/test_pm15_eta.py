"""Unit and integration tests for PM_15 ETA inference, guardrails, and auto-learning."""

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
import joblib
import numpy as np
from sklearn.ensemble import RandomForestRegressor

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from auth import get_current_user
from eta_service import ETARegistry, EXPECTED_FEATURES, predict_target_eta
from eta_trainer import _sha256_file, retrain_from_completed_trips
from main import app


class ETAInferenceTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.art_dir = Path(self.tmpdir.name)
        self.model = RandomForestRegressor(n_estimators=5, max_depth=4, random_state=42)
        rng = np.random.default_rng(42)
        x_dummy = rng.uniform(low=1.0, high=80.0, size=(30, len(EXPECTED_FEATURES))).astype(np.float32)
        y_dummy = (x_dummy[:, 0] * 1.25 / 40.0) * 3600.0
        self.model.fit(x_dummy, y_dummy)

        self.art_path = self.art_dir / "test_rf.joblib"
        joblib.dump(self.model, self.art_path, compress=3)
        self.manifest_path = self.art_dir / "manifest.json"
        self.manifest_path.write_text(
            json.dumps({
                "model_version": "test-rf-v1",
                "artifact_path": "test_rf.joblib",
                "sha256": _sha256_file(self.art_path),
                "features": EXPECTED_FEATURES,
                "local_lampung_calibrated": False,
                "lampung_calibration": {
                    "detour_factor": 1.25,
                    "default_corridor_speed_kmh": 42.0,
                    "hajimena_speed_kmh": 36.0,
                    "kotabumi_speed_kmh": 45.0,
                },
            }),
            encoding="utf-8",
        )
        self.registry = ETARegistry(self.manifest_path)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_valid_fresh_gps_produces_consistent_eta_anchored_on_observed_at(self):
        now = datetime(2026, 12, 3, 2, 0, 10, tzinfo=timezone.utc)
        observed = now - timedelta(seconds=10)
        started = observed - timedelta(minutes=8)

        trip = {"trip_id": "T-1", "status": "active", "started_at": started, "arrived_hajimena_at": None, "ended_at": None}
        loc = {
            "latitude": -5.38, "longitude": 105.24, "speed_kmh": 36.0,
            "observed_at": observed.isoformat().replace("+00:00", "Z"),
            "location_status": "fresh", "gps_status": "valid",
            "source_message_id": "MSG-123",
        }
        history = [
            {"observed_at": started + timedelta(seconds=10), "latitude": -5.40, "longitude": 105.25, "speed_kmh": 35.0},
            {"observed_at": observed, "latitude": -5.38, "longitude": 105.24, "speed_kmh": 36.0},
        ]
        hajimena = {"target_id": 1, "sequence_no": 1, "name": "Hajimena", "latitude": -5.3619, "longitude": 105.2254, "remaining_straight_line_m": 2500.0}
        kotabumi = {"target_id": 2, "sequence_no": 2, "name": "Kotabumi", "latitude": -4.8351, "longitude": 104.8962, "remaining_straight_line_m": 71000.0}

        eta_h = predict_target_eta(trip=trip, target=hajimena, location=loc, gps_history=history, include_internal=True, registry=self.registry, now=now)
        self.assertEqual(eta_h["status"], "predicted")
        self.assertGreaterEqual(eta_h["predicted_duration_seconds"], 0)
        self.assertEqual(eta_h["source_message_id"], "MSG-123")
        arrival_h = datetime.fromisoformat(eta_h["predicted_arrival_at"].replace("Z", "+00:00"))
        self.assertGreaterEqual(arrival_h, observed)
        self.assertEqual(eta_h["predicted_duration_seconds"], max(0, int(round((arrival_h - now).total_seconds()))))

        # Kotabumi >15km pada model belum terkalibrasi lokal memakai guardrail fallback
        eta_k = predict_target_eta(trip=trip, target=kotabumi, location=loc, gps_history=history, include_internal=False, registry=self.registry, now=now)
        self.assertEqual(eta_k["status"], "fallback")
        self.assertEqual(eta_k["method"], "fallback_corridor_speed")
        self.assertNotIn("source_message_id", eta_k)
        self.assertGreater(eta_k["predicted_duration_seconds"], 3600)

    def test_stale_no_update_and_reached_targets_return_unavailable(self):
        now = datetime(2026, 12, 3, 2, 0, 0, tzinfo=timezone.utc)
        trip = {"trip_id": "T-1", "status": "active", "started_at": now - timedelta(minutes=20), "arrived_hajimena_at": now - timedelta(minutes=5), "ended_at": None}
        hajimena = {"sequence_no": 1, "name": "Hajimena", "latitude": -5.3619, "longitude": 105.2254, "remaining_straight_line_m": 50.0}
        kotabumi = {"sequence_no": 2, "name": "Kotabumi", "latitude": -4.8351, "longitude": 104.8962, "remaining_straight_line_m": 60000.0}

        fresh_loc = {"latitude": -5.36, "longitude": 105.22, "speed_kmh": 40.0, "observed_at": now.isoformat().replace("+00:00", "Z"), "location_status": "fresh", "gps_status": "valid"}
        res_h = predict_target_eta(trip=trip, target=hajimena, location=fresh_loc, gps_history=[], registry=self.registry, now=now)
        self.assertEqual(res_h["status"], "unavailable")
        self.assertEqual(res_h["reason"], "target_already_reached")

        for bad_status in ("stale", "no_update", "invalid_timestamp", "no_location"):
            bad_loc = {**fresh_loc, "location_status": bad_status}
            res_k = predict_target_eta(trip=trip, target=kotabumi, location=bad_loc, gps_history=[], registry=self.registry, now=now)
            self.assertEqual(res_k["status"], "unavailable")
            self.assertIsNone(res_k["predicted_duration_seconds"])

    def test_corrupted_or_missing_model_falls_back_safely(self):
        self.art_path.write_bytes(b"corrupted-data")
        bad_reg = ETARegistry(self.manifest_path)
        self.assertFalse(bad_reg.status_snapshot()["loaded"])
        self.assertEqual(bad_reg.load_error, "model_checksum_mismatch")

        now = datetime(2026, 12, 3, 2, 0, 0, tzinfo=timezone.utc)
        trip = {"trip_id": "T-1", "status": "active", "started_at": now - timedelta(minutes=5), "arrived_hajimena_at": None, "ended_at": None}
        loc = {"latitude": -5.38, "longitude": 105.24, "speed_kmh": 40.0, "observed_at": now.isoformat().replace("+00:00", "Z"), "location_status": "fresh", "gps_status": "valid"}
        kotabumi = {"sequence_no": 2, "name": "Kotabumi", "latitude": -4.8351, "longitude": 104.8962, "remaining_straight_line_m": 70000.0}
        res = predict_target_eta(trip=trip, target=kotabumi, location=loc, gps_history=[], registry=bad_reg, now=now)
        self.assertEqual(res["status"], "fallback")
        self.assertEqual(res["reason"], "model_checksum_mismatch")

        # Model hilang & skema salah
        self.art_path.unlink()
        missing_reg = ETARegistry(self.manifest_path)
        self.assertEqual(missing_reg.load_error, "model_artifact_missing")
        res_missing = predict_target_eta(trip=trip, target=kotabumi, location=loc, gps_history=[], registry=missing_reg, now=now)
        self.assertEqual(res_missing["status"], "fallback")
        self.assertEqual(res_missing["reason"], "model_artifact_missing")

        bad_manifest = self.art_dir / "bad_schema.json"
        bad_manifest.write_text(json.dumps({"model_version": "bad", "features": ["wrong_feature"]}), encoding="utf-8")
        schema_reg = ETARegistry(bad_manifest)
        self.assertEqual(schema_reg.load_error, "model_schema_mismatch")

        # Durasi nol dekat titik target tidak negatif
        near_target = {"sequence_no": 1, "name": "Hajimena", "latitude": -5.3619, "longitude": 105.2254, "remaining_straight_line_m": 10.0}
        res_zero = predict_target_eta(trip=trip, target=near_target, location=loc, gps_history=[], registry=missing_reg, now=now)
        self.assertEqual(res_zero["predicted_duration_seconds"], 0)
        self.assertEqual(trip["status"], "active")

    def test_auto_learning_retrain_updates_manifest_and_reloads(self):
        rng = np.random.default_rng(7)
        x_local = rng.uniform(low=1.0, high=80.0, size=(24, len(EXPECTED_FEATURES))).astype(np.float32)
        y_local = (x_local[:, 0] * 1.28 / 44.0) * 3600.0
        fake_stats = {
            "completed_trips_total": 2,
            "valid_labeled_trips": 2,
            "valid_snapshots": 24,
            "calibration": {
                "detour_factor": 1.28,
                "default_corridor_speed_kmh": 44.0,
                "hajimena_speed_kmh": 38.0,
                "kotabumi_speed_kmh": 46.0,
            },
        }
        with patch("eta_trainer.collect_local_labeled_snapshots", return_value=(x_local, y_local, fake_stats)):
            out = retrain_from_completed_trips(trigger_trip_id="TRIP-TEST-2", manifest_path=self.manifest_path)

        self.assertTrue(out["updated"])
        self.assertTrue(out["retrained_model"])
        self.assertEqual(out["model_version"], "lampung-local-rf-v2")
        self.assertTrue((self.art_dir / "eta_previous_manifest.json").exists())
        self.assertTrue((self.art_dir / "eta_lampung_local_v2.joblib").exists())


class AdminLiveTelemetryUITests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_portal_and_admin_telemetry_permissions(self):
        portal = self.client.get("/")
        self.assertEqual(portal.status_code, 200)
        self.assertIn("Live Telemetry Stream (MQTT)", portal.text)

        with patch.dict("os.environ", {"PMTRAVEL_PORTAL_BASE": "/backend"}):
            backend_portal = self.client.get("/backend")
            self.assertEqual(backend_portal.status_code, 200)
            self.assertIn('href="/backend"', backend_portal.text)
            docs_page = self.client.get("/docs")
            self.assertEqual(docs_page.status_code, 200)
            self.assertIn('href="/backend"', docs_page.text)

        self.assertEqual(self.client.get("/api/admin/telemetry/live").status_code, 401)

        app.dependency_overrides[get_current_user] = lambda: {"id": "00000000-0000-0000-0000-000000000001", "email": "op@pm.test", "role": "operator"}
        self.assertEqual(self.client.get("/api/admin/telemetry/live").status_code, 403)

        app.dependency_overrides[get_current_user] = lambda: {"id": "00000000-0000-0000-0000-000000000002", "email": "admin@pm.test", "role": "admin"}
        resp = self.client.get("/api/admin/telemetry/live?limit=5")
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertIn("devices", payload)
        self.assertIn("messages", payload)
        self.assertIn("mqtt_broker_host", payload)


if __name__ == "__main__":
    unittest.main()
