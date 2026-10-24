from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
out = root/'.cache/continuation-20261024/linux-runtime-reconciliation/guard-native-checkpoint'
assert not out.exists()
out.mkdir()
run = root/'.cache/continuation-20261024/linux-archives/L6-PROCESS-GUARD-SOURCE'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
native = json.loads((run/'L6-PROCESS-GUARD/result.json').read_text())
static = json.loads((run/'static-result.json').read_text())
assert native['head'] == '0ea3876faffcd58b4739265ba730df72c8503571'
assert native['exit'] == 0 and native['source_unchanged'] is True
assert native['log_sha256'] == '067709bf197c25b08545bcf1f3c3a5dd2636798204430514c517f6779fc94cfc'
assert '11 passed in 6.63s' in (run/'L6-PROCESS-GUARD/run.log').read_text()
assert static['actual_worktree_mypy_exit'] == 1
assert static['mypy_log_sha256'] == '55356479a4ade371c48e106565905b4f8713c5b39ab082a8e2dec86a42c5ce71'
assert (run/'actual-worktree-mypy.log').read_text().count('error:') == 2
def git(t,*a):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
updates = []
for number,t in enumerate((tree,root)):
    assert not git(t,'status','--porcelain')
    p = t/'docs/HANDOFF.md'
    raw = p.read_bytes()
    text = raw.decode('utf-8')
    (out/f'{number}.HANDOFF.before.md').write_bytes(raw)
    old = '- اعتماد CLI الفعلي على WindowsVault ما زال إصلاحًا تقنيًا مفتوحًا. مكونات خزنة Linux محفوظة قيد الدمج والفحص؛ لا ادعاء باكتمال التشغيل أو النشر.'
    new = '- اعتماد CLI الفعلي على WindowsVault قيد الإصلاح. نجحت حراسة العملية في11حالة Linux فعلية؛ بقي تركيب الخزنة والأوامر وفحص الأنواع وإزالة بقايا Windows، دون ادعاء اكتمال التشغيل أو النشر.'
    assert text.count(old) == 1
    text = text.replace(old,new,1)
    a = text.index('## Now (')
    b = text.index('## Work board (',a)
    now = text[a:b]
    old = ('- **ROOT exact5 functional metadata paths are now CLAIMED** on the board; source only\n'
           '  after successfulsync. Only authorized fileformat CRED row, AEAD/HKDF fences and\n'
           '  independent pins; generic scanner/unrelated grants unchanged. KR4 format12 remains\n'
           '  cached: the preimage guard refused a moving errors dependency before any source\n'
           '  write. Wait for coherent sealed owner4/errors ABI, then apply both components once.\n')
    new = ('- **Functional metadata5 is frozen/cache-only and BLOCKED by independent source review.**\n'
           '  Candidateb2f21df8 adds external submodule names that the pinned import-linter rejects,\n'
           '  and its combined Binance fixture overlaps AR-SB-03. No source applied or native pass\n'
           '  claimed. KR4 proposes the smallest supported AST fence with independent negatives;\n'
           '  ROOT must claim/release any additional paths before changing that seam. Existing\n'
           '  Windows controls and generic scanner remain unchanged. Format12 remains cached until\n'
           '  coherent reviewed writerV2/errors pins; original b2f21df8 and rejected pins retained.\n')
    assert now.count(old) == 1
    now = now.replace(old,new,1)
    old = ('  ROOT guard2 source11a79ddf/peerf20e665d is applied in the task worktree in this\n'
           '  checkpoint: Ruff/format GREEN, actual-worktree mypy and11 native cases PENDING.\n')
    new = ('  ROOT guard2 source11a79ddf/peerf20e665d is applied: actual11 LinuxPASS on source\n'
           '  0ea3876f, all1281pins unchanged, raw067709bf, Python3.14.8. Ruff/format GREEN.\n'
           '  ActualWT mypy is RED solely on existing console.py78/79 (unreachable/msvcrt),\n'
           '  raw55356479; no guard diagnostic. MV owns the Linux console repair; rerun after it.\n')
    assert now.count(old) == 1
    now = now.replace(old,new,1)
    now = now.replace('  claims must precede that implementation. Historical SI3 candidate1429 is not CORE acceptance.','  claims/release are recorded below. Historical SI3 candidate1429 is not CORE acceptance.')
    now = now.replace('  ROOT exact2 process_guard/test_process_guard paths. Source AFTER successfulsync.','  ROOT exact2 process_guard/test_process_guard paths, released by sync35244 EXIT0 at a5e16e3c.')
    text = text[:a]+now+text[b:]
    rows = {
      'Linux process memory guard': ' BOUNDED NATIVE CLOSED: exact2 d0fb9498/de8aa832, source11a79ddf/peerf20e665d. Actual11 LinuxPASS on0ea3876f/all1281pins unchanged/raw067709bf/Python3.14.8. Ruff/format GREEN; actualWT mypy overallRED only oldconsole78/79/raw55356479, ownedMV. Guard before actual key custody; no fullCLI/L6 acceptance. ',
      'Linux L6 functional scope and import contracts': ' BLOCKED CACHE5 b2f21df8, independently found unsupported external-submodule forbidden options and overlapping AR-SB03 fixture; no tracked source/native applied. Exact5 claims released by sync31337 EXIT0; new supported AST seam/additional path claims pending KR4 proposal. Preserve original candidate, oldWindows controls and generic scanner. ',
      'Linux CLI native vault integration': ' ACTIVE exact15/proposalce3f2117, released sync35244 EXIT0. MV writes cache-only real Linux factory+7verbs+old controls; public market/risk Vault-cold. Shared native Masker/FIFO keys/noWindows fallback. Actualguard11PASS; claimed console must remove existing mypy78/79 failures. FullCLI/L6/backend/deployment acceptance OPEN. ',
      'Linux L6 public transaction owner (A3)': ' ACTIVE exact4, v1 frozen6ce8641f/independent review d9227ba5+837e6ca1. Author handoff_audit prepares separate v2 for3 bounded findings: rotation reauthentication, closed invalid-input/ctor frames, MAXgeneration missing-delete no-op. No v1 mutation/no native acceptance; root waits for independent v2 review before applying with format12. ',
    }
    lines = text.splitlines()
    for task,state in rows.items():
        found = [i for i,line in enumerate(lines) if line.startswith('| '+task+' |')]
        assert len(found) == 1,task
        parts = lines[found[0]].split('|')
        parts[3] = state
        lines[found[0]] = '|'.join(parts)
    text = '\n'.join(lines)+'\n'
    assert p.read_bytes() == raw
    p.write_text(text,encoding='utf-8',newline='\n')
    subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--','docs/HANDOFF.md'],cwd=t,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=t,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: record actual Linux guard proof and blocked import-fence candidate'],cwd=t,check=True)
    branch = git(t,'branch','--show-current')
    subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=t,check=True)
    updates.append({'branch':branch,'head':git(t,'rev-parse','HEAD')})
result = {'updates':updates,'native':native,'static':static,'full_runtime_migration':'OPEN','metadata5':'FROZEN_BLOCKED_NOT_APPLIED'}
(out/'receipt.json').write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(result),flush=True)
