"""PM_10 operator/admin API. Protected by user role AND resource ownership."""
import hashlib
import math
import logging
import secrets
from datetime import datetime, timezone
from uuid import UUID, uuid4
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from auth import can_view_shared_fleet, require_roles
from database import engine
from eta_trainer import retrain_from_completed_trips
from trip_core import iso, owned_trip, trip_view
from eta_two_way import models as two_way_models, predict as predict_two_way
from api_schemas import (
    GPSHistoryResponse, OperatorTripResponse, PROTECTED_RESPONSES, RequestModel,
    TripArrivalResponse, TripCreatedResponse, TripEndedResponse,
    TripStartedResponse, TripStatus, TripSummary, TwoWayETAResponse,
)

router = APIRouter(prefix='/api/trips', tags=['Trips'], responses=PROTECTED_RESPONSES)
logger = logging.getLogger(__name__)


@router.get('/{trip_id}/eta', response_model=TwoWayETAResponse,
            summary='ETA dua arah dari GPS trip aktif')
def get_two_way_eta(trip_id: str, user=Depends(require_roles('operator', 'admin'))):
    now = datetime.now(timezone.utc)
    with engine.connect() as conn:
        trip = owned_trip(conn, trip_id, user)
        device = conn.execute(text('''SELECT device_id FROM devices
            WHERE vehicle_id=CAST(:vehicle_id AS uuid) AND is_active=TRUE
            ORDER BY device_id LIMIT 1'''), {'vehicle_id': trip['vehicle_id']}).scalar()
        route = trip['eta_route_direction']
        names = {'H_to_TK': ('Hajimena', 'Tanjung Karang'),
                 'TK_to_H': ('Tanjung Karang', 'Hajimena')}
        origin, destination = names.get(route, (None, None))
        response = {'device_id': device, 'trip_id': trip_id, 'origin': origin,
                    'destination': destination, 'route_direction': route,
                    'predicted_remaining_seconds': None, 'predicted_remaining_minutes': None,
                    'estimated_arrival_time': None, 'model_name': None, 'model_version': None,
                    'gps_observed_at': None, 'gps_received_at': None, 'gps_age_seconds': None,
                    'prediction_generated_at': iso(now), 'eta_status': 'unavailable',
                    'message': ''}
        if route not in names:
            response.update(eta_status='unsupported_route', message='Rute belum didukung model dua arah')
            return response
        if trip['status'] == 'completed':
            response.update(eta_status='arrived', message='Perjalanan telah diselesaikan operator')
            return response
        if trip['status'] != 'active' or trip['started_at'] is None:
            response.update(eta_status='no_active_trip', message='Perjalanan belum aktif')
            return response
        if device is None:
            response.update(message='Tidak ada perangkat aktif pada kendaraan')
            return response
        rows = conn.execute(text('''SELECT p.message_id, p.observed_at, p.received_at,
                   p.latitude, p.longitude, p.speed_kmh, p.gps_valid
            FROM gps_positions p WHERE p.trip_id=:trip_id AND p.device_id=:device_id
              AND p.observed_at >= :started_at AND p.observed_at <= :now
              AND p.received_at <= :now
            ORDER BY p.received_at ASC, p.id ASC'''),
            {'trip_id': trip_id, 'device_id': device,
             'started_at': trip['started_at'], 'now': now}).mappings().all()
    if not rows:
        response.update(message='Belum ada GPS untuk perjalanan aktif')
        return response
    # A buffered old packet must never replace a newer position.
    latest = max(rows, key=lambda r: (r['observed_at'], r['received_at']))
    response.update(gps_observed_at=iso(latest['observed_at']),
                    gps_received_at=iso(latest['received_at']))
    age = max(0.0, (now-latest['observed_at']).total_seconds())
    response['gps_age_seconds'] = round(age, 1)
    if age > 60:
        response.update(eta_status='offline', message='GPS lebih dari 60 detik; ETA tidak tersedia')
        return response
    if (not latest['gps_valid'] or latest['latitude'] is None or latest['longitude'] is None
            or latest['speed_kmh'] is None
            or not all(math.isfinite(float(latest[k])) for k in ('latitude', 'longitude', 'speed_kmh'))
            or not (-90 <= float(latest['latitude']) <= 90 and -180 <= float(latest['longitude']) <= 180)
            or float(latest['speed_kmh']) < 0):
        response.update(eta_status='invalid_gps', message='GPS terbaru tidak valid')
        return response
    seen_ids = set()
    history = []
    for row in rows:
        if row['message_id'] in seen_ids:
            continue
        seen_ids.add(row['message_id'])
        if (row['observed_at'] > latest['observed_at']
                or row['received_at'] > latest['received_at']
                or not row['gps_valid']):
            continue
        if row['latitude'] is None or row['longitude'] is None or row['speed_kmh'] is None:
            continue
        history.append(dict(row))
    # The latest observation can be buffered and arrive out of order. Preserve
    # only historical observations up to it, then compute its current snapshot.
    history = [r for r in history if r['observed_at'] <= latest['observed_at']]
    history.sort(key=lambda r: (r['received_at'], r['observed_at']))
    if history[-1]['message_id'] != latest['message_id']:
        history = [r for r in history if r['observed_at'] < latest['observed_at']] + [dict(latest)]
    try:
        result = predict_two_way(history, trip['started_at'], route, now)
    except Exception:
        logger.exception('ETA inference failed for trip %s', trip_id)
        response.update(eta_status='error', message='Prediksi ETA sementara gagal; coba lagi')
        return response
    response.update({k: result[k] for k in ('predicted_remaining_seconds', 'estimated_arrival_time',
                                            'gps_age_seconds', 'model_name', 'model_version')})
    response['predicted_remaining_minutes'] = round(result['predicted_remaining_seconds']/60, 2)
    response['eta_status'] = 'delayed' if age > 30 else 'available'
    response['message'] = 'GPS terlambat; ETA dikoreksi usia data' if age > 30 else 'ETA tersedia'
    return response


class TripCreate(RequestModel):
    vehicle_id: UUID
    eta_route_direction: Literal['H_to_TK', 'TK_to_H'] | None = None


def require_vehicle(conn, vehicle_id, user, for_update=False):
    sql = '''SELECT id, plate_number, operator_id::text AS operator_id FROM vehicles
             WHERE id=CAST(:vehicle_id AS uuid) AND is_active=TRUE
               AND (:is_admin OR operator_id=CAST(:user_id AS uuid))'''
    if for_update:
        sql += ' FOR UPDATE'
    row = conn.execute(text(sql), {'vehicle_id': str(vehicle_id),
                                  'is_admin': can_view_shared_fleet(user),
                                  'user_id': user['id']}).mappings().first()
    if row is None:
        raise HTTPException(404, 'Kendaraan tidak aktif atau bukan kewenangan akun')
    return row


@router.post('/', status_code=201, response_model=TripCreatedResponse,
             summary='Buat trip planned dan salin kedua target')
def create_trip(payload: TripCreate, user=Depends(require_roles('operator', 'admin'))):
    trip_id = 'TRIP-' + datetime.now(timezone.utc).strftime('%Y%m%d') + '-' + uuid4().hex[:12].upper()
    with engine.begin() as conn:
        vehicle = require_vehicle(conn, payload.vehicle_id, user, for_update=True)
        owner_id = vehicle['operator_id'] if user['role']=='admin' and vehicle['operator_id'] else user['id']
        count = conn.execute(text('SELECT count(*) FROM route_targets WHERE sequence_no IN (1,2)')).scalar_one()
        if payload.eta_route_direction is None and count != 2:
            raise HTTPException(409, 'Konfigurasi dua target belum lengkap; jalankan migrasi PM_10')
        conn.execute(text('''INSERT INTO trips
                (trip_id, vehicle_id, operator_id, started_at, status, eta_route_direction)
                VALUES (:trip_id, CAST(:vehicle_id AS uuid), CAST(:user_id AS uuid), NULL, 'planned', :direction)'''),
                {'trip_id': trip_id, 'vehicle_id': str(payload.vehicle_id), 'user_id': owner_id,
                 'direction': payload.eta_route_direction})
        if payload.eta_route_direction is None:
            conn.execute(text('''INSERT INTO targets (trip_id, name, sequence_no, location)
                SELECT :trip_id, name, sequence_no, location FROM route_targets
                WHERE sequence_no IN (1,2) ORDER BY sequence_no'''), {'trip_id': trip_id})
    return {'trip_id': trip_id, 'status': 'planned', 'vehicle_id': str(payload.vehicle_id),
            'message': 'Salinan target disimpan untuk perjalanan ini'}


@router.get('/', response_model=list[TripSummary], summary='Riwayat perjalanan sesuai kewenangan')
def list_trips(status: TripStatus | None = Query(default=None),
               limit: int = Query(default=20, ge=1, le=100),
               offset: int = Query(default=0, ge=0, le=100000),
               user=Depends(require_roles('operator','admin'))):
    # Avoid untyped NULL parameter in PostgreSQL (:status IS NULL).
    status_filter = ' AND t.status = :status' if status else ''
    params = {'is_admin': can_view_shared_fleet(user), 'user_id': user['id'],
              'limit': limit, 'offset': offset}
    if status:
        params['status'] = status
    with engine.connect() as conn:
        rows = conn.execute(text('''
          SELECT t.trip_id, t.vehicle_id::text AS vehicle_id,
                 v.plate_number, t.status, t.started_at, t.ended_at,
                 t.arrived_hajimena_at
          FROM trips t JOIN vehicles v ON v.id=t.vehicle_id
          WHERE (:is_admin OR (t.operator_id=CAST(:user_id AS uuid)
                  AND v.operator_id=CAST(:user_id AS uuid)))
        ''' + status_filter + '''
          ORDER BY t.started_at DESC NULLS LAST, t.trip_id DESC
          LIMIT :limit OFFSET :offset
        '''), params).mappings().all()
    return [{**dict(r), 'started_at':iso(r['started_at']),
             'ended_at':iso(r['ended_at']),
             'arrived_hajimena_at':iso(r['arrived_hajimena_at'])} for r in rows]


@router.get('/{trip_id}', response_model=OperatorTripResponse,
            summary='Detail perjalanan, posisi, jarak, dan target')
def get_trip(trip_id: str, user=Depends(require_roles('operator','admin'))):
    with engine.connect() as conn:
        trip = owned_trip(conn, trip_id, user)
        return trip_view(conn, trip, include_internal=True)


@router.post('/{trip_id}/start', response_model=TripStartedResponse,
             summary='Mulai perjalanan dan terbitkan kode publik sekali')
def start_trip(trip_id: str, user=Depends(require_roles('operator','admin'))):
    public_code = secrets.token_urlsafe(24)  # 192 bits; returned only once.
    digest = hashlib.sha256(public_code.encode('utf-8')).hexdigest()
    try:
        with engine.begin() as conn:
            trip = owned_trip(conn, trip_id, user, for_update=True)
            if trip['status'] != 'planned':
                raise HTTPException(409, 'Hanya trip planned yang dapat dimulai')
            require_vehicle(conn, trip['vehicle_id'], user, for_update=True)
            conflict = conn.execute(text('''
                SELECT trip_id FROM trips
                WHERE vehicle_id=CAST(:vehicle_id AS uuid) AND status='active'
                LIMIT 1'''), {'vehicle_id':trip['vehicle_id']}).first()
            if conflict:
                raise HTTPException(409, 'Kendaraan sudah memiliki trip aktif')
            conn.execute(text('''UPDATE trips SET status='active', started_at=NOW(),
                 public_code_hash=:digest, ended_at=NULL, arrived_hajimena_at=NULL
                 WHERE trip_id=:trip_id'''), {'digest':digest, 'trip_id':trip_id})
    except IntegrityError as exc:
        raise HTTPException(409,'Kendaraan sudah memiliki trip aktif') from exc
    return {'trip_id':trip_id, 'status':'active','public_code':public_code,
            'public_path':f'/api/public/trips/{public_code}',
            'warning':'Simpan kode ini; tidak bisa dibaca ulang. Kode nonaktif setelah trip selesai.'}


@router.post('/{trip_id}/arrive-hajimena', response_model=TripArrivalResponse,
             summary='Catat tiba Hajimena; perjalanan tetap aktif')
def arrive_hajimena(trip_id: str, user=Depends(require_roles('operator','admin'))):
    with engine.begin() as conn:
        trip = owned_trip(conn, trip_id, user, for_update=True)
        if trip['status'] != 'active':
            raise HTTPException(409,'Hanya trip aktif yang dapat mencatat tiba Hajimena')
        if trip['eta_route_direction'] is not None:
            raise HTTPException(409, 'Gunakan complete untuk perjalanan ETA dua arah')
        if trip['arrived_hajimena_at'] is not None:
            raise HTTPException(409,'Kedatangan Hajimena sudah tercatat')
        at = conn.execute(text('''UPDATE trips SET arrived_hajimena_at=NOW()
            WHERE trip_id=:trip_id RETURNING arrived_hajimena_at'''),
            {'trip_id':trip_id}).scalar_one()
    return {'trip_id':trip_id,'status':'active','arrived_hajimena_at':iso(at),
            'message':'Trip tetap aktif menuju Kotabumi'}


@router.post('/{trip_id}/complete', response_model=TripEndedResponse,
             summary='Selesaikan di Kotabumi setelah Hajimena dan cabut kode publik')
def complete_trip(trip_id: str, background_tasks: BackgroundTasks, user=Depends(require_roles('operator','admin'))):
    with engine.begin() as conn:
        trip = owned_trip(conn, trip_id, user, for_update=True)
        if trip['status'] != 'active':
            raise HTTPException(409,'Hanya trip aktif yang dapat diselesaikan')
        if trip['eta_route_direction'] is None and trip['arrived_hajimena_at'] is None:
            raise HTTPException(409,'Catat tiba Hajimena sebelum menyelesaikan di Kotabumi')
        ended = conn.execute(text('''UPDATE trips
           SET status='completed', ended_at=NOW(), public_code_hash=NULL
           WHERE trip_id=:trip_id RETURNING ended_at'''), {'trip_id':trip_id}).scalar_one()
    if trip['eta_route_direction'] is None:
        background_tasks.add_task(retrain_from_completed_trips, trip_id)
    return {'trip_id':trip_id,'status':'completed','ended_at':iso(ended)}


@router.post('/{trip_id}/cancel', response_model=TripEndedResponse,
             summary='Batalkan perjalanan planned/active dan cabut kode publik')
def cancel_trip(trip_id: str, user=Depends(require_roles('operator','admin'))):
    with engine.begin() as conn:
        trip = owned_trip(conn, trip_id, user, for_update=True)
        if trip['status'] not in ('planned','active'):
            raise HTTPException(409,'Perjalanan sudah selesai/dibatalkan')
        ended = conn.execute(text('''UPDATE trips
          SET status='canceled', ended_at=NOW(), public_code_hash=NULL
          WHERE trip_id=:trip_id RETURNING ended_at'''), {'trip_id':trip_id}).scalar_one()
    return {'trip_id':trip_id,'status':'canceled','ended_at':iso(ended)}


@router.get('/{trip_id}/positions', response_model=list[GPSHistoryResponse],
            summary='Riwayat GPS internal, maksimal 200 baris per permintaan')
def trip_positions(trip_id: str, limit: int=Query(100, ge=1, le=200),
                   offset:int=Query(0,ge=0,le=100000),
                   user=Depends(require_roles('operator','admin'))):
    with engine.connect() as conn:
        owned_trip(conn, trip_id, user)
        rows = conn.execute(text('''
            SELECT p.id, p.observed_at, p.received_at, p.latitude,
                   p.longitude, p.speed_kmh, p.gps_valid, p.satellites, p.hdop
            FROM gps_positions p
            WHERE p.trip_id=:trip_id
            ORDER BY p.received_at DESC,p.id DESC
            LIMIT :limit OFFSET :offset'''),
            {'trip_id':trip_id,'limit':limit,'offset':offset}).mappings().all()
    return [{'id':r['id'],'observed_at':iso(r['observed_at']),
             'received_at':iso(r['received_at']),
             'latitude':r['latitude'],'longitude':r['longitude'],
             'speed_kmh':r['speed_kmh'],'gps_valid':r['gps_valid'],
             'satellites':r['satellites'],'hdop':r['hdop']} for r in rows]
