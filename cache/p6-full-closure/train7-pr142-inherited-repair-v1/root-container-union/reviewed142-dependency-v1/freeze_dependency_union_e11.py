from pathlib import Path
from datetime import UTC, datetime
import hashlib
import json
import subprocess

r = Path('C:/Users/NSDAA/CRYPTO')
w = r / '.claude/worktrees/p6-image-input-identity'
q = r / '.cache/p6-full-closure/train7-pr142-inherited-repair-v1/root-container-union/reviewed142-dependency-v1'
claim = 'c1dc0d779847b4c3aabf4f1f0048807f61ace5b5'
supplier = '597c6f19d3315420134a96bffdcdb6caf6ebeeb4'


def git(*args: str) -> str:
    return subprocess.check_output(['git', '-C', str(w), *args], encoding='utf-8').strip()


assert git('rev-parse', 'HEAD') == claim
assert git('rev-parse', 'MERGE_HEAD') == supplier
assert not git('diff', '--name-only', '--diff-filter=U')
proof_path = q / 'STAGED_SOURCE_INPUT_UNION_PROOF_E11.json'
assert hashlib.sha256(proof_path.read_bytes()).hexdigest() == '216ce8daa6a89de1fe54cb311135456382d8e04dac4ba05e64255607a271f2a4'
status = ('Ordinary reviewed142dependency MERGED on SAME136 from supplier597c6f19d (executedc7dc40PASS/RootorderingbatchCLOSED0) afterpremergeclaimc1dc0d779/canonical4949. ONLY expectedAGENTS/HF conflicts, ALL3stages archived; canonical60/61/62 exact+3oldbranchfixturelessons retainedunnumbered, allboardkeys+uniqueClaude01:20/ownclaim/142resultNow preserved. EXACT2468trackedpathsa2, knownbootstrap.example rename retainedbyteexact; stageddelta8=2product+4testfixture+2metadata only, sixsource/testfiles byteexactreviewedsupplier, ALLothernonmetadatafiles exacta2. Inputproof216ce8: entire40testmodule/package/fixture importclosure476BLOBS EXACThexecutedSupplier; all21closedSOURCE_FILES/actualmanifest/context/safeboxbuilders and originaldeploytestmodules exacta2. Reuse385 asRootqualified382oldPASS+3failed-onlyPASS composition, old73PASS/5FAIL retainedRED, actual4+40 withinownsourcequalification; affectedphysicalcontrols in40, no blanketreplay/wholeunionnativeclaim. H1-H5 input/callee8f8bc retainedsourceonly; no1325nativepass. Currentcleanfreeze/defaultPG/printedallownerscope and relevantarchitecture NEXT beforeClaudecandidate; no source/performance edit/ARMSTOP500/fullphase/mergeACK. No tests inproductcontainer/router mutations. NormalSync41106 LOCK_HELD retained/no duplicate/override.')
p = w / 'docs/HANDOFF.md'
text = p.read_text(encoding='utf-8')
out = []
counts = [0, 0]
for line in text.splitlines(keepends=True):
    if line.startswith('- **TRAIN7 PR136 reviewed142 dependency integration CURRENT:**'):
        out.append('- **TRAIN7 PR136 reviewed142 dependency integration CURRENT:** ' + status + '\n')
        counts[0] += 1
    elif line.startswith('| TRAIN7 PR136 container context union repair |'):
        out.append('| TRAIN7 PR136 container context union repair | Root/E11 /root/e11_takeover / win-naji / SAME136 | ' + status + ' |\n')
        counts[1] += 1
    else:
        out.append(line)
assert counts == [1, 1]
p.write_text(''.join(out), encoding='utf-8', newline='')
subprocess.run(['git', '-C', str(w), 'add', '--', 'docs/HANDOFF.md'], check=True)
subprocess.run(['git', '-C', str(w), 'commit', '-m', 'Merge reviewed PR142 account repairs into image context dependency'], check=True)
head = git('rev-parse', 'HEAD')
parents = git('rev-list', '--parents', '-n', '1', 'HEAD').split()
assert parents == [head, claim, supplier], parents
assert not git('status', '--porcelain')
packet = {'status': 'CLEAN_ORDINARY_DEPENDENCY_MERGE_SOURCE_FROZEN_CURRENT_PREP_OPEN', 'utc': datetime.now(UTC).isoformat(), 'head': head, 'parents': parents[1:], 'base_a2': 'a2a542c5199de14817a23c66b44c251c95f80b7f', 'supplier142': supplier, 'source_input_proof': str(proof_path), 'source_input_proof_sha256': hashlib.sha256(proof_path.read_bytes()).hexdigest(), 'metadata_resolution': str(q / 'METADATA_CONFLICT_RESOLUTION_E11.json'), 'tests_after_merge': 'UNRUN; currentdefaultPG and relevantarchitecture NEXT under Rootcoordination; qualified sourcecomponent evidence reused only', 'phase_arm_default500_full_mergeACK': 'OPEN/NOT_GIVEN'}
path = q / 'MERGED_SOURCE_FREEZE_E11.json'
path.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
subprocess.run(['git', '-C', str(w), 'push', 'origin', 'HEAD:refs/heads/codex/p6-image-input-identity'], check=True)
print(json.dumps({'head': head, 'freeze_sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'parents': parents[1:]}, indent=2))
