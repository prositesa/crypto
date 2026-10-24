from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024'
tree=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
out=base/'linux-runtime-reconciliation/claim'
def git(t,*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
assert not out.exists();out.mkdir(parents=True)
assert git(root,'rev-parse','HEAD')=='44224298d7de4a807327a06796b8d8ac927c800c'
assert git(tree,'rev-parse','HEAD')=='0d8f68d6e628ebb01eb3db890d1b0097cbca88b6'
assert not git(root,'status','--porcelain') and not git(tree,'status','--porcelain')
branch=git(tree,'branch','--show-current')
if branch!='codex/linux-runtime-reconciliation':
    subprocess.run(['git','-c','core.fsmonitor=false','switch','-c','codex/linux-runtime-reconciliation'],cwd=tree,check=True)
agents=root/'AGENTS.md';araw=agents.read_bytes();atext=araw.decode('utf-8')
anchor='- The router is the server: container `trader-vps`'
assert atext.count(anchor)==1
rule='''- Production runtime is Linux ONLY on the user's MikroTik CCR2116 (user reaffirmed
  2026-10-25; RULES-PRECEDENCE.md M1/M56 amendment, lines45-49). This includes core, risk,
  execution, storage, provider coordination/official CLIs and the web portal, in the planned
  separate RouterOS containers (vps/brain/sbox/workshop), not one compulsory container.
  Windows is only a development/build/test/sync host and browser client; the deployed product
  must keep working when the laptop is off. Partial router deployment does not imply a
  Windows production architecture. Obsolete Windows runtime text AND reachable Windows-only
  code must be corrected with evidence; do not merely rename a Windows backend, install
  Win32 packages on Linux, create a duplicate core vault or copy/read existing credentials.

'''
atext=atext.replace(anchor,rule+anchor,1)
answers=root/'docs/spec/readme-answers.md';rraw=answers.read_bytes();rtext=rraw.decode('utf-8')
rtext+='''

## 2026-10-25 — Reaffirm router-only production and correct Windows remnants

User rejected a description placing the brains, risk, execution and portal on Windows,
asked whether any project source still says Windows, then instructed to correct that
information and everything depending on it. This reaffirms the existing 2026-10-15 Linux-only
amendment: all product runtime is on the MikroTik Linux containers; Windows remains only
development/build/Linux-test/sync tooling and a browser client. Retain the planned separate
vps/brain/sbox/workshop boundaries. Provider inference services remain external as designed.
The original master-prompt's operative OS/placement text and current architecture/security/
deployment descriptions may be corrected to the adopted requirement; preserve prior bytes
in Git/cache, without changing unrelated financial/product rules or historical measurements.
The source audit found a real reachable WindowsVault/Win32 dependency in CLI composition,
not merely an old document. Carry that migration as OPEN until the real Linux/safe-box path
and its tests are complete. Reuse the existing SI3 Linux vault candidate and evidence;
do not duplicate vault cryptography in core, migrate/read existing credentials, silently
stub an implemented feature or call a document correction a completed runtime migration.
'''
p=root/'docs/HANDOFF.md';hraw=p.read_bytes();hand=hraw.decode('utf-8')
a=hand.index('## ملخص للمستخدم');b=hand.index('## Now (',a)
hand=hand[:a]+'''## ملخص للمستخدم (Arabic summary for the user)

- التشغيل المعتمد كله على Linux داخل الراوتر؛ اللابتوب للتطوير والفحوص والمزامنة والتصفح فقط.
- تدقيق فعلي كشف اعتماد WindowsVault/Win32 في مداخل CLI ووصفًا قديمًا في المواصفة والمعمارية. تصحيح الوثائق ونقل المسار الفعلي إلى Linux عمل تقني مفتوح وأولوية المستخدم الآن؛ لم يُعلن حله.
- الرابعة مكتملة في نطاقها المعتمد وPR9 مدموج. الخامسة والسادسة مستمرتان: خادم65حالة، ونماذج148حالة مؤهلة محفوظة؛ UserEvent مجمد ومراجع ولم ينفذ فحص133بعد.
- PR10 وPR14 يبقيان RED؛ تشخيص6حالاتPR10 نجح مركزًا ولم يُعد ظهور الخلل، ولا يثبت إصلاح البوابة. كل الأدلة محفوظة، وقاعدة تحديث HANDOFF مع كل خطوة مدمجة عبرPR16.

'''+hand[b:]
marker=next(line for line in hand.splitlines() if line.startswith('## Now ('))+'\n'
note='''
- **USER PRIORITY: Linux-only runtime reconciliation (2026-10-25).** All product runtime
  belongs on routerLinux, Windowsdev/test/sync/browser only; RULES-PRECEDENCE45-49 already
  adopts this. Actual src audit a4761f4a confirms reachable WindowsVault imports/construction
  in ctl/entry.py and vault/__main__.py; windows.py hard-imports Win32/DPAPI. This is OPEN
  technical migration debt, not merely an archival sentence. Docs audit55b363b7 finds7stale
  ARCHclusters and originalmaster OSclauses; deploy/locks auditc6d46092 confirmsLinux target
  but does not remove the real CLI defect. No credentials read or Windows packages installed.
  New claimed review branch codex/linux-runtime-reconciliation at managed worktree
  C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO; originalCRYPTO alone
  owns coordination/cache/existingmemory. MV owns ONLY master-prompt.md+ARCHITECTURE.md after
  successful claim sync. KR4 recovers authoritative existingSI3Linuxvault/pending evidence;
  no new crypto implementation. handoff_audit prepares secondarydoc/CLI seam proposals only.
  ROOT owns Git/shareddocs/metadata and will claim actual source paths before editing.
  ExistingP5/P6source/proofs/frozenUserEvent/scope proposals and E0diagnostic proposaleb93
  remain preserved; no repeated gates or source work. NEXT syncclaim, correct operative
  OSdocs, then finish real Linux CLI/safe-box integration under disjoint explicit claims.
'''
hand=hand.replace(marker,marker+note,1)
at=hand.index('|---|---|---|\n',hand.index('## Work board ('))+len('|---|---|---|\n')
row='| Linux-only runtime reconciliation (Windows remnants) | win-naji; Codex01a16a93 ROOT / mv14c_review / kr4_review / handoff_audit; codex/linux-runtime-reconciliation | OPEN actualCLI WindowsVault/Win32 defect and7current ARCH clusters/originalmasterOS. CLAIMED MV ONLY docs/spec/master-prompt.md+docs/ARCHITECTURE.md after successful sync; ROOTGit/docs/metadata; KR4existingSI3recovery read-only; handoffsecondarydoc/CLI proposals read-only. No credential access/duplicatevault/placeholder completion; exactsource claims follow recovery. |\n'
assert '| Linux-only runtime reconciliation (Windows remnants) |' not in hand
hand=hand[:at]+row+hand[at:]
for path,raw,text in ((agents,araw,atext),(answers,rraw,rtext),(p,hraw,hand)):
    (out/(path.name+'.canonical-before')).write_bytes(raw)
    assert path.read_bytes()==raw;path.write_text(text,encoding='utf-8',newline='\n')
records=[]
for t in (tree,root):
    for relative in ('AGENTS.md','docs/spec/readme-answers.md','docs/HANDOFF.md'):
        q=t/relative
        if t!=root:
            (out/(q.name+'.task-before')).write_bytes(q.read_bytes())
            q.write_bytes((root/relative).read_bytes())
    files=['AGENTS.md','docs/spec/readme-answers.md','docs/HANDOFF.md']
    subprocess.run(['git','-c','core.fsmonitor=false','add','--',*files],cwd=t,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: claim Linux-only runtime reconciliation and record actual Windows dependency'],cwd=t,check=True)
    head=git(t,'rev-parse','HEAD');current=git(t,'branch','--show-current')
    subprocess.run(['git','-c','core.fsmonitor=false','push','-u','origin',current],cwd=t,check=True)
    records.append({'branch':current,'head':head,'root':str(t)})
(out/'receipt.json').write_text(json.dumps({'claims':records,'source_release':'WAIT_SUCCESSFUL_SYNC','source_edits':0,'credential_access':0,'original_project_memory_only':True},indent=2),encoding='utf-8',newline='\n');print(json.dumps(records),flush=True)
