"""End-to-end tests for Admin HQ (Rajabasa), Operator branches, 6-digit ticket codes, and Passenger view."""
import re
import sys
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from sqlalchemy import text

import admin_api
import auth
import devices_api
import location_service
import main
import public_api
import route_targets_api
import trips_api
import vehicles_api
from database import engine, settings

TEST_SECRET = 'PM3ROLES-isolated-regression-secret-key-not-production'


class TransactionEngine:
    def __init__(self, connection):
        self.connection = connection

    @contextmanager
    def connect(self):
        yield self.connection

    @contextmanager
    def begin(self):
        with self.connection.begin_nested():
            yield self.connection


class ThreeRoleWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if settings.pg_host not in ('127.0.0.1', 'localhost', '::1') or settings.pg_database != 'pmtravel_dev':
            raise RuntimeError('Pengujian hanya diizinkan pada PostgreSQL lokal pmtravel_dev')
        cls.password = 'ThreeRole-TestPass-2026'
        cls.password_hash = auth.hasher.hash(cls.password)

    def setUp(self):
        self.connection = engine.connect()
        self.addCleanup(self.connection.close)
        transaction = self.connection.begin()
        self.addCleanup(transaction.rollback)
        fixture_engine = TransactionEngine(self.connection)
        for module in (admin_api, auth, devices_api, location_service, main,
                       public_api, route_targets_api, trips_api, vehicles_api):
            p = patch.object(module, 'engine', fixture_engine)
            p.start()
            self.addCleanup(p.stop)
        sp = patch.object(auth, 'get_jwt_secret', return_value=TEST_SECRET)
        sp.start()
        self.addCleanup(sp.stop)
        self.client = TestClient(main.app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)

        self.ns = 'QA3R-' + uuid4().hex[:8]
        self.admin_id = str(uuid4())
        self.admin_email = f'admin-{self.ns}@nexus-track.id'
        self.connection.execute(text('''
            INSERT INTO users (id, full_name, email, password_hash, role, agency_branch, is_active)
            VALUES (CAST(:id AS uuid), 'Admin Rajabasa', :email, :hash, 'admin', 'Rajabasa', TRUE)
        '''), {'id': self.admin_id, 'email': self.admin_email, 'hash': self.password_hash})

        login_res = self.client.post('/api/auth/login', json={'email': self.admin_email, 'password': self.password})
        self.assertEqual(login_res.status_code, 200, login_res.text)
        self.admin_headers = {'Authorization': 'Bearer ' + login_res.json()['access_token']}

        self.vehicle_id = str(uuid4())
        self.plate = f'BE {uuid4().hex[:4].upper()}'
        self.connection.execute(text('''
            INSERT INTO vehicles (id, plate_number, display_name, operator_id, is_active)
            VALUES (CAST(:vid AS uuid), :plate, 'Karona Shuttle Hiace', CAST(:owner AS uuid), TRUE)
        '''), {'vid': self.vehicle_id, 'plate': self.plate, 'owner': self.admin_id})

        self.device_id = 'DEV-' + self.ns
        self.connection.execute(text('''
            INSERT INTO devices (device_id, vehicle_id, mqtt_username, is_active)
            VALUES (:did, CAST(:vid AS uuid), :did, TRUE)
        '''), {'did': self.device_id, 'vid': self.vehicle_id})

    def test_admin_manages_operators_and_suspends_bad_actor(self):
        op_email = f'tk-{self.ns}@nexus-track.id'
        created = self.client.post('/api/admin/operators', json={
            'full_name': 'Petugas Agen Tanjung Karang',
            'email': op_email,
            'password': 'OperatorPass123!',
            'agency_branch': 'Tanjung Karang',
            'role': 'operator',
        }, headers=self.admin_headers)
        self.assertEqual(created.status_code, 201, created.text)
        op_data = created.json()
        op_id = op_data['id']
        self.assertEqual(op_data['agency_branch'], 'Tanjung Karang')
        self.assertTrue(op_data['is_active'])

        # Operator logs in cleanly and sees branch detail via /me/detail
        op_login = self.client.post('/api/auth/login', json={'email': op_email, 'password': 'OperatorPass123!'})
        self.assertEqual(op_login.status_code, 200, op_login.text)
        op_headers = {'Authorization': 'Bearer ' + op_login.json()['access_token']}
        detail = self.client.get('/api/auth/me/detail', headers=op_headers)
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()['agency_branch'], 'Tanjung Karang')

        # Operator cannot access admin-only endpoints
        self.assertEqual(self.client.get('/api/admin/operators', headers=op_headers).status_code, 403)
        self.assertEqual(self.client.get('/api/admin/activity', headers=op_headers).status_code, 403)

        # Admin cannot disable self
        self_block = self.client.patch(f'/api/admin/operators/{self.admin_id}/status',
                                       json={'is_active': False}, headers=self.admin_headers)
        self.assertEqual(self_block.status_code, 409)

        # Admin suspends anomalous operator -> immediate JWT block & login denial
        suspended = self.client.patch(f'/api/admin/operators/{op_id}/status', json={
            'is_active': False,
            'reason': 'Laporan transaksi loket tidak sesuai',
        }, headers=self.admin_headers)
        self.assertEqual(suspended.status_code, 200, suspended.text)
        self.assertFalse(suspended.json()['is_active'])

        self.assertEqual(self.client.get('/api/auth/me/detail', headers=op_headers).status_code, 403)
        relogin = self.client.post('/api/auth/login', json={'email': op_email, 'password': 'OperatorPass123!'})
        self.assertEqual(relogin.status_code, 403)

        # Admin reactivates & resets password
        reactivated = self.client.patch(f'/api/admin/operators/{op_id}/status',
                                        json={'is_active': True}, headers=self.admin_headers)
        self.assertTrue(reactivated.json()['is_active'])
        reset = self.client.post(f'/api/admin/operators/{op_id}/reset-password',
                                 json={'new_password': 'NewOpPass456!'}, headers=self.admin_headers)
        self.assertEqual(reset.status_code, 200)
        new_login = self.client.post('/api/auth/login', json={'email': op_email, 'password': 'NewOpPass456!'})
        self.assertEqual(new_login.status_code, 200)

    def test_six_digit_code_from_counter_booking_through_live_two_way_trip(self):
        # Assign vehicle to a Tanjung Karang operator
        op_email = f'agen-tk-{self.ns}@nexus-track.id'
        op_id = self.client.post('/api/admin/operators', json={
            'full_name': 'Loket Tanjung Karang',
            'email': op_email,
            'password': 'OperatorPass123!',
            'agency_branch': 'Tanjung Karang',
        }, headers=self.admin_headers).json()['id']
        self.connection.execute(text('UPDATE vehicles SET operator_id = CAST(:op AS uuid) WHERE id = CAST(:vid AS uuid)'),
                                {'op': op_id, 'vid': self.vehicle_id})
        op_token = self.client.post('/api/auth/login', json={'email': op_email, 'password': 'OperatorPass123!'}).json()['access_token']
        op_headers = {'Authorization': f'Bearer {op_token}'}

        dep_time = datetime.now(timezone.utc) + timedelta(minutes=30)
        created = self.client.post('/api/trips/', json={
            'vehicle_id': self.vehicle_id,
            'eta_route_direction': 'TK_to_H',
            'scheduled_departure_at': dep_time.isoformat(),
            'passenger_count': 5,
        }, headers=op_headers)
        self.assertEqual(created.status_code, 201, created.text)
        trip_id = created.json()['trip_id']
        self.assertEqual(created.json()['agency_branch'], 'Tanjung Karang')
        self.assertEqual(created.json()['passenger_count'], 5)

        # Operator issues 6-digit numeric code while trip is still planned (counter booking)
        issued = self.client.post(f'/api/trips/{trip_id}/public-code', headers=op_headers)
        self.assertEqual(issued.status_code, 200, issued.text)
        code = issued.json()['public_code']
        self.assertRegex(code, r'^\d{6}$')

        # Passenger checks via 6-digit code BEFORE bus departs -> sees planned status, plate & schedule, zero internal IDs
        pub_planned = self.client.get(f'/api/public/trips/{code}')
        self.assertEqual(pub_planned.status_code, 200, pub_planned.text)
        pj = pub_planned.json()
        self.assertEqual(pj['status'], 'planned')
        self.assertEqual(pj['plate_number'], self.plate)
        self.assertEqual(pj['agency_branch'], 'Tanjung Karang')
        self.assertIsNotNone(pj['scheduled_departure_at'])
        self.assertEqual(pj['two_way_eta']['eta_status'], 'no_active_trip')
        for secret_key in ('trip_id', 'vehicle_id', 'operator_id', 'received_at', 'last_seen', 'device_id'):
            self.assertNotIn(secret_key, pj)
            self.assertNotIn(secret_key, pj['two_way_eta'])

        # Operator starts trip -> counter 6-digit code stays active!
        started = self.client.post(f'/api/trips/{trip_id}/start', headers=op_headers)
        self.assertEqual(started.status_code, 200, started.text)

        obs = datetime.now(timezone.utc)
        msg_id = f'{self.ns}-gps-1'
        self.connection.execute(text('''
            INSERT INTO gps_positions(message_id, device_id, boot_id, sequence_id,
                trip_id, observed_at, received_at, latitude, longitude, speed_kmh,
                gps_valid, location, payload_hash, raw_payload)
            VALUES (:m, :d, 'b1', 1, :t, :obs, :rec, -5.3945, 105.2617, 38.0,
                TRUE, ST_SetSRID(ST_MakePoint(105.2617, -5.3945), 4326), :h, CAST('{}' AS jsonb))
        '''), {'m': msg_id, 'd': self.device_id, 't': trip_id, 'obs': obs, 'rec': obs, 'h': msg_id})

        pub_active = self.client.get(f'/api/public/trips/{code}')
        self.assertEqual(pub_active.status_code, 200, pub_active.text)
        aj = pub_active.json()
        self.assertEqual(aj['status'], 'active')
        self.assertEqual(aj['two_way_eta']['eta_status'], 'available')
        self.assertIsNotNone(aj['two_way_eta']['predicted_remaining_minutes'])
        self.assertEqual(aj['plate_number'], self.plate)

        # Admin sees activity across agencies
        activity = self.client.get('/api/admin/activity', headers=self.admin_headers)
        self.assertEqual(activity.status_code, 200)
        self.assertTrue(any(row['trip_id'] == trip_id and row['passenger_count'] == 5 for row in activity.json()))

        # Complete trip -> 6-digit code becomes 404
        ended = self.client.post(f'/api/trips/{trip_id}/complete', headers=op_headers)
        self.assertEqual(ended.status_code, 200)
        self.assertEqual(self.client.get(f'/api/public/trips/{code}').status_code, 404)


if __name__ == '__main__':
    unittest.main()
