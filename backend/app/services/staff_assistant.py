"""Staff AI Assistant: analytics, cohort insights, document verification help, knowledge-base answers and
portal guidance for faculty, administrators and super administrators.

Design rules (see docs/adr/0010-staff-assistant.md):
- Routing is deterministic (keyword intents in English, Hindi and Hinglish). Every tool re-checks the caller's
  role, admin permission grants and faculty department scope; out-of-scope data looks like no data.
- Student privacy: tools return aggregates with small-group suppression. The only per-student rows are the
  verification queue, shown to reviewers who already see it on the Verification page. Nothing that identifies a
  student (names, emails, enrolment numbers, file contents) is ever sent to the language model; the model only
  sees catalog/knowledge-base text for knowledge questions.
- Sensitive actions (verify/reject a document or institution request, activate/deactivate a learner) are never
  executed from a chat message. `prepare_action` returns a summary and a signed token valid for five minutes;
  `confirm_action` re-checks permission and scope, executes once (single-use nonce) and writes an audit event.
- Audit events record the tool used, never the question text.
"""
import hashlib
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt
from fastapi import HTTPException
from sqlalchemy import func

from app.core import audit
from app.core.permissions import has_permission
from app.core.security import JWT_ALGORITHM, JWT_SECRET_KEY
from app.models.campus import MentorReferral
from app.models.intelligence import Assessment, AssessmentAttempt
from app.models.learner import AcademicDocument
from app.models.learning_progress import LearningRoadmap
from app.models.mentor import KnowledgeDocument, MentorRequest
from app.models.refresh_session import RefreshSession
from app.models.role import Role
from app.models.student_profile import StudentProfile
from app.models.user import User
from app.services import academic_service, learner_service, scope_service

ACTION_TTL = timedelta(minutes=5)
TOKEN_TYPE = 'staff_assistant_action'
MAX_QUEUE_ROWS = 10

# --------------------------------------------------------------------------- language

_DEVANAGARI = re.compile(r'[ऀ-ॿ]')
_HINGLISH = re.compile(r'\b(kya|hai|hain|kitne|kitna|kitni|mein|aur|kaise|kaun|batao|dikhao|kamzor|chahiye|wale|'
                       r'karo|karna|abhi|kahan|kyun|liye)\b', re.IGNORECASE)


def language_of(text, requested=None):
    if requested in ('en', 'hi', 'hinglish'):
        return requested
    if _DEVANAGARI.search(text or ''):
        return 'hi'
    return 'hinglish' if len(_HINGLISH.findall(text or '')) >= 2 else 'en'


T = {
    'analytics': {'en': 'Here is the current overview for {scope}.',
                  'hi': '{scope} का मौजूदा सारांश यह है।',
                  'hinglish': '{scope} ka current overview yeh hai.'},
    'performance': {'en': 'Cohort performance for {scope}. Small groups are suppressed to protect students.',
                    'hi': '{scope} के समूह का प्रदर्शन। छात्रों की सुरक्षा के लिए छोटे समूह छिपाए गए हैं।',
                    'hinglish': '{scope} ka cohort performance. Students ki privacy ke liye chhote groups chhupaye gaye hain.'},
    'documents': {'en': '{count} item(s) are waiting for review in {scope}. Automated checks are hints only; '
                        'a person makes every decision.',
                  'hi': '{scope} में {count} आइटम समीक्षा का इंतज़ार कर रहे हैं। स्वचालित जाँच केवल संकेत हैं; '
                        'हर निर्णय एक व्यक्ति लेता है।',
                  'hinglish': '{scope} mein {count} item review ka wait kar rahe hain. Automated checks sirf hints hain; '
                              'har decision ek insaan leta hai.'},
    'knowledge': {'en': 'From the approved knowledge base:',
                  'hi': 'स्वीकृत ज्ञान-आधार से:',
                  'hinglish': 'Approved knowledge base se:'},
    'no_knowledge': {'en': 'I could not find this in the approved knowledge base. Add or sync a Mentor document if '
                           'students need this answer.',
                     'hi': 'यह जानकारी स्वीकृत ज्ञान-आधार में नहीं मिली। ज़रूरत हो तो Mentor दस्तावेज़ जोड़ें या सिंक करें।',
                     'hinglish': 'Yeh approved knowledge base mein nahi mila. Zaroorat ho to Mentor document add ya sync karein.'},
    'help': {'en': 'Here is how to do that in the staff portal:',
             'hi': 'स्टाफ पोर्टल में यह ऐसे करें:',
             'hinglish': 'Staff portal mein yeh aise karein:'},
    'individual': {'en': 'I do not show individual student records in chat. Open "Assigned learners" (progress is '
                         'visible only when the learner has consented to share it) or "Accounts" for an operational '
                         'overview. Every such access is audited.',
                   'hi': 'मैं चैट में किसी एक छात्र का रिकॉर्ड नहीं दिखाता। "Assigned learners" खोलें (प्रगति तभी दिखती है '
                         'जब छात्र ने साझा करने की सहमति दी हो) या "Accounts" देखें। हर ऐसी पहुँच ऑडिट होती है।',
                   'hinglish': 'Main chat mein individual student ka record nahi dikhata. "Assigned learners" kholiye '
                               '(progress tabhi dikhti hai jab student ne consent diya ho) ya "Accounts" dekhiye. Har '
                               'access audit hota hai.'},
    'denied': {'en': 'Your role does not include {what}. Ask a super administrator if you need this access.',
               'hi': 'आपकी भूमिका में {what} शामिल नहीं है। ज़रूरत हो तो सुपर एडमिन से अनुमति माँगें।',
               'hinglish': 'Aapke role mein {what} shamil nahi hai. Zaroorat ho to super admin se access maangiye.'},
    'fallback': {'en': 'I can help with: platform analytics, cohort performance, the verification queue, '
                       'knowledge-base questions and how-to guidance for the staff portal.',
                 'hi': 'मैं इनमें मदद कर सकता हूँ: प्लेटफ़ॉर्म आँकड़े, समूह प्रदर्शन, सत्यापन कतार, ज्ञान-आधार के प्रश्न और '
                       'स्टाफ पोर्टल के निर्देश।',
                 'hinglish': 'Main in cheezon mein help kar sakta hoon: platform analytics, cohort performance, '
                             'verification queue, knowledge-base sawal aur staff portal ka how-to.'},
}


def say(key, language, **values):
    return T[key][language].format(**values)


# --------------------------------------------------------------------------- intents

INTENTS = (
    ('individual', r'\b(marks of|record of|details of|profile of|conversation|chat history|email of|phone)\b'),
    ('help', r'\b(how (do|can|to)|where (do|can|is)|kaise|steps?|guide|kahan)\b'),
    ('documents', r'\b(documents?|verif\w*|certificates?|marksheets?|transcripts?|id cards?|enrol\w* letters?|'
                  r'institution requests?|pending reviews?|review queue)\b|दस्तावेज़|सत्यापन'),
    ('performance', r'\b(perform\w*|struggl\w*|weak\w*|marks|scores?|grades?|skill gaps?|kamzor|results?|'
                    r'below 50|average)\b|प्रदर्शन|अंक|कमज़ोर'),
    ('analytics', r'\b(how many|kitne|kitna|kitni|overview|stats?|statistics|analytics|count|summary|dashboard|'
                  r'active|usage|signups?|registrations?)\b|कितने|आँकड़े|सारांश'),
    ('knowledge', r'\b(what is|what are|explain|career|careers|resources?|skills?|course|roadmap|catalog|'
                  r'knowledge|kya hai|batao)\b|क्या है'),
)


def classify(question):
    text = (question or '').lower()
    for name, pattern in INTENTS:
        if re.search(pattern, text, re.IGNORECASE):
            return name
    return 'fallback'


# --------------------------------------------------------------------------- scope helpers

def role_of(user):
    return user.role.name if user.role is not None else None


def scope_label(user, language):
    if scope_service.is_admin(user):
        return {'en': 'the whole platform', 'hi': 'पूरे प्लेटफ़ॉर्म', 'hinglish': 'poore platform'}[language]
    return {'en': 'your departments', 'hi': 'आपके विभागों', 'hinglish': 'aapke departments'}[language]


def min_group(db):
    return max(int(scope_service.settings(db).aggregate_min_group_size or 5), 5)


def suppress(value, group):
    """Counts below the small-group threshold are withheld (None) for department-scoped viewers."""
    return None if 0 < value < group else value


def student_query(db, user):
    query = db.query(User).join(Role).filter(Role.name == 'student')
    ids = scope_service.student_ids(db, user)
    if ids is not None:
        query = query.filter(User.id.in_(list(ids))) if ids else query.filter(False)
    return query, ids


# --------------------------------------------------------------------------- tools

def tool_analytics(db, user, language):
    admin = scope_service.is_admin(user)
    students, ids = student_query(db, user)
    group = min_group(db)
    since = datetime.now(timezone.utc) - timedelta(days=7)

    def scoped(query, column):
        if ids is None:
            return query
        return query.filter(column.in_(list(ids))) if ids else query.filter(False)

    total = students.count()
    metrics = {
        'students': total,
        'active_students': students.filter(User.is_active.is_(True)).count(),
        'verified_emails': students.filter(User.is_verified.is_(True)).count(),
        'onboarding_completed': scoped(db.query(StudentProfile).filter(StudentProfile.onboarding_status == 'completed'),
                                       StudentProfile.user_id).count(),
        'active_roadmaps': scoped(db.query(LearningRoadmap).filter(LearningRoadmap.is_active.is_(True)),
                                  LearningRoadmap.user_id).count(),
        'assessments_completed': scoped(db.query(AssessmentAttempt).filter(AssessmentAttempt.status == 'completed'),
                                        AssessmentAttempt.user_id).count(),
        'mentor_questions_last_7_days': scoped(db.query(MentorRequest).filter(MentorRequest.created_at >= since),
                                               MentorRequest.user_id).count(),
        'open_support_requests': scope_service.referral_query(db, user).filter(MentorReferral.status != 'closed').count(),
    }
    if admin:
        metrics['new_students_last_7_days'] = students.filter(User.created_at >= since).count()
        metrics['knowledge_documents_active'] = db.query(KnowledgeDocument).filter_by(is_active=True).count()
    else:
        # Faculty see their departments only; small counts could single out a student.
        metrics = {k: (v if k == 'open_support_requests' else suppress(v, group)) for k, v in metrics.items()}
    return dict(answer=say('analytics', language, scope=scope_label(user, language)), data={'metrics': metrics},
                note=None if admin else f'Counts between 1 and {group - 1} are hidden to protect students.')


def tool_performance(db, user, language):
    group = min_group(db)
    _, ids = student_query(db, user)
    academic = academic_service.aggregate(db, group, user_ids=ids)
    query = (db.query(Assessment.category, AssessmentAttempt.user_id, func.sum(AssessmentAttempt.score),
                      func.sum(AssessmentAttempt.max_score))
             .join(Assessment, Assessment.id == AssessmentAttempt.assessment_id)
             .filter(AssessmentAttempt.status == 'completed', AssessmentAttempt.max_score > 0))
    if ids is not None:
        query = query.filter(AssessmentAttempt.user_id.in_(list(ids))) if ids else query.filter(False)
    per_skill = {}
    for name, _user_id, score, maximum in query.group_by(Assessment.category, AssessmentAttempt.user_id):
        per_skill.setdefault(name, []).append(100 * float(score) / float(maximum))
    skills = []
    for name in sorted(per_skill):
        values = per_skill[name]
        if len(values) < group:
            skills.append(dict(area=name, students=None, mean_percent=None, suppressed=True))
        else:
            skills.append(dict(area=name, students=len(values), mean_percent=round(sum(values) / len(values)),
                               suppressed=False))
    weakest = sorted((s for s in skills if not s['suppressed']), key=lambda s: s['mean_percent'])[:3]
    return dict(answer=say('performance', language, scope=scope_label(user, language)),
                data={'assessment_areas': skills, 'weakest_areas': weakest,
                      'academic_subjects': academic['subjects']},
                note=academic['note'])


def document_checks(db, row, profile):
    """Deterministic hints for a reviewer. Never reads or sends the file's content anywhere."""
    checks = []
    expected = {'application/pdf', 'image/png', 'image/jpeg'}
    checks.append(dict(check='Allowed file type', ok=row.content_type in expected, detail=row.content_type))
    checks.append(dict(check='File size under 5 MB', ok=row.size_bytes <= 5 * 1024 * 1024,
                       detail=f'{round(row.size_bytes / 1024)} KB'))
    duplicate = db.query(AcademicDocument).filter(AcademicDocument.sha256 == row.sha256,
                                                  AcademicDocument.id != row.id).count()
    checks.append(dict(check='Not a duplicate upload', ok=duplicate == 0,
                       detail='identical file already submitted' if duplicate else 'unique'))
    checks.append(dict(check='Institution and enrolment number on profile',
                       ok=bool(profile and profile.institution and profile.enrollment_number),
                       detail='complete' if profile and profile.institution and profile.enrollment_number else 'missing'))
    already = db.query(AcademicDocument).filter_by(user_id=row.user_id, document_type=row.document_type,
                                                   status='verified').count()
    checks.append(dict(check='No verified document of this type yet', ok=already == 0,
                       detail='already verified once' if already else 'first of its type'))
    return checks


def tool_documents(db, user, language):
    if not (role_of(user) == 'faculty' or has_permission(user, 'academic.verify')):
        return dict(answer=say('denied', language, what='academic verification'), data={})
    query = (db.query(AcademicDocument, User, StudentProfile).join(User, User.id == AcademicDocument.user_id)
             .outerjoin(StudentProfile, StudentProfile.user_id == User.id).filter(AcademicDocument.status == 'pending'))
    scope = learner_service.visible_student_filter(db, user, AcademicDocument.user_id)
    if scope is not None:
        query = query.filter(scope)
    pending = query.count()
    rows = query.order_by(AcademicDocument.created_at).limit(MAX_QUEUE_ROWS).all()
    now = datetime.now(timezone.utc)
    items = [dict(id=str(doc.id), kind='document', title=doc.title, document_type=doc.document_type,
                  student_name=student.full_name, submitted_at=doc.created_at.isoformat(),
                  waiting_days=(now - doc.created_at).days, checks=document_checks(db, doc, profile),
                  actions=['document.verify', 'document.reject'])
             for doc, student, profile in rows]
    requests = db.query(StudentProfile, User).join(User, User.id == StudentProfile.user_id).filter(
        StudentProfile.institution_status == 'pending')
    scope = learner_service.visible_student_filter(db, user, StudentProfile.user_id)
    if scope is not None:
        requests = requests.filter(scope)
    institution_pending = requests.count()
    for profile, student in requests.order_by(StudentProfile.updated_at).limit(MAX_QUEUE_ROWS):
        documents = db.query(AcademicDocument).filter_by(user_id=student.id, status='verified').count()
        items.append(dict(id=str(student.id), kind='institution', title=profile.institution or 'Institution request',
                          student_name=student.full_name, enrollment_number=profile.enrollment_number,
                          checks=[dict(check='At least one verified document', ok=documents > 0,
                                       detail=f'{documents} verified')],
                          actions=['institution.verify', 'institution.reject']))
    count = pending + institution_pending
    return dict(answer=say('documents', language, count=count, scope=scope_label(user, language)),
                data={'pending_documents': pending, 'pending_institution_requests': institution_pending,
                      'items': items})


# Portal guidance: (keywords, steps, permission or None, faculty_allowed)
HANDBOOK = (
    (('verify', 'document', 'reject', 'certificate'), 'Verification → open a pending item → view the file → Verify, '
     'or Reject with a reason the learner will see. You can also verify from this assistant; it asks you to confirm.',
     'academic.verify', True),
    (('deactivate', 'activate', 'block', 'account'), 'Accounts → search the learner → Deactivate/Activate. The change '
     'signs them out everywhere.', 'learners.manage', False),
    (('faculty', 'department', 'assign'), 'Institution → Departments and faculty → choose the faculty member → tick '
     'their departments → Save.', 'institution.manage', False),
    (('staff', 'create', 'password reset', 'provision'), 'Staff accounts → Create account (temporary password, must '
     'be changed at first sign-in), or Reset password.', 'faculty.provision', False),
    (('mentor document', 'knowledge', 'sync', 'index'), 'Mentor documents → create or edit a document, or use "Sync '
     'catalog to Mentor" to index careers and resources.', 'content.manage', False),
    (('import', 'marks', 'academic record'), 'Academic data → Import: upload validated records, preview with a dry '
     'run, then import.', 'academic.import', False),
    (('audit', 'log', 'who accessed'), 'Audit log → filter by action prefix (for example "student.").', 'audit.view',
     False),
    (('support', 'referral', 'request', 'queue'), 'Support queue → open a request → set In review → add notes → '
     'Close. Wellbeing requests show a crisis notice.', 'support.manage', True),
    (('kiosk',), 'Kiosks → Register device → copy the one-time token to the kiosk; rotate it if lost.',
     'institution.manage', False),
    (('password', 'my account'), 'My account → Change password.', None, True),
)


def tool_help(db, user, language, question):
    text = (question or '').lower()
    faculty = role_of(user) == 'faculty'
    steps, blocked = [], []
    for keywords, guide, permission, faculty_ok in HANDBOOK:
        if not any(k in text for k in keywords):
            continue
        allowed = (faculty_ok if faculty else permission is None or has_permission(user, permission))
        (steps if allowed else blocked).append(guide)
    if not steps and not blocked:
        steps = [guide for _, guide, permission, faculty_ok in HANDBOOK
                 if (faculty_ok if faculty else permission is None or has_permission(user, permission))][:4]
    answer = say('help', language) if steps else say('denied', language, what='this task')
    return dict(answer=answer, data={'steps': steps, 'needs_other_role': len(blocked)})


SYSTEM_PROMPT = ('You help college staff answer questions using ONLY the numbered sources. Cite every fact with its '
                 'label in square brackets, e.g. [S1]. If the sources do not contain the answer, say so in one '
                 'sentence. Do not invent numbers, links or policies. Keep it under 150 words. Reply in {language}.')
LANGUAGE_NAMES = {'en': 'English', 'hi': 'Hindi written in Devanagari script',
                  'hinglish': 'Hinglish (Hindi in Latin letters mixed with English)'}


def tool_knowledge(db, user, language, question, provider_factory):
    from app.services.mentor_provider import Settings
    from app.services.mentor_service import retrieve
    try:
        provider = provider_factory()
        settings = Settings.environment()
        sources = retrieve(db, question, provider, settings)
    except HTTPException:
        provider, sources = None, []
    except Exception:  # an embedding outage must not break the assistant
        provider, sources = None, []
    if provider is None:
        # No model configured: keyword match over active document titles, still citable.
        words = [w for w in re.findall(r'[a-z0-9]{4,}', question.lower())][:6]
        rows = []
        if words:
            query = db.query(KnowledgeDocument).filter(KnowledgeDocument.is_active.is_(True))
            from sqlalchemy import or_
            rows = query.filter(or_(*[KnowledgeDocument.title.ilike(f'%{w}%') for w in words])).limit(3).all()
        sources = [dict(label=f'S{i}', title=d.title, origin=d.origin, text=d.content[:600], document_id=str(d.id))
                   for i, d in enumerate(rows, 1)]
    if not sources:
        return dict(answer=say('no_knowledge', language), data={}, citations=[])
    citations = [dict(label=s['label'], title=s['title'], origin=s['origin'], document_id=s.get('document_id'))
                 for s in sources]
    body = None
    if provider is not None:
        context = '\n\n'.join(f"[{s['label']}] {s['title']}\n{s['text'][:1500]}" for s in sources)
        messages = [{'role': 'system', 'content': SYSTEM_PROMPT.format(language=LANGUAGE_NAMES[language])},
                    {'role': 'user', 'content': f'Sources:\n{context}\n\nQuestion: {question}'}]
        try:
            completion = provider.complete(messages)
            text = (completion.text or '').strip()
            labels = {s['label'] for s in sources}
            cited = set(re.findall(r'\[(S\d+)\]', text))
            # Keep the model's answer only when it cites real sources and nothing else.
            if text and cited and cited <= labels:
                body = text
                citations = [c for c in citations if c['label'] in cited]
        except Exception:
            body = None
    if body is None:
        body = '\n'.join(f"[{s['label']}] {s['title']}: {s['text'][:300].strip()}…" for s in sources)
    return dict(answer=f"{say('knowledge', language)}\n{body}", data={}, citations=citations)


def capabilities(user):
    faculty = role_of(user) == 'faculty'
    tools = ['analytics', 'performance', 'knowledge', 'help']
    if faculty or has_permission(user, 'academic.verify'):
        tools.insert(2, 'documents')
    actions = []
    if faculty or has_permission(user, 'academic.verify'):
        actions += ['document.verify', 'document.reject', 'institution.verify', 'institution.reject']
    if not faculty and has_permission(user, 'learners.manage'):
        actions += ['account.activate', 'account.deactivate']
    return dict(role=role_of(user), tools=tools, actions=actions,
                privacy='Individual records and Mentor conversations are never shown here or sent to the AI model.')


def ask(db, user, question, language=None, provider_factory=None):
    from app.services.mentor_provider import get_provider
    language = language_of(question, language)
    intent = classify(question)
    if intent == 'individual':
        result = dict(answer=say('individual', language), data={})
    elif intent == 'analytics':
        result = tool_analytics(db, user, language)
    elif intent == 'performance':
        result = tool_performance(db, user, language)
    elif intent == 'documents':
        result = tool_documents(db, user, language)
    elif intent == 'help':
        result = tool_help(db, user, language, question)
    elif intent == 'knowledge':
        result = tool_knowledge(db, user, language, question, provider_factory or get_provider)
    else:
        result = dict(answer=say('fallback', language), data={})
    result.setdefault('citations', [])
    result.setdefault('note', None)
    audit.record(db, user, 'assistant.query', resource_type='staff_assistant', tool=intent, language=language)
    return dict(tool=intent, language=language, **result)


# --------------------------------------------------------------------------- confirmed actions

ACTIONS = {
    'document.verify': ('verify the document "{title}" from {student}', 'academic.verify', True),
    'document.reject': ('reject the document "{title}" from {student}', 'academic.verify', True),
    'institution.verify': ('verify the institution association for {student}', 'academic.verify', True),
    'institution.reject': ('reject the institution association for {student}', 'academic.verify', True),
    'account.activate': ('activate the learner account of {student}', 'learners.manage', False),
    'account.deactivate': ('deactivate the learner account of {student} (signs them out everywhere)',
                           'learners.manage', False),
}

_used_lock = threading.Lock()
_used: dict[str, float] = {}


def _authorised(user, kind):
    _, permission, faculty_ok = ACTIONS[kind]
    if role_of(user) == 'faculty':
        return faculty_ok
    return role_of(user) in ('admin', 'super_admin') and has_permission(user, permission)


def _target(db, user, kind, target_id, lock=False):
    """Return (row, student) for an in-scope pending target; out-of-scope targets look missing."""
    if kind.startswith('document.'):
        query = db.query(AcademicDocument).filter_by(id=target_id)
        row = (query.with_for_update() if lock else query).first()
        if row is None or not learner_service.staff_can_see_student(db, user, row.user_id):
            raise HTTPException(404, 'Item not found')
        if row.status != 'pending':
            raise HTTPException(409, 'This document has already been reviewed.')
        return row, db.get(User, row.user_id)
    student = db.get(User, target_id)
    if student is None or student.role is None or student.role.name != 'student' or not \
            learner_service.staff_can_see_student(db, user, student.id):
        raise HTTPException(404, 'Item not found')
    if kind.startswith('institution.'):
        profile = learner_service.profile_of(db, student.id, lock=lock)
        if profile is None or profile.institution_status != 'pending':
            raise HTTPException(409, 'There is no pending institution association request for this learner.')
        return profile, student
    wanted = kind == 'account.activate'
    if student.is_active == wanted:
        raise HTTPException(409, 'The account is already ' + ('active.' if wanted else 'deactivated.'))
    return student, student


def prepare_action(db, user, kind, target_id, reason=None):
    if kind not in ACTIONS:
        raise HTTPException(422, 'Unknown action')
    if not _authorised(user, kind):
        raise HTTPException(403, 'You do not have permission to access this resource')
    reason = (reason or '').strip() or None
    if kind.endswith('.reject') and not reason:
        raise HTTPException(422, 'Give the learner a reason when rejecting.')
    row, student = _target(db, user, kind, target_id)
    summary = ACTIONS[kind][0].format(title=getattr(row, 'title', ''), student=student.full_name)
    now = datetime.now(timezone.utc)
    token = jwt.encode({'type': TOKEN_TYPE, 'sub': str(user.id), 'kind': kind, 'target': str(target_id),
                        'reason': reason, 'nonce': secrets.token_hex(12), 'iat': int(now.timestamp()),
                        'exp': int((now + ACTION_TTL).timestamp())}, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    audit.record(db, user, 'assistant.action_prepared', subject_user_id=student.id, resource_type='staff_assistant',
                 action_kind=kind)
    return dict(kind=kind, summary=f'You are about to {summary}.', reason=reason, confirm_token=token,
                expires_at=(now + ACTION_TTL).isoformat())


def _consume(nonce, expires):
    now = time.time()
    with _used_lock:
        for key in [k for k, exp in _used.items() if exp < now]:
            _used.pop(key, None)
        if nonce in _used:
            raise HTTPException(409, 'This confirmation was already used.')
        _used[nonce] = expires


def confirm_action(db, user, token):
    try:
        claims = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(410, 'This confirmation expired. Prepare the action again.') from None
    except jwt.InvalidTokenError:
        raise HTTPException(400, 'Invalid confirmation') from None
    if claims.get('type') != TOKEN_TYPE or claims.get('sub') != str(user.id) or claims.get('kind') not in ACTIONS:
        raise HTTPException(400, 'Invalid confirmation')
    kind = claims['kind']
    if not _authorised(user, kind):  # permissions may have been revoked since preparing
        raise HTTPException(403, 'You do not have permission to access this resource')
    target_id = UUID(claims['target'])
    reason = claims.get('reason')
    row, student = _target(db, user, kind, target_id, lock=True)
    _consume(hashlib.sha256(claims['nonce'].encode()).hexdigest(), claims['exp'])
    decision = 'verified' if kind.endswith('.verify') else 'rejected'
    if kind.startswith('document.'):
        learner_service.review_document(db, user, row, decision, reason)
        result = {'status': row.status}
    elif kind.startswith('institution.'):
        learner_service.review_institution(db, user, row, decision, reason)
        result = {'institution_status': row.institution_status}
    else:
        student.is_active = kind == 'account.activate'
        db.query(RefreshSession).filter_by(user_id=student.id, revoked_at=None).update(
            {'revoked_at': datetime.now(timezone.utc)})
        audit.record(db, user, 'account.activated' if student.is_active else 'account.deactivated',
                     subject_user_id=student.id, resource_type='user', resource_id=student.id)
        result = {'is_active': student.is_active}
    audit.record(db, user, 'assistant.action_confirmed', subject_user_id=student.id, resource_type='staff_assistant',
                 action_kind=kind)
    return dict(kind=kind, done=True, **result)
