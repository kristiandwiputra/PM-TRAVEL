"""Real frozen-artifact contract and independent replay checks (no DB writes)."""
import csv
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from eta_two_way import FEATURES, features_for, models, predict
from trips_api import get_two_way_eta


class TwoWayETA(unittest.TestCase):
    def _endpoint(self, status='active', direction='TK_to_H', age=5, valid=True):
        now = datetime.now(timezone.utc)
        trip = {'trip_id': 'T-1', 'vehicle_id': '00000000-0000-0000-0000-000000000001',
                'status': status, 'eta_route_direction': direction,
                'started_at': now-timedelta(minutes=5)}
        row = {'message_id': 'm1', 'observed_at': now-timedelta(seconds=age),
               'received_at': now-timedelta(seconds=2), 'latitude': -5.408,
               'longitude': 105.256, 'speed_kmh': 22., 'gps_valid': valid}
        conn = MagicMock()
        conn.execute.side_effect = [MagicMock(scalar=lambda: 'PMT-001'),
                                    MagicMock(mappings=lambda: MagicMock(all=lambda: [row]))]
        manager = MagicMock()
        manager.__enter__.return_value = conn
        with patch('trips_api.engine.connect', return_value=manager), \
             patch('trips_api.owned_trip', return_value=trip):
            return get_two_way_eta('T-1', user={'id': 'test', 'role': 'admin'})

    def test_endpoint_statuses(self):
        self.assertEqual(self._endpoint()['eta_status'], 'available')
        self.assertEqual(self._endpoint(age=40)['eta_status'], 'delayed')
        self.assertEqual(self._endpoint(age=70)['eta_status'], 'offline')
        self.assertEqual(self._endpoint(valid=False)['eta_status'], 'invalid_gps')
        self.assertEqual(self._endpoint(status='planned')['eta_status'], 'no_active_trip')
        self.assertEqual(self._endpoint(status='completed')['eta_status'], 'arrived')
        self.assertEqual(self._endpoint(direction=None)['eta_status'], 'unsupported_route')

    def test_inference_error_is_explicit_and_does_not_expose_exception(self):
        with patch('trips_api.predict_two_way', side_effect=RuntimeError('internal diagnostic')):
            response = self._endpoint()
        self.assertEqual(response['eta_status'], 'error')
        self.assertIsNone(response['estimated_arrival_time'])
        self.assertNotIn('internal diagnostic', response['message'])

    def test_both_real_artifacts_and_feature_contract(self):
        loaded = models()
        self.assertEqual(set(loaded), {'H_to_TK', 'TK_to_H'})
        for model, metadata, _ in loaded.values():
            self.assertEqual(tuple(metadata['features_in_order']), FEATURES)
            self.assertGreater(float(model.predict(np.ones((1, 8)))[0]), 0)

    def test_causal_history_and_live_age(self):
        start = datetime.fromisoformat('2026-12-14T02:11:00+07:00')
        history = [dict(observed_at='2026-12-14T02:11:07+07:00', latitude=-5.409,
                        longitude=105.257, speed_kmh=20),
                   dict(observed_at='2026-12-14T02:11:17+07:00', latitude=-5.408,
                        longitude=105.256, speed_kmh=30)]
        feature = features_for(history, start, 'TK_to_H')
        self.assertEqual(len(feature), 8)
        self.assertEqual(feature[4], 17)
        self.assertEqual(feature[6], 25)
        self.assertGreater(feature[7], 0)
        at = datetime.fromisoformat('2026-12-14T02:11:25+07:00')
        result = predict(history, start, 'TK_to_H', at)
        self.assertEqual(result['gps_age_seconds'], 8)
        self.assertEqual(result['model_name'], 'RandomForestRegressor')

    def test_independent_predictions_use_unchanged_models(self):
        folder = BACKEND / 'experiments/eta_independent_2026-12-14'
        with (folder / 'features.csv').open(encoding='utf-8', newline='') as file:
            features = list(csv.DictReader(file))
        with (folder / 'predictions.csv').open(encoding='utf-8', newline='') as file:
            predictions = {(r['run_id'], r['message_id']): r for r in csv.DictReader(file)
                           if r['model'] == 'random_forest'}
        self.assertEqual(len(features), 132)
        for row in features:
            direction = 'H_to_TK' if row['run_id'].endswith('H_to_TK') else 'TK_to_H'
            vector = np.array([[float(row[name]) for name in FEATURES]])
            expected = max(0, float(models()[direction][0].predict(vector)[0]))
            actual = float(predictions[(row['run_id'], row['message_id'])]['predicted_observed_seconds'])
            self.assertAlmostEqual(expected, actual, places=6)

    def test_replay_feature_vectors_match_previous_experiment(self):
        folder = BACKEND / 'experiments/eta_independent_2026-12-14'
        with (folder / 'features.csv').open(encoding='utf-8', newline='') as file:
            rows = list(csv.DictReader(file))
        for current in rows:
            direction = 'H_to_TK' if current['run_id'].endswith('H_to_TK') else 'TK_to_H'
            started = datetime.fromisoformat(current['observed_wib']) - timedelta(seconds=float(current['elapsed_seconds']))
            known = [row for row in rows if row['run_id'] == current['run_id']
                     and datetime.fromisoformat(row['available_at_wib']) <= datetime.fromisoformat(current['available_at_wib'])
                     and row['message_id'] != current['message_id']]
            known.sort(key=lambda row: row['available_at_wib'])
            known.append(current)
            history = [dict(observed_at=row['observed_wib'], received_at=row['available_at_wib'],
                            latitude=row['latitude'], longitude=row['longitude'], speed_kmh=row['speed_kmh'])
                       for row in known]
            result = features_for(history, started, direction)
            for name, value in zip(FEATURES, result):
                self.assertAlmostEqual(value, float(current[name]), delta=.001,
                                       msg=f"{current['run_id']} {current['message_id']} {name}")


if __name__ == '__main__':
    unittest.main()
