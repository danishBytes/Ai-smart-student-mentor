"""Export today's synthetic evaluation conversations, read-only, dev database only."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.evaluate_mentor_live import SessionLocal  # applies local dev DB guard before app import
from app.models.mentor import Conversation, Message
from app.models.user import User

with SessionLocal() as db:
    assert db.bind.url.database == 'trialshopy_dev_db'
    db.connection().exec_driver_sql('SET TRANSACTION READ ONLY')
    rows = db.query(Message, Conversation.title, User.email).join(
        Conversation, Message.conversation_id == Conversation.id).join(
        User, Conversation.user_id == User.id).filter(
        User.email.in_(['mentor-eval-a@example.invalid', 'mentor-eval-b@example.invalid',
                        'acad-consent@example.invalid', 'acad-noconsent@example.invalid',
                        'acad-norecords@example.invalid']),
        Message.created_at >= datetime(2026, 11, 25, tzinfo=timezone.utc),
    ).order_by(Message.created_at).all()
    evidence = [{'conversation_id': str(m.conversation_id), 'title': title, 'synthetic_user': email,
                 'role': m.role, 'content': m.content, 'citations': m.citations,
                 'student_context': m.student_context, 'created_at': m.created_at.isoformat()}
                for m, title, email in rows]
Path(sys.argv[1]).write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
print(f'Exported {len(evidence)} messages from trialshopy_dev_db (read-only transaction).')
