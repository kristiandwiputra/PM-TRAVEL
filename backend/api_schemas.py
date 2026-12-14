"""PM_10 request policy and explicit operator/passenger response contracts."""
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

TripStatus = Literal['planned', 'active', 'completed', 'canceled']
LocationStatus = Literal['fresh', 'stale', 'no_update', 'no_location', 'invalid_timestamp']
GpsStatus = Literal['valid', 'invalid', 'no_data']


class RequestModel(BaseModel):
    model_config = ConfigDict(extra='forbid')


class ErrorResponse(BaseModel):
    detail: str


class HealthResponse(BaseModel):
    status: Literal['ok']
    service: str


class DatabaseHealthResponse(BaseModel):
    status: Literal['ok']
    database: str
    user: str
    postgis: str


PROTECTED_RESPONSES = {
    401: {'model': ErrorResponse, 'description': 'Token tidak ada, tidak valid, atau kedaluwarsa.'},
    403: {'model': ErrorResponse, 'description': 'Peran akun tidak diizinkan melakukan tindakan ini.'},
    404: {'model': ErrorResponse, 'description': 'Data tidak ditemukan atau bukan kewenangan akun.'},
    409: {'model': ErrorResponse, 'description': 'Konflik data atau transisi status perjalanan.'},
    503: {'model': ErrorResponse, 'description': 'Koneksi layanan data sementara tidak tersedia.'},
}


class UserProfile(BaseModel):
    id: UUID
    email: str
    role: Literal['operator', 'admin']


class VehicleResponse(BaseModel):
    vehicle_id: UUID
    plate_number: str
    display_name: str | None
    is_active: bool
    operator_id: UUID | None


class VehicleLocationResponse(BaseModel):
    vehicle_id: UUID
    plate_number: str
    latitude: float | None
    longitude: float | None
    observed_at: datetime | None
    received_at: datetime | None
    speed_kmh: float | None
    gps_valid: bool | None = Field(description='Validitas pesan yang mendasari posisi terakhir, bukan pesan terbaru.')
    trip_id: str | None
    last_seen_at: datetime | None
    gps_status: GpsStatus = Field(description='Validitas pesan GPS terakhir berdasarkan waktu penerimaan.')
    data_age_seconds: int | None
    location_status: LocationStatus = Field(description='Usia observed_at: fresh ≤30s, stale >30–60s, no_update >60s.')


class DeviceResponse(BaseModel):
    device_id: str
    vehicle_id: UUID
    is_active: bool


class DeviceDetailResponse(DeviceResponse):
    plate_number: str


class RouteTargetResponse(BaseModel):
    sequence_no: int
    name: str
    latitude: float
    longitude: float
    updated_at: datetime


class TripSummary(BaseModel):
    trip_id: str
    vehicle_id: UUID
    plate_number: str
    status: TripStatus
    started_at: datetime | None
    ended_at: datetime | None
    arrived_hajimena_at: datetime | None


class PassengerPosition(BaseModel):
    latitude: float | None
    longitude: float | None
    speed_kmh: float | None
    observed_at: datetime | None
    data_age_seconds: int | None
    location_status: LocationStatus
    gps_status: GpsStatus


class OperatorPosition(PassengerPosition):
    received_at: datetime | None
    last_seen: datetime | None
    satellites: int | None
    hdop: float | None


ETAStatus = Literal['predicted', 'fallback', 'unavailable']


class PassengerETA(BaseModel):
    status: ETAStatus
    predicted_arrival_at: datetime | None = None
    predicted_duration_seconds: int | None = None
    generated_at: datetime | None = None
    method: str | None = None
    model_version: str | None = None
    reason: str | None = None


class OperatorETA(PassengerETA):
    source_message_id: str | None = None


class PassengerTarget(BaseModel):
    sequence_no: int
    name: str
    latitude: float
    longitude: float
    remaining_straight_line_m: float | None
    eta: PassengerETA


class OperatorTarget(BaseModel):
    target_id: int
    sequence_no: int
    name: str
    latitude: float
    longitude: float
    remaining_straight_line_m: float | None
    eta: OperatorETA


class ETAModelStatusResponse(BaseModel):
    loaded: bool
    load_error: str | None = None
    model_version: str | None = None
    local_lampung_calibrated: bool
    local_trips_count: int
    calibration: dict[str, float]


class ETARetrainResponse(BaseModel):
    updated: bool
    reason: str | None = None
    retrained_model: bool | None = None
    reloaded: bool | None = None
    model_version: str | None = None
    completed_trips_total: int
    valid_labeled_trips: int
    valid_snapshots: int


class TripDistance(BaseModel):
    traveled_gps_segments_m: float | None
    traveled_method: str
    traveled_points: int
    traveled_note: str
    remaining_method: str
    unit: Literal['meter']


class PassengerTripResponse(BaseModel):
    status: Literal['active']
    started_at: datetime | None
    ended_at: datetime | None
    arrived_hajimena_at: datetime | None
    position: PassengerPosition
    targets: list[PassengerTarget]
    distance: TripDistance


class OperatorTripResponse(BaseModel):
    trip_id: str
    vehicle_id: UUID
    operator_id: UUID | None
    plate_number: str
    status: TripStatus
    started_at: datetime | None
    ended_at: datetime | None
    arrived_hajimena_at: datetime | None
    position: OperatorPosition
    targets: list[OperatorTarget]
    distance: TripDistance


class TripCreatedResponse(BaseModel):
    trip_id: str
    vehicle_id: UUID
    status: Literal['planned']
    message: str


class TripStartedResponse(BaseModel):
    trip_id: str
    status: Literal['active']
    public_code: str = Field(description='Kode acak 192-bit; hanya dikembalikan saat mulai. Simpan seperti kunci akses.')
    public_path: str
    warning: str


class TripArrivalResponse(BaseModel):
    trip_id: str
    status: Literal['active']
    arrived_hajimena_at: datetime
    message: str


class TripEndedResponse(BaseModel):
    trip_id: str
    status: Literal['completed', 'canceled']
    ended_at: datetime


class TwoWayETAResponse(BaseModel):
    device_id: str | None
    trip_id: str
    origin: str | None
    destination: str | None
    route_direction: str | None
    predicted_remaining_seconds: float | None
    predicted_remaining_minutes: float | None
    estimated_arrival_time: datetime | None
    model_name: str | None
    model_version: str | None
    gps_observed_at: datetime | None
    gps_received_at: datetime | None
    gps_age_seconds: float | None
    prediction_generated_at: datetime
    eta_status: Literal['available', 'delayed', 'offline', 'invalid_gps',
                        'no_active_trip', 'unsupported_route', 'unavailable', 'arrived', 'error']
    message: str


class GPSHistoryResponse(BaseModel):
    id: int
    observed_at: datetime | None
    received_at: datetime
    latitude: float | None
    longitude: float | None
    speed_kmh: float | None
    gps_valid: bool
    satellites: int | None
    hdop: float | None


class AdminTelemetryMessage(BaseModel):
    id: int
    message_id: str
    device_id: str
    plate_number: str | None = None
    boot_id: str
    sequence_id: int
    trip_id: str | None = None
    observed_at: datetime | None = None
    received_at: datetime
    latitude: float | None = None
    longitude: float | None = None
    speed_kmh: float | None = None
    gps_valid: bool
    satellites: int | None = None
    hdop: float | None = None
    raw_payload: dict[str, Any]


class AdminDeviceActivity(BaseModel):
    device_id: str
    plate_number: str
    is_active: bool
    last_seen_at: datetime | None = None
    last_observed_at: datetime | None = None
    age_from_received_seconds: int | None = None
    gps_valid: bool | None = None
    latitude: float | None = None
    longitude: float | None = None
    speed_kmh: float | None = None
    satellites: int | None = None
    hdop: float | None = None
    active_trip_id: str | None = None


class LiveTelemetryStreamResponse(BaseModel):
    server_time: datetime
    mqtt_broker_host: str
    devices: list[AdminDeviceActivity]
    messages: list[AdminTelemetryMessage]
