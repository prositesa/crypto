from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';tree=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO');proposal=base/'windows-runtime-doc-audit/reconciliation-proposal';out=base/'linux-runtime-reconciliation/primary-docs-applied'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
assert sha(proposal/'proposal.json')=='5b750ee3cb18ffbba22966c70fb767fb8b15a01b3c7b2e661ee4b521bfb86c84'
assert sha(proposal/'runtime-placement.patch')=='caf4908a445055d75dad6bf5ae4a4d34bf0835cffa75241f3e3d5278229c6963'
assert git(tree,'rev-parse','HEAD')=='1be40f49cbf358ef7cbbf95b607b3699b27b1d94'
assert not git(tree,'status','--porcelain') and not out.exists();out.mkdir()
pins={'docs/spec/master-prompt.md':'1b97197631665b24bd62efd53eac1ab99544165871b3dead8a54a0ccf2365c87','docs/ARCHITECTURE.md':'404d6cafc335da1cbedbf3f7ce24858104b5ba92a44e235c36a4c943f3d1cfb5'}
qualifications=[]
for name,digest in pins.items():
    p=tree/name;before=p.read_bytes();source=proposal/'candidate'/name;original=proposal/'originals'/name
    assert sha(source)==digest
    assert before.replace(b'\r\n',b'\n')==original.read_bytes().replace(b'\r\n',b'\n'),name
    if before!=original.read_bytes():qualifications.append(name+': checkout newline-only difference')
    (out/(p.name+'.before')).write_bytes(before)
    assert p.read_bytes()==before;p.write_bytes(source.read_bytes())
rules=tree/'docs/spec/RULES-PRECEDENCE.md';before=rules.read_bytes();text=before.decode('utf-8')
old='| Master prompt text (where) | Amendment |';assert text.count(old)==1
text=text.replace(old,'| Original supplied master text (superseded where amended) | Binding amendment |',1)
(out/'RULES-PRECEDENCE.before.md').write_bytes(before);assert rules.read_bytes()==before;rules.write_text(text,encoding='utf-8',newline='\n')
review={'reviewer':'Codex01a16a93 ROOT independent of mv14c_review author','source_proposal_sha256':sha(proposal/'proposal.json'),'docs':pins,'reviewed':'all33exact platform replacements; mastersection traceability preserved; routerLinux4container roles andlaptopdev/test/sync/browser; existingQSI3A3interimCOREvault retained; financiallimits/oracles/notificationlist/phasegate requirements unchanged; originalbytes saved','checkout_qualifications':qualifications,'remaining':'secondarydocs/currentCLIactualWindowsVault+L6/L7migration OPEN','functional_test_runs':0,'source_or_gate_edits':0,'release':'sync53225 EXIT0 up0/down0/conflicts0 canonical3ee9311f'}
(out/'independent-review.json').write_text(json.dumps(review,indent=2),encoding='utf-8',newline='\n')
records=[]
for t in (tree,root):
    p=t/'docs/HANDOFF.md';raw=p.read_bytes();hand=raw.decode('utf-8');(out/(t.name+'.HANDOFF.before.md')).write_bytes(raw)
    marker=next(x for x in hand.splitlines() if x.startswith('## Now ('))+'\n'
    note='''
- **Linux runtime primary docs corrected on review branch.** Exact2 MV-owned files
  master-prompt.md/ARCHITECTURE.md applied after successfulsync53225 EXIT0 and independent
  ROOT review (proposal5b750ee3/patchcaf4908a). All operative Windows OS/deployment/UI and7AR
  clusters now point at routerLinux; originalbytes retainedGit/cache,33targetedreplacements.
  RULES table now labels its quoted old master text explicitly superseded. Nofinancial/gate
  requirement changed. Q-SI3-1/A3interimCOREvault remains binding, nofictionalkeylessclaim.
  These edits are source-branch corrections, not a completed runtime migration or publication.
  Secondary SECURITY/DEPLOYMENT/Glossary/pyproject text and actual WindowsVaultCLI/L6-L7
  remain OPEN. NEXT claimsecondarydocs/exactsource paths after recoveredVaultABI, then
  review/publishcurrentdocs and execute meaningfulLinux checks for realcode fixes.
'''
    hand=hand.replace(marker,marker+note,1)
    lines=hand.splitlines()
    for i,line in enumerate(lines):
        if line.startswith('| Linux-only runtime reconciliation (Windows remnants) |'):
            parts=line.split('|');parts[3]=' Primary2docs corrected/reviewed oncodex/linux-runtime-reconciliation aftersync53225 EXIT0: master1b971976/ARCH404d6caf; oldquotesRULESlabelledsuperseded; originalsGit/cache. Secondarydocs+actualCLIWindowsVault/L6L7 remainOPEN. A3authorizedCORELinuxvaultuntilSI9/sharedKAT/noCrossImport. No deployment/fullmigration claim. ';lines[i]='|'.join(parts)
    hand='\n'.join(lines)+'\n';assert p.read_bytes()==raw;p.write_text(hand,encoding='utf-8',newline='\n')
    files=['docs/HANDOFF.md']+([*pins,'docs/spec/RULES-PRECEDENCE.md'] if t==tree else [])
    subprocess.run(['git','-c','core.fsmonitor=false','diff','--check'],cwd=t,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','add','--',*files],cwd=t,check=True)
    assert set(git(t,'diff','--cached','--name-only').splitlines())==set(files)
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: align operative platform specification and architecture with router Linux' if t==tree else 'docs: record reviewed primary Linux platform corrections and remaining code debt'],cwd=t,check=True)
    head=git(t,'rev-parse','HEAD');branch=git(t,'branch','--show-current');subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=t,check=True);records.append({'branch':branch,'head':head})
review['updates']=records;(out/'receipt.json').write_text(json.dumps(review,indent=2),encoding='utf-8',newline='\n');print(json.dumps(review),flush=True)
