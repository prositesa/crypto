"""Close the frozen focused epoch from raw terminal artifacts; never rerun tests."""
import collections
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git','--no-optional-locks','-c','core.fsmonitor=false',*a],cwd=root).decode().strip()
freeze_path = here/'actual15-adoption-and-freeze.json'
assert sha(freeze_path)=='ecee7d05ce6079970964ff168b4e1aa54fc8344887eff4955a63dec210ecfcbb'
freeze = load(freeze_path)
claim = load(here/'joint15-claim.json')
assert sha(here/'joint15-claim.json')==freeze['claim_sha256']
inventory = runpy.run_path(str(here.parent/'native-configured-binding-v1/observe_whole_freeze_v1.py'),run_name='metadata_only')['inventory']
def stable():
    pins = freeze['actual_expected980_pins']
    assert len(pins)==980 and all(sha(root/n)==d for n,d in pins.items())
    assert len(freeze['shared_memory_pins'])==2 and all(sha(Path(n))==d for n,d in freeze['shared_memory_pins'].items())
    extra=freeze['ignored_extra_file_pins_hash_only_no_config_content']
    assert set(extra)=={'.claude/settings.local.json'} and all(sha(root/n)==d for n,d in extra.items())
    assert inventory()==set(pins)|set(extra) and len(inventory())==981
    assert git('rev-parse','HEAD')==git('rev-parse','origin/main')==freeze['published_claim_head']
    assert git('status','--porcelain')==freeze['status_porcelain']
    assert len(git('ls-files').splitlines())==976
    for n,row in freeze['paths15'].items():
        assert sha(root/n)==sha(Path(row['candidate']))==row['candidate_sha256']
        if row['preimage_sha256'] is not None:
            assert sha(here/'actual15-preimages'/n)==row['preimage_sha256']
    assert sum(r['preimage_sha256'] is not None for r in freeze['paths15'].values())==11
    assert len(set(pins)-set(freeze['paths15']))==965
    for n,d in claim['preclaim_tracked976_pins'].items():
        if n not in freeze['paths15'] and n!='docs/HANDOFF.md':
            assert pins[n]==d
    assert pins['docs/HANDOFF.md']==claim['postclaim_handoff_sha256']
stable()
joint = load(here/'joint-focused-host-result.json')
assert joint['status']=='BOTH_FOCUSED_TERMINAL'
assert sha(here/'joint-focused-host-result.json')=='4205615937cd81fddf38db45ea106fad340c29b966f514d33cbfcb3bc2a416d9'
evidence={str(freeze_path.relative_to(root)):sha(freeze_path)}
observed={}
for name,label,count,passed,failed in [('native','R11-DOWNWARD-NATIVE-FOCUSED',172,172,0),('funding','R11-FUNDING-HISTORY-FOCUSED',449,442,7)]:
    hostfile=here/(name+'-focused-host-result.json')
    host=load(hostfile)
    gate=root/'.cache/linux-gate'/label/'run-0001'
    summary=load(gate/'summary.json')
    raw=(gate/'pytest-B.log').read_text(encoding='utf-8')
    stdout=(here/(name+'-focused-host.stdout.txt')).read_text(encoding='utf-8')
    assert host in joint['results'] and host['freeze_sha256']==sha(freeze_path)
    assert host['exit']==int(bool(failed)) and host['command'][:10]==['C:/Python314/python.exe','-I','scripts/linux_gate.py','pytest','--label',label,'--leg','B','--','--tb=line']
    assert host['command'][10]=='-vv'
    assert (here/(name+'-focused-host.stderr.txt')).read_bytes()==b''
    assert summary['head']==freeze['published_claim_head'] and summary['verdict']==('RED' if failed else 'GREEN')
    assert summary['python']=='3.14.8' and summary['machine']=='x86_64'
    assert summary['steps']['snapshot']['files']==981 and summary['steps']['snapshot']['skipped']==0
    assert summary['steps']['install']['exit']==0 and set(summary['steps'])=={'snapshot','install','pytest-B'}
    marker='LINUX-GATE-RESULT '
    payloads=[json.loads(line[len(marker):]) for line in raw.splitlines() if line.startswith(marker)]
    hostpayloads=[json.loads(line[len(marker):]) for line in stdout.splitlines() if line.startswith(marker)]
    assert len(payloads)==len(hostpayloads)==1 and payloads==hostpayloads
    assert payloads[0]['steps']==summary['steps']
    report=summary['steps']['pytest-B']['report']
    assert report['exit_status']==host['exit'] and report['deselected']==0 and report['skips']=={}
    assert report['outcomes']==({'passed':passed,'failed':failed} if failed else {'passed':passed})
    rows=re.findall(r'^(tests/.+?)\s+(PASSED|FAILED)\s+\[\s*\d+%\]',raw,re.M)
    assert len(rows)==count and len({n for n,s in rows})==count
    assert collections.Counter(s for n,s in rows)==({'PASSED':passed,'FAILED':failed} if failed else {'PASSED':passed})
    assert re.search(r'collected '+str(count)+r' items',raw)
    failing=[n for n,s in rows if s=='FAILED']
    assert failing==[r['id'] for r in report['failures']]
    if failed:
        assert all(r['kind']=='failed' and r['fingerprint']=='1e443674792b59b40b0d1442f2c677928c3bf62f8fa218d93888491771ca369b' and r['lines']==['E   AssertionError: Regex pattern did not match.'] for r in report['failures'])
    else:
        assert not report['failures']
    observed[name]={'unique_ids':count,'passed':passed,'failed':failed,'errors':0,'skips':0,'deselected':0,'per_module':dict(collections.Counter(n.split('::')[0] for n,s in rows)),'failed_ids':failing}
    for p in [hostfile,gate/'summary.json',gate/'pytest-B.log',here/(name+'-focused-host.stdout.txt'),here/(name+'-focused-host.stderr.txt')]:
        evidence[str(p.relative_to(root))]=sha(p)
peers={'native172-independent-completed-peer-r11-v1.json':'950461cdcdc0868df41ff9a1e4e2179e7fc760fafe15e186687ed931c2fb7bfd','funding-focused-independent-completed-audit-linux-01a16039-v1.json':'9bfe670161b73992e601d5bf2490d9d0faea59403170cf0a562f921fa42039b5'}
for n,d in peers.items():
    assert sha(here/n)==d
    evidence[str((here/n).relative_to(root))]=d
stable()
out=here/'joint-focused-completed-root-audit.json'
assert not out.exists()
out.write_text(json.dumps({'status':'CLOSED_ROOT_AND_TWO_INDEPENDENT_FOCUSED_AUDITS_NATIVE_GREEN_FUNDING_RED','all980_SAME2_inventory981_hashonly_HEAD_origin_status_exact_before_after':True,'actual15_candidates_and_11_preimages_exact':True,'native_focused_pass':True,'funding_focused_pass':False,'observed':observed,'evidence_pins':evidence,'acceptance_eligible':False,'component_or_combined_whole_acceptance':False,'credit_limit':'Seven failed match contexts do not credit assertions after those contexts; source-reason diagnosis uses original ParseFailure sanitizer and reviewed parser paths, not unrecorded raw Input text. Preserve RED; only exact NEW five match literals may change under separate reviewed claim; unaffected442 can be reused by disjoint IDs plus inverse-AST proof.','freeze_closed_for_root_controlled_checkpoint_only':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':str(out),'sha256':sha(out),'observed':observed}))
