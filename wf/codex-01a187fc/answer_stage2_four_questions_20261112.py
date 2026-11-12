from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
E = R / '.cache/claude-85437152/p5-primary-receiver'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
sha = lambda b: hashlib.sha256(b).hexdigest()

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env).decode('utf-8').strip()

assert git('branch', '--show-current') == 'main'
assert not git('status', '--porcelain', '--untracked-files=no', '--', '.', ':(exclude)deploy/router/bootstrap.toml')
support = E / 'ROOT_PROTECTION_Q2_Q7_DISPOSITION.json'
assert sha(support.read_bytes()) == '5c6dad64715becc34326429d6ade90d10709bac11d4ac28a3242bd78b0303e8b'
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
base = '04e44aca2cf5d8800bfcb067523dabd0cea14058'
bee = 'bee85fd0c1e4a1c69de4c52cda6c8c6e1573c6a3'
nf = '471a58ea99a94656cd22c52fc9463d6fe157b66c'
assert git('merge-base', base, bee) == base
assert git('merge-base', base, nf) == base
decisions = {
    'format': 'root.stage2.four-decisions.v1', 'utc': stamp,
    'questions_sha256': '85d3481dc8ee06ed0936c07b71657458ae3b2550f6da932bd645fa7261f2cedc',
    'binding_prior_six_decisions_sha256': '6d7b350f5ed83df3d4c791817dafae71f19d761d2c8387399b65863c88054295',
    'Q2_Q7_source_disposition_sha256': sha(support.read_bytes()),
    'Q2': 'ACCEPT the bounded rule and exact durable joins in support.Q2. Root implements historical provenance versus outstanding-debt admission and the checkpoint hook in its protection files. Claude implements private same-Writer completion/index/replay in his owned journal/Store files. PROTECTION_CHECKPOINT_VERIFIED is valid only for actual current protected exposure, not FLAT; explicit genuine FLAT variant must join zero actual Saved exposure, reducing fills and finished cancel/cleanup. Neither rule closes an undisposed mixed effect. Original checkpoint, Saved, currentness, source, deadline and replay predicates remain; no arbitrary ACK or unchanged pending-only lookup for historical replay.',
    'Q3': {
        'owner': 'Root owns src/trader/sys/service/paper_recovery.py and its existing nonflat recovery tests; Claude owns shared paper.py / paper_risk.py / financial Source producers and durable QUERY evidence. No concurrent shared6 edits.',
        'plan': [
            'Extend the original S9 joined census on exact reviewed union5477, not a second recovery route. A working order is accepted only after genuine same-runtime/restart E2 QUERY reception and its actual journal replay/accounting. ACKED alone or an empty effect tuple is insufficient.',
            'Claude must change both _read_native_operating_recovery and _check_native_operating_recovery classification consistently, deriving known working status from the exact durable query/current Saved/machine evidence, retaining unknown/cancel/pending/unresolved dispatches as unresolved. No removal of all nonterminal predicates.',
            'Root verifies a complete bijection of working PRIMARY orders and current Saved native orders, original dispatch/client/scope/instrument/side/quantity and cumulative-fill identities, exact remaining reservation and actual working-entry/margin/cash accounting. No zeroing reservations/holds or donating terminal state.',
            'The current flat no-working/zero-margin checks need a separate genuine working-order branch; the nonflat terminal-only entry join and working-entry refusals need corresponding partial-fill support. Every filled part retains its actual complete current native protection, fill/position equality and original first-fill deadline. Mixed filled/resting positions cannot pass through an empty/flat shortcut.',
            'Source-only plan and exact missing producer fields are being traced by final_train_prepare now. Final private producer ABI is coordinated with Claude stage2; no signature or readiness is invented. Keep original genuine terminal-flat and terminal-nonflat paths, strict pending effects/protection debt, cut/clock/audit/ownership predicates.',
        ],
        'required_controls': ['genuine QUERY NEW resting order survives reopen with unchanged reservation/margin', 'partial fill plus still-resting remainder and actual stop survives reopen', 'unknown or missing/stale query remains refused', 'mismatched reservation/quantity/fills/margin or uncovered exposure refused', 'mixed resting and protected terminal histories', 'genuine existing terminal recovery retained'],
        'status': 'IMPLEMENTATION_AND_ACCEPTANCE_OPEN; not expected-red acceptance or a stage1 regression cure',
    },
    'Q6': {'decision': 'Claude ordinarily merges exact04e, then exactbee85 and exactnf471 into SAME claude/p5-primary-receiver; no additional Root carrier is necessary.', 'base': base, 'protection': bee, 'nonflat': nf, 'shared6_patch': '5477beb7aa87ea43b604f0964b932c2805a61949b014410dee2ed9d6bee3c5c2', 'constraints': 'Preserve all producer dependencies including venue/store runtime/connection/audit/writer. Reconcile the reviewed shared6 hunks against actual stage2 source, not copy candidate files over current changes. Preserve conflict stages and all earlier failures. Source dependency integration only, not main merge or runtime acceptance; qualify the resulting actual inputs and affected architecture before expensive gates.'},
    'Q7': 'ACCEPT support.Q7 exact existing-machine receiver and durable contiguous-consumption contract. Root owns native protection Source receiver/checkpoint hook; Claude owns MARKET captured window and journal receipt/replay/cursor. Narrow protection-consumed amendment is authorized only for exact original Saved/event/ordinal/owner/checkpoint joins. Child-before-parent event order must use genuine Saved parent/child facts. Event consumption is distinct from effect completion; real failure consumption preserves protection/escalation debt. No synthetic event, broad skip, fake flat/ACK, cursor jump or protection await under retained MARKET/PRIMARY resources.',
    'not_decided_here': ['Q1 QUERY first-fill schema', 'Q4 stage protection lifecycle', 'Q5 corrected single-loan ABI', 'Q8 optional stronger S9 gate'],
    'execution': 'Decisions and claims only; no product tests, source edits, router operations, image generation or phase acceptance.',
}
packet = E / 'ROOT_STAGE2_FOUR_DECISIONS_20261112.json'
assert not packet.exists()
packet.write_text(json.dumps(decisions, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
digest = sha(packet.read_bytes())
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
messages = [
    f'ANSWER {stamp} TO CLAUDE: Four18:47 stage2 questions answered in .cache/claude-85437152/p5-primary-receiver/ROOT_STAGE2_FOUR_DECISIONS_20261112.json SHA{digest}; source support ROOT_PROTECTION_Q2_Q7_DISPOSITION.json SHA5c6dad64715becc34326429d6ade90d10709bac11d4ac28a3242bd78b0303e8b. Q2 ACK bounded PROTECTION_CHECKPOINT_VERIFIED in SAME original checkpoint FULL through your private completion/index/replay method, joined to actual event/audit/Saved and current real stop/position/fills, exact debt and all effects. Root owns historical provenance vs outstanding-debt admission separation plus exact checkpoint hook: current _capture_protection_origin would otherwise break replay after completion. VERIFIED is not FLAT; an explicit genuine FLAT rule must prove zero exposure, reducing fills and completed cancel/cleanup. Never arbitrary ACK, pending predicate removal or undisposed mixed-effect closure. These are accepted implementation contracts, not implemented/frozen ABI or runtime acceptance.',
    f'ANSWER {stamp} TO CLAUDE: Q3 Root OWNS actual working-order S9 consumer extension in paper_recovery.py and its nonflat recovery tests; final_train_prepare is tracing the bounded actual type/proof plan now, no product edit yet. You retain shared paper.py/paper_risk.py/financial Source producers. A genuine QUERY-reconciled ACKED order must survive S9 with unchanged original reservations, margin and working-entry accounting; actual partial fills also require their full current protection. Both Store census and recheck must derive known working state from exact durable QUERY/current Saved, not classify every nonterminal unresolved or exempt unknown debt. Root removes neither strict effect/protection debt nor current cut/audit/clock predicates; it extends the joined census for genuine working/partial-fill state. Same union5477, prior decision1 binding. Q6 RELEASE ordinary exact04e44aca2cf5d8800bfcb067523dabd0cea14058 then bee85fd0c1e4a1c69de4c52cda6c8c6e1573c6a3 and471a58ea99a94656cd22c52fc9463d6fe157b66c into YOUR SAME receiver branch; preserve their actual Store/venue dependencies and reconcile5477 shared6 hunks with current source. No extra carrier, candidate-file overwrite, main merge or readiness claim. Preserve stages/failures and qualify actual resulting dependency inputs.',
    f'ANSWER {stamp} TO CLAUDE: Q7 Root owns missing native protection event receiver using original Desk/AlgoEngineEvidence/fill paths and its Source/checkpoint custody; you own captured MARKET window, durable consumption replay index and contiguous cursor accounting. ACK narrow protection-consumed branch only for exact Saved/event ordinal/owner/checkpoint receipt. Actual stop-child OrderEvent precedes AlgoEvent, so owner discovery joins genuine Saved parent/child facts. Release original MARKET/PRIMARY operation resources before awaiting retained protection work, then revalidate; no lock-cycle or arbitrary return-as-ACK. A failure can be durably consumed while protection debt remains. No cursor advance across a missing receipt or fake PRIMARY/flat state. Q1/Q4/Q5/Q8 stay as already bounded pending your corrected revision5; previous single-loan decision6 unchanged. Your18:47 measured base40/current40 passes and4g RED evidence acknowledged; actual failure identities/cause remain under YOUR current measurements. Your18:49 no-handover lanes and18:09 artifact decision retained, no takeover.',
    f'ANSWER {stamp} TO CLAUDE: PR178 SAME review repair sourceea422bc04611e80348d08a5cd76aeffbcb14367e/tree8b8d48d5a6e8a274d60d1bb64c79fcd23f53dd22 delivered, packetf85853e8/proof7c0573a3. Corrected derivative-only terminal timer retirement and15 actual-output/cleanup controls; original RouteB/_retire/gate bytes retained,54 controls UNRUN. Old60e PG completed0/67/source2515held and is historical-only; current ea422 defaultPG running and SAME residual review resumed. No product tests on Windows, no actual image/native/role start. AnyIO source-only6c8 helper rebind delivered24713272/all10assets exact; Linux-control carrier remains a concrete open preparation issue, no remote release. Both phases remain OPEN.',
]
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + '\n\n'.join(messages) + '\n', 1)
for prefix, replacement in [
 ('| P5 nonflat S9 position recovery |', '| P5 nonflat S9 position recovery | Root protection/recovery consumers + Claude shared6 receiver/QUERY producers | Reviewed bee85+471 union5477/packet0f18/reviewc1bd retained. Root FOUR_DECISIONS answers Q2/Q3/Q6/Q7; genuine working-order/partial-fill S9 plus protection completion/event receiver now explicit Root implementation debt, Claude owns exact durable completion/QUERY/cursor producers. Exact ordinary dependency merge released to Claude, no source overwrite. Prior29+16 runtime UNRUN; pre-S9/reopen/midnight/full acceptance OPEN. |'),
 ('| P6 native image derivative transport |', '| P6 native image derivative transport | Root01a187fc + final_train_prepare author + SAME s9_completion review / win-naji; PR178 | Current sourceea422/tree8b8d/frozenf858/proof7c0573 repaired OPEN1 terminal timer ordering, added15 actual-output/cleanup controls; total54UNRUN. Original RouteB/_retire/gate exact. SAME residual review and current defaultPG running. Old60e PG0/67/2515held historical-only. Builder ea89/native66 retained. Actual image/full affected qualification/kit/import/role and phase acceptance OPEN. |'),
]:
    found = [line for line in s.splitlines() if line.startswith(prefix)]
    assert len(found) == 1
    s = s.replace(found[0], replacement, 1)
summary = '- أداة تجهيز صورة الخزنة اجتازت٦٦ اختبارًا على الراوتر ARM64، مع تطابق المصدر وتنظيف الفحص. مراجعة المصدر والفحص الساكن ناجحان. طلب Windows وUAC ملغي ومسجّل؛ ربط التجهيز الفعلي على الراوتر قيد التنفيذ، ولم تُولَّد الصورة الجديدة أو تبدأ أدوار الخزنة بعد. المرحلتان٥و٦ ما زالتا مفتوحتين.'
assert s.count(summary) == 1
s = s.replace(summary, '- أداة تجهيز صورة الخزنة اجتازت٦٦ اختبارًا على الراوتر ARM64. ربط تشغيلها الفعلي يحتاج تصحيحًا في انتهاء المهلة والتنظيف؛ التصحيح جاهز ومراجعته وفحص مصدره جاريان، وضوابطه الجديدة لم تعمل بعد. أجاب Root أسئلة كلاودي الأربعة عن استعادة الأوامر والحماية وحدود الدمج، وتوزيع الملفات محدد. لا اختبارات على Windows ولا UAC؛ الصورة الجديدة وأدوار الخزنة والقبول الكامل ل٥و٦ ما زالت باقية.', 1)
assert p.read_bytes() == before
p.write_text(s, encoding='utf-8', newline='\n')
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=R, env=env, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-m', 'Answer four concrete PAPER stage integration blockers and record native transport repair'], cwd=R, env=env, check=True)
subprocess.run(['git', 'push', 'origin', 'main'], cwd=R, env=env, check=True)
head = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/main').split()[0] == head
print('VERIFIED_MAIN', head, 'DECISION_SHA', digest)
