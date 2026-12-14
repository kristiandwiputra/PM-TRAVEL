"""Planned and active trips can be viewed with a 6-digit ticket code (or legacy token)."""
import hashlib
import re
from fastapi import APIRouter, HTTPException
from sqlalchemy import text
from database import engine
from trip_core import trip_view
from api_schemas import ErrorResponse, PassengerTripResponse

router = APIRouter(prefix='/api/public', tags=['Passenger'])


@router.get('/trips/{code}', response_model=PassengerTripResponse,
            summary='Ringkasan perjalanan terjadwal/aktif untuk penumpang',
            description='Tanpa login; memerlukan kode 6 digit dari loket operator. Tidak mengembalikan ID internal atau riwayat GPS.',
            responses={404: {'model': ErrorResponse, 'description': 'Kode salah, dicabut, atau perjalanan tidak aktif.'},
                       503: {'model': ErrorResponse, 'description': 'Koneksi layanan data sementara tidak tersedia.'}})
def passenger_trip(code: str):
    clean = code.strip()
    if not re.fullmatch(r'(?:[0-9]{6}|[A-Za-z0-9_-]{25,80})', clean):
        raise HTTPException(404, 'Kode perjalanan tidak berlaku')
    digest = hashlib.sha256(clean.encode('utf-8')).hexdigest()
    with engine.connect() as conn:
        row = conn.execute(text('''
          SELECT t.trip_id, t.status, t.started_at, t.ended_at,
                 t.arrived_hajimena_at, t.eta_route_direction,
                 t.scheduled_departure_at, t.agency_branch,
                 t.vehicle_id::text AS vehicle_id,
                 t.operator_id::text AS operator_id,
                 v.plate_number, v.display_name AS vehicle_name
          FROM trips t JOIN vehicles v ON v.id=t.vehicle_id
          WHERE t.public_code_hash=:digest AND t.status IN ('planned', 'active')
        '''), {'digest':digest}).mappings().first()
        if row is None:
            raise HTTPException(404, 'Kode perjalanan tidak berlaku atau perjalanan selesai')
        return trip_view(conn, dict(row), include_internal=False)
