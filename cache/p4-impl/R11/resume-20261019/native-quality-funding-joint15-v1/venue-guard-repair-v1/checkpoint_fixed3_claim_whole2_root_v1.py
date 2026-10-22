"""Record dual-closed245 and a justified normal whole rerun, before publication."""
import hashlib
import json
from pathlib import Path
import subprocess
from datetime import datetime, timezone, timedelta

root=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
git=lambda *a:subprocess.check_output(['git','--no-optional-locks','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
freeze=load(here/'actual-focused-before.json')
assert all(sha(root/n)==d for n,d in freeze['expected980_pins'].items())
assert all(sha(Path(n))==d for n,d in freeze['same2_pins'].items())
assert git('status','--porcelain')==freeze['status']
audits={'actual245-completed-root-audit-v1.json':'80d8e3444e5d317f7e1fc45f66a74b1c4c40696c2732529a2c2519aeb120e8ef','actual-focused-independent-completed-peer-r11-v1.json':'29a3159bb3457b3520dc8906d40bff1fff4fe93e5bef1da60191d695e6d8809f'}
assert all(sha(here/n)==d for n,d in audits.items())
stamp=datetime.now(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M')
note=f'''\n\n- {stamp} Riyadh SAME win-naji/Codex01a16039 ACTIVE whole2 claim.
  Published exact3 guard repair claimd98efcac+normalSYNC0 preceded actual edits.
  Applied candidates domain0097d68c/venue53bbd3c6/test8dcdbec3 after source/
  static rootd762ce8f+peerb0c4135e CLOSED. Original guard call on same native
  venue before explicit COIN_M restriction; all financial/history limits exact.
  Original raw VEN scanner functions exact; inventory original14+new1=15.
  Sole old assertion constant14->15 explicitly reflects that inventory. Added
  two missing/wrong-operand guard negative snippets, one correct positive and
  Bybit/OKX refusal parameters; all other old assertions/wholeAST conserved.
  Normal actual Linux R11-FUNDING-VENUE-FOCUSED/run0001 GREEN245:86 domain+
  77 client+79 venue+1 real importcontracts+2 HYG/scope,245 unique vv PASS IDs,
  0fail/error/skip/deselect. Original real VEN-1 failed control now PASS, and
  both negative guard controls PASS. Hosta585e8f3/root80d8e344/peer29a3159b
  CLOSED frozen980/SAME2/snapshot981/hashonly/HEADorigin/status before release.
  Original combined whole run0001 RED retained unchanged. NEXT commit exact3+
  thisHF/update SAME2, normal sync, then ONE justified normal whole run0002:
  C:/Python314/python.exe -I scripts/linux_gate.py gate --label
  R11-QUALITY-FUNDING-CANONICAL. Fresh published980/SAME2/981 freeze; original
  imageb04f/ledger0e2b8548/baseline41f3dfa9/locks unchanged. Observe actual
  raw counts; no fabricated successful nodes from source forecasts. Do not edit
  actual/HF/SAME2 or run sync during whole; close root+independent raw audits
  before any acceptance/edits. Bounded canonical/native/funding acceptance still
  PENDING this whole; fullR11/69/18P/ENTRY/UTC consumers/learning/economics
  remain INCOMPLETE even after a later GREEN. No ledger or risk-limit waiver.
  CACHE causal evidence CLOSED: kernel10 packetbea15bec/rootf5750136/
  peer2f88e381;10 first-oracle controls/0baseline rerun/0infra,AW01 taxonomy
  only,unreached assertions uncredited. Frame7 packetae46e372/root09f1fca2/
  peere9f1ce80;6 first-oracle failures+1 retained-second-guard survivor0kill,
  7executions/6unique originaltargets/0baseline52rerun. All raw/source pins
  exact, no productionSI3/B8 owner/admission/readiness/economic acceptance.
  Duration prerequisite CACHE6 source/static draft authorized33c50d97;
  explicit narrow CLK-policy proposal only, no actual exception/manifest or
  reader/writer adoption. Original5s lock budget and RSK/AR-SB constraints stay.
  Selective new-cache publication audit underway read-only; older681 exact
  publication retained, no claim every skipped cache file is published. No
  accounts/models/mail/deploy/paid/reset/new human decision.
'''
hf=root/'docs/HANDOFF.md'; raw=hf.read_bytes(); text=raw.decode('utf-8')
anchor='## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'
assert text.count(anchor)==1; text=text.replace(anchor,anchor+note,1)
header='## ملخص للمستخدم (Arabic summary for the user)\n\n'
text=text.replace(header,header+'- 2026-10-22: أُصلح الحارس المعماري للتمويل، ونجحت245 حالة فعلية على Linux\n  مع مراجعتين مغلقتين. التالي إعادة الفحص الشامل؛ النتيجة الحمراء السابقة محفوظة\n  وR11 كاملًا غير مكتمل. تحويرات الرسائل:6 كشوف وحارس ثانٍ أبقى تحويرًا محميًا.\n\n',1)
lines=text.splitlines(keepends=True)
for i,line in enumerate(lines):
    if line.startswith('| P4 chunk B (R8-R14,'):
        fields=line.rstrip('\r\n').split('|'); fields[3]=' ACTIVE SAME root01a16039/win-naji actualVEN3 fixed/245LinuxPASS/root80d8e344+peer29a3159b CLOSED980/SAME2/981. Commit3+HF/sync then justified normal combinedwhole run0002 with fresh publishedfreeze. OriginalwholeRED immutable/componentacceptance pending/fullR11 incomplete. '; lines[i]='|'.join(fields)+'\n'
    elif line.startswith('| Linux SAFE BOX foundation '):
        fields=line.rstrip('\r\n').split('|'); fields[3]=' ACTIVE CACHE. Reader70x4/kernel53x4 closed. Finite10 first-oracle controls rootf5750136+peer2f88e381 CLOSED,0baseline rerun/0infra; reason taxonomy limited. DurationCACHE6 narrowpolicy proposal source/static only. Publicowner/5s/generation/nonce/SI3 incomplete. '; lines[i]='|'.join(fields)+'\n'
    elif line.startswith('| Decision-quality uplift '):
        fields=line.rstrip('\r\n').split('|'); fields[3]=' ACTIVE CACHE. Frame52x4 dualclosed; finite7causal root09f1fca2+peere9f1ce80 CLOSED6firstoracles+1survivor0kill/0baseline52rerun. ActualB8/CFE-S01 blocker retained; portfolio rolecard additive prose only, learning/economics unproved. '; lines[i]='|'.join(fields)+'\n'
assert hf.read_bytes()==raw; hf.write_bytes(''.join(lines).encode('utf-8'))
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
index=memory/'MEMORY.md'; iraw=index.read_bytes(); first,tail=iraw.split(b'\n',1); assert first.startswith(b'- [AI trader desktop app]')
index.write_bytes(b'- [AI trader desktop app](project_ai-trader-desktop.md) - SAME actualVEN3 fixed/245LinuxPASS dualclosed; commit/sync then normalcombinedwhole run0002 frozen980/SAME2/981. Cache causal10+7 closed; originalRED/fullR11 incomplete (2026-10-22)\r\n'+tail)
topic=memory/'project_ai-trader-desktop.md'; old=topic.read_bytes()
extra=f'\r\nSAME {stamp} root01a16039 ACTIVE: actualVEN3 applied onlyafterpublishedclaimd98efcac+SYNC0; candidate0097/53bb/8dcd sourcestaticrootd762+peerb0c4. Originalrequire_binance_segment samenativevalue thenCOIN_M, rawscannerunchanged/newsite1/inventory14to15explicit/newnegative2positive1foreign2. Normalactual245PASS hosta585/root80d8/peer29a3 CLOSED980/SAME2/981/head/status; realVEN1nowPASS andnegativecausalcontrolsPASS. NEXTcommit3+HF/SAME2/sync thennormalWHOLErun0002 sameR11-QUALITY-FUNDING-CANONICAL/freshpublished980/SAME2/981 originalimage/ledger/baseline/locks; noeditsuntildualcompletedrawaudits. OldwholeREDimmutable/componentspending/fullR11/69/18P/ENTRY/UTCconsumers/learning/economicsINCOMPLETE. Kernel10 rootf575+peer2f88 closedfirstoraclesonly/0baseline; frame7 root09f1+peere9f1 closed6firstoracles+1survivor0kill/7exec6IDs/0baseline52rerun. NoactualSI3/B8. DurationCACHE6 explicitnarrowpolicyproposal source/staticonly grant33c50d97; currentCLK/AR-SB/RSK/frozenconstraintsremain. Newselectivepublicationauditpending,older681closedretained. No deploy/account/model/mail/paid/reset/newhumandecision.\r\n'
assert topic.read_bytes()==old; topic.write_bytes(old+extra.encode('utf-8'))
out=here/'fixed3-checkpoint-and-whole2-claim-root-v1.json'; assert not out.exists()
out.write_text(json.dumps({'status':'ACTUAL3_FIXED245_DUALCLOSED_NEXT_WHOLE2_CLAIM','actual_pins':load(here/'packet.json')['candidate_pins'],'focused_audits':audits,'HF_sha256':sha(hf),'SAME2':{str(index):sha(index),str(topic):sha(topic)},'next':'Commit exact3+HF and normal sync, then separate verified clean-published whole2 freeze/start.'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'HF_sha256':sha(hf)}))
