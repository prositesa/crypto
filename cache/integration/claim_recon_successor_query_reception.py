from pathlib import Path
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/query-first-reception-v1'
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip()
assert head == 'be66b0b918b79a4b47aa10a18b94491bb390e79c'
p = W / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
claim = ('SOURCE_WIP / NATIVE_UNRUN. Owner recon_takeover successor / Root01a187fc / win-naji after p6_parent_failure_cleanup usage error; same codex/p5-native-reconciliation-runtime and same PR134 continuation, clean predecessorbe66 retained. Root released exact QUERY first-reception consumer before source: ONLY owned Store/Source recon_runtime.py and whole tests/unit/service/test_native_recon_adoption.py. Add separate original received mono/nullable historical boot/actual association event ID to NativeFillObservation; preserve original STREAM semantics and no invented boot, authenticate actual fill/audit/query note/order_event/dispatch/outbox before QUERY use. Actual same Source pass supplies reception authority, not DTOs; no Store-to-OMS import, no time restamp or no-scan claim. Corrected position9689 source review closed, native27UNRUN and eventual Root train union only. ALGO original sidecarbe66/9UNRUN and source review CLOSED0 DATA only retained; full Cover/child/quarantine/absence/SYSTEM/Source/default/native/gates/merge/phase remain OPEN. Initial normal sync86685 terminalLOCK_HELD retained, no override/cache mirror claim. No Docker/native during exclusive Claude TRAIN6F. NEW laws apply: exact clean pregate+affected all-owner evidence before ready/merge-supporting/full gate, causal proof, one writer/open-branch checks, shared-infra notice and Root exact-head current-main train integration. Next inspect exact causal schema, author meaningful real SQL QUERY reception/association controls, source/static checkpoint; no phase readiness. استلم الخلف نفس التسوية المحفوظة؛ لا إعادة فحوص ناجحة ولا قبول كامل قبل الربط والتحقق.')
indexes = [i for i, x in enumerate(lines) if x.startswith('P6 native publisher is RUNNING and NOT READY')]
assert len(indexes) == 1
lines[indexes[0]] = claim
indexes = [i for i, x in enumerate(lines) if x.startswith('| E13/E17 native reconciliation runtime |')]
assert len(indexes) == 1
lines[indexes[0]] = '| E13/E17 native reconciliation runtime | recon_takeover successor / Root01a187fc / win-naji | ' + claim + ' |'
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for command in [['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: continue native recon reception under successor'], ['git', 'push', 'origin', 'codex/p5-native-reconciliation-runtime']]:
    subprocess.run(command, cwd=W, check=True)
Q.mkdir(parents=True, exist_ok=False)
claim_head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip()
(Q / 'SUCCESSOR_CLAIM.json').write_text(json.dumps({'base': head, 'claim_head': claim_head, 'owner': '/root/recon_takeover', 'claim': claim}, indent=2) + '\n', encoding='utf-8')
print(claim_head)
