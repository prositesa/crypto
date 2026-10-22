"""Preserve the audited RED source and publish the exact five-literal repair claim."""
import ast
import collections
import copy
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

root=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
packetpath=root/sys.argv[1]; packet=load(packetpath)
selectors=packet['exact_seven_selectors']
assert sha(packetpath)=='04bb48779373a26422bb1b06c0a413460bb0ed86c2ca4758445dd5bad5479159'
assert all(sha(packetpath.parent/n)==d for n,d in packet['evidence_pins'].items())
assert all(sha(root/n)==d for n,d in packet['source14_unchanged_selective_pins_now'].items())
assert all(exit==0 for exit in packet['tool_exits'].values())
assert sha(packetpath.parent/'statics-receipt.json')==packet['statics_receipt_sha256']
candidate=root/packet['candidate']; target=root/packet['target']
freeze=load(here/'actual15-adoption-and-freeze.json')
assert sha(here/'joint-focused-completed-root-audit.json')=='86eaa13dfb45c870d39e60e60bc5a8efbb8c5a2e6044c337532f10b1abc3456c'
assert sha(here/'native172-independent-completed-peer-r11-v1.json')=='950461cdcdc0868df41ff9a1e4e2179e7fc760fafe15e186687ed931c2fb7bfd'
assert sha(here/'funding-focused-independent-completed-audit-linux-01a16039-v1.json')=='9bfe670161b73992e601d5bf2490d9d0faea59403170cf0a562f921fa42039b5'
assert all(sha(root/n)==d for n,d in freeze['actual_expected980_pins'].items())
assert all(sha(Path(n))==d for n,d in freeze['shared_memory_pins'].items())
assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==freeze['published_claim_head']
assert git('status','--porcelain')==freeze['status_porcelain']
assert sha(target)==packet['preimage_sha256']=='7109a7b4952a83848cc111fe9493efe2ecb1622de17692b8955cb1931e4693eb'
assert sha(candidate)==packet['candidate_sha256']
original=ast.parse(target.read_bytes()); repaired=ast.parse(candidate.read_bytes())
inverse={r'^funding_history:response\?exceeds\?requested\?limit$':'exceeds requested limit',r'^funding_history\.row:expected\?native\?text\?keys$':'native text keys',r'^funding_history:rows\?differ\?from\?request$':'differ from request'}
seen=collections.Counter()
restored=copy.deepcopy(repaired)
for node in ast.walk(restored):
    if isinstance(node,ast.keyword) and node.arg=='match' and isinstance(node.value,ast.Constant) and node.value.value in inverse:
        value=node.value.value; seen[value]+=1; node.value.value=inverse[value]
assert dict(seen)=={n:2 if old!='differ from request' else 1 for n,old in inverse.items()}
assert ast.dump(restored,include_attributes=False)==ast.dump(original,include_attributes=False)
assert len([n for n in ast.walk(original) if isinstance(n,ast.Assert)])==76
assert len(selectors)==7
stamp=datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M')
review={'status':'ROOT_REVIEW_EXACT_FIVE_NEW_MATCH_LITERALS_PLUS_FORMATTING','packet':str(packetpath.relative_to(root)),'packet_sha256':sha(packetpath),'candidate_sha256':sha(candidate),'original_sha256':sha(target),'five_match_only_inverse_whole_AST_exact':True,'all76_assertions_and_all_decorators_parameters_exact':True,'production_unchanged':True,'original_RED_retained':True,'runtime_required_exact7':selectors}
out=here/'oracle-repair-source-root-review.json'; assert not out.exists(); out.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
hf=root/'docs/HANDOFF.md'; before_hf=hf.read_bytes()
assert sha(hf)==freeze['actual_expected980_pins']['docs/HANDOFF.md']
newline=b'\r\n' if b'\r\n' in before_hf else b'\n'
block=f'''- {stamp} Riyadh SAME win-naji/Codex01a16039 ACTIVE. Published joint15
  d45870d9 adopted exact; both normal actual LinuxB suites TERMINAL on one
  source980/SAME2/981 freeze. NATIVE172 GREEN:69 producer+7 inputs+16 binding+
  77 rules+1 real importcontracts+2 HYG/scope. Original four whole failure
  controls now PASS in focused epoch; original wholeRED immutable.
  FUNDING449 RED:442PASS/7FAIL, all seven NEW test regex diagnostics. Original
  ParseFailure sanitizes spaces to literal '?'; source guards unchanged. No
  credit for post-match assertions in failed cases. Root86eaa13d and independent
  native950461cd/funding9bfe6701 CLOSED, all980/SAME2/981/hashonly/head/status
  exact. Freeze closed for this honest checkpoint, no component/whole acceptance.
  NEXT exact SINGLE test path tests/unit/binance_market/test_coin_m_funding_history.py
  preimage7109a7b4 -> candidate{sha(candidate)}.
  Only five NEW pytest.raises match literals become exact anchored escaped
  original sanitized messages; formatting only otherwise, inverse wholeAST exact,
  all76 assertions/decorators/parameter cases retained. Packet{sha(packetpath)[:8]},
  root source review{sha(out)[:8]}. Commit+sync this RED checkpoint and exact claim
  BEFORE applying candidate. Run only actual seven failed IDs with -vv; reuse
  disjoint442 only with unchanged source and inverse proof, never relabel rawRED.
  Both root+peer seven-case audits before edits. Then commit/sync fixed test and
  ONE fresh authoritative combined whole gate on published980/SAME2/981;
  originalledger0e2b8548/baseline41f3dfa9/imageb04f unchanged, actual counts
  observed rather than invented from additive forecasts. Canonical139 focused
  GREEN retained; native/funding/canonical component acceptance waits whole.
  Parallel SI3 CACHE2 private atomic mechanics grant1339eeef under SAME owner,
  AW-C01 orphanownership/C02 retainedcommitfacts/C03 borrowedFD/threat premises;
  linux owns cache2+statics only, no functional grant yet. Full internal writer
  owner and clock duration composition remain design work. UTC event enclosure
  unproven, honest refusal retained. FullR11/69/18P/ENTRY/economics INCOMPLETE.
  No router/deploy/account/model/mail/paid/reset/new user decision.

'''
marker=b'## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'+newline+newline
assert before_hf.count(marker)==1
after_hf=before_hf.replace(marker,marker+block.replace('\n',newline.decode()).encode(),1)
old=b'ACTIVE SAME R11 root01a16039/win-naji exact joint15 claim native6+funding9 source/static CLOSED root+peer. Commit/sync claim then exact15adoption/frozen980-SAME2-981/TWO actualfocused parallel; combinedwhole follows. QualityoldwholeRED kept; canonical139 focusedGREEN. FullR11/69/18P/ENTRY/economics INCOMPLETE.'
new=b'ACTIVE SAME R11 root01a16039/win-naji joint15 adopted; native172GREEN and funding442PASS/7regexFAIL independently audited. Exact single NEWtest five-literal repair claimed; checkpoint/sync then only7rerun, dualaudit, ONEcombinedwhole. OriginalRED/canonical139 retained. FullR11/69/18P/ENTRY/economics INCOMPLETE.'
assert after_hf.count(old)==1; after_hf=after_hf.replace(old,new,1)
summary_marker='## ملخص للمستخدم (Arabic summary for the user)'.encode()+newline+newline
summary='- 2026-10-22: مسار الجودة اجتاز172 حالة فعلية، ومنها فحوص الطبقات السابقة.\n  التمويل:442 نجاحًا و7 إخفاقات في توقع نص رسالة الخطأ؛ التصحيح محصور في\n  الاختبارات الجديدة ثم إعادة الحالات السبع والبوابة الشاملة. لم يعتمد R11 كاملًا.\n\n'
assert after_hf.count(summary_marker)==1
after_hf=after_hf.replace(summary_marker,summary_marker+summary.replace('\n',newline.decode()).encode(),1)
assert hf.read_bytes()==before_hf; hf.write_bytes(after_hf)
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
index=memory/'MEMORY.md'; topic=memory/'project_ai-trader-desktop.md'
index_before=index.read_bytes(); topic_before=topic.read_bytes()
assert hashlib.sha256(index_before).hexdigest()==freeze['shared_memory_pins'][str(index)]
assert hashlib.sha256(topic_before).hexdigest()==freeze['shared_memory_pins'][str(topic)]
first,sep,rest=index_before.partition(b'\n'); assert sep and first.startswith(b'- [AI trader desktop app]')
newfirst=b'- [AI trader desktop app](project_ai-trader-desktop.md) - SAME joint15 actual native172GREEN/funding442PASS-7regexFAIL audited; exact single-test fix claimed then7rerun/combinedwhole; canonical139GREEN; fullR11 incomplete (2026-10-22)'
index.write_bytes(newfirst+(b'\r' if first.endswith(b'\r') else b'')+sep+rest)
note=f'\r\nSAME {stamp} root01a16039 ACTIVE: joint15adopted exact/native172GREEN/funding442PASS7regexFAIL; root86eaa13d+peers950461cd/9bfe6701 CLOSED source980/SAME2/981. OriginalRED preserved and postmatchassertionsuncredited. Exact NEWtest7109->{sha(candidate)} five anchored escaped match literals+formatonly/all76asserts+wholeASTexact claimed BEFOREapply. NEXTcheckpointcommit+sync, only7actualrerun/dualaudit, commitfixed+sync, ONEcombinedwholeoriginalledger/image. Canonical139 retained; component/whole/fullR11/69/18P/ENTRY/economics INCOMPLETE. SI3cache2privatekernelgrant1339eeef/statics only, ownerdurationcontractunresolved. No deploy/account/model/mail/paid/reset/newdecision.\r\n'
assert topic.read_bytes()==topic_before; topic.write_bytes(topic_before+note.encode())
claim={'status':'RED_CHECKPOINT_AND_EXACT_SINGLE_TEST_REPAIR_CLAIM_BEFORE_APPLY','preclaim_head':freeze['published_claim_head'],'actual15_pins':{n:r['candidate_sha256'] for n,r in freeze['paths15'].items()},'actual980_before_checkpoint':freeze['actual_expected980_pins'],'repair_review_sha256':sha(out),'repair_packet':str(packetpath.relative_to(root)),'repair_packet_sha256':sha(packetpath),'repair_path':packet['target'],'repair_preimage_sha256':sha(target),'repair_candidate':str(candidate.relative_to(root)),'repair_candidate_sha256':sha(candidate),'failed7':selectors,'postclaim_handoff_sha256':sha(hf),'shared_memory_pins':{str(p):sha(p) for p in [index,topic]},'next':'commit15+HF/sync before single-test apply; only7rerun then dualaudit; publishfixed and onecombinedwhole'}
claimout=here/'oracle-repair-published-claim.json'; assert not claimout.exists(); claimout.write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
paths=[*freeze['paths15'],'docs/HANDOFF.md']
subprocess.run(['git','add','--',*paths],cwd=root,check=True)
subprocess.run(['git','commit','-m','Preserve native quality repair and funding focused verification'],cwd=root,check=True)
print(json.dumps({'claim_sha256':sha(claimout),'head':git('rev-parse','HEAD'),'candidate_sha256':sha(candidate),'root_source_review_sha256':sha(out)}),flush=True)
subprocess.run(['C:/Python314/python.exe','-I','scripts/sync_state.py','sync'],cwd=root,check=True)
