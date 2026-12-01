# ADR 0001: Academic analytics are deterministic and never computed by the LLM

- Status: Accepted (implemented in `backend/app/services/academic_service.py`, rule set `academic-analytics-v1`)
- Date: 2026-11-21

## Context
Students and faculty act on subject percentages, attention flags and trends. A language model can miscalculate, invent numbers or change its output between runs.

## Decision
All academic numbers (subject percentage, overall average, trend, attendance, flags) are computed in Python from stored rows with published rules (`RULES`, returned with every summary). The Mentor receives only those computed facts (`mentor_facts`) after consent is checked and is instructed to quote them. Missing data is reported as missing and is never scored as zero. Subject percentages are marks-weighted; the overall figure is an unweighted mean of subject percentages, labelled as such and not as a CGPA.

## Consequences
- Results are reproducible and testable (boundary tests for every threshold in `tests/test_academic_hardening.py`).
- The live evaluation checks that every percentage in a Mentor answer exists in the analytics.
- Thresholds (50 %, 75 %, 10 points, ±5 points, 75 % attendance, 2 assessments, 30-day staleness, 3-year maximum record age) are assumptions that need faculty validation.
