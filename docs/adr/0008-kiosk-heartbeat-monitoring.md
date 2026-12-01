# ADR 0008: Kiosk health through device-token heartbeats

- Status: Accepted (`api/v1/organization.py`, `frontend/src/lib/kiosk-device.ts`)
- Date: 2026-11-21

## Decision
Administrators register kiosks and receive a device token once (stored as SHA-256). The kiosk page stores it (from `/kiosk#device=...`) and posts an operational heartbeat every 60 s. The schema forbids unknown fields, so student data cannot be reported. Status is derived as online (< 3 min), degraded (errors reported), stale (< 15 min), offline, never seen or deactivated. `/health/ready` reports database reachability, schema currency and Mentor configuration.

## Consequences
Detects software-level outages and missing speech support. Hardware faults (touch, microphone array, speakers, proximity sensor) are not observable until hardware is integrated and tested.
