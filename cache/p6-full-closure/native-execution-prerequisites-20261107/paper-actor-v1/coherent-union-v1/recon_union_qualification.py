from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

Q = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-actor')
HEAD = '5a2a01a530abc11c5284386e85fe9ac26e635142'
OLD = '0679bed9b81352ae99380a08be16927c17844cfe'
INCOMING = 'c6af5ee04bd6ea11d09fff7e6131db3b5a79fb31'
SCHEMA = '6e1b68e2d439a8007af02ca58bce0a268c5bf784'
ENTRY = 'c1d051b4ce51e2137d273a7d11231ef8af4281cc'


def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def blob(ref: str, path: str) -> bytes:
    return git('show', ref + ':' + path)


qual_path = Q / 'ROOT_SOURCE_QUAL.json'
qual = json.loads(qual_path.read_text(encoding='utf-8'))
frozen = json.loads((Q / 'FROZEN.json').read_text(encoding='utf-8'))
assert sha(qual_path.read_bytes()) == frozen['source_qual_sha256']
assert git('show', '-s', '--format=%P', HEAD).decode().split() == [OLD, INCOMING]
assert not git('diff', '--name-only', INCOMING, HEAD, '--', 'src').strip(), 'incoming product source changed by union'
source_pins = {}
for path, digest in qual['entry_admission7source_exact0679'].items():
    current = blob(HEAD, path)
    assert sha(current) == digest
    assert current == blob(OLD, path)
    source_pins[path] = digest
codec_path = 'src/trader_domain/paper_financial.py'
codec = blob(HEAD, codec_path)
assert codec == blob(INCOMING, codec_path) == blob(SCHEMA, codec_path)
assert sha(codec) == qual['financial_codec_exact_accepted6e1']
assert codec != blob(OLD, codec_path)
test_origins = {
    'tests/unit/risk/test_native_paper_entry_kernel.py': ENTRY,
    'tests/unit/service/test_native_paper_entry_publication.py': ENTRY,
    'tests/unit/service/test_native_paper_entry_admission.py': OLD,
}
test_pins = {}
cases = {}
for path, origin in test_origins.items():
    data = blob(HEAD, path)
    assert data == blob(origin, path) == blob(INCOMING, path)
    tree = ast.parse(data.decode('utf-8'))
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith('test_'):
            continue
        count = 1
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
                names = ast.literal_eval(decorator.args[0])
                names = names.split(',') if isinstance(names, str) else names
                assert 'request' not in [n.strip() for n in names]
                count *= len(ast.literal_eval(decorator.args[1]))
        cases[path + '::' + node.name] = count
    test_pins[path] = {'sha256': sha(data), 'exact_reviewed_origin': origin}
assert sum(cases.values()) == 38
packet = {
    'status': 'CLOSED0_SOURCE_ONLY_FIXED_INPUT_UNION_QUALIFICATION',
    'grade': 'INDEPENDENT_DIFF_BLOB_AST_INPUT_CHECKS_REUSE_REVIEWS_NO_REREVIEW_OR_EXECUTION',
    'reviewer': '/root/recon_takeover', 'utc': datetime.now(timezone.utc).isoformat(),
    'head': HEAD, 'ordinary_merge_parents': [OLD, INCOMING],
    'root_input_proof': {'path': str(qual_path), 'sha256': sha(qual_path.read_bytes())},
    'seven_reviewed_ENTRY_admission_sources_exact': source_pins,
    'all_current_incoming_production_src_blobs_retained_exact': True,
    'supplier_diff_paths_from_old': git('diff', '--name-only', OLD, HEAD, '--', 'src').decode().splitlines(),
    'accepted_schema_codec': {'path': codec_path, 'sha256': sha(codec), 'exact_source': SCHEMA,
                              'old_codec_sha256': sha(blob(OLD, codec_path)), 'current_differs_from_old': True},
    'reviewed_tests_exact': test_pins, 'literal_case_counts': cases, 'total_cases': 38,
    'reviews_reused': [
        'ENTRY same integrated batch c1 CLOSED0_SOURCE3f98cf6a; prior OPEN1/OPEN2 retained.',
        'Admission0679 CLOSED0_SOURCE8538a8ac and actual static addendumd6092b13.',
        'Root accepted immutable6e1 financial schema adapter review and current107 supplier qualification; this review verifies exact delivery, not new optimization/math.',
    ],
    'new_merge_or_input_findings': [],
    'qualification_limits': [
        'Source equality does not mean unchanged dependency behavior: current financial/Clock/funding/Source/S9/Gap suppliers are real changed inputs; current31+7 native scope is justified.',
        'Previous native31 interrupted after two actual reported outcomes remains whole31UNQUALIFIED on old33a source. It is not promoted or reused as current38 acceptance.',
        'Interrupt stack points into original old paper financial serialization/projection, but no aggregate cost, sole cause, runtime speed or completed fix is inferred from source replacement.',
        'PG2100 current terminal identity and native dispatch are Root-owned separate requirements; no future/current gate verdict invented here.',
        'Genuine approved actor/machine/journal/TX2/O2/default, ENTRY/ADD and full phase acceptance remain OPEN.',
    ],
    'actions': {'native_or_imports_or_tests': False, 'Root_tracked_edits': False, 'whole_source_review_repeated': False},
}
out = Q / 'RECON_COHERENT_UNION_INPUT_QUALIFICATION.json'
out.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(out), 'sha256': sha(out.read_bytes())}, indent=2))
