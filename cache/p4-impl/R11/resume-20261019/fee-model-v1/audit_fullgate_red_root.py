"""Root stdlib raw/source audit, after the whole fee gate completes only."""
from pathlib import Path
from collections import Counter
import hashlib
import json
import re
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
here=Path(__file__).resolve().parent
run=root/'.cache/linux-gate/R11-MODEL-FEES/run-0004'
out=here/'full-gate-root-red-audit-run0004.json'
assert not out.exists()
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
freeze=here/'fullgate-before.json'
assert sha(freeze)=='5828c8919dbcf0f028e4a2c9b2a22e15c6d7c186c3731cec6594d105dbd5ecd9'
before=json.loads(freeze.read_text())
pins=before['pins']
git=lambda *a:subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
assert len(pins)==965 and before['head']==before['origin']==git('rev-parse','HEAD')==git('rev-parse','origin/main')
assert not git('status','--porcelain')
assert set(filter(None,git('ls-files','-z').split('\0')))==set(pins)
assert all(sha(root/p)==s for p,s in pins.items())
summary=json.loads((run/'summary.json').read_text())
assert summary['head']==before['head'] and summary['verdict']=='RED' and len(summary['findings'])==2
previous=json.loads((root/'.cache/linux-gate/R11-DRY-RUN/run-0002/summary.json').read_text())
assert summary['baseline_sha256']==previous['baseline_sha256']
assert summary['image']==previous['image'] and summary['locks']==previous['locks']
assert pins['scripts/linux_ledger.json']==sha(root/'scripts/linux_ledger.json')=='0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
assert summary['ledger_sha256']==pins['scripts/linux_ledger.json']
ledger=json.loads((root/'scripts/linux_ledger.json').read_text())
reports={}; raw_text={}
for name in ['tools','pytest-A','pytest-B']:
    text=(run/(name+'.log')).read_text(encoding='utf-8')
    markers=[x.removeprefix('LINUX-GATE-RESULT ') for x in text.splitlines() if x.startswith('LINUX-GATE-RESULT ')]
    assert len(markers)==1,name
    report=json.loads(markers[0]); reports[name]=report; raw_text[name]=text
    assert report['python']=='3.14.8' and report['machine']=='x86_64'
    assert report['steps']['snapshot']['exit']==0 and report['steps']['snapshot']['files']==966
    assert report['steps']['snapshot']['skipped']==0
    assert report['steps']['install']['exit']==0
    metadata=summary['containers'][name]
    assert all(metadata[key]==report[key] for key in ['started_utc','machine','python','max_rss_kib'])
    assert metadata['durations']=={key:step['seconds'] for key,step in report['steps'].items()}
normalisers=[(r'0x[0-9a-fA-F]+','0x?'),
             (r'''(?:/scratch|/tmp|/var/tmp)/[^\s'"`,;:()\[\]{}]*''','<tmp>'),
             (r'\.py:\d+','.py:N'),(r'\bline \d+','line N'),(r'\bpid[=: ]+\d+','pid=N')]
def normalized(line):
    for pattern,replacement in normalisers:
        line=re.sub(pattern,replacement,line)
    return line.rstrip()
leg_audits={}
for name in ['pytest-A','pytest-B']:
    text=raw_text[name]; report=reports[name]['steps'][name]['report']; leg=name[-1]
    expected={'collect':3,'failed':6,'passed':23956,'skipped':115}
    assert summary['counts'][name]==report['outcomes']==expected
    assert report['deselected']==0 and report['exit_status']==reports[name]['steps'][name]['exit']==1
    command=[x for x in text.splitlines() if x.startswith('===== '+name+': ')]
    assert len(command)==1 and command[0].endswith(' -q') and 'tests/' not in command[0]
    known={(x['id'],x['kind']):x['fingerprint'] for x in ledger['pytest'] if x['leg']==leg}
    observed={(x['id'],x['kind']):x['fingerprint'] for x in report['failures']}
    new_node=('tests/unit/risk/test_r10_replay_context.py::test_all_policy_and_quantized_derived_fields_survive_typed_reconstruction','failed')
    assert len(known)==8 and len(observed)==9 and set(observed)-set(known)=={new_node}
    assert all(observed[k]==v for k,v in known.items())
    # Independently hash complete raw traceback E-lines, without report's80-line cap.
    blocks=re.split(r'^_+ .* _+\s*$',text,flags=re.MULTILINE)
    hashes=[]
    for block in blocks:
        lines=[normalized(x) for x in block.splitlines() if x.startswith('E ')]
        if lines:
            hashes.append(hashlib.sha256('\n'.join(lines).encode('utf-8',errors='backslashreplace')).hexdigest())
    assert Counter(hashes)==Counter(observed.values()),(name,hashes,observed)
    skips={x['reason']:x['ceiling'] for x in ledger['skips'] if x.get('leg',leg)==leg}
    assert report['skips']==skips
    leg_audits[name]={'outcomes':report['outcomes'],'command':command[0],
        'all8_original_node_fingerprints_exact':True,'new_unaccepted_failure':{'node':new_node,'fingerprint':observed[new_node]},'full_raw_traceback_fingerprint_multiset_exact':True,
        'skips_exact':True,'deselected':0}
tools=reports['tools']['steps']
assert set(tools)=={'snapshot','install','ruff-check','ruff-format','mypy','lint-imports','lock-verify'}
assert all(step['exit']==(1 if name=='mypy' else 0) for name,step in tools.items())
mypy=[]
for line in raw_text['tools'].splitlines():
    match=re.match(r'^(\S[^:]*):(\d+):(?:\d+:)? error: (.*?)  \[([a-z0-9-]+)\]$',line)
    if match:
        mypy.append((match[1].replace('\\','/'),match[4],match[3]))
assert len(mypy)==len(tools['mypy']['errors'])==6
assert Counter(mypy)==Counter((row['file'],row['code'],row['message']) for row in tools['mypy']['errors'])
for entry in ledger['mypy']:
    assert sum(file==entry['file'] and code==entry['code'] and message.startswith(entry['message'])
               for file,code,message in mypy)==entry['count']
assert 'Contracts: 20 kept, 0 broken.' in raw_text['tools']
assert all(sha(root/p)==s for p,s in pins.items())
receipt={'schema':'same-r11-root-configured-fee-full-red-audit-v1',
    'head':before['head'],'run':str(run),'verdict':summary['verdict'],
    'source_freeze_sha256':sha(freeze),'source_files':len(pins),'all965_bytes_and_pathset_unchanged':True,
    'raw_sha256':{p.name:sha(p) for p in run.iterdir() if p.is_file()},
    'leg_audits':leg_audits,'raw_mypy_errors':mypy,'original_mypy_count':6,
    'all_other_tools_exit0':True,'extra_ignored_snapshot_bytes_not_claimed':True,
    'ledger_raw_local_sha256':pins['scripts/linux_ledger.json'],
    'ledger_remote_newline_proof_separate':True,
    'raw_fingerprint_scope':'Root checks full raw E-line hash multiset; independent auditor ties each full traceback to its exact node.',
    'acceptance_eligible':False,'component_only':'Configured PAPER/SIM fee model, not fullR11/69/P01-P18/ENTRY/durability/economic acceptance'}
out.write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out),'verdict':'RED','passed_per_leg':23956,'source_files':965}))
