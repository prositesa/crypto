"""Publish the dual-audited seven-case repair and start the one combined gate."""
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
freeze=load(here/'oracle7-before.json')
rootaudit=here/'oracle7-completed-root-audit.json'; peer=here/'oracle7-independent-completed-peer-r11-v1.json'
assert sha(rootaudit)=='51338a150a85e0033c50b43d76114142163ee86c6e5ec470378e5ccecb32e5dd'
assert sha(peer)=='dc0d76771c15029481edd9c07ccbf87f08f1f4a70c4b6df6257bd104693a355e'
assert load(peer)['fresh7_pass']
assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==freeze['head'] and git('status','--porcelain')==freeze['status_porcelain']
assert all(sha(root/n)==d for n,d in freeze['pins'].items())
assert all(sha(Path(n))==d for n,d in freeze['shared_memory_pins'].items())
stamp=datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M')
hf=root/'docs/HANDOFF.md'; before=hf.read_bytes(); newline=b'\r\n' if b'\r\n' in before else b'\n'
block=f'''- {stamp} Riyadh SAME win-naji/Codex01a16039 ACTIVE combined whole claim.
  Exact oracle repair04c8f6be applied after checkpoint0450c65d+normalSYNC0.
  ONLY five NEW match constants+Ruff formatting; all76 assertions/decorators/
  parameters/production unchanged under wholeAST inverse. Normal actualLinuxB
  R11-FUNDING-ORACLE7/run0001 GREEN7, observed unique IDs/0fail/error/skip/
  deselect. Root51338a15 + independent{sha(peer)[:8]} CLOSED on frozen980/SAME2/
  981/hashonly/HEAD/status. Old449RED retained, no credit invented from failed
  contexts. Unchanged442 disjoint IDs plus fresh7=449 passed union, explicitly
  NOT a single final449 run. Native172GREEN/canonical139GREEN focused retained.
  NEXT commit repaired test+thisHF/update SAME2/sync then ONE ordinary
  C:/Python314/python.exe -I scripts/linux_gate.py gate --label
  R11-QUALITY-FUNDING-CANONICAL. Freeze published source980/SAME2/snapshot981,
  originalimageb04f/ledger0e2b8548/baseline41f3dfa9/lockedpackages unchanged.
  Observe actual counts; endpoint can expand old parameterized cases. No new
  waiver/debt/threshold. Both root+independent completed raw audits BEFORE edits
  or component acceptance. Whole expected ~40min historically, not promised ETA.
  During whole only disjoint cache SI3 kernel/source/statics and owner/UTC design;
  root remains sole actual/docs/memory writer. No actual source/HF/SAME2 changes.
  Component acceptance pending whole; fullR11/69/18P/ENTRY/UTC-dependent-consumers/
  nonflat/durableorders/protection/real-provider-delivery/learning/economics still
  INCOMPLETE even if this combined gate later passes. OldwholeRED immutable.

'''
marker=b'## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'+newline+newline
assert before.count(marker)==1
after=before.replace(marker,marker+block.replace('\n',newline.decode()).encode(),1)
old=b'ACTIVE SAME R11 root01a16039/win-naji joint15 adopted; native172GREEN and funding442PASS/7regexFAIL independently audited. Exact single NEWtest five-literal repair claimed; checkpoint/sync then only7rerun, dualaudit, ONEcombinedwhole. OriginalRED/canonical139 retained. FullR11/69/18P/ENTRY/economics INCOMPLETE.'
new=b'ACTIVE SAME R11 root01a16039/win-naji native172GREEN/canonical139GREEN/fundingfresh7GREEN+unchanged442 disjoint449 audited. Fixedtest commit/sync then ONE normal combined whole R11-QUALITY-FUNDING-CANONICAL frozen980/SAME2/981; both completed audits before acceptance/edits. OriginalRED kept/fullR11 incomplete.'
assert after.count(old)==1; after=after.replace(old,new,1)
summary_marker='## ملخص للمستخدم (Arabic summary for the user)'.encode()+newline+newline
summary='- 2026-10-22: نجحت الحالات السبع بعد تصحيح توقعات رسائل الخطأ فقط؛\n  التمويل الآن449 نجاحًا باتحاد الحالات المنفصلة. التالي البوابة الشاملة للجودة\n  والتمويل وربط الأدلة معًا؛ اعتماد R11 كاملًا ما زال غير مكتمل.\n\n'
after=after.replace(summary_marker,summary_marker+summary.replace('\n',newline.decode()).encode(),1)
assert hf.read_bytes()==before; hf.write_bytes(after)
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
index=memory/'MEMORY.md'; topic=memory/'project_ai-trader-desktop.md'
ib=index.read_bytes(); tb=topic.read_bytes()
assert hashlib.sha256(ib).hexdigest()==freeze['shared_memory_pins'][str(index)] and hashlib.sha256(tb).hexdigest()==freeze['shared_memory_pins'][str(topic)]
first,sep,rest=ib.partition(b'\n'); assert first.startswith(b'- [AI trader desktop app]')
newfirst=b'- [AI trader desktop app](project_ai-trader-desktop.md) - SAME native172GREEN/canonical139GREEN/funding7fresh+442unchanged449union dualaudited; ONEcombinedwhole frozen980/SAME2/981 next; originalRED/fullR11 incomplete (2026-10-22)'
index.write_bytes(newfirst+(b'\r' if first.endswith(b'\r') else b'')+sep+rest)
note=f'\r\nSAME {stamp} root01a16039 ACTIVE: fixedNEWtest04c8 actual7GREEN host528b/root51338a15/peer{sha(peer)[:8]},980/SAME2/981freezeCLOSED. All5Constants-only wholeASTinverse/all76asserts unchanged; oldREDimmutable,442oldPASS+7freshPASS disjoint449, NOTsinglefinal449run. NEXTcommitfixedtest+HF/sync thenONEcombinedwhole R11-QUALITY-FUNDING-CANONICAL originalimage/ledger/baseline frozen980/SAME2/981; noactual/docs/memoryeditsuntildualcompletedwholeaudit. Native172/canonical139 focusedonly; fullR11/69/18P/ENTRY/economics remainINCOMPLETE. ParallelSI3CACHE2statics/ownerUTCdesign only.\r\n'
assert topic.read_bytes()==tb; topic.write_bytes(tb+note.encode())
out=here/'fixed7-checkpoint-and-combined-whole-claim.json'; assert not out.exists(); out.write_text(json.dumps({'status':'FIXED7_DUALAUDITED_PUBLISH_BEFORE_COMBINED_WHOLE','root_audit_sha256':sha(rootaudit),'peer_audit_sha256':sha(peer),'test_sha256':sha(root/'tests/unit/binance_market/test_coin_m_funding_history.py'),'postclaim_handoff_sha256':sha(hf),'shared_memory_pins':{str(p):sha(p) for p in [index,topic]},'next':'commit2/sync/onecombinedwhole noacceptancebeforedualaudit'},indent=2)+'\n',encoding='utf-8')
subprocess.run(['git','add','--','tests/unit/binance_market/test_coin_m_funding_history.py','docs/HANDOFF.md'],cwd=root,check=True)
subprocess.run(['git','commit','-m','Match funding history refusals to original safe diagnostics'],cwd=root,check=True)
print(json.dumps({'fixed_commit':git('rev-parse','HEAD'),'checkpoint_sha256':sha(out)}),flush=True)
subprocess.run(['C:/Python314/python.exe','-I','scripts/sync_state.py','sync'],cwd=root,check=True)
head=git('rev-parse','HEAD'); assert head==git('rev-parse','origin/main') and not git('status','--porcelain')
subprocess.run(['C:/Python314/python.exe','-I',str(here/'run_combined_whole_root.py'),head],cwd=root,check=True)
