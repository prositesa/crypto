from pathlib import Path
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');Q=Path(__file__).resolve().parent
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT,encoding='utf-8').strip()
assert git('status','--porcelain')==''
paths=['scripts/linux_gate.py','scripts/linux_si9_root_control.py','tests/unit/deploy/test_safebox_proc_metadata.py','tests/unit/scaffold/test_linux_si9_root_control.py','tests/unit/deploy/test_image_context.py']
claim={'owner':'E11 source / Root integrated reviewer / win-naji; SAME PR142',
 'source':'2b46f7642703b12dc522384efe35a4d1cae73207','failure_record':'ca53b9ed8',
 'result':'Original affected24 actual22PASS2FAIL; raw8b5ae55cbbd358c1f9aa6809a6029627339dfbadb85ccf1959efa3b731f56677; all guardsheld/CID0.',
 'paths':paths,
 'native_protocol_fix':'ONLY the five traced explicit-ASCII PROC/protocol fixture sites: binary read_bytes().decode("ascii") with original strip/splitlines; fixture byte writes encode("ascii") before write_bytes. Preserve strict ASCII byte domain and exact UnicodeDecodeError class for reads. No charset broadening or scanner/rule exception.',
 'why_not_rule_evasion':'ENC bans locale/text-file opening APIs, while actual fixed Linux PROC byte protocols already use explicit strict ASCII decoding. These are native fixed kernel/protocol bytes, not project source/plan/memory/JSON editing. Ordinary project text remains explicit UTF8. Existing strip/splitlines behavior and actual kernel LF bytes remain.',
 'context_companion':'Only stale len(output)==29→30, retain complete exact closed-set assertion already containing CORE_SUBSETS and every other assertion.',
 'scope':'No Kernel/MF/authority/budget/timeout/UID/custody/Root API change. Whole affected files checked; code source original inputs retained.',
 'checks':'AST/request preflight and final five-file statics; failed2 plus genuinely affected proc3 and malformed census5 = exact10 existing cases. Preserve22, no broad24/metadata15/Role18/ARM replay.',
 'full_gate_released':False,'phase_accepted':False}
(Q/'FOUNDATION_BINARY_PROTOCOL_SUPPLEMENT.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
body=('Actual first current foundation24 on2b46f764 is retained RED22PASS2FAIL, raw8b5ae55c, full2420/ZIP387f40bc/all guardsheld/CID0, source recordca53b9ed8. '
 'Root CLAIM BEFORE SOURCE releases only the five paths in native-execution-prerequisites-20261107/FOUNDATION_BINARY_PROTOCOL_SUPPLEMENT.json. '
 'Trace5 strictASCII PROC/protocol sites to explicit binary reads+ASCII decode (original strip/splitlines/error class) and same literal ASCII byte fixture writes; no broadened decoder or ENC scanner exception. '
 'Project text remains UTF8. Whole context companion changes stale29→30 while retaining exact approved closed set including CORE_SUBSETS/all assertions. '
 'No Kernel/MF/Root authority/timeout/custody changes. Final static/AST proof then onlyfailed2+actualchangedproc3+malformedcensus5=10 existing cases; preserve22 and prior27/15/20 without replay. '
 'Full gate still not released; Root integrated resolution review/current controls before ONE current Tools+A+B. Old full4b4 INFRA causeUNKNOWN remains.')
path=ROOT/'docs/HANDOFF.md';before=path.read_bytes();text=before.decode('utf-8')
anchor='## Now (current entries only)\n\n';table='| PR | Exact head | Source status and dependency |\n|---|---|---|\n'
assert text.count(anchor)==text.count(table)==1
text=text.replace(anchor,anchor+'- **P6 current foundation encoding companions CURRENT:** '+body+'\n',1)
text=text.replace(table,table+'| P6 current foundation encoding companions | E11 author / Root review / win-naji | '+body+' |\n',1)
assert path.read_bytes()==before
path.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','diff','--check'],cwd=ROOT,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=ROOT,check=True)
subprocess.run(['git','commit','-m','docs: claim strict binary protocol and exact context count companions'],cwd=ROOT,check=True)
subprocess.run(['git','push','origin','main'],cwd=ROOT,check=True)
head=git('rev-parse','HEAD');assert git('ls-remote','origin','refs/heads/main').split()[0]==head
print(head,flush=True)
