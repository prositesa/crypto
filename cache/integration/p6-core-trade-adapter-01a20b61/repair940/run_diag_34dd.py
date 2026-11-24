import importlib.util,json,pathlib,subprocess,sys
base=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/integration/p6-core-trade-adapter-01a20b61/repair940');canon=pathlib.Path(r'C:/Users/NSDAA/CRYPTO');source=canon/'.claude/worktrees/p6-core-portal-controls-01a20b61';label='DIAG-P6-CONTROLS-34DD-B';frozen=canon/'.cache/integration/frozen'/label;output=canon/'.cache/integration/diagnostics'/label
spec=importlib.util.spec_from_file_location('_p6_official_qualify',canon/'_wf/claude-85437152/qualify.py');q=importlib.util.module_from_spec(spec);spec.loader.exec_module(q)
assert not frozen.exists() and not output.exists()
before=q.receipt.ident(source);assert before['head']=='34dd2ac3c8c7d5c9099f7e8384a3e6c58808a78a' and not before['status_porcelain']
q.receipt.git(canon,'worktree','add','--detach',str(frozen),before['head']);frozen_before=q.receipt.ident(frozen);assert frozen_before['detached'] and not frozen_before['status_porcelain'];q.receipt.git(canon,'worktree','lock','--reason','owned Phase6 diagnostic '+label,str(frozen))
selectors=['tests/unit/service/test_trade_core_dispatch.py','tests/unit/service/test_brain_portal_view.py','tests/unit/marketdata/test_trade_display_owner.py::test_actual_hub_seeds_merged_tickers_borrows_prints_and_joins_owned_tasks','tests/unit/dash/test_server.py','tests/unit/dash/test_http_trade.py','tests/unit/dash/test_http_market_stream.py','tests/unit/service/test_server.py','tests/unit/brain/test_admin.py']
command=[sys.executable,'-I',str(canon/'_wf/claude-85437152/qualify.py'),str(frozen),label,'--leg','B','--target','x86','--diagnostic','--',*selectors]
record={'label':label,'head':before['head'],'mode':'DIAGNOSTIC_NOT_QUALIFYING','selectors':selectors,'source_before':before,'frozen_before':frozen_before,'source':str(source),'frozen':str(frozen),'command':command,'state':'RUNNING','docker_jobs_owned':1,'native_jobs_owned':0}
receipt=base/(label+'-receipt.json');receipt.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print('RUNNING '+label,flush=True)
result=subprocess.run(command,cwd=canon,check=False);record['exit']=result.returncode;record['state']='TERMINAL';record['source_after']=q.receipt.ident(source);record['frozen_after']=q.receipt.ident(frozen)
assert q.receipt.unchanged(before,record['source_after']) and q.receipt.unchanged(frozen_before,record['frozen_after'])
archive,pin=q.archive_logs(output,frozen,label);record['archive']=str(archive);record['archive_sha256']=pin
q.receipt.git(canon,'worktree','unlock',str(frozen));q.cleanup(frozen,frozen.parent,source,frozen_before);record['frozen_removed']=not frozen.exists();record['docker_jobs_owned']=0
receipt.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print(json.dumps({'label':label,'exit':result.returncode,'archive':str(archive),'archive_sha256':pin,'frozen_removed':record['frozen_removed'],'source_unchanged':True}),flush=True)
raise SystemExit(result.returncode)
