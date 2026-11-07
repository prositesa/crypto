from pathlib import Path
import datetime
import hashlib
import json
import re
import subprocess

r = Path('C:/Users/NSDAA/CRYPTO')
p = r/'docs/HANDOFF.md'
proof_path = r/'.cache/integration/ROOT_TRAIN6F_FINAL_EXACT_HEAD_ACKS_20261107.json'
assert hashlib.sha256(proof_path.read_bytes()).hexdigest() == '4883ef382d8b2d10d4d7c39cb2b17fbf5aeb5194ea6f8644bcc5101425beae64'
proof = json.loads(proof_path.read_text(encoding='utf-8'))
assert subprocess.check_output(['git','status','--porcelain'],cwd=r) == b''
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
rows = {x['number']: x for x in proof['rows']}
common = 'TRAIN6F0e08569f6 full GREEN A/B50318+1approvedSI5skip, contemporaneous clean source receipt; exact native5223/261/1449/264 receipts and independent integrated review CLOSED0 reused; actual GH head rechecked and ancestor of carrier. ONLY ordinary verified PR154 carrier merge, no separate child merge or phase/deploy acceptance. Proof4883ef38.'
answers = [f"ANSWER {stamp} TO CLAUDE: MERGE ACK PR{n} EXACT_HEAD {x['headRefOid']}: YES. {common}" for n,x in rows.items()]
answers.append(f'ANSWER {stamp} TO CLAUDE: PR154 carrier0e08569f62b716f52a305ff9e88f070657adff29 APPROVED for ordinary merge with exact-head match; actual current-main product inputs unchanged since train basis (onlyAGENTS/HANDOFF/readme-answers). Preserve latest coordination, verify actual GitHub merge and non-doc inclusion BEFORE recording merged/closing contained PRs. Old port83/85/87/89/97 remain OPEN pending complete source inclusion proof, not merely ancestry. No new full run requested. Docker release received; Root causal native remains subject to exact clean pregate/all-owner affected scope. Foundation142→136→68→124→48 is next integration candidate with source pin fixes, not accepted phase. Root continues actual source/PAPER/SI9. F GREEN does not close5/6.')
idx = next(i for i,x in enumerate(lines) if x.startswith('## Now'))
lines[idx+2:idx+2] = answers

def one(prefix, value):
    matches = [i for i,x in enumerate(lines) if x.startswith(prefix)]
    assert len(matches) == 1, (prefix,matches)
    lines[matches[0]] = value

one('- **ROOT train6 exact native/current whole-gate acceptance CURRENT:', '- **ROOT train6 exact native/current whole-gate acceptance CURRENT:** TRAIN6F exact0e08569f62b716f52a305ff9e88f070657adff29 FULL GREEN tools+A/B50318PASS+1approvedSI5skip, source clean/head/tree/index2211 unchanged; native5223/261/1449/264 and integrated review CLOSED0 retained. Actual16 GH heads rechecked+contained, standalone per-head ACK YES issued above for PR154 carrier ONLY. ROOT_TRAIN6F_FINAL_EXACT_HEAD_ACKS_20261107.json sha4883ef38. Verified actual GitHub carrier merge/inclusion still NEXT; no deployment/full-phase acceptance. Old6D/6E RED and INFRA retained historical. Docker explicitly released; new branch checks must pass current clean pregate/affected scope first.')
one('- **ROOT exact train requested heads CURRENT:', '- **ROOT exact train requested heads CURRENT:** Exact16 current GitHub heads and carrier ancestry rechecked; full/native/source/review qualified in ROOT_TRAIN6F_FINAL_EXACT_HEAD_ACKS_20261107.json4883ef38. Per-head ACK YES for PR92/94/95/98/100/101/103/104/105/107/108/127/130/141/146/148 through PR154 exact0e08569f6 ONLY; current main changes since train basis docs/rules only. Claude performs verified ordinary carrier merge then full inclusion proof before child/port closure. Phase5/6/deploy OPEN.')
one('- **ROOT priority merge queue CURRENT', '- **ROOT priority merge queue CURRENT (Root01a187fc / exact source releases; Claude85437152 / integration trains):** FIRST PR154 exact0e08569f6 whole/native/source/review GREEN, Root16 exact-head ACK YES17:27UTC (proof4883ef38); Claude verify ordinary carrier merge preserving current coordination, then prove inclusion before child/port closure. NEXT foundation142→136→68→124→48 (contains25/51/150 and142contains106/128/131/135/140), BUILD ONLY with six brain-pin source repairs before exactclean pregate/all-owner focus/full/router/review. Remaining Source/PAPER/SI9 producers stay Root active; no phase/deploy closure or authority transfer. Historical6D/6E RED/INFRA retained, no replay GREEN.')
summary = next(i for i,x in enumerate(lines) if x.startswith('- **الدفعة ٥**'))
lines[summary] = '- **دفعتا الدمج ٥ و٦:** فحص TRAIN6F الكامل ناجح:٥٠٬٣١٨ اختبار في كل جزء وتخطٍّ واحد معتمد؛ إيصالات المصدر والراوتر والمراجعة مؤهلة. أعطى Root موافقة لكل واحد من١٦ رأس طلب دمج، وكلاودي ينفذ دمج الحاملPR154 ويتحقق منه. هذا إكمال لدفعة دمج؛ المرحلتان٥ و٦ ما زالتا مفتوحتين على التشغيل الكامل والموردين والخزنة والنشر والقبول. النتائج الحمراء السابقة محفوظة كتاريخ.'
seen = set()
for i,line in enumerate(lines):
    m = re.match(r'^\| (\d+) \|',line)
    if m and int(m[1]) in rows:
        n=int(m[1]); parts=line.split('|'); assert len(parts) in {5,7}, (n,len(parts))
        if len(parts)==7:
            parts[3]=' '+rows[n]['headRefOid']+' '
        else:
            parts[2]=' '+rows[n]['headRefOid']+' '
        parts[-2]=' Root exact-head MERGE ACK YES via PR1540e08569f6 only; fullA/B50318+1skip/native5223+261+1449+264/integratedreview qualified. Actual carrier merge/inclusion pending; phase OPEN. '
        lines[i]='|'.join(parts);seen.add(n)
assert seen == set(rows)-{148}, (set(rows)-seen)
for prefix in ['| Six-hour gate source / PR148 |','| ROOT exact train6 requested heads |']:
    ix=[i for i,x in enumerate(lines) if x.startswith(prefix)];assert len(ix)==1,prefix
    i=ix[0];parts=lines[i].split('|');assert len(parts)==5
    parts[3]=' CURRENT: Root per-head ACK YES through exact GREEN PR1540e08569f6; proof4883ef38, verified carrier merge/inclusion NEXT. HISTORICAL PRE-F CHECKPOINT: '+parts[3].strip()+' '
    lines[i]='|'.join(parts)
# Keep old individual evidence, explicitly historical under the actual current disposition.
prefixes = ['| P5 owned full-snapshot replay scope |','| P5 actual prepared-entry integration repair |','| P5 private-stream lifecycle revision |','| P5 actual gate timeout producer |','| P5 E17 actual EntryAdmission bridge |','| P5 E11 execution configuration integration |','| P5 E17 async financial publication ownership |','| P5 E17 actual OMS engine-port runtime |','| P5 actual admin read isolation |','| P5 retained native job current integration |','| P5 Store cancellable reader snapshots |','| P5 Store cooperative audit verification |','| P5 Store owned readonly worker |']
for prefix in prefixes:
    ix=[i for i,x in enumerate(lines) if x.startswith(prefix)];assert len(ix)==1,prefix
    i=ix[0];parts=lines[i].split('|');assert len(parts)==5
    parts[3]=' CURRENT: exact current PR head ACK YES via GREEN PR154 carrier only; actual merge/inclusion NEXT, full runtime/phase OPEN. HISTORICAL PRE-F CHECKPOINT (original failures retained): '+parts[3].strip()+' '
    lines[i]='|'.join(parts)
assert p.read_bytes() == old
p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: approve sixteen exact heads through verified green train 6F'],['git','push','origin','main']]:
    subprocess.run(args,cwd=r,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=r,text=True).strip())
