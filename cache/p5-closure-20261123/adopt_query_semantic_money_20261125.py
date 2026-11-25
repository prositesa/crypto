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
BASE = '19625064b8875e5b2e80fdce07e5a45374261770'
BEFORE = '06de37362f51a8822abeebc82b9fa9c0bf7d2a83'
TARGET = 'src/trader/store/repos/paper_risk.py'
PACKET = R / '.cache/p5-workers/runtime-retirement-test-20261125/.cache/query-semantic-money-20261125'
assert len(sys.argv) == 3
manifest = Path(sys.argv[1]).resolve(strict=True)
assert manifest.parent == PACKET

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

g = module('semantic_money_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('semantic_money_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == BEFORE and not g.git(R, 'status', '--porcelain')
assert not g.git(R, 'diff', '--name-only', BASE, BEFORE, '--', '.', ':(exclude)docs/**')
out = A / 'query-semantic-money-20261125'
out.mkdir(exist_ok=True)
assert not (out / 'source-proof.json').exists()
custody = out / 'core'
custody.mkdir(exist_ok=True)
proc = subprocess.run([sys.executable, '-I', '-X', 'utf8', str(R / '.cache/p5-closure-20261123/preserve_source_packet.py'), str(manifest), sys.argv[2], str(custody)], capture_output=True)
(out / 'custody.stdout.txt').write_bytes(proc.stdout)
(out / 'custody.stderr.txt').write_bytes(proc.stderr)
assert proc.returncode == 0, proc.stderr.decode('utf-8', 'replace')
old, new = (R / TARGET).read_bytes(), (PACKET / 'paper_risk.candidate.py').read_bytes()
assert sha(old) == '7a60df8b125170b0f5488b611b8b47bbb3c83927c7e343653b95258e8fd0e771'
assert sha(new) == '6345d5a0e0733cdcac3eca1cb64664e03539e85457391e8111870a96dee5be87'
ast.parse(new)
raw_patch = (PACKET / 'semantic-money.patch').read_bytes()
assert sha(raw_patch) == '2be5e0e4a82f4e9cd41b6342b9f77b91e6ff6a9ba84f5cc98cdfdaa7ededfacf'
expected = ''.join(difflib.unified_diff(old.decode().splitlines(keepends=True), new.decode().splitlines(keepends=True), fromfile='a/' + TARGET, tofile='b/' + TARGET)).encode()
assert raw_patch.replace(b'\r\n', b'\n') == expected
patch = out / 'proposal.lf.patch'
patch.write_bytes(expected)
g.runner(['git', '-C', str(R), 'apply', '--check', str(patch)])
assert (R / TARGET).read_bytes() == old
(R / TARGET).write_bytes(new)
msg = ('Adopted ONE measured semantic-money hunk in _check_primary_query: compare the already-strict typed result with the actual expected committed-Saved result using declared field equality, so equal Decimal amounts82759.9/82759.90 agree. Actual prior complete31node/no-drop comparison proved this sole field cause, archive d3ed2e1a. Generated frozen VenueResult/strict finite extra-forbid VenueOrder+Scope/declared outcome equality covers every field; both transient statuses are original None. None/Saved coordinates+hash/current/SENT/core projection/selected own order/graph/read-budget checks and all true money/nonmoney differences remain; no tolerance/new serializer/cache/guard deletion or test change. Full original inverse and contract packet preserved; author static is preparation. SAME actual combined source/test review and official full frozen PG next, then original genuine Fill x86/P5test3 and two previously failing positive lifecycle cases. Prior CODEC12/NEW4four/cancel1/Source.close1 passes retained; full affected scopes/money/persisted-input/recovery controls still required. Native prior holder actualTERMINAL0, dedicatedtest3 available. All18/mutations/final merged-tree qualification/review/verifiedmerge/release/deploy OPEN.')
p = R / 'docs/HANDOFF.md'
raw = p.read_bytes()
rows = raw.decode().splitlines(keepends=True)
for prefix, value in {
    '- **Current P5 source:**': '- **Current P5 source:** ' + msg + '\n',
    '- **P5-VERIFIED-SOURCE-UNION-': '- **P5-VERIFIED-SOURCE-UNION-20261125:** Measured single-hunk semantic-money QUERY comparison adopted; strict original typed/committed/current checks retained. Full frozen static/SAME actual source review and changed genuine x86/native positives next.\n',
    '- **P5-PR216-CURRENT-MAIN-DOC-UNION-': '- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Single-hunk financial representation repair adopted, actual combined gates pending. Prior bounded positives/failures retained; all18/final integration/release/deploy OPEN.\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / win-naji | Measured same-amount text mismatch repaired using declared typed financial equality; full frozen PG/SAME review/changed original x86/native positives next; all18OPEN. |\n',
    '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |': '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / win-naji; Core source packet adopted | ONE _check_primary_query comparison hunk adopted under P5-QUERY-SEMANTIC-MONEY-COMPARISON-20261125. All genuine strict/current/committed/money guards kept. Root exact-source gates/runtime next; author source lease released. |\n',
}.items():
    i, = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    rows[i] = value
assert p.read_bytes() == raw
p.write_text(''.join(rows), newline='\n')
p = R / 'docs/evidence/phase-5/report.md'
rows = p.read_text().splitlines(keepends=True)
i, = [i for i, row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]
rows[i] = 'Current checkpoint (2026-11-24): ' + msg + '\n'
p.write_text(''.join(rows), newline='\n')
p = R / 'docs/spec/mistakes-ledger.md'
p.write_text(p.read_text() + '\n\n### 2026-11-25 — Compare validated financial amounts by their declared semantics\n\nThe real primary QUERY passed strict Evidence and actual served-Saved checks, then failed whole-result equality because typed dump_json preserved82759.90 from Saved while the original canonical note decoded82759.9. The finite actual31-node comparison measured exactly this one representation difference with zero drops/tail; it was not a changed amount. Compare the already-validated declared result fields by their actual typed equality, retaining all committed/current/SENT/core/order/graph/budget checks and rejection of true amount/nonmoney differences. Generated frozen dataclass and strict finite extra-forbid domain records provide the existing semantics; do not normalize arbitrary strings, add another serializer/cache, weaken a schema, delete the whole-result check or add donor tests. Genuine Fill/QUERY lifecycle and existing external persisted-input/recovery/money controls must validate the repair; a literal equality mirror is not acceptance. Original failures/measurement remain archived.\n', newline='\n')
files = [TARGET, 'docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md']
assert set(g.git(R, 'diff', '--name-only').splitlines()) == set(files)
c.pipeline(R, 'fix: compare validated query money by declared value semantics', files, 'HEAD:claude/p5-path-merge', g.runner, expected_head=BEFORE)
head = g.git(R, 'rev-parse', 'HEAD')
proof = dict(base=BASE, before=BEFORE, head=head, clean=not bool(g.git(R, 'status', '--porcelain')), paths=[dict(path=TARGET, base_sha256=sha(old), sha256=sha(new))], author_manifest_sha256=sys.argv[2], source_ACK='P5-QUERY-SEMANTIC-MONEY-COMPARISON-20261125', independent_review='OPEN_REQUIRED', runtime=False)
(out / 'source-proof.json').write_text(json.dumps(proof, indent=2) + '\n')
p = A / 'current-v7.json'
v = json.loads(p.read_text())
assert v['p5_root_head'] == BEFORE and v['p5_current_root_code_head'] == BASE
v.update(p5_root_head=head, p5_current_root_code_head=head, p5_product_source_head=head, p5_query_semantic_money_union=proof, p5_current_block='Semantic-money source adopted; full static/SAME review/current genuine x86/native qualification OPEN', next='Full frozen static/SAME combined source+test review, then original Fill x86/P5test3 and two positive lifecycle cases; all18OPEN.', updated_utc=datetime.now(timezone.utc).isoformat())
p.write_text(json.dumps(v, indent=2) + '\n')
(C / '.cache/p5-closure-20261123' / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
print(json.dumps(dict(head=head, paths=1, runtime=False, phase_acceptance=False)))
