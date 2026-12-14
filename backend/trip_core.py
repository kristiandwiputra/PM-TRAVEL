"""Helpers for PM_10. No public access to raw GPS rows."""
import logging
import math
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy import text
from auth import can_view_shared_fleet
from telemetry_status import location_freshness
from eta_service import predict_target_eta
from eta_two_way import predict as predict_two_way

logger = logging.getLogger(__name__)
TWO_WAY_ROUTE_NAMES = {
    'H_to_TK': ('Hajimena', 'Tanjung Karang'),
    'TK_to_H': ('Tanjung Karang', 'Hajimena'),
}


def iso(dt):
    return dt.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z') if dt else None


def owned_trip(conn, trip_id, user, for_update=False):
    q = """
        SELECT t.trip_id, t.vehicle_id::text AS vehicle_id,
               t.operator_id::text AS operator_id,
               t.status, t.started_at, t.ended_at, t.arrived_hajimena_at,
               t.eta_route_direction, t.scheduled_departure_at, t.agency_branch,
               t.passenger_count, (t.public_code_hash IS NOT NULL) AS has_public_code,
               v.plate_number, v.display_name AS vehicle_name,
               v.is_active AS vehicle_is_active
        FROM trips t JOIN vehicles v ON v.id = t.vehicle_id
        WHERE t.trip_id = :trip_id
          AND (:is_admin OR (t.operator_id = CAST(:user_id AS uuid)
              AND v.operator_id = CAST(:user_id AS uuid)))
    """
    if for_update:
        q += ' FOR UPDATE OF t'
    row = conn.execute(text(q), {'trip_id': trip_id,
                                 'is_admin': can_view_shared_fleet(user),
                                 'user_id': user['id']}).mappings().first()
    if row is None:
        raise HTTPException(404, 'Perjalanan tidak ditemukan atau bukan kewenangan akun')
    return dict(row)


def trip_targets(conn, trip_id):
    rows = conn.execute(text('''
        SELECT id AS target_id, sequence_no, name,
               ST_Y(location) AS latitude, ST_X(location) AS longitude
        FROM targets WHERE trip_id = :trip_id ORDER BY sequence_no
    '''), {'trip_id': trip_id}).mappings().all()
    return [dict(r) for r in rows]


def location_for_trip(conn, trip_id, include_internal=False):
    # GPS position must belong to this trip; another trip's vehicle cache is not used.
    # trip_id was validated at ingestion; current device assignment must not erase history.
    valid = conn.execute(text('''
        SELECT p.message_id, p.observed_at, p.received_at, p.latitude, p.longitude,
               p.speed_kmh, p.satellites, p.hdop
        FROM gps_positions p
        WHERE p.trip_id=:trip_id AND p.gps_valid=TRUE
          AND p.observed_at IS NOT NULL AND p.location IS NOT NULL
          AND p.latitude BETWEEN -90 AND 90 AND p.longitude BETWEEN -180 AND 180
        ORDER BY p.observed_at DESC, p.id DESC LIMIT 1
    '''), {'trip_id': trip_id}).mappings().first()
    activity = conn.execute(text('''
        SELECT received_at, gps_valid FROM gps_positions p
        WHERE p.trip_id=:trip_id ORDER BY p.received_at DESC, p.id DESC LIMIT 1
    '''), {'trip_id': trip_id}).mappings().first()
    result = {'latitude': None, 'longitude': None, 'speed_kmh': None,
              'observed_at': None, 'data_age_seconds': None,
              'location_status': 'no_location', 'gps_status': 'no_data'}
    if activity:
        result['gps_status'] = 'valid' if activity['gps_valid'] else 'invalid'
    if valid:
        at = valid['observed_at']
        result.update(latitude=valid['latitude'], longitude=valid['longitude'],
                      speed_kmh=valid['speed_kmh'], observed_at=iso(at))
        result.update(location_freshness(at, has_location=True))
    if include_internal:
        result['received_at'] = iso(valid['received_at']) if valid else None
        result['last_seen'] = iso(activity['received_at']) if activity else None
        result['satellites'] = valid['satellites'] if valid else None
        result['hdop'] = valid['hdop'] if valid else None
        result['source_message_id'] = valid['message_id'] if valid else None
    return result


def distance_for_trip(conn, trip_id, location, targets):
    """Great-circle between GPS fixes, NOT roadway distance or an odometer."""
    traveled = conn.execute(text('''
       WITH fixes AS (
         SELECT p.observed_at, p.id, p.location,
                LAG(p.location) OVER (ORDER BY p.observed_at, p.id) AS prev
         FROM gps_positions p JOIN trips t ON t.trip_id=p.trip_id
         WHERE p.trip_id=:trip_id AND p.gps_valid=TRUE
           AND p.observed_at IS NOT NULL AND p.location IS NOT NULL
           AND p.observed_at >= t.started_at
           AND (t.ended_at IS NULL OR p.observed_at <= t.ended_at)
       )
       SELECT COUNT(*) AS points,
              COALESCE(SUM(ST_DistanceSphere(prev, location)) FILTER
                  (WHERE prev IS NOT NULL), 0) AS meters
       FROM fixes
    '''), {'trip_id': trip_id}).mappings().one()
    # Do not return 0 when GPS telemetry is absent.
    traveled_m = round(float(traveled['meters']), 1) if traveled['points'] >= 2 else None
    remaining = []
    for t in targets:
        meters = None
        if location['latitude'] is not None and location['longitude'] is not None:
            meters = conn.execute(text('''
               SELECT ST_DistanceSphere(
                  ST_SetSRID(ST_MakePoint(:lon,:lat),4326),
                  location
               ) FROM targets WHERE id=:target_id AND trip_id=:trip_id
            '''), {'lon': location['longitude'], 'lat': location['latitude'],
                   'target_id': t['target_id'], 'trip_id': trip_id}).scalar_one()
        remaining.append({'target_id': t['target_id'],
                          'remaining_straight_line_m': round(float(meters), 1)
                          if meters is not None else None})
    return {'traveled_gps_segments_m': traveled_m,
            'traveled_method': 'sum_of_great_circle_distances_between_valid_gps_fixes',
            'traveled_points': traveled['points'],
            'traveled_note': 'Estimasi lintasan dari fix GPS; bukan odometer atau jarak rute jalan. Outlier GPS dapat memengaruhi hasil.',
            'remaining_method': 'great_circle_direct_to_target_not_road_distance',
            'unit': 'meter', 'per_target': remaining}


def valid_gps_history_for_trip(conn, trip):
    if trip['started_at'] is None:
        return []
    ended_filter = ' AND p.observed_at <= :ended_at' if trip['ended_at'] is not None else ''
    params = {'trip_id': trip['trip_id'], 'started_at': trip['started_at']}
    if trip['ended_at'] is not None:
        params['ended_at'] = trip['ended_at']
    rows = conn.execute(text('''
        SELECT p.observed_at, p.latitude, p.longitude, p.speed_kmh
        FROM gps_positions p
        WHERE p.trip_id=:trip_id AND p.gps_valid=TRUE
          AND p.observed_at IS NOT NULL AND p.location IS NOT NULL
          AND p.latitude BETWEEN -90 AND 90 AND p.longitude BETWEEN -180 AND 180
          AND p.observed_at >= :started_at''' + ended_filter + '''
        ORDER BY p.observed_at ASC, p.id ASC
    '''), params).mappings().all()
    return [dict(r) for r in rows]


def trip_view(conn, trip, include_internal=False):
    targets = trip_targets(conn, trip['trip_id'])
    location = location_for_trip(conn, trip['trip_id'], include_internal)
    distances = distance_for_trip(conn, trip['trip_id'], location, targets)
    gps_history = valid_gps_history_for_trip(conn, trip) if location['latitude'] is not None else []
    remaining_by_id = {x['target_id']: x['remaining_straight_line_m']
                       for x in distances.pop('per_target')}
    for t in targets:
        t['remaining_straight_line_m'] = remaining_by_id.get(t['target_id'])
        t['eta'] = predict_target_eta(
            trip=trip,
            target=t,
            location=location,
            gps_history=gps_history,
            include_internal=include_internal,
        )
        if not include_internal:
            t.pop('target_id')
    if include_internal:
        location.pop('source_message_id', None)
    payload = {'status': trip['status'], 'started_at': iso(trip['started_at']),
               'ended_at': iso(trip['ended_at']),
               'arrived_hajimena_at': iso(trip['arrived_hajimena_at']),
               'scheduled_departure_at': iso(trip.get('scheduled_departure_at')),
               'agency_branch': trip.get('agency_branch'),
               'eta_route_direction': trip.get('eta_route_direction'),
               'position': location, 'targets': targets, 'distance': distances}
    route = trip.get('eta_route_direction')
    if route in TWO_WAY_ROUTE_NAMES:
        payload['origin'], payload['destination'] = TWO_WAY_ROUTE_NAMES[route]
    if not include_internal:
        payload['plate_number'] = trip.get('plate_number')
        payload['vehicle_name'] = trip.get('vehicle_name')
        if route in TWO_WAY_ROUTE_NAMES:
            two_way = compute_trip_two_way_eta(conn, trip, include_internal=False)
            payload['two_way_eta'] = two_way
    if include_internal:
        payload.update(trip_id=trip['trip_id'], vehicle_id=trip['vehicle_id'],
                       operator_id=trip['operator_id'], plate_number=trip['plate_number'],
                       passenger_count=int(trip.get('passenger_count') or 0),
                       has_public_code=bool(trip.get('has_public_code')))
    return payload


def compute_trip_two_way_eta(conn, trip, include_internal=True):
    """Compute live two-way Random Forest ETA for operator or sanitized passenger output."""
    now = datetime.now(timezone.utc)
    trip_id = trip['trip_id']
    device = conn.execute(text('''SELECT device_id FROM devices
        WHERE vehicle_id=CAST(:vehicle_id AS uuid) AND is_active=TRUE
        ORDER BY device_id LIMIT 1'''), {'vehicle_id': trip['vehicle_id']}).scalar()
    route = trip.get('eta_route_direction')
    origin, destination = TWO_WAY_ROUTE_NAMES.get(route, (None, None))
    response = {
        'origin': origin,
        'destination': destination,
        'route_direction': route,
        'predicted_remaining_seconds': None,
        'predicted_remaining_minutes': None,
        'estimated_arrival_time': None,
        'gps_observed_at': None,
        'gps_age_seconds': None,
        'prediction_generated_at': iso(now),
        'eta_status': 'unavailable',
        'message': '',
    }
    if include_internal:
        response.update({
            'device_id': device,
            'trip_id': trip_id,
            'model_name': None,
            'model_version': None,
            'gps_received_at': None,
        })
    if route not in TWO_WAY_ROUTE_NAMES:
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
    latest = max(rows, key=lambda r: (r['observed_at'], r['received_at']))
    response['gps_observed_at'] = iso(latest['observed_at'])
    if include_internal:
        response['gps_received_at'] = iso(latest['received_at'])
    age = max(0.0, (now - latest['observed_at']).total_seconds())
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
    response.update(
        predicted_remaining_seconds=result['predicted_remaining_seconds'],
        predicted_remaining_minutes=round(result['predicted_remaining_seconds'] / 60, 2),
        estimated_arrival_time=result['estimated_arrival_time'],
        gps_age_seconds=result['gps_age_seconds'],
        eta_status='delayed' if age > 30 else 'available',
        message='GPS terlambat; ETA dikoreksi usia data' if age > 30 else 'ETA tersedia',
    )
    if include_internal:
        response.update(model_name=result['model_name'], model_version=result['model_version'])
    return response
