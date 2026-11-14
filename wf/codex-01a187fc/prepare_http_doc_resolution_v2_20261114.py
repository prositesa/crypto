"""Preserve the conservative refusal and qualify the actual retained HTTP ledger entry."""
from pathlib import Path
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-doc-carrier-194-195-v1'
source = R / '_wf/codex-01a187fc/resolve_http_doc_carrier_20261114.py'
target = R / '_wf/codex-01a187fc/resolve_http_doc_carrier_v2_20261114.py'
original = source.read_bytes()
assert not target.exists()
saved = E / 'WORKFLOW_ORIGINALS/resolve_http_doc_carrier_20261114.py'
saved.parent.mkdir(exist_ok=True)
assert not saved.exists()
saved.write_bytes(original)
text = original.decode('utf-8')
changes = []


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)
    changes.append({'before': old, 'after': new})


replace("        assert actual == carrier, name  # Clean merge retained the complete refreshed rule/lesson union.",
        """        if name == 'AGENTS.md':
            assert actual == carrier, name
        else:
            title = '### 2026-11-14 Codex / Phase6: own the complete HTTP lifetime and safe refusal operands'
            assert original.count(title) == 1 and actual.count(title) == 1 and title not in carrier
            entry = original.split(title, 1)[1].split('\\n### ', 1)[0].strip()
            exact_entry = title + '\\n\\n' + entry + '\\n\\n'
            assert actual.count(exact_entry) == 1
            assert actual.replace(exact_entry, '') == carrier, name
        assert all(line in actual for line in carrier.splitlines() if line.strip()), name""")
replace("lesson_records[name] = {'unchanged_from_refreshed194': True, 'all_prior_http_nonempty_lines_retained': True, 'sha256': SHA(actual.encode())}",
        "lesson_records[name] = {'unchanged_from_refreshed194': actual == carrier, 'additional_http_entry_only': name.endswith('mistakes-ledger.md'), 'all_refreshed194_and_prior_http_nonempty_lines_retained': True, 'sha256': SHA(actual.encode())}")
replace('    assert not divergent, divergent',
        """    actual_ledger = (W / 'docs/spec/mistakes-ledger.md').read_text(encoding='utf-8')
    for title in divergent:
        for side in (left[title], right[title]):
            assert all(line in actual_ledger for line in side.splitlines() if line.strip()), title""")
text = text.replace("'http-resolve-", "'http-resolve-v2-")
replace("E / 'HTTP_RESOLUTION_FAILURE.json'", "E / 'HTTP_RESOLUTION_V2_FAILURE.json'")
ast.parse(text)
target.write_bytes(text.encode('utf-8'))
sha = lambda b: hashlib.sha256(b).hexdigest()
proof = {'status': 'WORKFLOW_ONLY_SAFE_REFUSAL_CORRECTED_BEFORE_TRACKED_WRITE',
         'original_sha256': sha(original), 'derived_sha256': sha(target.read_bytes()),
         'retained_original_failure': 'HTTP_RESOLUTION_FAILURE.json',
         'cause': 'Git cleanly retained one distinct HTTP ledger entry beyond the refreshed194 ledger; equality was too narrow.',
         'narrow_validation': 'AGENTS exactly carrier; ledger exactly carrier plus the original complete named HTTP entry; every original nonempty lesson line from both sides retained.',
         'changes': changes, 'canonical_gate_tools_changed': False}
path = E / 'HTTP_RESOLUTION_V2_WORKFLOW_PROOF.json'
assert not path.exists()
path.write_bytes((json.dumps(proof, indent=2, ensure_ascii=False) + '\n').encode())
print(json.dumps({'workflow': str(target), 'sha256': proof['derived_sha256'], 'proof_sha256': sha(path.read_bytes()), 'AST': 'PASS'}))
