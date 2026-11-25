from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
H = '92fe26c4712fddadec53fa39c6fccc98709b3ce5'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = module('setting_static_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('setting_static_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == H and not g.git(R, 'status', '--porcelain')
area = A / 'integrated-p5-current/PG-P5-MODEL-92fe26'
pg = json.loads((area / 'result.json').read_text())
archive = json.loads((area / 'archive.json').read_text())
assert pg['head'] == H and pg['exit'] == 0 and json.loads((area / 'cleanup.json').read_text())['removed']
stdout = (area / 'stdout.txt').read_text()
assert 'leg B on the 23 affected paths:' in stdout and 'PREGATE-LEG-A []' in stdout
rp = R / '.cache/p5-closure-20261123/review/p5-financial-8314.json'
raw = rp.read_bytes()
review = json.loads(raw)
digest = hashlib.sha256(raw).hexdigest()
assert review['head'] == H and review['status'] == 'CLOSED0_SOURCE_REVIEW_ONLY'
assert not review['findings'] and review['combined_source_review_complete']
msg = ('Current 92fe26c4 exact setting-model data reuse: actual full frozen static GREEN0/23B/Aempty/archive' + archive['sha256'] + ', owned frozen removed; SAME actual source review CLOSED0/' + digest + '. Original strict/canonical parser AST verbatim, complete old file AST identical except nested model helper, every outer approval/H5/phase/binding/wire/SQL/current/FULL/parent/5s6s check held. Exact fixed-field text only, fresh deep copies every scoped return; no authority/currentness cache. Core packet1286693e all33 declared files verified and preserved. ROOT RUN CLAIM fresh original DIAG-P5-MODEL-92fe26-NEW4/B/NB: settings decoder is reached by all four primary-source controls, so this relevant changed input justifies fresh controls; original Fill2cd held. Only native test3, real x86 capacity/receipts/frozen sources and receipt-before-monitor. Prior f808 Fill x86/native RED remains; no current runtime pass or savings. Root normal sync continuation38436 automatically retries actual lock-only refusals separately, no override or deployment claim. Workflow packet custody now preflights both observed absolute-path and relative-name manifest schemas and every declared hash/size before writes, replacing a failed path-only assumption. All18/full affected/Linux/native/hardening/mutations/final integrated review/verifiedmerge/release/deploy OPEN.')
replacements = {
    '- **P5-PR216-CURRENT-MAIN-DOC-UNION-': '- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Current 92fe26 static23B/Aempty/source C0 GREEN; original changed NEW4/Fill x86/test3 diagnostics next. Prior Fill RED retained, all final integration/acceptance/merge/release/deploy OPEN.\n',
    '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-': '- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Prior a3b genuine NEW4 boundedGREEN4 retained source-bound. Current setting decoder changes a reached input, so fresh four original controls claimed; no current control/phase credit yet.\n',
    '- **Current P5 source:**': '- **Current P5 source:** ' + msg + '\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / NAJI | Current 92fe26 static/source C0 GREEN, changed original NEW4/Fill x86/test3 claimed; prior Fill RED remains, all18/final acceptance OPEN. |\n',
    '| P5-FILL-PROTECTION-20261124 |': '| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / NAJI | Current strict setting-model exact-text reuse static/source C0 GREEN; actual changed original Fill x86/native next, real5s6s/outer checks unchanged. |\n',
    '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |': '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / NAJI | Current 92fe26/93cc2f31 model DATA reuse static/source C0 GREEN; all33 packet files pinned, Root owns original changed diagnostics. Author lease returned, no authority cache. |\n',
}
p = R / 'docs/HANDOFF.md'
lines = p.read_text().splitlines(keepends=True)
for prefix, replacement in replacements.items():
    index, = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    lines[index] = replacement
p.write_text(''.join(lines), newline='\n')
p = R / 'docs/evidence/phase-5/report.md'
lines = p.read_text().splitlines(keepends=True)
index, = [i for i, line in enumerate(lines) if line.startswith('Current checkpoint (2026-11-24):')]
lines[index] = 'Current checkpoint (2026-11-24): ' + msg + '\n'
p.write_text(''.join(lines), newline='\n')
p = R / 'docs/spec/mistakes-ledger.md'
p.write_text(p.read_text() + '\n\n### 2026-11-25 — Read and preflight actual evidence schemas before copying\n\nA workflow reader assumed an absolute path field in a source packet whose actual manifest used relative names plus hashes/sizes; it stopped with KeyError before copying. A load report similarly calls its saved return code exit, while console output calls it ssh_exit. Read the actual schema first. The reusable preserve_source_packet tool now handles the two observed manifest schemas explicitly, confines resolved paths to the real packet, validates every declared byte hash/size and all existing destinations before any copy, then preserves the exact manifest. No test result or product source is relabelled by evidence packaging.\n', newline='\n')
files = ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md']
c.pipeline(R, 'docs: bind setting model source gates and packet custody', files, 'HEAD:claude/p5-path-merge', g.runner, expected_head=H)
head = g.git(R, 'rev-parse', 'HEAD')
p = A / 'current-v7.json'
value = json.loads(p.read_text())
value.update(p5_root_head=head, p5_setting_model_static=dict(head=H, exit=0, B=23, A=[], archive_sha256=archive['sha256'], frozen_removed=True), p5_setting_model_review=dict(head=H, sha256=digest, status='CLOSED0_SOURCE_REVIEW_ONLY'), p5_setting_model_runs=dict(head=H, state='CLAIMED_NOT_STARTED', labels=['DIAG-P5-MODEL-92fe26-' + s for s in ('NEW4', 'B', 'NB')]), updated_utc=datetime.now(timezone.utc).isoformat())
value['p5_setting_model_union'].update(independent_review='CLOSED0_SOURCE_REVIEW_ONLY', packet_sha256='1286693e041f7eba3b0fbf3236d5c95a4e34a42bc2bace3b03fe68ca52fa491b', packet_files_verified=33)
p.write_text(json.dumps(value, indent=2) + '\n')
for name in ('record_setting_model_static_20261125.py', 'preserve_source_packet.py'):
    (C / '.cache/p5-closure-20261123' / name).write_bytes(Path(__file__).with_name(name).read_bytes())
print(json.dumps(dict(head=head, source=H, review_sha256=digest, phase_acceptance=False)))
