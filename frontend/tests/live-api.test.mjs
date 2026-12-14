import assert from 'node:assert/strict'
import { after, test } from 'node:test'
import {
  ApiError, arriveHajimena, cancelTrip, completeTrip, createOperator, createTrip,
  extractTripCode, getPublicTrip, getTrip, getTripEta, getTripPositions, issuePublicCode,
  listOperators, listTrips, loadDashboard, setOperatorStatus, startTrip,
} from '../src/api.js'

const originalFetch = globalThis.fetch
after(() => { globalThis.fetch = originalFetch })
const json = (value, status = 200) => new Response(JSON.stringify(value), {
  status, headers: { 'content-type': 'application/json' },
})

function mockDashboard({ vehicles = [{ vehicle_id: 'real-device-vehicle', plate_number: 'ACTUAL', display_name: 'Perangkat lapangan' }], locationStatus = 'fresh', locationFailure, vehiclesFailure, targetFailure } = {}) {
  globalThis.fetch = async (url) => {
    const path = new URL(url, 'http://localhost').pathname
    if (path === '/api/vehicles/') return vehiclesFailure ? json({ detail: 'Server bermasalah' }, vehiclesFailure) : json(vehicles)
    if (path === '/api/trips/') return json([])
    if (path === '/api/route-targets/') return targetFailure ? json({ detail: 'Target tidak tersedia' }, targetFailure) : json([])
    if (path.endsWith('/location/latest')) return locationFailure ? json({ detail: 'Lokasi tidak tersedia' }, locationFailure) : json({
      latitude: -5.34, longitude: 105.24, speed_kmh: 25,
      observed_at: '2026-11-26T00:00:00Z', received_at: '2026-11-26T00:00:01Z',
      last_seen_at: '2026-11-26T00:00:02Z', data_age_seconds: 90000,
      location_status: locationStatus, gps_status: 'valid',
    })
    throw new Error('Unexpected endpoint')
  }
}

test('dashboard rejects unavailable required API instead of inventing vehicles', async () => {
  mockDashboard({ vehiclesFailure: 503 })
  await assert.rejects(() => loadDashboard('token'), (error) => error instanceof ApiError && error.status === 503)
})

test('failed reads and trip actions never simulate successful operations', async () => {
  globalThis.fetch = async () => json({ detail: 'Server bermasalah' }, 503)
  for (const action of [
    () => listTrips('token'), () => getTrip('token', 'PMT-001'),
    () => getTripPositions('token', 'PMT-001'), () => createTrip('token', 'PMT-001'),
    () => startTrip('token', 'PMT-001'), () => arriveHajimena('token', 'PMT-001'),
    () => completeTrip('token', 'PMT-001'), () => cancelTrip('token', 'PMT-001'),
  ]) await assert.rejects(action, (error) => error instanceof ApiError && error.status === 503)
})

test('business conflicts propagate instead of returning a fabricated public code', async () => {
  globalThis.fetch = async () => json({ detail: 'Kendaraan sudah memiliki trip aktif' }, 409)
  await assert.rejects(() => startTrip('token', 'existing-trip'), (error) => error.status === 409)
})

test('location endpoint authentication failures are not swallowed', async () => {
  for (const status of [401, 403]) {
    mockDashboard({ locationFailure: status })
    await assert.rejects(() => loadDashboard('token'), (error) => error.status === status)
  }
})

test('partial location failure is visible and never creates coordinates', async () => {
  mockDashboard({ locationFailure: 503 })
  const data = await loadDashboard('token')
  assert.equal(data.vehicles[0].position, null)
  assert.match(data.warning, /posisi|lokasi/i)
})

test('old GPS data remains old and the dashboard explains its freshness', async () => {
  mockDashboard({ locationStatus: 'no_update' })
  const data = await loadDashboard('token')
  assert.equal(data.vehicles[0].locationStatus, 'no_update')
  assert.equal(data.vehicles[0].ageSeconds, 90000)
  assert.equal(data.vehicles[0].name, 'Perangkat lapangan')
  assert.equal(data.vehicles[0].lastSeenAt, '2026-11-26T00:00:02Z')
  assert.match(data.warning, /GPS terkini/)
})

test('an empty fleet stays empty and target failures are reported', async () => {
  mockDashboard({ vehicles: [], targetFailure: 503 })
  const data = await loadDashboard('token')
  assert.deepEqual(data.vehicles, [])
  assert.deepEqual(data.trips, [])
  assert.match(data.warning, /target/i)
})

test('createTrip sends eta_route_direction for two-way routes and omits it for legacy Kotabumi', async () => {
  const bodies = []
  globalThis.fetch = async (url, init) => {
    bodies.push(JSON.parse(init.body))
    return json({ trip_id: 'TRIP-1', status: 'planned', vehicle_id: 'veh-1' }, 201)
  }
  await createTrip('jwt-op', 'veh-1', { etaRouteDirection: 'H_to_TK' })
  await createTrip('jwt-op', 'veh-1', { etaRouteDirection: 'TK_to_H' })
  await createTrip('jwt-op', 'veh-1', { etaRouteDirection: null })
  assert.deepEqual(bodies, [
    { vehicle_id: 'veh-1', eta_route_direction: 'H_to_TK' },
    { vehicle_id: 'veh-1', eta_route_direction: 'TK_to_H' },
    { vehicle_id: 'veh-1' },
  ])
})

test('getTripEta supports all 9 eta_status values with JWT Bearer auth', async () => {
  const statuses = [
    'available', 'delayed', 'offline', 'invalid_gps',
    'no_active_trip', 'unsupported_route', 'unavailable', 'arrived', 'error',
  ]
  for (const status of statuses) {
    let capturedAuth = null
    globalThis.fetch = async (url, init) => {
      capturedAuth = init.headers.Authorization
      assert.match(String(url), /\/api\/trips\/TRIP-2WAY\/eta$/)
      return json({
        device_id: 'PMT-001',
        trip_id: 'TRIP-2WAY',
        origin: 'Hajimena',
        destination: 'Tanjung Karang',
        route_direction: status === 'unsupported_route' ? null : 'H_to_TK',
        predicted_remaining_seconds: ['available', 'delayed'].includes(status) ? 480 : null,
        predicted_remaining_minutes: ['available', 'delayed'].includes(status) ? 8 : null,
        estimated_arrival_time: ['available', 'delayed'].includes(status) ? '2026-12-15T10:25:00Z' : null,
        model_name: ['available', 'delayed'].includes(status) ? 'random_forest' : null,
        model_version: ['available', 'delayed'].includes(status) ? 'v1' : null,
        gps_observed_at: '2026-12-15T10:16:55Z',
        gps_received_at: '2026-12-15T10:16:56Z',
        gps_age_seconds: status === 'offline' ? 95 : 5,
        prediction_generated_at: '2026-12-15T10:17:00Z',
        eta_status: status,
        message: `Status ${status}`,
      })
    }
    const res = await getTripEta('jwt-secret', 'TRIP-2WAY')
    assert.equal(capturedAuth, 'Bearer jwt-secret')
    assert.equal(res.eta_status, status)
  }
})

test('getTripEta handles null payloads, auth errors, HTTP errors, and caller abort signals cleanly', async () => {
  globalThis.fetch = async () => new Response('', { status: 200 })
  await assert.rejects(() => getTripEta('jwt', 'TRIP-NULL'), (err) => err instanceof ApiError && err.status === 502)

  for (const code of [401, 403, 404, 500]) {
    globalThis.fetch = async () => json({ detail: `Error ${code}` }, code)
    await assert.rejects(() => getTripEta('jwt', 'TRIP-ERR'), (err) => err instanceof ApiError && err.status === code)
  }

  const controller = new AbortController()
  controller.abort()
  await assert.rejects(() => getTripEta('jwt', 'TRIP-ABORT', { signal: controller.signal }), (err) => err.name === 'AbortError')
})

test('getPublicTrip never sends Authorization token header', async () => {
  let headersSeen = null
  globalThis.fetch = async (_url, init) => {
    headersSeen = init.headers
    return json({ status: 'active', targets: [] })
  }
  await getPublicTrip('PUBLIC-CODE-123')
  assert.equal(headersSeen.Authorization, undefined)
})

test('extractTripCode & getPublicTrip unwrap pasted or nested tracking URLs cleanly', async () => {
  assert.equal(extractTripCode('kCZWbdEQ6TwW7AWhx-T4dR59m7xMjPid'), 'kCZWbdEQ6TwW7AWhx-T4dR59m7xMjPid')
  assert.equal(
    extractTripCode('https://nexus-tracker.duckdns.org/?trip=kCZWbdEQ6TwW7AWhx-T4dR59m7xMjPid'),
    'kCZWbdEQ6TwW7AWhx-T4dR59m7xMjPid',
  )
  assert.equal(
    extractTripCode('https://nexus-tracker.duckdns.org/?trip=https%3A%2F%2Fnexus-tracker.duckdns.org%2F%3Ftrip%3DkCZWbdEQ6TwW7AWhx-T4dR59m7xMjPid'),
    'kCZWbdEQ6TwW7AWhx-T4dR59m7xMjPid',
  )
  let requestedUrl = ''
  globalThis.fetch = async (url) => {
    requestedUrl = String(url)
    return json({ status: 'active', targets: [] })
  }
  await getPublicTrip('https://nexus-tracker.duckdns.org/?trip=kCZWbdEQ6TwW7AWhx-T4dR59m7xMjPid')
  assert.match(requestedUrl, /\/api\/public\/trips\/kCZWbdEQ6TwW7AWhx-T4dR59m7xMjPid$/)
})

test('issuePublicCode and Admin operator APIs call expected endpoints with JWT', async () => {
  const calls = []
  globalThis.fetch = async (url, init) => {
    calls.push({ url: String(url), method: init.method || 'GET', body: init.body ? JSON.parse(init.body) : null, auth: init.headers.Authorization })
    if (String(url).endsWith('/public-code')) {
      return json({ trip_id: 'T1', status: 'planned', public_code: '482915', public_path: '/api/public/trips/482915', warning: 'ok' })
    }
    if (String(url).endsWith('/status')) {
      return json({ id: 'op-1', is_active: false })
    }
    return json([])
  }

  const codeRes = await issuePublicCode('op-jwt', 'T1')
  assert.equal(codeRes.public_code, '482915')
  await listOperators('admin-jwt')
  await createOperator('admin-jwt', {
    fullName: 'Loket Hajimena',
    email: 'hajimena@nexus-track.id',
    password: 'SecretPassword123',
    agencyBranch: 'Hajimena',
  })
  await setOperatorStatus('admin-jwt', 'op-1', { isActive: false, reason: 'Anomali loket' })

  assert.equal(calls.length, 4)
  assert.equal(calls[0].method, 'POST')
  assert.match(calls[0].url, /\/api\/trips\/T1\/public-code$/)
  assert.equal(calls[2].body.agency_branch, 'Hajimena')
  assert.equal(calls[3].method, 'PATCH')
  assert.equal(calls[3].body.is_active, false)
  assert.equal(calls[3].body.reason, 'Anomali loket')
})
