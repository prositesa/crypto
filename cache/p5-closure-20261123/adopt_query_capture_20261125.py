from datetime import datetime, timezone
from pathlib import Path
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
BASE = 'ccbbcf527bf7faf95067929e08065534214b885a'
BEFORE = 'f13aa9b6482336ddfbf276f8b1b5208282020f7f'
CORE = R / '.cache/p5-workers/runtime-retirement-test-20261125/.cache/checkpoint-query-join-20261125'
SOURCE = R / '.cache/p5-observed-capture-simplify-20261125/frozen'

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

g = module('query_capture_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('query_capture_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == BEFORE and not g.git(R, 'status', '--porcelain')
assert not g.git(R, 'diff', '--name-only', BASE, BEFORE, '--', '.', ':(exclude)docs/**')
out = A / 'causal-query-observed-capture-20261125'
out.mkdir(exist_ok=True)
assert not (out / 'source-proof.json').exists(), 'Never replay completed adoption'
for manifest, digest, target in (
    (CORE / 'final-delivery.json', 'f80fccb29d5fa001ce6281f665a573855cbfa6fa445b0fb0916d8123a391548d', out / 'core'),
    (SOURCE / 'packet.json', 'd25010f56dc3ef179f26be7b3969543812e27eda35ec4b566c8207e16b6544b7', out / 'source'),
):
    target.mkdir(exist_ok=True)
    result = subprocess.run([sys.executable, '-I', '-X', 'utf8', str(R / '.cache/p5-closure-20261123/preserve_source_packet.py'), str(manifest), digest, str(target)], capture_output=True)
    (target / 'custody.stdout.txt').write_bytes(result.stdout)
    (target / 'custody.stderr.txt').write_bytes(result.stderr)
    assert result.returncode == 0, result.stderr.decode('utf-8', 'replace')
core = json.loads((CORE / 'final-delivery.json').read_text())
assert core['status'] == 'FROZEN_CACHE_PRODUCT_ONLY_SOURCE_LEASE_RELEASED_TO_ROOT' and core['pin'] == BASE
assert sha((CORE / 'source-proof.json').read_bytes()) == core['source_proof_sha256']
specs = (
    ('src/trader/store/repos/paper_risk.py', CORE / 'paper_risk.candidate.py', '40439b77e14b0132149905ebd0e638499c35e600f4bbd1a1b450200590da0c0c', '7a60df8b125170b0f5488b611b8b47bbb3c83927c7e343653b95258e8fd0e771'),
    ('src/trader/store/repos/paper_protection.py', CORE / 'paper_protection.candidate.py', '59dcf8b07e41ab6acbd4e196f325c2bca4997ce1609e9ebfa01feaecbf9240b5', '656c035328e47e139b1d0c5071c9c61d1de6674c14d1a74b1cc7301899445153'),
    ('src/trader/sys/service/paper_financial_source.py', SOURCE / 'candidate.py', 'e36b143140c2b467b2744f0d874eaca27996682a1d4592c005d22567e8ea38b9', 'd7cfd90efe7fc57c68f8f8874ba2035baa37b0c0b94137c75012a31f8fde951a'),
)
originals, candidates = {}, {}
for target, candidate, old_digest, new_digest in specs:
    originals[target] = (R / target).read_bytes()
    assert sha(originals[target]) == old_digest
    assert originals[target] == g.runner(['git', '-C', str(R), 'show', BASE + ':' + target]).stdout
    candidates[target] = candidate.read_bytes()
    assert sha(candidates[target]) == new_digest
    ast.parse(candidates[target])
target = specs[2][0]
removed = (SOURCE / 'removed.py.txt').read_bytes()
assert originals[target].count(removed) == 1
assert originals[target].replace(removed, b'', 1) == candidates[target]
for target, digest in core['test_source_unchanged'].items():
    assert sha((R / target).read_bytes()) == digest
assert sha((CORE / 'checkpoint-query.patch').read_bytes()) == core['patch_sha256']
patch_raw = (CORE / 'checkpoint-query.patch').read_bytes()
normalized = patch_raw.replace(b'\r\n', b'\n')
assert b'\r' not in normalized
expected_patch = ''.join(''.join(difflib.unified_diff(originals[target].decode('utf-8').splitlines(keepends=True), candidates[target].decode('utf-8').splitlines(keepends=True), fromfile='a/' + target, tofile='b/' + target)) for target, *_ in specs[:2]).encode('utf-8')
assert normalized == expected_patch, 'Patch must exactly represent pinned original-to-candidate bytes'
normalized_path = out / 'checkpoint-query.lf.patch'
assert not normalized_path.exists() or normalized_path.read_bytes() == normalized
normalized_path.write_bytes(normalized)
g.runner(['git', '-C', str(R), 'apply', '--check', str(normalized_path)])
proof = dict(base=BASE, before=BEFORE, paths=[dict(path=target, base_sha256=old_digest, sha256=new_digest) for target, _, old_digest, new_digest in specs], clean=False, source_ACK='P5-CAUSAL-QUERY-CHECKPOINT-PAIR-20261125; SIMPLIFY-SELF-TAMPER-FENCES-20261119', tests_changed=False, runtime=False, independent_review='OPEN_REQUIRED', core_manifest_sha256='f80fccb29d5fa001ce6281f665a573855cbfa6fa445b0fb0916d8123a391548d', source_manifest_sha256='d25010f56dc3ef179f26be7b3969543812e27eda35ec4b566c8207e16b6544b7', patch_transport=dict(original_sha256=sha(patch_raw), original_CRLF=patch_raw.count(b'\r\n'), LF_derivative_sha256=sha(normalized), exact_original_to_candidate_diff=True, git_apply_check='GREEN', original_failure_evidence='2eb098e5a6ad4efa935e6d09cb6869c7.json'), Root_direct_review='Causal proof joins and original FULL/replay callsites reviewed; complete PFS byte inverse verified; real owner/root/machine/deadline checks and original initial capture held.')
for target, data in candidates.items():
    assert (R / target).read_bytes() == originals[target]
    (R / target).write_bytes(data)
message = ('Current combined source adopts two measured repairs: original checkpoint completion reads actual verified QUERY evidence and retains whole debt until all effects can discharge; original later QUERY can join the latest exact prior validated checkpoint under the same original FULL, using identical proof in derive/replay. Strict outbox+audit chronology, exact debt/ordinal/Saved, latest pending no-fallback, real closure/currentness/consumption/quantity and all existing limits remain. PFS removes only ten-line canceled in-process DATA recapture/comparison after real owner/root/machine checks; initial full boundary capture and all real checks byte-held by whole-file inverse. Two immutable author packets fully hash-verified before copy. No tests changed; unadopted pure-model draft tests excluded because they do not protect changed producers. Direct author static GREEN is preparation only; actual full frozen PG, SAME integrated source review and genuine changed NEW4/Fill x86/test3 are next. Previous failures and all18/broader gates/mutations/final independent acceptance/merge/release/deploy remain OPEN; no savings,5s or native pass claimed.')
replacements = {
    '- **P5-VERIFIED-SOURCE-UNION-': '- **P5-VERIFIED-SOURCE-UNION-20261125:** Combined causal QUERY/checkpoint and canceled own-DATA recapture repair adopted; exact three source hashes pinned. No tests changed. Actual full frozen PG/source review/genuine regressions required next.\n',
    '- **P5-PR216-CURRENT-MAIN-DOC-UNION-': '- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Current three-source repair adopted; actual gates/results pending. Prior two physical failures retained; all18/merge/release/deploy OPEN.\n',
    '- **Current P5 source:**': '- **Current P5 source:** ' + message + '\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / win-naji | Combined three-source causal evidence/recapture repair adopted. Full static, SAME independent source review, genuine changed regressions next; all18OPEN. |\n',
    '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |': '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / win-naji | Two-Store causal QUERY/checkpoint repair adopted after final packetf80f proof; author leases returned. Whole debt held until both evidence domains; same-FULL/strict chronology/real closure held. Root gates/regression next. |\n',
    '| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |': '| P5-JOURNAL-OWN-FULL-LATENCY-CACHE | Root Codex01a20925 / win-naji | PFSd7cf own-DATA recapture removal adopted after packetd250/full byte inverse; author lease returned. Initial capture/real currentness/owner/deadline held. No saving/pass claim; combined actual checks next. |\n',
}
p = R / 'docs/HANDOFF.md'; raw = p.read_bytes(); rows = raw.decode('utf-8').splitlines(keepends=True)
for prefix, replacement in replacements.items():
    index, = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    rows[index] = replacement
assert p.read_bytes() == raw
p.write_text(''.join(rows), encoding='utf-8', newline='\n')
p = R / 'docs/evidence/phase-5/report.md'; rows = p.read_text().splitlines(keepends=True)
index, = [i for i, row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]
rows[index] = 'Current checkpoint (2026-11-24): ' + message + '\n'
p.write_text(''.join(rows), newline='\n')
p = R / 'docs/spec/mistakes-ledger.md'
p.write_text(p.read_text() + '\n\n### 2026-11-25 — Join durable evidence in either arrival order and retire canceled recapture\n\nA valid protection cover and a valid QUERY prove separate parts of one mixed effect debt. Passing empty queries at checkpoint completion and no protection at later QUERY created a circular handoff. Join the exact physical evidence in either order, preserve full chronology and latest-cover closure, and keep the whole debt when either domain is unavailable; never fabricate a partial completion. Use the existing genuine producer regression, not pure math tests that already pass old source. Separately, repeated rebuilding solely to compare captured in-process DATA is the canceled self-tamper threat: remove only that comparison after proving initial validation and all real task/owner/currentness/deadline/FULL checks unchanged. Measure actual runtime before claiming a saving or protection pass.\n', newline='\n')
p.write_text(p.read_text() + '\nThe original author patch had189CRLF lines against byte-identical LF source and failed Git apply-check before any source write. Preserve that original failure and packet; derive only LF transport bytes, require them to equal the complete diff generated from both pinned original/candidate files, then require Git apply-check GREEN. The adoption helper now enforces that measured transport guard before writes; no whitespace-ignore or patch refusal bypass.\n', newline='\n')
files = [row[0] for row in specs] + ['docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md']
assert set(g.git(R, 'diff', '--name-only').splitlines()) == set(files)
c.pipeline(R, 'fix: join causal protection evidence and retire repeated data recapture', files, 'HEAD:claude/p5-path-merge', g.runner, expected_head=BEFORE)
head = g.git(R, 'rev-parse', 'HEAD')
proof.update(head=head, clean=not bool(g.git(R, 'status', '--porcelain')))
(out / 'source-proof.json').write_text(json.dumps(proof, indent=2) + '\n')
p = A / 'current-v7.json'; value = json.loads(p.read_text())
assert value['p5_root_head'] == BEFORE
sync_path = A / 'sync-observed-capture-claim-20261125/progress.json'
value.update(p5_root_head=head, p5_current_root_code_head=head, p5_query_capture_union=proof, p5_live_runtime_jobs=0, p5_result_sync=dict(session=91159, progress_path=str(sync_path), snapshot=json.loads(sync_path.read_text()), previous_window=json.loads((A / 'sync-physical-observer-claim-20261125/progress.json').read_text()), full_alignment_or_deployment=False), updated_utc=datetime.now(timezone.utc).isoformat(), next='Full actual frozen static, SAME integrated source review, then genuine changed NEW4 and Fill x86/P5 test3; all18OPEN.')
p.write_text(json.dumps(value, indent=2) + '\n')
for name in (Path(__file__).name, 'configure_causal_observer_runs_20261125.py', 'prepare_causal_observer_runs_20261125.py', 'publish_current_p5_state_20261125.py'):
    (C / '.cache/p5-closure-20261123' / name).write_bytes((R / '.cache/p5-closure-20261123' / name).read_bytes())
print(json.dumps(dict(head=head, base=BASE, paths=3, phase_acceptance=False)))
