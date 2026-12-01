"""Questions about the learner's own code when that code was never shared.

Why: in the 25 Nov 2026 quality verification the exact standalone question "My code prints 5 and then
None. Why?" (no code attached) was routed to attempt-review mode. The review instructions told the
model to "trace their code line by line", so qwen2.5:3b invented a `calculate_average` program,
claimed it printed 5 and None, and blamed a float/string bug that its own example did not have.
No prompt wording reliably stops a small model from inventing the missing program, so this case is
answered deterministically, without a model call:

1. Say plainly that the code is not visible and nothing will be guessed about it.
2. If the reported symptom is a well-known one (a value followed by None, a named exception), give
   the common cause, clearly labelled as a common cause to check, with an illustrative example that
   is marked as not being the learner's code. Every example here is verified by the code checker in
   the tests.
3. Ask for the code, the exact output or error message, and the expected result.

When the learner then pastes the code, `pending_report` links that code to the earlier report so the
normal review path (isolated checker + verified facts) explains the real program.

Scope: this is a keyword heuristic, not language understanding. It only triggers when a question
both points at the learner's own code and reports a concrete behaviour or asks why/what is wrong;
general how-to questions ("How can I make my code faster?") still go to the model.
"""
import re

_I = re.IGNORECASE

# The learner points at their own program (English, Roman Hinglish, Hindi).
OWN_CODE = re.compile(
    r"\b(my|our)\s+(python\s+)?(code|program|programme|script|function|loop|class|solution|attempt|output|"
    r"while loop|for loop|recursion|method)\b"
    r"|\b(this|the above|the following|above|below)\s+(code|program|script|function|snippet)\b"
    r"|\b(the|my)\s+code\s+(above|below|i (wrote|have|ran))\b"
    r"|\bi (wrote|have written|am writing|tried|ran|run|executed)\b.{0,40}\b(code|program|script|function|loop)\b"
    r"|\bwhen i run (it|this|the code|the program|my)\b"
    r"|\bwhy (does|did|is|do) (it|this)\b.{0,30}\b(print|output|return|show|give|throw|rais|fail|crash|error|stop|hang)\w*"
    r"|\b(mera|meri|mere|apna|apne|hamara)\s+(python\s+)?(code|program|function|loop|script|solution|output)\b"
    r"|\b(maine|mene)\b.{0,30}\b(code|program|function|loop)\b"
    r"|\b(yeh|ye|is)\s+(code|program|function)\b"
    r"|(मेरा|मेरे|मेरी|हमारा|इस|यह)\s*(python\s*)?(code|कोड|program|प्रोग्राम|function|फ़ंक्शन|फंक्शन|लूप|loop)",
    _I)

# A concrete behaviour report, or a request to find what is wrong.
SYMPTOM = re.compile(
    r"\b(prints?|printing|printed|outputs?|output is|returns?|returning|returned|shows?|showing|displays?|gives?|giving|"
    r"throws?|raises?|error|errors|exception|traceback|crash\w*|fails?|failing|hangs?|freez\w*|stuck|infinite|"
    r"never (ends|stops|finishes)|doesn'?t work|does not work|not working|isn'?t working|wrong|incorrect|bug|buggy|"
    r"broken|none|nothing|why|what'?s wrong|what is wrong|fix|check|review|correct)\b"
    r"|\b(kyun|kyon|kyu|galat|galti|kaam nahi|nahi chal|nahi chalta|chal nahi|aa raha|aata hai|print ho|"
    r"print kar|dikha raha|dikhata|theek kar|sahi kar|check kar)\w*"
    r"|क्यों|क्यूँ|गलत|ग़लत|गलती|त्रुटि|एरर|error|आउटपुट|output|प्रिंट|print|काम नहीं|नहीं चल|ठीक|सही|None",
    _I)

# General how-to questions about one's own code do not need the code ("How can I make my code faster?").
HOW_TO = re.compile(r"^\s*(how (do|can|should|to|would)|what are (some |the )?(ways|tips|best)|tips|any tips|"
                    r"best way|is it (good|bad) (practice )?to|should i)\b", _I)
# A behaviour that only the learner's real program can explain, even inside a how-to question.
CONCRETE = re.compile(r"\b(it|my code|my program|my function)\s+(prints?|outputs?|returns?|shows?|gives?|throws?|"
                      r"raises?|crash\w*|hangs?)\b|\bNone\b|\b[A-Z]\w*(Error|Exception)\b|\btraceback\b", _I)

# Code the learner did share: a fence, inline code with a call/assignment, or a line that reads as Python.
FENCE = re.compile(r"```")
INLINE_CODE = re.compile(r"`[^`\n]*[(=][^`\n]*`")
CODE_LINE = re.compile(
    r"^\s*(def\s+\w+\s*\(|class\s+\w+|(for|while|if|elif)\b.*:\s*(#.*)?$|else\s*:|try\s*:|except\b.*:|return\b|"
    r"import\s+\w|from\s+\w+\s+import\b|print\s*\(|[A-Za-z_]\w*(\[[^\]]*\]|\.\w+)*\s*([-+*/%]|//)?=(?!=)\s*\S|"
    r"[A-Za-z_][\w.]*\([^)]*\)\s*(#.*)?$)", re.M)


def has_code(text):
    text = text or ''
    return bool(FENCE.search(text) or INLINE_CODE.search(text) or CODE_LINE.search(text))


def code_in_history(history, turns=3):
    """True when one of the learner's last few messages shared code (a follow-up can refer to it)."""
    seen = 0
    for message in reversed(history or []):
        if getattr(message, 'role', None) != 'user':
            continue
        if has_code(message.content):
            return True
        seen += 1
        if seen >= turns:
            break
    return False


def recent_code_message(history, turns=3):
    """The learner's most recent message (within the last few) that contains a fenced code block."""
    seen = 0
    for message in reversed(history or []):
        if getattr(message, 'role', None) != 'user':
            continue
        if FENCE.search(message.content or ''):
            return message.content
        seen += 1
        if seen >= turns:
            break
    return None


def is_missing_code(question, history=None):
    """The question is about the learner's own code's behaviour, but no code is in it or in recent turns."""
    text = ' '.join((question or '').split())
    if not OWN_CODE.search(text) or not SYMPTOM.search(text):
        return False
    if HOW_TO.search(text) and not CONCRETE.search(text):
        return False
    if has_code(question) or code_in_history(history):
        return False
    return True


# ---------------------------------------------------------------------------
# Symptoms with a well-known common cause
# ---------------------------------------------------------------------------
VALUE_THEN_NONE = re.compile(
    r"\b(and )?(then|followed by|after that|next|phir|fir|uske baad|aur)\b.{0,15}\bNone\b"
    r"|\bNone\b.{0,30}\b(after|below|under|extra|also|too|baad)\b"
    r"|\bextra\b.{0,10}\bNone\b|\d+\s*(,|and|aur|और|फिर|then)\s*(then\s*)?None\b"
    r"|(फिर|और|बाद).{0,10}None", _I)
# "None" as Python's value: capitalised, or lower case right after an output verb ("it returns none").
NONE_ONLY = re.compile(r"\bNone\b(?!\s+of\b)|(?i:\b(prints?|printing|returns?|returning|shows?|gives?|getting|get|got|output( is)?|"
                       r"aa raha|aata)\s+(a\s+|only\s+|just\s+)?none\b)")
EXCEPTION = re.compile(r"\b(NameError|TypeError|IndexError|KeyError|IndentationError|SyntaxError|ZeroDivisionError|"
                       r"AttributeError|ValueError|UnboundLocalError|RecursionError)\b")


def symptom(question):
    """'value_then_none', 'none', 'exception:<Name>' or None."""
    found = EXCEPTION.search(question or '')
    if found:
        return 'exception:' + found.group(1)
    if VALUE_THEN_NONE.search(question or ''):
        return 'value_then_none'
    if NONE_ONLY.search(question or ''):
        return 'none'
    return None


# Illustrative examples. The tests run each one in the isolated checker and compare the printed output.
VALUE_THEN_NONE_EXAMPLE = '''```python
def add(a, b):
    print(a + b)      # add prints 5 itself

print(add(2, 3))      # add returned nothing, so this prints None
```'''
VALUE_THEN_NONE_OUTPUT = '5\nNone\n'
VALUE_THEN_NONE_FIX = '''```python
def add(a, b):
    return a + b      # give the value back instead of printing it

print(add(2, 3))      # prints 5 once
```'''
VALUE_THEN_NONE_FIX_OUTPUT = '5\n'
IN_PLACE_EXAMPLE = '''```python
numbers = [3, 1, 2]
print(numbers.sort())   # sort() changes the list and returns None
print(numbers)          # [1, 2, 3]
```'''
IN_PLACE_OUTPUT = 'None\n[1, 2, 3]\n'

EXCEPTION_MEANING = {
    'en': {
        'NameError': 'Python met a name (variable or function) that was not defined yet: often a typo, a different capital letter, or using it before the line that creates it.',
        'TypeError': 'an operation got a value of the wrong type, for example adding a number to a string, or calling a function with the wrong number of arguments.',
        'IndexError': 'the code asked for a position that the list or string does not have, for example item 3 of a three-item list (positions start at 0).',
        'KeyError': 'the code looked up a dictionary key that is not in the dictionary (check spelling and capital letters).',
        'IndentationError': 'the spaces at the start of a line do not match the block it belongs to, for example a loop body that is not indented.',
        'SyntaxError': 'Python could not read a line at all: often a missing colon, bracket or quote on that line or the line before it.',
        'ZeroDivisionError': 'the code divided by a value that was 0 at that moment.',
        'AttributeError': 'the code used a method or attribute that this type of value does not have, for example `append` on a tuple or a string.',
        'ValueError': 'a function got the right type but an unusable value, for example `int("abc")`.',
        'UnboundLocalError': 'a function used a local variable before giving it a value, often because the same name is assigned later in that function.',
        'RecursionError': 'a function kept calling itself without reaching a stopping case.',
    },
    'hinglish': {
        'NameError': 'Python ko ek naam (variable ya function) mila jo abhi define nahi hua tha: aksar spelling galti, capital letter ka farq, ya banane wali line se pehle use karna.',
        'TypeError': 'kisi operation ko galat type ki value mili, jaise number ko string mein jodna, ya function ko galat sankhya mein arguments dena.',
        'IndexError': 'code ne list ya string ki aisi position maangi jo hai hi nahi, jaise teen items wali list ka item 3 (ginti 0 se shuru hoti hai).',
        'KeyError': 'code ne dictionary mein aisi key dhoondi jo usmein nahi hai (spelling aur capital letters check kijiye).',
        'IndentationError': 'line ki shuru ki spaces apne block se match nahi karti, jaise loop ki body indent na hona.',
        'SyntaxError': 'Python line ko padh hi nahi paya: aksar usi line ya pichli line mein colon, bracket ya quote chhoot jata hai.',
        'ZeroDivisionError': 'code ne us waqt 0 wali value se divide kiya.',
        'AttributeError': 'code ne aisa method ya attribute use kiya jo us type ki value mein hai hi nahi, jaise tuple ya string par `append`.',
        'ValueError': 'function ko sahi type mili par value kaam ki nahi thi, jaise `int("abc")`.',
        'UnboundLocalError': 'function ne local variable ko value dene se pehle use kiya, aksar kyunki wahi naam function mein aage assign hota hai.',
        'RecursionError': 'function khud ko baar baar call karta raha aur rukne wala case kabhi nahi aaya.',
    },
    'hi': {
        'NameError': 'Python को कोई नाम (variable या function) मिला जो अभी बना ही नहीं था। अक्सर वजह spelling की गलती, capital letter का फ़र्क़, या उसे बनाने वाली line से पहले इस्तेमाल करना होती है।',
        'TypeError': 'किसी operation को गलत type की value मिली, जैसे number को string में जोड़ना, या function को गलत संख्या में arguments देना।',
        'IndexError': 'code ने list या string की ऐसी जगह माँगी जो है ही नहीं, जैसे तीन चीज़ों वाली list में जगह 3 (गिनती 0 से शुरू होती है)।',
        'KeyError': 'code ने dictionary में ऐसी key ढूँढी जो उसमें नहीं है (spelling और capital letters जाँचिए)।',
        'IndentationError': 'line की शुरुआत की spaces उसके block से मेल नहीं खातीं, जैसे loop की body indent न होना।',
        'SyntaxError': 'Python line को पढ़ ही नहीं पाया। अक्सर उसी line या पिछली line में colon, bracket या quote छूट जाता है।',
        'ZeroDivisionError': 'code ने उस समय 0 वाली value से भाग दिया।',
        'AttributeError': 'code ने ऐसा method या attribute इस्तेमाल किया जो उस type की value में नहीं होता, जैसे tuple या string पर `append`।',
        'ValueError': 'function को सही type मिली, पर value काम की नहीं थी, जैसे `int("abc")`।',
        'UnboundLocalError': 'function ने local variable को value देने से पहले इस्तेमाल किया, अक्सर इसलिए कि वही नाम function में आगे assign होता है।',
        'RecursionError': 'function खुद को बार-बार call करता रहा और रुकने वाला case कभी नहीं आया।',
    },
}

TEXT = {
    'en': {
        'intro': "I can't see your code in this message, so I won't guess what it does. Anything I said about your "
                 "program right now would be invented.",
        'common': 'A **common cause** of what you describe, to check against your code:',
        'value_then_none': 'A value followed by `None` usually means a function **prints** its result instead of '
                           '**returning** it, and the caller also prints the call. The function prints the value; '
                           'then, with no `return`, it gives back `None`, and the outer `print` shows that `None`.',
        'example': 'This example is mine, not your code:',
        'output': 'It prints:',
        'fix': 'The usual fix is to `return` the value and print it once:',
        'none': 'An unexpected `None` usually comes from printing (or storing) the result of a function that has no '
                '`return`, or of a method that changes a list in place and returns `None`, such as `sort()` or '
                '`append()`. This example is mine, not your code:',
        'exception': '**{name}** means {meaning} The full error message names the line where it happened.',
        'ask': 'To find the real cause in **your** program, please send:\n'
               '1. Your complete code, pasted exactly as it is (a code block is best).\n'
               '2. The exact output or the full error message, copied as it appears.\n'
               '3. What you expected it to print instead.\n\n'
               "Then I'll go through your code line by line.",
    },
    'hinglish': {
        'intro': 'Is message mein mujhe aapka code dikh nahi raha, isliye main andaza nahi lagaunga ki woh kya karta '
                 'hai. Abhi aapke program ke baare mein kuch bhi kehna banawati hoga.',
        'common': 'Aapne jo bataya uska ek **aam kaaran**, jise aap apne code mein check kar sakte hain:',
        'value_then_none': 'Value ke baad `None` aane ka matlab aksar yeh hota hai ki function apna result **return** '
                           'karne ki jagah **print** karta hai, aur bahar bhi function call ko print kiya jata hai. '
                           'Function value print karta hai; `return` na hone se `None` lautata hai, aur bahar wala '
                           '`print` woh `None` dikhata hai.',
        'example': 'Yeh mera example hai, aapka code nahi:',
        'output': 'Iska output:',
        'fix': 'Aam fix: value ko `return` kijiye aur ek hi baar print kijiye:',
        'none': 'Achanak `None` aksar tab aata hai jab aap aise function ka result print (ya store) karte hain jismein '
                '`return` nahi hai, ya aise method ka jo list ko wahin badalta hai aur `None` lautata hai, jaise '
                '`sort()` ya `append()`. Yeh mera example hai, aapka code nahi:',
        'exception': '**{name}** ka matlab: {meaning} Poore error message mein woh line number bhi hota hai jahan yeh hua.',
        'ask': '**Aapke** program ki asli wajah dhoondhne ke liye yeh bhejiye:\n'
               '1. Apna poora code, bilkul jaisa hai waisa paste karke (code block sabse achha).\n'
               '2. Exact output ya poora error message, jaisa dikh raha hai waisa hi copy karke.\n'
               '3. Aap kya output expect kar rahe the.\n\n'
               'Phir main aapka code line by line dekhunga.',
    },
    'hi': {
        'intro': 'इस संदेश में मुझे आपका code दिखाई नहीं दे रहा, इसलिए मैं अंदाज़ा नहीं लगाऊँगा कि वह क्या करता है। '
                 'अभी आपके program के बारे में कुछ भी कहना मनगढ़ंत होगा।',
        'common': 'आपने जो बताया, उसका एक **आम कारण**, जिसे आप अपने code में जाँच सकते हैं:',
        'value_then_none': 'किसी value के बाद `None` आने का मतलब अक्सर यह होता है कि function अपना result **return** '
                           'करने के बजाय **print** करता है, और बाहर function call को भी print किया जाता है। Function '
                           'value print करता है; `return` न होने से वह `None` लौटाता है, और बाहर वाला `print` वही '
                           '`None` दिखाता है।',
        'example': 'यह मेरा उदाहरण है, आपका code नहीं:',
        'output': 'इसका output:',
        'fix': 'आम सुधार: value को `return` कीजिए और उसे एक ही बार print कीजिए:',
        'none': 'अचानक `None` अक्सर तब आता है जब आप ऐसे function का result print (या store) करते हैं जिसमें `return` '
                'नहीं है, या ऐसे method का जो list को वहीं बदलता है और `None` लौटाता है, जैसे `sort()` या '
                '`append()`। यह मेरा उदाहरण है, आपका code नहीं:',
        'exception': '**{name}** का मतलब: {meaning} पूरे error message में वह line number भी होता है जहाँ यह हुआ।',
        'ask': '**आपके** program की असली वजह जानने के लिए यह भेजिए:\n'
               '1. अपना पूरा code, जैसा है वैसा ही paste करके (code block सबसे अच्छा)।\n'
               '2. सटीक output या पूरा error message, जैसा दिख रहा है वैसा ही copy करके।\n'
               '3. आप क्या output की उम्मीद कर रहे थे।\n\n'
               'फिर मैं आपका code line by line देखूँगा।',
    },
}

# Opening sentences of every language variant; used to recognise this reply in the conversation history.
INTROS = tuple(t['intro'] for t in TEXT.values())


def answer(question, language):
    text = TEXT.get(language) or TEXT['en']
    kind = symptom(question)
    parts = [text['intro']]
    if kind == 'value_then_none':
        parts += [text['common'] + ' ' + text['value_then_none'], text['example'], VALUE_THEN_NONE_EXAMPLE,
                  text['output'] + '\n```text\n' + VALUE_THEN_NONE_OUTPUT + '```', text['fix'], VALUE_THEN_NONE_FIX]
    elif kind == 'none':
        parts += [text['common'] + ' ' + text['none'], IN_PLACE_EXAMPLE]
    elif kind and kind.startswith('exception:'):
        name = kind.split(':', 1)[1]
        meanings = EXCEPTION_MEANING.get(language) or EXCEPTION_MEANING['en']
        parts.append(text['common'] + ' ' + text['exception'].format(name=name, meaning=meanings[name]))
    parts.append(text['ask'])
    return '\n\n'.join(parts), kind


def pending_report(question, history):
    """The learner's earlier no-code report, when this message supplies the code that was asked for.

    Returns the earlier question text or None. Only the turn directly before is considered: the last
    assistant message must be this module's request for code, and this message must contain code.
    """
    if not FENCE.search(question or '') or not history:
        return None
    last = len(history) - 1
    while last >= 0 and getattr(history[last], 'role', None) != 'assistant':
        last -= 1
    if last < 0 or not (history[last].content or '').startswith(INTROS):
        return None
    earlier = next((m.content for m in reversed(history[:last]) if getattr(m, 'role', None) == 'user'), None)
    return earlier
