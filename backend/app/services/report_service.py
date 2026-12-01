"""Progress report built only from stored records, with evidence categories kept separate.

Categories (never mixed):
  verified_academic   institution (or clearly labelled synthetic) marks and attendance
  assessment_evidence Trialshopy assessment-derived skill levels
  self_reported       resource progress the student reported
  recommendations     rule-generated next steps (roadmap engine), not facts about the student
"""
import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path

from fpdf import FPDF

from app.models import intelligence as m
from app.models.learning_progress import LearningRoadmap, ResourceProgress
from app.models.student_profile import StudentProfile
from app.models.user import User
from app.services import academic_service, consent_service, skill_gap_service
from app.services.learning_progress_service import render

REPORT_VERSION = 'progress-report-v1'


def plan_reference(roadmap_id):
    return 'TS-' + hashlib.sha256(str(roadmap_id).encode()).hexdigest()[:10].upper()


def build(db, user_id, roadmap=None, *, audience='student'):
    user = db.get(User, user_id)
    profile = db.query(StudentProfile).filter_by(user_id=user_id).first()
    if roadmap is None:
        roadmap = db.query(LearningRoadmap).filter_by(user_id=user_id, is_active=True).first()
    view = render(db, roadmap) if roadmap else None
    milestones = view['milestones'] if view else []
    completed = [x for x in milestones if x['status'] == 'completed']
    partial = [x for x in milestones if x['status'] == 'in_progress']
    pending = [x for x in milestones if x['status'] not in ('completed', 'in_progress')]

    def brief(x):
        return dict(position=x['position'], title=x['title'], kind=x['kind'], status=x['status'],
                    skills=[s.get('skill_name') for s in x['skills']],
                    resources=[dict(title=r['title'], url=r['url'], percent=r['progress']['percent'])
                               for r in x['resources']],
                    estimated_effort_minutes=x['estimated_effort_minutes'],
                    scheduled_weeks=[x['scheduled_start_week'], x['scheduled_end_week']],
                    why=x['explanations'][:2])

    consent = consent_service.granted(db, user_id, 'academic_records')
    if not consent:
        academic = dict(status='consent_required', note='The student has not allowed academic records to be used.')
        comparison = None
    else:
        academic = academic_service.summary(db, user_id)
        comparison = academic_service.compare(db, user_id, roadmap.created_at.date()) if roadmap else None

    gaps = skill_gap_service.analyze(db, user_id)
    skills = [dict(skill=s.skill_name, required_level=s.required_level, measured_level=s.measured_level, gap=s.gap,
                   status=s.status) for s in gaps.skills]
    attempts = db.query(m.AssessmentAttempt, m.Assessment).join(m.Assessment).filter(
        m.AssessmentAttempt.user_id == user_id, m.AssessmentAttempt.status == 'completed').order_by(
        m.AssessmentAttempt.completed_at.desc()).limit(10).all()
    progress = db.query(ResourceProgress).filter_by(user_id=user_id).all()

    strengths = [f"Academic: {name}" for name in academic.get('strengths', [])] + \
                [f"Skill requirement met: {s['skill']}" for s in skills if s['status'] == 'requirement_met']
    gaps_left = [f"Academic: {name}" for name in academic.get('needs_attention', [])] + \
                [f"Skill gap: {s['skill']} (level {s['measured_level']} of {s['required_level']})"
                 for s in skills if s['status'] == 'skill_gap'] + \
                [f"Not yet assessed: {s['skill']}" for s in skills if s['status'] in ('no_assessment_evidence', 'insufficient_evidence')]
    next_actions = [f"Milestone {x['position']}: {x['title']}" for x in (partial + pending)[:5]]
    if roadmap and roadmap.review_on:
        next_actions.append(f'Review this plan on {roadmap.review_on.isoformat()} (agreed review date).')
    elif roadmap:
        next_actions.append('Agree a review date for this plan.')
    else:
        next_actions.append('Generate a learning roadmap to start tracking progress.')
    next_actions.append('Ask for a human mentor at any time from "Human support".')

    result = dict(
        report_version=REPORT_VERSION, generated_at=datetime.now(timezone.utc), audience=audience,
        reference=dict(plan_reference=plan_reference(roadmap.id) if roadmap else None,
                       student_name=user.full_name if user else None,
                       programme=profile.field_of_study if profile else None,
                       target_role=profile.target_role if profile else None,
                       plan_version=roadmap.version if roadmap else None,
                       plan_title=view['title'] if view else None,
                       plan_created_on=roadmap.created_at.date() if roadmap else None,
                       review_on=roadmap.review_on if roadmap else None,
                       student_feedback=roadmap.student_feedback if roadmap else None),
        baseline=dict(plan_created_on=roadmap.created_at.date() if roadmap else None,
                      academic_baseline=[dict(subject=s['name'], percent=s['baseline_percent'], assessments=s['baseline_assessments'])
                                         for s in comparison['subjects']] if comparison else [],
                      note='The baseline is the evidence recorded before the plan was created.'),
        completion=dict(completed=[brief(x) for x in completed], partially_completed=[brief(x) for x in partial],
                        pending=[brief(x) for x in pending], total=len(milestones)),
        verified_academic=dict(summary=academic, comparison=comparison),
        assessment_evidence=dict(status=gaps.status, target_role=gaps.target_role, skills=skills,
                                 recent_attempts=[dict(assessment=a.title, score=t.score, max_score=t.max_score,
                                                       completed_on=t.completed_at.date()) for t, a in attempts]),
        self_reported=dict(completed_resources=sum(1 for p in progress if p.completed_at),
                           resources_in_progress=sum(1 for p in progress if not p.completed_at),
                           reported_minutes=sum(p.minutes_spent for p in progress),
                           note='Self-reported by the student. It is learning activity, not verified proficiency.'),
        strengths=strengths, remaining_gaps=gaps_left,
        recommendations=dict(next_actions=next_actions,
                             note='Rule-based suggestions from the roadmap engine; review them with a mentor.'),
        sharing='Visible to the student. Faculty can see it only when the student attaches it to a support request.',
    )
    if audience == 'shared_link':
        # A QR/link holder gets the plan only: no academic marks, skill levels, private feedback or full name.
        from app.services.share_service import SHARED_WHY
        name = (user.full_name or '').split() if user else []
        result['reference']['student_name'] = name[0] if name else None
        result['reference']['programme'] = None
        result['reference']['student_feedback'] = None
        for group in ('completed', 'partially_completed', 'pending'):
            for item in result['completion'][group]:
                item['why'] = [SHARED_WHY.get(item['kind'], '')]
        result['self_reported'] = dict(completed_resources=None, resources_in_progress=None, reported_minutes=None,
                                       note='Self-reported activity totals are not included in shared links.')
        result['baseline']['academic_baseline'] = []
        result['verified_academic'] = dict(summary=dict(status='withheld', note=(
            'Academic records are not included in shared links. Sign in to Trialshopy to view them.')), comparison=None)
        result['assessment_evidence'] = dict(status='withheld', target_role=gaps.target_role, skills=[], recent_attempts=[])
        result['strengths'] = []
        result['remaining_gaps'] = []
        result['sharing'] = 'Shared through an expiring link created by the student. Only the plan is included.'
    return result


# --------------------------------------------------------------------------- PDF

INK, MUTED, ACCENT = (36, 44, 60), (99, 112, 131), (101, 67, 165)


def latin(text):
    """Core PDF fonts are Latin-1 only; replace other characters instead of failing."""
    text = str(text).replace('–', '-').replace('—', '-').replace('’', "'").replace('‘', "'")         .replace('“', '"').replace('”', '"').replace('•', '-').replace('…', '...')
    return text.encode('latin-1', 'replace').decode('latin-1')


# Unicode fonts are not bundled (licensing/size); point REPORT_FONT_DIR at a folder holding OFL fonts, e.g.
# Noto Sans + Noto Sans Devanagari. Install `uharfbuzz` for correct Devanagari shaping (conjuncts, matras).
FONT_FILES = {('body', ''): 'NotoSans-Regular.ttf', ('body', 'B'): 'NotoSans-Bold.ttf',
              ('body', 'I'): 'NotoSans-Italic.ttf', ('deva', ''): 'NotoSansDevanagari-Regular.ttf',
              ('deva', 'B'): 'NotoSansDevanagari-Bold.ttf'}
DEFAULT_FONT_DIR = Path(__file__).resolve().parent.parent / 'assets' / 'fonts'


def font_status():
    folder = Path(os.getenv('REPORT_FONT_DIR') or DEFAULT_FONT_DIR)
    files = {key: folder / name for key, name in FONT_FILES.items()}
    unicode_ready = files[('body', '')].is_file() and files[('deva', '')].is_file()
    try:
        import uharfbuzz  # noqa: F401
        shaping = True
    except ImportError:
        shaping = False
    return dict(folder=folder, files=files, unicode=unicode_ready, shaping=unicode_ready and shaping)


class ReportPDF(FPDF):
    family_name = 'Helvetica'
    unicode = False

    def setup_fonts(self):
        status = font_status()
        if not status['unicode']:
            return status
        files = status['files']
        for (family, style), path in files.items():
            if path.is_file():
                self.add_font(family, style, str(path))
        for style in ('B', 'I'):
            if not files[('body', style)].is_file():
                self.add_font('body', style, str(files[('body', '')]))
        if not files[('deva', 'B')].is_file():
            self.add_font('deva', 'B', str(files[('deva', '')]))
        self.set_fallback_fonts(['deva'], exact_match=False)
        if status['shaping']:
            self.set_text_shaping(True)
        self.family_name, self.unicode = 'body', True
        return status

    def clean(self, value):
        return str(value) if self.unicode else latin(value)

    def font(self, style='', size=9.5):
        self.set_font(self.family_name, style, size)

    def header(self):
        self.font('B', 9)
        self.set_text_color(*ACCENT)
        self.cell(0, 6, 'TRIALSHOPY  |  AI SMART STUDENT MENTOR  |  PROGRESS REPORT', new_x='LMARGIN', new_y='NEXT')
        self.set_draw_color(225, 216, 237)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(3)

    def footer(self):
        self.set_y(-14)
        self.font('', 8)
        self.set_text_color(*MUTED)
        self.cell(0, 6, self.clean(f'{self.reference}  -  Generated from Trialshopy records  -  Page {self.page_no()}/{{nb}}'),
                  align='C')

    def section(self, title, subtitle=None):
        if self.get_y() > self.h - 50:
            self.add_page()
        self.ln(3)
        self.font('B', 12.5)
        self.set_text_color(*INK)
        self.cell(0, 8, self.clean(title), new_x='LMARGIN', new_y='NEXT')
        if subtitle:
            self.font('I', 8.5)
            self.set_text_color(*MUTED)
            self.multi_cell(0, 4.5, self.clean(subtitle), new_x='LMARGIN', new_y='NEXT')
        self.set_text_color(*INK)

    def text(self, value, size=9.5, bold=False):
        self.font('B' if bold else '', size)
        self.multi_cell(0, 5, self.clean(value), new_x='LMARGIN', new_y='NEXT')

    def bullets(self, items, empty='None recorded.'):
        if not items:
            self.text(empty)
        for item in items:
            self.font('', 9.5)
            self.set_x(self.l_margin + 3)
            self.multi_cell(0, 5, self.clean(f'- {item}'), new_x='LMARGIN', new_y='NEXT')

    def table(self, headings, rows, widths):
        self.font('B', 8.5)
        self.set_fill_color(240, 236, 247)
        for heading, width in zip(headings, widths):
            self.cell(width, 6.5, self.clean(heading), border=1, fill=True)
        self.ln()
        self.font('', 8.5)
        for row in rows:
            if self.get_y() > self.h - 25:
                self.add_page()
            for value, width in zip(row, widths):
                content = self.clean('-' if value is None else value)
                while self.get_string_width(content) > width - 2 and len(content) > 3:
                    content = content[:-4] + '...'
                self.cell(width, 6, content, border=1)
            self.ln()


def pdf(report):
    ref = report['reference']
    doc = ReportPDF(format='A4')
    doc.setup_fonts()
    doc.reference = ref['plan_reference'] or 'No active plan'
    doc.alias_nb_pages()
    doc.set_margins(16, 14, 16)
    doc.set_auto_page_break(True, 18)
    doc.add_page()
    doc.font('B', 18)
    doc.set_text_color(*INK)
    doc.cell(0, 10, 'Learning progress report', new_x='LMARGIN', new_y='NEXT')
    doc.font('', 9)
    doc.set_text_color(*MUTED)
    doc.cell(0, 5, doc.clean(f"Generated {report['generated_at']:%d %b %Y %H:%M UTC}  -  {report['report_version']}"),
             new_x='LMARGIN', new_y='NEXT')
    doc.set_text_color(*INK)

    doc.section('1. Student and plan reference')
    doc.table(['Field', 'Value'], [
        ['Student', ref['student_name']], ['Plan reference', ref['plan_reference']],
        ['Programme / field', ref['programme']], ['Target role', ref['target_role']],
        ['Plan', ref['plan_title']], ['Plan version', ref['plan_version']],
        ['Plan created', ref['plan_created_on']], ['Review date', ref['review_on'] or 'Not agreed yet'],
    ], [50, 128])

    academic = report['verified_academic']['summary']
    doc.section('2. Verified academic records', 'Institution records (or clearly labelled synthetic demo data). '
                'Missing data is shown as missing, never as zero.')
    if academic['status'] != 'ready':
        doc.text(academic.get('note') or 'No academic records are available.')
    else:
        doc.table(['Subject', 'Marks %', 'Assessments', 'Trend', 'Attendance %', 'Status'],
                  [[f"{s['code']} {s['name']}", s['percent'], s['assessment_count'], s['trend'].replace('_', ' '),
                    s['attendance_percent'], s['status'].replace('_', ' ')] for s in academic['subjects']],
                  [62, 18, 22, 24, 22, 30])
        doc.bullets([*academic['data_notes'], *[f"Source: {p['label']} ({p['records']} records, last synced "
                                                 f"{p['last_synced_at']:%d %b %Y})" for p in academic['provenance']]])
    comparison = report['verified_academic']['comparison']
    if comparison and comparison['subjects']:
        doc.section('3. Baseline and performance comparison', comparison['note'])
        doc.table(['Subject', 'Baseline %', 'Review %', 'Change', 'Status'],
                  [[s['name'], s['baseline_percent'], s['review_percent'], s['change_points'],
                    s['status'].replace('_', ' ')] for s in comparison['subjects']], [70, 24, 24, 20, 40])
    else:
        doc.section('3. Baseline and performance comparison')
        doc.text('No comparable academic evidence is available.')

    evidence = report['assessment_evidence']
    doc.section('4. Assessment-based skill evidence', 'Levels measured by Trialshopy assessments (0-5 scale), '
                'kept separate from academic marks.')
    if evidence['skills']:
        doc.table(['Skill', 'Required', 'Measured', 'Gap', 'Status'],
                  [[s['skill'], s['required_level'], s['measured_level'] if s['measured_level'] is not None else 'Not assessed',
                    s['gap'], s['status'].replace('_', ' ')] for s in evidence['skills']], [64, 20, 26, 16, 52])
    else:
        doc.text(f"No skill analysis available ({evidence['status'].replace('_', ' ')}).")

    completion = report['completion']
    doc.section('5. Roadmap completion', 'Milestone completion relies on resource completion the student reported.')
    for name, rows in (('Completed', completion['completed']), ('Partially completed', completion['partially_completed']),
                       ('Pending', completion['pending'])):
        doc.text(f'{name} ({len(rows)})', bold=True)
        doc.bullets([f"{r['position']}. {r['title']}" for r in rows])

    sr = report['self_reported']
    doc.section('6. Self-reported learning activity', sr['note'])
    if sr['reported_minutes'] is None:
        doc.text('Not included.')
    else:
        noun = 'resource' if sr['completed_resources'] == 1 else 'resources'
        doc.text(f"{sr['completed_resources']} {noun} reported complete, {sr['resources_in_progress']} in progress, "
                 f"{round(sr['reported_minutes'] / 60, 1)} hours reported.")

    doc.section('7. Strengths and remaining gaps')
    doc.text('Strengths', bold=True)
    doc.bullets(report['strengths'])
    doc.text('Remaining gaps', bold=True)
    doc.bullets(report['remaining_gaps'])

    doc.section('8. Next actions', report['recommendations']['note'])
    doc.bullets(report['recommendations']['next_actions'])
    if ref['student_feedback']:
        doc.section('Student feedback')
        doc.text(ref['student_feedback'])
    doc.section('Sharing and limitations')
    doc.text(report['sharing'])
    doc.text('This report supports, and does not replace, faculty mentors and counsellors. It makes no grading, '
             'admission, disciplinary or placement decision.')
    return bytes(doc.output())
