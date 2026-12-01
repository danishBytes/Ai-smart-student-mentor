"""Checks for teaching defects observed in Hindi/Hinglish answers (25 Nov 2026 verification, item 2).

Observed in stored answers that passed the heuristic suites:
- "for loop ... loop hota hai": a circular definition that explains nothing.
- recursion defined as "recording functions in a registry": the core idea (a function calling itself) missing.
- `range(3)` explained as values ending at 3 (the real values are 0, 1, 2).
- a Hinglish practice request answered in English, published without telling the learner.

What this module does
- range_checker: removes a sentence that says `range(N)` reaches N, and the service adds the verified fact.
- problems(): a circular first sentence or a missing core idea is a quality problem (one rewrite).
- core_note(): when the core idea is still missing after the rewrite, a short verified definition is
  added in the learner's language (never a silent pass).
- language_note(): discloses that the requested language could not be produced.

Limits: these are narrow pattern checks for named beginner concepts. They do not judge grammar,
naturalness or general factual accuracy, and they do not replace a Hindi-speaking teacher's review.
"""
import re

PROSE = re.compile(r'```.*?```|`[^`\n]*`', re.S)


def _prose(text):
    return PROSE.sub(' ', text or '')


# ---------------------------------------------------------------------------
# range(N) end claims
# ---------------------------------------------------------------------------
RANGE_CALL = re.compile(r'range\(\s*(?:(-?\d+)\s*,\s*)?(-?\d+)\s*\)')


def _range_claim(sentence, start, stop):
    n = re.escape(str(stop))
    excluded = re.compile(
        rf'{n}\s*(se pehle|से पहले|tak nahi|तक नहीं|shamil nahi|include nahi|शामिल नहीं|is not included|is excluded|'
        rf'not included|excluded)|(before|less than|below|excluding|except)\s+{n}\b|{n}\s*-\s*1|\b{int(stop) - 1}\s*(tak|तक)\b'
        rf'|\bup to but not\b|stops? before', re.I)
    if excluded.search(sentence):
        return False
    inclusive = re.compile(
        rf'(?<![\d.]){n}\s*(tak|तक)(?!\s*(nahi|नहीं))|(up ?to|till|until|through|ends? (at|with)|khatam)\s+{n}(?!\d|\.\d)'
        rf'(?!\s*(times|baar|बार))|(?<![\d.])\b{start}\s*(se|से|to)\s*{n}(?!\d|\.\d)(?!\s*(times|baar|बार))', re.I)
    if inclusive.search(sentence):
        return True
    # An explicit value list that ends with N: "0, 1, 2, 3" for range(3).
    if not 0 <= int(stop) - int(start) <= 12:
        return False
    values = ', '.join(str(v) for v in range(int(start), int(stop) + 1))
    return bool(re.search(rf'(?<![\d,] ){re.escape(values)}(?![\d])', sentence))


def range_checker(found):
    """Validator: reject a prose sentence that says range(N) includes N; collects (start, stop) pairs."""
    def reject(sentence, parent=''):
        bad = False
        for match in RANGE_CALL.finditer(sentence):
            start, stop = int(match.group(1) or 0), int(match.group(2))
            rest = sentence[:match.start()] + ' ' + sentence[match.end():]
            if stop > start and _range_claim(rest, start, stop):
                if (start, stop) not in found:
                    found.append((start, stop))
                bad = True
        return bad
    return reject


RANGE_NOTE = {
    'en': 'Verified: `{call}` gives {values}. It stops before {stop}, so {stop} is not included.',
    'hinglish': 'Verified: `{call}` se {values} milte hain. Yeh {stop} se pehle ruk jaata hai, {stop} shamil nahi hota.',
    'hi': 'जाँचा हुआ तथ्य: `{call}` से {values} मिलते हैं। यह {stop} से पहले रुक जाता है, {stop} शामिल नहीं होता।',
}


def range_note(found, language='en'):
    notes = []
    for start, stop in found:
        call = f'range({stop})' if start == 0 else f'range({start}, {stop})'
        values = ', '.join(map(str, range(start, stop))) if stop - start <= 10 else f'{start} ... {stop - 1}'
        notes.append((RANGE_NOTE.get(language) or RANGE_NOTE['en']).format(call=call, values=values, stop=stop))
    return '\n'.join(notes) or None


# ---------------------------------------------------------------------------
# Core idea of named beginner concepts
# ---------------------------------------------------------------------------
CONCEPTS = {
    'recursion': (re.compile(r'\brecurs\w*|रिकर्शन|रिकर्सन|रिकर्ज़न', re.I),
                  re.compile(r'\bitself\b|calls? (it|itself)|khud ko|apne (aap|aapko) ko|khud hi ko|wahi function|'
                             r'same function|खुद को|स्वयं को|अपने आप को|वही function', re.I),
                  {'en': 'Core idea: recursion is when a function calls itself on a smaller version of the problem, '
                         'and a base case stops it.',
                   'hinglish': 'Core idea: recursion mein function khud ko chhote problem ke saath call karta hai, aur base '
                               'case par ruk jaata hai.',
                   'hi': 'मुख्य बात: recursion में function खुद को छोटे problem के साथ call करता है, और base case पर रुक '
                         'जाता है।'}),
    'loop': (re.compile(r'\b(for|while)? ?loops?\b|लूप', re.I),
             re.compile(r'\brepeat\w*|baar[- ]baar|bar[- ]bar|dohra\w*|har (ek )?(item|value|element|number)|each (item|value|'
                        r'element)|every (item|value)|for each|har \w+ (ke liye|ko)|(wahi|same) (kaam|instructions?|code|steps?)|हर \S+ (के लिए|को)|वही काम|बार[- ]बार|दोहरा\w*|हर (एक )?(item|value|चीज़|संख्या)', re.I),
             {'en': 'Core idea: a loop repeats the same instructions, once for each item or until a condition becomes false.',
              'hinglish': 'Core idea: loop same instructions ko baar-baar chalata hai, har item ke liye ek baar, ya jab tak '
                          'condition sach hai.',
              'hi': 'मुख्य बात: loop एक ही निर्देशों को बार-बार चलाता है, हर item के लिए एक बार, या जब तक condition सच है।'}),
    'variable': (re.compile(r'\bvariables?\b|वेरिएबल|वेरिएबल्स', re.I),
                 re.compile(r'\bnam(e|es|ed)\b|\bnaam\b|नाम|\bstor\w*|\brakh\w*|रख\w*|\blabel\b|\bbox\b|dabba|डिब्बा', re.I),
                 {'en': 'Core idea: a variable is a name that refers to a value, so you can use and change that value later.',
                  'hinglish': 'Core idea: variable ek naam hai jo kisi value ko yaad rakhta hai, taaki aap use baad mein use '
                              'ya change kar sako.',
                  'hi': 'मुख्य बात: variable एक नाम है जो किसी value को याद रखता है, ताकि आप उसे बाद में इस्तेमाल कर सकें या '
                        'बदल सकें।'}),
    'dictionary': (re.compile(r'\bdict(ionary|ionaries)?\b|डिक्शनरी', re.I),
                   re.compile(r'\bkeys?\b|कुंजी', re.I),
                   {'en': 'Core idea: a dictionary stores key-value pairs; you look up a value by its key.',
                    'hinglish': 'Core idea: dictionary key-value pairs rakhti hai; value ko uski key se dhoondte hain.',
                    'hi': 'मुख्य बात: dictionary key-value जोड़े रखती है; value को उसकी key से ढूँढते हैं।'}),
}
CONCEPT_QUESTION = re.compile(r'\b(what|explain|kya|samjha\w*|batao|bataiye|meaning|matlab|define)\b|क्या|समझा|बताइए|बताओ|मतलब',
                              re.I)
# A comparison ("list aur dictionary mein fark") is about two things; no single core idea is required.
COMPARISON = re.compile(r'\b(fa?ra?k|difference|differ|vs\.?|versus|compare\w*|better than)\b|अंतर|फ़र्क|फर्क', re.I)
FIRST_SENTENCE = re.compile(r'(?<=[.!?।])\s+')


def concept_for(question, history=None):
    """The single named concept a concept question asks about, or None (several or none named)."""
    named = [name for name, (pattern, _, _) in CONCEPTS.items() if pattern.search(question or '')]
    if len(named) == 1 and CONCEPT_QUESTION.search(question or '') and not COMPARISON.search(question or ''):
        return named[0]
    if not named and re.search(r'samjha nahi|dobara|simple|again|फिर से|दोबारा|समझ नहीं', question or '', re.I):
        for turn in reversed(history or []):
            if getattr(turn, 'role', None) == 'user':
                found = [n for n, (p, _, _) in CONCEPTS.items() if p.search(turn.content or '')]
                return found[0] if len(found) == 1 else None
    return None


def problems(text, concept):
    """Circular first sentence or missing core idea for the named concept (one rewrite can fix these)."""
    if not concept:
        return []
    pattern, anchor, _ = CONCEPTS[concept]
    prose = _prose(text).strip()
    found = []
    first = FIRST_SENTENCE.split(prose, maxsplit=1)[0] if prose else ''
    if len(pattern.findall(first)) >= 2 and not anchor.search(first):
        found.append(f'circular definition (the first sentence defines "{concept}" with the same word; say what it does)')
    if not anchor.search(prose):
        found.append(f'the explanation misses the core idea of {concept}')
    if concept == 'variable' and not pattern.search(prose):
        found.append('use the term variable explicitly instead of an invented translation')
    if concept == 'dictionary' and re.search(r'\bunordered\b|order.*(?:nahi|नहीं)', prose, re.I):
        found.append('modern Python dictionaries preserve insertion order')
    return found


def core_note(text, concept, language='en'):
    """A verified one-line definition when the final answer still misses the core idea."""
    if not concept:
        return None
    _, anchor, notes = CONCEPTS[concept]
    if not problems(text, concept):
        return None
    return notes.get(language) or notes['en']


LANGUAGE_NOTE = {
    'hinglish': ('_Note: is baar poora answer Roman Hinglish mein nahi ban paya, isliye kuch hissa English mein hai. '
                 'Chaho toh dobara poochho._'),
    'hi': '_ध्यान दें: इस बार पूरा उत्तर हिंदी में नहीं बन पाया, इसलिए कुछ हिस्सा अंग्रेज़ी में है। चाहें तो फिर से पूछिए।_',
}


def language_note(language, check):
    return LANGUAGE_NOTE.get(language) if check == 'failed' else None
