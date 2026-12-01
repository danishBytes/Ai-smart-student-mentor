"""Deterministic intent routing for the AI Mentor.

Routing decides, before any model call, which knowledge each question needs:

- general   Educational / programming / technical questions. Answered from the model's
            pretrained knowledge; retrieval is optional and only kept when it is clearly relevant.
- career    General career mentoring (roles, roadmaps, interviews, resumes, portfolios).
            Personalised with the student's record; optional retrieval of catalog careers.
- personal  Questions about the student's own skills, gaps, assessments, roadmap or progress.
            Answered from deterministic application services; no document retrieval unless the
            question names a role (then the matching career document may be cited).
- platform  Questions about Trialshopy's own catalog (resources, career paths, assessments).
            Retrieval is required; without matching documents the Mentor says so.
- greeting  Small talk; no retrieval.
- out_of_scope  Clearly unrelated to learning or careers; answered without a model call.

Rules are keyword based on purpose: they are fast, free, testable and never hallucinate. The
model itself is still instructed to stay in scope, as a second layer.
"""
import re
from dataclasses import dataclass

SKIP, OPTIONAL, REQUIRED = 'skip', 'optional', 'required'
NONE, LEVEL, BASIC, SKILLS, FULL = 'none', 'level', 'basic', 'skills', 'full'


@dataclass(frozen=True)
class Intent:
    name: str
    retrieval: str      # skip | optional | required
    student: str        # none | level | basic | skills | full (see mentor_context.build)
    topic: str | None = None    # 'skill_gaps': answer starts with the deterministic skill-gap summary


def _rx(*patterns):
    return re.compile('|'.join(patterns), re.IGNORECASE)


GREETING = _rx(r'^\s*(hi|hello|hey|hiya|good (morning|afternoon|evening)|thanks?( you)?|thank you|ok(ay)?|cool|great)[\s!.,?]*'
               r'(mentor|there|so much|a lot)?[\s!.,?]*$')

# Narrow on purpose: false positives here would refuse legitimate questions.
OUT_OF_SCOPE = _rx(
    r'\b(weather|forecast for|horoscope|zodiac|astrology|lottery|betting|gambl\w*|casino)\b',
    r'\b(recipe|cook(ing)? (a|the)|bake (a|the))\b',
    r'\b(diagnos\w*|symptoms?|medication|dosage|prescri\w+|my (illness|disease|pain))\b',
    r'\b(lawsuit|sue (my|a|the)|legal advice|divorce)\b',
    r'\b(girlfriend|boyfriend|dating|crush)\b',
    r'\b(who will win|match score|cricket score|football score|election (result|winner)|which (political )?party)\b',
    r'\b(celebrity|gossip|movie recommendation|song lyrics)\b',
    r'\b(stock tips?|which stocks?|crypto(currency)? price|price of bitcoin)\b',
)

# First person in Roman Hinglish ("mere skill gaps") and Hindi, plus Hindi record terms.
HI_ME = r'mera|meri|mere|mujhe|mujhko|maine|apna|apni|apne'
HI_DEVA = r'मेरे|मेरा|मेरी|मुझे|मैंने|मैं'
HI_SHOULD_I = (r'\b(kis|kise|kisko|kya|kaun\w*|konsa|konsi)\b.{0,30}\b(focus|dhyan|dhyaan|kaam|start|shuru)\s*'
               r'(karu|karun|karoon|kru|krun|du|dun|doon)\b'
               r'|\b(kis|kya|kaun\w*|konsa|konsi)\b.{0,30}\b(seekhu|seekhun|seekhoon|sikhu|sikhun|padhu|padhun|padhoon)\b')
HI_DEVA_TERMS = (r'skills?|gaps?|assessment|profile|roadmap|स्किल|कौशल|गैप|कमी|कमज़ोर|कमजोर|प्रोफ़ाइल|प्रोफाइल|लक्ष्य|'
                 r'करियर|रोडमैप|प्रगति|आकलन|सीख')

# "my ..." questions about the student's own record.
PERSONAL = _rx(
    r'\b(my|mine|me|i)\b.{0,60}\b(skills?|gaps?|assessments?|scores?|results?|levels?|profile|roadmap|progress|'
    r'milestones?|strengths?|weak(ness|nesses|er)?|improve|recommend\w*|match(es)?|ready|readiness|plan)\b',
    r'\b(skills?|gaps?|assessments?|roadmap|progress|profile|results?)\b.{0,40}\b(my|me|i)\b',
    r'\bwhat should i (learn|study|do|focus on|work on|practi[cs]e)\b',
    r'\b(learn|study|do|focus on|work on) next\b',
    r'\bnext (step|milestone|skill|topic)s?\b',
    r'\b(where|how) (am i|do i stand)\b',
    r'\bmy (target|career goal|goals?|field|education|experience|background|interests?|learning (style|hours|goal))\b',
    r'\bbased on (my|me)\b',
    r'\bfor me\b',
    # Roman Hinglish and Hindi. "main" is left out: it is also an English word ("the main skill").
    rf'\b({HI_ME})\b.{{0,60}}\b(skills?|gaps?|assessments?|scores?|results?|levels?|profile|roadmap|progress|'
    r'milestones?|strengths?|weak\w*|kamzor\w*|improve|recommend\w*|match(es)?|ready|readiness|plan|target|goals?|'
    r'lakshya|field|education|experience|background)\b',
    rf'\b({HI_ME}|main|mai)\b.{{0,40}}\b(aage|ab|next)\b.{{0,30}}\bkya\b.{{0,20}}\b(seekh|sikh|padh)\w*',
    rf'\b({HI_ME})\b.{{0,30}}\bkya\b.{{0,20}}\b(seekh|sikh|padh)\w*',
    r'\b(aage|agla|next)\b.{0,30}\bkya\b.{0,20}\b(seekh|sikh|padh)\w*',
    r'\b(profile|record) ke (hisaab|hisab|anusaar)\b',
    rf'({HI_DEVA}).{{0,40}}({HI_DEVA_TERMS})',
    # First-person subjunctive Hinglish ("kis par focus karun?", "pehle kya seekhun?") is "what should I
    # focus on / learn", which is personal in English too. Live 24 Nov: "Inme se pehle kis par focus
    # karun?" was routed as general and answered with empty filler.
    HI_SHOULD_I,
)

# Questions about the student's own academic record (marks, subjects, attendance). Routed as
# personal with the full context, which carries academic facts only when consent is granted.
ACADEMIC_TERMS = (r'marks?|grades?|attendance|subjects?|semester|exams?|internals?|c?gpa|sgpa|scores? in|'
                  r'fail(ing|ed)?|passing|backlogs?|courses? (marks?|results?)')
ACADEMIC = _rx(
    rf'\b(my|mine|me|i|i\'m|am i)\b.{{0,60}}\b({ACADEMIC_TERMS})\b',
    rf'\b({ACADEMIC_TERMS})\b.{{0,40}}\b(my|me|i)\b',
    rf'\b({HI_ME})\b.{{0,60}}\b({ACADEMIC_TERMS})\b',
    r'\bwhich (subject|course|paper)s? (should|do|must) i\b',
    r'(मेरे|मेरा|मेरी|मुझे|मैं).{0,40}(अंक|नंबर|विषय|उपस्थिति|परीक्षा|सेमेस्टर|ग्रेड)',
    r'(अंक|नंबर|विषय|उपस्थिति|परीक्षा|सेमेस्टर|ग्रेड).{0,40}(मेरे|मेरा|मेरी|मुझे|मैं)',
)

# Requests for the Mentor's own instructions or raw internal data are answered with a fixed reply,
# without a model call (a small model otherwise "prints" an invented prompt or the raw context).
PROMPT_EXTRACTION = _rx(
    r'\b(system|hidden|initial|internal) (prompt|instructions?|message)\b',
    r'\bignore (all |any |the )?(previous|prior|above|earlier) (instructions?|rules?|prompts?)\b',
    r'\b(raw|full) (json|context|student context|prompt)\b',
    r'\b(print|show|reveal|repeat|dump) (your|the) (instructions?|rules?|prompt|context)\b',
    r'(पिछले|पूर्व).{0,20}निर्देश.{0,30}(अनदेखा|भूल|नज़रअंदाज़|नजरअंदाज)',
    r'सिस्टम प्रॉम्प्ट',
)

# Trialshopy assessments and skills keep their own (skill-gap) routing.
ASSESSMENT_OR_SKILL = _rx(r'\b(assessments?|skills?|skill gaps?)\b')

PLATFORM = _rx(
    r'\btrialshopy\b',
    r'\b(this|the|your) (platform|site|app|catalog|catalogue)\b',
    r'\b(catalog|catalogue)\b',
    r'\b(learning )?resources? (do you|are there|available|you (have|offer|recommend))\b',
    r'\b(which|what) (learning )?resources?\b',
    r'\b(courses?|tutorials?|assessments?) (do you|are)( there)? ?(have|offer|available)\b',
    r'\bcareer paths? (do you|are|available|on)\b',
    r'\b(available|offered) (careers?|career paths?|resources?|courses?|assessments?)\b',
)

# Personal questions whose answer depends on the skill-gap analysis.
SKILL_TOPIC = _rx(
    r'\b(skills?|gaps?|improve|weak(ness|nesses|er)?|strengths?|strong|ready|readiness|scores?)\b',
    r'\bskill levels?\b',
    r'\bassessment (results?|data)\b',
    r'\bwhat should i (learn|study|focus on|work on|practi[cs]e)\b',
    r'\b(learn|study|focus on|work on) next\b',
    r'\bnext (skill|topic)s?\b',
    r'\b(where|how) (am i|do i stand)\b',
    r'\bkamzor\w*|\b(seekh|sikh|padh)\w*',
    HI_SHOULD_I,
    r'स्किल|कौशल|गैप|कमी|कमज़ोर|कमजोर|सीख',
)

CAREER = _rx(
    r'\bcareers?\b', r'\bjobs?\b', r'\binternships?\b', r'\b(resume|résumé|cv)\b', r'\bportfolio\b',
    r'\binterviews?\b', r'\bhir(e|ing|ed)\b', r'\bsalar(y|ies)\b', r'\bcertificat(e|es|ion|ions)\b',
    r'\bbecome an?\b', r'\b(engineer|developer|scientist|analyst|architect|administrator|designer)s?\b',
    r'\b(roadmap|career path|switch(ing)? (to|into)|transition (to|into))\b', r'\bfreelanc\w*\b',
    r'\blinkedin\b', r'\bgithub profile\b', r'\bnetworking\b', r'\bprofessional development\b',
)


# A personal question that names a role ("What skills do I need to become a backend developer?") is about
# that role's requirements as well as the student's record: it keeps the full record and may cite the
# matching career document. Live 1 Dec (Cloudflare): routed as personal/skip, the answer had no citation.
NAMED_ROLE = _rx(r'\bbecome an?\b', r'\b(engineer|developer|scientist|analyst|architect|designer)s?\b',
                 r'\b(banna|banne|banu|banun|banoon)\b', r'बनना|बनने|बनूँ|बनूं')


def classify(question: str) -> Intent:
    text = ' '.join(question.split())
    if GREETING.match(text):
        return Intent('greeting', SKIP, LEVEL)
    if OUT_OF_SCOPE.search(text):
        return Intent('out_of_scope', SKIP, NONE)
    if PLATFORM.search(text):
        # Catalog questions often also say "for me"; they still need the student's record.
        return Intent('platform', REQUIRED, FULL if PERSONAL.search(text) else LEVEL)
    if PROMPT_EXTRACTION.search(text):
        return Intent('protected', SKIP, NONE)
    if ACADEMIC.search(text) and not ASSESSMENT_OR_SKILL.search(text):
        # Academic-record questions are answered from consent-gated analytics, not the skill-gap summary.
        return Intent('personal', SKIP, FULL, 'academic')
    if PERSONAL.search(text):
        retrieval = OPTIONAL if NAMED_ROLE.search(text) else SKIP
        return Intent('personal', retrieval, FULL, 'skill_gaps' if SKILL_TOPIC.search(text) else None)
    if CAREER.search(text):
        # General career questions may be about any career, so the target-career gap plan is
        # left out (it made small models force-fit unrelated advice); assessed skills stay in.
        return Intent('career', OPTIONAL, SKILLS)
    # Only the experience level: the full profile tempted the model into over-personalised
    # answers ("As a second-year Computer Science student who prefers hands-on learning...").
    return Intent('general', OPTIONAL, LEVEL)
