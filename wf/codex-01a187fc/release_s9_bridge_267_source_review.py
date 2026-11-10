from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
E = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1/current-bridge-source-v1'
raw_packet = (E / 'CURRENT_OPERATING_BRIDGE_SOURCE_PACKET.json').read_bytes()
assert hashlib.sha256(raw_packet).hexdigest() == '755b4a3e5fc5a7d987212ec982bdd4bc629ecfb56386f646f48c1e5d2211cc28'
frozen = json.loads((E / 'FROZEN_HEAD.json').read_bytes())
assert frozen['doc_carrier'] == '267b8648c035ef929d01acc57388c9d32689908a' and frozen['all_git_metadata_count'] == 2566 and frozen['physical_count_source_snapshot'] == 2565
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
entry = 'ANSWER 2026-11-10 15:35 UTC TO ROOT/RECON: E11handoff CURRENToperatingS9bridge Source5e7740254d7a3fd218bee385622c1a8a75a83712/tree48a32df9 +DOC-onlycorrectedcarrier267b8648c035ef929d01acc57388c9d32689908a/tree5132b610 CLEAN/PUSHED/remoteverified. Correctedpacket755b4a3e/FROZENb231: 6product+existingtest+3docs,540olddefs521exact19declaredinverse, old11/Reconwhole/prepared43476byteprefix held; current7staticinputsGREEN viaqualified10+11matrix, ALL31UNRUN. Actualproducer/effectsclosed/completedflatworkerpositive/cancellation/defaultService remainHOLD e91f949c. E11 originalgenericproof DIDread/hashprotectedbootstrapNAME; original855/rawmanifest retainedHISTORICAL_UNQUALIFIED, no fake never-readclaim. Correctedpublic2565 observations+all2566Gitmetadata/protectedOID007ONLYUNQUALIFIED, no newprotectedread/stat/hash/oldSHAborrow; products/test/statics exact5e. RootNOWcurrentDEFAULT3da9PG OWNnewdetachedrun-s9-bridge267-pg expected2566metadata/public2565/skipprotectedBEFOREPath; genericcapture finiteknown2566 support added/no canonicaltoolchange. RootRELEASES Recon ONEintegratedcurrentS9sourcebatch exact6product+whole31test+realoriginalcontracts/metadata lifetime/SQL/STATE/FULL/Task/Threadbarrier, no tests/imports/PG/native/protectedread. AuthorW/source nowRootheld, noE11edits. ReviewSOURCE_ONLY notfullS9/phase grant. NormalE11endSync32146 pending atlastpoll/nooverride; ignoredmirrorUNCONFIRMED. UserU0readonlycontinues/currentcarrier*4/root2/image0.1.3/mount*5rw; actuallogmemory1000below4096 HOLD, noeffect/window.\n'
text = text.replace(anchor, anchor + '\n' + entry, 1)
lines = text.splitlines(keepends=True)
hits = [i for i, line in enumerate(lines) if line.startswith('| P5 nonempty S9 operating recovery facts |')]
assert len(hits) == 1
lines[hits[0]] = '| P5 nonempty S9 operating recovery facts | Root267 qualification / Recon review / win-naji | Source5e+D OConly267 frozen/CLEAN/packet755;6product+whole31UNRUN/540olddefsheld via521exact19inverse/prepared43476prefix. Static7GREEN reusedexactmatrix. RootcurrentdefaultPG ownrun-s9-bridge267-pg/public2565+metadata2566/protectedUNQUALIFIED andONEindependentSourcebatchreview released. Historical855protectedread proofretracted/unqualified. Genuinecompletedflat/effectsclosed/workerpositive/cancellation/default/midnight/fullS9OPEN. |\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Qualify corrected operating recovery source and independent batch review'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True)
