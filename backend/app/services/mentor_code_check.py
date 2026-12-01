"""Verify Python code in Mentor answers and learner attempts by compiling and, when safe, running it.

Why: in the 24 Nov 2026 local evaluation the model published a Hindi example that raised NameError
(the assignment was commented out), a Hinglish loop whose body was not indented (IndentationError),
and an attempt review that claimed `result` was 5 when the learner's own output showed None.

What runs, and how it is contained
- Every ```python block (and untagged block that parses as Python) is compiled; compiling never runs it.
- A block is executed only if a static allowlist accepts it: no import, no names or attributes
  starting with "_", no file/eval/exec/getattr-style builtins, no input(), no huge constants.
- Execution happens in a separate interpreter (`python -I -S`) with a restricted builtins table, a
  3 second budget for the example itself (an in-process watchdog started after the interpreter is up;
  a slower interpreter start is reported as "checker busy", never as an infinite loop), output capped
  while it is produced (4,000 characters), a 256 MB memory cap and no child processes (a Windows job
  object, or rlimits elsewhere). If the cap cannot be applied the code is not run.
- At most MENTOR_CODE_MAX_CONCURRENT (default 2) checks run at once per backend process; a check that
  cannot get a slot within 1 s is skipped as "checker busy".
- MENTOR_CODE_EXECUTION=disabled turns execution off; compiling and static checks still happen.
  With APP_ENV=production execution is OFF by default (see execution_mode()).

Results are used as facts (the learner's real output) and as quality problems that trigger one
rewrite. They are heuristics about examples, not a grading engine.

Security limitation: this is not an OS security sandbox. The child runs as the service user;
there is no separate filesystem/network deny policy or low-privilege identity. The AST and
builtin restrictions reduce exposure but are not a proof against Python escape techniques.
The concurrency cap is per backend process, not across several workers or hosts. Keep execution
disabled for hostile multi-tenant use until an independently hardened execution service exists.
"""
import ast
import builtins
import copy
import json
import os
import re
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from functools import lru_cache

TIMEOUT_SECONDS = 3.0
STARTUP_ALLOWANCE = 5.0     # interpreter start on a busy host; not counted against the example
MEMORY_LIMIT = 256 * 1024 * 1024
MAX_OUTPUT = 4000
MAX_CODE = 4000

SAFE_BUILTINS = sorted('''print len range sum min max sorted reversed enumerate zip map filter list tuple dict set
frozenset str int float bool abs round isinstance issubclass type repr chr ord any all divmod pow hex bin oct format
iter next slice callable hash id object super property staticmethod classmethod __build_class__ Exception
BaseException ValueError TypeError KeyError IndexError AttributeError ZeroDivisionError NameError RuntimeError
StopIteration AssertionError ArithmeticError LookupError NotImplementedError RecursionError
UnboundLocalError'''.split())
# Real builtins that are refused (the block is then compiled but not executed).
UNSAFE_NAMES = frozenset(set(dir(builtins)) - set(SAFE_BUILTINS)) | {'__import__'}
ALLOWED_NODES = tuple(getattr(ast, name) for name in '''Module Expr Assign AugAssign AnnAssign Name Constant BinOp
UnaryOp BoolOp Compare If For While Break Continue Pass FunctionDef Return Call List Tuple Dict Set Subscript Slice
Attribute JoinedStr FormattedValue ListComp SetComp DictComp GeneratorExp comprehension IfExp Lambda arguments arg
keyword Load Store Del Delete Starred Try ExceptHandler Raise Assert ClassDef
Add Sub Mult Div FloorDiv Mod Pow LShift RShift BitOr BitXor BitAnd MatMult And Or Not Invert UAdd USub
Eq NotEq Lt LtE Gt GtE Is IsNot In NotIn'''.split() if hasattr(ast, name))

FENCE = re.compile(r'```[ \t]*([\w+-]*)[^\n]*\n(.*?)```', re.S)
PLACEHOLDER = re.compile(r'#.*\b(your code|code here|yahan|likhiye|likho|write)\b|#.*(यहाँ|यहां|लिखिए)|^\s*\.\.\.\s*$|^\s*pass\s*#', re.I | re.M)


@dataclass
class Result:
    code: str
    compiled: bool = True
    executed: bool = False
    skipped: str | None = None          # why the block was compiled but not executed
    stdout: str = ''
    exception: str | None = None        # e.g. 'NameError'
    message: str = ''
    line: int | None = None
    facts: list = field(default_factory=list)

    def error_text(self):
        if not self.exception:
            return None
        where = f' (line {self.line})' if self.line else ''
        return f'{self.exception}: {self.message}{where}'.strip()


PRODUCTION_ACK = 'not-a-sandbox-single-tenant'


def execution_mode():
    """('restricted' | 'disabled', reason). Remaining-work item 7 (25 Nov verification): the restricted
    subprocess is not a secure sandbox, so a production deployment (APP_ENV=production) runs NO learner or
    model code. An acknowledgement string cannot establish an isolation boundary.
    Compiling and static checks still run when execution is off."""
    configured = (os.getenv('MENTOR_CODE_EXECUTION') or '').strip().lower()
    if configured in ('0', 'false', 'off', 'disabled'):
        return 'disabled', 'configured off'
    production = (os.getenv('APP_ENV') or '').strip().lower() not in ('development', 'dev', 'test', 'testing')
    multi_tenant = (os.getenv('MULTI_TENANT') or '').strip().lower() in ('1', 'true', 'yes', 'on')
    if production or multi_tenant:
        return 'disabled', 'production/multi-tenant execution requires hardened isolation'
    if configured and configured != 'restricted':
        return 'disabled', 'unrecognized execution mode'
    return 'restricted', 'restricted subprocess (not a security sandbox)'


def execution_enabled():
    return execution_mode()[0] == 'restricted'


def _max_concurrent():
    try:
        return max(1, min(8, int(os.getenv('MENTOR_CODE_MAX_CONCURRENT') or 2)))
    except ValueError:
        return 2


# Aggregate cap across requests: per-process memory/time limits alone let concurrent requests multiply them.
_SLOTS = threading.BoundedSemaphore(_max_concurrent())
SLOT_WAIT_SECONDS = 1.0


def python_blocks(text):
    """Code of ```python / ```py blocks, and of untagged blocks that parse as Python statements."""
    blocks = []
    for match in FENCE.finditer(text or ''):
        tag, code = match.group(1).lower(), match.group(2)
        if tag in ('python', 'py', 'python3'):
            blocks.append(code)
        elif not tag and code.strip() and not code.lstrip().startswith('>>>'):
            try:
                tree = ast.parse(code)
            except SyntaxError:
                continue
            # Plain output such as "5" or "[1, 2]" parses as an expression; real code has a statement or call.
            if any(isinstance(node, (ast.Assign, ast.For, ast.While, ast.FunctionDef, ast.If, ast.Call))
                   for node in ast.walk(tree)):
                blocks.append(code)
    return blocks


def _unsafe(tree):
    """Why the tree must not be executed, or None."""
    for node in ast.walk(tree):
        if not isinstance(node, ALLOWED_NODES):
            return f'uses {type(node).__name__}'
        if isinstance(node, ast.Name) and (node.id.startswith('_') or node.id in UNSAFE_NAMES):
            return 'needs input' if node.id == 'input' else f'uses {node.id}'
        if isinstance(node, ast.Attribute) and node.attr.startswith('_'):
            return 'uses a private attribute'
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.decorator_list:
            return 'uses a decorator'
        if isinstance(node, ast.Constant):
            if isinstance(node.value, str) and '__' in node.value:
                return 'uses a dunder string'
            if isinstance(node.value, int) and not isinstance(node.value, bool) and abs(node.value) > 10 ** 6:
                return 'uses a very large number'
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            return 'uses exponentiation'
    return None


HARNESS = r'''
import io, json, sys, traceback
def limit():
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes as w
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = ctypes.c_void_p
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, w.DWORD]
        k.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        class Basic(ctypes.Structure):
            _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", w.DWORD),
                        ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("ActiveProcessLimit", w.DWORD),
                        ("e", ctypes.c_size_t), ("f", w.DWORD), ("g", w.DWORD)]
        class Ext(ctypes.Structure):
            _fields_ = [("Basic", Basic), ("Io", ctypes.c_ulonglong * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("h", ctypes.c_size_t), ("i", ctypes.c_size_t)]
        job = k.CreateJobObjectW(None, None)
        info = Ext()
        info.Basic.LimitFlags = 0x100 | 0x200 | 0x2000 | 0x8   # process+job memory, kill on close, process count
        info.Basic.ActiveProcessLimit = 1
        info.ProcessMemoryLimit = info.JobMemoryLimit = MEMORY
        if not job or not k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
            raise OSError("job object")
        if not k.AssignProcessToJobObject(job, k.GetCurrentProcess()):
            raise OSError("assign job")
    else:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
        resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))
try:
    limit()
except Exception as error:
    sys.__stdout__.write(json.dumps({"sandbox": "unavailable", "detail": str(error)}))
    sys.exit(0)
request = json.loads(sys.stdin.read())
import builtins as b, os, threading
safe = {name: getattr(b, name) for name in request["builtins"] if hasattr(b, name)}
class OutputLimitExceeded(BaseException):
    pass
class Capped(io.StringIO):
    # Output is capped while it is produced, so a print loop cannot fill memory before the time limit.
    def write(self, text):
        room = OUTPUT_CAP - self.tell()
        if len(text) > room:
            io.StringIO.write(self, text[:max(0, room)])
            raise OutputLimitExceeded("more than OUTPUT_CAP characters of output")
        return io.StringIO.write(self, text)
buffer = Capped()
result = {"stdout": "", "exception": None, "message": "", "line": None}
def expire():
    # The example itself ran for the full budget (the interpreter had already started): an infinite loop
    # or very slow code, not a slow interpreter start.
    sys.__stdout__.write(json.dumps({"stdout": buffer.getvalue()[:OUTPUT_CAP], "exception": "Timeout", "line": None,
                                     "message": "did not finish within RUNTIME s after starting"}))
    sys.__stdout__.flush()
    os._exit(0)
watchdog = threading.Timer(RUNTIME, expire)
watchdog.daemon = True
try:
    code = compile(request["code"], "<example>", "exec")
    sys.__stderr__.write("STARTED\n")
    sys.__stderr__.flush()
    watchdog.start()
    sys.stdout = buffer
    exec(code, {"__builtins__": safe, "__name__": "__main__"})
except BaseException as error:
    result["exception"] = type(error).__name__
    result["message"] = str(error)[:300]
    lines = [f.lineno for f in traceback.extract_tb(error.__traceback__) if f.filename == "<example>"]
    result["line"] = lines[-1] if lines else getattr(error, "lineno", None)
finally:
    watchdog.cancel()
    sys.stdout = sys.__stdout__
result["stdout"] = buffer.getvalue()[:OUTPUT_CAP]
sys.__stdout__.write(json.dumps(result))
'''


class CheckerBusy(Exception):
    """The interpreter did not even start the example in time (host overloaded). Not a code problem, and
    never cached: before 25 Nov a slow start was reported as "never finishes (infinite loop?)"."""


def _run(code):
    harness = (HARNESS.replace('MEMORY', str(MEMORY_LIMIT)).replace('OUTPUT_CAP', str(MAX_OUTPUT))
               .replace('RUNTIME', f'{TIMEOUT_SECONDS:g}'))
    env = {'SYSTEMROOT': os.environ.get('SYSTEMROOT', ''), 'PYTHONIOENCODING': 'utf-8'}
    if not _SLOTS.acquire(timeout=SLOT_WAIT_SECONDS):
        raise CheckerBusy()
    try:
        return _spawn(harness, code, env)
    finally:
        _SLOTS.release()


def _spawn(harness, code, env):
    try:
        # The example gets TIMEOUT_SECONDS of its own (in-process watchdog, started after the interpreter is up);
        # STARTUP_ALLOWANCE covers interpreter start and is the outer hard kill.
        done = subprocess.run([sys.executable, '-I', '-S', '-c', harness], input=json.dumps(
            {'code': code, 'builtins': SAFE_BUILTINS}), capture_output=True, text=True, encoding='utf-8',
            timeout=TIMEOUT_SECONDS + STARTUP_ALLOWANCE, env=env, cwd=os.path.dirname(sys.executable),
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except subprocess.TimeoutExpired as error:
        started = 'STARTED' in (error.stderr.decode('utf-8', 'replace') if isinstance(error.stderr, bytes)
                                else error.stderr or '')
        if not started:
            raise CheckerBusy()
        # Started, but even the watchdog could not report (a long C-level operation): treat as non-terminating.
        return {'exception': 'Timeout', 'message': f'did not finish within {TIMEOUT_SECONDS:g} s after starting',
                'stdout': '', 'line': None}
    except OSError:
        return None
    try:
        data = json.loads(done.stdout)
    except ValueError:
        # Killed by the memory cap, or the interpreter failed: report, never guess an output.
        return {'exception': 'CheckerError', 'message': 'checker stopped without a result; cause unknown',
                'stdout': '', 'line': None}
    return None if data.get('sandbox') == 'unavailable' else data


def check(code, execute=True):
    """Compile `code` and, when allowed and safe, run it. Returns a Result (a fresh copy; results of the
    same code are cached, because an answer is checked before and after a rewrite)."""
    try:
        return copy.deepcopy(_check_cached(code, bool(execute and execution_enabled())))
    except CheckerBusy:
        busy = copy.deepcopy(_check_cached(code, False))
        if busy.compiled:
            busy.skipped = 'checker busy'
        return busy


@lru_cache(maxsize=256)
def _check_cached(code, execute):
    result = Result(code=code)
    if len(code) > MAX_CODE:
        result.skipped = 'too long'
        return result
    try:
        tree = ast.parse(code)
        compile(tree, '<example>', 'exec')
    except SyntaxError as error:     # IndentationError and TabError are SyntaxErrors
        result.compiled = False
        result.exception, result.message, result.line = type(error).__name__, error.msg, error.lineno
        return result
    result.facts = static_facts(tree)
    reason = None if execute else 'execution disabled'
    reason = reason or _unsafe(tree)
    if reason:
        result.skipped = reason
        result.facts = []  # No claim about a stored value without a completed execution.
        return result
    data = _run(code)
    if data is None:
        result.skipped = 'resource limits unavailable'
        result.facts = []
        return result
    result.executed = True
    result.stdout = data.get('stdout') or ''
    result.exception, result.message, result.line = data.get('exception'), data.get('message') or '', data.get('line')
    if result.exception:
        result.facts = []
    return result


# ---------------------------------------------------------------------------
# Static facts about learner code (no execution needed)
# ---------------------------------------------------------------------------
IN_PLACE = {'append', 'extend', 'insert', 'remove', 'sort', 'reverse', 'clear', 'update', 'add', 'discard'}


def _returns_value(function):
    return any(isinstance(node, ast.Return) and node.value is not None for node in ast.walk(function))


def static_facts(tree):
    """Facts a beginner's code makes certain:
    - no_return: a function without `return <value>` whose call result is stored or printed returns None.
    - in_place_none: `x = x.append(...)` stores None, because in-place list methods return None."""
    facts = []
    defined = [n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    rebound = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del))}
    # A name defined twice, nested, or rebound by assignment may not be the function the call reaches:
    # no certain fact is claimed for it.
    functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)
                 and defined.count(n.name) == 1 and n.name not in rebound}
    literal_lists = set()
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and len(node.targets) == 1:
            target, call = node.targets[0], node.value
            if not isinstance(target, ast.Name):
                continue
            if (isinstance(call.func, ast.Name) and call.func.id in functions
                    and functions[call.func.id].lineno < node.lineno
                    and not functions[call.func.id].decorator_list
                    and not any(isinstance(n, (ast.Yield, ast.YieldFrom, ast.Raise)) for n in ast.walk(functions[call.func.id]))
                    and not _returns_value(functions[call.func.id])):
                body = functions[call.func.id].body
                last = body[-1] if body else None
                printed = (ast.unparse(last.value.args[0]) if isinstance(last, ast.Expr) and isinstance(last.value, ast.Call)
                           and isinstance(last.value.func, ast.Name) and last.value.func.id == 'print'
                           and len(last.value.args) == 1 else None)
                facts.append({'kind': 'no_return', 'function': call.func.id, 'variable': target.id,
                              'call': ast.unparse(call), 'printed': printed})
            elif (isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name)
                  and call.func.value.id in literal_lists
                  and call.func.attr in {'append', 'extend', 'insert', 'remove', 'sort', 'reverse', 'clear'}):
                facts.append({'kind': 'in_place_none', 'variable': target.id, 'call': ast.unparse(call),
                              'method': call.func.attr})
        # Only retain a type for an immediately preceding literal assignment. Calls, branches and
        # aliases invalidate it: a method's spelling alone never establishes its return semantics.
        literal_lists.clear()
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.List):
            literal_lists.update(t.id for t in node.targets if isinstance(t, ast.Name))
    return facts


# ---------------------------------------------------------------------------
# Answers: problems for a rewrite, and a disclosed note when a problem remains
# ---------------------------------------------------------------------------
def _intended(result, answer, question):
    """An example that is meant to fail names its exception in the prose or on the failing line."""
    if not result.exception:
        return True
    prose = re.sub(r'```.*?```', ' ', answer or '', flags=re.S) + ' ' + (question or '')
    if result.exception in prose:
        return True
    lines = result.code.splitlines()
    line = lines[result.line - 1] if result.line and 0 < result.line <= len(lines) else ''
    return bool(re.search(r'#.*\b(error|exception|fails?|galat|गलत)\b', line, re.I))


SYNTAX_DEMO = re.compile(r'\b(SyntaxError|IndentationError|TabError|syntax error|indentation error|galat syntax|'
                         r'invalid syntax)\b|सिंटैक्स', re.I)


def _intended_compile_error(result, answer, question):
    """A deliberate syntax-error demonstration: the question or the prose names a syntax/indentation error,
    or the failing line carries an "# error" comment. 25 Nov verification (Local case 6): an example
    illustrating SyntaxError was flagged as broken code although the question asked for exactly that."""
    location = (answer or '').find(result.code)
    preceding = (answer or '')[max(0, location - 200):location]
    if re.search(r'\b(corrected|fixed|working|valid|sahi)\b|ठीक किया', preceding, re.I):
        return False
    prose = re.sub(r'```.*?```', ' ', answer or '', flags=re.S) + ' ' + (question or '')
    if result.exception in prose or SYNTAX_DEMO.search(prose):
        return True
    lines = result.code.splitlines()
    line = lines[result.line - 1] if result.line and 0 < result.line <= len(lines) else ''
    return bool(re.search(r'#.*\b(error|galat|wrong)\b|#.*गलत', line, re.I))


OUTPUT_LABEL = re.compile(r'(?:\b(?:output|prints?|result|aayega|milega)\b|आउटपुट)[^\n`]{0,40}\n+\s*```[ \t]*'
                          r'(?:text|output|console|plaintext)?[ \t]*\n(.*?)```', re.I | re.S)
VALUE_COMMENT = re.compile(r'^\s*print\((.*)\)\s*#\s*(?:output:?|prints:?|→|->|=>)?\s*(.+?)\s*$', re.I)


def _norm_output(text):
    return '\n'.join(line.rstrip() for line in (text or '').strip().splitlines())


def output_claim_problem(result, answer, end):
    """A stated output that disagrees with the real output of an executed, exception-free block:
    1. an "Output:" ```text block directly after the code block (within 200 characters);
    2. `print(x)  # 5` comments, when every top-level statement is simple and each print is one line.
    Returns a problem string or None. Heuristic: only these two explicit forms are compared."""
    if not result.executed or result.exception:
        return None
    following = (answer or '')[end:end + 2400]
    shown = OUTPUT_LABEL.search(following)
    # Only a label right after this code block counts, and never one that belongs to a later code block.
    if shown is not None and shown.start() <= 200 and '```python' not in following[:shown.start()]:
        claimed, real = _norm_output(shown.group(1)), _norm_output(result.stdout)
        if claimed and claimed != real:
            return f'the stated output {claimed[:60]!r} differs from the real output {real[:60]!r}'
    try:
        tree = ast.parse(result.code)
    except SyntaxError:
        return None
    if any(not isinstance(node, (ast.Assign, ast.AugAssign, ast.Expr)) for node in tree.body):
        return None     # loops, functions and branches make the print-to-line mapping uncertain
    prints = [node for node in tree.body if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
              and isinstance(node.value.func, ast.Name) and node.value.func.id == 'print']
    real_lines = result.stdout.rstrip('\n').split('\n') if result.stdout else []
    if len(prints) != len(real_lines) or any(p.lineno != p.end_lineno for p in prints):
        return None
    source = result.code.splitlines()
    for node, real in zip(prints, real_lines):
        comment = VALUE_COMMENT.match(source[node.lineno - 1])
        if not comment:
            continue
        claimed = comment.group(2).strip().strip('`')
        try:
            ast.literal_eval(claimed)
            literal = True
        except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
            literal = False
        if not literal and re.search(r'\s', claimed):
            continue    # a prose comment ("prints the list"), not a value: only literals / single tokens are compared
        if claimed.strip('\'"') != real.strip() and claimed != real.strip():
            return f'the comment on line {node.lineno} says {claimed[:40]!r} but that line prints {real.strip()[:40]!r}'
    return None


def answer_results(answer, question='', execute=True, mode=None):
    """Check each Python block of an answer. Blocks are run cumulatively (block 2 may use block 1's
    names). Returns [(Result, problem text or None)]."""
    found, prefix = [], ''
    ends = [m.end() for m in FENCE.finditer(answer or '') if m.group(2) in python_blocks(m.group(0))]
    for index, code in enumerate(python_blocks(answer)):
        result = check(code, execute=execute)
        if result.compiled and prefix:
            joined = check(prefix + '\n' + code, execute=execute)
            if joined.executed:
                earlier = check(prefix, execute=execute)
                if earlier.stdout and joined.stdout.startswith(earlier.stdout):
                    joined.stdout = joined.stdout[len(earlier.stdout):]
                joined.code, result = code, joined
                if result.line:
                    result.line -= prefix.count('\n') + 1
        problem = None
        if not result.compiled:
            if not _intended_compile_error(result, answer, question):
                problem = f'a code example does not compile: {result.error_text()}'
        elif result.executed and result.exception == 'Timeout':
            problem = (f'a code example was still running {TIMEOUT_SECONDS:g} s after it started (an infinite loop or '
                       'very slow code)')
        elif result.executed and not _intended(result, answer, question):
            problem = f'a code example raises {result.error_text()} when run'
        elif mode != 'practice' and index < len(ends):
            # Practice "expected output" describes the learner's finished program, not the starter.
            problem = output_claim_problem(result, answer, ends[index])
        # An intentional exception is valid teaching content, but replaying it would
        # prevent later blocks from running. Only successful blocks supply context.
        if result.compiled and result.executed and not result.exception:
            prefix = (prefix + '\n' + code).strip()
        found.append((result, problem))
    return found


def problems(answer, question='', mode=None):
    """Quality problems for one rewrite: code that does not compile or raises unexpectedly, and
    practice starter code that is a full program contradicting its own expected output."""
    found = [problem for _, problem in answer_results(answer, question, mode=mode) if problem]
    if mode == 'practice':
        found += practice_problems(answer)
    return found


EXPECTED_BLOCK = re.compile(r'(?:expected output|apekshit output|अपेक्षित (?:output|आउटपुट))[^\n`]*\n+\s*```[^\n]*\n(.*?)```',
                            re.I | re.S)


def practice_problems(answer):
    blocks = python_blocks(answer)
    if not blocks:
        return []
    starter = blocks[0]
    result = check(starter)
    expected = EXPECTED_BLOCK.search(answer)
    printed = result.executed and not result.exception and result.stdout.strip()
    # A starter that prints the expected output is a solution even if it also carries a "# your code here" line.
    if printed and expected and result.stdout.strip() == expected.group(1).strip():
        return ['the starter code already prints the expected output (it is a solution, not a starter)']
    if printed and expected and not PLACEHOLDER.search(starter):
        return ['the starter code is a complete program whose output contradicts the expected output; give starter '
                'data with a "# your code here" line instead']
    try:
        tree = ast.parse(starter)
        data_only = all(isinstance(n, ast.Assign) and _literal(n.value) for n in tree.body)
    except SyntaxError:
        data_only = False
    if not data_only:
        return ['the starter could not be verified as unsolved; give only literal input data and a placeholder']
    if not PLACEHOLDER.search(starter):
        return ['the starter needs an explicit placeholder for the learner to complete']
    return []


def _starter_match(answer):
    """The FENCE match of the practice starter (the first Python block), or None."""
    for match in FENCE.finditer(answer or ''):
        tag, code = match.group(1).lower(), match.group(2)
        if tag in ('python', 'py', 'python3') or (not tag and code in python_blocks(match.group(0))):
            return match
    return None


def _literal(node):
    try:
        ast.literal_eval(node)
        return True
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return False


STARTER_NOTE = {
    'en': ('_Automatic check: the generated starter code already contained a solution, so only its input data is shown. '
           'Write the rest of the program yourself._'),
    'hinglish': ('_Automatic check: generated starter code mein pehle se solution tha, isliye sirf input data dikhaya gaya '
                 'hai. Baaki program khud likho._'),
    'hi': ('_स्वचालित जाँच: बनाए गए starter code में पहले से हल था, इसलिए केवल input data दिखाया गया है। बाकी program '
           'खुद लिखिए।_'),
}
PLACEHOLDER_LINE = {'en': '# your code here', 'hinglish': '# yahan apna code likho', 'hi': '# अपना code यहाँ लिखिए'}


def neutralize_starter(answer, language='en'):
    """Replace a solved/contradictory practice starter with its literal input data and a placeholder line.

    25 Nov verification: the loop-practice starter already solved the exercise; the rewrite failed too and the
    solution was published. When practice_problems() still reports the starter after the rewrite, only the
    top-level assignments of literal data are kept (`marks = [70, 80]`), followed by a "# your code here"
    line, and a disclosed note says why. Returns (answer, changed)."""
    if not practice_problems(answer):
        return answer, False
    match = _starter_match(answer)
    if match is None:
        return answer, False
    try:
        tree = ast.parse(match.group(2))
    except SyntaxError:
        return answer, False
    lines = match.group(2).splitlines()
    kept = []
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None and _literal(node.value):
            kept.extend(lines[node.lineno - 1:node.end_lineno])
    placeholder = PLACEHOLDER_LINE.get(language) or PLACEHOLDER_LINE['en']
    starter = '\n'.join(kept + [placeholder]) + '\n'
    fence_head = match.group(0)[:match.group(0).index('\n') + 1]
    replaced = answer[:match.start()] + fence_head + starter + '```' + answer[match.end():]
    note = STARTER_NOTE.get(language) or STARTER_NOTE['en']
    return replaced.rstrip() + '\n\n' + note, True


# Parts a practice task needs to be solvable as stated (checked after the rewrite, disclosed if missing).
EDGE_LABEL = re.compile(r'edge case|doosra case|dusra case|दूसरा मामला|edge', re.I)


def practice_gaps(answer):
    """Why a practice task is underspecified: no expected output block, an empty one, or no edge case."""
    gaps = []
    if len(python_blocks(answer)) > 1:
        gaps.append('multiple Python blocks may expose a solution')
    expected = EXPECTED_BLOCK.search(answer or '')
    if not expected:
        gaps.append('no expected output block')
    elif not expected.group(1).strip():
        gaps.append('empty expected output')
    if not EDGE_LABEL.search(answer or ''):
        gaps.append('no edge case')
    if re.search(r'percent|percentage|प्रतिशत', answer or '', re.I) and not re.search(
            r'out of|maximum|denominator|total possible|full marks|100|कुल|अधिकतम', answer or '', re.I):
        gaps.append('percentage denominator is unspecified')
    return gaps


GAPS_NOTE = {
    'en': '_Automatic check: this exercise is incomplete ({gaps}). Ask me for the missing part before you start._',
    'hinglish': '_Automatic check: yeh exercise adhoori hai ({gaps}). Shuru karne se pehle missing part maango._',
    'hi': '_स्वचालित जाँच: यह अभ्यास अधूरा है ({gaps})। शुरू करने से पहले छूटा हुआ हिस्सा माँगिए।_',
}


def practice_gaps_note(answer, language='en'):
    gaps = practice_gaps(answer)
    return (GAPS_NOTE.get(language) or GAPS_NOTE['en']).format(gaps=', '.join(gaps)) if gaps else None


NOTE = {
    'en': '_Automatic check: the code example above raises `{error}` when run. Fix that line before using it._',
    'hinglish': '_Automatic check: upar wala code example run karne par `{error}` deta hai. Use karne se pehle woh line theek karo._',
    'hi': '_स्वचालित जाँच: ऊपर का code example चलाने पर `{error}` देता है। इस्तेमाल से पहले वह line ठीक करें।_',
}


OUTPUT_NOTE = {
    'en': '_Automatic check: {problem}. Trust the real output when you run it._',
    'hinglish': '_Automatic check: {problem}. Run karke jo real output aaye, usi par bharosa karo._',
    'hi': '_स्वचालित जाँच: {problem}। चलाने पर जो असली output आए, उसी पर भरोसा करें।_',
}
COMPILE_NOTE = {
    'en': '_Automatic check: the code example above does not compile (`{error}`). Fix it before using it._',
    'hinglish': '_Automatic check: upar wala code example compile nahi hota (`{error}`). Use karne se pehle theek karo._',
    'hi': '_स्वचालित जाँच: ऊपर का code example compile नहीं होता (`{error}`)। इस्तेमाल से पहले ठीक करें।_',
}


def remaining_note(answer, question, language, mode=None):
    """A disclosed warning for a code problem that survived the rewrite (never silently published)."""
    for result, problem in answer_results(answer, question, mode=mode):
        if not problem:
            continue
        if not result.compiled:
            return (COMPILE_NOTE.get(language) or COMPILE_NOTE['en']).format(error=result.error_text())
        if result.exception:
            return (NOTE.get(language) or NOTE['en']).format(error=result.error_text())
        return (OUTPUT_NOTE.get(language) or OUTPUT_NOTE['en']).format(problem=problem)
    return None


# ---------------------------------------------------------------------------
# Learner attempts (review mode)
# ---------------------------------------------------------------------------
CODE_LINE = re.compile(r'^\s*(def |class |for |while |if |elif |else\s*:|try\s*:|except\b|return\b|print\(|import |from \w|'
                       r'[A-Za-z_]\w*(\[[^\]]*\])?\s*([+\-*/%]|//)?=(?!=)|[A-Za-z_][\w.]*\(.*\)\s*(#.*)?$)')


def unfenced_code(text):
    """Python pasted without ``` fences: the longest run of consecutive code-like lines (indented lines continue
    a run) that parses as Python with at least two statements. None when the text has fences or no such run.
    Limit: prose lines inside the code, or code split by prose, are not recovered; that is disclosed."""
    if not text or '```' in text:
        return None
    best, run = [], []
    for line in text.splitlines():
        if CODE_LINE.match(line) or (run and line.strip() and line[:1] in ' \t'):
            run.append(line)
            continue
        if len(run) > len(best):
            best = run
        run = []
    if len(run) > len(best):
        best = run
    code = '\n'.join(best)
    if len(best) < 2:
        return None
    try:
        tree = ast.parse(code)
    except SyntaxError:
        # A contiguous, visibly indented control structure is still learner code when it has a
        # syntax error. Do not require the very property the learner needs help fixing.
        return code + '\n' if re.match(r'\s*(for |while |if |def |class |try:)', best[0]) and any(
            line.startswith((' ', '\t')) for line in best[1:]) else None
    return code + '\n' if len(tree.body) >= 2 or any(isinstance(n, (ast.For, ast.While, ast.FunctionDef)) for n in tree.body) else None


def learner_source(text):
    """'fenced', 'unfenced' or None: how the learner's code was found."""
    if python_blocks(text):
        return 'fenced'
    return 'unfenced' if unfenced_code(text) else None


def learner_results(question):
    if not python_blocks(question):
        code = unfenced_code(question)
        if code:
            question = question + '\n\n```python\n' + code + '```'
    return [result for result, _ in answer_results(question, question)]


SOURCE_NOTE = {
    'unfenced': {
        'en': ('_Automatic check: your code was not inside a code block, so I extracted the Python lines and checked those. '
               'If any part is missing, paste the whole program inside a code block._'),
        'hinglish': ('_Automatic check: aapka code code block mein nahi tha, isliye maine Python lines nikaal kar check '
                     'ki. Agar kuch chhoot gaya ho, poora program code block ke andar paste karo._'),
        'hi': ('_स्वचालित जाँच: आपका code, code block में नहीं था, इसलिए मैंने Python lines निकालकर जाँचीं। अगर कुछ छूट '
               'गया हो, तो पूरा program code block के अंदर paste करें।_'),
    },
    'none': {
        'en': ('_Automatic check: I could not find runnable Python in your message, so this review is not checked against '
               'real output. Paste your code inside a code block for a checked review._'),
        'hinglish': ('_Automatic check: aapke message mein runnable Python nahi mila, isliye yeh review real output se '
                     'check nahi hua. Checked review ke liye code code block ke andar paste karo._'),
        'hi': ('_स्वचालित जाँच: आपके संदेश में चलने लायक Python नहीं मिला, इसलिए यह review असली output से नहीं जाँचा गया। '
               'जाँचे हुए review के लिए code code block के अंदर paste करें।_'),
    },
    'not_run': {
        'en': ('_Automatic check: your code was compiled but not run ({reason}), so statements about its output are '
               'reasoning, not a verified result._'),
        'hinglish': ('_Automatic check: aapka code compile hua par run nahi hua ({reason}), isliye output ke baare mein '
                     'baatein reasoning hain, verified result nahi._'),
        'hi': ('_स्वचालित जाँच: आपका code compile हुआ पर चलाया नहीं गया ({reason}), इसलिए output के बारे में बातें '
               'अनुमान हैं, जाँचा हुआ परिणाम नहीं।_'),
    },
}


def source_note(kind, results, language='en'):
    """Disclose the limits of what was checked: unfenced extraction, no code found, or code compiled but not run."""
    if kind in ('unfenced', 'none'):
        return SOURCE_NOTE[kind].get(language) or SOURCE_NOTE[kind]['en']
    skipped = next((r.skipped for r in results or [] if r.compiled and not r.executed and r.skipped), None)
    if skipped:
        template = SOURCE_NOTE['not_run'].get(language) or SOURCE_NOTE['not_run']['en']
        return template.format(reason=skipped)
    return None


def learner_prompt(results):
    """VERIFIED facts about the learner's code for the review prompt."""
    lines = []
    for index, result in enumerate(results, 1):
        name = f'Block {index}' if len(results) > 1 else "The learner's code"
        if not result.compiled:
            lines.append(f'{name} does not compile: {result.error_text()}.')
            continue
        if result.executed:
            shown = result.stdout.rstrip('\n') or '(nothing)'
            lines.append(f'{name} was run by the application in a restricted subprocess checker. Its exact printed output is:\n'
                         f'```text\n{shown}\n```')
            lines.append(f'It stopped with {result.error_text()}.' if result.exception else 'It raised no exception.')
        for fact in result.facts:
            if fact['kind'] == 'no_return':
                lines.append(f"`{fact['function']}` has no `return` statement, so `{fact['call']}` returns None and "
                             f"`{fact['variable']}` holds None.")
            elif fact['kind'] == 'in_place_none':
                lines.append(f"`{fact['call']}` changes the list in place and returns None, so `{fact['variable']}` "
                             'becomes None.')
    if not lines:
        return None
    return ('VERIFIED FACTS ABOUT THE LEARNER\'S CODE (computed by the application; they are correct - base your '
            'trace on them and never contradict them):\n' + '\n'.join(lines))


VALUE_CLAIM = r'\b(is|=|equals?|holds?|stores?|contains?|becomes?|gets?|assigned|has the value|prints?|outputs?|shows?)\b'


def contradiction_checker(results):
    """Reject sentences that give a no-return/in-place variable a non-None value ("`result` is 5")."""
    variables = {fact['variable'] for r in results for fact in r.facts}
    if not variables:
        return None
    pattern = re.compile(r'`?\b(' + '|'.join(map(re.escape, variables)) + r')\b`?[^.\n]{0,40}?' + VALUE_CLAIM +
                         r'[^.\n]{0,25}?`?(-?\d+(\.\d+)?|True|False|\[[^\]]*\]|\'[^\']*\'|"[^"]*")`?')

    def reject(sentence, parent=''):
        if 'None' in sentence or re.search(r'\b(return\w*|would|should|instead|after (you|the fix)|if you)\b', sentence, re.I):
            return False
        return bool(pattern.search(sentence))
    return reject


FACT_NOTE = {
    'no_return': {
        'en': 'Verified: `{function}` has no `return` statement, so `{call}` returns `None`{printed_en}. `{variable}` '
              'therefore holds `None`, which is why `print({variable})` shows `None`. {fix_en}',
        'hinglish': 'Verified: `{function}` mein `return` statement nahi hai, isliye `{call}` `None` return karta hai'
                    '{printed_hl}. Isliye `{variable}` mein `None` hai, aur `print({variable})` `None` dikhata hai. {fix_hl}',
        'hi': 'जाँचा हुआ तथ्य: `{function}` में `return` statement नहीं है, इसलिए `{call}` `None` लौटाता है{printed_hi}। '
              'इसलिए `{variable}` में `None` है और `print({variable})` `None` दिखाता है। {fix_hi}',
    },
    'in_place_none': {
        'en': 'Verified: `{call}` changes the list in place and returns `None`, so `{variable}` becomes `None`. Call the '
              'method on its own line instead of assigning its result.',
        'hinglish': 'Verified: `{call}` list ko wahi badal deta hai aur `None` return karta hai, isliye `{variable}` `None` '
                    'ban jaata hai. Method ko alag line par call karo, uska result assign mat karo.',
        'hi': 'जाँचा हुआ तथ्य: `{call}` list को वहीं बदलता है और `None` लौटाता है, इसलिए `{variable}` `None` हो जाता है। '
              'Method को अलग line पर call करें, उसका result assign न करें।',
    },
}


def fact_note(results, answer, language):
    """The verified fact, added when the answer does not already state it (mentions return / None correctly)."""
    notes = []
    for result in results:
        for fact in result.facts:
            if fact['kind'] == 'no_return' and re.search(r'\breturn\b', answer) and 'None' in answer:
                continue
            if fact['kind'] == 'in_place_none' and 'None' in answer and fact['method'] in answer:
                continue
            template = FACT_NOTE[fact['kind']].get(language) or FACT_NOTE[fact['kind']]['en']
            printed = fact.get('printed')
            notes.append(template.format(
                **fact,
                printed_en=f' after printing `{printed}`' if printed else '',
                printed_hl=f' (`{printed}` sirf print hota hai)' if printed else '',
                printed_hi=f' (`{printed}` केवल print होता है)' if printed else '',
                fix_en=f'To get the value back, write `return {printed}` instead of `print({printed})`.' if printed else
                       'Add a `return` statement that returns the value.',
                fix_hl=f'Value wapas paane ke liye `print({printed})` ki jagah `return {printed}` likho.' if printed else
                       'Value wapas dene ke liye `return` statement likho.',
                fix_hi=f'Value वापस पाने के लिए `print({printed})` की जगह `return {printed}` लिखें।' if printed else
                       'Value वापस देने के लिए `return` statement लिखें।'))
    return '\n\n'.join(notes) or None
