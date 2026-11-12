from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R,
                          env=env, check=True, capture_output=True, text=True,
                          encoding='utf-8').stdout.strip()
assert git('branch', '--show-current') == 'main'
assert not git('diff', '--cached', '--name-only')
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
decisions = [
    "1. ACKED restart: use the existing genuine E2 QUERY path, with its durable QUERY evidence, exact E2 machine effects and the corresponding original RAM source accounting. Do not exempt unverified nonterminal VERIFY_ORDER debts from HELD and do not classify every nonterminal order as corruption. Re-derive which debt is discharged from the actual QUERY transition, retaining new PROTECT_FILL/INCIDENT or other effects. A genuine working ACKED order must not force a forever-HELD restart. This means the terminal embedded-read/no-risk-row optimization cannot be the only path. No fabricated Saved or no-op evidence.",
    "2. MARKET reception: ACK the explicit durable contract amendment needed for actual MARKET-hosted PRIMARY reception; reject a blind mirror of _complete_primary_observed inside _retire_market. On exact04e paper_risk.py:1287-1396 the original contract explicitly requires SUBMIT_ORDER and same economic ancestry; the change must qualify genuine MARKET Saved/current cut plus original SENT PRIMARY dispatch, actual received delivery/cursor/ordinal/fill identity, ordered complete prefix and replay. Keep old SUBMIT evidence valid. Source-owned retained MARKET reception gets its own authenticated owner/task path and zero-PRIMARY refresh succeeds with no observation debt; retirement only reaps/accounts already admitted work and must not introduce a surprise new write. Historical/future/account-only or already consumed events cannot mint a PRIMARY result. Ordinary market acceptance tests must change with the same source. Measure the unchanged second-SUBMIT join as a bounded existing-producer control if intake permits it; it is not a production fix because the last order still needs MARKET reception. Before changing an origin format, send the exact closed schema and replay plan: Root owns src/trader/store/repos/paper_protection.py (v1 parser276/313) and app.py; no silent format widening. Claude owns the listed shared6 Source/runtime/native/Store files and own receiver files after04e+5477 union. Root will supply the corresponding protection parser hunk if a format change is actually needed.",
    "3. Horizon: admit no new work with an expired stage horizon; preserve original cancellation and retained physical ownership. Classify after physical retirement from the original completion receipt, never a fresh read under the expired horizon: committed receipt => COMMITTED_THEN_REFUSED (or completed DATA if the existing boundary remains valid), proved never-dispatched => NOT_SENT, genuinely unreaped/undetermined => UNKNOWN. A late observed known FULL is not UNKNOWN and must never be replayed. Keep existing post-FULL currentness refusal unless a separately qualified narrow boundary changes it; no global relaxation or guessed minimum FULL duration. New work needs fresh original admission/census; a stale cut cannot grant S9. Cover expiry before dispatch, after FULL, during collection, cancellation and two-debt cleanup.",
    "4. Budget: current input is bee85/7d3cab plus union5477, not8ba/P21668. The protection loops are already repaired, but this does NOT repair all Claude-owned replay/enumerator loops. Use explicit writer.check_read_budget per growth-dependent decode/dispatch/event/effect/ancestry/completion comparison under the existing single owned budget. The union census takes deadline_ns and returns four values including NativePaperProtectionCensus; call it without nesting read_budget. Carry that census through plan/twin/read-back. Name and qualify the remaining _sync/_consume and completion enumerator checkpoints, including the post-commit path and real-clock large history. Do not put a read-only budget around a FULL transaction; post-commit refusal remains a known committed result.",
    "5. Constructor alternative: preserve the existing retained startup contract; DO NOT pass Runtime.start's report_wait deadline into the constructor's physical replay. I verified04e paper_runtime.py:394-409: only observation is finite and later start calls observe the same job; this is incompatible with killing every large-history replay after8s. No Root store/runtime.py hunk is released for that proposal. Keep constructor work off the event loop under original Writer custody, retain and observe it through report timeout, and do not renew/restart it. Independently measure large-history startup/retirement and bounded stage reads; never claim a report timeout proves physical cancellation. If a separate physical replay limit is required, propose it against the actual registered setting/spec before implementation, not by reinterpreting report_wait.",
    "6. Reciprocal S9 state: record Source-owned lifecycle state bound to the original runtime/actor/task. Stage open is refused after S9 has started; S9 is refused while a PRIMARY stage is open/held, unfinished physical work or faults remain. Set/check state at the existing admission boundary without an await gap. HELD is registered DATA with remaining debt and no pending physical work; corruption, cancellation and retirement failure remain errors, and clean close must release bindings even for HELD DATA. Stage terminal-ready/terminal-held and S9-started are distinct facts, not caller booleans. Provisional closed result and typed held ABI is acceptable as design only; send frozen actual signatures/source before Root wires app.py. No broad RuntimeError catch. Reuse the one current protection read-loan boundary; no duplicate latest/install loan arm. Any RECEIVER role extension requires its exact authenticating inputs/method allowlist on the current union before Root's hunk."
]
packet = {
    'status': 'ROOT_DESIGN_DECISIONS_NOT_IMPLEMENTATION_OR_ACCEPTANCE',
    'utc': stamp, 'design_source': '04e44aca2cf5d8800bfcb067523dabd0cea14058',
    'review_sha256': '1ecc78c275620173c7808d14a39a547401aed1632e8794215de09d925409b485',
    'current_union_sha256': '5477beb7aa87ea43b604f0964b932c2805a61949b014410dee2ed9d6bee3c5c2',
    'decisions': decisions,
    'not_done': ['stage2 source/ABI', 'genuine producer controls', 'integrated startup', 'whole gates', 'deployment', 'phase5/6 acceptance']
}
P = R/'.cache/claude-85437152/p5-primary-receiver/ROOT_STAGE2_SIX_DECISIONS_20261112.json'
P = Path('\\\\?\\'+str(P))
assert not P.exists()
raw = (json.dumps(packet, indent=2, ensure_ascii=False)+'\n').encode('utf-8')
P.write_bytes(raw)
digest = hashlib.sha256(raw).hexdigest()
p=R/'docs/HANDOFF.md'
old=p.read_text(encoding='utf-8')
entries = '\n\n'.join('ANSWER '+stamp+' TO CLAUDE: '+value for value in decisions)
entries += f'\n\nANSWER {stamp} TO CLAUDE/ROOT: Six Stage2 decisions saved in ROOT_STAGE2_SIX_DECISIONS_20261112.json sha256 {digest}; verified actual current originals before disposition. Source/ABI not yet frozen; no app integration or phase acceptance claimed. Cold-risk observer6c8 capture boundary independently CLOSED0 source (3dd58f68), canonical PG TERMINAL0/11 (1dd7b75d), all2489 held. Root releases exactly the failed cold-risk selector and corrected UTF8 tripwire as DIAGNOSTIC_NOT_QUALIFYING, through unchanged receipt wrapper; original2392PASS/2FAIL/1skip remains RED. PRE-P5-ORIGINEAE-R2-A now terminal RED exit3 at original6h limit around66%, with visible failures; full receipt CLEAN/source held, actual failure artifact archive/diagnosis in progress, no replay or qualification. No-HC original author still repairs OPEN2 under PR176, no image or router act.'
s=old.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entries+'\n',1)
def row(title,value):
    global s
    matches=[line for line in s.splitlines() if line.startswith('| '+title+' |')]
    assert len(matches)==1,title
    s=s.replace(matches[0],value,1)
row('P5 native PAPER PRIMARY effect receiver/completion','| P5 native PAPER PRIMARY effect receiver/completion | Claude85437152 / win-naji; claude/p5-primary-receiver; Root app/protection contracts | Stage2 review NEEDS_CHANGES, no frozen ABI. Root six decisions '+digest[:8]+' answered: genuine durable ACKED QUERY, explicit authenticated MARKET reception amendment, receipt-derived late FULL classification, single budget plus decode checkpoints, preserve retained constructor observation contract, reciprocal stage/S9 state. Current union5477 input accepted; actual04e+union source integration and revised source/controls pending. No borrowed fake Saved/terminal bypass. Runtime/path/full5 OPEN. |')
row('P5 current PAPER consumer integration','| P5 current PAPER consumer integration | Root actual qualification / win-naji | Currenteae integrationIR3d9/sourceIR104a/currentDEFAULTPG0/207paths. R2 PRE-P5-ORIGINEAE-R2-A TERMINAL RED exit3 at original6h deadline near66%, visible failures; CLEAN/source held receipt. Root archives actual artifacts and diagnoses before any replay. Earlier interruption retained. Native154 remains queued after RouteB window; original3bd financialRED6432 retained. No full-phase claim. |')
row('P5 native HTTP cancellation cleanup','| P5 native HTTP cancellation cleanup | Root source/qualification / win-naji | AnyIO4.16 approved; original4.15.1 defect retained. x86 resolution PASS57/report9b44. PR175 affected11 RED2392/2/1skip preserved; UTF8c7/currentPG0. Diagnostic observer6c8 source review3dd58f68 CLOSED0/currentPG1dd7b75d0/11/all2489held; Root releases only cold-risk+UTF8 diagnostic, not source qualification. Native helper410529 reviewed7da85, actual10new+10retained controls c1bb81bb. ARM resolution/coherent locks/current regression/finaltrain OPEN. |')
row('Phase 5 full closure','| Phase 5 full closure | Root actual failure diagnosis/HTTP/runtime and Claude receiver / win-naji | OPEN. eae current207 affected R2 TERMINAL RED at6h with failures, archive/diagnosis underway; earlier interruption and financialRED held. Actual narrow11 RED2392PASS2FAIL; UTF8fixed, cold-risk observation diagnostic next. AnyIO4.16 approved, ARM/adoption pending. Protected PRIMARY/fill/durable/recovery/default/additions/finaltrain/review/merge/deploy/acceptance remain OPEN. |')
s=s.replace('فحص Linux لكل الأجزاء المتأثرة انقطع بلا نتيجة؛ يجري استئناف نطاقه غير المكتمل بعد تشغيل Docker.', 'فحص Linux الموسّع انتهى عند مهلة الست ساعات قرب٦٦٪ مع إخفاقات؛ يجري حفظ سجله وتشخيصه قبل أي إعادة.',1)
for paragraph in list(s.split('\n\n')):
    if paragraph.startswith('ANSWER 2026-11-12 16:04 UTC TO CLAUDE/ROOT: Cold-risk observer2f4a'):
        s=s.replace(paragraph+'\n\n','',1)
assert p.read_text(encoding='utf-8')==old
p.write_text(s,encoding='utf-8',newline='\n')
git('add','docs/HANDOFF.md')
git('commit','-m','docs: resolve receiver contracts and record actual gate timeout')
head=git('rev-parse','HEAD')
git('push','origin','main')
assert git('ls-remote','origin','refs/heads/main').split()[0]==head
print(json.dumps({'head':head,'decision_sha256':digest,'status':'PUSH_VERIFIED'}))
