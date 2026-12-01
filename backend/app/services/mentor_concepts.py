"""Curated concept knowledge for the AI Mentor, plus a deterministic acronym guard.

Why this exists: small models confidently invent expansions for technical acronyms (a local 3B
model answered "RAG means Relevance, Accuracy, and Generality"). Two layers address it:

1. CONCEPTS are short, reviewed explanations synced into the Mentor knowledge base (title prefix
   "Concept: ") so retrieval can ground definition questions and the answer can cite them. Each
   entry names a reference page that was opened on REVIEWED_ON and supports its key facts.
2. ACRONYMS is a fixed table of expansions used to (a) remove sentences that expand a known
   acronym incorrectly and (b) state the correct expansion first when the student asks what an
   acronym is and the answer does not contain it.

Editorial rules: plain language, no statistics, no version claims that age quickly unless the
reference states them, and every entry stays within what its reference supports.
"""
import re

REVIEWED_ON = '2026-11-23'
CONCEPT_PREFIX = 'Concept: '

# (title, reference URL, Markdown body)
CONCEPTS = [
    ('Retrieval-Augmented Generation (RAG)', 'https://www.ibm.com/think/topics/retrieval-augmented-generation', '''
RAG stands for Retrieval-Augmented Generation. It is a technique for building AI applications in which a system first retrieves relevant information from a collection of documents and then gives that information to a large language model (LLM) together with the question, so the model generates an answer grounded in those documents.

How a RAG pipeline works:
1. Indexing: documents are split into chunks, and each chunk is turned into an embedding (a vector of numbers) and stored, often in a vector database.
2. Retrieval: when a question arrives, it is embedded too, and the most similar chunks are found.
3. Augmentation: the retrieved chunks are added to the prompt as context.
4. Generation: the language model writes the answer using that context, ideally citing which source supported each claim.

Why it is used: an LLM only knows its training data up to a cutoff date and can hallucinate (state wrong facts confidently). RAG lets the model use current, private or domain-specific documents without retraining, and citations let readers check claims.

Example: a college help-desk bot receives "What is the last date to pay semester fees?". It retrieves the paragraph from the official fee circular and answers from it, citing the circular, instead of guessing.

RAG versus fine-tuning: fine-tuning changes the model's weights by training it on extra examples; RAG leaves the model unchanged and supplies knowledge at question time. They can be combined.
'''),
    ('Jython (Python on the Java Virtual Machine)', 'https://www.jython.org/', '''
Jython is an implementation of the Python programming language written in Java. Jython programs run on the Java Virtual Machine (JVM), and Python code running in Jython can import and use Java classes directly, for example `from java.lang import System`.

Typical uses: embedded scripting inside Java applications (letting users write Python scripts for a Java program), interactively experimenting with or debugging Java libraries, and mixing Python and Java in one application.

Important limitation: the current Jython release line (Jython 2.7.x) supports only Python 2 (the Python 2.7 language). Work towards Python 3 support happens in the project's GitHub repository, so check jython.org for the current status. Modern Python 3 code and many C-extension libraries (such as NumPy) do not run on Jython.

Other Python implementations: CPython is the standard reference implementation written in C (what most people install from python.org); PyPy is an implementation with a just-in-time compiler; IronPython runs on .NET.
'''),
    ('Python programming language', 'https://docs.python.org/3/faq/general.html', '''
Python is a high-level, general-purpose programming language known for readable code. It uses indentation to mark code blocks, is dynamically typed (variables do not declare types), manages memory automatically, and comes with a large standard library.

Python was created by Guido van Rossum, and its first version was released in 1991. It supports several programming styles: procedural, object-oriented and functional.

Common uses: backend web development (Django, Flask, FastAPI), data analysis (pandas), machine learning and AI (scikit-learn, PyTorch), automation and scripting, and teaching programming.

How it runs: the standard implementation, CPython, compiles source code to bytecode and runs it on a virtual machine, which is why Python is often described as interpreted.

Example:
```python
marks = [72, 85, 90]
print(sum(marks) / len(marks))  # average: 82.33...
```
'''),
    ('Object-oriented programming (OOP)', 'https://docs.python.org/3/tutorial/classes.html', '''
Object-oriented programming (OOP) is a way of organising programs around objects: bundles of data (attributes) and behaviour (methods). A class is a blueprint; an object (instance) is one thing built from that blueprint.

The four commonly taught principles:
- Encapsulation: keep an object's data and the methods that work on it together, and control access to the data.
- Abstraction: expose a simple interface and hide internal details.
- Inheritance: a child class reuses and extends a parent class.
- Polymorphism: different classes respond to the same method call in their own way.

Real-world example: a food-delivery app. `Order` is a class; each placed order is an object with attributes such as items and status, and methods such as `cancel()`. `ExpressOrder(Order)` inherits from `Order` and overrides `delivery_time()`.

```python
class Order:
    def __init__(self, items):
        self.items = items
        self.status = "placed"

    def cancel(self):
        self.status = "cancelled"

class ExpressOrder(Order):
    def delivery_time(self):
        return "20 minutes"
```
'''),
    ('Python lists versus tuples', 'https://docs.python.org/3/tutorial/datastructures.html', '''
Lists and tuples are both ordered sequences in Python that can hold items of any type and support indexing and slicing.

The key difference is mutability:
- A list is mutable: you can add, remove or change items after creating it (`append`, `remove`, `items[0] = ...`). Lists are written with square brackets: `[1, 2, 3]`.
- A tuple is immutable: once created, its items cannot be reassigned. Tuples are written with parentheses, or just commas: `(1, 2, 3)`. A one-item tuple needs a trailing comma: `(5,)`.

When to use which: use a list for a collection that changes (a shopping cart); use a tuple for a fixed group of values (a date as (day, month, year), or coordinates). Because tuples are immutable, a tuple of immutable values can be used as a dictionary key; a list cannot.

```python
cart = ["pen", "book"]
cart.append("bag")      # works
point = (3, 4)
# point[0] = 5          # TypeError: 'tuple' object does not support item assignment
```
'''),
    ('Python decorators', 'https://peps.python.org/pep-0318/', '''
A decorator in Python is a function that takes another function and returns a new function, usually one that adds behaviour before or after calling the original. The `@name` syntax above a function definition applies it: writing `@timer` above `def work():` means the same as `work = timer(work)`.

Everyday analogy: gift wrapping. The gift (your function) stays the same, but the wrapping adds something around it.

```python
def shout(func):
    def wrapper():
        result = func()
        return result.upper()
    return wrapper

@shout
def greet():
    return "hello"

print(greet())  # HELLO
```

Step by step: Python defines `greet`, passes it to `shout`, and stores the returned `wrapper` under the name `greet`. Calling `greet()` runs `wrapper`, which calls the original function and changes its result.

Common uses: logging, timing, checking permissions, caching (`functools.lru_cache`), and web routes in frameworks such as Flask (`@app.route`) and FastAPI (`@app.get`).
'''),
    ('Large language models (LLMs), tokens and hallucination', 'https://huggingface.co/learn/llm-course/chapter1/1', '''
A large language model (LLM) is a neural network, usually based on the transformer architecture, trained on very large amounts of text to predict the next token. This lets it answer questions, summarise, translate and write code.

Tokens: models read and write text in small pieces called tokens (a word or part of a word). Context limits and API prices are counted in tokens.

Knowledge cutoff: a model only knows what was in its training data, which ends at a cutoff date.

Hallucination: an LLM can produce fluent, confident statements that are false, such as an invented definition or reference, because it generates likely text rather than looking facts up. Ways to reduce it include retrieval-augmented generation (RAG), asking the model to cite sources, and checking important facts.
'''),
    ('Embeddings and vector databases', 'https://www.ibm.com/think/topics/vector-database', '''
An embedding is a list of numbers (a vector) that represents a piece of text, an image or other data so that items with similar meanings get vectors that are close together.

Similarity is often measured with cosine similarity. For example, "How do I reset my password?" and "I forgot my login password" have nearby embeddings even though they share few words.

A vector database stores embeddings and quickly finds the stored vectors most similar to a query vector. Vector search is the retrieval step in many retrieval-augmented generation (RAG) systems, and it also powers semantic search and recommendations.
'''),
    ('REST APIs and HTTP methods', 'https://developer.mozilla.org/en-US/docs/Glossary/REST', '''
An API (Application Programming Interface) is a defined way for programs to talk to each other. A web API is usually reached over HTTP.

REST (Representational State Transfer) is an architectural style for web APIs. Resources are identified by URLs (for example `/students/42`) and handled with standard HTTP methods:
- GET reads a resource (it should not change data).
- POST creates a new resource.
- PUT replaces a resource; PATCH updates part of it.
- DELETE removes a resource.

Responses carry status codes: 200 OK, 201 Created, 400 Bad Request, 401 Unauthorized (not logged in), 403 Forbidden (not allowed), 404 Not Found, 500 Internal Server Error. Bodies are commonly JSON.

Python backend frameworks for building APIs include FastAPI, Django (with Django REST framework) and Flask.
'''),
    ('Fine-tuning a language model', 'https://www.ibm.com/think/topics/fine-tuning', '''
Fine-tuning means taking a pre-trained model and training it further on a smaller, task-specific dataset so it adapts to a particular task, style or domain. It changes the model's weights.

Compared with retrieval-augmented generation (RAG): RAG keeps the model unchanged and supplies relevant documents at question time, which makes it easier to update knowledge and to cite sources. Fine-tuning is better suited to teaching a consistent format, tone or specialised behaviour. Many systems combine both.
'''),
]


def concept_documents():
    """(title, origin, Markdown content) for the knowledge sync."""
    return [(CONCEPT_PREFIX + title, url,
             f'# {title}\n\n{body.strip()}\n\nReference: {url} (reviewed by Trialshopy on {REVIEWED_ON}).')
            for title, url, body in CONCEPTS]


# ---------------------------------------------------------------------------------------------
# Acronym guard
# ---------------------------------------------------------------------------------------------
# Acronym -> accepted expansions, in the computing / AI sense a learning platform means.
ACRONYMS = {
    'RAG': ('Retrieval-Augmented Generation',),
    'LLM': ('Large Language Model',),
    'NLP': ('Natural Language Processing',),
    'OOP': ('Object-Oriented Programming',),
    'API': ('Application Programming Interface',),
    'REST': ('Representational State Transfer',),
    'SQL': ('Structured Query Language',),
    'HTTP': ('Hypertext Transfer Protocol', 'HyperText Transfer Protocol'),
    'JSON': ('JavaScript Object Notation',),
    'ORM': ('Object-Relational Mapping', 'Object-Relational Mapper'),
    'CRUD': ('Create, Read, Update, Delete', 'Create, Read, Update and Delete'),
    'JVM': ('Java Virtual Machine',),
    'GPU': ('Graphics Processing Unit',),
    'CPU': ('Central Processing Unit',),
    'JWT': ('JSON Web Token',),
    'DSA': ('Data Structures and Algorithms',),
    'GPT': ('Generative Pre-trained Transformer',),
    'CNN': ('Convolutional Neural Network',),
    'RNN': ('Recurrent Neural Network',),
}
# Words such as "and" or "&" carry no letters of the acronym.
_FILLER = re.compile(r'\b(and|or|of|the|for)\b|&', re.IGNORECASE)


def _canon(phrase):
    return re.sub(r'[^a-z]', '', _FILLER.sub(' ', phrase.lower()))


_ACCEPTED = {acronym: {_canon(e) for e in expansions} for acronym, expansions in ACRONYMS.items()}
_WORD = r"[A-Z][A-Za-z]*(?:-[A-Za-z]+)*"
_PHRASE = rf"{_WORD}(?:(?:,\s*|\s+|\s*-\s*)(?:(?:and|or|&)\s+)?{_WORD}){{1,5}}"


def _patterns(acronym):
    forward = re.compile(
        rf"\b{acronym}s?\b[*_\"'”’]*\s*(?:\(|:|-|–|—|=|,\s*(?:or|i\.e\.)\s+|\s+(?:stands for|means|is short for|is an "
        rf"acronym for|is an abbreviation for|refers to|(?:full form|ka full form) (?:is|hai)))\s*[*_\"'“‘]*({_PHRASE})")
    backward = re.compile(rf"({_PHRASE})[*_\"'”’]*\s*\(\s*{acronym}s?\s*\)")
    return forward, backward


_PATTERNS = {acronym: _patterns(acronym) for acronym in ACRONYMS}


def wrong_expansions(text):
    """Return [(acronym, phrase)] for every known acronym the text expands incorrectly.

    Only clear expansion forms are checked ("RAG stands for ...", "RAG (...)", "... (RAG)"); a
    phrase counts as correct when its letters match an accepted expansion, ignoring case,
    punctuation and filler words."""
    found = []
    for acronym, (forward, backward) in _PATTERNS.items():
        if acronym not in text:
            continue
        for pattern in (forward, backward):
            for match in pattern.finditer(text):
                phrase = match.group(1)
                canon = _canon(phrase)
                # Accept a correct expansion followed by extra words ("Retrieval-Augmented Generation Systems").
                if any(canon.startswith(ok) or ok.startswith(canon) and len(canon) >= len(ok) for ok in _ACCEPTED[acronym]):
                    continue
                # Ignore phrases that are not an expansion attempt (fewer letters than the acronym has words).
                if len(re.findall(_WORD, phrase)) < max(2, len(acronym) - 1):
                    continue
                found.append((acronym, phrase))
    return found


def acronym_checker():
    """reject(sentence, parent) for mentor_grounding.drop_sentences: drops wrong expansions."""
    def reject(sentence, parent):
        return bool(wrong_expansions(sentence))
    return reject


ASKED = re.compile(r"\b(?:what(?:'s| is| are| does)|define|meaning of|full form|expand|stands? for)\b"
                   r"|\b(?:kya (?:hai|hota|hoti)|matlab)\b", re.IGNORECASE)


def asked_acronyms(question):
    """Known acronyms the student asks to have defined ("What is RAG?", "RAG kya hai")."""
    question = question or ''
    if ASKED.search(question):
        return [a for a in ACRONYMS if re.search(rf'\b{a}s?\b', question, re.IGNORECASE)]
    # "Explain APIs in simple terms", "API क्या है?": the acronym is the thing to be explained.
    return [a for a in ACRONYMS
            if re.search(rf'\bexplain\s+(?:to me\s+)?(?:what\s+)?(?:an?\s+|the\s+)?{a}s?(?:\s*$|\s*[.?!,]|\s+(?:in|like|to|'
                         rf'with|simply|briefly|for)\b)|\b{a}s?\s+क्या', question,
                         re.IGNORECASE)]


def definition_note(question, answer, language='en'):
    """A one-line correct expansion to place before the answer when the student asked what a known
    acronym means and the (validated) answer does not contain an accepted expansion. Returns None
    when no note is needed."""
    notes = []
    canon_answer = _canon(answer)
    for acronym in asked_acronyms(question):
        if any(ok in canon_answer for ok in _ACCEPTED[acronym]):
            continue
        expansion = ACRONYMS[acronym][0]
        notes.append(f'**{acronym}** ka full form hai **{expansion}**.' if language == 'hinglish'
                     else f'**{acronym}** का पूरा नाम **{expansion}** है।' if language == 'hi'
                     else f'**{acronym}** stands for **{expansion}**.')
    return ' '.join(notes) or None
