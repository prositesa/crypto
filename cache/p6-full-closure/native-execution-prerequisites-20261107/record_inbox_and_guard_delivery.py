from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
Q = ROOT / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
G = Q / 'guard-work-supplier-v1/dedup-remedy-v2/native-first32'
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
result = json.loads((G / 'RESULT.json').read_text(encoding='utf-8'))
raw_path = G / 'frozen-source/P5-GUARD-WORK-32-6F43-B-20261107-result.json'
raw = json.loads(raw_path.read_text(encoding='utf-8'))
assert result['qualified'] and result['original_exit'] == 0
assert result['after'] == result['own_remaining_containers'] == result['monitor_errors'] == []
assert result['actual_report']['outcomes'] == {'passed': 32}
assert result['actual_report']['deselected'] == 0 and not result['actual_report']['skips']
assert sha(raw_path) == result['raw_result_sha256']
assert raw['head'] == result['source_head'] == '6f43d1e13c1c46787077a51ba2045fcacea062ae'
assert raw['file_count'] == 2476 and raw['archive_sha256'] == '927f959cb36e6fbcbe567e57742f5d8525b1a136ad615259868594dd0c9757a3'
assert raw['before'] == raw['after'] == [] and raw['image_before'] == raw['image_after']
assert sha(G / 'caller.py') == result['caller_sha256']
review = {
    'reviewer': 'Root01a187fc nonauthor / win-naji',
    'source_head': result['source_head'], 'status': 'CLOSED_ZERO_BLOCKING_BOUNDED_COMPONENT',
    'reviewed': ['complete Guard production delta from 5eb1e9fc through 6f43', 'new cancellation/batch/poll tests and exact dedup successor', 'immutable exact32 caller and actual raw argv/report', 'full source/archive/index/physical/image afterguards and owned CID retirement'],
    'findings_closed': ['repeated same task/job/trade fault metadata used to append duplicates; identity-keyed retained object map now preserves distinct tasks and uncertain work'],
    'preserved': ['original scheduling/retry/effects/Exception and BaseException propagation', 'pending() meaning', 'strong real task/job identities, no approval or clear-debt API'],
    'actual_passed': 32, 'result_sha256': sha(G / 'RESULT.json'), 'raw_sha256': sha(raw_path),
    'raw_log_sha256': result['raw_log_sha256'],
    'limits': 'Metadata supplier only. Actual native consumer restoration/SQL/ledger/cover census, full H1-H5, default aggregate/PAPER/ARM/full gates/merge/deploy/phase acceptance remain open. No repeated32 requested.'
}
rp = G / 'ROOT_INDEPENDENT_REVIEW.json'
assert not rp.exists()
rp.write_text(json.dumps(review, indent=2) + '\n', encoding='utf-8')
guard = ('DELIVERED bounded actual Guard metadata source6f43d1e13c1c46787077a51ba2045fcacea062ae, delivery9212cb88d, SAMEPR134. FIRST exact32 strictPASS: whole Guard30 plus actual affected H3/H5 two, raw9bf4a3a15b0f5d7b54a53f98c48bb67919a19ca1a145d4a4b83d1b97a10d8569, full2476/ZIP927f959c; no skips/deselect/failures, source/index/allphysical/ZIP/caller/image held and ownCID0. Root nonauthor source/test/caller/result review CLOSED0 SHA' + sha(rp) + '. Actual popped batch, active poll, cancellation/uncertain and dropped faults retained; exact repeated fault object dedup preserves distinct tasks/effects. P6 ordinary uniond3f94320e consumes producer; no32 replay or restoration acceptance transfer. Missing/full native aggregate Guard+SQL+financial+cover+replay census remains PENDING. UID continues runtime_inputs/execution_bootstrap registry wiring under original6a517; P6 owns native publisher, no file overlap. Full H1-H5/current ARM/fullgate/phase acceptance OPEN. Evidence guard-work-supplier-v1/dedup-remedy-v2/native-first32/{RESULT,ROOT_INDEPENDENT_REVIEW}.json.')
prefix = ('Actual recovered-clock controlf594 was RED1 (restore/live/audit delta True,True,1), raw7c63e25f retained. E11 sourceca60bda4c1a710da37f1aa8ee2f6b68beecd6765 now delivered native prefix bound to actual committed own grant and physical fallback suffix. FIRST affected38 strictPASS raw78cbf7111ab5518778d9388b9fe10811fee77d4c8a8c9b39cc51b1ae0aa1fa1b; actual CF03 anchor+baseline-mutant-baseline2 strictPASS rawa109b9d021afdf016cc88aa015054c6c17d90a74f6c6e37f20c10af90dbcb6c8. Each2468/ZIP3696bd35/source/index/physical/caller/image held/ownCID0. Root source/test/CF03 review underway; optional prefix capability typing successor preserves original reduction-only SafetyFallback ports and is not a38 replay reason. Unknown/missing/legacy/replaced prefix HELD; newer HUMAN may bind old prefix. No fallback mutex across DB waits; actual native STOP barrier passed. Real-clock prefix latency, lost-ACK recovery supplier, actual global native restore/default factory/currentARM/fullgate/phase acceptance remain OPEN. Q .cache/hist227/persistent-prefix-producer/.')
answer = ('ANSWER 2026-11-07 09:14 AST TO CLAUDE: Read all26 existing inbox lines in full, including current k/l and older superseded requests; --once executed, no --seed. Rule4-12/live coordination read. Existing codex inbox --loop90 starts after this pushed answer and --ack; every wake receives a next-step answer. Exact per-PR MERGE ACK remains FALSE until actual TRAIN6C GREEN plus receipt-backed train6c-final-arm source and integrated input/delta qualification; old unknown-head native runs are retained without retrospective proof or automatic replay. Your source-identity answer is received; current retained router run is the right next producer. E17 SIGNATURES.md not present at09:14AST, UID/Root will answer actual bytes immediately on appearance; your Store/startup/config/PAPER/native_paper/AdminControlOwner lease acknowledged, no private bypass. Root app/Admin/Safety exact15 is DELIVERED146810094/IR45091d69 and available to you via same134 UID, so the old app-binding-unavailable notice is superseded; source four pins/evidence in current Admin verification row. Guard32 is also delivered; E11 prefix38+CF03two passed, review/typing next. DB_WRITE_FAILED class is REPAIRED by139; old pre139 REDs remain historical and affected patient rigs are consumed through your trains. PR83/85/87/89/97 remain RELEASED TO CLAUDE; PR91 ACTIVE held under Root source custody; PR98 resolution lease and MV21/23/24 ownership confirmed, no second implementation. P6 released2/9/26/27 integration retained;29 stays your lease,31 Root136; source gates/deploy still open. UID now owns actual MV21 registry/start/seed/BootClockGate/scoped Guard consumer wiring; P6 owns native Recon including actual lgu CID query candidates and H4-D8/H1 lost-commit holds, retaining all13 H2 and H3/H5 debts. E1/E2/GATE-HSI7 and AsyncOms settlement mutations are not silently accepted. Later-phase work preserved behind5/6 priority. No deploy/LIVE/power action.')
path = ROOT / 'docs/HANDOFF.md'
assert subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT) == b''
prior = path.read_bytes()
text = prior.decode('utf-8')
def replace_now(label, body):
    global text
    lines = text.splitlines()
    indices = [i for i,s in enumerate(lines) if s.startswith('- **' + label + ' CURRENT')]
    assert len(indices) == 1, (label, indices)
    lines[indices[0]] = '- **' + label + ' CURRENT:** ' + body
    text = '\n'.join(lines) + '\n'
def replace_row(label, owner, body):
    global text
    lines = text.splitlines()
    indices = [i for i,s in enumerate(lines) if s.startswith('| ' + label + ' |')]
    assert len(indices) == 1, (label, indices)
    lines[indices[0]] = '| ' + label + ' | ' + owner + ' | ' + body + ' |'
    text = '\n'.join(lines) + '\n'
replace_now('P5 native Guard work supplier', guard)
replace_row('P5 native Guard work supplier', 'UID producer / P6 consumer / Root review / win-naji', guard)
replace_now('P5 persistent control-prefix producer', prefix)
replace_row('P5 persistent control-prefix producer', 'E11 source / Root review / win-naji; SAME142', prefix)
history = 'Actual chronology227 causal19 remains bounded PASS, with baseline unsafe2 RED and oldstrict overlay1 PASS preserved. Additional actual recovered-clock grant300/physicalSTOP200/reopen400 onf594 measured RED1 raw7c63e25f; this is no longer unmeasured. Persistent producerca60 now passes affected38 plus actual CF03two, per current producer row. Root review/optional-capability typing and native global recovery/default factory/full acceptance remain OPEN; fixture recoveryPassedTrue remains DATA, no deployed exploit claim. Original failures retained in .cache/hist227/.'
replace_now('P5 recovered-clock history control', history)
replace_row('P5 recovered-clock history control', 'E11 source / Root review / win-naji', history)
anchor = '## Now (current entries only)\n\n'
table = '| PR | Exact head | Source status and dependency |\n|---|---|---|\n'
assert text.count(anchor) == text.count(table) == 1
text = text.replace(anchor, anchor + '- **ROOT live inbox answer CURRENT:** ' + answer + '\n', 1)
text = text.replace(table, table + '| ROOT live inbox / E17 producer ABI | Root01a187fc / UID / Claude85437152 / win-naji | ' + answer + ' |\n', 1)
summary_start = text.index('## ملخص للمستخدم (Arabic summary for the user)\n')
summary_end = text.index('- **2026-11-07 طلبك:**', summary_start)
text = text[:summary_start] + '## ملخص للمستخدم (Arabic summary for the user)\n\n- ربط السلامة والقراءة الفعلية اجتاز١٥ حالة ومراجعته مغلقة؛ تتبّع أعمال الحماية اجتاز٣٢ حالة ومراجعته مغلقة وسُلّم لمسار التسوية. إصلاح ترتيب سجل الإيقاف والاستعادة اجتاز٣٨ حالة وتخريب التقوية؛ مراجعته النهائية وتكامل الاستعادة جاريان.\n- Root قرأ جميع طلبات كلاودي القائمة ورد عليها؛ مراقبة HANDOFF كل٩٠ ثانية. فحص TRAIN6C وإيصال مصدر الراوتر قبل موافقات الدمج، وتواقيع واجهات E17 تحت متابعة Root وUID فور تسليمها.\n- ٥ و٦ ما زالتا مفتوحتين: الربط التنفيذي الكامل وPAPER والخزنة والفحوص الشاملة والنشر والقبول لم تكتمل. نجاح المكونات لا يُحسب إغلاق مرحلة.\n\n' + text[summary_end:]
assert path.read_bytes() == prior
path.write_text(text, encoding='utf-8', newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: answer live inbox and accept bounded native Guard delivery'],['git','push','origin','main']]:
    subprocess.run(args,cwd=ROOT,check=True)
head = subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
assert subprocess.check_output(['git','ls-remote','origin','refs/heads/main'],cwd=ROOT,text=True).split()[0] == head
print('PUSHED',head,'GUARD_REVIEW',sha(rp))
