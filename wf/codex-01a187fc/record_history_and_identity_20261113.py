from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
H = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/history-budget-v1'
B = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8'

def io(p):
    assert p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\' + str(p))

def checked_json(p, sha):
    raw = io(p).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == sha
    return json.loads(raw)

hist = checked_json(H / 'DIAG-HISTORY-BUDGET-04AC-A/ROOT_ACTUAL_RESULT.json', 'eeb7812880ca8911222e62d5dfe2358c969976f7fcaf1e1f49b3833164a701a1')
assert hist['head'] == '04acde609bfbbcbb79f9e1c30bf370fb5509cefd'
assert hist['outcomes'] == {'passed': 1} and hist['exit'] == 0
assert hist['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING' and hist['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
obs = checked_json(B / 'ACTUAL_OBSERVE_RESULT_ATTEMPT2.json', '0f50a3aaf5db31f4a5396de5b3180fe326da38bd648559ca12309b5d066156b9')
assert obs['remote_requests'] == 1 and obs['exit'] == 0 and obs['status'] == 'ORIGINAL_READ_ONLY_IDENTITY_CAPTURED'
stamp = datetime.now(timezone.utc).isoformat()
absence = {'utc_recorded': stamp, 'observation': 'Actual exec chunk dbdb33, exit0, empty stdout', 'argv': ['docker','ps','-a','--filter','label=trader.linux-gate.label=DIAG-HISTORY-BUDGET-04AC-A','--format','{{.ID}} {{.Status}}'], 'scope': 'Only exact-label container absence; no removal performed'}
with io(H / 'DIAG-HISTORY-BUDGET-04AC-A/ROOT_CONTAINER_ABSENCE.json').open('x', encoding='utf-8') as f:
    json.dump(absence, f, indent=2); f.write('\n')

hist_note = f'ANSWER {stamp} TO ROOT: PRIMARY04ac native-history FIRST ENTRY diagnostic terminal Linux A PASS1/0others/CLEAN on actual SystemClock/Writer/GR1; expired read refused and invalidated trust/index, fresh bounded read rebuilt identical complete state. Actual eeb7812880ca8911222e62d5dfe2358c969976f7fcaf1e1f49b3833164a701a1; current original PG GREEN0/207 d385e340, exact source2584metadata/2583public, exact-label Docker absence observed. This is DIAGNOSTIC_NOT_QUALIFYING, not whole affected gate or S4 acceptance. Other S4 loops/census/cost, target ARM, integrated R6 producers/default, review/merge/deploy/full5/6 OPEN. Native21/H5 and previous passes reused.'
identity_note = f'ANSWER {stamp} TO ROOT: Original AnyIO identity ATTEMPT2 TERMINAL0 after original sync mutex acquired without override. Actual result0f50a3aaf5db31f4a5396de5b3180fe326da38bd648559ca12309b5d066156b9 / raw2c4be32e proves one READ-ONLY native request, actual trader-test aarch64/Python3.14.8/glibc2.41 UID/GID1000 and required data_id unchanged, existing runner lock custody available. First local-only refusal preserved. Observation window ENDED; no package install/bootstrap/deploy/image acceptance or network-cause proof. Next bind current image evidence and exact original maintenance envelopes before any separately released operation; AnyIO4.16 remains unadopted.'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(root, *args):
    return subprocess.run(['git','-c','core.fsmonitor=false',*args], cwd=root, env=env, check=True, capture_output=True).stdout

for root in (W, R):
    h = root / 'docs/HANDOFF.md'; raw = h.read_bytes(); s = raw.decode('utf-8').replace('\r\n','\n')
    anchor = '## Now (current entries only)\n'; assert s.count(anchor) == 1
    # Replace current launch claims with their terminal, preserving prior commit history.
    lines = [line for line in s.splitlines() if not (line.startswith('ANSWER ') and (('PRIMARY04ac native-history FIRST ENTRY current original defaultPG' in line) or ('SoleRoot claims R6 S4 FIRST bounded' in line)))]
    s = '\n'.join(lines) + '\n'
    s = s.replace(anchor, anchor+'\n'+hist_note+'\n\n'+identity_note+'\n',1)
    replacements = {
        '| P5 native PAPER PRIMARY effect receiver/completion |': '| P5 native PAPER PRIMARY effect receiver/completion | SoleRoot01a187fc / win-naji | PRIMARY04ac PG207 GREEN; changed genuine history-deadline diagnostic Linux A1PASS/CLEAN eeb78128. Native21/H5single on0ea reused. | Remaining S4 loops/census/cost/ARM, R6 callback/V2/capture/QUERY/preS9/default and full integrated acceptance OPEN. |',
        '| P5 native HTTP cancellation cleanup |': '| P5 native HTTP cancellation cleanup | SoleRoot / win-naji; PR179 preserved | Original6c8 qualification/2394/native20 reused. Actual original read-only identity attempt2 PASS0f50a3aa/native source held, local wait ended without override. | Current image join/original envelopes/deploy/native resolution/4.16 adoption and genuine HTTP cleanup remain OPEN. |',
        '| Phase 5 full closure |': '| Phase 5 full closure | SoleRoot01a187fc / win-naji | OPEN. PRIMARY04ac history first-entry diagnostic1PASS;0ea native21/H5 and native5/39/20/S0b4 reused. Original RED debt preserved. | Remaining R6 producers/default/additions, HTTP history/cleanup, full gates/integrated review/verified merges/deploy/acceptance. |',
    }
    for prefix, replacement in replacements.items():
        found = [line for line in s.splitlines() if line.startswith(prefix)]; assert len(found) <= 1
        if found: s = s.replace(found[0], replacement,1)
    arabic = '- نجح ضابط الاستعادة المعدّل على Linux بساعة حقيقية: يرفض القراءة المنتهية ثم يعيد بناء الحالة كاملة. وانتهت قراءة هوية حاوية الاختبار على الراوتر بنجاح بعد انتظار قفل المزامنة؛ لم يبدأ تثبيت مكتبات أو تشغيل الخزنة. الباقي ربط التشغيل والفحوص والقبول الكامل.\n'
    if root == R:
        a = '## ملخص للمستخدم (Arabic summary for the user)\n'; assert s.count(a)==1
        s = s.replace(a,a+'\n'+arabic,1)
    assert not git(root,'diff','--cached','--name-only')
    assert h.read_bytes()==raw; h.write_bytes(s.encode('utf-8'))
    git(root,'diff','--check','--','docs/HANDOFF.md'); git(root,'add','--','docs/HANDOFF.md')
    git(root,'commit','-m','Record history deadline control and actual native identity result')
    head=git(root,'rev-parse','HEAD').decode().strip(); branch=git(root,'branch','--show-current').decode().strip()
    git(root,'push','origin',branch)
    assert git(root,'ls-remote','origin','refs/heads/'+branch).decode().split()[0]==head
    print(branch,head,flush=True)
