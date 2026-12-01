"""Verified beginner Python exception facts and a validator for model explanations.

The 24 Nov 2026 live run labelled `tuple.append()` as an item-assignment TypeError; the real
exception is AttributeError (a tuple has no append method). Each rule below names the operation,
the exception Python actually raises and a trusted snippet that tests execute
(tests/test_mentor_python_facts.py), so the table is checked against the interpreter rather than
against a reviewer's memory.

The validator removes a sentence only when it ties a rule's operation to that rule's wrong
exception without naming the right one; a corrected explanation is then added by the service.
"""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    key: str
    subject: re.Pattern       # the kind of value
    operation: re.Pattern     # the operation on it
    unless: re.Pattern | None  # another operation in the same sentence makes the sentence ambiguous
    wrong: re.Pattern         # an exception a model wrongly names
    right: str                # the exception Python raises
    snippet: str              # trusted code; executed only by tests
    note: dict                # correction per response language


ASSIGNMENT = r'\[\s*[\w-]+\s*\]\s*=(?!=)|item assignment|assign\w*'
# An actual assignment statement in the sentence, not the quoted error text "item assignment".
ASSIGN_CODE = r'\[\s*[\w-]+\s*\]\s*=(?!=)'
METHODS = r'\.?\b(append|extend|insert|remove|pop|add|sort)\b'

RULES = (
    Rule('tuple-method', re.compile(r'\btuples?\b', re.I), re.compile(METHODS, re.I), re.compile(ASSIGN_CODE),
         re.compile(r'\bTypeError\b'), 'AttributeError', 't = (1, 2)\nt.append(3)',
         {'en': 'Correction: `t.append(3)` on a tuple raises **AttributeError** (`\'tuple\' object has no attribute '
                '\'append\'`), because tuples have no `append` method. To add an item, make a list copy: `list(t)`.',
          'hinglish': 'Correction: tuple par `t.append(3)` se **AttributeError** aata hai, kyunki tuple mein `append` method '
                      'hota hi nahi. Item jodna ho toh pehle `list(t)` se list copy banao.',
          'hi': 'सुधार: tuple पर `t.append(3)` से **AttributeError** आता है, क्योंकि tuple में `append` method नहीं होता। '
                'चीज़ जोड़नी हो तो पहले `list(t)` से list copy बनाइए।'}),
    Rule('tuple-item-assignment', re.compile(r'\btuples?\b', re.I), re.compile(ASSIGNMENT, re.I), re.compile(METHODS, re.I),
         re.compile(r'\bAttributeError\b'), 'TypeError', 't = (1, 2)\nt[0] = 3',
         {'en': '`t[0] = 3` on a tuple raises **TypeError** (`\'tuple\' object does not support item assignment`).',
          'hinglish': 'Tuple par `t[0] = 3` se **TypeError** aata hai (`\'tuple\' object does not support item assignment`).',
          'hi': 'Tuple पर `t[0] = 3` से **TypeError** आता है (`\'tuple\' object does not support item assignment`)।'}),
    Rule('str-item-assignment', re.compile(r'\bstr(ing)?s?\b', re.I), re.compile(ASSIGNMENT, re.I), re.compile(METHODS, re.I),
         re.compile(r'\bAttributeError\b'), 'TypeError', 's = "ab"\ns[0] = "c"',
         {'en': '`s[0] = "c"` on a string raises **TypeError**: strings are immutable.',
          'hinglish': 'String par `s[0] = "c"` se **TypeError** aata hai, kyunki string immutable hoti hai.',
          'hi': 'String पर `s[0] = "c"` से **TypeError** आता है, क्योंकि string बदली नहीं जा सकती (immutable)।'}),
    Rule('dict-missing-key', re.compile(r'\bdict(ionar(y|ies))?\b', re.I),
         re.compile(r'\b(missing|non-?existent|absent|unknown)\b[^.]{0,20}\bkey|\bkey\b[^.]{0,30}\b(does ?n.?t|not) exist', re.I),
         None, re.compile(r'\b(IndexError|ValueError)\b'), 'KeyError', 'd = {}\nd["x"]',
         {'en': 'Reading a missing key with `d["x"]` raises **KeyError**; `d.get("x")` returns `None` instead.',
          'hinglish': 'Missing key ko `d["x"]` se padhne par **KeyError** aata hai; `d.get("x")` `None` deta hai.',
          'hi': 'Missing key को `d["x"]` से पढ़ने पर **KeyError** आता है; `d.get("x")` `None` लौटाता है।'}),
    Rule('list-index-range', re.compile(r'\blists?\b', re.I), re.compile(r'out of range|past the end|beyond the (end|last)', re.I),
         None, re.compile(r'\b(KeyError|ValueError)\b'), 'IndexError', 'x = [1]\nx[5]',
         {'en': 'An index past the end of a list, such as `[1][5]`, raises **IndexError**.',
          'hinglish': 'List ke end ke baad wala index, jaise `[1][5]`, **IndexError** deta hai.',
          'hi': 'List के आख़िर के बाद वाला index, जैसे `[1][5]`, **IndexError** देता है।'}),
    Rule('str-int-concat', re.compile(r'\b(str(ing)?|text)\b', re.I),
         re.compile(r'\+[^.]{0,20}\b(int|integer|number)\b|\b(int|integer|number)\b[^.]{0,30}\b(concatenat|add|\+)', re.I),
         re.compile(r'\bint\(', re.I), re.compile(r'\bValueError\b'), 'TypeError', '"1" + 1',
         {'en': '`"1" + 1` raises **TypeError**: Python does not add a string and an integer; convert one first.',
          'hinglish': '`"1" + 1` se **TypeError** aata hai: string aur integer ko seedha add nahi kar sakte, pehle convert karo.',
          'hi': '`"1" + 1` से **TypeError** आता है: string और integer को सीधे नहीं जोड़ सकते, पहले एक को convert करें।'}),
    Rule('int-parse', re.compile(r'\bint\(', re.I), re.compile(r'\bint\(\s*["\'][^"\']*[A-Za-z][^"\']*["\']\s*\)|non-?numeric|not a number', re.I),
         None, re.compile(r'\bTypeError\b'), 'ValueError', 'int("abc")',
         {'en': '`int("abc")` raises **ValueError**: the type is right (a string) but its value is not a number.',
          'hinglish': '`int("abc")` se **ValueError** aata hai: type sahi hai (string), par value number nahi hai.',
          'hi': '`int("abc")` से **ValueError** आता है: type सही है (string), पर value संख्या नहीं है।'}),
)


def violated(sentence):
    """Rules whose operation the sentence ties to the wrong exception."""
    found = []
    for rule in RULES:
        if (rule.subject.search(sentence) and rule.operation.search(sentence) and rule.wrong.search(sentence)
                and rule.right not in sentence and not (rule.unless and rule.unless.search(sentence))):
            found.append(rule)
    return found


def checker(triggered):
    """Validator for mentor_grounding.drop_sentences; collects the rules it enforced."""
    def reject(sentence, parent=''):
        rules = violated(sentence)
        for rule in rules:
            if rule not in triggered:
                triggered.append(rule)
        return bool(rules)
    return reject


def correction(triggered, language):
    if not triggered:
        return None
    return '\n'.join(rule.note.get(language) or rule.note['en'] for rule in triggered)
