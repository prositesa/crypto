from __future__ import annotations
import ast,hashlib,json,subprocess
from pathlib import Path
Q=Path(__file__).parent
original=Q/'RECON_INTEGRATED_ENTRY_REVIEW_OPEN1.json'
p=json.loads(original.read_text(encoding='utf-8'))
assert hashlib.sha256(original.read_bytes()).hexdigest()=='7419b6ba00909edf65da09f1728581a586eae5eaf71075b92ad81f916b76a377'
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-plans')
path='src/trader/sys/service/paper_entry_publication.py'
source=subprocess.check_output(['git','show',p['target']+':'+path],cwd=W).decode('utf-8')
tree=ast.parse(source)
kind=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperEntryPublication')
method=next(n for n in kind.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='commit_async')
site=next(n for n in ast.walk(method) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name) and n.func.value.id=='prepared' and n.func.attr=='check_current')
p['grade']='ONE_INTEGRATED_ENTRY_SOURCE_REVIEW_OPEN2_FIXED_DELTA_PENDING'
p['prior_review_preserved']={'path':str(original),'sha256':hashlib.sha256(original.read_bytes()).hexdigest()}
p['findings'][0]['ordering_clarification']='Within the same six new internal holder types, defining fences must also precede weakmap/set membership/get (implicit hash/equality) and their original owned constructor calls. No legacy/pure calculation expansion.'
p['findings'].append({'id':'ENTRY-PREPARED-INPUT-ORDER-02','severity':'HIGH_SOURCE_BOUNDARY','grade':'SOURCE_ONLY_NO_NATIVE_OR_RUNTIME_EXPLOIT_CLAIM','path':path,'node':'NativePaperEntryPublication.commit_async','line':site.lineno,'summary':'An external prepared argument supplies a bound method/property before original completed-lease authentication.','causal_trace':['After authenticating an issued publication/runtime owner, the receiver invokes prepared.check_current() and then prepared.answer.approval through normal lookup. The parameter annotation does not check an exact NativePaperPreparedEntry instance.','Only later _claim_native_paper_entry authenticates via the defining _prepared_capture original. Thus an arbitrary wrong-type object can donate a check_current callback and answer getter that execute before the eventual refusal. No private registry/global mutation is needed.','The defining NativePaperPreparedEntry._capture already performs original class-surface check, id+weakref exact lease membership and capture.check. Using this original unbound function before any supplied method/property avoids a new authority mechanism.'],'remedy':'Authenticate via original defining _prepared_capture(prepared) FIRST, explicitly check current=True, then read capture.known.answer.approval from that genuine capture; preserve stage/loan/Root/Task/deadline joins and all old prepared methods/math. Zero-donor callback/getter control, no fake owner.','disposition':'Root explicitly released narrow UID receiver input correction in same integrated batch; fixed immutable delta/currentPG pending.'})
p['closure']='SAME integrated batch remains OPEN2 until the coherent corrected holder/receiver-input delta and currentPG are verified. All other source inverse/math/physical-custody qualification reused; no per-slice review/native or operational success inferred.'
(Q/'RECON_INTEGRATED_ENTRY_REVIEW_OPEN2.json').write_text(json.dumps(p,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'artifact':'RECON_INTEGRATED_ENTRY_REVIEW_OPEN2.json','sha256':hashlib.sha256((Q/'RECON_INTEGRATED_ENTRY_REVIEW_OPEN2.json').read_bytes()).hexdigest(),'source_findings':2,'prior_OPEN1_unchanged':True,'receiver_input_line':site.lineno},indent=2))
