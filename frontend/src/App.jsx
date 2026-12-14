import { useEffect, useMemo, useRef, useState } from 'react'
import gsap from 'gsap'
import {
  Activity, AlertTriangle, ArrowRight, ArrowUpRight, Ban, BusFront, Check, CheckCircle2, ChevronDown, ChevronUp, CircleHelp, Clock3,
  Compass, Copy, Eye, EyeOff, FileText, Gauge, KeyRound, LayoutDashboard, ListFilter, LoaderCircle, LockKeyhole, LogOut, Mail, MapPin,
  Maximize2, Menu, Minimize2, Navigation, Play, Plus, RadioTower, RefreshCw, Route, Search, Settings2, ShieldAlert, ShieldCheck, Ticket,
  UserCheck, UserPlus, Users, UserX, WifiOff, X, Zap,
} from 'lucide-react'
import { motion, AnimatePresence } from 'motion/react'
import { CircleMarker, MapContainer, Marker, Polyline, Popup, TileLayer, Tooltip, useMap } from 'react-leaflet'
import L from 'leaflet'
import {
  ApiError, ETA_POLL_INTERVAL_MS, arriveHajimena, cancelTrip, completeTrip, createOperator, createTrip,
  extractTripCode, getProfileDetail, getPublicTrip, getTrip, getTripEta, getTripPositions,
  issuePublicCode, listAdminActivity, listOperators, listTrips, loadDashboard, login, REFRESH_INTERVAL_MS,
  resetOperatorPassword, setOperatorBranch, setOperatorStatus, startTrip, updateTripSchedule,
} from './api'
import 'leaflet/dist/leaflet.css'
import './App.css'

// Titik awal referensi Karona Travel (Pasar Tengah, Jl. Kota Raja No. 27, Tanjung Karang).
// Titik naik resmi kendaraan harus diverifikasi oleh operator di lapangan.
const routeOrigin = { name: 'Karona Travel (Tanjung Karang)', position: [-5.4092744, 105.2577497] }
const defaultTargets = [
  { name: 'Karona Shuttle (Hajimena)', position: [-5.3619361, 105.2253941] },
  { name: 'Karona Kotabumi', position: [-4.8351362, 104.8962439] },
]
const mapPointLabels = {
  Hajimena: 'Karona Shuttle (Hajimena)',
  Kotabumi: 'Karona Kotabumi',
}

// Koordinat jalan utama Bandar Lampung (Jl. Kota Raja -> Z.A. Pagar Alam -> Lintas Sumatera -> Hajimena)
// sebagai rute cadangan apabila layanan routing OSRM sedang tidak terjangkau.
const KARONA_ROAD_WAYPOINTS = [
  [-5.409417, 105.257702],
  [-5.409251, 105.257207],
  [-5.407885, 105.257558],
  [-5.403861, 105.259916],
  [-5.400976, 105.260777],
  [-5.394553, 105.261767],
  [-5.389245, 105.261923],
  [-5.383824, 105.26038],
  [-5.382522, 105.258808],
  [-5.379998, 105.253794],
  [-5.376889, 105.249915],
  [-5.375965, 105.247448],
  [-5.37564, 105.244839],
  [-5.373296, 105.240757],
  [-5.36904, 105.236884],
  [-5.368225, 105.235469],
  [-5.366903, 105.23128],
  [-5.364348, 105.22764],
  [-5.361846, 105.225333],
]

const ROAD_ROUTE_CACHE = new Map()

function haversineMeters(a, b) {
  if (!a || !b) return 0
  const toRad = (deg) => (deg * Math.PI) / 180
  const dLat = toRad(b[0] - a[0])
  const dLng = toRad(b[1] - a[1])
  const s1 = Math.sin(dLat / 2)
  const s2 = Math.sin(dLng / 2)
  const h = s1 * s1 + Math.cos(toRad(a[0])) * Math.cos(toRad(b[0])) * s2 * s2
  return 6371000 * 2 * Math.atan2(Math.sqrt(h), Math.sqrt(1 - h))
}

function bearingDegrees(from, to) {
  if (!from || !to) return 0
  const toRad = (deg) => (deg * Math.PI) / 180
  const toDeg = (rad) => (rad * 180) / Math.PI
  const lat1 = toRad(from[0])
  const lat2 = toRad(to[0])
  const dLng = toRad(to[1] - from[1])
  const y = Math.sin(dLng) * Math.cos(lat2)
  const x = Math.cos(lat1) * Math.sin(lat2) - Math.sin(lat1) * Math.cos(lat2) * Math.cos(dLng)
  return (toDeg(Math.atan2(y, x)) + 360) % 360
}

function shortestHeadingTarget(currentAngle, targetHeading) {
  const normCurrent = ((currentAngle % 360) + 360) % 360
  const normTarget = ((targetHeading % 360) + 360) % 360
  let delta = normTarget - normCurrent
  if (delta > 180) delta -= 360
  if (delta < -180) delta += 360
  return currentAngle + delta
}

function createDirectionalVehicleIcon(tone = 'mint') {
  const strokeColor = tone === 'amber' ? '#b48936' : tone === 'rose' ? '#a58a82' : '#1e6b52'
  const beamColor = tone === 'amber' ? 'rgba(245, 158, 11, 0.22)' : tone === 'rose' ? 'rgba(225, 109, 86, 0.18)' : 'rgba(14, 165, 233, 0.25)'
  const arrowColor = tone === 'amber' ? '#d97706' : tone === 'rose' ? '#c2410c' : '#0ea5e9'
  const modifier = tone === 'mint' ? '' : ` pm-nav-marker--${tone}`
  const html = `<div class="pm-nav-marker${modifier}" aria-hidden="true">
    <span class="pm-nav-pulse"></span>
    <span class="pm-nav-rotator">
      <svg viewBox="0 0 64 64" width="56" height="56" fill="none">
        <path d="M18 6 L46 6 L37 25 L27 25 Z" fill="${beamColor}" />
        <path d="M32 5 L38 14 L34 14 L34 19 L30 19 L30 14 L26 14 Z" fill="${arrowColor}" stroke="#ffffff" stroke-width="1.2" stroke-linejoin="round" />
        <rect x="22" y="19" width="20" height="31" rx="7" fill="#ffffff" stroke="${strokeColor}" stroke-width="2.2" />
        <path d="M24.5 27 C24.5 23.2 27.5 21.5 32 21.5 C36.5 21.5 39.5 23.2 39.5 27 L38 30.5 L26 30.5 Z" fill="#19382b" />
        <rect x="25.5" y="33" width="13" height="10" rx="2.5" fill="#d9e7dc" stroke="#9bb7a5" stroke-width="0.9" />
        <path d="M26 45 L38 45 L37 47.5 L27 47.5 Z" fill="#324c3d" />
        <circle cx="25.5" cy="21" r="1.4" fill="#fde047" />
        <circle cx="38.5" cy="21" r="1.4" fill="#fde047" />
        <rect x="24.5" y="48.5" width="4" height="1.5" rx="0.7" fill="#ef4444" />
        <rect x="35.5" y="48.5" width="4" height="1.5" rx="0.7" fill="#ef4444" />
      </svg>
    </span>
  </div>`
  return L.divIcon({
    className: 'pm-vehicle-marker',
    html,
    iconSize: [56, 56],
    iconAnchor: [28, 28],
  })
}

function useRoadNavigationRoute({ active, startPos, destinationPos, fallbackCoordinates = null }) {
  const isActive = Boolean(active && startPos && destinationPos)
  const routeKey = isActive
    ? `${startPos[0].toFixed(3)},${startPos[1].toFixed(3)}->${destinationPos[0].toFixed(4)},${destinationPos[1].toFixed(4)}`
    : ''
  const [routeState, setRouteState] = useState({
    key: '',
    coordinates: [],
    distanceMeters: null,
  })

  useEffect(() => {
    if (!isActive || !routeKey) return undefined
    const cached = ROAD_ROUTE_CACHE.get(routeKey)
    let cancelled = false
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 6000)

    async function resolveRoute() {
      if (cached) {
        await Promise.resolve()
        if (!cancelled) {
          setRouteState({ key: routeKey, coordinates: cached.coordinates, distanceMeters: cached.distanceMeters })
        }
        return
      }
      try {
        const url = `https://router.project-osrm.org/route/v1/driving/${startPos[1]},${startPos[0]};${destinationPos[1]},${destinationPos[0]}?overview=full&geometries=geojson`
        const response = await fetch(url, { signal: controller.signal })
        if (!response.ok) return
        const payload = await response.json()
        const route = payload?.routes?.[0]
        const rawCoords = route?.geometry?.coordinates
        if (Array.isArray(rawCoords) && rawCoords.length >= 2 && !cancelled) {
          const coords = rawCoords.map(([lng, lat]) => [lat, lng])
          const entry = { coordinates: coords, distanceMeters: route.distance ?? null }
          if (ROAD_ROUTE_CACHE.size >= 40) {
            const firstKey = ROAD_ROUTE_CACHE.keys().next().value
            ROAD_ROUTE_CACHE.delete(firstKey)
          }
          ROAD_ROUTE_CACHE.set(routeKey, entry)
          setRouteState({ key: routeKey, ...entry })
        }
      } catch {
        // Pertahankan rute cadangan jalan raya bila OSRM timeout / offline.
      } finally {
        clearTimeout(timer)
      }
    }

    void resolveRoute()
    return () => {
      cancelled = true
      clearTimeout(timer)
      controller.abort()
    }
  }, [isActive, routeKey, startPos, destinationPos])

  if (!isActive) return { coordinates: [], distanceMeters: null }
  if (routeState.key === routeKey && routeState.coordinates.length >= 2) {
    return { coordinates: routeState.coordinates, distanceMeters: routeState.distanceMeters }
  }
  const fallback = fallbackCoordinates?.length >= 2 ? fallbackCoordinates : [startPos, destinationPos]
  return { coordinates: fallback, distanceMeters: null }
}

const AGENCY_BRANCHES = ['Tanjung Karang', 'Hajimena', 'Kotabumi', 'Rajabasa']

function toWibInputValue(value) {
  const date = value ? new Date(value) : new Date(Date.now() + 30 * 60000)
  if (Number.isNaN(date.getTime())) return ''
  const wibMs = date.getTime() + 7 * 3600000
  return new Date(wibMs).toISOString().slice(0, 16)
}

function fromWibInputValue(str) {
  if (!str) return null
  const date = new Date(`${str}:00+07:00`)
  return Number.isNaN(date.getTime()) ? null : date.toISOString()
}

const baseNavigation = [
  { name: 'Dashboard', icon: LayoutDashboard },
  { name: 'Pemantauan', icon: MapPin },
  { name: 'Kendaraan', icon: BusFront },
  { name: 'Perjalanan', icon: Route },
  { name: 'Kelola Operator', icon: Users, adminOnly: true },
  { name: 'Pengaturan', icon: Settings2 },
]

function navigationForRole(role) {
  return baseNavigation.filter((item) => !item.adminOnly || role === 'admin')
}

const statusText = {
  fresh: 'GPS segar',
  stale: 'GPS terlambat',
  no_update: 'Tidak ada pembaruan',
  no_location: 'Belum ada lokasi',
  invalid_timestamp: 'Waktu GPS tidak valid',
  unavailable: 'Posisi tidak dapat dibaca',
}

function statusTone(status) {
  if (status === 'fresh') return 'mint'
  if (status === 'stale') return 'amber'
  return 'rose'
}

function formatTime(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Waktu tidak valid'
  return new Intl.DateTimeFormat('id-ID', {
    timeZone: 'Asia/Jakarta',
    dateStyle: 'medium',
    timeStyle: 'medium',
  }).format(date)
}

function formatSpeed(speed) {
  return speed === null || speed === undefined ? '—' : `${Number(speed).toFixed(1)} km/jam`
}

function formatAge(seconds) {
  if (seconds === null || seconds === undefined || !Number.isFinite(Number(seconds))) return '—'
  const age = Math.max(0, Math.floor(Number(seconds)))
  if (age >= 86400) return `${Math.floor(age / 86400)} hari`
  if (age >= 3600) return `${Math.floor(age / 3600)} jam`
  if (age >= 60) return `${Math.floor(age / 60)} menit`
  return `${age} detik`
}

function formatPosition(position) {
  return position ? `${position[0].toFixed(6)}, ${position[1].toFixed(6)}` : 'Belum tersedia'
}

const etaReasonText = {
  no_valid_gps: 'Menunggu GPS valid',
  gps_data_stale: 'Data GPS terlambat (>30 dtk)',
  gps_no_update: 'Tidak ada pembaruan GPS',
  invalid_gps_timestamp: 'Waktu GPS tidak valid',
  trip_not_active: 'Trip belum aktif',
  target_already_reached: 'Sudah tiba di titik ini',
  awaiting_local_lampung_calibration: 'Estimasi rute koridor Lampung',
  base_model_short_range: 'Prediksi AI jarak pendek',
  vehicle_stationary_corridor_speed: 'Kendaraan berhenti (kecepatan rute)',
  model_unavailable_fallback: 'Estimasi kecepatan rute',
}

function formatDurationMinutes(seconds) {
  if (seconds === null || seconds === undefined || !Number.isFinite(Number(seconds))) return 'Belum tersedia'
  const totalMin = Math.max(0, Math.round(Number(seconds) / 60))
  if (totalMin < 60) return `${totalMin} menit`
  const jam = Math.floor(totalMin / 60)
  const sisa = totalMin % 60
  return sisa > 0 ? `${jam} jam ${sisa} mnt` : `${jam} jam`
}

function formatClockWIB(value) {
  if (!value) return null
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return null
  return new Intl.DateTimeFormat('id-ID', {
    timeZone: 'Asia/Jakarta',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date) + ' WIB'
}

function formatTargetEta(eta) {
  if (!eta || eta.status === 'unavailable') {
    return etaReasonText[eta?.reason] ?? 'Belum tersedia'
  }
  const dur = formatDurationMinutes(eta.predicted_duration_seconds)
  const clk = formatClockWIB(eta.predicted_arrival_at)
  const tag = eta.status === 'fallback' ? ' (Estimasi rute)' : ''
  return clk ? `${dur} (Tiba ${clk})${tag}` : `${dur}${tag}`
}

function etaLabel(trips, vehicleId, twoWayEtaState = null) {
  const trip = trips.find((item) => item.vehicleId === vehicleId && item.status === 'active')
  if (!trip) return 'Belum ada trip aktif'
  if (twoWayEtaState?.data && twoWayEtaState.data.trip_id === trip.id
      && twoWayEtaState.data.eta_status !== 'unsupported_route') {
    const eta = twoWayEtaState.data
    if (eta.eta_status === 'available' || eta.eta_status === 'delayed') {
      const secs = eta.predicted_remaining_seconds ?? (eta.predicted_remaining_minutes != null ? Number(eta.predicted_remaining_minutes) * 60 : null)
      const dur = formatDurationMinutes(secs)
      const clk = formatClockWIB(eta.estimated_arrival_time)
      const suffix = eta.eta_status === 'delayed' ? ' (GPS terlambat)' : ''
      return clk ? `${dur} • Tiba ${clk}${suffix}` : `${dur}${suffix}`
    }
    return twoWayEtaSummaryText(eta.eta_status, eta.message)
  }
  if (Array.isArray(trip.targets) && trip.targets.length) {
    const parts = trip.targets.map((t) => {
      if (t.eta?.reason === 'target_already_reached') return `${t.name}: Sudah tiba`
      return `${t.name}: ${formatTargetEta(t.eta)}`
    })
    return parts.join(' • ')
  }
  if (!trip?.eta || trip.eta.status === 'unavailable') return 'Belum tersedia'
  const value = trip.eta.eta_minutes ?? trip.eta.minutes
  return Number.isFinite(Number(value)) && value !== null && value !== undefined
    ? `${Math.round(Number(value))} menit`
    : 'Belum tersedia'
}

const ROUTE_DIRECTIONS = {
  TK_to_H: {
    value: 'TK_to_H',
    label: 'Tanjung Karang ➔ Hajimena',
    shortLabel: 'Tg. Karang ➔ Hajimena',
    origin: 'Tanjung Karang',
    destination: 'Hajimena',
  },
  H_to_TK: {
    value: 'H_to_TK',
    label: 'Hajimena ➔ Tanjung Karang',
    shortLabel: 'Hajimena ➔ Tg. Karang',
    origin: 'Hajimena',
    destination: 'Tanjung Karang',
  },
  legacy: {
    value: '',
    label: 'Tanjung Karang ➔ Hajimena ➔ Kotabumi',
    shortLabel: 'Tg. Karang ➔ Hajimena ➔ Kotabumi',
    origin: 'Tanjung Karang',
    destination: 'Kotabumi',
  },
}

const TRIP_ROUTE_STORAGE_KEY = 'nexus_trip_routes_v1'

function readTripRouteHint(tripId) {
  if (!tripId || typeof window === 'undefined') return null
  try {
    const raw = window.localStorage?.getItem(TRIP_ROUTE_STORAGE_KEY)
    if (!raw) return null
    const map = JSON.parse(raw)
    return map && typeof map === 'object' ? (map[tripId] ?? null) : null
  } catch {
    return null
  }
}

function rememberTripRouteHint(tripId, direction) {
  if (!tripId || !direction || typeof window === 'undefined') return
  try {
    const raw = window.localStorage?.getItem(TRIP_ROUTE_STORAGE_KEY)
    const map = raw ? JSON.parse(raw) : {}
    const next = map && typeof map === 'object' ? { ...map, [tripId]: direction } : { [tripId]: direction }
    const keys = Object.keys(next)
    if (keys.length > 100) {
      delete next[keys[0]]
    }
    window.localStorage?.setItem(TRIP_ROUTE_STORAGE_KEY, JSON.stringify(next))
  } catch {
    // Abaikan kuota / pembatasan penyimpanan lokal.
  }
}

const TWO_WAY_STATUS_META = {
  available: { tone: 'mint', badge: 'GPS Aktif', modifier: 'available' },
  delayed: { tone: 'amber', badge: 'GPS Terlambat', modifier: 'delayed' },
  offline: { tone: 'rose', badge: 'GPS Offline', modifier: 'offline' },
  invalid_gps: { tone: 'rose', badge: 'GPS Tidak Valid', modifier: 'offline' },
  no_active_trip: { tone: 'blue', badge: 'Belum Dimulai', modifier: 'idle' },
  unsupported_route: { tone: 'slate', badge: 'Rute Koridor Penuh', modifier: 'idle' },
  unavailable: { tone: 'amber', badge: 'Menunggu GPS', modifier: 'delayed' },
  arrived: { tone: 'mint', badge: 'Sudah Tiba', modifier: 'available' },
  error: { tone: 'rose', badge: 'Prediksi Gagal', modifier: 'error' },
}

function twoWayEtaSummaryText(etaStatus, fallbackMessage = '') {
  switch (etaStatus) {
    case 'offline':
      return 'GPS offline (>60 detik)'
    case 'invalid_gps':
      return 'Data GPS tidak valid'
    case 'no_active_trip':
      return 'Perjalanan belum dimulai'
    case 'arrived':
      return 'Sudah tiba di tujuan'
    case 'unavailable':
      return fallbackMessage || 'Menunggu sinyal GPS'
    case 'error':
      return 'Prediksi sementara gagal'
    case 'unsupported_route':
      return 'Rute koridor penuh'
    default:
      return fallbackMessage || 'Belum tersedia'
  }
}

function sanitizeTwoWayEta(raw) {
  if (!raw || typeof raw !== 'object') return null
  const etaStatus = raw.eta_status || 'unavailable'
  const canPredict = etaStatus === 'available' || etaStatus === 'delayed'
  return {
    ...raw,
    eta_status: etaStatus,
    predicted_remaining_seconds: canPredict ? raw.predicted_remaining_seconds : null,
    predicted_remaining_minutes: canPredict ? raw.predicted_remaining_minutes : null,
    estimated_arrival_time: canPredict ? raw.estimated_arrival_time : null,
    model_name: canPredict ? raw.model_name : null,
    model_version: canPredict ? raw.model_version : null,
  }
}

function useTwoWayEta({ token, tripId, enabled = false, fetchOnce = false, onUnauthorized }) {
  const isActive = Boolean(token && tripId && (enabled || fetchOnce))
  const [state, setState] = useState({ tripId: null, data: null, loading: false, error: '' })
  const [retryNonce, setRetryNonce] = useState(0)
  const onUnauthorizedRef = useRef(onUnauthorized)

  useEffect(() => {
    onUnauthorizedRef.current = onUnauthorized
  }, [onUnauthorized])

  useEffect(() => {
    if (!isActive) return undefined

    let disposed = false
    let intervalId = null
    let currentController = null

    const stopPolling = () => {
      if (intervalId) {
        clearInterval(intervalId)
        intervalId = null
      }
    }

    async function fetchEta({ silent = false } = {}) {
      if (disposed) return
      currentController?.abort()
      const controller = new AbortController()
      currentController = controller
      if (!silent) {
        setState((prev) => ({
          tripId,
          data: prev.tripId === tripId ? prev.data : null,
          loading: true,
          error: '',
        }))
      }
      try {
        const res = await getTripEta(token, tripId, { signal: controller.signal })
        if (disposed) return
        const clean = sanitizeTwoWayEta(res)
        if (clean?.route_direction === 'H_to_TK' || clean?.route_direction === 'TK_to_H') {
          rememberTripRouteHint(tripId, clean.route_direction)
        } else if (clean?.eta_status === 'unsupported_route') {
          rememberTripRouteHint(tripId, 'legacy')
        }
        setState({ tripId, data: clean, loading: false, error: '' })
        if (['unsupported_route', 'arrived'].includes(clean?.eta_status)) {
          stopPolling()
        }
      } catch (err) {
        if (disposed || err?.name === 'AbortError') return
        if (err instanceof ApiError && err.status === 401) {
          stopPolling()
          setState({ tripId, data: null, loading: false, error: '' })
          onUnauthorizedRef.current?.()
          return
        }
        // Jangan tampilkan ETA lama ketika koneksi/API gagal.
        setState({
          tripId,
          data: null,
          loading: false,
          error: err?.message || 'Gagal memuat prediksi ETA dari server.',
        })
      }
    }

    void fetchEta({ silent: false })
    if (enabled) {
      intervalId = setInterval(() => {
        void fetchEta({ silent: true })
      }, ETA_POLL_INTERVAL_MS)
    }

    return () => {
      disposed = true
      stopPolling()
      currentController?.abort()
    }
  }, [isActive, token, tripId, enabled, fetchOnce, retryNonce])

  const retry = () => setRetryNonce((n) => n + 1)
  if (!isActive || state.tripId !== tripId) {
    return { data: null, loading: isActive, error: '', retry }
  }
  return { data: state.data, loading: state.loading, error: state.error, retry }
}

function TwoWayEtaPanel({ state, vehiclePlate = '', modal = false }) {
  const { data, loading, error, retry } = state || {}
  if (!state || (!loading && !error && !data)) return null
  if (data?.eta_status === 'unsupported_route') return null

  const etaStatus = data?.eta_status
  const statusMeta = TWO_WAY_STATUS_META[etaStatus] ?? { tone: 'amber', badge: 'Memeriksa', modifier: 'idle' }
  const routeInfo = ROUTE_DIRECTIONS[data?.route_direction] ?? null
  const routeTitle = data?.origin && data?.destination
    ? `${data.origin} ➔ ${data.destination}`
    : routeInfo?.label || 'Rute Dua Arah (Hajimena ↔ Tanjung Karang)'
  const showPrediction = (etaStatus === 'available' || etaStatus === 'delayed')
    && (data?.predicted_remaining_seconds != null || data?.predicted_remaining_minutes != null)
  const remainingSecs = data?.predicted_remaining_seconds
    ?? (data?.predicted_remaining_minutes != null ? Number(data.predicted_remaining_minutes) * 60 : null)
  const arrivalWib = formatClockWIB(data?.estimated_arrival_time)
  const cardMod = error ? 'error' : statusMeta.modifier

  return (
    <section
      className={`eta-panel-card ${modal ? 'eta-panel-card--modal' : ''} eta-panel-card--${cardMod}`}
      aria-label="Prediksi ETA Dua Arah"
    >
      <div className="eta-panel-header">
        <div className="eta-panel-title">
          <span className="eta-panel-icon"><Clock3 size={18} /></span>
          <div>
            <strong>
              Prediksi ETA Perjalanan
              {vehiclePlate ? ` — ${vehiclePlate}` : data?.device_id ? ` — ${data.device_id}` : ''}
            </strong>
            <div className="eta-panel-route">
              <Route size={13} />
              <span>{routeTitle}</span>
              {data?.device_id && vehiclePlate && <span>&bull; Alat: {data.device_id}</span>}
            </div>
          </div>
        </div>
        {error ? (
          <StatusPill tone="rose">Koneksi Terputus</StatusPill>
        ) : loading && !data ? (
          <StatusPill tone="amber">Memuat ETA...</StatusPill>
        ) : (
          <StatusPill tone={statusMeta.tone}>{statusMeta.badge}</StatusPill>
        )}
      </div>

      {loading && !data && !error && (
        <div className="eta-panel-notice">
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: '8px' }}>
            <LoaderCircle size={15} className="spin" />
            Mengambil prediksi ETA dari model server...
          </span>
        </div>
      )}

      {error && (
        <div className="eta-panel-notice eta-panel-notice--danger" role="alert">
          <span>{error}</span>
          <button type="button" className="eta-retry-btn" onClick={retry}>
            <RefreshCw size={13} /> Coba Lagi
          </button>
        </div>
      )}

      {!error && showPrediction && (
        <>
          <div className="eta-panel-main">
            <div className="eta-panel-metric">
              <span className="eta-panel-metric-label">Sisa Waktu Tempuh</span>
              <strong className="eta-panel-metric-value">{formatDurationMinutes(remainingSecs)}</strong>
            </div>
            <div className="eta-panel-clock">
              <span>Perkiraan Tiba (WIB)</span>
              <strong>{arrivalWib || '—'}</strong>
            </div>
          </div>
          {etaStatus === 'delayed' && (
            <div className="eta-panel-notice eta-panel-notice--warning" role="status">
              <span>{data?.message || 'GPS terlambat (>30 detik); ETA telah dikoreksi sesuai usia data.'}</span>
            </div>
          )}
        </>
      )}

      {!error && data && !showPrediction && (
        <div
          className={`eta-panel-notice ${
            ['offline', 'invalid_gps', 'error'].includes(etaStatus)
              ? 'eta-panel-notice--danger'
              : etaStatus === 'unavailable'
                ? 'eta-panel-notice--warning'
                : ''
          }`}
          role="status"
        >
          <span>
            {etaStatus === 'offline'
              ? (data.message || 'GPS tidak aktif (>60 detik). Prediksi ETA dinonaktifkan hingga sinyal kembali.')
              : etaStatus === 'invalid_gps'
                ? (data.message || 'GPS terbaru tidak valid; menunggu posisi GPS valid.')
                : etaStatus === 'no_active_trip'
                  ? (data.message || 'Perjalanan belum aktif. Mulai perjalanan untuk melihat ETA langsung.')
                  : etaStatus === 'arrived'
                    ? (data.message || 'Perjalanan telah diselesaikan operator.')
                    : etaStatus === 'error'
                      ? (data.message || 'Prediksi ETA sementara gagal; silakan coba lagi.')
                      : (data.message || 'Belum ada data GPS valid untuk perjalanan aktif.')}
          </span>
          {etaStatus === 'error' && (
            <button type="button" className="eta-retry-btn" onClick={retry}>
              <RefreshCw size={13} /> Coba Lagi
            </button>
          )}
        </div>
      )}

      {data && !error && (
        <div className="eta-panel-meta">
          <div className="eta-panel-meta-item">
            <span>Pembaruan GPS</span>
            <strong>
              {data.gps_age_seconds != null
                ? `${formatAge(data.gps_age_seconds)} lalu`
                : 'Belum ada GPS'}
            </strong>
          </div>
          <div className="eta-panel-meta-item">
            <span>Waktu GPS Terakhir (WIB)</span>
            <strong>{data.gps_observed_at ? formatTime(data.gps_observed_at) : '—'}</strong>
          </div>
          <div className="eta-panel-meta-item">
            <span>Model Prediksi</span>
            <strong>
              {showPrediction
                ? `${data.model_name === 'random_forest' || String(data.model_name || '').includes('rf') ? 'Random Forest' : (data.model_name || 'Random Forest')}${data.model_version ? ` (${data.model_version})` : ''}`
                : 'Nonaktif saat tidak tersedia'}
            </strong>
          </div>
        </div>
      )}

      <div className="eta-panel-footer">
        <span>Pembaruan otomatis setiap 10 detik saat perjalanan aktif</span>
        {data?.prediction_generated_at && (
          <span>Terakhir dicek: {formatClockWIB(data.prediction_generated_at) || formatTime(data.prediction_generated_at)}</span>
        )}
      </div>
    </section>
  )
}

function StatusPill({ children, tone = 'mint' }) {
  return <span className={`status-pill status-pill--${tone}`}>{children}</span>
}

function PageHeader({ title, subtitle, connected = false, loading = false }) {
  return (
    <div className="page-heading">
      <div>
        <p className="eyebrow">RUANG OPERASIONAL <span>/ LAMPUNG</span></p>
        <h1>{title}</h1>
        <p className="page-subtitle">{subtitle}</p>
      </div>
      <StatusPill tone={loading ? 'amber' : connected ? 'mint' : 'rose'}>
        {loading ? 'Menghubungkan...' : connected ? 'Server terhubung' : 'Koneksi server terputus'}
      </StatusPill>
    </div>
  )
}

function StatCard({ icon: Icon, tone, value, label, detail, statusBadge = null, valueTone = '' }) {
  return (
    <motion.div
      className={`stat-card stat-card--${tone}`}
      whileHover={{ y: -4, boxShadow: '0 8px 20px -4px rgba(34, 62, 40, 0.12)' }}
      transition={{ type: 'spring', stiffness: 450, damping: 25 }}
    >
      <div className="stat-top">
        <span className={`stat-icon stat-icon--${tone}`}><Icon size={21} /></span>
        {statusBadge ? (
          <StatusPill tone={statusBadge.tone}>{statusBadge.text}</StatusPill>
        ) : (
          <span className="stat-caption">RINGKASAN</span>
        )}
      </div>
      <strong className={valueTone ? `stat-value--${valueTone}` : undefined}>{value}</strong>
      <span className="stat-label">{label}</span>
      <small>{detail}</small>
    </motion.div>
  )
}

function FocusMap({ position, focusKey, followMode = false, onUserDrag }) {
  const map = useMap()
  const latestPositionRef = useRef(position)
  const lastFocusedKeyRef = useRef(0)
  const wasFollowingRef = useRef(false)

  useEffect(() => {
    latestPositionRef.current = position
  }, [position])

  useEffect(() => {
    if (!followMode) {
      wasFollowingRef.current = false
      return undefined
    }
    const handleDragStart = () => {
      onUserDrag?.()
    }
    map.on('dragstart', handleDragStart)
    if (position?.[0] !== undefined && position?.[1] !== undefined) {
      if (!wasFollowingRef.current) {
        wasFollowingRef.current = true
        map.flyTo(position, Math.max(map.getZoom(), 15), { duration: 0.8 })
      } else {
        map.panTo(position, { animate: true, duration: 0.85 })
      }
    }
    return () => {
      map.off('dragstart', handleDragStart)
    }
  }, [followMode, position, map, onUserDrag])

  useEffect(() => {
    if (focusKey <= 0 || focusKey === lastFocusedKeyRef.current) return
    const targetPos = latestPositionRef.current
    const latitude = targetPos?.[0]
    const longitude = targetPos?.[1]
    if (latitude !== undefined && longitude !== undefined) {
      lastFocusedKeyRef.current = focusKey
      map.flyTo([latitude, longitude], Math.max(map.getZoom(), 14), { duration: 0.8 })
    }
  }, [focusKey, map])
  return null
}

function FitRoute({ points }) {
  const map = useMap()
  useEffect(() => {
    if (points.length) {
      map.fitBounds(L.latLngBounds(points.map((point) => point.position)), {
        paddingTopLeft: [40, 40],
        paddingBottomRight: [40, 40],
        maxZoom: 11,
      })
    }
    // Hanya initial fit; fokus pengguna tidak diganggu ketika API refresh.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map])
  return null
}

function VehicleList({ vehicles, selectedId, onSelect, search, setSearch, filter, setFilter, connected, loading }) {
  return (
    <div className="vehicle-list-panel">
      <div className="panel-heading">
        <div><h3>Armada Anda <span className="count-badge">{vehicles.length}</span></h3><span>Pilih kendaraan untuk melihat detail</span></div>
        <ListFilter size={19} />
      </div>
      <label className="fleet-search">
        <Search size={17} />
        <input
          aria-label="Cari kendaraan"
          placeholder="Cari plat atau kendaraan..."
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
      </label>
      <div className="filter-row" role="group" aria-label="Filter kendaraan">
        {['Semua', 'GPS segar'].map((item) => (
          <button
            key={item}
            type="button"
            className={`filter-chip ${filter === item ? 'is-selected' : ''}`}
            aria-pressed={filter === item}
            onClick={() => setFilter(item)}
          >{item}</button>
        ))}
      </div>
      <div className="vehicle-items">
        {vehicles.length ? vehicles.map((vehicle) => (
          <motion.button
            key={vehicle.id}
            type="button"
            className={`vehicle-item ${selectedId === vehicle.id ? 'vehicle-item--selected' : ''}`}
            aria-pressed={selectedId === vehicle.id}
            onClick={() => onSelect(vehicle.id)}
            whileHover={{ x: 3 }}
            whileTap={{ scale: 0.98 }}
            transition={{ type: 'spring', stiffness: 500, damping: 30 }}
          >
            <span className={`vehicle-dot vehicle-dot--${statusTone(vehicle.locationStatus)}`} aria-hidden="true" />
            <span className="vehicle-info">
              <strong title={vehicle.id}>{vehicle.plate}</strong>
              <small>{vehicle.name}</small>
              <small className={`gps-state gps-state--${statusTone(vehicle.locationStatus)}`}>{statusText[vehicle.locationStatus] ?? vehicle.locationStatus} · {formatAge(vehicle.ageSeconds)}</small>
              <small>{vehicle.locationStatus === 'fresh' ? formatSpeed(vehicle.speed) : `Kecepatan terakhir: ${formatSpeed(vehicle.speed)}`}</small>
            </span>
            <ChevronDown className="vehicle-chevron" size={16} />
          </motion.button>
        )) : (
          <div className="empty-list">{loading ? <LoaderCircle size={28} className="spin" /> : <BusFront size={28} />}<strong>{loading ? 'Memuat armada...' : search || filter !== 'Semua' ? 'Kendaraan tidak ditemukan' : 'Belum ada kendaraan'}</strong><p>{search || filter !== 'Semua' ? 'Coba kata kunci atau filter lainnya.' : 'Kendaraan yang tersedia akan muncul di sini.'}</p></div>
        )}
      </div>
      <div className={`qa-note ${connected ? 'qa-note--connected' : ''}`}>
        {connected ? <ShieldCheck size={17} /> : <WifiOff size={17} />}
        <span>{connected
          ? 'Server diperiksa setiap 5 detik. Posisi mengikuti pesan GPS yang diterima.'
          : 'Koneksi terputus. Menampilkan data terakhir yang tersedia.'}</span>
      </div>
    </div>
  )
}

function FloatingPill({ selectedVehicle, onCenter }) {
  const [expanded, setExpanded] = useState(false)

  const status = selectedVehicle?.locationStatus ?? 'no_location'
  const tone = statusTone(status)
  const plate = selectedVehicle?.plate ?? 'Menunggu'
  const speed = selectedVehicle?.speed
  const speedText = speed !== null && speed !== undefined
    ? `${Number(speed).toFixed(1)} km/jam`
    : '—'

  const observedAtText = selectedVehicle?.observedAt
    ? formatTime(selectedVehicle.observedAt)
    : 'Belum ada data GPS'

  const positionText = selectedVehicle?.position
    ? `${selectedVehicle.position[0].toFixed(5)}, ${selectedVehicle.position[1].toFixed(5)}`
    : 'Koordinat belum fix'

  return (
    <div className="floating-pill-wrapper">
      <motion.div
        className="floating-pill"
        onClick={() => setExpanded((prev) => !prev)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault()
            setExpanded((prev) => !prev)
          }
        }}
        initial={{ opacity: 0, y: -15, scale: 0.95 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.35, ease: 'easeOut' }}
        role="button"
        tabIndex={0}
        aria-expanded={expanded}
        aria-label="Status telemetri IoT kendaraan"
      >
        <span className={`hallmark-pulse-wrapper hallmark-pulse--${tone}`}>
          <motion.span
            className="hallmark-pulse-ring"
            animate={{
              scale: [1, 1.9, 1],
              opacity: [0.75, 0, 0.75],
            }}
            transition={{
              duration: status === 'fresh' ? 2 : 3,
              repeat: Infinity,
              ease: 'easeInOut',
            }}
          />
          <span className="hallmark-pulse-dot" />
        </span>

        <span className="floating-pill-plate">
          <BusFront size={13} />
          {plate}
        </span>

        <span className="floating-pill-divider" aria-hidden="true" />

        <span className="floating-pill-speed">
          <Zap size={12} />
          {speedText}
        </span>

        <span className="floating-pill-divider" aria-hidden="true" />

        <span className="floating-pill-status">
          {statusText[status] ?? status}
        </span>

        <span className="floating-pill-toggle" aria-hidden="true">
          {expanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
        </span>
      </motion.div>

      <AnimatePresence>
        {expanded && (
          <motion.div
            className="floating-pill-card"
            initial={{ opacity: 0, y: -8, scale: 0.95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -8, scale: 0.95 }}
            transition={{ duration: 0.22, ease: 'easeOut' }}
          >
            <div className="floating-card-header">
              <div>
                <strong>Telemetri IoT &bull; {plate}</strong>
                <small>Pembaruan lokasi otomatis secara real-time</small>
              </div>
              <StatusPill tone={tone}>
                {statusText[status] ?? status}
              </StatusPill>
            </div>

            <div className="floating-card-grid">
              <div className="floating-card-item">
                <span>Kecepatan</span>
                <strong>{speedText}</strong>
              </div>
              <div className="floating-card-item">
                <span>Usia GPS</span>
                <strong>{formatAge(selectedVehicle?.ageSeconds)}</strong>
              </div>
              <div className="floating-card-item">
                <span>Koordinat</span>
                <strong>{positionText}</strong>
              </div>
              <div className="floating-card-item">
                <span>Waktu GPS</span>
                <strong>{observedAtText}</strong>
              </div>
            </div>

            {selectedVehicle?.position && onCenter && (
              <button
                type="button"
                className="floating-card-action"
                onClick={(e) => {
                  e.stopPropagation()
                  setExpanded(false)
                  onCenter()
                }}
              >
                <Compass size={14} /> Pusatkan di Peta
              </button>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

function AnimatedVehicleMarker({ vehicle, destinationPos }) {
  const markerRef = useRef(null)
  const posRef = useRef({ lat: vehicle.position[0], lng: vehicle.position[1] })
  const headingAnchorRef = useRef(vehicle.position)
  const headingValueRef = useRef(null)
  const [displayHeading, setDisplayHeading] = useState(null)
  const tone = statusTone(vehicle.locationStatus)
  const statusIcon = useMemo(() => createDirectionalVehicleIcon(tone), [tone])

  useEffect(() => {
    if (!markerRef.current || !vehicle.position) return

    const targetLat = vehicle.position[0]
    const targetLng = vehicle.position[1]

    if (posRef.current.lat !== targetLat || posRef.current.lng !== targetLng) {
      gsap.to(posRef.current, {
        lat: targetLat,
        lng: targetLng,
        duration: 1.8,
        ease: 'power2.out',
        onUpdate: () => {
          if (markerRef.current) {
            markerRef.current.setLatLng([posRef.current.lat, posRef.current.lng])
          }
        },
      })
    }

    let nextRawHeading = headingValueRef.current
    if (vehicle.heading !== null && vehicle.heading !== undefined && Number.isFinite(Number(vehicle.heading))) {
      nextRawHeading = Number(vehicle.heading)
      headingAnchorRef.current = [targetLat, targetLng]
    } else if (haversineMeters(headingAnchorRef.current, [targetLat, targetLng]) >= 6) {
      nextRawHeading = bearingDegrees(headingAnchorRef.current, [targetLat, targetLng])
      headingAnchorRef.current = [targetLat, targetLng]
    } else if (nextRawHeading === null && destinationPos) {
      nextRawHeading = bearingDegrees([targetLat, targetLng], destinationPos)
    }

    let rafId = 0
    if (nextRawHeading !== null) {
      const targetAngle = headingValueRef.current === null
        ? nextRawHeading
        : shortestHeadingTarget(headingValueRef.current, nextRawHeading)
      headingValueRef.current = targetAngle
      const rotator = markerRef.current.getElement()?.querySelector('.pm-nav-rotator')
      if (rotator) {
        gsap.to(rotator, {
          rotation: targetAngle,
          duration: 0.75,
          ease: 'power2.out',
        })
      }
      rafId = window.requestAnimationFrame(() => setDisplayHeading(targetAngle))
    }
    return () => {
      if (rafId) window.cancelAnimationFrame(rafId)
    }
  }, [vehicle.position, vehicle.heading, destinationPos])

  const headingCardinal = (deg) => {
    if (deg === null || deg === undefined || !Number.isFinite(deg)) return 'Mengikuti rute'
    const dirs = ['Utara', 'Timur Laut', 'Timur', 'Tenggara', 'Selatan', 'Barat Daya', 'Barat', 'Barat Laut']
    const norm = ((deg % 360) + 360) % 360
    return `${dirs[Math.round(norm / 45) % 8]} (${Math.round(norm)}°)`
  }

  return (
    <Marker ref={markerRef} position={vehicle.position} icon={statusIcon}>
      <Popup>
        <strong>{vehicle.plate}</strong>
        <p>{vehicle.name}</p>
        <small>{statusText[vehicle.locationStatus] ?? vehicle.locationStatus}</small>
        <p>Arah hadap: {headingCardinal(displayHeading)}</p>
        <p>{formatPosition(vehicle.position)}</p>
        <small>GPS: {formatTime(vehicle.observedAt)}</small>
      </Popup>
    </Marker>
  )
}

function MapResizeSync({ trigger }) {
  const map = useMap()
  useEffect(() => {
    const rafId = window.requestAnimationFrame(() => map.invalidateSize())
    const timerId = window.setTimeout(() => map.invalidateSize(), 220)
    return () => {
      window.cancelAnimationFrame(rafId)
      window.clearTimeout(timerId)
    }
  }, [trigger, map])
  return null
}

function LiveMap({
  vehicles,
  selectedVehicle,
  focusKey,
  targets,
  navigation = null,
  followMode = false,
  onStopFollow,
  onCenter,
  children,
}) {
  const [mapType, setMapType] = useState('m')
  const [isFullscreen, setIsFullscreen] = useState(false)
  const [isMinimized, setIsMinimized] = useState(false)
  const points = [routeOrigin, ...(targets.length ? targets : defaultTargets)]
  const routeStart = selectedVehicle?.position ?? navigation?.originPos ?? null
  const roadRoute = useRoadNavigationRoute({
    active: Boolean(navigation?.active && routeStart && navigation?.destinationPos),
    startPos: routeStart,
    destinationPos: navigation?.destinationPos ?? null,
    fallbackCoordinates: navigation?.fallbackCoordinates ?? null,
  })

  useEffect(() => {
    if (!isFullscreen) return undefined
    const prevOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') setIsFullscreen(false)
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => {
      document.body.style.overflow = prevOverflow
      window.removeEventListener('keydown', handleKeyDown)
    }
  }, [isFullscreen])

  const tileConfig = {
    m: {
      name: 'Peta Jalan',
      url: 'https://{s}.google.com/vt/lyrs=m&x={x}&y={y}&z={z}',
      maxZoom: 20,
    },
    y: {
      name: 'Satelit',
      url: 'https://{s}.google.com/vt/lyrs=y&x={x}&y={y}&z={z}',
      maxZoom: 20,
    },
    p: {
      name: 'Medan',
      url: 'https://{s}.google.com/vt/lyrs=p&x={x}&y={y}&z={z}',
      maxZoom: 20,
    },
  }

  const activeTile = tileConfig[mapType] || tileConfig.m

  if (isMinimized && !isFullscreen) {
    return (
      <div className="map-shell map-shell--minimized">
        <div className="map-minimized-bar">
          <div className="map-minimized-info">
            <MapPin size={16} />
            <span>Peta disembunyikan</span>
            {selectedVehicle?.plate && (
              <small>
                {selectedVehicle.plate} &bull; {statusText[selectedVehicle.locationStatus] ?? selectedVehicle.locationStatus}
              </small>
            )}
          </div>
          <div className="map-minimized-actions">
            <button
              type="button"
              className="map-view-btn"
              onClick={() => setIsMinimized(false)}
            >
              <ChevronDown size={14} /> Tampilkan Peta
            </button>
            <button
              type="button"
              className="map-view-btn map-view-btn--primary"
              onClick={() => {
                setIsMinimized(false)
                setIsFullscreen(true)
              }}
            >
              <Maximize2 size={13} /> Layar Penuh
            </button>
          </div>
        </div>
        {children}
      </div>
    )
  }

  return (
    <div className={`map-shell ${children ? '' : 'map-shell--solo'}`}>
      <div className={`map-canvas ${isFullscreen ? 'map-canvas--fullscreen' : ''}`}>
        <FloatingPill selectedVehicle={selectedVehicle} onCenter={onCenter} />

        <div className="map-layer-selector">
          <button
            type="button"
            className={`map-layer-btn ${mapType === 'm' ? 'map-layer-btn--active' : ''}`}
            onClick={() => setMapType('m')}
            title="Tampilan Peta Jalan Google Maps (Warna jalan & tol)"
          >
            Peta Jalan
          </button>
          <button
            type="button"
            className={`map-layer-btn ${mapType === 'y' ? 'map-layer-btn--active' : ''}`}
            onClick={() => setMapType('y')}
            title="Tampilan Satelit & Jalan Google Maps"
          >
            Satelit
          </button>
          <button
            type="button"
            className={`map-layer-btn ${mapType === 'p' ? 'map-layer-btn--active' : ''}`}
            onClick={() => setMapType('p')}
            title="Tampilan Topografi & Kontur"
          >
            Medan
          </button>
        </div>

        <div className="map-view-controls">
          {isFullscreen ? (
            <button
              type="button"
              className="map-view-btn map-view-btn--primary"
              onClick={() => setIsFullscreen(false)}
              aria-label="Perkecil peta dari layar penuh"
            >
              <Minimize2 size={13} /> Perkecil
            </button>
          ) : (
            <>
              <button
                type="button"
                className="map-view-btn"
                onClick={() => setIsMinimized(true)}
                aria-label="Lipat atau sembunyikan peta"
                title="Lipat peta"
              >
                <ChevronUp size={14} /> Lipat
              </button>
              <button
                type="button"
                className="map-view-btn map-view-btn--primary"
                onClick={() => setIsFullscreen(true)}
                aria-label="Tampilkan peta layar penuh"
                title="Layar penuh"
              >
                <Maximize2 size={13} /> Layar Penuh
              </button>
            </>
          )}
        </div>

        <MapContainer
          center={[-5.17, 105.04]}
          zoom={10}
          zoomSnap={0.25}
          zoomDelta={0.5}
          wheelPxPerZoomLevel={120}
          wheelDebounceTime={40}
          scrollWheelZoom={true}
          doubleClickZoom={true}
          touchZoom={true}
          zoomAnimation={true}
          attributionControl={false}
          className="travel-map"
        >
          <TileLayer
            key={mapType}
            url={activeTile.url}
            subdomains={['mt0', 'mt1', 'mt2', 'mt3']}
            maxZoom={activeTile.maxZoom}
          />
          <MapResizeSync trigger={isFullscreen} />
          <FitRoute points={points} />
          {navigation?.active && roadRoute.coordinates.length >= 2 && (
            <>
              <Polyline
                positions={roadRoute.coordinates}
                pathOptions={{ color: '#0369a1', weight: 9, opacity: 0.72, lineCap: 'round', lineJoin: 'round' }}
              />
              <Polyline
                positions={roadRoute.coordinates}
                pathOptions={{ color: '#0ea5e9', weight: 5, opacity: 0.96, lineCap: 'round', lineJoin: 'round' }}
              />
            </>
          )}
          {points.map((point, index) => {
            const label = mapPointLabels[point.name] ?? point.name
            return (
              <CircleMarker
                key={`${point.name}-${index}`}
                center={point.position}
                radius={index === 0 ? 8 : 7}
                pathOptions={{
                  color: index === 0 ? '#c86b2f' : '#1e6b52',
                  fillColor: index === 0 ? '#ff9a47' : '#4bb38c',
                  fillOpacity: 0.85,
                  weight: 2,
                }}
              >
                <Tooltip direction="top" offset={[0, -8]}>{label}</Tooltip>
                <Popup>{index === 0 ? 'Pool awal Karona' : 'Titik singgah Karona'}: {label}</Popup>
              </CircleMarker>
            )
          })}
          {vehicles.filter((vehicle) => vehicle.position).map((vehicle) => (
            <AnimatedVehicleMarker
              key={vehicle.id}
              vehicle={vehicle}
              destinationPos={navigation?.destinationPos ?? null}
            />
          ))}
          {selectedVehicle?.position && (
            <FocusMap
              position={selectedVehicle.position}
              focusKey={focusKey}
              followMode={followMode}
              onUserDrag={onStopFollow}
            />
          )}
        </MapContainer>
        {navigation?.active && navigation?.hudText && (
          <div className="pm-nav-hud" aria-label="Status navigasi aktif">
            <span className="pm-nav-hud-dot" aria-hidden="true" />
            <span>
              {navigation.hudText}
              {roadRoute.distanceMeters != null ? ` • ${(roadRoute.distanceMeters / 1000).toFixed(1)} km` : ''}
            </span>
          </div>
        )}
        <div className="map-legend" aria-label="Legenda peta">
          <span><i className="legend-arrow" /> Arah Mobil</span>
          {navigation?.active && roadRoute.coordinates.length >= 2 && (
            <span><i className="legend-route" /> Rute Aktif</span>
          )}
          <span><i className="legend-origin" /> Titik awal</span>
          <span><i className="legend-target" /> Titik tujuan</span>
        </div>
      </div>
      {children}
    </div>
  )
}

function WarningBanner({ message }) {
  if (!message) return null
  return <div className="api-warning" role="status"><AlertTriangle size={18} />{message}</div>
}

function Dashboard({ data, sync, token, onRefresh, onNavigate, onUnauthorized, search, setSearch, filter, setFilter }) {
  const [selectedId, setSelectedId] = useState(null)
  const [focusKey, setFocusKey] = useState(0)
  const [followMode, setFollowMode] = useState(false)
  const { vehicles, trips, targets } = data
  const selectedVehicle = vehicles.find((vehicle) => vehicle.id === selectedId) ?? vehicles[0] ?? null
  const visibleVehicles = useMemo(() => vehicles.filter((vehicle) => {
    const matchSearch = `${vehicle.plate} ${vehicle.id} ${vehicle.name}`.toLowerCase()
      .includes(search.toLowerCase().trim())
    return matchSearch && (filter === 'Semua' || vehicle.locationStatus === 'fresh')
  }), [vehicles, search, filter])
  const freshCount = vehicles.filter((vehicle) => vehicle.locationStatus === 'fresh').length
  const activeTripCount = trips.filter((trip) => trip.status === 'active').length
  const activeVehicleTrip = trips.find(
    (trip) => trip.status === 'active' && (!selectedVehicle || trip.vehicleId === selectedVehicle.id),
  ) ?? trips.find((trip) => trip.status === 'active') ?? null
  const hasLegacyTargets = Array.isArray(activeVehicleTrip?.targets) && activeVehicleTrip.targets.length > 0
  const twoWayEta = useTwoWayEta({
    token,
    tripId: activeVehicleTrip?.id,
    enabled: Boolean(token && activeVehicleTrip?.id && !hasLegacyTargets),
    onUnauthorized,
  })
  const twoWaySupported = Boolean(activeVehicleTrip && !hasLegacyTargets && twoWayEta.data?.eta_status !== 'unsupported_route')
  const twoWayPredicted = twoWaySupported && ['available', 'delayed'].includes(twoWayEta.data?.eta_status)
    && (twoWayEta.data?.predicted_remaining_minutes != null || twoWayEta.data?.predicted_remaining_seconds != null)

  const activeEtaTarget = hasLegacyTargets
    ? activeVehicleTrip?.targets?.find(
      (target) => target.eta && target.eta.status !== 'unavailable' && target.eta.predicted_duration_seconds != null,
    ) ?? null
    : null
  const twoWayMinutesOnly = twoWayPredicted
    ? Math.max(0, Math.round(
      twoWayEta.data.predicted_remaining_minutes != null
        ? Number(twoWayEta.data.predicted_remaining_minutes)
        : Number(twoWayEta.data.predicted_remaining_seconds) / 60,
    ))
    : null
  const legacyMinutesOnly = activeEtaTarget
    ? Math.max(0, Math.round(Number(activeEtaTarget.eta.predicted_duration_seconds) / 60))
    : null
  const latestVehicleTrip = selectedVehicle
    ? trips.find((trip) => trip.vehicleId === selectedVehicle.id) ?? trips[0] ?? null
    : trips[0] ?? null
  const recentlyArrived = (() => {
    if (activeVehicleTrip || !latestVehicleTrip || latestVehicleTrip.status !== 'completed') return false
    if (!latestVehicleTrip.endedAt || !data.checkedAt) return false
    const elapsedMs = Date.parse(data.checkedAt) - Date.parse(latestVehicleTrip.endedAt)
    return Number.isFinite(elapsedMs) && elapsedMs >= 0 && elapsedMs <= 7200000
  })()

  const etaCard = (() => {
    if (sync.loading) {
      return { value: '—', detail: 'Memuat data...', badge: null, valueTone: '' }
    }
    if (twoWaySupported) {
      const etaStatus = twoWayEta.data?.eta_status
      const clockWib = formatClockWIB(twoWayEta.data?.estimated_arrival_time) ?? 'Aktif'
      const ageText = twoWayEta.data?.gps_age_seconds != null ? formatAge(twoWayEta.data.gps_age_seconds) : null
      if (twoWayEta.error) {
        return {
          value: '—',
          detail: 'ETA tidak tersedia • Koneksi ETA terputus',
          badge: { text: 'Offline', tone: 'rose' },
          valueTone: 'rose',
        }
      }
      if (etaStatus === 'available' && twoWayMinutesOnly !== null) {
        return {
          value: twoWayMinutesOnly,
          detail: `menit ke ${twoWayEta.data?.destination || 'tujuan'} • Tiba ${clockWib}${ageText ? ` • GPS ${ageText}` : ''}`,
          badge: { text: 'Online', tone: 'mint' },
          valueTone: 'mint',
        }
      }
      if (etaStatus === 'delayed' && twoWayMinutesOnly !== null) {
        return {
          value: twoWayMinutesOnly,
          detail: `Data GPS terlambat${ageText ? ` (${ageText})` : ''} • Tiba ${clockWib}`,
          badge: { text: 'Delayed', tone: 'amber' },
          valueTone: 'amber',
        }
      }
      if (etaStatus === 'arrived') {
        return {
          value: 'Telah tiba',
          detail: 'Perjalanan selesai • Dikonfirmasi operator',
          badge: { text: 'Arrived', tone: 'mint' },
          valueTone: 'arrived',
        }
      }
      if (['offline', 'invalid_gps', 'error'].includes(etaStatus)) {
        return {
          value: '—',
          detail: etaStatus === 'invalid_gps'
            ? 'ETA tidak tersedia • GPS tidak valid'
            : etaStatus === 'error'
              ? 'ETA tidak tersedia • Prediksi gagal'
              : 'ETA tidak tersedia • GPS offline (>60 detik)',
          badge: { text: 'Offline', tone: 'rose' },
          valueTone: 'rose',
        }
      }
      return {
        value: '—',
        detail: twoWayEta.loading ? 'Memuat prediksi ETA...' : (twoWayEta.data?.message || 'Menunggu sinyal GPS'),
        badge: { text: 'Menunggu', tone: 'amber' },
        valueTone: '',
      }
    }
    if (activeVehicleTrip && hasLegacyTargets) {
      const locStatus = selectedVehicle?.locationStatus
      const legacyClock = activeEtaTarget ? (formatClockWIB(activeEtaTarget.eta.predicted_arrival_at) ?? 'Aktif') : null
      if (activeEtaTarget && legacyMinutesOnly !== null && locStatus !== 'stale') {
        return {
          value: legacyMinutesOnly,
          detail: `menit ke ${activeEtaTarget.name} • Tiba ${legacyClock}`,
          badge: { text: 'Online', tone: 'mint' },
          valueTone: 'mint',
        }
      }
      if (locStatus === 'stale') {
        return {
          value: legacyMinutesOnly !== null ? legacyMinutesOnly : '—',
          detail: legacyMinutesOnly !== null
            ? `Data GPS terlambat • Tiba ${legacyClock}`
            : 'Data GPS terlambat (>30 detik)',
          badge: { text: 'Delayed', tone: 'amber' },
          valueTone: 'amber',
        }
      }
      return {
        value: '—',
        detail: 'ETA tidak tersedia • Menunggu sinyal GPS terbaru',
        badge: { text: 'Offline', tone: 'rose' },
        valueTone: 'rose',
      }
    }
    if (recentlyArrived) {
      return {
        value: 'Telah tiba',
        detail: 'Perjalanan selesai • Dikonfirmasi operator',
        badge: { text: 'Arrived', tone: 'mint' },
        valueTone: 'arrived',
      }
    }
    return {
      value: '—',
      detail: 'Tampil saat perjalanan dimulai',
      badge: null,
      valueTone: '',
    }
  })()

  const warning = sync.error || data.warning

  const mapNavigation = useMemo(() => {
    if (!activeVehicleTrip) return { active: false, corridor: null }
    const poolRefs = targets.length ? targets : defaultTargets
    const hajimenaPos = poolRefs[0]?.position ?? defaultTargets[0].position
    const kotabumiPos = poolRefs[1]?.position ?? defaultTargets[1].position

    if (!hasLegacyTargets) {
      const dir = twoWayEta.data?.route_direction ?? readTripRouteHint(activeVehicleTrip.id)
      const isHtoTk = dir === 'H_to_TK'
      const destinationName = isHtoTk ? 'Tanjung Karang' : 'Hajimena'
      const destinationPos = isHtoTk ? routeOrigin.position : hajimenaPos
      const originPos = isHtoTk ? hajimenaPos : routeOrigin.position
      const fallbackCoordinates = isHtoTk ? [...KARONA_ROAD_WAYPOINTS].reverse() : KARONA_ROAD_WAYPOINTS
      const hudText = twoWayMinutesOnly !== null
        ? `Menuju ${destinationName} • ${twoWayMinutesOnly} mnt`
        : `Menuju ${destinationName}`
      return {
        active: true,
        originPos,
        destinationPos,
        fallbackCoordinates,
        hudText,
        corridor: isHtoTk ? ['Hajimena', 'Tanjung Karang'] : ['Tanjung Karang', 'Hajimena'],
      }
    }

    const arrivedHajimena = Boolean(activeVehicleTrip.arrivedHajimenaAt)
    const nextName = arrivedHajimena ? 'Kotabumi' : 'Hajimena'
    const destinationPos = arrivedHajimena ? kotabumiPos : hajimenaPos
    const hudText = legacyMinutesOnly !== null
      ? `Menuju ${activeEtaTarget?.name || nextName} • ${legacyMinutesOnly} mnt`
      : `Menuju ${nextName}`
    return {
      active: true,
      originPos: arrivedHajimena ? hajimenaPos : routeOrigin.position,
      destinationPos,
      fallbackCoordinates: arrivedHajimena ? null : KARONA_ROAD_WAYPOINTS,
      hudText,
      corridor: null,
    }
  }, [activeVehicleTrip, targets, hasLegacyTargets, twoWayEta.data?.route_direction, twoWayMinutesOnly, legacyMinutesOnly, activeEtaTarget?.name])

  return (
    <>
      <PageHeader
        title="Dashboard armada"
        subtitle="Pemantauan posisi armada dan telemetri IoT rute koridor Lampung."
        connected={sync.connected}
        loading={sync.loading}
      />
      <WarningBanner message={warning} />

      <div className="stats-grid">
        <StatCard icon={BusFront} tone="teal" value={sync.loading ? '—' : vehicles.length} label="Total kendaraan" detail="Armada yang terdaftar" />
        <StatCard icon={Route} tone="blue" value={sync.loading ? '—' : activeTripCount} label="Perjalanan aktif" detail="Perjalanan yang sedang berlangsung" />
        <StatCard icon={Navigation} tone="amber" value={sync.loading ? '—' : freshCount} label="GPS terkini" detail="Usia posisi ≤ 30 detik" />
        <StatCard icon={Clock3} tone="rose" value={etaCard.value} label="Estimasi tiba" detail={etaCard.detail} statusBadge={etaCard.badge} valueTone={etaCard.valueTone} />
      </div>

      <div className="content-toolbar">
        <div className="section-title">
          <div className="section-icon"><MapPin size={20} /></div>
          <div>
            <h2>Pantauan langsung</h2>
            <p>{data.checkedAt ? `Terakhir diperiksa ${formatTime(data.checkedAt)}` : 'Menunggu pembaruan pertama'}</p>
          </div>
        </div>
        <div className="toolbar-actions">
          <button className="outline-button" type="button" onClick={onRefresh} disabled={sync.loading}>
            <RefreshCw size={16} /> Perbarui
          </button>
          <button
            className="outline-button"
            type="button"
            disabled={!selectedVehicle?.position}
            onClick={() => setFocusKey((key) => key + 1)}
          >
            <Compass size={17} /> Pusatkan kendaraan
          </button>
          <button
            className={`nav-follow-btn ${followMode ? 'nav-follow-btn--active' : ''}`}
            type="button"
            disabled={!selectedVehicle?.position}
            onClick={() => setFollowMode((prev) => !prev)}
            aria-pressed={followMode}
          >
            <Navigation size={16} />
            <span>{followMode ? 'Mode Navigasi: Aktif' : 'Mode Navigasi: Ikuti Mobil'}</span>
          </button>
        </div>
      </div>

      <div className="corridor-bar">
        <span><Route size={15} />KORIDOR LAMPUNG</span>
        <div>
          {mapNavigation.corridor ? (
            <>
              {mapNavigation.corridor[0]} <ArrowRight size={13} /> {mapNavigation.corridor[1]}
            </>
          ) : (
            <>
              Tanjung Karang <ArrowRight size={13} /> Hajimena <ArrowRight size={13} /> Kotabumi
            </>
          )}
        </div>
      </div>
      <LiveMap
        vehicles={vehicles}
        selectedVehicle={selectedVehicle}
        focusKey={focusKey}
        targets={targets}
        navigation={mapNavigation}
        followMode={followMode}
        onStopFollow={() => setFollowMode(false)}
        onCenter={() => setFocusKey((key) => key + 1)}
      >
        <VehicleList
          vehicles={visibleVehicles}
          selectedId={selectedVehicle?.id}
          onSelect={(id) => { setSelectedId(id); setFocusKey((key) => key + 1) }}
          search={search}
          setSearch={setSearch}
          filter={filter}
          setFilter={setFilter}
          connected={sync.connected}
          loading={sync.loading}
        />
      </LiveMap>
      <p className="route-footnote">
        {mapNavigation.active ? (
          <>
            Jalur biru menampilkan rute jalan raya menuju tujuan; <strong>ikon mobil berputar sesuai arah hadap perjalanan</strong>.
          </>
        ) : (
          <>
            Menampilkan posisi kendaraan dan titik referensi koridor.
            {targets.length ? ' Titik tujuan mengikuti konfigurasi operasional.' : ' Titik tujuan menggunakan referensi awal.'}
          </>
        )}
      </p>

      <div className="detail-grid">
        <div className="detail-card">
          <div className="detail-card-title"><Gauge size={20} /><h3>Informasi Kendaraan</h3></div>
          <div className="detail-body">
            <div><span>Kendaraan</span><strong>{selectedVehicle?.plate ?? '—'}</strong></div>
            <div><span>Status GPS</span><strong>{selectedVehicle ? statusText[selectedVehicle.locationStatus] ?? selectedVehicle.locationStatus : '—'}</strong></div>
            <div><span>Kecepatan</span><strong>{formatSpeed(selectedVehicle?.speed)}</strong></div>
            <div><span>Koordinat valid terakhir</span><strong>{formatPosition(selectedVehicle?.position)}</strong></div>
            <div><span>Waktu posisi GPS</span><strong>{formatTime(selectedVehicle?.observedAt)}</strong></div>
            <div><span>Data diterima</span><strong>{formatTime(selectedVehicle?.receivedAt)}</strong></div>
            <div><span>Pesan perangkat terakhir</span><strong>{formatTime(selectedVehicle?.lastSeenAt)}</strong></div>
            <div><span>Pesan GPS terbaru</span><strong>{({ valid: 'Fix valid', invalid: 'Belum fix', no_data: 'Belum ada pesan' })[selectedVehicle?.gpsStatus] ?? '—'}</strong></div>
            <div><span>ETA ke tujuan</span><strong>{etaLabel(trips, selectedVehicle?.id, twoWayEta)}</strong></div>
          </div>
        </div>
        <div className="detail-card">
          <div className="detail-card-title"><RadioTower size={20} /><h3>Koneksi & pembaruan</h3></div>
          <div className="integration-status">
            <StatusPill tone={sync.connected ? 'mint' : 'rose'}>
              {sync.loading ? 'Menghubungkan...' : sync.connected ? 'Siap memantau perjalanan' : 'Menunggu koneksi kembali'}
            </StatusPill>
            <p>
              Data kendaraan mengikuti posisi GPS yang diterima server. Status GPS terkini
              menunjukkan usia data; status perjalanan tersedia di menu Perjalanan.
            </p>
            <button className="text-button" onClick={() => onNavigate('Pengaturan')} type="button">
              Lihat pengaturan <ArrowUpRight size={16} />
            </button>
          </div>
        </div>
      </div>
    </>
  )
}

function BottomTabBar({ activePage, onNavigate, items }) {
  return (
    <nav className="bottom-tab-bar" aria-label="Navigasi cepat ponsel">
      {items.map(({ name, icon: Icon }) => {
        const isActive = activePage === name
        return (
          <motion.button
            key={name}
            type="button"
            className={`bottom-tab-item ${isActive ? 'bottom-tab-item--active' : ''}`}
            onClick={() => onNavigate(name)}
            whileTap={{ scale: 0.94 }}
            aria-current={isActive ? 'page' : undefined}
          >
            {isActive && (
              <motion.span
                className="bottom-tab-pill-indicator"
                layoutId="bottomTabIndicator"
                transition={{ type: 'spring', stiffness: 450, damping: 32 }}
              />
            )}
            <span className="bottom-tab-icon-wrap">
              <Icon size={18} />
            </span>
            <span className="bottom-tab-label">{name === 'Kelola Operator' ? 'Operator' : name}</span>
          </motion.button>
        )
      })}
    </nav>
  )
}

function AdminOperatorsPage({ token, currentUserId, onUnauthorized }) {
  const [operators, setOperators] = useState([])
  const [activities, setActivities] = useState([])
  const [loading, setLoading] = useState(true)
  const [busyId, setBusyId] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [branch, setBranch] = useState('Tanjung Karang')
  const [creating, setCreating] = useState(false)
  const [refreshTick, setRefreshTick] = useState(0)

  const handleAuthOrError = (err, fallbackMsg) => {
    if (err instanceof ApiError && (err.status === 401 || (err.status === 403 && /dinonaktifkan/i.test(err.message)))) {
      onUnauthorized?.(err.message)
      return
    }
    setError(err?.message || fallbackMsg)
  }

  useEffect(() => {
    let active = true
    async function load() {
      setLoading(true)
      setError('')
      try {
        const [ops, acts] = await Promise.all([
          listOperators(token),
          listAdminActivity(token, 40),
        ])
        if (active) {
          setOperators(ops)
          setActivities(acts)
        }
      } catch (err) {
        if (active) {
          if (err instanceof ApiError && (err.status === 401 || (err.status === 403 && /dinonaktifkan/i.test(err.message)))) {
            onUnauthorized?.(err.message)
            return
          }
          setError(err?.message || 'Gagal memuat data operator dan aktivitas agen.')
        }
      } finally {
        if (active) setLoading(false)
      }
    }
    void load()
    return () => { active = false }
  }, [token, refreshTick, onUnauthorized])

  const handleCreate = async (e) => {
    e.preventDefault()
    setCreating(true)
    setError('')
    setNotice('')
    try {
      const created = await createOperator(token, {
        fullName: fullName.trim(),
        email: email.trim(),
        password,
        agencyBranch: branch,
        role: 'operator',
      })
      setFullName('')
      setEmail('')
      setPassword('')
      setNotice(`Akun operator ${created.full_name} (Agen ${created.agency_branch}) berhasil dibuat.`)
      setRefreshTick((t) => t + 1)
    } catch (err) {
      handleAuthOrError(err, 'Gagal membuat akun operator.')
    } finally {
      setCreating(false)
    }
  }

  const toggleStatus = async (op) => {
    let reason = null
    if (op.is_active) {
      const input = window.prompt(`Masukkan alasan menonaktifkan/menindak akun ${op.email}:`, 'Pelanggaran prosedur agen')
      if (input === null) return
      reason = input.trim() || 'Dinonaktifkan oleh Admin Pusat Rajabasa'
    }
    setBusyId(op.id)
    setError('')
    setNotice('')
    try {
      await setOperatorStatus(token, op.id, { isActive: !op.is_active, reason })
      setNotice(op.is_active ? `Akun ${op.email} telah dinonaktifkan.` : `Akun ${op.email} diaktifkan kembali.`)
      setRefreshTick((t) => t + 1)
    } catch (err) {
      handleAuthOrError(err, 'Gagal mengubah status operator.')
    } finally {
      setBusyId('')
    }
  }

  const handleBranchChange = async (op, nextBranch) => {
    setBusyId(op.id)
    setError('')
    try {
      await setOperatorBranch(token, op.id, nextBranch)
      setNotice(`Cabang ${op.email} diperbarui ke ${nextBranch}.`)
      setRefreshTick((t) => t + 1)
    } catch (err) {
      handleAuthOrError(err, 'Gagal mengubah cabang agen.')
    } finally {
      setBusyId('')
    }
  }

  const handleResetPassword = async (op) => {
    const newPass = window.prompt(`Masukkan kata sandi baru minimal 6 karakter untuk ${op.email}:`)
    if (!newPass) return
    if (newPass.length < 6) {
      setError('Kata sandi baru minimal 6 karakter.')
      return
    }
    setBusyId(op.id)
    setError('')
    try {
      await resetOperatorPassword(token, op.id, newPass)
      setNotice(`Kata sandi ${op.email} berhasil diatur ulang.`)
    } catch (err) {
      handleAuthOrError(err, 'Gagal mereset kata sandi.')
    } finally {
      setBusyId('')
    }
  }

  return (
    <>
      <PageHeader
        title="Manajemen Operator & Pusat Rajabasa"
        subtitle="Kelola akun operator agen (Tanjung Karang, Hajimena, Kotabumi), tindak pelanggaran, dan pantau aktivitas perjalanan."
        connected={true}
        loading={loading}
      />
      {error && (
        <div className="access-denied-box" style={{ marginBottom: '16px' }}>
          <ShieldAlert size={19} />
          <div>{error}</div>
        </div>
      )}
      {notice && (
        <div className="public-token-callout" style={{ marginBottom: '16px' }}>
          <strong style={{ color: '#17422c', fontSize: '13px' }}>{notice}</strong>
        </div>
      )}

      <div className="admin-hq-actions">
        <a className="outline-button" href="/backend" target="_blank" rel="noreferrer">
          <RadioTower size={15} /> Buka Portal Backend (/backend) <ArrowUpRight size={14} />
        </a>
        <button type="button" className="outline-button" onClick={() => setRefreshTick((t) => t + 1)} disabled={loading}>
          <RefreshCw size={15} /> Muat Ulang Data
        </button>
      </div>

      <div className="trip-management-card" style={{ marginBottom: '20px' }}>
        <div className="secondary-banner">
          <UserPlus size={22} />
          <div>
            <h2>Tambah Akun Operator Agen Baru</h2>
            <p>Buat akun khusus petugas loket agar tiap agen dapat memantau armada dan menerbitkan kode 6 digit.</p>
          </div>
        </div>
        <form onSubmit={handleCreate} className="admin-create-form">
          <input
            type="text"
            placeholder="Nama lengkap petugas"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            required
            disabled={creating}
          />
          <input
            type="email"
            placeholder="Email login (cth: agen-tk@nexus-track.id)"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            disabled={creating}
          />
          <input
            type="password"
            placeholder="Kata sandi (min. 6 karakter)"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            minLength={6}
            required
            disabled={creating}
          />
          <select value={branch} onChange={(e) => setBranch(e.target.value)} disabled={creating}>
            {AGENCY_BRANCHES.map((b) => (
              <option key={b} value={b}>Agen {b}</option>
            ))}
          </select>
          <button type="submit" className="trip-create-btn" disabled={creating}>
            <Plus size={15} /> {creating ? 'Menyimpan...' : 'Buat Akun Operator'}
          </button>
        </form>
      </div>

      <div className="trip-management-card" style={{ marginBottom: '20px' }}>
        <div className="secondary-banner">
          <Users size={22} />
          <div>
            <h2>Daftar Akun Operator & Admin ({operators.length})</h2>
            <p>Admin Pusat Rajabasa dapat menonaktifkan atau mereset akses operator bila ditemukan kejanggalan.</p>
          </div>
        </div>
        <div className="trip-table-wrap">
          <table className="trip-table">
            <thead>
              <tr>
                <th>Petugas</th>
                <th>Peran</th>
                <th>Agen</th>
                <th>Trip (Aktif/Total)</th>
                <th>Status</th>
                <th style={{ textAlign: 'right' }}>Tindakan Admin</th>
              </tr>
            </thead>
            <tbody>
              {operators.map((op) => {
                const isSelf = op.id === currentUserId
                const busy = busyId === op.id
                return (
                  <tr key={op.id}>
                    <td>
                      <strong>{op.full_name}</strong>
                      <div style={{ fontSize: '11px', color: '#6b7e6b' }}>{op.email}</div>
                      {!op.is_active && op.suspended_reason && (
                        <div style={{ fontSize: '10px', color: '#a04232', marginTop: '2px' }}>Alasan: {op.suspended_reason}</div>
                      )}
                    </td>
                    <td>
                      <StatusPill tone={op.role === 'admin' ? 'mint' : 'blue'}>
                        {op.role === 'admin' ? 'Admin Pusat' : 'Operator Agen'}
                      </StatusPill>
                    </td>
                    <td>
                      <select
                        className="admin-inline-select"
                        value={op.agency_branch || ''}
                        disabled={busy}
                        onChange={(e) => handleBranchChange(op, e.target.value)}
                      >
                        <option value="" disabled>Pilih agen</option>
                        {AGENCY_BRANCHES.map((b) => (
                          <option key={b} value={b}>{b}</option>
                        ))}
                      </select>
                    </td>
                    <td>{op.active_trips_count} aktif / {op.total_trips_count} trip</td>
                    <td>
                      <StatusPill tone={op.is_active ? 'mint' : 'rose'}>
                        {op.is_active ? 'Aktif' : 'Dinonaktifkan'}
                      </StatusPill>
                    </td>
                    <td style={{ textAlign: 'right' }}>
                      <div className="admin-row-actions">
                        <button
                          type="button"
                          className="trip-detail-btn"
                          disabled={busy}
                          onClick={() => handleResetPassword(op)}
                          title="Reset kata sandi"
                        >
                          <KeyRound size={12} /> Sandi
                        </button>
                        {!isSelf && (
                          <button
                            type="button"
                            className={`trip-btn-action ${op.is_active ? 'trip-btn-action--cancel' : 'trip-btn-action--complete'}`}
                            style={{ padding: '6px 10px', fontSize: '11px' }}
                            disabled={busy}
                            onClick={() => toggleStatus(op)}
                          >
                            {op.is_active ? <UserX size={12} /> : <UserCheck size={12} />}
                            <span>{op.is_active ? 'Nonaktifkan' : 'Aktifkan'}</span>
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>

      <div className="trip-management-card">
        <div className="secondary-banner">
          <Activity size={22} />
          <div>
            <h2>Pantauan Aktivitas Perjalanan Seluruh Agen</h2>
            <p>Data perjalanan terbaru lintas cabang Tanjung Karang, Hajimena, Kotabumi, dan pusat Rajabasa.</p>
          </div>
        </div>
        <div className="trip-table-wrap">
          <table className="trip-table">
            <thead>
              <tr>
                <th>Trip</th>
                <th>Kendaraan</th>
                <th>Agen & Petugas</th>
                <th>Penumpang</th>
                <th>Jadwal / Mulai</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {activities.length ? activities.map((act) => (
                <tr key={act.trip_id}>
                  <td className="trip-id-cell">{act.trip_id}</td>
                  <td><span className="trip-plate-badge">{act.plate_number}</span></td>
                  <td>
                    <strong>{act.agency_branch || 'Pusat'}</strong>
                    <div style={{ fontSize: '11px', color: '#6b7e6b' }}>
                      {act.operator_name || act.operator_email || '—'}
                      {act.operator_active === false ? ' (Nonaktif)' : ''}
                    </div>
                  </td>
                  <td>{act.passenger_count} pnp</td>
                  <td>{formatTime(act.started_at || act.scheduled_departure_at)}</td>
                  <td><TripStatusPill status={act.status} /></td>
                </tr>
              )) : (
                <tr><td colSpan="6" style={{ textAlign: 'center', padding: '24px' }}>Belum ada aktivitas perjalanan.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </>
  )
}

function SecondaryPage({ page, data, sync }) {
  const descriptions = {
    Kendaraan: 'Kenali armada dan lihat status lokasi terakhirnya.',
    Perjalanan: 'Ikuti perjalanan armada dan ketersediaan estimasi tiba.',
    Pengaturan: 'Informasi koneksi dan preferensi ruang operasional.',
  }
  const headings = page === 'Kendaraan'
    ? ['Plat kendaraan', 'Nama kendaraan', 'Status GPS', 'Waktu posisi terakhir']
    : page === 'Perjalanan'
      ? ['ID perjalanan', 'Kendaraan', 'Status perjalanan', 'Estimasi tiba']
      : ['Pengaturan', 'Nilai', 'Status', 'Keterangan']
  const rows = page === 'Kendaraan'
    ? data.vehicles.map((item) => [item.plate, item.name, statusText[item.locationStatus] ?? item.locationStatus, formatTime(item.observedAt)])
    : page === 'Perjalanan'
      ? data.trips.map((item) => [item.id, data.vehicles.find((vehicle) => vehicle.id === item.vehicleId)?.plate ?? item.vehicleId ?? '—', ({ active: 'Berlangsung', completed: 'Selesai', cancelled: 'Dibatalkan', planned: 'Terjadwal' })[item.status] ?? item.status, etaLabel(data.trips, item.vehicleId)])
      : [
        ['Platform sistem', 'NEXUS', 'Track With The Journey!', 'IoT-Based Vehicle Tracking System'],
        ['Koneksi server', sync.loading ? 'Menghubungkan' : sync.connected ? 'Terhubung' : 'Terputus', 'Otomatis', 'Dashboard mengambil data dari server operasional'],
        ['Pembaruan dashboard', 'Setiap 5 detik', 'Otomatis', 'Posisi berubah ketika data GPS baru diterima'],
        ['Zona waktu', 'Asia/Jakarta', 'WIB', 'Seluruh waktu mengikuti waktu Indonesia barat'],
        ['Estimasi tiba (ETA)', 'Aktif otomatis', 'Real-time', 'Dihitung dari posisi GPS & rute perjalanan'],
        ['Sesi akun', 'Aktif', 'Terautentikasi', 'Keluar atau muat ulang halaman untuk mengakhiri sesi'],
      ]
  return (
    <>
      <PageHeader title={page} subtitle={descriptions[page]} connected={sync.connected} loading={sync.loading} />
      <WarningBanner message={sync.error || data.warning} />
      <div className="secondary-card">
        <div className="secondary-banner">
          <Activity size={26} />
          <div>
            <h2>{page === 'Pengaturan' ? 'Preferensi operasional' : `Daftar ${page.toLowerCase()}`}</h2>
            <p>{page === 'Pengaturan' ? 'Informasi sistem yang digunakan untuk memantau armada Anda.' : 'Data terbaru sesuai akses akun Anda.'}</p>
          </div>
        </div>
        <div className="simple-table-wrap">
          <table className="simple-table">
            <thead><tr>{headings.map((heading) => <th key={heading} scope="col">{heading}</th>)}</tr></thead>
            <tbody>{rows.length ? rows.map((row, index) => (
              <tr key={`${row[0]}-${index}`}>{row.map((value, cell) => <td key={`${cell}-${value}`}>{value}</td>)}</tr>
            )) : <tr><td colSpan="4">{sync.loading ? 'Memuat data...' : 'Belum ada data yang tersedia.'}</td></tr>}</tbody>
          </table>
        </div>
        <div className="secondary-mobile-list">
          {rows.length ? rows.map((row, index) => (
            <article key={`${row[0]}-${index}`} className="secondary-mobile-card">
              <div className="secondary-mobile-head">
                <strong>{row[0]}</strong>
                <span>{row[2]}</span>
              </div>
              <div className="secondary-mobile-grid">
                <div>
                  <span>{headings[1]}</span>
                  <strong>{row[1]}</strong>
                </div>
                <div>
                  <span>{headings[3]}</span>
                  <strong>{row[3]}</strong>
                </div>
              </div>
            </article>
          )) : (
            <div className="trip-mobile-empty">
              {sync.loading ? 'Memuat data...' : 'Belum ada data yang tersedia.'}
            </div>
          )}
        </div>
      </div>
    </>
  )
}

function TripStatusPill({ status }) {
  if (status === 'active') return <StatusPill tone="mint">Berlangsung</StatusPill>
  if (status === 'planned') return <span className="status-pill status-pill--blue">Terjadwal</span>
  if (status === 'completed') return <span className="status-pill status-pill--mint">Selesai</span>
  if (status === 'canceled') return <span className="status-pill status-pill--slate">Dibatalkan</span>
  return <StatusPill tone="amber">{status}</StatusPill>
}

function TripDetailModal({ trip, token, onClose, onUpdated, onUnauthorized }) {
  const [loading, setLoading] = useState(false)
  const [loadedTripId, setLoadedTripId] = useState(null)
  const [detail, setDetail] = useState(trip)
  const [positions, setPositions] = useState([])
  const [error, setError] = useState('')
  const [successInfo, setSuccessInfo] = useState(null)
  const [copiedMode, setCopiedMode] = useState('')
  const [schedInput, setSchedInput] = useState(() => (trip.scheduled_departure_at ? toWibInputValue(trip.scheduled_departure_at) : ''))
  const [paxInput, setPaxInput] = useState(() => String(trip.passenger_count ?? 0))
  const [branchInput, setBranchInput] = useState(() => trip.agency_branch || 'Tanjung Karang')
  const [savingSchedule, setSavingSchedule] = useState(false)

  useEffect(() => {
    let active = true
    async function loadData() {
      try {
        const [tripData, posData] = await Promise.all([
          getTrip(token, trip.trip_id),
          getTripPositions(token, trip.trip_id).catch(() => []),
        ])
        if (active) {
          setDetail(tripData)
          setPositions(posData || [])
          setSchedInput(tripData.scheduled_departure_at ? toWibInputValue(tripData.scheduled_departure_at) : '')
          setPaxInput(String(tripData.passenger_count ?? 0))
          if (tripData.agency_branch) setBranchInput(tripData.agency_branch)
          setLoadedTripId(trip.trip_id)
          if (Array.isArray(tripData?.targets) && tripData.targets.length > 0) {
            rememberTripRouteHint(trip.trip_id, 'legacy')
          }
        }
      } catch (err) {
        if (active) {
          if (err instanceof ApiError && (err.status === 401 || (err.status === 403 && /dinonaktifkan/i.test(err.message)))) {
            onUnauthorized?.(err.message)
            return
          }
          setLoadedTripId(trip.trip_id)
          if (err.status === 403 || err.status === 404) {
            setError('Akses ditolak: Anda tidak memiliki izin untuk melihat detail kendaraan atau perjalanan ini.')
          } else {
            setError(err.message || 'Gagal memuat detail perjalanan.')
          }
        }
      }
    }
    loadData()
    return () => { active = false }
  }, [trip.trip_id, token, onUnauthorized])

  const detailLoaded = loadedTripId === trip.trip_id

  const isLegacyCorridor = Array.isArray(detail.targets) && detail.targets.length > 0
  const hintedDirection = detail.eta_route_direction ?? trip.eta_route_direction ?? readTripRouteHint(detail.trip_id)
  const twoWayEta = useTwoWayEta({
    token,
    tripId: detail.trip_id,
    enabled: Boolean(detailLoaded && !isLegacyCorridor && detail.status === 'active' && hintedDirection !== 'legacy'),
    fetchOnce: Boolean(detailLoaded && !isLegacyCorridor && detail.status !== 'active' && hintedDirection !== 'legacy'),
    onUnauthorized,
  })
  const resolvedDirection = twoWayEta.data?.route_direction
    ?? (hintedDirection && hintedDirection !== 'legacy' ? hintedDirection : null)
  const isTwoWayRoute = !isLegacyCorridor
    && (resolvedDirection === 'H_to_TK' || resolvedDirection === 'TK_to_H')
    && twoWayEta.data?.eta_status !== 'unsupported_route'
  const routeInfo = ROUTE_DIRECTIONS[resolvedDirection] ?? null

  const handleIssueCode = async () => {
    setLoading(true)
    setError('')
    try {
      const res = await issuePublicCode(token, detail.trip_id)
      setSuccessInfo(res)
      setDetail((prev) => ({ ...prev, has_public_code: true }))
      onUpdated()
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || (err.status === 403 && /dinonaktifkan/i.test(err.message)))) {
        onUnauthorized?.(err.message)
        return
      }
      setError(err.message || 'Gagal menerbitkan kode 6 digit.')
    } finally {
      setLoading(false)
    }
  }

  const handleSaveSchedule = async (e) => {
    e.preventDefault()
    setSavingSchedule(true)
    setError('')
    try {
      const updated = await updateTripSchedule(token, detail.trip_id, {
        scheduledDepartureAt: schedInput ? fromWibInputValue(schedInput) : null,
        agencyBranch: branchInput,
        passengerCount: Number(paxInput || 0),
      })
      setDetail(updated)
      onUpdated()
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || (err.status === 403 && /dinonaktifkan/i.test(err.message)))) {
        onUnauthorized?.(err.message)
        return
      }
      setError(err.message || 'Gagal memperbarui jadwal & penumpang.')
    } finally {
      setSavingSchedule(false)
    }
  }

  const handleStart = async () => {
    setLoading(true)
    setError('')
    try {
      const res = await startTrip(token, detail.trip_id)
      if (res?.public_code) {
        setSuccessInfo(res)
      } else {
        setSuccessInfo({ warning: res?.warning || 'Perjalanan dimulai; kode 6 digit loket tetap aktif.' })
      }
      setDetail((prev) => ({ ...prev, status: 'active', started_at: new Date().toISOString() }))
      onUpdated()
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || (err.status === 403 && /dinonaktifkan/i.test(err.message)))) {
        onUnauthorized?.(err.message)
        return
      }
      if (err.status === 403 || err.status === 404) {
        setError('Akses ditolak: Tidak dapat memulai perjalanan untuk kendaraan ini.')
      } else {
        setError(err.message || 'Gagal memulai perjalanan.')
      }
    } finally {
      setLoading(false)
    }
  }

  const handleArriveHajimena = async () => {
    setLoading(true)
    setError('')
    try {
      const res = await arriveHajimena(token, detail.trip_id)
      setDetail((prev) => ({ ...prev, arrived_hajimena_at: res.arrived_hajimena_at }))
      onUpdated()
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onUnauthorized?.()
        return
      }
      if (err.status === 403 || err.status === 404) {
        setError('Akses ditolak: Tidak dapat mencatat kedatangan Hajimena.')
      } else {
        setError(err.message || 'Gagal mencatat kedatangan Hajimena.')
      }
    } finally {
      setLoading(false)
    }
  }

  const handleComplete = async () => {
    setLoading(true)
    setError('')
    try {
      const res = await completeTrip(token, detail.trip_id)
      setDetail((prev) => ({ ...prev, status: 'completed', ended_at: res.ended_at }))
      onUpdated()
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onUnauthorized?.()
        return
      }
      if (err.status === 403 || err.status === 404) {
        setError('Akses ditolak: Tidak dapat menyelesaikan perjalanan.')
      } else {
        setError(err.message || 'Gagal menyelesaikan perjalanan.')
      }
    } finally {
      setLoading(false)
    }
  }

  const handleCancel = async () => {
    if (!window.confirm('Apakah Anda yakin ingin membatalkan perjalanan ini?')) return
    setLoading(true)
    setError('')
    try {
      const res = await cancelTrip(token, detail.trip_id)
      setDetail((prev) => ({ ...prev, status: 'canceled', ended_at: res.ended_at }))
      onUpdated()
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onUnauthorized?.()
        return
      }
      if (err.status === 403 || err.status === 404) {
        setError('Akses ditolak: Tidak dapat membatalkan perjalanan.')
      } else {
        setError(err.message || 'Gagal membatalkan perjalanan.')
      }
    } finally {
      setLoading(false)
    }
  }

  const copyPublicCode = (code) => {
    navigator.clipboard?.writeText(String(code ?? '').trim())
    setCopiedMode('code')
    setTimeout(() => setCopiedMode(''), 2000)
  }

  const copyPublicLink = (code) => {
    const url = `${window.location.origin}/?trip=${encodeURIComponent(code)}`
    navigator.clipboard?.writeText(url)
    setCopiedMode('link')
    setTimeout(() => setCopiedMode(''), 2000)
  }

  return (
    <div className="trip-modal-overlay" onClick={onClose}>
      <div className="trip-modal" onClick={(e) => e.stopPropagation()}>
        <div className="trip-modal-header">
          <h2>
            <FileText size={20} />
            <span>Detail & Kontrol Perjalanan</span>
          </h2>
          <button type="button" className="trip-modal-close" onClick={onClose} aria-label="Tutup modal">
            <X size={20} />
          </button>
        </div>

        <div className="trip-modal-body">
          {error && (
            <div className="access-denied-box">
              <ShieldAlert size={22} />
              <div>{error}</div>
            </div>
          )}

          {successInfo && (successInfo.public_code || successInfo.warning) && (
            <div className="public-token-callout">
              {successInfo.public_code && (
                <div className="public-token-callout-header">
                  <div>
                    <strong style={{ fontSize: '13px', color: '#17422c' }}>Kode Pelacakan 6 Digit Penumpang:</strong>
                    <div style={{ marginTop: '4px' }}>
                      <span className="public-token-code">{successInfo.public_code}</span>
                    </div>
                  </div>
                  <div className="public-token-actions">
                    <button
                      type="button"
                      className="public-token-copy-btn public-token-copy-btn--secondary"
                      onClick={() => copyPublicCode(successInfo.public_code)}
                    >
                      {copiedMode === 'code' ? <Check size={14} /> : <Copy size={14} />}
                      <span>{copiedMode === 'code' ? 'Kode Tersalin!' : 'Salin Kode'}</span>
                    </button>
                    <button
                      type="button"
                      className="public-token-copy-btn"
                      onClick={() => copyPublicLink(successInfo.public_code)}
                    >
                      {copiedMode === 'link' ? <Check size={14} /> : <Copy size={14} />}
                      <span>{copiedMode === 'link' ? 'Tautan Tersalin!' : 'Salin Tautan'}</span>
                    </button>
                  </div>
                </div>
              )}
              <p className="public-token-warning">
                {successInfo.warning || 'Bagikan kode 6 digit ini kepada penumpang yang memesan di loket. Kode otomatis nonaktif setelah perjalanan selesai.'}
              </p>
            </div>
          )}

          <div className="trip-info-grid">
            <div className="trip-info-item">
              <span>ID Perjalanan</span>
              <strong className="trip-id-cell">{detail.trip_id}</strong>
            </div>
            <div className="trip-info-item">
              <span>Kendaraan</span>
              <span className="trip-plate-badge">{detail.plate_number || trip.plate_number || '—'}</span>
            </div>
            <div className="trip-info-item">
              <span>Status Perjalanan</span>
              <div><TripStatusPill status={detail.status} /></div>
            </div>
            <div className="trip-info-item">
              <span>Agen Asal & Penumpang</span>
              <strong>{detail.agency_branch || trip.agency_branch || 'Pusat'} &bull; {detail.passenger_count ?? trip.passenger_count ?? 0} penumpang</strong>
            </div>
            <div className="trip-info-item">
              <span>Jadwal Keberangkatan</span>
              <strong>{formatTime(detail.scheduled_departure_at || trip.scheduled_departure_at)}</strong>
            </div>
            <div className="trip-info-item">
              <span>Waktu Mulai Aktual</span>
              <strong>{formatTime(detail.started_at)}</strong>
            </div>
            {isTwoWayRoute ? (
              <>
                <div className="trip-info-item">
                  <span>Rute & Arah Perjalanan</span>
                  <strong>{routeInfo?.label || `${twoWayEta.data?.origin || 'Asal'} ➔ ${twoWayEta.data?.destination || 'Tujuan'}`}</strong>
                </div>
                <div className="trip-info-item">
                  <span>Waktu Selesai</span>
                  <strong>{formatTime(detail.ended_at)}</strong>
                </div>
              </>
            ) : (
              <>
                <div className="trip-info-item">
                  <span>Kedatangan Hajimena</span>
                  <strong>{detail.arrived_hajimena_at ? `Tiba: ${formatTime(detail.arrived_hajimena_at)}` : 'Belum tiba'}</strong>
                </div>
                <div className="trip-info-item">
                  <span>Waktu Selesai (Kotabumi)</span>
                  <strong>{formatTime(detail.ended_at)}</strong>
                </div>
              </>
            )}
          </div>

          {!isLegacyCorridor && (isTwoWayRoute || twoWayEta.loading || twoWayEta.error) && (
            <TwoWayEtaPanel
              state={twoWayEta}
              vehiclePlate={detail.plate_number || trip.plate_number}
              modal
            />
          )}

          {Array.isArray(detail.targets) && detail.targets.length > 0 && (
            <div className="trip-modal-section" style={{ marginTop: '12px' }}>
              <h3 className="trip-modal-section-title">Estimasi Waktu Tiba (ETA) per Target</h3>
              <div className="trip-info-grid">
                {detail.targets.map((t) => (
                  <div key={t.sequence_no ?? t.name} className="trip-info-item">
                    <span>{t.name} ({t.remaining_straight_line_m != null ? `${(t.remaining_straight_line_m / 1000).toFixed(1)} km` : '—'})</span>
                    <strong>{formatTargetEta(t.eta)}</strong>
                    {t.eta?.method && (
                      <small style={{ color: '#5c7265', fontSize: '11px' }}>
                        {t.eta.status === 'predicted' ? 'AI' : 'Fallback'} &bull; {t.eta.model_version ?? t.eta.method}
                      </small>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="trip-controls-card">
            <span className="trip-controls-title">Kontrol Alur & Tiket Penumpang (Operator)</span>
            {['planned', 'active'].includes(detail.status) && (
              <form onSubmit={handleSaveSchedule} className="trip-schedule-inline">
                <label>
                  <span>Agen</span>
                  <select value={branchInput} onChange={(e) => setBranchInput(e.target.value)} disabled={savingSchedule}>
                    {AGENCY_BRANCHES.map((b) => <option key={b} value={b}>{b}</option>)}
                  </select>
                </label>
                <label>
                  <span>Jadwal (WIB)</span>
                  <input type="datetime-local" value={schedInput} onChange={(e) => setSchedInput(e.target.value)} disabled={savingSchedule} />
                </label>
                <label>
                  <span>Penumpang</span>
                  <input type="number" min="0" max="100" value={paxInput} onChange={(e) => setPaxInput(e.target.value)} disabled={savingSchedule} />
                </label>
                <button type="submit" className="trip-detail-btn" disabled={savingSchedule}>
                  {savingSchedule ? 'Menyimpan...' : 'Simpan Loket'}
                </button>
              </form>
            )}
            <div className="trip-controls-actions">
              {['planned', 'active'].includes(detail.status) && (
                <button
                  type="button"
                  className="trip-btn-action trip-btn-action--ticket"
                  onClick={handleIssueCode}
                  disabled={loading}
                >
                  <Ticket size={15} />
                  <span>{detail.has_public_code ? 'Buat Ulang Kode 6 Digit' : 'Generate Kode 6 Digit'}</span>
                </button>
              )}

              {detail.status === 'planned' && (
                <button
                  type="button"
                  className="trip-btn-action trip-btn-action--start"
                  onClick={handleStart}
                  disabled={loading}
                >
                  <Play size={15} />
                  <span>Mulai Perjalanan</span>
                </button>
              )}

              {detail.status === 'active' && isTwoWayRoute && (
                <button
                  type="button"
                  className="trip-btn-action trip-btn-action--complete"
                  onClick={handleComplete}
                  disabled={loading}
                >
                  <CheckCircle2 size={15} />
                  <span>Selesaikan Perjalanan ({routeInfo?.destination || 'Tiba'})</span>
                </button>
              )}

              {detail.status === 'active' && !isTwoWayRoute && !detail.arrived_hajimena_at && (
                <button
                  type="button"
                  className="trip-btn-action trip-btn-action--arrive"
                  onClick={handleArriveHajimena}
                  disabled={loading}
                >
                  <MapPin size={15} />
                  <span>Catat Tiba di Hajimena</span>
                </button>
              )}

              {detail.status === 'active' && !isTwoWayRoute && detail.arrived_hajimena_at && (
                <button
                  type="button"
                  className="trip-btn-action trip-btn-action--complete"
                  onClick={handleComplete}
                  disabled={loading}
                >
                  <CheckCircle2 size={15} />
                  <span>Selesaikan di Kotabumi (Akhiri Trip)</span>
                </button>
              )}

              {['planned', 'active'].includes(detail.status) && (
                <button
                  type="button"
                  className="trip-btn-action trip-btn-action--cancel"
                  onClick={handleCancel}
                  disabled={loading}
                >
                  <Ban size={15} />
                  <span>Batalkan</span>
                </button>
              )}

              {detail.status === 'completed' && (
                <span style={{ fontSize: '12px', color: '#276b42', fontWeight: 600 }}>
                  {isTwoWayRoute
                    ? `Perjalanan rute ${routeInfo?.label || ''} telah selesai. Kode publik penumpang telah dinonaktifkan.`
                    : 'Perjalanan telah selesai di Kotabumi. Kode publik penumpang telah dinonaktifkan.'}
                </span>
              )}
            </div>
          </div>

          <div className="trip-modal-section">
            <h3 className="trip-modal-section-title">Riwayat Titik Telemetri GPS ({positions.length} titik)</h3>
            <div className="trip-table-wrap" style={{ maxHeight: '200px' }}>
              <table className="trip-positions-table">
                <thead>
                  <tr>
                    <th>Waktu Pengamatan (WIB)</th>
                    <th>Latitude</th>
                    <th>Longitude</th>
                    <th>Kecepatan</th>
                    <th>Status GPS</th>
                  </tr>
                </thead>
                <tbody>
                  {positions.length ? (
                    positions.map((pos, idx) => (
                      <tr key={pos.id ?? idx}>
                        <td>{formatTime(pos.observed_at)}</td>
                        <td>{pos.latitude != null ? Number(pos.latitude).toFixed(6) : '—'}</td>
                        <td>{pos.longitude != null ? Number(pos.longitude).toFixed(6) : '—'}</td>
                        <td>{pos.speed_kmh != null ? `${pos.speed_kmh} km/jam` : '—'}</td>
                        <td>
                          <StatusPill tone={pos.gps_valid ? 'mint' : 'rose'}>
                            {pos.gps_valid ? 'Valid' : 'Invalid'}
                          </StatusPill>
                        </td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan="5" style={{ textAlign: 'center', padding: '16px', color: '#63796d' }}>
                        Belum ada riwayat koordinat GPS untuk perjalanan ini.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

function CreateTripModal({ token, vehicles, defaultBranch = 'Tanjung Karang', onClose, onCreated, onUnauthorized }) {
  const [selectedVehicle, setSelectedVehicle] = useState(vehicles[0]?.id || '')
  const [routeDirection, setRouteDirection] = useState('TK_to_H')
  const [agencyBranch, setAgencyBranch] = useState(AGENCY_BRANCHES.includes(defaultBranch) ? defaultBranch : 'Tanjung Karang')
  const [scheduledWib, setScheduledWib] = useState(() => toWibInputValue())
  const [passengerCount, setPassengerCount] = useState('1')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const submit = async (e) => {
    e.preventDefault()
    if (!selectedVehicle) return
    setBusy(true)
    setError('')
    try {
      const created = await createTrip(token, selectedVehicle, {
        etaRouteDirection: routeDirection || null,
        scheduledDepartureAt: scheduledWib ? fromWibInputValue(scheduledWib) : null,
        agencyBranch,
        passengerCount: Number(passengerCount || 0),
      })
      rememberTripRouteHint(created?.trip_id, routeDirection || 'legacy')
      onCreated()
      onClose()
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || (err.status === 403 && /dinonaktifkan/i.test(err.message)))) {
        onUnauthorized?.(err.message)
        return
      }
      if (err.status === 403 || err.status === 404) {
        setError('Akses ditolak: Anda tidak memiliki wewenang untuk kendaraan ini.')
      } else {
        setError(err.message || 'Gagal membuat perjalanan baru.')
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="trip-modal-overlay" onClick={onClose}>
      <div className="trip-modal" style={{ maxWidth: '520px' }} onClick={(e) => e.stopPropagation()}>
        <div className="trip-modal-header">
          <h2>
            <Plus size={20} />
            <span>Buat Perjalanan & Jadwal Loket</span>
          </h2>
          <button type="button" className="trip-modal-close" onClick={onClose} aria-label="Tutup modal">
            <X size={20} />
          </button>
        </div>
        <form onSubmit={submit} className="trip-modal-body">
          {error && (
            <div className="access-denied-box">
              <ShieldAlert size={20} />
              <div>{error}</div>
            </div>
          )}
          <div className="create-trip-form">
            <div className="create-trip-field">
              <label htmlFor="vehicle-select">Pilih Kendaraan Armada</label>
              <select
                id="vehicle-select"
                className="create-trip-select"
                value={selectedVehicle}
                onChange={(e) => setSelectedVehicle(e.target.value)}
                disabled={busy}
              >
                {vehicles.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.plate} — {v.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="create-trip-field">
              <label htmlFor="route-direction-select">Rute & Arah Perjalanan</label>
              <select
                id="route-direction-select"
                className="create-trip-select"
                value={routeDirection}
                onChange={(e) => setRouteDirection(e.target.value)}
                disabled={busy}
              >
                <option value="TK_to_H">Tanjung Karang ➔ Hajimena (ETA Random Forest)</option>
                <option value="H_to_TK">Hajimena ➔ Tanjung Karang (ETA Random Forest)</option>
                <option value="">Koridor Penuh: Tanjung Karang ➔ Hajimena ➔ Kotabumi</option>
              </select>
              <small style={{ color: '#5c7265', fontSize: '11px', marginTop: '4px', lineHeight: 1.45 }}>
                {routeDirection
                  ? 'Perjalanan dua arah menggunakan model AI Random Forest tanpa titik singgah Kotabumi.'
                  : 'Koridor penuh memakai alur tiga titik (Tanjung Karang ➔ Hajimena ➔ Kotabumi) dan tidak memakai model ETA dua arah.'}
              </small>
            </div>
            <div className="trip-info-grid" style={{ padding: '12px' }}>
              <div className="create-trip-field">
                <label htmlFor="agency-branch-select">Kantor Agen Asal</label>
                <select
                  id="agency-branch-select"
                  className="create-trip-select"
                  value={agencyBranch}
                  onChange={(e) => setAgencyBranch(e.target.value)}
                  disabled={busy}
                >
                  {AGENCY_BRANCHES.map((b) => (
                    <option key={b} value={b}>{b}</option>
                  ))}
                </select>
              </div>
              <div className="create-trip-field">
                <label htmlFor="passenger-count-input">Jumlah Penumpang</label>
                <input
                  id="passenger-count-input"
                  type="number"
                  min="0"
                  max="100"
                  className="create-trip-select"
                  value={passengerCount}
                  onChange={(e) => setPassengerCount(e.target.value)}
                  disabled={busy}
                />
              </div>
            </div>
            <div className="create-trip-field">
              <label htmlFor="scheduled-wib-input">Jadwal Keberangkatan Pasti (WIB)</label>
              <input
                id="scheduled-wib-input"
                type="datetime-local"
                className="create-trip-select"
                value={scheduledWib}
                onChange={(e) => setScheduledWib(e.target.value)}
                disabled={busy}
              />
            </div>
          </div>
          <div className="create-trip-actions">
            <button type="button" className="outline-button" onClick={onClose} disabled={busy}>
              Batal
            </button>
            <button type="submit" className="trip-create-btn" disabled={busy || !selectedVehicle}>
              {busy ? 'Menyimpan...' : 'Simpan Perjalanan (Planned)'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

function TripCorridorFlow({ trip, className = '' }) {
  const dir = trip.eta_route_direction ?? readTripRouteHint(trip.trip_id)
  if (dir === 'H_to_TK') {
    return (
      <div className={`trip-corridor-flow ${className}`}>
        <span>Hajimena</span>
        <span className="trip-corridor-arrow">➔</span>
        <span>Tg. Karang</span>
      </div>
    )
  }
  if (dir === 'TK_to_H') {
    return (
      <div className={`trip-corridor-flow ${className}`}>
        <span>Tg. Karang</span>
        <span className="trip-corridor-arrow">➔</span>
        <span>Hajimena</span>
      </div>
    )
  }
  return (
    <div className={`trip-corridor-flow ${className}`}>
      <span>Tg. Karang</span>
      <span className="trip-corridor-arrow">➔</span>
      <strong style={{ color: trip.arrived_hajimena_at ? '#2d784c' : 'inherit' }}>
        {trip.arrived_hajimena_at ? 'Hajimena (Tiba)' : 'Hajimena'}
      </strong>
      <span className="trip-corridor-arrow">➔</span>
      <span>Kotabumi</span>
    </div>
  )
}

function TripManagementPage({ token, vehicles = [], userProfile = null, onTripUpdated, onUnauthorized }) {
  const [trips, setTrips] = useState([])
  const [filter, setFilter] = useState('Semua')
  const [loading, setLoading] = useState(true)
  const [selectedTrip, setSelectedTrip] = useState(null)
  const [showCreate, setShowCreate] = useState(false)
  const [errorBanner, setErrorBanner] = useState('')
  const [refreshTrigger, setRefreshTrigger] = useState(0)

  useEffect(() => {
    let active = true
    async function load() {
      setLoading(true)
      setErrorBanner('')
      try {
        const data = await listTrips(token, { status: filter })
        if (active) setTrips(data)
      } catch (err) {
        if (active) {
          if (err instanceof ApiError && (err.status === 401 || (err.status === 403 && /dinonaktifkan/i.test(err.message)))) {
            onUnauthorized?.(err.message)
            return
          }
          if (err.status === 403) {
            setErrorBanner('Akses ditolak: Akun Anda tidak memiliki hak membaca riwayat perjalanan ini.')
          } else {
            setErrorBanner(err.message || 'Gagal memuat daftar perjalanan.')
          }
        }
      } finally {
        if (active) setLoading(false)
      }
    }
    load()
    return () => { active = false }
  }, [filter, token, refreshTrigger, onUnauthorized])

  const counts = useMemo(() => {
    return {
      Semua: trips.length,
      active: trips.filter((t) => t.status === 'active').length,
      planned: trips.filter((t) => t.status === 'planned').length,
      completed: trips.filter((t) => t.status === 'completed').length,
      canceled: trips.filter((t) => t.status === 'canceled').length,
    }
  }, [trips])

  return (
    <>
      <PageHeader
        title="Riwayat & Operasional Agen"
        subtitle={userProfile?.agency_branch
          ? `Agen ${userProfile.agency_branch} • Kelola jadwal keberangkatan, pantau penumpang hari ini, dan buat kode 6 digit.`
          : 'Pantau armada hari ini, kelola jadwal keberangkatan, dan terbitkan kode 6 digit tiket penumpang.'}
        connected={true}
        loading={loading}
      />
      {errorBanner && (
        <div className="access-denied-box" style={{ marginBottom: '18px' }}>
          <ShieldAlert size={20} />
          <div>{errorBanner}</div>
        </div>
      )}

      <div className="trip-management-card">
        <div className="trip-toolbar">
          <div className="trip-filter-tabs">
            {['Semua', 'active', 'planned', 'completed', 'canceled'].map((st) => {
              const label = {
                Semua: 'Semua',
                active: 'Berlangsung',
                planned: 'Terjadwal',
                completed: 'Selesai',
                canceled: 'Dibatalkan',
              }[st]
              return (
                <button
                  key={st}
                  type="button"
                  className={`trip-filter-tab ${filter === st ? 'trip-filter-tab--active' : ''}`}
                  onClick={() => setFilter(st)}
                >
                  <span>{label}</span>
                  {counts[st] != null && <span className="trip-filter-count">{counts[st]}</span>}
                </button>
              )
            })}
          </div>

          <button
            type="button"
            className="trip-create-btn"
            onClick={() => setShowCreate(true)}
          >
            <Plus size={16} />
            <span>Buat Trip Baru</span>
          </button>
        </div>

        <div className="trip-table-wrap">
          <table className="trip-table">
            <thead>
              <tr>
                <th scope="col">ID Perjalanan</th>
                <th scope="col">Kendaraan</th>
                <th scope="col">Status Perjalanan</th>
                <th scope="col">Progres Koridor</th>
                <th scope="col">Waktu Mulai</th>
                <th scope="col">Waktu Selesai</th>
                <th scope="col" style={{ textAlign: 'right' }}>Aksi</th>
              </tr>
            </thead>
            <tbody>
              {loading && !trips.length ? (
                <tr>
                  <td colSpan="7" style={{ textAlign: 'center', padding: '32px', color: '#63796d' }}>
                    <LoaderCircle size={22} className="spin" style={{ margin: '0 auto 8px' }} />
                    <div>Memuat riwayat perjalanan...</div>
                  </td>
                </tr>
              ) : trips.length ? (
                trips.map((trip) => {
                  const vehicleObj = vehicles.find((v) => v.id === trip.vehicle_id)
                  const plateText = trip.plate_number !== '—' ? trip.plate_number : vehicleObj?.plate || trip.vehicle_id || '—'
                  return (
                    <tr key={trip.trip_id}>
                      <td className="trip-id-cell">{trip.trip_id}</td>
                      <td>
                        <span className="trip-plate-badge">{plateText}</span>
                        <div style={{ fontSize: '10px', color: '#6b7e6b', marginTop: '3px' }}>
                          {trip.agency_branch || 'Pusat'} &bull; {trip.passenger_count ?? 0} pnp
                          {trip.has_public_code ? ' • Kode aktif' : ''}
                        </div>
                      </td>
                      <td>
                        <TripStatusPill status={trip.status} />
                      </td>
                      <td>
                        <TripCorridorFlow trip={trip} />
                      </td>
                      <td>{formatTime(trip.started_at || trip.scheduled_departure_at)}</td>
                      <td>{formatTime(trip.ended_at)}</td>
                      <td style={{ textAlign: 'right' }}>
                        <button
                          type="button"
                          className="trip-detail-btn"
                          onClick={() => setSelectedTrip(trip)}
                        >
                          <Settings2 size={13} />
                          <span>Kelola / Detail</span>
                        </button>
                      </td>
                    </tr>
                  )
                })
              ) : (
                <tr>
                  <td colSpan="7" style={{ textAlign: 'center', padding: '36px', color: '#63796d' }}>
                    Tidak ada perjalanan yang sesuai dengan filter ini.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="trip-mobile-list">
          {loading && !trips.length ? (
            <div className="trip-mobile-empty">
              <LoaderCircle size={22} className="spin" style={{ margin: '0 auto 8px' }} />
              <div>Memuat riwayat perjalanan...</div>
            </div>
          ) : trips.length ? (
            trips.map((trip) => {
              const vehicleObj = vehicles.find((v) => v.id === trip.vehicle_id)
              const plateText = trip.plate_number !== '—' ? trip.plate_number : vehicleObj?.plate || trip.vehicle_id || '—'
              return (
                <article key={trip.trip_id} className="trip-mobile-card">
                  <div className="trip-mobile-card-top">
                    <span className="trip-plate-badge">{plateText}</span>
                    <TripStatusPill status={trip.status} />
                  </div>
                  <div className="trip-mobile-card-id">{trip.trip_id}</div>
                  <TripCorridorFlow trip={trip} className="trip-mobile-corridor" />
                  <div className="trip-mobile-times">
                    <div>
                      <span>Mulai</span>
                      <strong>{formatTime(trip.started_at)}</strong>
                    </div>
                    <div>
                      <span>Selesai</span>
                      <strong>{formatTime(trip.ended_at)}</strong>
                    </div>
                  </div>
                  <button
                    type="button"
                    className="trip-detail-btn trip-mobile-detail-btn"
                    onClick={() => setSelectedTrip(trip)}
                  >
                    <Settings2 size={14} />
                    <span>Kelola / Detail</span>
                  </button>
                </article>
              )
            })
          ) : (
            <div className="trip-mobile-empty">
              Tidak ada perjalanan yang sesuai dengan filter ini.
            </div>
          )}
        </div>
      </div>

      {selectedTrip && (
        <TripDetailModal
          trip={selectedTrip}
          token={token}
          onClose={() => setSelectedTrip(null)}
          onUpdated={() => {
            setRefreshTrigger((k) => k + 1)
            onTripUpdated?.()
          }}
          onUnauthorized={onUnauthorized}
        />
      )}

      {showCreate && (
        <CreateTripModal
          token={token}
          vehicles={vehicles}
          defaultBranch={userProfile?.agency_branch || 'Tanjung Karang'}
          onClose={() => setShowCreate(false)}
          onCreated={() => {
            setRefreshTrigger((k) => k + 1)
            onTripUpdated?.()
          }}
          onUnauthorized={onUnauthorized}
        />
      )}
    </>
  )
}

function Brand({ light = false, withTagline = false }) {
  return (
    <div className={`brand ${light ? 'brand--light' : ''}`} aria-label="NEXUS — Track With The Journey!">
      <span className="brand-icon brand-icon--nexus" aria-hidden="true">
        <svg viewBox="0 0 28 24" width="22" height="19" fill="none">
          <g transform="skewX(-12) translate(4, 2)">
            <rect x="0" y="0" width="7" height="6.5" fill="currentColor" />
            <rect x="7" y="0" width="7" height="6.5" fill="currentColor" opacity="0.22" />
            <rect x="14" y="0" width="7" height="6.5" fill="currentColor" />
            <rect x="0" y="6.5" width="7" height="6.5" fill="currentColor" opacity="0.22" />
            <rect x="7" y="6.5" width="7" height="6.5" fill="currentColor" />
            <rect x="14" y="6.5" width="7" height="6.5" fill="currentColor" opacity="0.22" />
            <rect x="0" y="13" width="7" height="6.5" fill="currentColor" />
            <rect x="7" y="13" width="7" height="6.5" fill="currentColor" opacity="0.22" />
            <rect x="14" y="13" width="7" height="6.5" fill="currentColor" />
          </g>
        </svg>
      </span>
      <span className="brand-text-wrap">
        <span className="brand-nexus-word">NEXUS</span>
        {withTagline && <small className="brand-tagline">TRACK WITH THE JOURNEY!</small>}
      </span>
    </div>
  )
}

function RouteIllustration() {
  return (
    <div className="travel-hero-panel" role="region" aria-label="Koridor Pemantauan NEXUS Lampung">
      <div className="nexus-hero-glass-strip">
        <div className="nexus-hero-top">
          <span className="nexus-hero-badge">
            <span className="live-pulse-dot" />
            Pelacakan GPS Real-Time
          </span>
          <span className="nexus-hero-corridor">Koridor Lampung</span>
        </div>
        <div className="nexus-hero-bottom">
          <strong>Tanjung Karang &rarr; Hajimena &rarr; Kotabumi</strong>
          <small>Pemantauan posisi armada, telemetri IoT, dan estimasi waktu tiba otomatis</small>
        </div>
      </div>
    </div>
  )
}

function PassengerTrackPage({ code, onBack }) {
  const [trip, setTrip] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [focusKey, setFocusKey] = useState(0)

  useEffect(() => {
    let active = true
    async function fetchTrip() {
      try {
        const result = await getPublicTrip(code)
        if (active) {
          setTrip(result)
          setError('')
        }
      } catch (err) {
        if (active) {
          setError(err.message || 'Kode perjalanan tidak berlaku atau perjalanan telah selesai.')
        }
      } finally {
        if (active) setLoading(false)
      }
    }

    fetchTrip()
    const timer = setInterval(fetchTrip, REFRESH_INTERVAL_MS)
    return () => {
      active = false
      clearInterval(timer)
    }
  }, [code])

  if (loading && !trip) {
    return (
      <div className="passenger-shell">
        <header className="passenger-topbar">
          <Brand />
          <button type="button" className="outline-button" onClick={onBack}>
            <LogOut size={15} /> Kembali
          </button>
        </header>
        <main className="passenger-main">
          <div className="empty-list" style={{ marginTop: '60px' }}>
            <LoaderCircle size={36} className="spin" />
            <strong>Menghubungkan ke perjalanan...</strong>
            <p>Mencari koordinat dan status perjalanan aktif.</p>
          </div>
        </main>
      </div>
    )
  }

  if (error && !trip) {
    return (
      <div className="passenger-shell">
        <header className="passenger-topbar">
          <Brand />
          <button type="button" className="outline-button" onClick={onBack}>
            <LogOut size={15} /> Masuk Akun
          </button>
        </header>
        <main className="passenger-main">
          <div className="passenger-error-card">
            <span className="passenger-error-icon">
              <AlertTriangle size={28} />
            </span>
            <h3>Perjalanan Tidak Tersedia</h3>
            <p>{error}</p>
            <button type="button" className="floating-card-action" onClick={onBack} style={{ marginTop: '10px' }}>
              Coba Kode Lain
            </button>
          </div>
        </main>
      </div>
    )
  }

  if (trip?.status === 'completed' || trip?.status === 'canceled') {
    return (
      <div className="passenger-shell">
        <header className="passenger-topbar">
          <Brand />
          <button type="button" className="outline-button" onClick={onBack}>
            <LogOut size={15} /> Kembali
          </button>
        </header>
        <main className="passenger-main">
          <div className="passenger-error-card">
            <span className="passenger-error-icon" style={{ background: '#eaf5eb', color: '#276b42' }}>
              <CheckCircle2 size={28} />
            </span>
            <h3>Perjalanan Telah Selesai</h3>
            <p>
              Armada telah tiba di tujuan akhir dan perjalanan telah resmi diselesaikan. Sesuai kebijakan privasi, kode akses publik untuk perjalanan ini telah dinonaktifkan.
            </p>
            <button type="button" className="floating-card-action" onClick={onBack} style={{ marginTop: '10px' }}>
              Kembali ke Menu Utama
            </button>
          </div>
        </main>
      </div>
    )
  }

  const vehiclePosition = trip?.position?.latitude !== null && trip?.position?.latitude !== undefined
    && trip?.position?.longitude !== null && trip?.position?.longitude !== undefined
    ? [trip.position.latitude, trip.position.longitude]
    : null

  const vehicleObj = {
    id: 'passenger-active-trip',
    plate: trip?.plate_number || 'Armada Travel',
    name: trip?.vehicle_name || 'Kendaraan Dipesan',
    speed: trip?.position?.speed_kmh,
    position: vehiclePosition,
    locationStatus: trip?.position?.location_status ?? 'no_location',
    observedAt: trip?.position?.observed_at,
    receivedAt: trip?.position?.received_at,
    ageSeconds: trip?.position?.data_age_seconds,
  }

  const targets = (trip?.targets ?? []).map((t) => ({
    name: t.name,
    position: [t.latitude, t.longitude],
    sequence: t.sequence_no,
    remainingMeters: t.remaining_straight_line_m,
    eta: t.eta,
  }))

  const twoWay = trip?.two_way_eta || null
  const isTwoWayPassenger = Boolean(trip?.eta_route_direction === 'H_to_TK' || trip?.eta_route_direction === 'TK_to_H')
  const isHtoTkPassenger = trip?.eta_route_direction === 'H_to_TK'
  const nextPassengerTarget = targets.find((t) => !(t.name === 'Hajimena' && trip?.arrived_hajimena_at)) ?? targets[0] ?? null
  const passengerNav = trip?.status === 'active'
    ? (isTwoWayPassenger
      ? {
        active: true,
        originPos: isHtoTkPassenger ? defaultTargets[0].position : routeOrigin.position,
        destinationPos: isHtoTkPassenger ? routeOrigin.position : defaultTargets[0].position,
        fallbackCoordinates: isHtoTkPassenger ? [...KARONA_ROAD_WAYPOINTS].reverse() : KARONA_ROAD_WAYPOINTS,
        hudText: twoWay?.predicted_remaining_minutes != null
          ? `Menuju ${trip?.destination || (isHtoTkPassenger ? 'Tanjung Karang' : 'Hajimena')} • ${Math.round(Number(twoWay.predicted_remaining_minutes))} mnt`
          : `Menuju ${trip?.destination || (isHtoTkPassenger ? 'Tanjung Karang' : 'Hajimena')}`,
      }
      : nextPassengerTarget?.position
        ? {
          active: true,
          originPos: routeOrigin.position,
          destinationPos: nextPassengerTarget.position,
          fallbackCoordinates: nextPassengerTarget.name === 'Hajimena' ? KARONA_ROAD_WAYPOINTS : null,
          hudText: `Menuju ${nextPassengerTarget.name}`,
        }
        : { active: false })
    : { active: false }

  const departureText = trip?.status === 'planned'
    ? `Dijadwalkan berangkat: ${formatTime(trip?.scheduled_departure_at)}`
    : `Berangkat: ${formatTime(trip?.started_at || trip?.scheduled_departure_at)}`

  const passengerTwoWayRemainingSecs = twoWay?.predicted_remaining_seconds
    ?? (twoWay?.predicted_remaining_minutes != null ? Number(twoWay.predicted_remaining_minutes) * 60 : null)
  const passengerTwoWayPredicted = twoWay && ['available', 'delayed'].includes(twoWay.eta_status)
    && passengerTwoWayRemainingSecs != null

  return (
    <div className="passenger-shell">
      <header className="passenger-topbar">
        <Brand />
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          <span className="passenger-badge">
            <ShieldCheck size={14} /> MODE PENUMPANG
          </span>
          <button type="button" className="outline-button" onClick={onBack}>
            <LogOut size={15} /> Ganti Kode
          </button>
        </div>
      </header>

      <main className="passenger-main">
        <div className="passenger-hero">
          <h1>Pelacakan Perjalanan Langsung</h1>
          <p>
            Kendaraan <strong>{trip?.plate_number || 'Travel'}</strong>
            {trip?.vehicle_name ? ` (${trip.vehicle_name})` : ''}
            {trip?.agency_branch ? ` • Agen ${trip.agency_branch}` : ''}
            {trip?.origin && trip?.destination
              ? ` • Rute ${trip.origin} ➔ ${trip.destination}`
              : ' • Rute koridor Lampung'}
          </p>
        </div>

        <div className="corridor-bar">
          <span><Route size={15} />KEBERANGKATAN & STATUS</span>
          <div>
            Status: <strong>{trip?.status === 'planned' ? 'Terjadwal (Belum Berangkat)' : trip?.status === 'active' ? 'Sedang Berlangsung' : trip?.status}</strong>
            &bull; {departureText}
            {trip?.scheduled_departure_at && trip?.status === 'active' && ` (Jadwal: ${formatTime(trip.scheduled_departure_at)})`}
          </div>
        </div>

        <LiveMap
          vehicles={vehiclePosition ? [vehicleObj] : []}
          selectedVehicle={vehicleObj}
          focusKey={focusKey}
          targets={targets}
          navigation={passengerNav}
          onCenter={() => setFocusKey((k) => k + 1)}
        />

        {targets.length > 0 ? (
          <div className="passenger-targets-grid">
            {targets.map((target) => (
              <div key={target.name} className="passenger-target-card">
                <div className="passenger-target-header">
                  <strong>Target: {target.name}</strong>
                  <StatusPill tone={target.name === 'Hajimena' && trip?.arrived_hajimena_at ? 'mint' : 'amber'}>
                    {target.name === 'Hajimena' && trip?.arrived_hajimena_at ? 'Sudah Tiba' : 'Menuju Titik'}
                  </StatusPill>
                </div>
                <div className="passenger-target-stats">
                  <div className="passenger-target-stat">
                    <span>Sisa Jarak Garis Lurus</span>
                    <strong>
                      {target.remainingMeters !== null && target.remainingMeters !== undefined
                        ? `${(target.remainingMeters / 1000).toFixed(1)} km`
                        : '—'}
                    </strong>
                  </div>
                  <div className="passenger-target-stat">
                    <span>Estimasi Tiba (ETA)</span>
                    <strong>{formatTargetEta(target.eta)}</strong>
                  </div>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="passenger-targets-grid">
            <div className="passenger-target-card">
              <div className="passenger-target-header">
                <strong>Estimasi Waktu Tiba ({trip?.destination || 'Tujuan'})</strong>
                <StatusPill
                  tone={
                    twoWay?.eta_status === 'available'
                      ? 'mint'
                      : twoWay?.eta_status === 'delayed' || twoWay?.eta_status === 'no_active_trip'
                        ? 'amber'
                        : 'rose'
                  }
                >
                  {twoWay?.eta_status === 'available'
                    ? 'Online'
                    : twoWay?.eta_status === 'delayed'
                      ? 'Delayed'
                      : twoWay?.eta_status === 'no_active_trip'
                        ? 'Terjadwal'
                        : 'Offline'}
                </StatusPill>
              </div>
              <div className="passenger-target-stats">
                <div className="passenger-target-stat">
                  <span>Perkiraan Sisa Waktu</span>
                  <strong>
                    {passengerTwoWayPredicted
                      ? formatDurationMinutes(passengerTwoWayRemainingSecs)
                      : twoWay?.eta_status === 'no_active_trip'
                        ? 'Menunggu berangkat'
                        : 'Tidak tersedia'}
                  </strong>
                </div>
                <div className="passenger-target-stat">
                  <span>Perkiraan Tiba (WIB)</span>
                  <strong>
                    {passengerTwoWayPredicted
                      ? (formatClockWIB(twoWay.estimated_arrival_time) || '—')
                      : '—'}
                  </strong>
                </div>
              </div>
            </div>
            <div className="passenger-target-card">
              <div className="passenger-target-header">
                <strong>Armada & Keberangkatan</strong>
                <StatusPill tone={statusTone(vehicleObj.locationStatus)}>
                  {statusText[vehicleObj.locationStatus] ?? vehicleObj.locationStatus}
                </StatusPill>
              </div>
              <div className="passenger-target-stats">
                <div className="passenger-target-stat">
                  <span>Kendaraan Dipesan</span>
                  <strong>{trip?.plate_number || '—'}</strong>
                </div>
                <div className="passenger-target-stat">
                  <span>Kecepatan / Pembaruan</span>
                  <strong>{vehicleObj.position ? formatSpeed(vehicleObj.speed) : departureText}</strong>
                </div>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  )
}

const AUTH_STORAGE_KEYS = {
  token: 'nexus_auth_token',
  profile: 'nexus_auth_profile',
  email: 'nexus_remember_email',
  remember: 'nexus_remember_me',
}

function readStorage(key) {
  try {
    return window.localStorage.getItem(key)
  } catch {
    return null
  }
}

function writeStorage(key, value) {
  try {
    window.localStorage.setItem(key, value)
  } catch {
    // Abaikan bila penyimpanan lokal diblokir browser/WebView.
  }
}

function removeStorage(key) {
  try {
    window.localStorage.removeItem(key)
  } catch {
    // Abaikan bila penyimpanan lokal diblokir browser/WebView.
  }
}

function readStoredProfile() {
  const raw = readStorage(AUTH_STORAGE_KEYS.profile)
  if (!raw) return null
  try {
    return JSON.parse(raw)
  } catch {
    return null
  }
}

function clearSavedSession() {
  removeStorage(AUTH_STORAGE_KEYS.token)
  removeStorage(AUTH_STORAGE_KEYS.profile)
}

function LoginPage({ onLogin, busy, error, onTrackTrip }) {
  const [mode, setMode] = useState('operator')
  const [rememberMe, setRememberMe] = useState(() => readStorage(AUTH_STORAGE_KEYS.remember) !== '0')
  const [email, setEmail] = useState(() => readStorage(AUTH_STORAGE_KEYS.email) || '')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [tripCode, setTripCode] = useState('')

  const submit = (event) => {
    event.preventDefault()
    if (mode === 'operator') {
      if (!busy && email.trim() && password) onLogin(email.trim(), password, rememberMe)
    } else {
      const cleaned = extractTripCode(tripCode)
      if (cleaned && onTrackTrip) onTrackTrip(cleaned)
    }
  }

  return (
    <main className="login-page">
      <section className="login-story" aria-labelledby="login-story-title">
        <img
          src="/nexus-shuttle-hero.jpg"
          alt=""
          aria-hidden="true"
          className="login-story-bg"
        />
        <div className="login-story-scrim" aria-hidden="true" />
        <div className="login-story-blur-mask" aria-hidden="true" />
        <Brand light withTagline />
        <div className="login-story-content">
          <div className="hero-corridor-label">
            <span className="dot" />
            <span>IOT-BASED VEHICLE TRACKING SYSTEM</span>
          </div>
          <h1 id="login-story-title">
            Pantau Lokasi Travel &<br />
            <span>Waktu Sampai.</span>
          </h1>
          <p>
            Engineered to Connect. Designed to Track. Ketahui posisi kendaraan terkini dan perkiraan waktu tiba perjalanan Anda secara real-time.
          </p>

          <RouteIllustration />

          <div className="story-features">
            <span><Check size={15} /> Pelacakan Real-Time</span>
            <span><Check size={15} /> Estimasi Tiba Otomatis</span>
            <span><Check size={15} /> Layanan Antar Kota</span>
          </div>
        </div>
        <div className="login-story-footer">
          <span>NEXUS &bull; Track With The Journey!</span>
          <span>Tanjung Karang &bull; Hajimena &bull; Kotabumi</span>
        </div>
      </section>

      <section className="login-form-panel" aria-labelledby="login-title">
        <div className="mobile-login-brand"><Brand withTagline /></div>
        <div className="login-card">
          <div className="login-tabs" role="tablist">
            <button
              type="button"
              className={`login-tab-button ${mode === 'operator' ? 'login-tab-button--active' : ''}`}
              onClick={() => setMode('operator')}
            >
              <LockKeyhole size={14} /> Login Operator
            </button>
            <button
              type="button"
              className={`login-tab-button ${mode === 'passenger' ? 'login-tab-button--active' : ''}`}
              onClick={() => setMode('passenger')}
            >
              <Route size={14} /> Cek Tiket Penumpang
            </button>
          </div>

          <span className="login-welcome-icon"><LockKeyhole size={24} /></span>
          <p className="eyebrow">{mode === 'operator' ? 'PORTAL OPERASIONAL' : 'PELACAKAN TIKET'}</p>
          <h2 id="login-title">
            {mode === 'operator' ? 'Masuk Akun Operator' : 'Lacak Mobil Travel Anda'}
          </h2>
          <p className="login-description">
            {mode === 'operator'
              ? 'Silakan masuk dengan akun resmi untuk mengatur perjalanan armada travel.'
              : 'Ketikkan kode perjalanan dari tiket travel Anda untuk melihat posisi mobil dan perkiraan menit sampai.'}
          </p>

          <form onSubmit={submit} aria-busy={busy}>
            <fieldset disabled={busy}>
              {mode === 'operator' ? (
                <>
                  <div className="form-field">
                    <label htmlFor="login-user">Email Operator</label>
                    <div className="input-wrap">
                      <Mail size={18} />
                      <input
                        id="login-user"
                        name="email"
                        type="email"
                        inputMode="email"
                        enterKeyHint="next"
                        autoComplete="username"
                        autoCapitalize="none"
                        autoCorrect="off"
                        spellCheck={false}
                        value={email}
                        onChange={(event) => setEmail(event.target.value)}
                        placeholder="operator@nexus-track.id"
                        required
                        aria-describedby={error ? 'login-error' : undefined}
                        aria-invalid={error ? true : undefined}
                      />
                    </div>
                  </div>
                  <div className="form-field">
                    <label htmlFor="login-password">Kata Sandi</label>
                    <div className="input-wrap">
                      <LockKeyhole size={18} />
                      <input
                        id="login-password"
                        name="password"
                        type={showPassword ? 'text' : 'password'}
                        enterKeyHint="go"
                        autoComplete="current-password"
                        value={password}
                        onChange={(event) => setPassword(event.target.value)}
                        placeholder="Masukkan kata sandi"
                        required
                        aria-describedby={error ? 'login-error' : undefined}
                        aria-invalid={error ? true : undefined}
                      />
                      <button
                        type="button"
                        className="password-toggle"
                        aria-label={showPassword ? 'Sembunyikan kata sandi' : 'Tampilkan kata sandi'}
                        aria-pressed={showPassword}
                        aria-controls="login-password"
                        onClick={() => setShowPassword((value) => !value)}
                      >
                        {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                      </button>
                    </div>
                  </div>

                  <label className="remember-check" htmlFor="login-remember">
                    <input
                      id="login-remember"
                      type="checkbox"
                      checked={rememberMe}
                      onChange={(event) => setRememberMe(event.target.checked)}
                    />
                    <span>Ingat akun saya selalu</span>
                  </label>

                  {error && (
                    <div id="login-error" className="login-error" role="alert">
                      <AlertTriangle size={17} />
                      <span>{error}</span>
                    </div>
                  )}

                  <button type="submit" className="login-submit">
                    {busy ? (
                      <>
                        <LoaderCircle size={18} className="spin" />
                        Sedang masuk...
                      </>
                    ) : (
                      <>
                        Masuk ke Dashboard Travel
                        <ArrowRight size={18} />
                      </>
                    )}
                  </button>
                </>
              ) : (
                <>
                  <div className="form-field">
                    <label htmlFor="trip-code-input">Kode Tiket (6 Digit Angka)</label>
                    <div className="input-wrap">
                      <Ticket size={18} />
                      <input
                        id="trip-code-input"
                        name="code"
                        type="text"
                        inputMode="numeric"
                        enterKeyHint="search"
                        autoCapitalize="none"
                        autoCorrect="off"
                        spellCheck={false}
                        value={tripCode}
                        onChange={(event) => setTripCode(event.target.value)}
                        placeholder="Masukkan 6 digit kode dari loket agen (cth: 482915)"
                        required
                      />
                    </div>
                  </div>

                  <button type="submit" className="login-submit">
                    Lacak Posisi Mobil Sekarang <ArrowRight size={18} />
                  </button>
                </>
              )}
            </fieldset>
          </form>

          <div className="login-security">
            <ShieldCheck size={16} />
            <span>
              {mode === 'operator'
                ? 'Akses resmi khusus petugas dan operator armada'
                : 'Layanan publik pemantauan travel Lampung'}
            </span>
          </div>

          <div className="login-help">
            <strong>{mode === 'operator' ? 'Bantuan Akun Operator?' : 'Di mana melihat kode tiket?'}</strong>
            <p>
              {mode === 'operator'
                ? 'Hubungi administrator kantor bila Anda belum memiliki akun atau lupa kata sandi.'
                : 'Kode perjalanan tertera pada struk pemesanan tiket atau dibagikan oleh admin travel Anda.'}
            </p>
          </div>
        </div>

        <footer className="login-form-footer">
          © {new Date().getFullYear()} NEXUS <span>Track With The Journey!</span>
        </footer>
      </section>
    </main>
  )
}

const emptyData = { vehicles: [], trips: [], targets: [], checkedAt: null, warning: '' }

function App() {
  const [passengerCode, setPassengerCode] = useState(() => {
    const params = new URLSearchParams(window.location.search)
    return extractTripCode(params.get('trip') || params.get('code') || '')
  })
  const [token, setToken] = useState(() => readStorage(AUTH_STORAGE_KEYS.token) || null)
  const [profile, setProfile] = useState(() => readStoredProfile())
  const [loginBusy, setLoginBusy] = useState(false)
  const [loginError, setLoginError] = useState('')
  const [page, setPage] = useState('Dashboard')
  const [menuOpen, setMenuOpen] = useState(false)
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState('Semua')
  const [data, setData] = useState(emptyData)
  const [sync, setSync] = useState({ connected: false, loading: true, error: '' })
  const [refreshKey, setRefreshKey] = useState(0)

  useEffect(() => {
    if (!menuOpen) return undefined
    const handleEscape = (event) => {
      if (event.key === 'Escape') {
        setMenuOpen(false)
        document.getElementById('navigation-toggle')?.focus()
      }
    }
    document.addEventListener('keydown', handleEscape)
    return () => document.removeEventListener('keydown', handleEscape)
  }, [menuOpen])

  useEffect(() => {
    if (!token) return undefined
    let disposed = false
    let inFlight = false

    async function refresh() {
      if (inFlight) return
      inFlight = true
      try {
        const payload = await loadDashboard(token)
        if (!profile || !profile.agency_branch) {
          const user = await getProfileDetail(token).catch(() => null)
          if (!disposed && user) {
            setProfile(user)
            if (readStorage(AUTH_STORAGE_KEYS.remember) !== '0') {
              writeStorage(AUTH_STORAGE_KEYS.profile, JSON.stringify(user))
            }
          }
        }
        if (!disposed) {
          setData(payload)
          setSync({ connected: true, loading: false, error: '' })
        }
      } catch (error) {
        if (!disposed) {
          if (error instanceof ApiError && (error.status === 401 || (error.status === 403 && /dinonaktifkan/i.test(error.message)))) {
            clearSavedSession()
            setToken(null)
            setProfile(null)
            setData(emptyData)
            setLoginError(error.status === 403 ? error.message : 'Sesi berakhir atau tidak memiliki izin. Silakan masuk kembali.')
          } else {
            setSync({ connected: false, loading: false, error: error.message })
          }
        }
      } finally {
        inFlight = false
      }
    }

    void refresh()
    const interval = setInterval(refresh, REFRESH_INTERVAL_MS)
    return () => { disposed = true; clearInterval(interval) }
  }, [token, profile, refreshKey])

  const handleLogin = async (email, password, remember = true) => {
    setLoginBusy(true)
    setLoginError('')
    try {
      const freshToken = await login(email, password, { remember })
      const user = await getProfileDetail(freshToken)
      writeStorage(AUTH_STORAGE_KEYS.remember, remember ? '1' : '0')
      if (remember) {
        writeStorage(AUTH_STORAGE_KEYS.token, freshToken)
        writeStorage(AUTH_STORAGE_KEYS.profile, JSON.stringify(user))
        writeStorage(AUTH_STORAGE_KEYS.email, email)
      } else {
        clearSavedSession()
        removeStorage(AUTH_STORAGE_KEYS.email)
      }
      setProfile(user)
      setPage('Dashboard')
      setMenuOpen(false)
      setSearch('')
      setFilter('Semua')
      setData(emptyData)
      setSync({ connected: false, loading: true, error: '' })
      setToken(freshToken)
    } catch (error) {
      setLoginError(error.status === 401 ? 'Email atau kata sandi belum sesuai. Silakan coba lagi.' : error.message)
    } finally {
      setLoginBusy(false)
    }
  }

  const handleAuthExpired = (customMessage = '') => {
    clearSavedSession()
    setToken(null)
    setProfile(null)
    setData(emptyData)
    setLoginError(customMessage || 'Sesi berakhir atau tidak memiliki izin. Silakan masuk kembali.')
  }

  const roleNav = navigationForRole(profile?.role)
  const navigate = (nextPage) => { setPage(nextPage); setMenuOpen(false) }

  if (passengerCode) {
    return (
      <PassengerTrackPage
        code={passengerCode}
        onBack={() => {
          setPassengerCode('')
          window.history.replaceState({}, '', window.location.pathname)
        }}
      />
    )
  }

  if (!token) {
    return (
      <LoginPage
        onLogin={handleLogin}
        busy={loginBusy}
        error={loginError}
        onTrackTrip={(rawCode) => {
          const clean = extractTripCode(rawCode)
          if (!clean) return
          setPassengerCode(clean)
          window.history.replaceState({}, '', `?trip=${encodeURIComponent(clean)}`)
        }}
      />
    )
  }

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">Langsung ke konten</a>
      <header className="topbar">
        <Brand />
        <div className="topbar-right">
          <button type="button" className="icon-button" aria-label="Bantuan" onClick={() => navigate('Pengaturan')}><CircleHelp size={20} /></button>
          <span className="header-divider" />
          <div className="user-chip">
            <span className="avatar">{(profile?.full_name ?? profile?.email ?? 'P').slice(0, 1).toUpperCase()}</span>
            <span>
              <strong>
                {profile?.role === 'admin'
                  ? `Admin Pusat • ${profile?.agency_branch || 'Rajabasa'}`
                  : `Operator Agen • ${profile?.agency_branch || 'Lampung'}`}
              </strong>
              <small title={profile?.email}>{profile?.email}</small>
            </span>
          </div>
          <button className="logout-button" type="button" aria-label="Keluar dari akun" onClick={() => { clearSavedSession(); setToken(null); setProfile(null); setData(emptyData); setLoginError(''); setMenuOpen(false) }}><LogOut size={16} /> Keluar</button>
          <button id="navigation-toggle" type="button" className="mobile-menu-button" aria-label={menuOpen ? 'Tutup navigasi' : 'Buka navigasi'} aria-expanded={menuOpen} aria-controls="main-navigation" onClick={() => setMenuOpen((value) => !value)}>
            {menuOpen ? <X size={23} /> : <Menu size={23} />}
          </button>
        </div>
      </header>

      <div className="workspace">
        {menuOpen && <button type="button" className="sidebar-backdrop" aria-label="Tutup navigasi" onClick={() => setMenuOpen(false)} />}
        <aside id="main-navigation" className={`sidebar ${menuOpen ? 'sidebar--open' : ''}`}>
          <div className="sidebar-intro">
            <span>{profile?.role === 'admin' ? 'KANTOR PUSAT RAJABASA' : `AGEN ${String(profile?.agency_branch || 'LAMPUNG').toUpperCase()}`}</span>
            <strong>{profile?.role === 'admin' ? 'Kontrol Admin' : 'Ruang Operasional'}</strong>
          </div>
          <div className="sidebar-label">MENU UTAMA</div>
          <nav aria-label="Navigasi utama">
            {roleNav.map(({ name, icon: Icon }) => (
              <button
                key={name}
                type="button"
                onClick={() => navigate(name)}
                className={`nav-item ${page === name ? 'nav-item--active' : ''}`}
                aria-current={page === name ? 'page' : undefined}
              >
                <Icon size={19} />
                <span>{name}</span>
                {page === name && <span className="nav-active-dot" aria-hidden="true" />}
              </button>
            ))}
          </nav>
          <div className="sidebar-corridor"><span><Route size={15} />KORIDOR LAMPUNG</span><strong>Tanjung Karang</strong><i /><strong>Hajimena</strong><i /><strong>Kotabumi</strong></div>
          <div className="sidebar-bottom">
            <div className="sidebar-status"><span className={`live-dot ${sync.connected ? '' : 'live-dot--offline'}`} /><div><strong>{sync.loading ? 'Menghubungkan...' : sync.connected ? 'Sistem terhubung' : 'Koneksi terputus'}</strong><small>Pembaruan otomatis · 5 detik</small></div></div>
          </div>
        </aside>

        <main className="main-area" id="main-content" tabIndex={-1}>
          <AnimatePresence mode="wait">
            <motion.div
              key={page}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.2, ease: 'easeOut' }}
            >
              {['Pemantauan', 'Dashboard'].includes(page) ? (
                <Dashboard
                  data={data}
                  sync={sync}
                  token={token}
                  onRefresh={() => setRefreshKey((key) => key + 1)}
                  onNavigate={navigate}
                  onUnauthorized={handleAuthExpired}
                  search={search}
                  setSearch={setSearch}
                  filter={filter}
                  setFilter={setFilter}
                />
              ) : page === 'Perjalanan' ? (
                <TripManagementPage
                  token={token}
                  vehicles={data.vehicles}
                  userProfile={profile}
                  onTripUpdated={() => setRefreshKey((key) => key + 1)}
                  onUnauthorized={handleAuthExpired}
                />
              ) : page === 'Kelola Operator' && profile?.role === 'admin' ? (
                <AdminOperatorsPage
                  token={token}
                  currentUserId={profile?.id}
                  onUnauthorized={handleAuthExpired}
                />
              ) : <SecondaryPage page={page} data={data} sync={sync} />}
            </motion.div>
          </AnimatePresence>
          <footer className="site-footer">
            <span>© {new Date().getFullYear()} NEXUS · Track With The Journey!</span>
            <span><ShieldCheck size={12} />IoT-Based Vehicle Tracking System</span>
          </footer>
        </main>
      </div>
      <BottomTabBar activePage={page} onNavigate={navigate} items={roleNav} />
    </div>
  )
}

export default App
