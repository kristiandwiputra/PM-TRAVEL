-- Run with psql -X -q -f export_gps_readonly.sql; COPY writes only to stdout.
-- WIB 14 Dec 2026 16:58-18:38 = UTC 14 Dec 2026 09:58-11:38.
COPY (
 SELECT id, message_id, device_id, boot_id, sequence_id, trip_id,
        observed_at, received_at, latitude, longitude, speed_kmh, gps_valid,
        satellites, hdop, ST_AsText(location) AS location_wkt, payload_hash
 FROM public.gps_positions
 WHERE device_id='PMT-001'
   AND observed_at >= timestamptz '2026-12-14 09:58:00+00'
   AND observed_at < timestamptz '2026-12-14 11:38:00+00'
 ORDER BY observed_at, id
) TO STDOUT WITH CSV HEADER;
