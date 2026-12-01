# ADR 0003: Faculty access is scoped by department; administrators are deployment-wide

- Status: Accepted (`services/scope_service.py`, `api/v1/organization.py`)
- Date: 2026-11-21

## Decision
Administrators assign faculty to departments (`faculty_departments`) and students to a department (`student_profiles.department_id`, intended to come from institutional records). A faculty member sees referrals whose department snapshot is in their scope, referrals without a snapshot whose student is currently in their scope, and referrals assigned to them; aggregates cover only their departments' students. A faculty member with no department sees nothing but assignments. Only administrators reassign requests, and only to active faculty of the request's department.

## Consequences
Faculty no longer see the whole queue by default (a deliberate behaviour change). Department assignment is a manual administrator step until an SIS integration exists.
