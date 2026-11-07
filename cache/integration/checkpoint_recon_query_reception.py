from pathlib import Path
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/query-first-reception-v1'
proof = json.loads((Q / 'SOURCE_PROOF.json').read_text(encoding='utf-8'))
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip() == proof['base']
for name, digest in proof['file_sha256'].items():
    assert hashlib.sha256((W / name).read_bytes()).hexdigest() == digest
p = W / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
claim = ('SOURCE_WIP / NATIVE_UNRUN. recon_takeover successor / Root01a187fc / win-naji continues SAME branch/task134 after predecessor usage error; pushed claim f7f02d542, original be66 retained. Root released exact Store/Source recon_runtime.py +whole test_native_recon_adoption.py; PR153 frozen Root supplier overlap explicitly released, not merged/superseded. Additive NativeFillObservation first_received_mono_ns, nullable historical STREAM boot and actual association event ID now wired into the two original Source protection-time consumers. QUERY DATA is joined through actual fill.audit_seq, strict 10-field OMS_QUERY_FILL_RECORDED, original QUERY journal note/hash, actual dispatch, prior original 8-field native reception and unique exact audited outbox. No Store-to-OMS import, caller admission, boot invention or time restamp. Original STREAM behavior retained; 46 original global test/helper ASTs exact; other original Store methods/globals exact except 3 declared consumer methods. New2 whole tests expand to10 nativeUNRUN: partial/full true SQL lineage, duplicate original STREAM/no renewal, actual association append abort/restart/exact reuse, missing-original/foreignboot/restamp/digest/effects/cause/outbox missing or ambiguous. Ruff/check/format/strictmypy3 GREEN;32 task-origin import contracts GREEN. Initial static draft findings retained; origin probe platform import fcntl failure retained, direct task module resolution corrected, not product/native evidence. Evidence physical-pass-publisher-v1/query-first-reception-v1/SOURCE_PROOF.json. Normal sync86685 and42795 terminalLOCK_HELD, no override/mirror claim. No Docker/native during exclusive Claude TRAIN6F. Corrected position9689/sourceCLOSED0/native27UNRUN and original ALGO sidecarbe66/sourceDATA_CLOSED0/new9UNRUN retained for eventual Root union. Full actual Source/cover/ALGO child/quarantine/absence/SYSTEM/default/PAPER/native/gates/review/merge/phase remain OPEN. Next Root integrated source review, exactclean pregate+printed affected all-owner leg after explicit gate release; send precise original position_absence_pending cut supplement and ALGO Desk prepared API before any extra-file edit. كود الاستقبال محفوظ وفحوصه الساكنة ناجحة؛ الاختبارات التنفيذية والقبول الكامل ما زالت مفتوحة.')
indexes = [i for i, line in enumerate(lines) if line.startswith('SOURCE_WIP / NATIVE_UNRUN. Owner recon_takeover successor')]
assert len(indexes) == 1
lines[indexes[0]] = claim
indexes = [i for i, line in enumerate(lines) if line.startswith('| E13/E17 native reconciliation runtime |')]
assert len(indexes) == 1
lines[indexes[0]] = '| E13/E17 native reconciliation runtime | recon_takeover successor / Root01a187fc / win-naji | ' + claim + ' |'
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for command in [
    ['git', 'diff', '--check'],
    ['git', 'add', '--', *proof['file_sha256'].keys(), 'docs/HANDOFF.md'],
    ['git', 'commit', '-m', 'feat(recon): retain original QUERY fill reception lineage'],
]:
    subprocess.run(command, cwd=W, check=True)
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip()
proof['source_head'] = head
proof['source_push'] = 'not a ready PR head; honest SOURCE_WIP/nativeUNRUN continuation, Root train only'
(Q / 'SOURCE_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(head)
