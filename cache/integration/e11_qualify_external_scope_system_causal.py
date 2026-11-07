import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-system-startup-recovery'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/system-startup-recovery-v1'
BASE = '56cbf5f57fe043000ecb984b73aadeb54bcfb48a'

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

assert git('rev-parse', 'HEAD').decode().strip() == BASE
assert not git('status', '--porcelain')
out = Q / 'EXTERNAL_COMPONENTS_SCOPE_QUALIFICATION.json'
assert not out.exists()
paths = ('.cache/p5-design/PLAN.md', '.cache/brain-design/PLAN.md', '.cache/ROADMAP.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/readme-answers.md')
raw = {p: (R / p).read_bytes() for p in paths}
pins = {p: sha(value) for p, value in raw.items()}
assert pins['.cache/p5-design/PLAN.md'] == '9d693939be2729ccd5d99607ee832337e8c6e8579b9486c903aee517bb19aa62'
assert pins['.cache/brain-design/PLAN.md'] == '48baab48764f4f101d03f1ee117dc73eba6a8c836b23b77389d095cf5a0ac56e'
marker = '## AMENDMENT EXTERNAL-COMPONENTS-20261107 - approved selective integration'
prefixes = []
for p, expected in (('.cache/p5-design/PLAN.md', 'a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d'), ('.cache/brain-design/PLAN.md', 'c588a63edf99ea01bb27a813451f146785e800fd7e0fbd63a33059612b22cbdc')):
    old_path = R / '.cache/external-components-20261107/before' / p
    old = old_path.read_bytes()
    assert sha(old) == expected
    now_text = raw[p].decode('utf-8').replace('\r\n', '\n')
    assert now_text.count(marker) == 1
    original_prefix = now_text.split(marker)[0].rstrip('\n')
    assert original_prefix == old.decode('utf-8').replace('\r\n', '\n').rstrip('\n')
    prefixes.append({'path': p, 'current_sha256': pins[p], 'original_backup_sha256': expected, 'original_prefix': 'Exact entire original text after only EOL normalization and terminal blank-line removal; new allocation is additive.'})
assert 'EXTERNAL-COMPONENTS-20261107' in raw['docs/spec/RULES-PRECEDENCE.md'].decode('utf-8')
assert 'CCXT' in raw['docs/spec/readme-answers.md'].decode('utf-8')
assert 'OpenMausBot' in raw['docs/spec/readme-answers.md'].decode('utf-8')
assert all((R / p).read_bytes() == value for p, value in raw.items())
record = {'utc': datetime.now(timezone.utc).isoformat(), 'decision': 'EXTERNAL-COMPONENTS-20261107', 'status': 'CURRENT_ADDITIVE_SCOPE_QUALIFIED_FOR_EXISTING_SYSTEM_CAUSAL_TASK_NO_RUNTIME_ADOPTION', 'current_inputs': pins, 'original_prefix_qualification': prefixes, 'effective_owner': 'Root/E11 same SYSTEM startup recovery goal; only original causal test/retained-journal assertion remedy+Rule42 is released. Product Engine/OMS/runtime_inputs/native4 primitive writes remain unreleased until actual original cause. Native0 during ClaudeTRAIN7.', 'p5_effect': 'Current P5 plan9d693939 supersedes currenta370 hash. CCXT capability/identity/precision/limits/errors/rate/UNKNOWN matrix attaches to existing adapter/recon/MV/KR/FV owners, initially public/read-only/offline, pinned acquisition/license/NOTICE/dependencies and measured gap required. It adds real Phase5 disposition/delivery debt; this SYSTEM test does not provide that matrix or silently omit it. Private CCXT transport still requires actual SafeBox/signing qualification; no second executor or financial/order/risk authority.', 'p6_effect': 'Current brain plan48baab assigns official CLI/quota/reset/error/network reference comparison to existing B5-7/B12-14 owners, reusing existing Claude OpenMausBot analysis/current OUR CLI pins. No credential-file access/sign-in import/API-key requirement/general tool-using warm brain/extra quota or new native ownership. B4/B9 lifecycle and B11/FN8 UI remain their actual owners and order.', 'unaffected_system_contract': 'Entire original P5 text inclS3/E11/E13/N2/N7/AM5 preserved exactly before appended amendment. Original Sys/OMS/journal APIs and actual native actor/Task/Writer/Clock/system-ledger scopes are byteexact frozenb9. New components do not alter this original SYSTEM scan reducer, CREATED/SENT meaning, no resend, recovery resource custody, current source leases, timers, gate requirements or test predicates. Reuse existing actual source/preflight while qualifying newly changed plan/spec hash; no passed TRAIN evidence replay merely for allocation.', 'safety_and_acceptance': 'Acquisition/disposition belongs to owning current5/6 integration task under Root allocation audit, not this test lease. No package install/upstream import/native/paid/LIVE/deploy/gate pass or phase closure. Full5/6 includes new assigned dispositions/deliveries and all original source/gates/merges/release; remains OPEN.'}
out.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
p = W / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
state = ('e11_takeover / Root coordinator / win-naji; CURRENT PLAN9d693939 +EXTERNAL-COMPONENTS-20261107 qualified (oldcurrenta370historical); originalP5S3/E11/E13/AM5 textprefixEXACT, nativeSYSalgorithm/leases unchanged. CCXT P5matrix +OpenMausBot P6CLI/quota/network dispositions are ADDITIONALcurrent5/6 owner debt underRootaudit; no install/private transport/secondauthority or silentomission. Own release remains ONLY originalcausaltest+measuredfreshjournalassertions+Rule42; Engine6b/OMSd37/products/oldtests byteexactb9/native0. Freshfacade remedySOURCE56cbf5/ proof055dc58b/test57d7449/actualstatics3GREEN3072e7; oldEA4/DBCC reviewOPEN1/static9d retainedhistorical. Capture SAMEoriginal owner._native._journal +realWriter/Clock, wholecausalcaseAST/2s/20000/oracles/cleanup EXACTDBCC. Rule42sourceparagraphff396 samefixcommit RootmirrorsONLYrule, not wholeoldfeatureAGENTS. Current amendment proof Q/system-startup-recovery-v1/EXTERNAL_COMPONENTS_SCOPE_QUALIFICATION.json; next freshclean defaultpregate +Root fixed-delta prep review, actualORIGINALdiagnostic ONLY afterTRAIN7release/Rootdispatch. No guessed4primitivefix/no methodmovebaseline waiver; allnative/allowner/whole/MAIN/phase5-6 OPEN.')
for prefix in ('- **P5 SYSTEM startup recovery CURRENT:**', '| P5 SYSTEM startup recovery |'):
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1
    lines[hits[0]] = prefix + ' ' + state if prefix.startswith('-') else prefix + ' e11_takeover / Root coordinator / win-naji | ' + state + ' |'
prefix = '- P5 SYSTEM startup recovery:'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = prefix + ' تأهل تعديل المكوّنات مع نسخة الخطة الحالية: مقارنة CCXT للخامسة ومراجع OpenMausBot للسادسة تبقيان ضمن التسليم عند ملاكهما. تصحيح دفتر OMS محفوظ دون تغيير القياسات؛ فحص التجهيز الحالي والمراجعة ثم القياس الفعلي باقيان، والمنتج دون تعديل.'
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for argv in (['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: qualify current external-component amendment for original SYSTEM recovery scope'], ['git', 'push', 'origin', 'codex/p5-system-startup-recovery']):
    subprocess.run(argv, cwd=W, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
(Q / 'EXTERNAL_COMPONENTS_SCOPE_COMMIT.json').write_text(json.dumps({'head': head, 'source_fix_head': BASE, 'scope_proof_sha256': sha(out.read_bytes()), 'current_p5_plan_sha256': pins['.cache/p5-design/PLAN.md'], 'native': 'UNRUN'}, indent=2) + '\n', encoding='utf-8')
print('SCOPE_HEAD', head)
print('PROOF', sha(out.read_bytes()))
