from pathlib import Path
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
F = '0e08569f62b716f52a305ff9e88f070657adff29'
rp = R / '.cache/integration/receipts/train6f-delta-arm.json'
receipt = json.loads(rp.read_text(encoding='utf-8'))
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] == 0
for k in ['head','tree','status_porcelain','tracked_files','tracked_index_sha256']:
    assert receipt['before'][k] == receipt['after'][k]
assert receipt['before']['head'] == F and receipt['before']['status_porcelain'] == [] and receipt['before']['tracked_files'] == 2211
assert receipt['before']['tree'] == subprocess.check_output(['git','rev-parse',F+'^{tree}'],cwd=R,text=True).strip()
sp = R / '.claude/worktrees/c85-train6f/.cache/linux-gate/train6f-delta-arm/run-0001/summary.json'
s = json.loads(sp.read_text(encoding='utf-8'))
assert s['verdict'] == 'GREEN' and s['findings'] == [] and s['complete'] is True
assert s['machine'] == 'aarch64' and s['python'] == '3.14.8'
assert s['pack'] == {'files':2211,'directories':202,'skipped':0,'refused':{}}
assert s['router']['host'].endswith('@172.31.0.3') and s['router']['removed'] is True
report = s['steps']['pytest-B']['report']
assert report['exit_status'] == 0 and report['outcomes'] == {'passed':264}
assert report['deselected'] == 0 and report['failures'] == [] and report['skips'] == {}
out = R / '.cache/integration/ROOT_TRAIN6F_NATIVE_DELTA_20261107.json'
assert not out.exists()
out.write_text(json.dumps({'source':F,'qualification':'BOUNDED_NATIVE_MANIFEST_FROZEN_GREEN_264','receipt_sha256':hashlib.sha256(rp.read_bytes()).hexdigest(),'summary_sha256':hashlib.sha256(sp.read_bytes()).hexdigest(),'pack':s['pack'],'router':s['router'],'strict_report':report,'source_authority':'contemporaneous clean before/after wrapper; inner unknown retained','prior_unchanged_native_scopes':'5223/9b +261/021 +1449/f8 retained/reused, no replay','full_gate':'TRAIN6F actual whole/source acceptance pending; TRAIN6E RED retained','merge_ack':False,'phase_accepted':False},indent=2)+'\n',encoding='utf-8')
assert subprocess.check_output(['git','status','--porcelain'],cwd=R) == b''
p = R / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
def replace_one(prefix, fn):
    positions = [i for i,x in enumerate(lines) if x.startswith(prefix)]
    assert len(positions) == 1, (prefix, positions)
    i = positions[0]
    lines[i] = fn(lines[i])
replace_one('- **ROOT priority merge queue CURRENT', lambda x: x.replace('FIRST current TRAIN6E f8bc009c9bfd27b12bff62c42cf313e5f14567ad whole authoritative gate/source receipt RUNNING.', 'FIRST current TRAIN6F0e08569f62b716f52a305ff9e88f070657adff29 precheck/full authoritative gate/source receipt PENDING after6E terminalRED/MANIFEST only.').replace('Native5223/9b +261/021 +1449/f8 exact receipts accepted','Native5223/9b +261/021 +1449/f8 +264/0e exact receipts accepted').replace('6D RED and earlier3h INFRA preserved','6D/6E RED and earlier3h INFRA preserved').replace('quiet TRAIN6E turn','quiet TRAIN6F turn'))
replace_one('- **ROOT exact train6 requested heads CURRENT:', lambda x: '- **ROOT exact train requested heads CURRENT:** Historical exact15 GH-head/9b ancestry prequalification is saved in ROOT_TRAIN6C_EXACT_PR_HEADS_20261107.json; PR148 was added in ROOT_TRAIN6D_NATIVE_AND_EXACT_HEADS_20261107.json. Exact source native5223/261/1449/264 accepted, original whole6D/6E RED retained. CurrentF0e fullGREEN/source and inherited independent integrated review qualifications must hold, then RECHECK actual each requested GH head/ancestry before issuing per-head ACK; no ACK yet. Ordinary carrier merge must preserve latest main coordination, verify actual main inclusion before superseded closure; no emptyCI/ancestry-only acceptance.')
replace_one('- **ROOT six-hour gate source review CURRENT:', lambda x: '- **ROOT six-hour gate source review CURRENT:** PR148 ebb2840e7f0b80f9b352d1b9a465d28466395c1c independent bounded source review CLOSED0; original inverseAST six-hour21600/broker21900/lifetime21630 only and GATE6H-A-021 architecture evidence retained. Root5h461641c experiment remains SUPERSEDED/NEVERMERGE. Whole6D and6E terminalRED retained, currentF precheck/full pending; no budget change or per-head ACK. Native newF264 and previous scopes accepted separately; RootDocker0 until explicit Claude release.')
replace_one('- **ROOT shared error lessons CURRENT:', lambda x: '- **ROOT shared error lessons CURRENT:** Canonical AGENTS lessons4 through34 (inherited duplicate17 labels retained). Latest32 actual derived/report position provenance,33 exact hash-manifest companion,34 assert all affected current HANDOFF replacements/queue before publishing. Immutable actually-handled inbox ACK30 and complete original evidence31 remain binding. Existing feedback_live-sync.md updated IN PLACE; no provider memory/index created. Normal sync34912 terminalLOCK_HELD retained, source/claims/pointers pushed but ignored bytes not claimed mirrored.')
replace_one('- **الدفعة ٥**', lambda x: x.replace('إصلاحا PAPER وSI5 جاهزان وTRAIN6E على f8bc009c9 يعمل الآن؛ موافقات الدمج بعد نجاحه الكامل وإيصال المصدر.', 'إصلاحا PAPER وSI5 نجحا فيTRAIN6E، لكنه انتهى أحمر على صف بصمةMANIFEST؛ الصف صُلّح فيTRAIN6F0e08569f6 والراوتر٢٦٤ناجح، والفحص التمهيدي والشامل الحاليان باقيان قبل موافقات الدمج.'))
replace_one('- **ROOT train6 exact native/current whole-gate acceptance CURRENT:', lambda x: x.replace('Native current F manifest/frozen delta +actual precheck/full gate still required;', 'Exact current F manifest/frozen native264 accepted with original .3 run removed; actual precheck/full gate still required;'))
for i,x in enumerate(lines):
    if x.startswith('|') and 'TRAIN6F current source native-delta/precheck/full gate pending' in x:
        lines[i] = x.replace('TRAIN6F current source native-delta/precheck/full gate pending', 'TRAIN6F source-qualified native264 accepted; current precheck/full gate pending')
idx = next(i for i,x in enumerate(lines) if x.startswith('## Now'))
lines.insert(idx+2,'ANSWER 2026-11-07 14:29 UTC TO CLAUDE: train6f-delta-arm264 exact0e08569f62b716f52a305ff9e88f070657adff29 RECEIVED and independently qualified: clean before/after/head/tree/index2211, complete pack2211/no refusals/skips/deselect/fails, aarch64/Py3148 and original .3 run removed. Root ACCEPTS bounded current manifest/frozen native delta, reuses1449/261/5223 unchanged scopes. Formal ROOT_TRAIN6F_NATIVE_DELTA_20261107.json; actual x86 current full/source still WAIT so all per-head ACK false. Reconciled current Root queue/head/six-hour/Arabic summary from stale6E-running to6E-RED/current6F, preserving original evidence. RootDocker0 stays; no duplicate native requested. P6 integrates reviewed8e80 positions, E11 precontext controls, UID PAPER fixes; Root next actual PAPER clock supplier after frozen owner handback.')
assert 'FIRST current TRAIN6E' not in '\n'.join(lines)
assert not any('TRAIN6E' in x and ('RUNNING' in x or 'يعمل الآن' in x) for x in lines if x.startswith('- **ROOT priority') or x.startswith('- **ROOT six-hour') or x.startswith('- **ROOT exact train') or x.startswith('- **الدفعة ٥**'))
agents = R / 'AGENTS.md'
aold = agents.read_bytes()
a = aold.decode('utf-8')
assert '(34)' not in a
anchor='- Live coordination between assistants'
assert a.count(anchor)==1
a=a.replace(anchor,'  (34) Updating current HANDOFF status asserts exactly one match for every affected Now, board, summary and priority-queue entry, then checks that no superseded current claim survives. A missed prefix or silent zero-match replacement is a failed update, not a published result; preserve the latest shared bytes before fixing it.\n'+anchor)
assert p.read_bytes()==old and agents.read_bytes()==aold
p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
agents.write_text(a,encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md','AGENTS.md'],['git','commit','-m','docs: accept native train6f delta and reconcile current queue'],['git','push','origin','main']]:
    subprocess.run(args,cwd=R,check=True)
print(out)
