from pathlib import Path
import hashlib
import json
import runpy

R=Path('C:/Users/NSDAA/CRYPTO');P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
T=P/'current-architecture-repair-20261106'
claim=json.loads((T/'ROOT_REPAIR_CLAIM.json').read_text(encoding='utf-8'))
assignment={'owner':'Root01a187fc / UID cache author / win-naji','paths':claim['new_six_path_lease'],
 'parent_claim':'99d5670de49cbb69b5f529c3e4280d16d494845f5cfb20ef93b33aeacffa396f',
 'mode':'CACHE_ONLY_DISJOINT; Root sole actual integrator; UID old12metadata packetFROZEN no edits',
 'goal':'Actual Store-owned normalization of native SQLite lifecycle failures; no Core directSQLimport/rule exception/rawSQLitealias/broadcatch/timing or budgetrelaxation.',
 'Root_keeps':'ScopeBrain exact native imports-socket row and driver RUN-schema offline rejudge; no overlap',
 'native':'none author; original87P2F520952 retained, focusedmeaningful tests later','phase_closed':False}
p=T/'ROOT_SQL_BOUNDARY_AUTHOR_ASSIGNMENT.json';assert not p.exists();p.write_text(json.dumps(assignment,indent=2)+'\n',encoding='utf-8')
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
ls=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();replacements=[]
for prefix in ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |'):
 line=next(x for x in ls if x.startswith(prefix))
 line+=(' SQLboundary6 cacheauthor nowUID underRoot99d567claim, oldmetadata12packetd2ddFROZEN/stopped; RootkeepsserializednativepeerScopeBrain/driverrejudge, no overlap. '
  'PlanactualStore.startup_refusals normalizesONLYnativeSQLerrors beforeCoreboundary; preserveexistingrefusal/health/provision semantics/numbers/wholeasserts andglobalWriterThread/DbJournal behavior. No SQLruleexception/alias/broadcatch workaround.')
 replacements.append((prefix,line))
head=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: assign exact native SQL boundary repair after metadata freeze',replacements,
 '- ROOT حزمة UID للاسترجاع مجمّدة وفحصها الساكن ناجح؛ استلم صاحبها إصلاح حد قاعدة البيانات في ستة ملفات منفصلة. Root يتابع تصريح هوية الطرف واعتماد الإيصالات، مع إبقاء87 نجاحًا والإخفاقين الأصليين محفوظين.',cleanup_root_summaries=True)
proof={'main_claim_head':head,'assignment_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'cache_SQL_author':'UID authorized afterpush','phase_closed':False}
(T/'SQL_AUTHOR_CLAIM_PUSH_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof),flush=True)
