"""Purpose-bound, append-only consent. The latest record per purpose wins; withdrawal is a new row."""
from datetime import datetime, timezone

from app.core import audit
from app.models.campus import ConsentRecord

NOTICE_VERSION = '2026-11-v1'
PURPOSES = {
    'academic_records': 'Use my institution academic records (subjects, marks, attendance) for analysis, '
                        'my roadmap and my AI Mentor answers.',
    'kiosk_session': 'Start a campus kiosk session. No camera or microphone recording is stored.',
    'share_with_mentor': 'Allow authorized faculty mentors to view progress reports I attach to a support request.',
}


def latest(db, user_id, purpose):
    return db.query(ConsentRecord).filter_by(user_id=user_id, purpose=purpose).order_by(
        ConsentRecord.created_at.desc(), ConsentRecord.id.desc()).first()


def granted(db, user_id, purpose):
    row = latest(db, user_id, purpose)
    return bool(row and row.granted)


def status(db, user_id):
    out = []
    for purpose, text in PURPOSES.items():
        row = latest(db, user_id, purpose)
        out.append(dict(purpose=purpose, description=text, granted=bool(row and row.granted),
                        notice_version=row.notice_version if row else NOTICE_VERSION,
                        current_notice_version=NOTICE_VERSION,
                        recorded_at=row.created_at if row else None, channel=row.channel if row else None))
    return out


def set_consent(db, user, purpose, value, channel):
    # Explicit wall-clock time: SQL now() is fixed per transaction and could tie two decisions.
    db.add(ConsentRecord(user_id=user.id, purpose=purpose, granted=value, notice_version=NOTICE_VERSION,
                         channel=channel, created_at=datetime.now(timezone.utc)))
    audit.record(db, user, 'consent.granted' if value else 'consent.withdrawn', subject_user_id=user.id,
                 resource_type='consent', resource_id=purpose, channel=channel, notice_version=NOTICE_VERSION)
    db.flush()
