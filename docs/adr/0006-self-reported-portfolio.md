# ADR 0006: Portfolio data is self-reported and kept apart from measured proficiency

- Status: Accepted (`api/v1/portfolio.py`)
- Date: 2026-11-21

## Decision
Skills, projects, links, interests and additional target roles live in separate JSON columns written only through `PUT /users/me/portfolio`, so the onboarding form's full-replace `PUT /users/me/profile` cannot erase them. The career comparison shows declared skills and the student's own level estimate, but only assessment evidence can mark a requirement as met. No fit percentage is produced.

## Consequences
No fabricated proficiency. Comparison is only as rich as the career catalog and the student's assessments.
