"""Academic data connector and deterministic, explainable subject analytics.

Connector: `AcademicAdapter` is the boundary for institutional systems (SIS/LMS/ERP).
Only two adapters exist today:
  * `SyntheticDemoAdapter` - clearly labelled synthetic records for development/demos.
  * `import_records`       - validated, all-or-nothing administrative import (CSV/JSON rows).
No real university integration exists; `institution_api` is reserved for when one is approved.

Analytics: every number below is computed here from stored rows, never by the LLM.
Missing data is reported as missing, never treated as zero.
"""
import hashlib
import random
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Protocol

from sqlalchemy import func, text

from app.models.campus import ASSESSMENT_TYPES, AcademicEnrolment, AcademicMark, AcademicSubject, AttendanceRecord
from app.models.user import User

RULE_VERSION = 'academic-analytics-v1'
LOW_PERCENT = Decimal(50)
STRENGTH_PERCENT = Decimal(75)
BELOW_PERSONAL_AVERAGE = Decimal(10)
STABLE_BAND = Decimal(5)
LOW_ATTENDANCE = Decimal(75)
STALE_AFTER_DAYS = 30
MAX_RECORD_AGE_DAYS = 3 * 365
MAX_SCORE_VALUE = Decimal(100000)  # Numeric(7, 2) column limit
MAX_SESSIONS = 10000
RULES = {
    'version': RULE_VERSION,
    'subject_percent': 'Marks-weighted: total marks obtained / total maximum marks x 100 across the recorded assessments '
                       'of the subject, so an assessment out of 50 counts 2.5 times as much as one out of 20.',
    'overall_percent': 'Unweighted mean of the subject percentages: every subject with marks counts equally, regardless '
                       'of how many assessments or marks it has. Subjects without marks are excluded, not scored as zero. '
                       'It is not an institutional CGPA or grade.',
    'trend': 'Latest assessment percentage minus the mean percentage of the earlier assessments in the same subject. '
             'Needs at least 2 assessments; a change smaller than 5 points is "stable".',
    'needs_attention': 'Subject percentage below 50, or at least 10 points below the mean of your other subjects. '
                       'Needs at least 2 assessments in the subject.',
    'strength': 'Subject percentage of 75 or more with at least 2 assessments.',
    'attendance': 'Sessions attended / sessions held x 100, only when attendance records exist. Below 75 is flagged as '
                  'context only: it never changes a subject score or status.',
    'missing_data': 'Subjects you are enrolled in (when the institution provides enrolments) or that have attendance but '
                    'no marks are listed as "no marks recorded", never scored as zero.',
}
OVERALL_METHOD = 'unweighted_mean_of_subject_percentages'
PERFORMANCE_FLAGS = ('below_50_percent', 'below_personal_average')
CONTEXT_FLAGS = ('low_attendance',)
SOURCE_LABELS = {
    'synthetic_demo': 'Synthetic demonstration data (not real institutional records)',
    'manual_import': 'Imported by an administrator from an approved export',
    'institution_api': 'Institution system integration',
}


def pct(score, maximum):
    return (Decimal(score) / Decimal(maximum) * 100) if maximum else None


def out(value):
    return None if value is None else float(round(value, 1))


# --------------------------------------------------------------------------- adapters

class AcademicAdapter(Protocol):
    source: str

    def fetch(self, student: User, today: date) -> dict:
        """Return {'subjects': [...], 'marks': [...], 'attendance': [...]} rows in import format."""


DEMO_SUBJECTS = [
    ('CS401', 'Data Structures and Algorithms'), ('CS402', 'Database Management Systems'),
    ('CS403', 'Operating Systems'), ('CS404', 'Computer Networks'), ('MA401', 'Discrete Mathematics'),
]
DEMO_PROGRAMME = 'B.Tech Computer Science (synthetic demo)'
DEMO_TERM = 'SEM4-SYNTHETIC'


@dataclass
class SyntheticDemoAdapter:
    """Deterministic per-student synthetic records. Never presented as real data."""
    source: str = 'synthetic_demo'
    reference: str = 'trialshopy-synthetic-v1'

    def fetch(self, student, today):
        rng = random.Random(int(hashlib.sha256(str(student.id).encode()).hexdigest()[:12], 16))
        subjects = [dict(code=c, name=n, programme=DEMO_PROGRAMME, semester=4) for c, n in DEMO_SUBJECTS]
        marks, attendance = [], []
        weak = rng.randrange(len(DEMO_SUBJECTS))
        plan = [('Quiz 1', 'quiz', 20, 84), ('Quiz 2', 'quiz', 20, 56), ('Internal assessment 1', 'internal', 50, 35),
                ('Quiz 3', 'quiz', 20, 14)]
        for index, (code, _) in enumerate(DEMO_SUBJECTS):
            base = rng.uniform(0.38, 0.55) if index == weak else rng.uniform(0.58, 0.9)
            drift = -0.06 if index == weak else rng.uniform(-0.04, 0.05)
            for step, (name, kind, maximum, days_ago) in enumerate(plan):
                ratio = min(max(base + drift * step + rng.uniform(-0.05, 0.05), 0.1), 1.0)
                marks.append(dict(student_email=student.email, subject_code=code, assessment_name=name,
                                  assessment_type=kind, score=str(round(Decimal(maximum) * Decimal(str(ratio)), 1)),
                                  max_score=str(maximum), assessed_on=(today - timedelta(days=days_ago)).isoformat()))
            held = 36
            attended = held - rng.randrange(2, 14 if index == weak else 8)
            attendance.append(dict(student_email=student.email, subject_code=code,
                                   period_start=(today - timedelta(days=90)).isoformat(),
                                   period_end=(today - timedelta(days=1)).isoformat(),
                                   sessions_held=held, sessions_attended=attended))
        enrolments = [dict(student_email=student.email, subject_code=code, term=DEMO_TERM) for code, _ in DEMO_SUBJECTS]
        return dict(subjects=subjects, marks=marks, attendance=attendance, enrolments=enrolments)


# --------------------------------------------------------------------------- validated import

class SyntheticLoadRefused(Exception):
    """Synthetic records would be mixed with real institutional records."""


def _date(value):
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _decimal(value):
    if isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return number if number.is_finite() else None


def _int(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _missing(row, fields):
    return [f'missing_field:{f}' for f in fields if row.get(f) in (None, '')]


def _text(value):
    return str(value).strip() if value not in (None, '') else None


def _email(row):
    return str(row.get('student_email') or '').strip().lower()


def _code(row, field='subject_code'):
    return str(row.get(field) or '').strip().upper()


def _age_issue(value, today):
    """Shared date rule for marks, attendance periods and enrolments."""
    if value > today:
        return 'future_date'
    if (today - value).days > MAX_RECORD_AGE_DAYS:
        return 'outdated_record'
    return None


def serialize_imports(db):
    """Transaction-scoped lock so two imports cannot interleave their conflict checks."""
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext('trialshopy.academic_import'))"))


def import_records(db, payload, *, source, reference=None, dry_run=True, today=None):
    """Validate all rows, then apply them only if nothing was rejected (all-or-nothing).

    Returns a report: accepted/unchanged counts, rejected rows with issue codes and warnings.
    Duplicate keys within the batch, conflicting existing records, invalid scores, unknown
    students/subjects, future dates and records older than MAX_RECORD_AGE_DAYS are rejected
    for marks, attendance periods and enrolments alike. The caller commits or rolls back.
    """
    today = today or date.today()
    kinds = ('subjects', 'marks', 'attendance', 'enrolments')
    report = dict(dry_run=dry_run, source=source, accepted={k: 0 for k in kinds},
                  unchanged={k: 0 for k in kinds}, rejected=[], warnings=[])
    if not dry_run:
        serialize_imports(db)
    subjects = {s.code: s for s in db.query(AcademicSubject)}
    pending_subjects, pending_marks, pending_attendance, pending_enrolments = {}, [], [], []

    def reject(kind, index, row, issues):
        report['rejected'].append(dict(kind=kind, index=index, issues=issues,
                                       key={k: row.get(k) for k in ('student_email', 'subject_code', 'code',
                                                                    'assessment_name', 'period_start', 'term')
                                            if row.get(k) is not None}))

    for i, row in enumerate(payload.get('subjects') or []):
        issues = _missing(row, ('code', 'name'))
        code = _code(row, 'code')
        semester = row.get('semester')
        programme = _text(row.get('programme'))
        if semester is not None and (_int(semester) is None or not 1 <= semester <= 16):
            issues.append('invalid_semester')
        if code and not re.fullmatch(r'[A-Z0-9][A-Z0-9-]{1,19}', code):
            issues.append('invalid_code')
        if code in pending_subjects:
            issues.append('duplicate_in_batch')
        existing = subjects.get(code)
        if existing and existing.name != str(row.get('name') or '').strip():
            issues.append('conflicts_with_existing_subject_name')
        # A supplied programme/semester must match the stored subject; omitted values are not a conflict.
        if existing and ((programme is not None and programme != existing.programme) or
                         (semester is not None and _int(semester) is not None and semester != existing.semester)):
            issues.append('conflicts_with_existing_subject_details')
        if issues:
            reject('subject', i, row, issues)
        elif existing:
            report['unchanged']['subjects'] += 1
        else:
            pending_subjects[code] = dict(code=code, name=str(row['name']).strip(), programme=programme,
                                          semester=semester)
    known_codes = set(subjects) | set(pending_subjects)
    emails = {_email(r) for kind in ('marks', 'attendance', 'enrolments') for r in payload.get(kind) or []} - {''}
    students = {u.email.lower(): u for u in db.query(User).filter(func.lower(User.email).in_(emails))} if emails else {}
    # Non-student accounts never receive academic records.
    students = {e: u for e, u in students.items() if u.role is not None and u.role.name == 'student'}
    user_ids = [u.id for u in students.values()]
    subject_ids = [s.id for s in subjects.values()]
    existing_marks, existing_attendance, existing_enrolments = {}, {}, {}
    if user_ids and subject_ids:
        for row in db.query(AcademicMark).filter(AcademicMark.user_id.in_(user_ids), AcademicMark.subject_id.in_(subject_ids)):
            existing_marks[(row.user_id, row.subject_id, row.assessment_name, row.assessed_on)] = row
        for row in db.query(AttendanceRecord).filter(AttendanceRecord.user_id.in_(user_ids),
                                                     AttendanceRecord.subject_id.in_(subject_ids)):
            existing_attendance[(row.user_id, row.subject_id, row.period_start)] = row
        for row in db.query(AcademicEnrolment).filter(AcademicEnrolment.user_id.in_(user_ids),
                                                      AcademicEnrolment.subject_id.in_(subject_ids)):
            existing_enrolments[(row.user_id, row.subject_id, row.term)] = row

    def lookup(row, issues):
        student = students.get(_email(row))
        code = _code(row)
        if row.get('student_email') and student is None:
            issues.append('unknown_student')
        if code and code not in known_codes:
            issues.append('unknown_subject')
        return student, code

    seen = set()
    for i, row in enumerate(payload.get('marks') or []):
        issues = _missing(row, ('student_email', 'subject_code', 'assessment_name', 'assessment_type', 'score',
                                'max_score', 'assessed_on'))
        student, code = lookup(row, issues)
        score, maximum, assessed = _decimal(row.get('score')), _decimal(row.get('max_score')), _date(row.get('assessed_on'))
        if row.get('assessment_type') and row['assessment_type'] not in ASSESSMENT_TYPES:
            issues.append('invalid_assessment_type')
        if row.get('score') not in (None, '') and score is None or row.get('max_score') not in (None, '') and maximum is None:
            issues.append('invalid_number')
        elif score is not None and maximum is not None and (maximum <= 0 or score < 0 or score > maximum):
            issues.append('invalid_score_range')
        elif (score is not None and abs(score) >= MAX_SCORE_VALUE) or (maximum is not None and abs(maximum) >= MAX_SCORE_VALUE):
            issues.append('invalid_score_range')
        if row.get('assessed_on') and assessed is None:
            issues.append('invalid_date')
        elif assessed and _age_issue(assessed, today):
            issues.append(_age_issue(assessed, today))
        name = str(row.get('assessment_name') or '').strip()
        key = (_email(row), code, name, assessed)
        if key in seen:
            issues.append('duplicate_in_batch')
        seen.add(key)
        if issues:
            reject('mark', i, row, issues)
            continue
        current = existing_marks.get((student.id, subjects[code].id, name, assessed)) if code in subjects else None
        if current is not None:
            if (current.score, current.max_score, current.assessment_type) == (score, maximum, row['assessment_type']):
                report['unchanged']['marks'] += 1
            else:
                reject('mark', i, row, ['conflicts_with_existing_record'])
            continue
        pending_marks.append(dict(user_id=student.id, code=code, assessment_name=name,
                                  assessment_type=row['assessment_type'], score=score, max_score=maximum,
                                  assessed_on=assessed))

    seen = set()
    for i, row in enumerate(payload.get('attendance') or []):
        issues = _missing(row, ('student_email', 'subject_code', 'period_start', 'period_end', 'sessions_held',
                                'sessions_attended'))
        student, code = lookup(row, issues)
        start, end = _date(row.get('period_start')), _date(row.get('period_end'))
        held, attended = _int(row.get('sessions_held')), _int(row.get('sessions_attended'))
        if (row.get('period_start') and start is None) or (row.get('period_end') and end is None):
            issues.append('invalid_date')
        elif start and end:
            if end < start:
                issues.append('invalid_period')
            # Same age rules as marks: a period may not end in the future or be older than the limit.
            for problem in {_age_issue(end, today), _age_issue(start, today) if start > today else None} - {None}:
                issues.append(problem)
        if (row.get('sessions_held') not in (None, '') and held is None) or \
                (row.get('sessions_attended') not in (None, '') and attended is None):
            issues.append('invalid_number')
        elif held is not None and attended is not None and (
                held <= 0 or attended < 0 or attended > held or held > MAX_SESSIONS):
            issues.append('invalid_attendance_counts')
        key = (_email(row), code, start)
        if key in seen:
            issues.append('duplicate_in_batch')
        seen.add(key)
        if issues:
            reject('attendance', i, row, issues)
            continue
        current = existing_attendance.get((student.id, subjects[code].id, start)) if code in subjects else None
        if current is not None:
            if (current.period_end, current.sessions_held, current.sessions_attended) == (end, held, attended):
                report['unchanged']['attendance'] += 1
            else:
                reject('attendance', i, row, ['conflicts_with_existing_record'])
            continue
        pending_attendance.append(dict(user_id=student.id, code=code, period_start=start, period_end=end,
                                       sessions_held=held, sessions_attended=attended))

    seen = set()
    for i, row in enumerate(payload.get('enrolments') or []):
        issues = _missing(row, ('student_email', 'subject_code', 'term'))
        student, code = lookup(row, issues)
        term = str(row.get('term') or '').strip()
        if term and not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 ._/-]{0,39}', term):
            issues.append('invalid_term')
        key = (_email(row), code, term)
        if key in seen:
            issues.append('duplicate_in_batch')
        seen.add(key)
        if issues:
            reject('enrolment', i, row, issues)
            continue
        if code in subjects and (student.id, subjects[code].id, term) in existing_enrolments:
            report['unchanged']['enrolments'] += 1
            continue
        pending_enrolments.append(dict(user_id=student.id, code=code, term=term))

    report['accepted'] = dict(subjects=len(pending_subjects), marks=len(pending_marks),
                              attendance=len(pending_attendance), enrolments=len(pending_enrolments))
    if not any(report['accepted'].values()) and not report['rejected']:
        report['warnings'].append('No new records were supplied.')
    if dry_run or report['rejected'] or not any(report['accepted'].values()):
        if report['rejected'] and not dry_run:
            report['warnings'].append('Nothing was saved: fix the rejected rows and import again (all-or-nothing).')
        report['applied'] = False
        return report
    now = datetime.now(timezone.utc)
    for values in pending_subjects.values():
        subject = AcademicSubject(**values)
        db.add(subject)
        subjects[subject.code] = subject
    db.flush()
    provenance = dict(source=source, source_reference=reference, synced_at=now)
    for values in pending_marks:
        code = values.pop('code')
        db.add(AcademicMark(**values, subject_id=subjects[code].id, **provenance))
    for values in pending_attendance:
        code = values.pop('code')
        db.add(AttendanceRecord(**values, subject_id=subjects[code].id, **provenance))
    for values in pending_enrolments:
        code = values.pop('code')
        db.add(AcademicEnrolment(**values, subject_id=subjects[code].id, **provenance))
    db.flush()
    report['applied'] = True
    return report


def student_record_sources(db, user_id):
    sources = set()
    for model in (AcademicMark, AttendanceRecord, AcademicEnrolment):
        sources |= {s for (s,) in db.query(model.source).filter(model.user_id == user_id).distinct()}
    return sources


def load_synthetic(db, student, today=None):
    """Idempotent: a second call returns `already_loaded` and changes nothing.

    Refuses (SyntheticLoadRefused) when the student already has non-synthetic records, so demo data is
    never mixed with institutional records. The student row is locked to serialize concurrent calls.
    """
    db.query(User).filter_by(id=student.id).with_for_update().one()
    sources = student_record_sources(db, student.id)
    if sources - {'synthetic_demo'}:
        raise SyntheticLoadRefused('This student already has institutional records; synthetic data is not mixed in.')
    adapter = SyntheticDemoAdapter()
    if 'synthetic_demo' in sources:
        kinds = ('subjects', 'marks', 'attendance', 'enrolments')
        return dict(dry_run=False, source=adapter.source, applied=False, status='already_loaded',
                    accepted={k: 0 for k in kinds},
                    unchanged=dict(subjects=0,
                                   marks=db.query(AcademicMark).filter_by(user_id=student.id).count(),
                                   attendance=db.query(AttendanceRecord).filter_by(user_id=student.id).count(),
                                   enrolments=db.query(AcademicEnrolment).filter_by(user_id=student.id).count()),
                    rejected=[], warnings=['Synthetic demo records are already loaded for this student; nothing changed.'])
    today = today or date.today()
    report = import_records(db, adapter.fetch(student, today), source=adapter.source, reference=adapter.reference,
                            dry_run=False, today=today)
    report['status'] = 'loaded' if report['applied'] else 'rejected'
    return report


# --------------------------------------------------------------------------- analytics

def _marks(db, user_id, before=None, since=None):
    query = db.query(AcademicMark).filter_by(user_id=user_id)
    if before is not None:
        query = query.filter(AcademicMark.assessed_on < before)
    if since is not None:
        query = query.filter(AcademicMark.assessed_on >= since)
    return query.order_by(AcademicMark.assessed_on, AcademicMark.assessment_name, AcademicMark.id).all()


def summary(db, user_id, now=None):
    now = now or datetime.now(timezone.utc)
    marks = _marks(db, user_id)
    attendance = db.query(AttendanceRecord).filter_by(user_id=user_id).all()
    enrolments = db.query(AcademicEnrolment).filter_by(user_id=user_id).all()
    if not marks and not attendance and not enrolments:
        return dict(status='no_records', rules=RULES, subjects=[], strengths=[], needs_attention=[],
                    overall_percent=None, overall_method=OVERALL_METHOD, provenance=[], data_notes=[
                        'No academic records are available for your account yet. Nothing is assumed or scored as zero.'])
    by_subject = {}

    def bucket(row):
        return by_subject.setdefault(row.subject_id, dict(subject=row.subject, marks=[], attendance=[], terms=set()))
    for mark in marks:
        bucket(mark)['marks'].append(mark)
    for row in attendance:
        bucket(row)['attendance'].append(row)
    for row in enrolments:
        bucket(row)['terms'].add(row.term)

    percents = {sid: pct(sum(m.score for m in v['marks']), sum(m.max_score for m in v['marks']))
                for sid, v in by_subject.items() if v['marks']}
    subjects = []
    for sid, value in sorted(by_subject.items(), key=lambda item: item[1]['subject'].code):
        subject, rows = value['subject'], value['marks']
        percent = percents.get(sid)
        others = [p for other, p in percents.items() if other != sid]
        others_mean = sum(others) / len(others) if others else None
        series = [pct(m.score, m.max_score) for m in rows]
        trend, change = 'insufficient_evidence', None
        if len(series) >= 2:
            change = series[-1] - sum(series[:-1]) / len(series[:-1])
            trend = 'stable' if abs(change) < STABLE_BAND else 'improving' if change > 0 else 'declining'
        held = sum(a.sessions_held for a in value['attendance'])
        attendance_percent = pct(sum(a.sessions_attended for a in value['attendance']), held) if held else None
        evidence, flags = [], []
        if not rows:
            status = 'no_assessment_records'
            evidence.append('Enrolled, but no assessment marks are recorded yet; it is not scored.' if value['terms']
                            else 'No assessment marks are recorded for this subject; it is not scored.')
        elif len(rows) < 2:
            status = 'insufficient_evidence'
            evidence.append(f'Only 1 assessment is recorded ({out(percent)}%); at least 2 are needed before flagging.')
        else:
            evidence.append(f'{len(rows)} assessments: {out(sum(m.score for m in rows))} of '
                            f'{out(sum(m.max_score for m in rows))} marks ({out(percent)}%).')
            if percent < LOW_PERCENT:
                flags.append('below_50_percent')
                evidence.append(f'Subject percentage {out(percent)}% is below the 50% attention threshold.')
            if others_mean is not None and others_mean - percent >= BELOW_PERSONAL_AVERAGE:
                flags.append('below_personal_average')
                evidence.append(f'{out(others_mean - percent)} points below the mean of your other subjects '
                                f'({out(others_mean)}%).')
            if trend == 'declining':
                evidence.append(f'Latest assessment is {out(-change)} points below your earlier mean in this subject.')
            status = 'needs_attention' if flags else 'strength' if percent >= STRENGTH_PERCENT else 'on_track'
        attendance_status = 'no_records' if attendance_percent is None else             'low' if attendance_percent < LOW_ATTENDANCE else 'ok'
        if attendance_status == 'low':
            flags.append('low_attendance')
            evidence.append(f'Attendance {out(attendance_percent)}% is below 75% (context only; it does not change the score).')
        subjects.append(dict(
            subject_id=subject.id, code=subject.code, name=subject.name, programme=subject.programme,
            semester=subject.semester, status=status, flags=flags,
            performance_flags=[f for f in flags if f in PERFORMANCE_FLAGS],
            context_flags=[f for f in flags if f in CONTEXT_FLAGS],
            attendance_status=attendance_status, enrolled_terms=sorted(value['terms']), percent=out(percent),
            assessment_count=len(rows), trend=trend, trend_change_points=out(change),
            attendance_percent=out(attendance_percent), attendance_sessions=held or None,
            assessments=[dict(name=m.assessment_name, type=m.assessment_type, score=out(m.score),
                              max_score=out(m.max_score), percent=out(pct(m.score, m.max_score)),
                              assessed_on=m.assessed_on, source=m.source) for m in rows],
            evidence=evidence))
    sources = {}
    for row in [*marks, *attendance, *enrolments]:
        entry = sources.setdefault(row.source, dict(source=row.source, label=SOURCE_LABELS[row.source],
                                                    records=0, last_synced_at=row.synced_at, references=set()))
        entry['records'] += 1
        entry['last_synced_at'] = max(entry['last_synced_at'], row.synced_at)
        if row.source_reference:
            entry['references'].add(row.source_reference)
    provenance = [dict(entry, references=sorted(entry['references'])) for entry in sources.values()]
    notes = []
    if 'synthetic_demo' in sources:
        notes.append('Some or all of these records are SYNTHETIC demonstration data, not real institutional marks.')
    latest = max(entry['last_synced_at'] for entry in provenance)
    if (now - latest).days > STALE_AFTER_DAYS:
        notes.append(f'Records were last synchronized {(now - latest).days} days ago and may be out of date.')
    if not attendance:
        notes.append('No attendance records are available; attendance is not analysed.')
    unscored = [s['name'] for s in subjects if s['status'] == 'no_assessment_records']
    if unscored:
        notes.append(f"No marks are recorded yet for: {', '.join(unscored)}. These subjects are shown as missing and "
                     'are not included in the average.')
    overall = sum(percents.values()) / len(percents) if percents else None
    return dict(status='ready', rules=RULES, subjects=subjects, overall_percent=out(overall),
                overall_method=OVERALL_METHOD, overall_subject_count=len(percents),
                strengths=[s['name'] for s in subjects if s['status'] == 'strength'],
                needs_attention=[s['name'] for s in subjects if s['status'] == 'needs_attention'],
                provenance=provenance, data_notes=notes)


def compare(db, user_id, baseline_on):
    """Before/after per subject, comparing only assessment types present on both sides."""
    before, after = _marks(db, user_id, before=baseline_on), _marks(db, user_id, since=baseline_on)
    subjects = {m.subject_id: m.subject for m in [*before, *after]}
    rows = []
    for sid, subject in sorted(subjects.items(), key=lambda item: item[1].code):
        b = [m for m in before if m.subject_id == sid]
        a = [m for m in after if m.subject_id == sid]
        common = sorted({m.assessment_type for m in b} & {m.assessment_type for m in a})
        entry = dict(code=subject.code, name=subject.name, baseline_assessments=len(b), review_assessments=len(a),
                     compared_types=common, baseline_percent=None, review_percent=None, change_points=None)
        if not b:
            entry['status'] = 'no_baseline_evidence'
        elif not a:
            entry['status'] = 'no_review_evidence'
        elif not common:
            entry['status'] = 'not_comparable'
        else:
            bb = [m for m in b if m.assessment_type in common]
            aa = [m for m in a if m.assessment_type in common]
            bp = pct(sum(m.score for m in bb), sum(m.max_score for m in bb))
            ap = pct(sum(m.score for m in aa), sum(m.max_score for m in aa))
            entry.update(status='comparable', baseline_percent=out(bp), review_percent=out(ap), change_points=out(ap - bp))
        rows.append(entry)
    return dict(baseline_on=baseline_on, subjects=rows, note=(
        'Only assessment types present both before and after the baseline date are compared. A before/after '
        'difference is descriptive; it does not show that the roadmap caused the change.'))


def mentor_facts(db, user_id):
    """Compact verified facts for the Mentor prompt (only called after consent is checked)."""
    data = summary(db, user_id)
    if data['status'] != 'ready':
        return None
    return {
        'Data source': '; '.join(p['label'] for p in data['provenance']),
        'Subjects': [f"{s['name']} ({s['code']}): "
                     + (f"{s['percent']}% (marks-weighted)" if s['percent'] is not None else 'no marks recorded (not zero)')
                     + f" over {s['assessment_count']} assessments, status {s['status'].replace('_', ' ')}, "
                     f"trend {s['trend'].replace('_', ' ')}"
                     + (f", attendance {s['attendance_percent']}%" if s['attendance_percent'] is not None else '')
                     for s in data['subjects']],
    }


SMALL_CELL = 3


def aggregate(db, min_group=5, user_ids=None):
    """Per-subject cohort view with small-group suppression (no individual data).

    `user_ids` restricts the cohort (department-scoped faculty). Means are rounded to whole numbers and
    the below-50 count is withheld when it, or its complement, is smaller than SMALL_CELL, so a viewer
    cannot single out an individual ("all but one student is below 50%").
    """
    min_group = max(int(min_group), 5)
    result = []
    query = db.query(AcademicMark)
    if user_ids is not None:
        query = query.filter(AcademicMark.user_id.in_(list(user_ids))) if user_ids else query.filter(False)
    by_subject = {}
    for m in query:
        totals = by_subject.setdefault(m.subject_id, {}).setdefault(m.user_id, [Decimal(0), Decimal(0), 0])
        totals[0] += m.score
        totals[1] += m.max_score
        totals[2] += 1
    for subject in db.query(AcademicSubject).order_by(AcademicSubject.code):
        students = by_subject.get(subject.id, {})
        entry = dict(code=subject.code, name=subject.name, programme=subject.programme, students=len(students))
        if len(students) < min_group:
            entry.update(students=None if students else 0, suppressed=True, mean_percent=None, below_50_count=None)
        else:
            values = [pct(t[0], t[1]) for t in students.values()]
            below = sum(1 for t, v in zip(students.values(), values) if t[2] >= 2 and v < LOW_PERCENT)
            small = below < SMALL_CELL or len(students) - below < SMALL_CELL
            entry.update(suppressed=False, mean_percent=float(round(sum(values) / len(values))),
                         below_50_count=None if small and below else below,
                         below_50_suppressed=bool(small and below))
        result.append(entry)
    return dict(min_group_size=min_group, small_cell_size=SMALL_CELL, subjects=result,
                note=f'Groups with fewer than {min_group} students are suppressed, means are rounded to whole numbers and '
                     f'counts that would single out fewer than {SMALL_CELL} students are withheld.')
