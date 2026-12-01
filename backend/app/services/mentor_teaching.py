"""Reviewed teaching fallbacks for a small set of foundational topics.

These are explicit curated content, not general language-quality detection or an LLM grade.
They replace unreliable local-model prose in supported Hindi/Roman Hindi lessons.
Unknown topics remain model-generated and still require human teaching review.
"""
import re


def topic_for(question, history):
    def topic(text):
        if re.search(r'\blist\b', text, re.I) and re.search(r'\btuple\b', text, re.I):
            return 'sequences'
        if re.search(r'\bAPI\b', text, re.I):
            return 'api'
        return None
    found = topic(question)
    if found:
        return found
    # Only resolve a teaching follow-up; a new named subject must not inherit a lesson.
    if re.search(r'practice|exercise|example|again|samjha|dobara|उदाहरण|फिर|अभ्यास', question, re.I):
        for turn in reversed(history or []):
            if turn.role == 'user':
                found = topic(turn.content)
                if found:
                    return found
    return None


SEQUENCES = {
    'hinglish': 'List mein aap items jod, hata ya badal sakte hain. Tuple ke items ko dobara assign nahi kar sakte. Dono ka chhota example dekhiye:',
    'hi': 'List में आप चीज़ें जोड़, हटा या बदल सकते हैं। Tuple के किसी स्थान पर रखी चीज़ को दूसरी चीज़ से बदल नहीं सकते। यह छोटा उदाहरण देखिए:',
}
SEQUENCE_CODE = '''```python
numbers = [10, 20]
numbers.append(30)
print(numbers)       # [10, 20, 30]
point = (10, 20)
print(point[0])       # 10
```
'''
EXCEPTIONS = {
    'hinglish': '`point.append(30)` se **AttributeError** aata hai: tuple mein `append` method hai hi nahi. `point[0] = 30` se **TypeError** aata hai: tuple item assignment allow nahi karta. Dhyan rahe, tuple ke andar rakhi list khud badal sakti hai.',
    'hi': '`point.append(30)` से **AttributeError** आता है, क्योंकि tuple में `append` method नहीं होता। `point[0] = 30` से **TypeError** आता है, क्योंकि tuple में item assignment नहीं कर सकते। ध्यान दें: tuple के अंदर रखी list खुद बदल सकती है।',
}
PRACTICE = {
    'hinglish': '''**Task:** `original` tuple ki list copy `edited` banaiye. Usmein 30 jodiye. Phir dono print kijiye. Original tuple wahi rehna chahiye.

```python
original = (10, 20)
# Yahan apna code likhiye
```

**Expected output:**
```text
(10, 20)
[10, 20, 30]
```

**Edge case:** `original = ()` ho toh output `()` aur `[30]` hona chahiye.
**Hint:** Pehle `list(...)` se copy banaiye; phir us list par `append` use kijiye.
Apna code aur output bhejiye. Main bataunga ki original badla ya nahi aur output kahan alag hai. Yeh practice hai; isse course mastery record nahi banta.''',
    'hi': '''**काम:** `original` tuple की list copy `edited` बनाइए। उसमें 30 जोड़िए और फिर दोनों को print कीजिए। मूल tuple वैसा ही रहना चाहिए।

```python
original = (10, 20)
# अपना code यहाँ लिखिए
```

**अपेक्षित output:**
```text
(10, 20)
[10, 20, 30]
```

**दूसरा मामला:** `original = ()` हो तो output `()` और `[30]` होना चाहिए।
**संकेत:** पहले `list(...)` से copy बनाइए, फिर उस list पर `append` लगाइए।
अपना code और output भेजिए। मैं मूल tuple और अपेक्षित output से तुलना करके सुधार बताऊँगा। यह अभ्यास है; इससे course mastery दर्ज नहीं होती।''',
}
API = {
    'hi': '''**API** का पूरा नाम **Application Programming Interface** है। यह तय करता है कि एक program दूसरे program से क्या माँग सकता है और जवाब किस रूप में मिलेगा।

मान लीजिए, दुकान का app किसी सामान की कीमत दिखाना चाहता है। वह server की API को उस सामान का ID भेजता है। Server कीमत लौटाता है और app उसे दिखा देता है।

```text
Request:  GET /products/7
Response: {"id": 7, "price": 250}
```

यह केवल समझाने के लिए बनाया गया उदाहरण है, कोई चालू सेवा नहीं। यहाँ app ने जानकारी माँगी और server ने जवाब दिया। हर API web पर नहीं होती; library के functions भी API का हिस्सा हो सकते हैं।''',
    'hinglish': '''**API** ka poora naam **Application Programming Interface** hai. Yeh tay karti hai ki ek program doosre program se kya maang sakta hai aur jawab kis format mein milega.

Maan lijiye, shop ka app kisi product ki price dikhana chahta hai. App API ko product ID bhejta hai. Server price lautata hai, aur app use dikhata hai.

```text
Request:  GET /products/7
Response: {"id": 7, "price": 250}
```

Yeh sirf samjhane ke liye banaya gaya example hai, live service nahi. Har API web par nahi hoti; library ke functions bhi API ka hissa ho sakte hain.''',
}


def reviewed_answer(question, history, language):
    if language not in ('hi', 'hinglish'):
        return None
    topic = topic_for(question, history)
    practice = bool(re.search(r'practice|exercise|अभ्यास', question, re.I))
    again = bool(re.search(r'again|samjha nahi|dobara|फिर', question, re.I))
    if topic == 'sequences':
        if practice:
            return 'sequences-practice-v1', PRACTICE[language]
        if again:
            intro = ('Bas ek farq par dhyan dijiye: list mein naya item jod sakte hain, tuple mein nahi. '
                     'Neeche list mein 30 judta hai; tuple se hum sirf pehla item padh rahe hain.' if language == 'hinglish' else
                     'अभी एक ही अंतर देखें: list में नई चीज़ जोड़ सकते हैं, tuple में नहीं। नीचे list में 30 जुड़ता है; tuple से हम केवल पहली चीज़ पढ़ रहे हैं।')
            check = ('Ab batayiye: `numbers` mein kitne items hain?' if language == 'hinglish' else
                     'अब बताइए: `numbers` में कितनी चीज़ें हैं?')
            return 'sequences-simpler-v1', intro + '\n\n' + SEQUENCE_CODE + '\n' + check
        return 'sequences-v1', SEQUENCES[language] + '\n\n' + SEQUENCE_CODE + '\n' + EXCEPTIONS[language]
    if topic == 'api' and not practice:
        if again:
            text = ('Ek aur example: weather app ko shehar ka temperature chahiye. App API ko shehar ka naam bhejta hai; '
                    'server temperature lautata hai. API request aur response ka tareeka tay karti hai. '
                    'Yeh samjhane ka example hai, abhi ka weather nahi. Ismein request kaun bhej raha hai?' if language == 'hinglish' else
                    'एक और उदाहरण लें: मौसम वाले app को किसी शहर का तापमान चाहिए। App API को शहर का नाम भेजता है। '
                    'Server तापमान लौटाता है। API यह तय करती है कि सवाल और जवाब किस रूप में भेजे जाएँगे। '
                    'यह समझाने का उदाहरण है, अभी के मौसम की जानकारी नहीं। इसमें सवाल कौन भेज रहा है?')
            return 'api-simpler-v1', text
        return 'api-v1', API[language]
    return None


# ---------------------------------------------------------------------------
# Practice tasks and attempt feedback (any topic, model-generated, structure enforced)
# ---------------------------------------------------------------------------
PRACTICE_REQUEST = re.compile(
    r'\b(practice|exercise|exercises|coding task|task do|assignment do|abhyas|quiz me)\b|अभ्यास|प्रश्न दो|सवाल दो', re.I)
NOT_PRACTICE = re.compile(r'\bbest practices?\b|\bgood practices?\b', re.I)
ATTEMPT = re.compile(r'\b(my code|mera code|meri code|my solution|mera solution|my attempt|maine likha|i wrote|i tried)\b'
                     r'|मेरा code|मेरा कोड', re.I)

PRACTICE_FORMAT = (
    'PRACTICE TASK FORMAT (required). Write ONE exercise using these bold labels, in this order:\n'
    '**Task:** one concrete, small coding task.\n'
    '**Starter code:** a ```python block with the input data and a "# your code here" comment.\n'
    '**Expected output:** a ```text block with the exact output for the starter data.\n'
    '**Edge case:** one extra input and its expected output.\n'
    '**Hint:** one hint that does not give the answer.\n'
    'End by asking the learner to send their code and output. Do NOT write the solution and do not re-teach the lesson.')
REVIEW_FORMAT = (
    'ATTEMPT REVIEW FORMAT (required). The learner sent their own code. Use these bold labels:\n'
    '**What happens:** trace their code line by line with a concrete input and say what it actually produces.\n'
    '**The bug:** the specific line and why it is wrong.\n'
    '**Hint:** the smallest change to try, without pasting a full corrected program unless they asked for it.\n'
    '**Try again:** ask them to rerun and paste the new output. You cannot run code; never say you ran it.\n'
    'The output the learner reports is what really happened: explain why their code produces it, never claim it '
    'produces something else. If VERIFIED FACTS are given, your trace must agree with them.')

EXPECTED_LABEL = re.compile(r'expected output|apekshit output|अपेक्षित output|अपेक्षित आउटपुट', re.I)
EDGE_CASE_LABEL = re.compile(r'edge case|doosra case|dusra case|दूसरा मामला|edge', re.I)
HINT_LABEL = re.compile(r'\bhint\b|\bsanket\b|संकेत', re.I)
SOLUTION_LABEL = re.compile(r'\*\*\s*(solution|answer|hal)\s*:?\s*\*\*|^#+\s*(solution|answer)\b', re.I | re.M)


# "Explain again / I did not understand." Live 24 Nov: the model re-read its previous answer in the
# conversation history and copied it almost word for word, twice (first answer and rewrite).
REEXPLAIN = re.compile(
    r'\b(again|simpler|more simply|did ?n.?t (get|understand)|not clear|confus\w+|samjha nahi|samjhi nahi|samajh nahi|'
    r'samjh nahi|nahi samjha|nahi samjhi|samajh nahi aaya|dobara|phir se|fir se)\b|फिर से|दोबारा|समझ नहीं|नहीं समझ',
    re.I)
REEXPLAIN_INSTRUCTION = (
    'RE-EXPLANATION REQUIRED. The student did not understand your previous explanation of this topic, so it is not '
    'shown again. Explain the SAME topic in a completely new way:\n'
    '1. One everyday analogy from daily life (not from programming).\n'
    '2. For a programming construct, ONE new, smaller code example with different variable names and different '
    'values from before{avoid}. For other concepts, use a concrete worked scenario instead; do not label a '
    'toy lookup as a complete AI pipeline.\n'
    '3. Walk through that example step by step, one short line per step.\n'
    '4. End with one short question that checks understanding.\n'
    'Write new sentences; do not reuse wording from earlier turns. At most 100 words of prose. Code must be complete, '
    'correctly indented and runnable. Do not add code to a non-coding concept unless the learner asks for code.')
PREVIOUS_WITHHELD = ('(My previous explanation is withheld because the student did not understand it. Do not repeat it; '
                     'explain differently.)')


def is_reexplain(question):
    return bool(REEXPLAIN.search(question or ''))


def reexplain_instruction(previous_answer):
    """The re-explanation instruction, naming the code the earlier answer used so a new example is chosen."""
    firsts = []
    for block in re.findall(r'```[^\n]*\n(.*?)```', previous_answer or '', flags=re.S):
        line = next((l.strip() for l in block.splitlines() if l.strip() and not l.strip().startswith('#')), '')
        if line:
            firsts.append(f'`{line[:60]}`')
    avoid = f' (the earlier example started with {", ".join(firsts[:2])}; do not use it)' if firsts else ''
    return REEXPLAIN_INSTRUCTION.format(avoid=avoid)


def teaching_mode(question):
    if ATTEMPT.search(question) or ('```' in question and re.search(r'\b(error|bug|galti|wrong|why|kyun)\b', question, re.I)):
        return 'review'
    if PRACTICE_REQUEST.search(question) and not NOT_PRACTICE.search(question):
        return 'practice'
    return None


def format_instruction(mode):
    return {'practice': PRACTICE_FORMAT, 'review': REVIEW_FORMAT}.get(mode)


def format_problems(text, mode):
    """Missing parts of a practice task (or review); empty when the structure is complete."""
    problems = []
    if mode == 'practice':
        if text.count('```') < 2:
            problems.append('no starter code block')
        if not EXPECTED_LABEL.search(text):
            problems.append('no expected output')
        if not HINT_LABEL.search(text):
            problems.append('no hint')
        if not EDGE_CASE_LABEL.search(text):
            problems.append('no edge case')
        if SOLUTION_LABEL.search(text):
            problems.append('reveals a solution')
    elif mode == 'review':
        if not HINT_LABEL.search(text):
            problems.append('no hint')
        if re.search(r'\bI (ran|executed|tested) (your|the) code\b', text, re.I):
            problems.append('claims execution')
    return problems


def academic_hindi_steps(subjects):
    """Study advice tied to parsed verified subject flags; never infer marks or mastery."""
    if not subjects:
        return 'आप जिस topic में मदद चाहते हैं, उसका नाम और एक सवाल भेजिए। हम उसे छोटे चरणों में समझ सकते हैं।'
    focus = [s for s in subjects if s['status'] == 'needs attention']
    lines = []
    for subject in focus[:3]:
        lines.append(f'- **{subject["name"]}**: पिछली जाँची हुई उत्तर-पुस्तिका से एक कठिन topic चुनिए। '
                     'उसका एक उदाहरण समझिए, फिर बिना देखे मिलता-जुलता सवाल हल कीजिए। गलती की वजह लिखिए।')
    if not focus:
        lines.append('- अभी किसी विषय पर विशेष ध्यान देने का संकेत नहीं है। एक ऐसा topic चुनिए जिसमें आपको संदेह हो और उसे एक अभ्यास से जाँचिए।')
    low_attendance = [s['name'] for s in subjects if s['attendance'] is not None and s['attendance'] < 75]
    if low_attendance:
        lines.append('- ' + ', '.join(low_attendance) + ': छूटी हुई कक्षाओं के notes लीजिए और अगली कक्षाओं में नियमित रूप से शामिल होने की योजना बनाइए।')
    lines.append('- अपना हल या वह चरण भेजिए जहाँ आप अटके हैं। मैं सुधार का संकेत दूँगा। यह अभ्यास का सुझाव है, आपके अंकों या course mastery में बदलाव नहीं।')
    return '\n'.join(lines)
