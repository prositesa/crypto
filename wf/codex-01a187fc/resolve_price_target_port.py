from pathlib import Path
import ast
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-price-target-integration'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/target-integration-v1'
Q.mkdir(parents=True,exist_ok=True)
files=['scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py']
originals={}
for f in files:
    p=W/f
    saved=Q/(p.name+'.conflicted')
    originals[f]=saved.read_bytes() if saved.exists() else p.read_bytes()
    for stage in (1,2,3):
        b=subprocess.check_output(['git','show',f':{stage}:{f}'],cwd=W)
        stage_path=Q/(p.name+f'.stage{stage}')
        if stage_path.exists(): assert stage_path.read_bytes()==b
        else: stage_path.write_bytes(b)
    if saved.exists(): assert saved.read_bytes()==originals[f]
    else: saved.write_bytes(originals[f])

def conflict_parts(s):
    out=[]; cursor=0; conflicts=[]
    while (start:=s.find('<<<<<<< HEAD\n',cursor))>=0:
        middle=s.index('=======\n',start); end=s.index('>>>>>>> ',middle); lineend=s.index('\n',end)
        out.append(s[cursor:start]); ours=s[start+len('<<<<<<< HEAD\n'):middle]; theirs=s[middle+len('=======\n'):end]
        conflicts.append((ours,theirs)); out.append(f'__CONFLICT_{len(conflicts)-1}__\n'); cursor=lineend+1
    out.append(s[cursor:]); return ''.join(out),conflicts

s,parts=conflict_parts(originals[files[0]].decode('utf-8'))
assert len(parts)==2
assert 'sbox-installed-metadata' in parts[0][1] and 'sbox-installed-adv12' in parts[0][1]
first='''    job, files, _key = load_job(base / "source" / ROUTER_JOB)  # a read: it names the target
    if job.root_control != "sbox-installed-role" or job.mode != "pytest" or job.args:
'''
s=s.replace('__CONFLICT_0__\n',first)
assert 'target_note(link.target)' in parts[1][1]
s=s.replace('__CONFLICT_1__\n',parts[1][1])
assert '<<<<<<<' not in s and '__CONFLICT' not in s
ast.parse(s); script_result=s
s,parts=conflict_parts(originals[files[1]].decode('utf-8')); assert len(parts)==1 and not parts[0][0].strip()
marker='# --- the closed target selector:'
at=parts[0][1].index(marker)
target_tests=parts[0][1][at:]
assert target_tests.count('sbox-installed-adv12')==4
# This dependency port does not import/enable PR166's unrelated new installed purposes.
# The exact SAME target guards are tested with this frozen base's original installed role.
target_tests=target_tests.replace('sbox-installed-adv12','sbox-installed-role')
s=s.replace('__CONFLICT_0__\n','\n\n'+target_tests)
assert '<<<<<<<' not in s and '__CONFLICT' not in s
ast.parse(s)
# Finish ALL immutable-input checks and AST preparation before either source write.
(W/files[0]).write_text(script_result,encoding='utf-8',newline='\n')
(W/files[1]).write_text(s,encoding='utf-8',newline='\n')
subprocess.run(['git','add','--',*files],cwd=W,check=True)
subprocess.run(['git','-c','core.editor=true','cherry-pick','--continue'],cwd=W,check=True)
# The sequencer continues with the literal-login correction796b as originally requested.
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()
changed=subprocess.check_output(['git','diff','--name-only','fcb8ab0b12a0b46f9966d09a3de8231162202b6a',head],cwd=W).decode().splitlines()
assert set(changed)=={'scripts/linux_gate.py','tests/unit/scaffold/test_linux_gate.py','tests/unit/scaffold/test_linux_gate_router.py'}
body={'grade':'CLOSED_TARGET_ONLY_ORDINARY_DEPENDENCY_PORT_SOURCE_PREPARED_NOT_QUALIFIED','head':head,'price_base':'fcb8ab0b12a0b46f9966d09a3de8231162202b6a','upstream_commits':['0e136f2e1','796b83292'],'changed_files':changed,'resolved_conflicts':'saved all three stages; preserve original installed-role allowlist, retain target check after job read; target tests use original supported installed-role purpose; unrelated metadata/ADV12 upstream prerequisite block not imported','all_other_tracked_bytes_exact_price_base':True,'file_sha256':{f:hashlib.sha256((W/f).read_bytes()).hexdigest() for f in changed},'native':'UNRUN'}
(Q/'SOURCE_PORT.json').write_text(json.dumps(body,indent=2)+'\n',encoding='utf-8')
print(json.dumps(body))
