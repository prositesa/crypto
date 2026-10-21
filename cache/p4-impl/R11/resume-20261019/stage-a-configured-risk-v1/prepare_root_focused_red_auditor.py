"""Preserve unexecuted376 expectation; audit ACTUAL613/1 original known debt."""
from pathlib import Path
import ast,hashlib
h=Path(__file__).resolve().parent;s=(h/'audit_focused_root.py').read_text()
pairs=[("summary['verdict']=='GREEN' and not summary['findings']","summary['verdict']=='RED' and len(summary['findings'])==2"),
       ("report['outcomes']=={'passed':376}","report['outcomes']=={'passed':613,'failed':1}"),
       ("report['deselected']==report['exit_status']==steps['pytest-B']['exit']==0","report['deselected']==0 and report['exit_status']==steps['pytest-B']['exit']==1"),
       ("assert not report['failures'] and not report['skips']","assert len(report['failures'])==1 and not report['skips']"),
       ('focused-root-audit-run0001.json','focused-root-red-audit-run0001.json'),
       ("'verdict':'GREEN'","'verdict':'RED'"),
       ("'failures':[]","'failures':report['failures'],'sole_failure_exact_original_ledger':True,'novel_failures':[],'architecture_actual_cases_derived_from_report':504,'initial_unexecuted_architecture266_count_assumption_rejected':True"),
       ("'architecture':266","'architecture':504"),
       ("'passed':376","'passed':613"),
       ('same-r11-stage-a-configured-risk-root-focused-audit-v1','same-r11-stage-a-configured-risk-root-focused-known-red-audit-v1')]
for a,b in pairs:
    assert s.count(a)==1,(a,s.count(a));s=s.replace(a,b)
extra='''ledger=json.loads((r/'scripts/linux_ledger.json').read_text())
failure=report['failures'][0]
known=[x for x in ledger['pytest'] if x['leg']=='B' and x['id']==failure['id'] and x['kind']==failure['kind']]
assert len(known)==1 and known[0]['fingerprint']==failure['fingerprint']=='035b2369db979e3797d6801c5aa5b580e364a3614a25e266a84d92d2eb1e8e47'
normalizers=[(r'0x[0-9a-fA-F]+','0x?'),(r"(?:/scratch|/tmp|/var/tmp)/[^\\s'\\\"`,;:()\\[\\]{}]*",'<tmp>'),(r'\\.py:\\d+','.py:N'),(r'\\bline \\d+','line N'),(r'\\bpid[=: ]+\\d+','pid=N')]
lines=[]
for line in raw.splitlines():
    if not line.startswith('E '):continue
    for pattern,replacement in normalizers:line=re.sub(pattern,replacement,line)
    lines.append(line.rstrip())
assert hashlib.sha256('\\n'.join(lines).encode('utf-8',errors='backslashreplace')).hexdigest()==failure['fingerprint']
assert [x[:400] for x in lines[:80]]==failure['lines']
'''
anchor="out=h/'focused-root-red-audit-run0001.json'";assert s.count(anchor)==1;s=s.replace(anchor,extra+anchor)
ast.parse(s);p=h/'audit_focused_red_root.py';assert not p.exists();p.write_text(s);print(hashlib.sha256(p.read_bytes()).hexdigest())
