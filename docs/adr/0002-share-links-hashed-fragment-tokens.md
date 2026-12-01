# ADR 0002: QR share links use hashed, fragment-borne, allowlisted tokens

- Status: Accepted (`services/share_service.py`, `app/shared/roadmap/SharedRoadmap.tsx`)
- Date: 2026-11-21

## Decision
- 256-bit random token; only SHA-256 stored; shown once.
- Token placed in the URL fragment (`/shared/roadmap#t=...`), sent to the API in a POST body, removed from the address bar/history after reading; `Referrer-Policy: no-referrer` on `/shared/*`.
- Expiry 5 minutes – 7 days, revocation, maximum 10 active links per student enforced under a row lock (`SELECT ... FOR UPDATE` on the student) so concurrent requests cannot exceed it.
- The public view is an **allowlist** (`shared_view`): plan title/status/dates, milestone titles, skill names, resources and reported progress. It excludes ids, email, marks, measured skill levels, gaps, private feedback, learning goal, weekly hours and minutes spent. The shared PDF applies the same redaction.
- Identical 404 for unknown, expired and revoked tokens; per-IP rate limit; every access audited.

## Consequences
Reloading the shared page after the fragment is removed needs the original link (re-scan). A database leak does not reveal working links.
