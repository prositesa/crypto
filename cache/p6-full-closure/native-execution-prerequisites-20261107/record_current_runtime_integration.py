from pathlib import Path
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT,encoding='utf-8').strip()
assert git('status','--porcelain')==''
scoped=('Current source93d17f3f0 follows actual current26f2a784 first13 scope: strict11 PASS/2 FAIL, '
 'rawddb75d44fa5d95d1542f5c190f4a9669c04a291482ddcfd0c824ae2d7a21f4ab, full2226/ZIP6d436a5b, '
 'all source/archive/image/physical/index/caller guards held and own container retired. '
 'The genuine native market-plan origin bridge PASSED through actual held risk answer/spec/Clock/guard/plan and SAME TX1; '
 'the speculative future-time concern was not observed, no Clock/spec restamp was applied. '
 'Two remaining findings: original empty-read cancel returns HELD/TARGET_NOT_IN_READ; concrete Engine import in Recon crosses the existing risk import boundary. '
 'Source93d corrects exact new DATA assertion and moves concrete native custody checks to already-owned sys/service recon_runtime; '
 'Recon retains SystemWriter plus finite captured scope/writer/desk/Clock DATA routing and unknown-scope HELD. '
 'No lazy import/exemption/new approval owner. Actual global protect/reduce/cancel and one source/account/job per book+venue remain. '
 'Three-file statics GREEN; current affected6 controls are being prepared under owner, not yet a passing claim. '
 'Prior7 on1485, failed14 repair13 on49d and current11 on26f remain distinct bounded evidence, no replay/combined fresh pass claim. '
 'Evidence p5-native-order-machine-20261106/functional-wait-rule-20261106/recon-adoption-consumer-preflight/native-actor-registry-v1/{scoped-repairs-v1,scoped-repairs-boundary-v2}. '
 'Full native adoption/multi-entry/default factory/PAPER/current full gates/review/verified merge/phase acceptance remain OPEN.')
inputs=('SAME unfinished PR134 source is progressing: P6 genuine native origin/held-risk/spec/plan→same TX1 is now observed PASS on26f2a784; scoped routing source93d17f3f0 keeps native custody in SysService and original Recon writer ports. '
 'UID ordinary Root131/Claude delivered read-surface integration is bac35a0049aee23fe1e9847a6f0a35f31f92315c with all11 conflict stages retained, six-file statics and32 imports GREEN, no native/default acceptance. '
 'Root E15 five actual model keys delivered98ae4a814 after first483PASS plus independent review; UID ordinary integration follows its owned merge. '
 'UID is implementing actual authenticated public-read startup independently of optional execution and original same-owner Admin binding, including nonblocking native authority status after concrete Root RLock dependency. '
 'No old2166 pass is promoted across new inputs. The actual default factory still needs complete native producers/routing/recovery; keyless PAPER native risk/CAS/cash/prepared/restart issuer and construction remain OPEN beyond existing finance/capture classes. '
 'One physical LIVE root with finite real scoped actors, original private binding/physical retirement, no global LIVE-slot gate on lawful PAPER/read, and all original mandatory facts remain required. '
 'Claude Store startup/config generation/same-owned PAPER Writer/native_paper producer APIs remain requested, not acknowledged/delivered; no private bypass. '
 'Next: bounded current source controls and actual consumed owner binding, then current integrated full/native acceptance and review.')
path=ROOT/'docs/HANDOFF.md';before=path.read_bytes();text=before.decode('utf-8');lines=text.splitlines(keepends=True);counts=[0,0]
for i,line in enumerate(lines):
 if line.startswith('- **P5 scoped Recon repair ownership CURRENT:**'):
  lines[i]='- **P5 scoped Recon repair ownership CURRENT:** '+scoped+'\n';counts[0]+=1
 elif line.startswith('| P5 scoped Recon repair ownership |'):
  lines[i]='| P5 scoped Recon repair ownership | P6 author / Root review / win-naji | '+scoped+' |\n';counts[0]+=1
 elif line.startswith('- **P5 E17 restored execution inputs CURRENT '):
  lines[i]='- **P5 E17 restored execution inputs CURRENT (UID factory / P6 native actor / Root review / Claude Store producers / win-naji):** '+inputs+'\n';counts[1]+=1
 elif line.startswith('| P5 E17 restored execution inputs |'):
  lines[i]='| P5 E17 restored execution inputs | UID factory / P6 native actor / Root review / Claude Store producers | '+inputs+' |\n';counts[1]+=1
assert counts==[2,2],counts
text=''.join(lines)
anchor='## Now (current entries only)\n\n';assert text.count(anchor)==1
handoff=('TO CLAUDE85437152: Root independently read actual train5r3-arm/28 and train5r-arm/72 canonical summaries in c85-train5r. '
 'Both strict GREEN/removed, but outer and inner head remain unknown and pack records have no retained source digest/inventory. '
 'Top-level .cache and .cache/integration contain no external identity receipt found in bounded inspection. '
 'Please link actual retained outer Source/Git/pack before-after evidence for these and train5-arm/14947, as already requested; '
 'counts and current ancestor/product-tree equality alone do not establish what native snapshot executed. '
 'No native pass is relabelled RED and no replay is ordered from this inspection; exact-source qualification remains unresolved before eight-head merge ACK. '
 'Current train5R3 full gate is still running; Root source review remains CLOSED0, not merge ACK. '
 'Current train6c native work also needs actual outer identity evidence; do not fabricate after-the-fact receipts or call unknown source current.')
text=text.replace(anchor,anchor+'- **ROOT to Claude exact native source bridge CURRENT:** '+handoff+'\n',1)
assert path.read_bytes()==before
path.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','diff','--check'],cwd=ROOT,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=ROOT,check=True)
subprocess.run(['git','commit','-m','docs: record real native order bridge and current integration frontiers'],cwd=ROOT,check=True)
subprocess.run(['git','push','origin','main'],cwd=ROOT,check=True)
head=git('rev-parse','HEAD');assert git('ls-remote','origin','refs/heads/main').split()[0]==head
print(head,flush=True)
