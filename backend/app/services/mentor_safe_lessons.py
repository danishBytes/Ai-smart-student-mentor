"""Small, explicit editorial fallbacks. Human Hindi teaching acceptance is still pending.

These examples are tested as code, not presented as evidence that arbitrary model prose is correct.
"""
import re


def requested_function(question, answer, language):
    """A narrow numeric-list example when a requested sum function was omitted. No arbitrary code synthesis."""
    if not (re.search(r'\bfunction\b', question, re.I) and re.search(r'\b(sum|total)\b', question, re.I)
            and re.search(r'\blist\b', question, re.I) and re.search(r'write|likho|banao|लिख', question, re.I)):
        return None
    if re.search(r'\bdef\s+\w+\s*\(', answer) and re.search(r'\breturn\b', answer):
        return None
    if re.search(r'recurs|without|bina|बिना|async|generator', question, re.I):
        return None
    text = {
        'en': 'The draft omitted the requested function. This prepared example accepts a list of numbers. '
              'sum adds them; return sends that value back to the caller. The output is 12. An empty list returns 0.',
        'hinglish': 'Pehle answer mein maanga gaya function nahi tha. Yeh taiyar example numbers ki list leta hai. '
                    'sum unhe jodta hai; return result ko caller ke paas wapas bhejta hai. Output 12 hai. Khaali list par 0 milta hai.',
        'hi': 'पहले उत्तर में माँगा गया function नहीं था। यह तैयार उदाहरण संख्याओं की list लेता है। '
              'sum उन्हें जोड़ता है; return परिणाम को caller के पास वापस भेजता है। Output 12 है। खाली list पर 0 मिलता है।',
    }.get(language)
    if text is None:
        return None
    return text + '\n\n```python\ndef total(numbers):\n    return sum(numbers)\n\nprint(total([2, 4, 6]))\n```'


SQL_TOPIC = re.compile(r'\b(sql|postgres\w*|mysql|sqlite)\b', re.I)
ASKS_QUERY = re.compile(r'\bquer(y|ies)\b|\bexample\b|udaharan|उदाहरण', re.I)
# The learner named a write or schema statement; a SELECT would not answer that request.
OTHER_STATEMENT = re.compile(r'\b(insert|update|delete|create|drop|alter|truncate)\b', re.I)
SQL_SELECT_EXAMPLE = 'SELECT name, age\nFROM students\nWHERE age >= 18\nORDER BY name;'


def requested_sql_query(question, topic, answer, language):
    """A prepared SELECT example when a SQL query example was asked for and the draft has no SELECT.

    Live run 2026-12-01: "What is SQL?" then "Give me one example query for it." resolved to SQL,
    but qwen2.5:3b answered with CREATE TABLE / INSERT only. The draft is kept (it is valid SQL);
    the query the learner asked for is added. topic is the follow-up-resolved text
    (retrieval_query), so "it" counts as SQL only when the earlier turn was about SQL.
    """
    if not (ASKS_QUERY.search(question) and SQL_TOPIC.search(topic or question)):
        return None
    if OTHER_STATEMENT.search(question) or re.search(r'\bselect\b', answer, re.I):
        return None
    text = {
        'en': 'The draft did not include a query that reads data. This prepared example uses SELECT: it returns the '
              'name and age of every student aged 18 or more, sorted by name.',
        'hinglish': 'Pehle answer mein data padhne wali query nahi thi. Yeh taiyar example SELECT use karta hai: '
                    '18 ya usse zyada umar wale har student ka name aur age, name ke order mein deta hai.',
        'hi': 'पहले उत्तर में data पढ़ने वाली query नहीं थी। यह तैयार उदाहरण SELECT का उपयोग करता है: '
              '18 या उससे अधिक उम्र के हर student का name और age, name के क्रम में देता है।',
    }.get(language)
    if text is None:
        return None
    return f'{text}\n\n```sql\n{SQL_SELECT_EXAMPLE}\n```'


def practice(question, language):
    dictionary = bool(re.search(r'dict|dictionary|डिक्शनरी', question, re.I))
    loop = bool(re.search(r'\bloop|लूप', question, re.I))
    if not (dictionary or loop):
        return None
    if dictionary:
        data, expected = 'marks = {"Asha": 70, "Ravi": 85}', 'Asha: 70\nRavi: 85'
        task = {'en': 'Print each name and its mark, in insertion order, with a colon and one space between them.',
                'hinglish': 'Har naam aur uske marks ko insertion order mein print karo. Naam ke baad colon aur ek space rakho.',
                'hi': 'हर नाम और उसके अंक उसी क्रम में छापिए जिसमें वे dictionary में हैं। नाम के बाद colon और एक space रखिए।'}
        hint = {'en': 'Use a loop over the dictionary items.', 'hinglish': 'Dictionary ke items par loop chalao.',
                'hi': 'Dictionary के items पर loop चलाइए।'}
        edge = 'marks = {}'
    else:
        data, expected = 'numbers = [2, 4, 6]', '4\n8\n12'
        task = {'en': 'Use a for loop to print twice each number, one result per line.',
                'hinglish': 'For loop se har number ka dugna print karo, har result alag line par.',
                'hi': 'For loop से हर संख्या का दोगुना छापिए। हर परिणाम अलग पंक्ति में होना चाहिए।'}
        hint = {'en': 'Multiply the current item by 2.', 'hinglish': 'Har item ko 2 se multiply karo.',
                'hi': 'हर item को 2 से गुणा कीजिए।'}
        edge = 'numbers = []'
    lang = language if language in task else 'en'
    empty = {'en': 'prints nothing', 'hinglish': 'kuch print nahi hona chahiye', 'hi': 'कुछ भी नहीं छपना चाहिए'}[lang]
    ask = {'en': 'Send your code and output.', 'hinglish': 'Apna code aur output bhejo.', 'hi': 'अपना code और output भेजिए।'}[lang]
    notice = {'en': 'The generated exercise failed validation; this is a prepared fallback exercise.',
              'hinglish': 'Generated exercise ki jaanch safal nahi hui; yeh pehle se taiyar fallback exercise hai.',
              'hi': 'बनाए गए अभ्यास की जाँच सफल नहीं हुई; यह पहले से तैयार किया गया वैकल्पिक अभ्यास है।'}[lang]
    return (f'_{notice}_\n\n**Task:** {task[lang]}\n\n**Starter code:**\n```python\n{data}\n# your code here\n```\n\n'
            f'**Expected output:**\n```text\n{expected}\n```\n\n**Edge case:** `{edge}`: {empty}.\n'
            f'**Hint:** {hint[lang]}\n\n{ask}')


def concept_example(concept, language, again=False):
    """A runnable example and short trace for a failed core-concept explanation."""
    if language not in ('hi', 'hinglish', 'en'):
        language = 'en'
    if concept == 'loop':
        code = 'for name in ["Asha", "Ravi"]:\n    print(name)' if again else 'for number in range(3):\n    print(number)'
        lines = {
            'en': 'A for loop repeats its body once per item. Here the items are Asha and Ravi, so each name prints on a separate line.' if again else
                  'range(3) supplies 0, 1, 2. The for loop puts each value into number and runs print once: three lines, ending at 2.',
            'hinglish': 'Jaise attendance mein har naam ek baar bolte hain, yahan for loop pehle Asha aur phir Ravi print karta hai. Dono alag lines par aate hain.' if again else
                        'range(3) se 0, 1, 2 milte hain. For loop har value ko number mein rakhta hai, phir print chalata hai. Teen lines aati hain; aakhri value 2 hai.',
            'hi': 'जैसे हाज़िरी लेते समय हर नाम एक बार बोलते हैं, यहाँ for loop पहले Asha और फिर Ravi छापता है। दोनों अलग पंक्तियों में आते हैं।' if again else
                  'range(3) से 0, 1, 2 मिलते हैं। For loop हर मान को number में रखता है और print चलाता है। तीन पंक्तियाँ छपती हैं; आखिरी मान 2 है।',
        }
    elif concept == 'recursion':
        code = 'def countdown(n):\n    if n == 0:\n        return\n    print(n)\n    countdown(n - 1)\n\ncountdown(3)'
        lines = {
            'en': 'This example accepts a non-negative integer. It prints 3, then calls itself with 2, then 1. At 0, return stops the calls. The stopping rule is the base case.',
            'hinglish': 'Is example mein input zero ya positive integer hona chahiye. Pehle 3 print hota hai, phir function khud ko 2 aur 1 ke saath call karta hai. Zero par return use rok deta hai. Yeh base case hai.',
            'hi': 'इस उदाहरण का input शून्य या धनात्मक पूर्णांक होना चाहिए। पहले 3 छपता है, फिर function खुद को 2 और 1 के साथ बुलाता है। शून्य पर return उसे रोक देता है। रुकने का यह नियम base case है।',
        }
    elif concept == 'variable':
        code = 'price = 10\nprice = price + 5\nprint(price)'
        lines = {'en': 'price first refers to 10. The next line adds 5 and assigns the result back to price. The output is 15.',
                 'hinglish': 'price pehle 10 ko refer karta hai. Agli line 5 jodkar naya result price mein rakhti hai. Output 15 hai.',
                 'hi': 'price पहले 10 को दर्शाता है। अगली पंक्ति 5 जोड़कर नया परिणाम price में रखती है। Output 15 है।'}
    elif concept == 'dictionary':
        code = 'marks = {"Asha": 70, "Ravi": 85}\nprint(marks["Asha"])'
        lines = {
            'en': 'A dictionary stores key-value pairs. The key Asha gives the value 70. Modern Python dictionaries preserve insertion order.',
            'hinglish': 'Dictionary key-value pairs rakhti hai. Asha key se 70 milta hai. Python mein keys jis order mein add hoti hain, wahi order rehta hai.',
            'hi': 'Dictionary में key-value जोड़े होते हैं। Asha key से 70 मिलता है। Python में keys जिस क्रम में जोड़ी जाती हैं, वही क्रम रहता है।',
        }
    else:
        return ''
    return f'\n\n```python\n{code}\n```\n\n{lines[language]}'
