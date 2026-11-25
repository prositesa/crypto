from pathlib import Path
from datetime import datetime, timezone
import ast
import difflib
import hashlib
import importlib.util
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
BASE = 'cf152a666254f2d51489c06dfbedaf1c640097a9'
BEFORE = 'd1470061b754748de43d1e698bd344fdd1696f8a'
PACKET = R / '.cache/p5-workers/runtime-retirement-test-20261125/.cache/query-evidence-replay-20261125'
assert len(sys.argv) == 3
manifest = Path(sys.argv[1]).resolve(strict=True)
assert manifest.parent == PACKET

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

def sha(value):
    return hashlib.sha256(value).hexdigest()

g = module('query_evidence_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('query_evidence_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == BEFORE and not g.git(R, 'status', '--porcelain')
assert not g.git(R, 'diff', '--name-only', BASE, BEFORE, '--', '.', ':(exclude)docs/**')
out = A / 'query-evidence-replay-20261125'
out.mkdir(exist_ok=True)
assert not (out / 'source-proof.json').exists()
custody = out / 'core'
custody.mkdir(exist_ok=True)
proc = subprocess.run([sys.executable, '-I', '-X', 'utf8', str(R / '.cache/p5-closure-20261123/preserve_source_packet.py'), str(manifest), sys.argv[2], str(custody)], capture_output=True)
(out / 'custody.stdout.txt').write_bytes(proc.stdout)
(out / 'custody.stderr.txt').write_bytes(proc.stderr)
assert proc.returncode == 0, proc.stderr.decode('utf-8', 'replace')
specs = (
    ('src/trader/store/repos/paper.py', 'paper', '2de72da70ddf66c95768b98d2b2c3758a5638a53f4b9aba8ccaebf705d6f1465'),
    ('src/trader_domain/exec_journal.py', 'exec_journal', '55156f241773a08ed84245cad4ddfb06e1c3fcf0619ac2ad2b3a612d790d0c3a'),
    ('tests/unit/execution/test_liquidation_metadata.py', 'test_liquidation_metadata', 'adfb79b3b0545f3b508497a85d352b0b6e1f9645ecca8f9369fd59d77fcf4e1d'),
)
old, new, paths = {}, {}, []
for path, name, digest in specs:
    old[path] = (R / path).read_bytes()
    new[path] = (PACKET / (name + '.candidate.py')).read_bytes()
    assert old[path] == g.runner(['git', '-C', str(R), 'show', BASE + ':' + path]).stdout
    assert sha(new[path]) == digest
    ast.parse(new[path])
    paths.append(dict(path=path, base_sha256=sha(old[path]), sha256=digest))
raw_patch = (PACKET / 'evidence-replay.patch').read_bytes()
assert sha(raw_patch) == 'cd9843998c9a84e263cb78217d46dc036b06d132b30febf96bd64b1359a9e7a4'
normalized = raw_patch.replace(b'\r\n', b'\n')
assert b'\r' not in normalized
expected = ''.join(''.join(difflib.unified_diff(old[p].decode().splitlines(keepends=True), new[p].decode().splitlines(keepends=True), fromfile='a/' + p, tofile='b/' + p)) for p, _, _ in specs).encode()
assert normalized == expected
lf_patch = out / 'proposal.lf.patch'
lf_patch.write_bytes(normalized)
g.runner(['git', '-C', str(R), 'apply', '--check', str(lf_patch)])
msg = ('Adopted actual QUERY note codec repair and bounded verified-predecessor replay reuse. Manual journal dataclass encoding now excludes ONLY the already-declared transient VenueResult.liquidation_status; every other field/default/money representation and strict original Evidence validator remain. Meaningful modeled QUERY note roundtrip has literal independent wire/money/default oracle for omitted/None/all statuses. Store retains existing successful incremental _Trust only inside synchronous replay, checks same actual Writer/fresh fingerprint/current journal+projection head/verified _after limit at reuse, clears finally/reset and conservatively discards nested marks. Original audit/consume/system-origin/risk/effect order and full/unknown/foreign/rollback fallback remain. No authority cache, real-safety removal or5s extension. Author static GREEN3 is preparation, not runtime acceptance. SAME source review in progress; actual full frozen PG and changed codec/Fill x86/test3 next. SourceReuse still owns the disjoint genuine operational lifecycle test batch. Prior cf15 GREEN4/RED2 and load evidence retained; all18/full affected/broader gates/mutations/final merged-tree qualification/review/merge/release/deploy OPEN.')
replacements = {
    '- **P5-VERIFIED-SOURCE-UNION-': '- **P5-VERIFIED-SOURCE-UNION-20261125:** ' + msg + '\n',
    '- **P5-PR216-CURRENT-MAIN-DOC-UNION-': '- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** QUERY codec/verified predecessor source adopted; actual full static/review/changed runtime next, all18/final source integration/release/deploy OPEN.\n',
    '- **Current P5 source:**': '- **Current P5 source:** ' + msg + '\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / win-naji | QUERY codec and verified predecessor replay repair adopted; SAME source review/full PG/changed actual runtime next. All18OPEN. |\n',
    '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |': '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / win-naji; Core packet adopted, lease released | Three-file authorized repair adopted after complete custody and exact patch proof. Original strict codec/money/FULL/ownership/deadline controls remain. Root gates/runtime next; independent lifecycle test batch stays SourceReuse owned. |\n',
}
for path, data in new.items():
    assert (R / path).read_bytes() == old[path]
    (R / path).write_bytes(data)
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
rows = before.decode().splitlines(keepends=True)
for prefix, value in replacements.items():
    i, = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    rows[i] = value
assert p.read_bytes() == before
p.write_text(''.join(rows), newline='\n')
p = R / 'docs/evidence/phase-5/report.md'
rows = p.read_text().splitlines(keepends=True)
i, = [i for i, row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]
rows[i] = 'Current checkpoint (2026-11-24): ' + msg + '\n'
p.write_text(''.join(rows), newline='\n')
p = R / 'docs/spec/mistakes-ledger.md'
p.write_text(p.read_text() + '\n\n### 2026-11-25 — Match the actual journal codec and reuse only verified predecessors\n\nActual operational QUERY reached the original strict Evidence roundtrip and failed because the manual dataclass journal codec included an already-declared transient VenueResult field that the Evidence codec correctly omitted. Exclude exactly that transient field at the original journal boundary, keep every durable/default/money field, and exercise actual note serialization against a literal independent wire oracle before strict Evidence roundtrip. Native SYSTEM TX1 also repeated the historical origin scan while ordinary replay deliberately cleared trust: retain only the original successfully trusted incremental predecessor in synchronous replay, with fresh same-Writer fingerprint and actual verified-prefix/head checks at use; clear on all exits and preserve original full fallback and row/effect verification. Neither a more tolerant validator nor a longer protection deadline fixes these causes. Full runtime/native/phase acceptance remains required.\n', newline='\n')
files = [p for p, _, _ in specs] + ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md']
assert set(g.git(R, 'diff', '--name-only').splitlines()) == set(files)
c.pipeline(R, 'fix: preserve canonical query evidence and reuse verified replay predecessors', files, 'HEAD:claude/p5-path-merge', g.runner, expected_head=BEFORE)
head = g.git(R, 'rev-parse', 'HEAD')
proof = dict(base=BASE, before=BEFORE, head=head, clean=not bool(g.git(R, 'status', '--porcelain')), paths=paths, author_manifest_sha256=sys.argv[2], source_ACK=['P5-QUERY-EVIDENCE-TRANSIENT-EXCLUSION-20261125', 'P5-VERIFIED-PREDECESSOR-REPLAY-20261125'], independent_review='OPEN_REQUIRED', runtime=False)
(out / 'source-proof.json').write_text(json.dumps(proof, indent=2) + '\n')
p = A / 'current-v7.json'
v = json.loads(p.read_text())
assert v['p5_root_head'] == BEFORE and v['p5_current_root_code_head'] == BASE
v.update(p5_root_head=head, p5_current_root_code_head=head, p5_query_evidence_replay_union=proof, updated_utc=datetime.now(timezone.utc).isoformat(), next='Full frozen PG, SAME source review, then changed codec/Fill diagnostics x86/test3. SourceReuse lifecycle test-only batch still owned. All18OPEN.')
p.write_text(json.dumps(v, indent=2) + '\n')
(C / '.cache/p5-closure-20261123' / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
print(json.dumps(dict(head=head, source_files=2, test_files=1, phase_acceptance=False)))
