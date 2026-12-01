# ADR 0004: One deployment serves one institution

- Status: Accepted
- Date: 2026-11-21

## Decision
Institution configuration is a single row (`institution_settings`, id = 1): name, contacts, kiosk idle timeout, aggregate minimum group size (≥ 5). Institution-level isolation is achieved by separate deployments and databases rather than a tenant column on every table.

## Consequences
Simple and safe for a pilot. Serving several institutions from one deployment would require a tenant key on users, departments, academic data and every query: not implemented.
