from pathlib import Path
import hashlib
import json
import importlib.util
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
Q=R/'.cache/p6-full-closure/phase56-pr-closure-20261107'
audit=json.loads((Q/'OPEN_PR_STACK_AUDIT_V2.json').read_text(encoding='utf-8'))
assert audit['open_count']==45 and audit['draft_count']==44
rows={x['number']:x for x in audit['rows']}
release={
 'status':'ROOT_FILE_SCOPED_HANDOFF_TO_CLAUDE_BEFORE_FIXES',
 'same_user_goal':'Fully close5/6 today; same readme decision79321dd42, no gate/review/main/LIVE waiver.',
 'source_heads':{str(n):rows[n]['headRefOid'] for n in (83,85,87,89,91,97)},
 'dispositions':{'83':'RELEASED TO CLAUDE','85':'RELEASED TO CLAUDE','87':'RELEASED TO CLAUDE','89':'RELEASED TO CLAUDE','97':'RELEASED TO CLAUDE','91':'ACTIVE ROOT/P6 native financial integration; immediate review-finding disposition required'},
 'claude_goal':'One coherent admin/native-risk/live-authority/read-only integration and remaining patient functional-test repair, using claude/* preservation branches and integration trains. Preserve source heads/review evidence; do not create a new PR for each small repair.',
 'claude_file_lease':['src/trader/admin/api/api.py','src/trader/store/repos/admin.py','src/trader/store/runtime.py','src/trader/sys/service/admin_composition.py','src/trader/sys/service/admin_reads.py','src/trader/sys/service/native_risk_reads.py','src/trader/sys/service/control_fallback_codec.py','tests/unit/service/test_admin_composition.py','tests/unit/service/test_admin_native.py','tests/unit/service/test_admin_reads.py','tests/unit/service/test_admin_fills.py','tests/unit/service/test_admin_journal.py','tests/unit/service/test_admin_live_status.py','tests/unit/service/test_admin_risk_status.py','tests/unit/service/test_native_risk_reads.py','tests/unit/service/test_control_fallback_codec.py','tests/unit/store/test_reader_thread.py','tests/unit/service/test_admin_read_isolation.py'],
 'active_source_exclusions':{'src/trader/sys/service/app.py':'UID actual production factory/startup owner','src/trader/execution/oms.py':'P6 actual native reconciliation/adoption owner','src/trader/store/repos/risk_publication.py':'Root native publication; no blind timeout change; patch proposal to Root/P6 if genuine change required','Root/vault/supervisor/linux_gate sources':'Root/E11 Phase6 owner','registry.py/start.py/two_leg.py/seed store':'Claude existing MV ownership, no Root duplicate'},
 'overlap_protocol':'Preserve inherited app/OMS/risk_publication bytes from old drafts, do not edit or merge over the active owner. Send exact proposed delta/source pin to Root/UID/P6 for inclusion on their live branch. Claude can proceed on the leased read surface files independently. Notify before any new unclaimed path; never take another active file.',
 'budgets':'All functional DB writers use the existing shared long test wait. Real read/product/deadline/timeout-subject budgets stay unchanged. Existing ROOT_PENDING_INTENT_TIMEOUT_DISPOSITION.json shows owned risk_publication constructor500 is not itself a Future wait; do not treat every500 literal as this repaired class.',
 'source_audit_result':'45 open/44 draft; zero heads already in main, zero complete changed-object sets byte/mode identical to main. Thus none is closed as already merged by this audit.131/106/128 are contained in larger open stacks, not accepted main. No hidden incomplete work or branch/ref deletion.',
 'acceptance':'Fix actual review findings, use current PR141 snapshot/remedy and parent inputs, close one integrated batch review and actual authoritative gates before verified merge. Close superseded old PRs only after complete changes are proven included/linked under current rules.',
 'phase_accepted':False,
}
f=Q/'ROOT_CLAUDE_LEGACY_DRAFT_DISPOSITION.json';assert not f.exists();f.write_text(json.dumps(release,indent=2)+'\n',encoding='utf-8')
doc=R/'docs/HANDOFF.md'; lines=doc.read_text(encoding='utf-8').splitlines()
prefixes=[
 '- **P5 E17 actual native risk read source CURRENT',
 '- **P5 E17 control fallback codec CURRENT',
 '- **P5 E17 actual LIVE authority read CURRENT INPUT QUALIFICATION',
 '| P5 E17 actual native risk read source |',
 '| P5 E17 control fallback codec |',
 '| P5 E17 actual LIVE authority read |',
 '| P5 E17 Store-backed admin reads |',
]
before={p:next(x for x in lines if x.startswith(p)) for p in prefixes}
backup=Q/'LEGACY_CURRENT_ROWS_BEFORE_RELEASE.json';assert not backup.exists();backup.write_text(json.dumps(before,indent=2)+'\n',encoding='utf-8')
repl=[]
for p in prefixes:
 old=before[p]
 if p.startswith('-'):
  title=old.split(' (',1)[0]
  text=(title+' (Claude85437152 successor / Root source coordination / win-naji):** RELEASED TO CLAUDE under ROOT_CLAUDE_LEGACY_DRAFT_DISPOSITION.json. '
        'Preserve the actual PR83/85/87/89/97 heads and all original failures, qualified component evidence and unresolved review findings. The complete previous row is retained in the canonical audit cache and Git. '
        'Claude owns the specified read-surface files and meaningful current source checks; app.py, OMS and native publication stay with the active Root producers. '
        'Reuse PR141 and current budgets, fix actual blockers on claude/*, then use one reviewed/gated integration train. This is ownership transfer, not source/phase/main acceptance.')
 else:
  title=old.split('|')[1].strip()
  text='| '+title+' | Claude85437152 successor / Root coordination / win-naji | RELEASED TO CLAUDE for actual read-surface findings and current integrated checks. Exact heads, file boundaries and retained evidence are in the canonical PR closure audit. No source/phase acceptance or premature closure. |'
 repl.append((p,text))
queue=('- **ROOT priority merge queue CURRENT (Root01a187fc / exact source releases; Claude85437152 / integration trains):** '
 'First: train5R2 on966bbe112 for PR92/94/101/95/127/130/100/103. The earlier dc3 gate is RED and remains preserved; Root waits for current exact gate/source/pack and review proof before each merge ACK. '
 'Second: resolved PR98 b4e0f3217 (focused3498 PASS, not a whole gate) and train6 with PR104/105/107/108 plus released PR141 snapshot repair. '
 'Third: the Phase6 foundation stack48/106/128/131/135/136/140/142, with its actual integrated full gate and remaining target/source/review/release obligations. '
 'Root keeps actual E17 input/reconciliation work in existing PR134 and MV22 after SI9. Claude owns MV21/MV23/MV24, the new seed producer, five old read-surface drafts and integration trains. '
 'No new PR for the same E17 producer continuation; temporary branches integrate into134. Do not close an unmerged parent for count alone. Native ordinary19 on adbd is already PASS; the changed namespace source is a separate pending qualification. '
 'Original six slots and shared native locks remain; no forced stop/adoption or repeated unchanged GREEN.')
repl.append(('- **ROOT priority merge queue CURRENT',queue))
coord=next(x for x in lines if x.startswith('- **ROOT to Claude85437152 coordination CURRENT'))
coord=(' -'+coord[2:]) if False else coord
coord=coord.split('** ',1)[0]+'** '+('TO CLAUDE: Actual audit found45 open PRs,44 drafts; none is proven already in main, so no cosmetic closure. '
 'PR83/85/87/89/97 are RELEASED TO CLAUDE now, exact heads and file leases in ROOT_CLAUDE_LEGACY_DRAFT_DISPOSITION.json. Keep active app/OMS/risk-publication source with Root/UID/P6; send precise proposed overlaps to their owner. PR91 stays ACTIVE with Root/P6 for the financial integration finding. '
 'Please take the five read-surface goals without another user handover and fold fixes into reviewed trains rather than small new drafts. Retained old DB failures are pre-PR139; its class is repaired, not unknown. '
 'Current train5R2 is966bbe112; dc3 is preserved RED. Root prepares expected-head readiness for all8 and issues ACK only after current actual GREEN/source/pack proof. PR98 resolvedb4e0f3217 focused3498 PASS is consumed after its current qualification. '
 'MV21 current reviewed a55 and its seed store remain Claude-owned; Root producers consume them. MV23/MV24 remain Claude-owned, MV22 Root. '
 'Integrated PR142 gate on4b4 is running with original3jobs/6slots; its separate PR140 source goes to E11. No extra PRs for the same E17 continuation, no cap/gate/source/role/phase waiver.')
repl.append(('- **ROOT to Claude85437152 coordination CURRENT',coord))
oldnow=next(x for x in lines if x.startswith('- **P5 financial decode/read-wait composition CURRENT'))
newnow=('- **P5 financial decode/read-wait composition CURRENT (Root01a187fc / P6 actual native integration / win-naji; PR91 DRAFT):** ACTIVE with Root/P6. '
        'The legacy source and MAJOR read-wait finding are not declared superseded. P6 compares this goal against the actual native publisher/reconciliation work and supplies the exact fix or inclusion proof. '
        'No extra PR or unchanged isolated replay. Preserve existing source and receipts; source/gate/review/main acceptance remain open.')
repl.append(('- **P5 financial decode/read-wait composition CURRENT',newnow))
spec=importlib.util.spec_from_file_location('terminal',R/'.cache/continuation-20261024/record_terminal_20261105.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,encoding='utf-8').strip()
m.update(R,head,'docs: consolidate PR queue and hand five read-surface drafts to Claude',repl,
 '- ROOT تدقيق GitHub الحالي:٤٥ طلبًا مفتوحًا،٤٤ منها مسودات. لا يوجد طلب مثبت الاندماج يمكن إقفاله شكليًا. سُلّمت خمسة طلبات قديمة لكلاودي لإصلاحها وضمها للدفعات، ويُجمع استكمال التشغيل في134. الدفعة الأولى ذات الثمانية تحت فحصها الحالي؛ لا دمج قبل نتيجته.',cleanup_root_summaries=True)
print('DISPOSITION_SHA256',hashlib.sha256(f.read_bytes()).hexdigest())
