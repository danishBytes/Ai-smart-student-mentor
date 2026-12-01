# ADR 0005: In-process rate limiting, with a shared store required for multi-worker production

- Status: Accepted for MVP (`core/rate_limit.py`)
- Date: 2026-11-21

## Decision
A thread-safe sliding-window limiter in process memory protects login (failures per email+IP and per IP), public share-link resolution, kiosk heartbeats and data export. Keys are hashed. Mentor quotas remain database-backed (they already serialize per student).

## Consequences
No new infrastructure. With several workers each process counts separately; production must add a reverse-proxy limit or move the limiter to Redis (see DEPLOYMENT_GUIDE.md).
