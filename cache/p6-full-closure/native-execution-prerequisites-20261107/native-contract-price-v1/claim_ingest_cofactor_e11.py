import hashlib
import json
from pathlib import Path
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-contract-price'
Q = Path(__file__).parent
lease = Q / 'ROOT_INGEST_COFACTOR.json'
assert hashlib.sha256(lease.read_bytes()).hexdigest() == '00c855605b4ab6bc9bcfbfddbe3d2f7aac8a0bd7b9e1da46606f178c2f24b433'
(Q / 'SOURCE_WIP_BEFORE_INGEST_CLAIM.patch').write_bytes(subprocess.run(['git','diff','--binary'],cwd=W,check=True,capture_output=True).stdout)
path = W / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
old = 'Exact5source/conditionalONEscalarSERIESbranch/NEWwholetest nodes only;'
assert text.count(old) == 1
text = text.replace(old, 'Exact5source/conditionalONEscalarSERIESbranch/NEWwholetest plus RELEASED ingest cofactor00c85560 (mainf8b5821ec): ONLY FrameIngest.__init__/handle originalKlinecase+finiteEOFrefs. Ephemeral SAMEevent/Receipt/frame/actualIngestSource try/finally, safe reentrance refusal, originaldecoder/ordering/errors unchanged. Existing scalar WIP is unqualified and preserved before this nodeclaim; no source/native acceptance. Normal sync27098 terminalLOCK_HELD, live existingholder/nooverride/mirrorsUNCONFIRMED. Exact owned nodes only;', 1)
oldrow = '| CLAIMED source-only from773, lease22daa538462cd5ac,'
assert text.count(oldrow) == 1
text = text.replace(oldrow, '| CLAIMED source-only WIP from773, lease22daa538462cd5ac plus exactingest00c85560 BEFOREcofactorcode,', 1)
path.write_text(text,encoding='utf-8',newline='')
for command in (['git','diff','--check'],['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: claim exact native kline reception cofactor before source'],['git','push']):
    subprocess.run(command,cwd=W,check=True)
print(json.dumps({'head':subprocess.run(['git','rev-parse','HEAD'],cwd=W,check=True,capture_output=True,text=True).stdout.strip(),'cofactor_sha256':hashlib.sha256(lease.read_bytes()).hexdigest()}))
