from datetime import datetime, timezone
import logging
import os

from trips_api import router as trips_router
from public_api import router as public_router
from admin_api import router as admin_router
from route_targets_api import router as route_targets_router
from devices_api import router as devices_router
from vehicles_api import router as vehicles_router
from auth import router as auth_router
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, SQLAlchemyError, TimeoutError as PoolTimeoutError

from auth import require_roles
from database import engine, settings
from api_schemas import (
    DatabaseHealthResponse, ErrorResponse, ETAModelStatusResponse,
    ETARetrainResponse, HealthResponse, LiveTelemetryStreamResponse,
    PROTECTED_RESPONSES,
)
from backend_ui import register_backend_ui
from eta_service import get_eta_registry
from eta_two_way import models as get_two_way_models
from eta_trainer import retrain_from_completed_trips
from trip_core import iso

logger = logging.getLogger('pmtravel.api')

OPENAPI_TAGS = [
    {'name': 'Health', 'description': 'Kesehatan proses API dan koneksi PostgreSQL/PostGIS.'},
    {'name': 'Authentication', 'description': 'Login JWT 30 menit dan profil admin/operator.'},
    {'name': 'Vehicles', 'description': 'Armada, penugasan, dan posisi valid terakhir.'},
    {'name': 'Devices', 'description': 'Metadata perangkat; kredensial MQTT tidak dikembalikan.'},
    {'name': 'Route Targets', 'description': 'Konfigurasi dua target untuk trip berikutnya.'},
    {'name': 'Trips', 'description': 'Siklus perjalanan, snapshot target, jarak, dan riwayat GPS internal.'},
    {'name': 'Passenger', 'description': 'Ringkasan aktif melalui kode publik, tanpa ID internal.'},
    {'name': 'Admin', 'description': 'Kantor pusat (Rajabasa): kelola akun operator, blokir akses, dan pantau aktivitas agen.'},
    {'name': 'ETA', 'description': 'Status model ETA (PM_14/PM_15) dan kalibrasi otomatis dari perjalanan lokal.'},
]


app = FastAPI(
    title="PM-TRAVEL Backend API",
    description=(
        'API operasional PM-TRAVEL untuk koridor Tanjung Karang → Hajimena → Kotabumi.\n\n'
        '**Akses:** admin mengelola armada; operator hanya mengakses sumber daya miliknya. '
        'Masuk melalui `/api/auth/login`, lalu masukkan JWT pada **Authorize**. '
        'Penumpang menggunakan kode publik yang hanya berlaku selama trip aktif.\n\n'
        '**Waktu dan jarak:** waktu berzona UTC, usia posisi dihitung dari `observed_at`, '
        'jarak dalam meter. Jarak GPS/garis lurus bukan jarak rute jalan. '
        'ETA menggunakan model ML dan fallback koridor sesuai status integrasi PM_15.'
    ),
    version="0.2.0",
    docs_url=None,
    redoc_url=None,
    openapi_tags=OPENAPI_TAGS,
    swagger_ui_parameters={
        'docExpansion': 'none', 'displayRequestDuration': True, 'filter': True,
        'persistAuthorization': False,
    },
)

register_backend_ui(app, tags=OPENAPI_TAGS)

# ── CORS ─────────────────────────────────────────────────────────────────────
# Izinkan frontend Vite (dev) dan origin produksi mengakses API ini.
# Tambahkan origin produksi di sini bila sudah deploy.
_DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",    # Vite dev server (default)
    "http://127.0.0.1:5173",   # Vite dev server (IP lokal)
    "http://localhost:4173",    # Vite preview build
    "http://127.0.0.1:4173",
    "http://localhost",         # Capacitor Android WebView
    "https://localhost",        # Capacitor WebView (HTTPS scheme)
    "capacitor://localhost",    # Capacitor iOS WebView
    "ionic://localhost",        # Hybrid WebView fallback
]
_extra_origins = [
    origin.strip()
    for origin in os.environ.get("PMTRAVEL_CORS_ORIGINS", "").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=[*_DEFAULT_CORS_ORIGINS, *_extra_origins],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# ─────────────────────────────────────────────────────────────────────────────


@app.exception_handler(OperationalError)
@app.exception_handler(PoolTimeoutError)
async def database_unavailable(request: Request, exc: Exception):
    # Do not log the URL (public trip code), SQL parameters, tokens, or connection string.
    logger.warning('Database connection unavailable: %s', type(exc).__name__)
    return JSONResponse(
        status_code=503,
        content={'detail': 'Layanan data sementara tidak tersedia. Silakan coba kembali.'},
        headers={'Retry-After': '3'},
    )

app.include_router(auth_router)
app.include_router(vehicles_router)
app.include_router(devices_router)
app.include_router(route_targets_router)
app.include_router(trips_router)
app.include_router(public_router)
app.include_router(admin_router)

@app.get("/health", tags=["Health"], response_model=HealthResponse,
         summary="Periksa proses API tanpa menghubungi database")
def health():
    return {
        "status": "ok",
        "service": "pmtravel-backend",
    }


@app.get("/health/db", tags=["Health"], response_model=DatabaseHealthResponse,
         summary="Periksa koneksi PostgreSQL dan ekstensi PostGIS",
         responses={503: {'model': ErrorResponse, 'description': 'Database/PostGIS tidak tersedia.'}})
def database_health():
    try:
        with engine.connect() as connection:
            db_user = connection.execute(
                text("SELECT current_user")
            ).scalar_one()

            postgis_version = connection.execute(
                text("SELECT PostGIS_Version()")
            ).scalar_one()

        return {
            "status": "ok",
            "database": settings.pg_database,
            "user": db_user,
            "postgis": postgis_version,
        }

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        )


@app.on_event("startup")
def load_eta_on_startup():
    get_eta_registry()
    get_two_way_models()


@app.get("/api/eta/status", tags=["ETA"], response_model=ETAModelStatusResponse,
         responses=PROTECTED_RESPONSES,
         summary="Status model ETA aktif dan parameter kalibrasi koridor Lampung")
def eta_status(user=Depends(require_roles('operator', 'admin'))):
    return get_eta_registry().status_snapshot()


@app.post("/api/eta/retrain", tags=["ETA"], response_model=ETARetrainResponse,
          responses=PROTECTED_RESPONSES,
          summary="Jalankan kalibrasi/latihan ulang model ETA dari trip completed lokal")
def eta_retrain(user=Depends(require_roles('admin'))):
    return retrain_from_completed_trips(trigger_trip_id="manual-admin")


@app.get("/api/admin/telemetry/live", tags=["Devices"],
         response_model=LiveTelemetryStreamResponse,
         responses=PROTECTED_RESPONSES,
         summary="Stream pesan telemetri MQTT terbaru untuk monitor admin (tanpa kredensial)")
def admin_live_telemetry(limit: int = Query(default=20, ge=1, le=50),
                         user=Depends(require_roles('admin'))):
    now = datetime.now(timezone.utc)
    with engine.connect() as conn:
        device_rows = conn.execute(text('''
            SELECT d.device_id, v.plate_number, d.is_active,
                   latest.received_at AS last_seen_at,
                   latest.observed_at AS last_observed_at,
                   latest.gps_valid, latest.latitude, latest.longitude,
                   latest.speed_kmh, latest.satellites, latest.hdop,
                   active_trip.trip_id AS active_trip_id
            FROM devices d
            JOIN vehicles v ON v.id = d.vehicle_id
            LEFT JOIN LATERAL (
                SELECT p.received_at, p.observed_at, p.gps_valid,
                       p.latitude, p.longitude, p.speed_kmh, p.satellites, p.hdop
                FROM gps_positions p
                WHERE p.device_id = d.device_id
                ORDER BY p.received_at DESC, p.id DESC
                LIMIT 1
            ) latest ON TRUE
            LEFT JOIN LATERAL (
                SELECT t.trip_id
                FROM trips t
                WHERE t.vehicle_id = d.vehicle_id AND t.status = 'active'
                ORDER BY t.started_at DESC NULLS LAST
                LIMIT 1
            ) active_trip ON TRUE
            ORDER BY d.device_id ASC
        ''')).mappings().all()

        msg_rows = conn.execute(text('''
            SELECT p.id, p.message_id, p.device_id, v.plate_number,
                   p.boot_id, p.sequence_id, p.trip_id,
                   p.observed_at, p.received_at, p.latitude, p.longitude,
                   p.speed_kmh, p.gps_valid, p.satellites, p.hdop, p.raw_payload
            FROM gps_positions p
            LEFT JOIN devices d ON d.device_id = p.device_id
            LEFT JOIN vehicles v ON v.id = d.vehicle_id
            ORDER BY p.received_at DESC, p.id DESC
            LIMIT :limit
        '''), {'limit': limit}).mappings().all()

    devices = []
    for row in device_rows:
        item = dict(row)
        seen = item['last_seen_at']
        age = max(0, int((now - seen).total_seconds())) if seen else None
        item['last_seen_at'] = iso(seen)
        item['last_observed_at'] = iso(item['last_observed_at'])
        item['age_from_received_seconds'] = age
        devices.append(item)

    messages = []
    for row in msg_rows:
        msg = dict(row)
        msg['observed_at'] = iso(msg['observed_at'])
        msg['received_at'] = iso(msg['received_at'])
        msg['raw_payload'] = msg['raw_payload'] if isinstance(msg['raw_payload'], dict) else {}
        messages.append(msg)

    return {
        'server_time': iso(now),
        'mqtt_broker_host': f"{settings.mqtt_host}:{settings.mqtt_port}",
        'devices': devices,
        'messages': messages,
    }
