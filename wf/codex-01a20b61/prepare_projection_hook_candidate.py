"""Create an immutable CACHE candidate; never write the shared qualifying tool."""
from pathlib import Path
import ast
import difflib
import hashlib
import json

C = Path('C:/Users/NSDAA/CRYPTO')
LIVE = C / '_wf/claude-85437152/pregate.py'
OUT = C / '.cache/integration/p6-pregate-hook-preparation-01a20b61'
SOURCE = C / '.cache/integration/p5-closure-20261123/strict-projection-guard-20261124'
BEFORE = 'e6e5fadc11c6a72a6a7b4fca14ec96363eb727267b67009c53a0a6696d384628'
MODULE = '88a43925104dd7a1b6b1494a8f3afded66164623f836db9a13348ab82a6a6210'

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

raw = LIVE.read_bytes()
assert sha(raw) == BEFORE and not OUT.exists()
module_raw = (SOURCE / 'strict_projection_guard.py').read_bytes()
assert sha(module_raw) == MODULE
delivery_raw = (SOURCE / 'delivery.json').read_bytes()
assert sha(delivery_raw) == 'b169b8991817e051733df52b0cee49e479cfb477f535c8e1b4f521101c69b620'
text = raw.decode('utf-8')
changes = []

def replace_once(old, new):
    global text
    assert text.count(old) == 1, old[:80]
    text = text.replace(old, new, 1)
    changes.append((old, new))

replace_once('import ast, hashlib, json, os, re, shutil, subprocess, sys, tempfile, tomllib\n',
             'import ast, hashlib, json, os, re, shutil, subprocess, sys, tempfile, tomllib, types\n')
replace_once('A bootstrap*.toml is never read, hashed or opened:',
             '8a known strict Python projection hazards in ADDED src/tests spans are checked by the pinned\nstrict_projection_guard.py over the same source/diff inventory.\nA bootstrap*.toml is never read, hashed or opened:')
insert = '''PROJECTION_HELPER_SHA256 = "88a43925104dd7a1b6b1494a8f3afded66164623f836db9a13348ab82a6a6210"


def load_projection_guard():
    """Bind the reviewed workflow module once per job, without importing product code."""
    helper = Path(__file__).with_name("strict_projection_guard.py")
    raw = helper.read_bytes()
    if hashlib.sha256(raw).hexdigest() != PROJECTION_HELPER_SHA256:
        raise RuntimeError("strict projection helper differs from its reviewed bytes")
    module = types.ModuleType("_pregate_strict_projection_guard")
    module.__file__ = str(helper)
    sys.modules[module.__name__] = module
    exec(compile(raw, str(helper), "exec"), module.__dict__)
    return module


def changed_python_lines(diff):
    """Reuse one original diff for added-line spans and unchanged I/O classification."""
    added, io_files = {}, set()
    current, destination = None, None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else None
            path = line[4:]
            if path.startswith('"'):
                # Git C-quotes names containing whitespace/control/non-ASCII bytes.
                quoted = path
                path = ast.literal_eval(quoted)
                if not isinstance(path, str):
                    raise RuntimeError("invalid changed-path header")
                if quoted.isascii():
                    path = path.encode("latin-1").decode("utf-8", "surrogateescape")
            destination = path[2:] if path.startswith("b/") else None
            if destination is not None:
                added.setdefault(destination, set())
        elif line.startswith("@@") and destination is not None:
            spec = line.split("+", 1)[1].split(" ", 1)[0]
            first, _, count = spec.partition(",")
            added[destination].update(range(int(first), int(first) + (int(count) if count else 1)))
        elif line.startswith("+") and current and TEXT_IO.search(line):
            io_files.add(current)
    return added, io_files


def strict_projection_findings(paths, added_lines, text, guard):
    """Apply the finite guard only to changed public source/test spans already fetched."""
    failures = []
    for path in sorted(paths):
        added = added_lines.get(path, set())
        if not added or not path.startswith(("src/", "tests/")):
            continue
        try:
            failures.extend(str(finding) for finding in guard.check_source(text(path), path, changed_lines=added))
        except SyntaxError as error:
            failures.append(f"guard: {path} does not parse: {error}")
    return failures


'''
replace_once('def main():\n', insert + 'def main():\n')
replace_once('    helper, helper_bytes, oracle_guard = load_oracle_guard()\n',
             '    helper, helper_bytes, oracle_guard = load_oracle_guard()\n    projection_guard = load_projection_guard()\n    print("STRICT-PROJECTION-HELPER-SHA256 " + PROJECTION_HELPER_SHA256)\n')
replace_once('        return _main_with_oracle(oracle_guard)\n',
             '        return _main_with_oracle(oracle_guard, projection_guard)\n')
replace_once('def _main_with_oracle(oracle_guard):\n',
             'def _main_with_oracle(oracle_guard, projection_guard):\n')
replace_once('    clean = not status.strip()\n\n    def blob(path):',
             '    clean = not status.strip()\n    committed_blobs = {}\n\n    def blob(path):')
replace_once('''        if clean:
            return (Path(wt) / path).read_bytes()
        return git(wt, "show", f"HEAD:{path}", binary=True)
''', '''        if path not in committed_blobs:
            committed_blobs[path] = ((Path(wt) / path).read_bytes() if clean else
                                     git(wt, "show", f"HEAD:{path}", binary=True))
        return committed_blobs[path]
''')
replace_once('''    io_files, current = set(), None
    if py:
        for line in git(wt, "diff", "-U0", "--no-color", merge_base, "HEAD", "--", "*.py").splitlines():
            if line.startswith("+++ "):
                current = line[6:] if line.startswith("+++ b/") else None
            elif line.startswith("+") and current and TEXT_IO.search(line):
                io_files.add(current)
''', '''    added_lines, io_files = {}, set()
    if py:
        added_lines, io_files = changed_python_lines(
            git(wt, "diff", "-U0", "--no-color", merge_base, "HEAD", "--", "*.py")
        )
    failures.extend(strict_projection_findings(py, added_lines, text, projection_guard))
''')
replace_once('''        added = set()
        for hunk in git(wt, "diff", "-U0", merge_base, "HEAD", "--", f).splitlines():
            if hunk.startswith("@@"):
                spec = hunk.split("+", 1)[1].split(" ", 1)[0]
                first, _, count = spec.partition(",")
                added.update(range(int(first), int(first) + (int(count) if count else 1)))
''', '''        added = added_lines.get(f, set())
''')
ast.parse(text)
inverse = text
for before, after in reversed(changes):
    assert inverse.count(after) == 1
    inverse = inverse.replace(after, before, 1)
assert inverse.encode() == raw
assert LIVE.read_bytes() == raw
OUT.mkdir(parents=True)
(OUT / 'pregate-before.py').write_bytes(raw)
(OUT / 'pregate.py').write_bytes(text.encode())
(OUT / 'strict_projection_guard.py').write_bytes(module_raw)
(OUT / 'module-selftest.py').write_bytes((SOURCE / 'selftest.py').read_bytes())
# The existing module selftest resolves only its sibling strict_projection_guard.py.
patch = ''.join(difflib.unified_diff(raw.decode().splitlines(True), text.splitlines(True), fromfile='a/pregate.py', tofile='b/pregate.py'))
(OUT / 'PREGATE_HOOK.patch').write_bytes(patch.encode())
proof = {'format': 'p6.strict-projection-hook.cache-preparation.v1', 'status': 'CACHE_ONLY_NOT_ADOPTED_NOT_SOURCE_REVIEWED', 'live_before_sha256': BEFORE, 'candidate_sha256': sha(text.encode()), 'module_sha256': MODULE, 'patch_sha256': sha(patch.encode()), 'whole_inverse_bytes': True, 'shared_tool_untouched': True, 'per_job_module_byte_reads': 1, 'one_global_diff_reused': True, 'runtime_product_tests_or_imports': False}
(OUT / 'PREPARATION.json').write_bytes((json.dumps(proof, indent=2, sort_keys=True) + '\n').encode())
print(json.dumps(proof))
