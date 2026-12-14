"""Admin HQ (Rajabasa) account management and live fleet/operator oversight APIs."""
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from api_schemas import (
    AdminActivityItem,
    AdminOperatorBranchRequest,
    AdminOperatorCreateRequest,
    AdminOperatorPasswordRequest,
    AdminOperatorStatusRequest,
    AdminOperatorSummary,
    PROTECTED_RESPONSES,
)
from auth import hasher, require_roles
from database import engine
from trip_core import iso

router = APIRouter(prefix='/api/admin', tags=['Admin'], responses=PROTECTED_RESPONSES)


def _format_operator_row(row) -> dict:
    item = dict(row)
    item['created_at'] = iso(item.get('created_at'))
    item['updated_at'] = iso(item.get('updated_at'))
    item['active_trips_count'] = int(item.get('active_trips_count') or 0)
    item['total_trips_count'] = int(item.get('total_trips_count') or 0)
    return item


def _fetch_operator_by_id(conn, user_id: str) -> dict:
    row = conn.execute(text('''
        SELECT u.id::text AS id, u.full_name, u.email, u.role, u.agency_branch,
               u.is_active, u.suspended_reason, u.created_at, u.updated_at,
               COUNT(t.trip_id) FILTER (WHERE t.status = 'active') AS active_trips_count,
               COUNT(t.trip_id) AS total_trips_count
        FROM users u
        LEFT JOIN trips t ON t.operator_id = u.id
        WHERE u.id = CAST(:user_id AS uuid)
        GROUP BY u.id
    '''), {'user_id': user_id}).mappings().first()
    if row is None:
        raise HTTPException(404, 'Akun operator atau admin tidak ditemukan')
    return _format_operator_row(row)


@router.get('/operators', response_model=list[AdminOperatorSummary],
            summary='Daftar akun operator agen dan admin')
def list_operators(user=Depends(require_roles('admin'))):
    with engine.connect() as conn:
        rows = conn.execute(text('''
            SELECT u.id::text AS id, u.full_name, u.email, u.role, u.agency_branch,
                   u.is_active, u.suspended_reason, u.created_at, u.updated_at,
                   COUNT(t.trip_id) FILTER (WHERE t.status = 'active') AS active_trips_count,
                   COUNT(t.trip_id) AS total_trips_count
            FROM users u
            LEFT JOIN trips t ON t.operator_id = u.id
            GROUP BY u.id
            ORDER BY CASE WHEN u.role = 'admin' THEN 0 ELSE 1 END, u.created_at DESC
        ''')).mappings().all()
    return [_format_operator_row(r) for r in rows]


@router.post('/operators', status_code=201, response_model=AdminOperatorSummary,
             summary='Buat akun operator agen baru atau admin')
def create_operator(payload: AdminOperatorCreateRequest, user=Depends(require_roles('admin'))):
    new_id = str(uuid4())
    email = payload.email.strip().lower()
    password_hash = hasher.hash(payload.password)
    try:
        with engine.begin() as conn:
            conn.execute(text('''
                INSERT INTO users (id, full_name, email, password_hash, role, is_active, agency_branch)
                VALUES (CAST(:id AS uuid), :full_name, :email, :password_hash, :role, TRUE, :branch)
            '''), {
                'id': new_id,
                'full_name': payload.full_name.strip(),
                'email': email,
                'password_hash': password_hash,
                'role': payload.role,
                'branch': payload.agency_branch,
            })
            return _fetch_operator_by_id(conn, new_id)
    except IntegrityError as exc:
        raise HTTPException(409, f'Email {email} sudah terdaftar') from exc


@router.patch('/operators/{user_id}/status', response_model=AdminOperatorSummary,
              summary='Aktifkan atau nonaktifkan/blokir akun operator')
def set_operator_status(user_id: UUID, payload: AdminOperatorStatusRequest,
                        user=Depends(require_roles('admin'))):
    target_id = str(user_id)
    if target_id == user['id'] and not payload.is_active:
        raise HTTPException(409, 'Admin tidak dapat menonaktifkan akunnya sendiri')
    reason = None if payload.is_active else ((payload.reason or '').strip() or 'Dinonaktifkan oleh Admin Pusat Rajabasa')
    with engine.begin() as conn:
        updated = conn.execute(text('''
            UPDATE users
            SET is_active = :is_active,
                suspended_reason = :reason,
                updated_at = NOW()
            WHERE id = CAST(:id AS uuid)
            RETURNING id::text AS id
        '''), {'id': target_id, 'is_active': payload.is_active, 'reason': reason}).first()
        if updated is None:
            raise HTTPException(404, 'Akun tidak ditemukan')
        return _fetch_operator_by_id(conn, target_id)


@router.patch('/operators/{user_id}/branch', response_model=AdminOperatorSummary,
              summary='Ubah cabang agen akun operator')
def set_operator_branch(user_id: UUID, payload: AdminOperatorBranchRequest,
                        user=Depends(require_roles('admin'))):
    target_id = str(user_id)
    with engine.begin() as conn:
        updated = conn.execute(text('''
            UPDATE users
            SET agency_branch = :branch,
                updated_at = NOW()
            WHERE id = CAST(:id AS uuid)
            RETURNING id::text AS id
        '''), {'id': target_id, 'branch': payload.agency_branch}).first()
        if updated is None:
            raise HTTPException(404, 'Akun tidak ditemukan')
        return _fetch_operator_by_id(conn, target_id)


@router.post('/operators/{user_id}/reset-password', response_model=AdminOperatorSummary,
             summary='Atur ulang kata sandi akun operator')
def reset_operator_password(user_id: UUID, payload: AdminOperatorPasswordRequest,
                            user=Depends(require_roles('admin'))):
    target_id = str(user_id)
    password_hash = hasher.hash(payload.new_password)
    with engine.begin() as conn:
        updated = conn.execute(text('''
            UPDATE users
            SET password_hash = :password_hash,
                updated_at = NOW()
            WHERE id = CAST(:id AS uuid)
            RETURNING id::text AS id
        '''), {'id': target_id, 'password_hash': password_hash}).first()
        if updated is None:
            raise HTTPException(404, 'Akun tidak ditemukan')
        return _fetch_operator_by_id(conn, target_id)


@router.get('/activity', response_model=list[AdminActivityItem],
            summary='Pantau aktivitas perjalanan seluruh agen secara langsung')
def admin_trip_activity(limit: int = Query(default=40, ge=1, le=100),
                        user=Depends(require_roles('admin'))):
    with engine.connect() as conn:
        rows = conn.execute(text('''
            SELECT t.trip_id, v.plate_number, t.status, t.eta_route_direction,
                   COALESCE(t.agency_branch, u.agency_branch) AS agency_branch,
                   t.passenger_count, t.scheduled_departure_at, t.started_at, t.ended_at,
                   u.email AS operator_email, u.full_name AS operator_name,
                   u.is_active AS operator_active
            FROM trips t
            JOIN vehicles v ON v.id = t.vehicle_id
            LEFT JOIN users u ON u.id = t.operator_id
            ORDER BY COALESCE(t.started_at, t.scheduled_departure_at) DESC NULLS LAST,
                     t.trip_id DESC
            LIMIT :limit
        '''), {'limit': limit}).mappings().all()
    return [{
        **dict(r),
        'scheduled_departure_at': iso(r['scheduled_departure_at']),
        'started_at': iso(r['started_at']),
        'ended_at': iso(r['ended_at']),
    } for r in rows]
