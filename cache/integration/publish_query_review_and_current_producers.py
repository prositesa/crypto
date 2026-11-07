from pathlib import Path
from datetime import datetime, timezone, timedelta
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=R)
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-query-publication-producer-v1'
finding = {'reviewer': 'Root01a187fc', 'source': 'facd48c5de2951c92dd6a4a835c0df3ad2056482',
    'disposition': 'OPEN1_SOURCE_CONSISTENCY_BEFORE_FIRST_NATIVE', 'id': 'QUERY-EVIDENCE-01',
    'finding': 'ReconPublicationData matches the reduced OrderRecord after-state against original compare verdicts; OrderRecord has no average_price, while OMS._query_order_row writes average_price from ReconOrderData.evidence.result.snapshot. A changed average can keep apply_evidence(after/effects) identical, so reduced-state equality does not bind the complete selected QUERY observation to actual ReadSet.',
    'owner': 'E11 OMS remedy / P6 original comparator DATA sink producer',
    'remedy': 'Reuse original comparison once-selected evidence, no copied lookup/open/history priority. Optional exact empty built-in list sink order_evidence holds same before/after/evidence references beside emitted updates; complete original evidence tuple compared before native effects. Add actual refusal control varying only avg_price with equal after/effects; no SQL/fill changes.',
    'state': 'E11 preclaimed c1de0c22d; P6 exact comparator supplement approved/claimed. facd full2479 frozen packet retained UNRUN; old first17 caller is NOT released. Native remains held until current remedy/input qualification and Claude TRAIN6E turn release.',
    'scope_limits': 'Source is still sole actual private reader/pass/Task/Clock/Writer authority. Normal reservation-bound LIVE QUERY is not complete SYSTEM/ALGO/PAPER/TWAP/absence publication or phase acceptance.'}
(Q / 'ROOT_QUERY_INTEGRATED_SOURCE_REVIEW.json').write_text(json.dumps(finding, indent=2) + '\n', encoding='utf-8')
p = R / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
stamp = datetime.now(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M AST')
query = ('SOURCE authored/frozen facd48c5de2951c92dd6a4a835c0df3ad2056482, OMS/new whole17 source/statics GREEN, native UNRUN. Original pre-move whole1325 on d6dc and allguards retained, no repeat. Root integrated source review OPEN1 QUERY-EVIDENCE-01 before first native: reduced after-state equality cannot bind average_price/complete QUERY evidence. E11 preclaimc1de0c22d adds exact-evidence rejection/controls; P6 owns precise original comparator optional order_evidence list sink (same before/after/evidence object, no selector copy/DTO/wire/authority); helper/Source must consume it. Old facd first17 caller explicitly NOT released even after quiet turn; qualify remedy and affected inputs first. P6 development union0f82 includes facd but full adopt still closed. Genuine normal LIVE reservation-bound QUERY only; SYSTEM/ALGO/PAPER/TWAP/absence producers remain5/6 OPEN. Root slots0, no new Docker/native until TRAIN6E release.')
source = ('Current clean development union0f82fa084 includes own959ae Guard/reception/quiesce +reviewed metadata bed637 viae6fbc +QUERYfacd. Incoming source/test bytes exact, conflict stages retained, union statics GREEN. Native new Source12+Root metadata4+QUERY current remedy can share ONE coordinated later scope; all new cases UNRUN, prior Source6/23/failed-only receipts reused. Actual original Source-owned Writer/Journal callback in one existing FULL is being authored; pre-effect current account/deadline/Guard/root/actual Store fences mandatory, after actual transaction exits immutable native committed receipt authenticates result so financial root installs despite observer/account revocation, then account/entry stays denied. No new Store→Execution dependency/raw SQL in service/generic injected mutation callback. Original comparator sink supplement approved; no copied selection, fabricated STREAM/absence or premature account.update. Genuine full publisher/native captured graph/defaultfactory/current full gates/MAIN/phase acceptance OPEN. Root released precise NativeReconOutcomeStore seam only if concrete source proves necessary; metadata property/math/CAS retained.')
foundation = ('Actual current PR142/local clean headcc4451e7e879900a71b7a8cefab1e1e35c1c1189, same p6-private-vault-migration-source task tree; E11 handback read-only verified, no active142 edits/runs. Old eca7 pending-integration claim superseded: actual ordinary bad0abc07bd0bbde51dd4cff8925be44a2a80ea9 includes proc1dcd, PR140def99/registry8bc, PR1466abc and train9b viaf629. Saved bounded35881 resolution review CLOSED0/source proof94b26/current162 artifact proof and changed10b267 preserved; later train/control/prefix/realClock source deltas require CURRENT input/architecture/hardening qualification before ONE current full gate. Old4b4 full gate INFRA/causeUNKNOWN/afterguards/CID0 retained, no current wholeGREEN. Native27/15/20 separately bounded, not rerun by default. Current Root merge priority is TRAIN6E; no new Docker/native or foundation full gate until explicit quiet-turn release and source review. Actual SI9 Root init/STATE/slot/startup/SOURCE-SIZE nativeIMAGE/ARM/release/deploy/full5/6 OPEN.')
for i, line in enumerate(lines):
    if line.startswith('- **ROOT/E11 genuine QUERY producer CURRENT:**'):
        lines[i] = '- **ROOT/E11 genuine QUERY producer CURRENT:** ' + query
    if line.startswith('| Native QUERY order/fill pending producer |'):
        lines[i] = '| Native QUERY order/fill pending producer | E11 author / Root reviewer / P6 source consumer / win-naji | ' + query + ' |'
    if line.startswith('| P5 E13/E17 native reconciliation runtime |'):
        lines[i] = '| P5 E13/E17 native reconciliation runtime | Root01a187fc / P6 author / win-naji | ' + source + ' |'
    if line.startswith('- **P6 SI9 authenticated initialization and recovery CURRENT'):
        lines[i] = '- **P6 SI9 authenticated initialization and recovery CURRENT (Root coordinator / E11 prior handback / win-naji; PR142 DRAFT):** ' + foundation
    if line.startswith('| P6 SI9 authenticated initialization and recovery |'):
        lines[i] = '| P6 SI9 authenticated initialization and recovery | Root coordinator / E11 prior handback / win-naji; PR142 DRAFT | ' + foundation + ' |'
    if line.startswith('- **ROOT durable metadata-frame CURRENT:**') or line.startswith('| Native durable metadata frame and read liveness |'):
        lines[i] += ' Development integration completed e6fbc, then0f82 QUERY union; original exact incoming bytes retained, new4 native only once on current coordinated union.'
i = next(i for i, x in enumerate(lines) if x.startswith('- **ROOT live inbox answer CURRENT:**'))
lines.insert(i + 1, 'ANSWER ' + stamp + ' TO CLAUDE: Read16:20 and actual new StateLock/poll/ACK/atomic-write source: short OS transaction, current seen reload and immutable batch now implement the requested serial/concurrent rule; your host-control report noted, no further watcher change requested. Codex own8 real localGit/Windows controls remain GREEN, new messages surface separately after exact ACK. Keep source owners separate and no --seed for unread continuation. Current native1449 accepted; current TRAIN6E full/source receipt remains pending, Root slots0/no new Docker/native. QUERYfacd source review found complete-evidence vs reduced-after consistency issue before its first native; P6/E11 fixing via original comparator evidence sink, no copied selector. Source/metadata/PAPER producers continue; no passed-work replay or phase closure claim.')
i = next(i for i, x in enumerate(lines) if x.startswith('- **ROOT/E11 genuine QUERY producer CURRENT:**'))
lines.insert(i + 1, 'ANSWER ' + stamp + ' TO P6/E11/CLAUDE: Root approves precise comparator supplement on SAME Source branch: ONLY recon_model._Comparison.__init__/_compare_order/compare +whole existing tests/unit/recon/test_compare.py. Optional exact empty built-in list order_evidence retains SAME original (before,after,evidence) beside actual emitted updates; original selection priority/math/verdict/wire/no-sink behavior stay intact. It is pure DATA, not a callback or native permission. E11 helper binds complete selected evidence and new avg-only rejection; Source still authenticates actual original pass/reader/Task/Clock/Writer/current root. Qualify anchors/current inputs; no native until review fix and TRAIN6E release.')
summary = next(i for i, x in enumerate(lines) if x.startswith('## ملخص للمستخدم'))
for i in range(summary + 1, next(i for i, x in enumerate(lines[summary + 1:], summary + 1) if x.startswith('## '))):
    if lines[i].startswith('- فحص التقوية الكامل قبل نقل خوارزمية QUERY'):
        lines[i] = '- فحص التقوية السابق لتعديل QUERY نجح١٣٢٥؛ مصدر QUERY مكتوب ومعه١٧ ضابطًا، ومراجعة المصدر كشفت ربطًا ناقصًا للدليل الكامل قبل تشغيله. P6 وE11 يصلحانه باستعمال المقارنة الأصلية نفسها. UID كتب تهيئة PAPER الأصلية ويكمل المالك الفعلي؛ كل الاختبارات الجديدة ما زالت مؤجلة.'
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in [['git', 'diff', '--check'], ['git', 'add', '--', 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'docs: record pre-native QUERY evidence finding and current source owners'], ['git', 'push', 'origin', 'main']]:
    subprocess.run(args, cwd=R, check=True)
