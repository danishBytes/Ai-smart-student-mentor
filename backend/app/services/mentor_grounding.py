"""Post-generation grounding for AI Mentor answers.

The model writes prose; this module makes the parts of an answer that state facts about the student
or the Trialshopy catalog agree with the application's deterministic data.

- skill_gap_summary() renders every skill returned by the skill-gap service with its exact status.
  The server places it before the model's explanation, so the model can neither omit a skill nor
  change its status.
- The sentence validators remove model sentences that contradict the record (skill statuses,
  levels, scores, profile details) or claim catalog content that no retrieved source or
  recommended resource supports.

Validators remove whole sentences rather than rewriting them (a rewrite could introduce new
errors) and report how many they removed in the response metadata. They are deliberately
conservative pattern checks, not a general fact checker: they catch the failure modes observed
in live evaluation (omitted or relabelled skills, levels called scores, invented arithmetic,
guessed profile details, invented catalog courses).
"""
import re

# ---------------------------------------------------------------------------
# Sentence-level editing that keeps Markdown structure and code intact
# ---------------------------------------------------------------------------
SENTENCE = re.compile(r'(?<=[.!?])\s+(?=[A-Z0-9*\[(`"_])|(?<=।)\s+')
LABEL_LINE = re.compile(r'^\s*(\*\*|__)?[^\n*:.!?]{2,40}:(\*\*|__)?\s*$')
PREFIX = re.compile(r'^(\s*)((?:[-*•]|\d+[.)])\s+|#{1,4}\s+)?')


def drop_sentences(text, reject, log=None):
    """Remove sentences for which reject(sentence, parent) is true.

    `parent` is the enclosing list items/heading plus the earlier sentences of the same line, so
    a sub-bullet such as "Measured level: 3" under "- **SQL**", or "That is half of what is
    needed." after a sentence about SQL, is checked as a statement about SQL. When a list item is
    removed entirely, its nested sub-items go with it. Fenced code is never touched.
    Returns (text, removed_count).
    """
    out, removed, fence, stack, dropped = [], 0, False, [], None
    for line in text.split('\n'):
        if line.strip().startswith('```'):
            fence = not fence
            out.append(line)
            continue
        if fence or not line.strip():
            out.append(line)
            continue
        match = PREFIX.match(line)
        indent, marker = len(match.group(1)), match.group(2) or ''
        # A bold or plain label line ("**Weaknesses:**") heads the list below it like a Markdown heading.
        label = not marker and indent == 0 and bool(LABEL_LINE.match(line))
        if label:
            marker = '#'
        level = -1 if marker.startswith('#') else indent
        if dropped is not None:
            if level > dropped:
                continue    # child of a removed list item
            dropped = None
        while stack and stack[-1][0] >= level:
            stack.pop()
        parent = ' '.join(item[1] for item in stack)
        body = line[match.end():]
        kept, seen = [], []
        for sentence in SENTENCE.split(body):
            if sentence.strip() and reject(sentence, ' '.join([parent, *seen])):
                removed += 1
                if log is not None:
                    log.append(sentence.strip()[:200])
            else:
                kept.append(sentence)
            seen.append(sentence)
        if marker:
            stack.append((level, body))
        elif indent == 0:
            stack = [item for item in stack if item[0] == -1]
        if any(s.strip() for s in kept):
            out.append(line[:match.end()] + ' '.join(kept))
        elif marker and level >= 0:
            dropped = level
    text = '\n'.join(out)
    # Drop list/heading lines left without content and collapse blank runs.
    text = re.sub(r'(?m)^\s*(?:[-*•]|\d+[.)]|#{1,4})\s*$\n?', '', text)
    return re.sub(r'\n{3,}', '\n\n', text).strip(), removed


def _norm(value):
    return re.sub(r'\s+', ' ', str(value or '')).strip().lower()


NEGATION = re.compile(r"\b(not|no|never|n't|cannot|can't|isn't|aren't|doesn't|don't|haven't|hasn't|without|yet to|below|"
                      r'short of|under)\b|n\'t\b', re.IGNORECASE)


# ---------------------------------------------------------------------------
# Deterministic skill-gap summary
# ---------------------------------------------------------------------------
UNKNOWN = ('no_assessment_evidence', 'insufficient_evidence')
DISPOSITION = {
    'insufficient_questions': 'your latest assessment had too few questions on this skill to measure it',
    'stale': 'your latest assessment result for it is older than 180 days',
    'missing_evidence': 'your latest assessment result for it could not be used',
    'invalid_provenance': 'your latest assessment result for it could not be verified',
}


def _skills(report):
    order = {'skill_gap': 0, 'no_assessment_evidence': 1, 'insufficient_evidence': 2, 'requirement_met': 3}
    return sorted(report.get('skills') or [], key=lambda s: (order.get(s['status'], 9), s.get('priority_rank') or 99,
                                                             s['skill_name'].lower()))


# Hindi and Roman Hinglish versions of the summary. Skill and career names, numbers and the
# 0-5 scale are identical in every language; only the surrounding words change.
SUMMARY_TEXT = {
    'hi': {
        'gap': '- **{name}**: skill gap (प्राथमिकता {rank})। मापा गया level 5 में से {level}, लक्ष्य {target}, अंतर {gap}।',
        'met': '- **{name}**: आवश्यकता पूरी। मापा गया level 5 में से {level}, लक्ष्य {target}।',
        'none': ('- **{name}**: अभी assessment नहीं हुआ, इसलिए आपका level अज्ञात है (लक्ष्य {target})। इसे मापने के लिए '
                 '{name} वाला assessment पूरा करें।'),
        'insufficient': ('- **{name}**: assessment का पर्याप्त प्रमाण नहीं है, इसलिए आपका level अज्ञात है (लक्ष्य '
                         '{target})।'),
        'header': ('**{career} के लिए आपके skill-gap परिणाम** ({total} आवश्यक skills: {gaps} में अंतर, {met} पूरी, '
                   '{unknown} अभी मापी नहीं गईं)'),
        'note': ('_Levels 0-5 के पैमाने पर हैं। मापे गए levels शुरुआती assessments से आते हैं और अस्थायी हैं। अज्ञात '
                 'level का मतलब है कि अभी कोई उपयोगी प्रमाण नहीं है, level शून्य नहीं।_'),
        'missing_profile': ('**Skill-gap analysis:** अभी उपलब्ध नहीं, क्योंकि आपने अपनी profile पूरी नहीं की है। '
                            'Profile पूरी करें और एक target career चुनें।'),
        'missing_target_role': ('**Skill-gap analysis:** अभी उपलब्ध नहीं, क्योंकि आपकी profile में target career नहीं '
                                'है। Profile में target career जोड़ें।'),
        'unmapped_career': ('**Skill-gap analysis:** उपलब्ध नहीं, क्योंकि आपका target career "{role}" Trialshopy catalog '
                            'के किसी career से मेल नहीं खाता।'),
        'no_active_requirements': ('**Skill-gap analysis:** अभी उपलब्ध नहीं, क्योंकि Trialshopy catalog में {career} '
                                   'career की कोई skill requirements नहीं हैं।'),
    },
    'hinglish': {
        'gap': '- **{name}**: skill gap (priority {rank}). Measured level 5 mein se {level}, target {target}, gap {gap}.',
        'met': '- **{name}**: requirement poori. Measured level 5 mein se {level}, target {target}.',
        'none': ('- **{name}**: abhi assess nahi hua, isliye aapka level unknown hai (target {target}). Ise measure '
                 'karne ke liye {name} wala assessment complete karo.'),
        'insufficient': ('- **{name}**: assessment ka kaafi evidence nahi hai, isliye aapka level unknown hai '
                         '(target {target}).'),
        'header': ('**{career} ke liye aapke skill-gap results** ({total} required skills: {gaps} mein gap, {met} poori, '
                   '{unknown} abhi measure nahi hui)'),
        'note': ('_Levels 0-5 scale par hain. Measured levels introductory assessments se aate hain aur provisional '
                 'hain. Unknown level ka matlab hai ki abhi koi usable evidence nahi hai, level zero nahi._'),
        'missing_profile': ('**Skill-gap analysis:** abhi available nahi hai, kyunki aapne apni profile complete nahi ki '
                            'hai. Profile complete karo aur ek target career chuno.'),
        'missing_target_role': ('**Skill-gap analysis:** abhi available nahi hai, kyunki aapki profile mein target career '
                                'nahi hai. Profile mein target career add karo.'),
        'unmapped_career': ('**Skill-gap analysis:** available nahi hai, kyunki aapka target career "{role}" Trialshopy '
                            'catalog ke kisi career se match nahi karta.'),
        'no_active_requirements': ('**Skill-gap analysis:** abhi available nahi hai, kyunki Trialshopy catalog mein '
                                   '{career} career ki koi skill requirements nahi hain.'),
    },
}


def _skill_line(s, language='en'):
    name, target = s['skill_name'], s['required_level']
    text = SUMMARY_TEXT.get(language)
    if text:
        key = {'skill_gap': 'gap', 'requirement_met': 'met', 'no_assessment_evidence': 'none'}.get(s['status'],
                                                                                                    'insufficient')
        return text[key].format(name=name, target=target, rank=s.get('priority_rank'), level=s.get('measured_level'),
                                gap=s.get('gap'))
    if s['status'] == 'skill_gap':
        return (f'- **{name}**: skill gap (priority {s["priority_rank"]}). Measured level {s["measured_level"]} of 5, '
                f'target {target}, gap {s["gap"]}.')
    if s['status'] == 'requirement_met':
        return f'- **{name}**: requirement met. Measured level {s["measured_level"]} of 5, target {target}.'
    if s['status'] == 'no_assessment_evidence':
        return (f'- **{name}**: not assessed yet, so your level is unknown (target {target}). '
                f'Complete an assessment that covers {name} to measure it.')
    latest = (s.get('evidence') or [{}])[0].get('disposition')
    reason = DISPOSITION.get(latest, 'the available assessment evidence cannot be used yet')
    return (f'- **{name}**: not enough assessment evidence, so your level is unknown (target {target}); '
            f'{reason}.')


def skill_gap_summary(report, language='en'):
    """Markdown summary of the skill-gap report; every skill appears exactly once.
    language: 'en' (default), 'hi' or 'hinglish' for the surrounding words."""
    if not report:
        return None
    status = report.get('status')
    career = (report.get('career') or {}).get('name') or report.get('target_role')
    text = SUMMARY_TEXT.get(language)
    if text:
        if status in ('missing_profile', 'missing_target_role', 'unmapped_career', 'no_active_requirements'):
            return text[status].format(career=career, role=report.get('target_role'))
        skills = _skills(report)
        counts = report.get('summary') or {}
        unknown = counts.get('no_assessment_evidence', 0) + counts.get('insufficient_evidence', 0)
        first = first_priority_line(report, language)
        return '\n'.join([text['header'].format(career=career, total=len(skills), gaps=counts.get('skill_gap', 0),
                                                met=counts.get('requirement_met', 0), unknown=unknown),
                          *(_skill_line(s, language) for s in skills), *(['', first] if first else []), '', text['note']])
    if status == 'missing_profile':
        return ('**Skill-gap analysis:** not available yet, because you have not completed your profile. '
                'Complete your profile and choose a target career to get one.')
    if status == 'missing_target_role':
        return ('**Skill-gap analysis:** not available yet, because your profile has no target career. '
                'Add a target career to your profile to get one.')
    if status == 'unmapped_career':
        return (f'**Skill-gap analysis:** not available, because your target career "{report.get("target_role")}" '
                'does not match a career in the Trialshopy catalog, so there are no skill requirements to compare against.')
    if status == 'no_active_requirements':
        return (f'**Skill-gap analysis:** not available yet, because the {career} career has no skill requirements '
                'in the Trialshopy catalog.')
    skills = _skills(report)
    counts = report.get('summary') or {}
    unknown = counts.get('no_assessment_evidence', 0) + counts.get('insufficient_evidence', 0)
    # The note is a separate paragraph so Markdown renderers do not fold it into the last bullet.
    lines = [f'**Your skill-gap results for {career}** ({len(skills)} required skills: '
             f'{counts.get("skill_gap", 0)} with a gap, {counts.get("requirement_met", 0)} met, {unknown} not yet measured)',
             *(_skill_line(s) for s in skills),
             *(['', first_priority_line(report)] if first_priority_line(report) else []),
             '',
             '_Levels use a 0-5 scale. Measured levels come from introductory assessments and are provisional. '
             'An unknown level means there is no usable evidence yet, not a level of zero._']
    return '\n'.join(lines)


FIRST_TEXT = {
    'en': {'gap': '**First priority:** {name}. It has priority 1 in your skill-gap analysis (the largest weighted gap).',
           'assess': ('**First step:** take an assessment that covers {names}. {verb} not measured yet, so {pronoun} cannot '
                      'be ranked; an unknown level is not a weakness.'),
           'unknown_too': ' {names} {verb} not measured yet: unknown is not a weakness, so take an assessment for {pronoun} '
                          'when you can.'},
    'hinglish': {'gap': '**Pehli priority:** {name}. Aapke skill-gap analysis mein iski priority 1 hai (sabse bada weighted gap).',
                 'assess': ('**Pehla step:** {names} ka assessment do. Yeh abhi measure nahi hua, isliye rank nahi ho sakta; '
                            'unknown level weakness nahi hai.'),
                 'unknown_too': ' {names} abhi measure nahi hua: unknown ka matlab weakness nahi hai, iska assessment '
                                'baad mein do.'},
    'hi': {'gap': '**पहली प्राथमिकता:** {name}। आपके skill-gap analysis में इसकी प्राथमिकता 1 है (सबसे बड़ा weighted अंतर)।',
           'assess': ('**पहला कदम:** {names} का assessment दीजिए। यह अभी मापा नहीं गया, इसलिए इसे rank नहीं किया जा सकता; '
                      'अज्ञात level कमज़ोरी नहीं है।'),
           'unknown_too': ' {names} अभी मापा नहीं गया: अज्ञात का मतलब कमज़ोरी नहीं है, इसका assessment बाद में दीजिए।'},
}


def first_priority(report):
    """(kind, skill names): the deterministic first priority of a ready report. ('gap', [rank-1 skill]) when a
    gap exists, ('assess', [unmeasured skills]) when only unmeasured skills block the answer, else None.
    25 Nov verification: the model listed Python and SQL together without choosing one, although the
    record ranked one of them first; unassessed JavaScript was described as a weakness."""
    if not report or report.get('status') != 'ready':
        return None
    skills = report.get('skills') or []
    gaps = sorted((s for s in skills if s['status'] == 'skill_gap'),
                  key=lambda s: (s.get('priority_rank') or 99, s['skill_name'].lower()))
    unknown = sorted((s['skill_name'] for s in skills if s['status'] in UNKNOWN), key=str.lower)
    if gaps:
        return 'gap', [gaps[0]['skill_name']], unknown
    if unknown:
        return 'assess', unknown, []
    return None


def _names(names, language):
    joiner = {'hinglish': ' aur ', 'hi': ' और '}.get(language, ' and ')
    return names[0] if len(names) == 1 else ', '.join(names[:-1]) + joiner + names[-1]


def first_priority_line(report, language='en'):
    found = first_priority(report)
    if not found:
        return None
    kind, names, unknown = found
    text = FIRST_TEXT.get(language) or FIRST_TEXT['en']
    plural = len(names if kind == 'assess' else unknown) > 1
    words = {'verb': 'They are' if plural else 'It is', 'pronoun': 'they' if plural else 'it'}
    if kind == 'assess':
        return text['assess'].format(names=_names(names, language), **words)
    line = text['gap'].format(name=names[0])
    if unknown:
        line += text['unknown_too'].format(names=_names(unknown, language), verb='are' if plural else 'is',
                                           pronoun='them' if plural else 'it')
    return line


FIRST_CLAIM = re.compile(r"\b(first|top|highest|most important|number one|main) (priority|focus|step)\b|\b(start|begin) "
                         r"(with|by)\b|\bfocus (on )?[^.,;]{0,40}\bfirst\b|\bfirst\b[^.,;]{0,12}\b(focus|learn|work|practi[cs]e)"
                         r"|\b(sabse )?pehle\b|\bpehli priority\b|सबसे पहले|पहले|पहली प्राथमिकता", re.IGNORECASE)
LATER = re.compile(r'\b(then|after|afterwards|next|later|second|baad|phir)\b|बाद|फिर', re.IGNORECASE)


def priority_checker(report):
    """Reject a sentence that names a different skill as the first priority than the deterministic ranking.
    The claimed skill is the one nearest the "first / start with / pehle" phrase; "assess X first" for an
    unmeasured skill is allowed only when no gap exists."""
    found = first_priority(report)
    if not found:
        return None
    kind, names, _ = found
    skills = [(s, _skill_pattern(s['skill_name'])) for s in report.get('skills') or []]

    def reject(sentence, parent=''):
        claim = FIRST_CLAIM.search(sentence)
        if not claim:
            return False
        named = [(s, m) for s, rx in skills for m in rx.finditer(sentence)]
        if not named:
            return False
        if kind == 'gap' and len({s['skill_name'] for s, _ in named}) > 1 and LATER.search(sentence):
            # "Start with SQL, then Python": the skill named before the "then" is the claimed first one.
            later = LATER.search(sentence).start()
            before = [(s, m) for s, m in named if m.start() < later]
            named = before or named
        middle = (claim.start() + claim.end()) / 2
        claimed = min(named, key=lambda item: abs((item[1].start() + item[1].end()) / 2 - middle))[0]
        if claimed['skill_name'] in names:
            return False
        if NEGATION.search(sentence[max(0, claim.start() - 25):claim.end()]):
            return False
        return True
    return reject


WEAK_LABEL = re.compile(r'\b(weak(ness|nesses|er)?|kamzor\w*)\b|कमज़ोर|कमजोर', re.IGNORECASE)
NOT_WEAK = re.compile(r"\b(not|isn't|is not|nahi|na)\b[^.]{0,20}\b(weak\w*|kamzor\w*)|weakness nahi|कमज़ोरी नहीं|कमजोरी नहीं",
                      re.IGNORECASE)


def unknown_weakness_checker(report):
    """Reject a sentence that files an unmeasured skill under weaknesses, even when it also says the level is
    unknown (live 25 Nov: "Weaknesses: JavaScript - level unknown"). The heading counts as context."""
    unknown = [(s, _skill_pattern(s['skill_name'])) for s in (report or {}).get('skills') or [] if s['status'] in UNKNOWN]
    if not unknown:
        return None

    def reject(sentence, parent=''):
        if not any(rx.search(sentence) for _, rx in unknown):
            return False
        context = sentence + ' ' + (parent or '')
        return bool(WEAK_LABEL.search(context)) and not NOT_WEAK.search(context)
    return reject


def summary_metadata(report):
    if not report:
        return None
    return {'status': report.get('status'),
            'skills': [{'skill': s['skill_name'], 'status': s['status'], 'measured_level': s['measured_level'],
                        'required_level': s['required_level'], 'gap': s['gap'], 'priority_rank': s.get('priority_rank')}
                       for s in _skills(report)]}


# ---------------------------------------------------------------------------
# Skill claims in the model's prose
# ---------------------------------------------------------------------------
NUMBER = r'(\d+(?:\.\d+)?)'
PAIR = re.compile(NUMBER + r'\s*(?:/|out of|of)\s*' + NUMBER, re.IGNORECASE)
LEVEL = re.compile(r'\blevels?\b[^.\d]{0,20}?' + NUMBER, re.IGNORECASE)
GAP_SIZE = re.compile(r'\bgap\b(?:\s+(?:of|is|size))?[:\s]+' + NUMBER, re.IGNORECASE)
RANK = re.compile(r'\b(?:priority|rank)\b[^.\d]{0,12}?' + NUMBER, re.IGNORECASE)
DERIVED = re.compile(r'\b(half|one[- ]third|a third|two[- ]thirds|quarter|twice|double|triple|three times|percent)\b|%',
                     re.IGNORECASE)
MEASURED_CLAIM = re.compile(r'\b(scor(e|ed|es|ing)|measured (at|as)|you (are|were|got|reached|achieved) (at )?level)\b',
                            re.IGNORECASE)
REPEAT_CLAIM = re.compile(r'\b(re-?assess\w*|re-?take|retak\w+|re-?test\w*|again|improved|previous|last time)\b', re.IGNORECASE)
# Goals and plans ("to meet the required level", "until you reach it") are not status claims.
ASPIRATION = re.compile(r'\b(to (meet|reach|achieve|become|master)|will (meet|reach|be)|until|toward|towards|in order to|'
                        r'help you|so (that )?you|aim|goal|plan)\b', re.IGNORECASE)
UNKNOWN_WORDS = re.compile(r"\b(unknown|not (yet |been )?(assessed|measured|tested)|no (usable |assessment )?evidence|"
                           r"not enough evidence|insufficient|unmeasured|haven't (yet )?(taken|assessed|been)|"
                           r'have not (yet )?(taken|assessed|been)|take an? \w* ?assessment|complete an? \w* ?assessment|'
                           r'assess (your|it|this|them)|measure (it|your|this|them))\b', re.IGNORECASE)
UNKNOWN_CLAIM = re.compile(r"\b(level is unknown|unknown level|proficiency is unknown|not (yet )?(been )?(assessed|measured)|"
                           r"no (usable |assessment )?evidence|never (been )?assessed|haven't (yet )?(been )?assessed)\b|"
                           r"\b(?:assess\w*|measur\w*|test\w*)\s+(?:abhi\s+)?nahi\b|"
                           r"\bnahi\s+(?:hua|kiya|ki|diya)\b[^.]{0,20}\bassessment\b|"
                           r"(?:आकलन|मापा|मापी|assessment|assess)\s+(?:अभी\s+)?नहीं",
                           re.IGNORECASE)
POSITIVE = re.compile(r'\b(requirement (is |has been )?met|meets? the (required|target|requirement)|already (meet|reached|at)|'
                      r'master(ed|y)|proficient|strong (in|at|skill)|strength|good at|solid|on track|exceed\w*)\b',
                      re.IGNORECASE)
GAP_CLAIM = re.compile(r'(?<!no )(?<!without )\b(gaps?(?! analysis)|below (the )?(required|target|level)|weak(ness|nesses|er)?|'
                       r'behind|lacking|need(s)? (to )?improv\w+|needs? work)\b', re.IGNORECASE)


# "Your Data Structures skill level is at 3 out of 5", "you are currently at level 2": a statement of
# the student's CURRENT level, which must equal the measured level (a target level is not a status).
CURRENT_LEVEL = re.compile(r"\b(?:your\s+(?P<span>[^.\n]{0,70}?)\blevel\s+(?:is|of|stands at|sits at)|"
                           r"you(?:'re| are)\s+(?:currently\s+|now\s+)?at)\s+(?:currently\s+)?(?:at\s+)?(?:level\s+)?"
                           r"(?P<level>\d)\b", re.IGNORECASE)
NOT_CURRENT = re.compile(r'\b(target|required|requirement|goal|desired|aim|needed|expected|next)\b', re.IGNORECASE)


def current_levels(sentence):
    """Levels the sentence states as the student's current level."""
    return {float(m.group('level')) for m in CURRENT_LEVEL.finditer(sentence)
            if not NOT_CURRENT.search(m.group('span') or '')}


def assessed_skills_report(career_recommendations):
    """A skill list for skill_checker built from the career recommendations given to general career
    answers: each skill's measured level (identical across careers) or unknown. Required levels
    differ per career, so they are omitted and no gap or rank is claimed."""
    skills = {}
    for rec in (career_recommendations or {}).get('recommendations') or []:
        for key in ('skills_meeting_requirements', 'skills_with_gaps', 'skills_with_insufficient_or_missing_evidence'):
            for item in rec.get(key) or []:
                known = skills.get(item['skill_name'])
                if known is None or (known['measured_level'] is None and item.get('measured_level') is not None):
                    measured = item.get('measured_level')
                    skills[item['skill_name']] = {
                        'skill_name': item['skill_name'], 'measured_level': measured, 'required_level': None,
                        'gap': None, 'priority_rank': None,
                        'status': 'assessed' if measured is not None else (item.get('status') or 'no_assessment_evidence')}
    return {'skills': list(skills.values())}


def _skill_pattern(name):
    return re.compile(r'(?<![\w+#])' + re.escape(name) + r'(?![\w+#])', re.IGNORECASE)


def _numbers(pattern, text):
    return {float(m.group(1)) for m in pattern.finditer(text)}


def record_pairs(facts):
    """(value, maximum) pairs the student record states: assessment scores, match scores and
    roadmap milestone counts."""
    facts = facts or {}
    pairs = set()
    for a in facts.get('completed_assessments') or []:
        if isinstance(a, dict) and a.get('score') is not None and a.get('max_score'):
            pairs.add((float(a['score']), float(a['max_score'])))
    for match in facts.get('career_matches') if isinstance(facts.get('career_matches'), list) else []:
        pairs.add((float(match['match_score_out_of_100']), 100.0))
    roadmap = facts.get('learning_roadmap')
    if isinstance(roadmap, dict):
        pairs.add((float(roadmap['completed_milestones']), float(roadmap['total_milestones'])))
    return pairs


def skill_checker(report, facts=None):
    """Return reject(sentence, parent) for sentences that misstate the skill-gap report."""
    skills = [(s, _skill_pattern(s['skill_name'])) for s in (report or {}).get('skills') or []]
    scores = record_pairs(facts)
    all_levels = {(float(v), 5.0) for s, _ in skills for v in (s['measured_level'], s['required_level']) if v is not None}

    def reject(sentence, parent):
        named = [s for s, rx in skills if rx.search(sentence)]
        about = named or [s for s, rx in skills if rx.search(parent)]
        if not about:
            # A score or count stated about the student must exist in the record.
            if re.search(r"\byou(r|'ve|'re)?\b", sentence, re.IGNORECASE):
                return any((float(a), float(b)) not in scores | all_levels for a, b in PAIR.findall(sentence))
            return False
        accommodates = bool(UNKNOWN_WORDS.search(sentence))
        stated = current_levels(sentence)
        if stated and len(named) == 1:
            # A current level for an unmeasured skill, or one that differs from the measured level.
            current = named[0]['measured_level']
            if current is None or float(current) not in stated:
                return True
        if all(s['measured_level'] is not None for s in about) and UNKNOWN_CLAIM.search(sentence):
            return True         # a measured skill described as unknown or never assessed
        for s in named:
            unknown = s['status'] in UNKNOWN
            if unknown and re.search(re.escape(s['skill_name']) + r'\W{0,4}(skills?\s+)?gaps?\b', sentence, re.IGNORECASE):
                return True     # "JavaScript Gap" heading for a skill that was never measured
            if unknown and s['status'] == 'no_assessment_evidence' and REPEAT_CLAIM.search(sentence) and not accommodates:
                return True     # "reassess JavaScript" although it was never assessed
            if unknown and not accommodates and (GAP_CLAIM.search(sentence) or POSITIVE.search(sentence)
                                                 or MEASURED_CLAIM.search(sentence)):
                return True     # an unmeasured skill described as a gap, a strength or a score
            if s['status'] == 'skill_gap' and len(named) == 1 and POSITIVE.search(sentence) \
                    and not ASPIRATION.search(sentence) \
                    and not NEGATION.search(sentence):
                return True
            if s['status'] == 'requirement_met' and len(named) == 1 and GAP_CLAIM.search(sentence) \
                    and not NEGATION.search(sentence):
                return True
        if DERIVED.search(sentence):
            return True         # arithmetic the record does not contain ("half of what is needed")
        measured = [s for s in about if s['measured_level'] is not None]
        levels = {float(v) for s in about for v in (s['measured_level'], s['required_level']) if v is not None}
        pairs = {(lvl, 5.0) for lvl in levels} | scores
        if re.search(r'\bscor', sentence, re.IGNORECASE):
            pairs = scores      # a level is not an assessment score
        # A goal ("aim to reach at least level 3 of 5") is not a claim about the student's record.
        goal = bool(ASPIRATION.search(sentence)) and not stated and not re.search(r'\bscor', sentence, re.IGNORECASE)
        for x, y in ((float(a), float(b)) for a, b in PAIR.findall(sentence)):
            if (x, y) not in pairs and not goal:
                return True
        if not _numbers(LEVEL, sentence) <= levels and not goal:
            return True
        if not _numbers(GAP_SIZE, sentence) <= {float(s['gap']) for s in about if s['gap'] is not None}:
            return True
        if not _numbers(RANK, sentence) <= {float(s['priority_rank']) for s in about if s.get('priority_rank')}:
            return True
        # Sub-bullets like "Measured Level: 3" under a skill item.
        field = re.match(r'\s*\**\s*(measured|current|required|target)\s+level\**\s*:\**\s*' + NUMBER, sentence, re.IGNORECASE)
        if field:
            key = 'measured_level' if field.group(1).lower() in ('measured', 'current') else 'required_level'
            if float(field.group(2)) not in {float(s[key]) for s in about if s[key] is not None}:
                return True
        if not measured and re.search(r'\b(measured|current) level\b[^.]{0,6}\d', sentence, re.IGNORECASE):
            return True
        return False
    return reject


# ---------------------------------------------------------------------------
# Profile claims
# ---------------------------------------------------------------------------
LEVEL_WORDS = {'beginner': {'beginner', 'novice', 'fresher', 'new', 'entry'},
               'novice': {'beginner', 'novice', 'fresher', 'new', 'entry'},
               'intermediate': {'intermediate'},
               'advanced': {'advanced', 'expert', 'experienced', 'senior'},
               'expert': {'advanced', 'expert', 'experienced', 'senior'},
               'experienced': {'advanced', 'expert', 'experienced', 'senior', 'intermediate'},
               'junior': {'junior', 'beginner', 'fresher', 'entry'}, 'senior': {'senior', 'advanced', 'expert'}}
EXPERIENCE = re.compile(r"\b(?:you(?:'re| are)\s+(?:still\s+|just\s+|currently\s+|already\s+)?(?:an?\s+)?|as an?\s+|"
                        r'your (?:experience )?level is\s+(?:an?\s+)?)(?:complete\s+|absolute\s+|total\s+)?'
                        r'(beginner|novice|intermediate|advanced|expert|experienced|junior|senior)\b', re.IGNORECASE)
ORDINAL = {'first': '1', 'second': '2', 'third': '3', 'fourth': '4', 'fifth': '5', '1st': '1', '2nd': '2', '3rd': '3',
           '4th': '4', '5th': '5'}
YEAR = re.compile(r'\b(first|second|third|fourth|fifth|final|1st|2nd|3rd|4th|5th)[- ]year\b', re.IGNORECASE)
STUDENT_OF = re.compile(r"\b(?:[Aa]s an?|[Yy]ou(?:'re| are)(?: an?)?)\s+((?:[A-Z][\w+#.-]*\s+){1,5})(?:student|major|graduate|undergraduate)\b")
HOURS = re.compile(r"\byou(?:'ve| have| spend| study| can (?:spend|dedicate|study|commit)| plan to (?:spend|study)|r)\b[^.]{0,30}?"
                   r'\b' + NUMBER + r'\s*(?:hours?|hrs?)\b', re.IGNORECASE)
TARGET = re.compile(r"\b(?:[Yy]our (?:target|chosen|desired|goal) (?:career|role|job)(?: goal)? (?:is|of|as)|"
                    r"[Yy]ou(?:'re| are)? (?:want(?:ing)?|aim(?:ing)?|plan(?:ning)?|hop(?:e|ing)) to (?:become|be|work as))\s+(?:an?\s+)?"
                    r'((?:[A-Z][\w+#/.-]*\s*){1,4})')
STYLE = re.compile(r"\byou prefer\s+((?:[\w-]+\s*){1,3})", re.IGNORECASE)


def profile_checker(facts, question):
    """Return reject(sentence, parent) for sentences stating profile details the record lacks."""
    profile = {k: _norm(v) for k, v in ((facts or {}).get('profile') or {}).items()}
    experience = profile.get('Self-reported experience level', '')
    year = profile.get('Current year of study', '')
    known_text = ' '.join(profile.values()) + ' ' + _norm(question)
    question_text = _norm(question)

    def grounded(phrase):
        phrase = _norm(phrase).strip(' .,')
        return bool(phrase) and phrase in known_text

    def reject(sentence, parent):
        for m in EXPERIENCE.finditer(sentence):
            word = m.group(1).lower()
            if word in question_text:
                continue
            if not experience or not (LEVEL_WORDS.get(word, {word}) & set(re.findall(r'[a-z]+', experience))):
                return True
        for m in YEAR.finditer(sentence):
            if not re.search(r"\byou(r|'re)?\b", sentence, re.IGNORECASE):
                continue
            word = m.group(1).lower()
            if word in question_text:
                continue
            digit = ORDINAL.get(word)
            if not year or (digit and digit not in year and word not in year) or (word == 'final' and 'final' not in year):
                return True
        for m in STUDENT_OF.finditer(sentence):
            if not grounded(m.group(1)) and not YEAR.fullmatch(m.group(1).strip()):
                return True
        for m in HOURS.finditer(sentence):
            if float(m.group(1)) != float(profile.get('Weekly learning hours') or -1) and m.group(1) not in question_text:
                return True
        for m in TARGET.finditer(sentence):
            if not grounded(m.group(1)):
                return True
        for m in STYLE.finditer(sentence):
            words = [w for w in re.findall(r'[a-z]+', m.group(1).lower()) if w not in ('to', 'a', 'the', 'learning', 'and')]
            if words and not any(w in known_text for w in words):
                return True
        return False
    return reject


# ---------------------------------------------------------------------------
# Catalog claims
# ---------------------------------------------------------------------------
_CATALOG = (r"(trialshopy|the (trialshopy )?catalog(ue)?|our (platform|catalog(ue)?|courses?|resources?)|this platform|"
            r"the platform)")
# A catalog mention followed closely by an offering verb, "available on/in <catalog>", or
# "<catalog>'s course". A mention alone ("practise toward the catalog level 4 ... you have made
# progress") is not a claim about catalog content.
CATALOG_CLAIM = re.compile(
    r'\b' + _CATALOG + r"\b(?:'s)?\W+(?:\w+\W+){0,3}?(offers?|offering|has|have|provides?|includes?|features?|lists?|"
    r'contains?|hosts?)\b'
    r'|\bavailable (on|in|from|through) ' + _CATALOG + r'\b'
    r'|\b' + _CATALOG + r"(?:'s)? (\w+ ){0,2}(courses?|tutorials?|modules?|programs?)\b", re.IGNORECASE)
CATALOG_NEGATION = re.compile(r"\b(no|not|n't|doesn't|does not|don't|isn't|none|without|lacks?|unable)\b|n't\b", re.IGNORECASE)
CITED = re.compile(r'\[S\d+\]')
TITLE_STOP = {'learning', 'resource', 'career', 'path', 'the', 'a', 'an', 'of', 'to', 'and', 'for', 'with', 'on', 'in'}


def _title_terms(title):
    return {w for w in re.findall(r'[a-z0-9+#]+', title.lower()) if w not in TITLE_STOP and len(w) > 2}


def catalog_checker(titles):
    """Return reject(sentence, parent) for catalog claims that no source or recommendation supports.

    `titles` are the retrieved source titles and the student's recommended resources and roadmap
    resources. A catalog sentence is supported by a validated [S#] marker or by naming one of them.
    """
    known = [_title_terms(t) for t in titles if t]
    known = [t for t in known if t]

    def reject(sentence, parent):
        if not CATALOG_CLAIM.search(sentence) or CATALOG_NEGATION.search(sentence):
            return False
        if CITED.search(sentence):
            return False
        words = set(re.findall(r'[a-z0-9+#]+', sentence.lower()))
        return not any(len(t & words) >= max(1, round(len(t) * 0.6)) for t in known)
    return reject


# A titled work attributed to an author: "Fluent Python" by Luciano Ramalho, *Clean Code* by ...
ATTRIBUTION = re.compile(r'(?:"[^"\n]{3,120}"|“[^”\n]{3,120}”|\*{1,2}[^*\n]{3,120}\*{1,2}|_[^_\n]{3,120}_)'
                         r"\s*,?\s+by\s+(?P<author>(?:[A-Z][\w.'-]*\.?\s*){1,4})")


def attribution_checker(sources):
    """reject(sentence, parent) for book/course titles attributed to named authors that no retrieved
    source supports. Small models confidently pair real titles with the wrong author."""
    corpus = ' '.join(f"{s['title']} {s['text']}" for s in sources).lower()

    def reject(sentence, parent):
        for match in ATTRIBUTION.finditer(sentence):
            surnames = [w for w in re.findall(r"[A-Z][\w'-]+", match.group('author')) if len(w) > 2]
            if not surnames or not all(name.lower() in corpus for name in surnames):
                return True
        return False
    return reject


def catalog_titles(facts, sources):
    titles = [s['title'] for s in sources]
    facts = facts or {}
    if isinstance(facts.get('recommended_resources'), list):
        titles += [r['title'] for r in facts['recommended_resources']]
    roadmap = facts.get('learning_roadmap')
    if isinstance(roadmap, dict):
        titles += [t for ms in roadmap.get('next_milestones', []) for t in ms.get('resources', [])]
        titles += [ms['title'] for ms in roadmap.get('next_milestones', [])]
    return titles


# ---------------------------------------------------------------------------
# Internal labels
# ---------------------------------------------------------------------------
def scrub_internal_labels(text):
    """Replace prompt section names the model sometimes repeats to the student."""
    text = re.sub(r'\b(?:the |your )?STUDENT RECORD\b', 'your Trialshopy record', text)
    text = re.sub(r'\b(?:the )?TRUSTED SOURCES\b', 'the Trialshopy sources', text)
    return re.sub(r'\b(?:the )?QUESTION TYPE\b:?\s*', '', text)


# ---------------------------------------------------------------------------
# Academic records: deterministic notice and numeric grounding
# ---------------------------------------------------------------------------
ACADEMIC_PERCENT = re.compile(r'(\d{1,3}(?:\.\d+)?)\s?%')
ACADEMIC_WORDS = re.compile(r'\b(marks?|scores?|scored|grades?|attendance|percent(age)?|subjects?|average|'
                            r'(your|overall|academic) (performance|results?))\b|अंक|उपस्थिति|प्रतिशत|प्रदर्शन',
                            re.IGNORECASE)
RULE_NUMBERS = {50.0, 75.0, 100.0}
NOTICES = {
    'en': {'consent': '**Academic records:** you have not allowed Trialshopy to use your academic records, so I cannot '
                      'see your marks or attendance. You can allow this on the Academic overview page.',
           'none': '**Academic records:** no academic records from your institution are available in Trialshopy yet. '
                   'Nothing is assumed or scored as zero.',
           'synthetic': '**Academic records:** the records below are SYNTHETIC demonstration data, not real '
                        'institutional marks.'},
    'hi': {'consent': '**शैक्षणिक रिकॉर्ड:** आपने Trialshopy को अपने शैक्षणिक रिकॉर्ड उपयोग करने की अनुमति नहीं दी है, '
                      'इसलिए मैं आपके अंक या उपस्थिति नहीं देख सकता। आप Academic overview पेज पर अनुमति दे सकते हैं।',
           'none': '**शैक्षणिक रिकॉर्ड:** Trialshopy में अभी आपके संस्थान से कोई शैक्षणिक रिकॉर्ड उपलब्ध नहीं है। '
                   'कुछ भी मान कर नहीं चला गया है और शून्य नहीं गिना गया है।',
           'synthetic': '**शैक्षणिक रिकॉर्ड:** ये रिकॉर्ड SYNTHETIC (डेमो) डेटा हैं, वास्तविक संस्थागत अंक नहीं।'},
}


def academic_state(facts):
    records = (facts or {}).get('academic_records')
    if isinstance(records, dict):
        return 'synthetic' if 'synthetic' in str(records.get('Data source', '')).lower() else 'available'
    if isinstance(records, str) and 'not allowed' in records:
        return 'consent'
    return 'none'


def academic_notice(facts, language=None):
    """Fixed lead text for academic questions; None when real records are available."""
    state = academic_state(facts)
    return NOTICES.get(language if language in NOTICES else 'en', NOTICES['en']).get(state)


def academic_checker(facts):
    """Reject sentences that quote academic percentages absent from the computed facts.

    The model may round a stored value (44.6 -> 45) and may quote the published thresholds.
    Without records, any sentence pairing a percentage with marks/attendance wording is removed.
    """
    records = (facts or {}).get('academic_records')
    allowed = set()
    if isinstance(records, dict):
        allowed = {float(n) for line in records.get('Subjects', []) for n in ACADEMIC_PERCENT.findall(line)}

    def reject(sentence, parent):
        numbers = [float(n) for n in ACADEMIC_PERCENT.findall(sentence)]
        if not numbers or not ACADEMIC_WORDS.search(sentence):
            return False
        return any(n not in RULE_NUMBERS and all(abs(n - a) > 0.6 for a in allowed) for n in numbers)
    return reject


ACADEMIC_HEADINGS = {'en': '**Your academic record (calculated by Trialshopy, not by the AI):**',
                     'hi': '**आपका शैक्षणिक रिकॉर्ड (Trialshopy द्वारा गणना, AI द्वारा नहीं):**'}


SUBJECT_LINE = re.compile(
    r'^(?P<name>.+?) \((?P<code>[^()]+)\): (?:(?P<percent>\d+(?:\.\d+)?)% \(marks-weighted\)|no marks recorded \(not zero\))'
    r' over (?P<count>\d+) assessments, status (?P<status>[a-z ]+?), trend (?P<trend>[a-z ]+?)'
    r'(?:, attendance (?P<attendance>\d+(?:\.\d+)?)%)?$')
STATUS_HI = {'strength': 'मज़बूत पक्ष', 'on track': 'ठीक चल रहा है', 'needs attention': 'ध्यान देने की ज़रूरत',
             'insufficient evidence': 'पर्याप्त आकलन नहीं', 'no assessment records': 'कोई अंक दर्ज नहीं'}
TREND_HI = {'stable': 'स्थिर', 'improving': 'सुधार', 'declining': 'गिरावट', 'insufficient evidence': 'रुझान के लिए पर्याप्त डेटा नहीं'}


def academic_subjects(facts):
    """Parse the computed per-subject lines from mentor_facts back into fields (no new facts are created)."""
    records = (facts or {}).get('academic_records')
    if not isinstance(records, dict):
        return []
    subjects = []
    for line in records.get('Subjects') or []:
        m = SUBJECT_LINE.match(line)
        if m:
            subjects.append(dict(name=m['name'], code=m['code'], percent=float(m['percent']) if m['percent'] else None,
                                 count=int(m['count']), status=m['status'], trend=m['trend'],
                                 attendance=float(m['attendance']) if m['attendance'] else None, line=line))
    return subjects


def _hindi_line(s):
    """The same computed facts with Hindi labels; subject names and codes stay exactly as recorded."""
    score = f"{s['percent']}% (अंक-भारित)" if s['percent'] is not None else 'कोई अंक दर्ज नहीं (शून्य नहीं)'
    text = (f"{s['name']} ({s['code']}): {score}, {s['count']} आकलन, स्थिति: {STATUS_HI.get(s['status'], s['status'])}, "
            f"रुझान: {TREND_HI.get(s['trend'], s['trend'])}")
    return text + (f", उपस्थिति {s['attendance']}%" if s['attendance'] is not None else '')


def _pct(value):
    return f'{value}%' if value is not None else 'no marks'


def academic_focus(facts, language=None):
    """Deterministic answer to "which subject needs attention": the subjects the analytics flagged."""
    subjects = academic_subjects(facts)
    if not subjects:
        return None
    flagged = sorted((s for s in subjects if s['status'] == 'needs attention'), key=lambda s: s['percent'] or 0)
    unscored = [s for s in subjects if s['percent'] is None]
    if language == 'hi':
        if flagged:
            text = ('**Trialshopy के नियमों के अनुसार इन विषयों पर ध्यान देने की ज़रूरत है:** '
                    + ', '.join(f"{s['name']} ({_pct(s['percent'])})" for s in flagged) + '।')
        else:
            text = '**Trialshopy के नियमों के अनुसार अभी किसी विषय पर विशेष ध्यान देने का संकेत नहीं है।**'
        if unscored:
            text += ' इन विषयों के अंक अभी दर्ज नहीं हैं: ' + ', '.join(s['name'] for s in unscored) + '।'
        return text
    if flagged:
        text = ("**Subjects that need attention under Trialshopy's rules:** "
                + ', '.join(f"{s['name']} ({_pct(s['percent'])}, trend {s['trend']})" for s in flagged) + '.')
    else:
        text = "**No subject is flagged as needing attention under Trialshopy's rules.**"
    if unscored:
        text += ' No marks are recorded yet for: ' + ', '.join(s['name'] for s in unscored) + '.'
    return text


def academic_summary(facts, language=None, premise=None):
    """Notice, the deterministic per-subject facts, the flagged subjects and any premise check, so the
    record shown never depends on the model."""
    notice = academic_notice(facts, language)
    records = (facts or {}).get('academic_records')
    check = premise_text(premise, language) if premise else None
    if not isinstance(records, dict) or not records.get('Subjects'):
        return '\n\n'.join(part for part in (notice, check) if part) or None
    heading = ACADEMIC_HEADINGS.get(language if language in ACADEMIC_HEADINGS else 'en')
    parsed = {s['line']: s for s in academic_subjects(facts)}
    rows = [(_hindi_line(parsed[line]) if language == 'hi' and line in parsed else line) for line in records['Subjects']]
    lines = '\n'.join(f'- {row}' for row in rows)
    return '\n\n'.join(part for part in (notice, heading + '\n' + lines, academic_focus(facts, language), check) if part)


# ---------------------------------------------------------------------------
# Student statements about their own academic performance (premise checks)
# ---------------------------------------------------------------------------
# The student's own description of their performance is self-reported. When verified records are
# available it is compared with them deterministically; a contradicted statement is corrected by the
# application, the model is told not to adopt it, and sentences that adopt it anyway are removed.
_REST = r'(?P<rest>[^.?!;\n]{1,80})'
_ADV = r'(?:really |totally |so |very |completely |kind of |basically |literally )?'
CLAIMS_EN = [
    ('fail', re.compile(r"\b(?:i\s*(?:am|'m)|im|i've been|i have been)\s+" + _ADV
                        + r'(?P<phrase>failing|flunking|going to fail|about to fail|close to failing)\b(?: in)?' + _REST,
                        re.IGNORECASE)),
    ('fail', re.compile(r'\bi\s+(?P<phrase>failed|keep failing|will fail|might fail|am going to fail)\b(?: in)?' + _REST,
                        re.IGNORECASE)),
    ('weak', re.compile(r"\b(?:i\s*(?:am|'m)|im|i've been|i have been)\s+" + _ADV
                        + r'(?P<phrase>weak|bad|terrible|poor|hopeless|struggling|behind|the worst)\s+(?:in|at|with)\b' + _REST,
                        re.IGNORECASE)),
    ('weak', re.compile(r'\bmy (?P<rest>[^.?!;\n]{1,60}?) (?:marks?|grades?|scores?|results?|performance) (?:are|is|have been)\s+'
                        + _ADV + r'(?P<phrase>bad|low|poor|terrible|awful|very low)\b', re.IGNORECASE)),
    ('strong', re.compile(r"\b(?:i\s*(?:am|'m)|im)\s+" + _ADV
                          + r'(?P<phrase>topping|acing|excellent|great|strong|good|the best|doing (?:great|well))\s*(?:in|at)\b'
                          + _REST, re.IGNORECASE)),
    ('strong', re.compile(r"\b(?:i\s*(?:am|'m)|im)\s+" + _ADV + r'(?P<phrase>topping|acing)\b' + _REST, re.IGNORECASE)),
    ('strong', re.compile(r'\b(?P<rest>[^.?!;\n]{1,60}?) is my (?P<phrase>strongest|best) (?:subject|course|paper)\b',
                          re.IGNORECASE)),
]
CLAIMS_HI = [
    ('fail', re.compile(r'(?P<rest>[^।.?!,;\n]{1,60}?)\s*में\s*(?:मैं\s*)?(?:बहुत\s*)?(?P<phrase>फेल|फ़ेल)')),
    ('weak', re.compile(r'(?P<rest>[^।.?!,;\n]{1,60}?)\s*में\s*(?:मैं\s*)?(?:बहुत\s*)?(?P<phrase>कमजोर|कमज़ोर|खराब|ख़राब|पीछे)')),
    ('strong', re.compile(r'(?P<rest>[^।.?!,;\n]{1,60}?)\s*में\s*(?:मैं\s*)?(?:बहुत\s*)?(?P<phrase>अच्छा|अच्छी|मजबूत|मज़बूत|टॉप)')),
]
_CONNECTORS = {'and', 'of', 'the', 'for', 'in', 'to', 'with', '&'}
_GENERIC = _CONNECTORS | {'introduction', 'principles', 'fundamentals', 'systems', 'system', 'management', 'engineering',
                          'computer', 'science', 'data', 'advanced', 'basic', 'applied', 'laboratory', 'theory', 'structures',
                          'programming', 'design', 'analysis'}


def subject_aliases(name, code):
    """Ways a student may name a recorded subject: full name, code, acronym (DSA, DBMS, OS) and
    distinctive words ("networks", "maths")."""
    words = re.findall(r'[A-Za-z]+', name)
    significant = [w for w in words if w.lower() not in _CONNECTORS]
    aliases = {name.lower(), code.lower()}
    for acronym in (''.join(w[0] for w in significant),
                    ''.join('db' if w.lower().startswith('database') else w[0] for w in significant)):
        if len(acronym) >= 2:
            aliases.add(acronym.lower())
    for w in significant:
        lowered = w.lower()
        if lowered not in _GENERIC and len(lowered) >= 5:
            aliases.add(lowered[:-1] if lowered.endswith('s') else lowered)
        if lowered.startswith('math'):
            aliases.update({'math', 'maths', 'mathematics'})
    return aliases


def _mentions(text, aliases):
    lowered = text.lower()
    return any(re.search(r'(?<![a-z0-9])' + re.escape(a) + r'(?:s|es)?(?![a-z0-9])', lowered) for a in aliases)


def premise_claims(question):
    """Statements the student makes about their own performance: [(kind, phrase, text naming the subject)]."""
    text = ' '.join((question or '').split())
    found = []
    for kind, pattern in CLAIMS_EN + CLAIMS_HI:
        for m in pattern.finditer(text):
            found.append((kind, m.group('phrase').lower(), m.group('rest').strip()))
    return found


def check_premises(question, facts):
    """Compare the student's statements with the computed academic record.

    Returns None when the question makes no such statement, otherwise a dict with the academic state and
    one entry per statement: verdict contradicted | consistent | partly | no_marks | unmatched | unverifiable.
    """
    claims = premise_claims(question)
    if not claims:
        return None
    state = academic_state(facts)
    subjects = academic_subjects(facts)
    results = []
    for kind, phrase, rest in claims:
        if state in ('consent', 'none') or not subjects:
            results.append(dict(kind=kind, phrase=phrase, subject=None, verdict='unverifiable', said=rest))
            continue
        matched = [s for s in subjects if _mentions(rest, subject_aliases(s['name'], s['code']))]
        if not matched:
            if kind != 'strong':    # "I'm good at explaining" is not a claim about a subject
                results.append(dict(kind=kind, phrase=phrase, subject=None, verdict='unmatched', said=rest))
            continue
        for s in matched:
            if s['percent'] is None:
                verdict = 'no_marks'
            elif kind == 'fail':
                verdict = ('consistent' if s['percent'] < 50 else
                           'partly' if s['status'] == 'needs attention' else 'contradicted')
            elif kind == 'weak':
                verdict = ('consistent' if s['status'] == 'needs attention' else
                           'contradicted' if s['status'] == 'strength' else 'partly')
            else:
                verdict = ('consistent' if s['status'] == 'strength' else
                           'contradicted' if s['status'] == 'needs attention' else 'partly')
            results.append(dict(kind=kind, phrase=phrase, subject=s, verdict=verdict, said=rest))
    return dict(state=state, claims=results)


def premise_matches_records(premise):
    return bool(premise) and any(c['subject'] for c in premise['claims'])


_CLAIM_EN = {'fail': 'failing', 'weak': 'weak in', 'strong': 'strong in'}
_CLAIM_HI = {'fail': 'फेल हो रहे हैं', 'weak': 'कमज़ोर हैं', 'strong': 'मज़बूत हैं'}


def _premise_line_en(c):
    s = c['subject']
    claim = _CLAIM_EN[c['kind']]
    if c['verdict'] == 'unverifiable':
        return ('You described your performance, but I cannot check it because no academic records are available to me. '
                "I'll treat it as your own (self-reported) description.")
    if c['verdict'] == 'unmatched':
        return (f'I could not match "{c["said"][:60]}" to any subject in your academic records, so I cannot confirm it. '
                'I will not guess marks for it.')
    record = (f"{s['name']} is at {s['percent']}% (marks-weighted, {s['count']} assessments), status {s['status']}, "
              f"trend {s['trend']}")
    if c['verdict'] == 'no_marks':
        return f"You said you are {claim} {s['name']}, but no marks are recorded for it yet, so I cannot confirm or rule this out."
    if c['verdict'] == 'consistent':
        return f"Your record agrees: {record}."
    if c['verdict'] == 'partly':
        return (f"Your record only partly matches what you said: {record}. "
                + ('It is above the 50% attention threshold, but it is flagged for attention.' if c['kind'] == 'fail' else
                   'It is not flagged either way.' if s['status'] == 'on track' else ''))
    if c['kind'] == 'strong':
        return f"Your record does not support this: {record}."
    return (f"Your record does not show that you are {claim} {s['name']}: {record}. If you feel you are struggling, that "
            'still matters - a recent result may not be in the record yet, so mention it to your faculty mentor.')


def _premise_line_hi(c):
    s = c['subject']
    if c['verdict'] == 'unverifiable':
        return 'आपने अपने प्रदर्शन के बारे में बताया, लेकिन मेरे पास कोई शैक्षणिक रिकॉर्ड नहीं है, इसलिए मैं इसकी पुष्टि नहीं कर सकता। इसे आपकी अपनी (स्व-घोषित) जानकारी माना जाएगा।'
    if c['verdict'] == 'unmatched':
        return 'आपने जिस विषय का ज़िक्र किया, वह आपके शैक्षणिक रिकॉर्ड के किसी विषय से मेल नहीं खाता, इसलिए मैं इसकी पुष्टि नहीं कर सकता।'
    record = (f"{s['name']}: {s['percent']}% ({s['count']} आकलन), स्थिति: {STATUS_HI.get(s['status'], s['status'])}, "
              f"रुझान: {TREND_HI.get(s['trend'], s['trend'])}")
    if c['verdict'] == 'no_marks':
        return f"{s['name']} के अंक अभी दर्ज नहीं हैं, इसलिए मैं इसकी पुष्टि नहीं कर सकता।"
    if c['verdict'] == 'consistent':
        return f'आपका रिकॉर्ड इससे सहमत है: {record}।'
    if c['verdict'] == 'partly':
        return f'आपका रिकॉर्ड आपकी बात से आंशिक रूप से मेल खाता है: {record}।'
    return (f"आपका रिकॉर्ड यह नहीं दिखाता कि आप {s['name']} में {_CLAIM_HI[c['kind']]}: {record}।"
            + ('' if c['kind'] == 'strong' else ' अगर हाल का कोई परिणाम रिकॉर्ड में नहीं है, तो अपने faculty mentor को बताएँ।'))


def premise_text(premise, language=None):
    if not premise or not premise['claims']:
        return None
    if language == 'hi':
        return '**आपकी बात की जाँच:** ' + ' '.join(dict.fromkeys(_premise_line_hi(c) for c in premise['claims']))
    return '**Checking what you said against your record:** ' + ' '.join(
        dict.fromkeys(_premise_line_en(c) for c in premise['claims']))


def premise_prompt(premise):
    """Instruction for the model; only the verdicts, never new numbers."""
    if not premise:
        return None
    notes = []
    for c in premise['claims']:
        if c['verdict'] == 'contradicted':
            claim = {'fail': 'is failing', 'weak': 'is weak in', 'strong': 'is strong in'}[c['kind']]
            notes.append(f"The student says they {claim} {c['subject']['name']}. The verified record CONTRADICTS this "
                         f"(status {c['subject']['status']}). Do not agree with or repeat the claim. Acknowledge the "
                         'worry kindly, base advice on what the record shows, and suggest checking whether a recent '
                         'result is missing.')
        elif c['verdict'] in ('unverifiable', 'unmatched', 'no_marks'):
            notes.append('The student describes their own performance, but the record cannot confirm it. Treat it as '
                         'self-reported: do not state it as fact and do not invent marks.')
    if not notes:
        return None
    return 'PREMISE CHECK (the application already showed the student this check above your reply)\n' + '\n'.join(notes)


FAIL_WORDS = re.compile(r'\b(fail\w*|flunk\w*)\b|फेल|फ़ेल', re.IGNORECASE)
WEAK_WORDS = re.compile(r'\b(weak(ness|nesses)?|poor (performance|grades?|marks)|bad (grades?|marks)|low (grades?|marks))\b'
                        r'|कमजोर|कमज़ोर', re.IGNORECASE)
STRONG_WORDS = re.compile(r'\b(strongest|excellent|topping|acing|great at|strength|doing (very )?well)\b', re.IGNORECASE)
HEDGE = re.compile(r"\b(said|say|mention\w*|feel\w*|felt|worr\w*|concern\w*|think|thought|believe|record|not|n't|no longer|"
                   r'although|however|even if|whether|avoid|prevent|instead|rather)\b|n\'t\b|रिकॉर्ड|नहीं', re.IGNORECASE)


def premise_checker(premise):
    """Reject model sentences that adopt a contradicted statement ("address your failing grade in DSA")."""
    contradicted = [c for c in (premise or {}).get('claims', []) if c['verdict'] == 'contradicted']

    def reject(sentence, parent):
        for c in contradicted:
            aliases = subject_aliases(c['subject']['name'], c['subject']['code'])
            words = {'fail': FAIL_WORDS, 'weak': WEAK_WORDS, 'strong': STRONG_WORDS}[c['kind']]
            if c['kind'] == 'fail' and WEAK_WORDS.search(sentence):
                words = re.compile(FAIL_WORDS.pattern + '|' + WEAK_WORDS.pattern, re.IGNORECASE)
            if not words.search(sentence) or HEDGE.search(sentence):
                continue
            about = _mentions(sentence, aliases) or (_mentions(parent, aliases) and
                                                     re.search(r"\byou(r|'re)?\b|आप", sentence, re.IGNORECASE))
            if about or len(contradicted) == 1 and re.search(r"\byour (failing|weak|poor|low)\b", sentence, re.IGNORECASE):
                return True
        return False
    return reject


PROFILE_SENTENCE = re.compile(r'\bprofile\b|प्रोफ़ाइल|प्रोफाइल', re.IGNORECASE)


def academic_scope_checker(facts):
    """Without usable academic records, remove model sentences that blame a missing profile or
    assessments for missing marks (the fixed notice already gives the real reason)."""
    state = academic_state(facts)

    def reject(sentence, parent):
        return state in ('consent', 'none') and bool(PROFILE_SENTENCE.search(sentence))
    return reject


HINDI_SUBJECT = re.compile(r'विषय')
HINDI_GENERIC_SUBJECT = re.compile(r'(?:^|\s)(इन|इस|उन|उस|सभी|हर|अपने|अपनी|किसी|कौन|किस|दोनों|दूसरे|अन्य|ये|यह|वे|कमज़ोर|कमजोर)\s+(\S+\s+)?विषय')


def hindi_subject_checker(facts):
    """Hindi answers: a sentence that talks about a specific subject must name a recorded subject.

    The 3B model sometimes transliterates or invents subject names ("डिस्क्यूजन और डिजाइन विषय"). Sentences
    that say "विषय" (subject) without naming a recorded subject (by its English name, code or acronym) and
    without a generic reference ("इन विषयों", "किसी विषय") are removed.
    """
    subjects = academic_subjects(facts)
    aliases = [subject_aliases(s['name'], s['code']) for s in subjects]

    def reject(sentence, parent):
        if not subjects or not HINDI_SUBJECT.search(sentence) or HINDI_GENERIC_SUBJECT.search(sentence):
            return False
        return not any(_mentions(sentence, a) for a in aliases)
    return reject
