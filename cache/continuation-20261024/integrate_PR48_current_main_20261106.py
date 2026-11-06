from pathlib import Path
import ast
import hashlib
import json
import runpy
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
Q=P/'pr48-current-main-qualification-20261106';out=Q/'ordinary-main-integration';out.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def g(*a):return subprocess.check_output(['git',*a],cwd=W).decode('utf-8').strip()
assert sha(Q/'CURRENT_MAIN_QUALIFICATION_UID.json')=='825f67ce8df5c57d845a074577079a3d8f2868736afb3048388a4b504b6e8ed7'
q=json.loads((Q/'CURRENT_MAIN_QUALIFICATION_UID.json').read_text(encoding='utf-8'))
assert sha(P/'ROOT_RETAINED_LOOKUP_V4_ACK_AND_LEASE.json')=='742596bd3b83af12170a860e6c8e9aa2327e6674a6890acda02028d417fad5b0'
target='303493c0246c2f471de884296618882bccd10dd2';before='defa168ffc327bd79f5fb27503e0261021c208ef'
assert g('rev-parse','HEAD')==before and not g('status','--porcelain')
assert g('ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==before
assert g('diff','--name-only',q['refs']['main'],target)=='docs/HANDOFF.md'
for n,pin in q['protection']['own_claimed46_pins'].items():assert sha(W/n)==pin['sha256']
for n,pin in q['protection']['all_branch_changed_paths307_pins'].items():
    if n!='docs/HANDOFF.md':assert sha(W/n)==pin['sha256'],n
command=['git','merge','--no-ff','--no-commit',target]
run=subprocess.run(command,cwd=W,capture_output=True)
(out/'merge.stdout').write_bytes(run.stdout);(out/'merge.stderr').write_bytes(run.stderr)
unmerged=g('diff','--name-only','--diff-filter=U').splitlines()
assert run.returncode in (0,1) and unmerged in ([],['docs/HANDOFF.md']),unmerged
if unmerged:
    for stage in (1,2,3):
        (out/f'HANDOFF.stage{stage}.bin').write_bytes(subprocess.check_output(['git','show',f':{stage}:docs/HANDOFF.md'],cwd=W))
    # Canonical main contains the newer per-goal states, all Root native results,
    # the current Claude split/claims, and the acknowledged 29-path lease.
    # Superseded branch-only checkpoints remain in Git and all three saved stages.
    (W/'docs/HANDOFF.md').write_bytes(subprocess.check_output(['git','show',target+':docs/HANDOFF.md'],cwd=W))
for n,pin in q['protection']['own_claimed46_pins'].items():assert sha(W/n)==pin['sha256'],n
for n,pin in q['protection']['all_branch_changed_paths307_pins'].items():
    if n not in {'docs/HANDOFF.md','tests/architecture/test_tripwires.py'}:assert sha(W/n)==pin['sha256'],n
for row in q['upstream_matrix']:
    n=row['path']
    if n not in {'docs/HANDOFF.md','tests/architecture/test_tripwires.py'}:assert sha(W/n)==row['main']['sha256'],n
trip=W/'tests/architecture/test_tripwires.py'
assert sha(trip)==q['protection']['tripwires_prospective_sha256']
ast.parse(trip.read_text(encoding='utf-8'))
doc=W/'docs/HANDOFF.md';text=doc.read_text(encoding='utf-8');lines=text.splitlines()
for prefix in ('- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT','| P6 genuine HUMAN LOGOUT/REMOVE producer |'):
    i=next(i for i,x in enumerate(lines) if x.startswith(prefix))
    lines[i]+=(' CURRENT ordinarymain303 integration inthismerge (parentsdefa+303), inputqualification825f:51upstream qualified; own46 and305nonshared branchpaths exact,49nonsharedmainpaths exact; '
        'sharedtripwire actualthreeway35a8 matchespreflight+AST; ONLYHANDOFFconflict all3stages saved, latestcanonicalcurrentstates retained. '
        'Component9PASS3315 remainsfrozen76ee proof, notinheritedwholeacceptance. Next36actuallyaffectedarchitecture functions beforeanyexpensivefullgate; no old320/32/image4replay. '
        'Metadata29cacheauthors exclusivelyclaimed; no actualsourceadoptionduringnativecheck.')
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)');lines.insert(mark+2,
 '- ROOT أدخل آخر مصدر main في نفس فرع PR48 بدمج عادي، وحفظ ملفات المهمة وصلاحياتها والتعارضات الأصلية. التأهيل شمل51 تحديثًا؛ التالي فحوص المعمارية المتأثرة، دون تحويل النجاح المحدد إلى قبول كامل.');lines.insert(mark+3,'')
doc.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for a in [('add','docs/HANDOFF.md'),('diff','--cached','--check'),
 ('commit','-m','merge: qualify current main inputs in P6 account operations'),('push','origin','claude/p6-attestd-runkinds')]:
    subprocess.run(['git',*a],cwd=W,check=True)
head=g('rev-parse','HEAD');parents=g('show','-s','--format=%P',head).split()
assert parents==[before,target] and not g('status','--porcelain')
assert g('ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==head
record={'head':head,'parents':parents,'source_own46_held':True,'other_branch305_held':True,'other_main49_held':True,
 'tripwire_sha256':sha(trip),'HANDOFF':'canonical newer state, saved stages; superseded checkpoints historicalGit',
 'affected_architecture':'36functions NEXT; no qualification inferred','phase_closed':False}
(out/'POST_MERGE_PROOF.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
print(json.dumps(record),flush=True)
