from pathlib import Path
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
GH = 'C:/Program Files/GitHub CLI/gh.exe'
expected = {92:'86e9487688acef9a0971248eebff12d4d32c67a7',94:'d9fc8891bd12afa33770f3064dc04b7898f9f210',95:'f858211e1cf17da2c456a489852e814e909d43f6',98:'0fa1a0376010f239d6c3ad34ea00f36fc51ffe84',100:'a097d0b1908c81581cbaa7d1a9d1de5cdf2d301c',101:'4e774f1f09df3e2fc91a1b7e45bceb6b578ca8b6',103:'c7684779f9ff075118847577c02f2283797588f3',104:'26af9660810b152638ee912667ece65af8559c3d',105:'0de330b93002711c3a5df0e41363f0a1fee9df76',107:'ee7fc9b949f2b9e062997fa334c3b904ae7c5ba1',108:'4c201973bb284def6eee61851c418a4ae2e44157',127:'7b1620f4a8977ecd02f40e65e33504976fa9cc60',130:'c20b0053de2330c00c3c17d6b870d33850fac953',141:'3b4e2213b8ada2f046c6a2dad0cf97ca29a4031b',146:'6abc1f5f01ddad1126f91f0841449abce8b5fb36'}
gated = '8b29963be962e7557c78dcead42bf28420b16feb'
carrier = '9b2e9134dce0fd1ff47894acda9e4066c22ca1f7'
def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT,text=True,encoding='utf-8').strip()
pulls = json.loads(subprocess.check_output([GH,'api','repos/prositesa/crypto/pulls?state=open&per_page=100'],cwd=ROOT,text=True,encoding='utf-8'))
found = {p['number']:p for p in pulls if p['number'] in expected}
assert set(found) == set(expected)
rows = []
for number,head in expected.items():
    p = found[number]
    assert p['head']['sha'] == head
    ancestry = {}
    for label,top in [('gated',gated),('carrier',carrier)]:
        test = subprocess.run(['git','merge-base','--is-ancestor',head,top],cwd=ROOT)
        assert test.returncode in (0,1)
        ancestry[label] = test.returncode == 0
    assert all(ancestry.values()), (number,ancestry)
    rows.append({'pr':number,'actual_github_head':head,'branch':p['head']['ref'],'state':p['state'],'draft':p['draft'],'contained_ancestry':ancestry,'merge_ack':False})
delta = git('diff','--name-only',gated,carrier).splitlines()
assert delta == ['tests/unit/service/test_native_risk_reads.py']
packet = {'status':'PREMERGE_HEAD_IDENTITY_QUALIFIED_ONLY','observed_utc':'2026-11-07 06:16 UTC','gated_snapshot':gated,'carrier':carrier,'carrier_delta':delta,'rows':rows,'merge_ack':False,'full_gate':'TRAIN6C terminal GREEN not yet available','native':'receipt-backed train6c-final-arm terminal exact-source result not yet available','limits':'Current actual GitHub head/ancestry check only; not a retrospective gate receipt or source acceptance. Full gates/native source bridge/integrated review/expected carrier merge still required. Superseded read draft closure only after full inclusion verified on merged main.'}
out = ROOT / '.cache/integration/ROOT_TRAIN6C_EXACT_PR_HEADS_20261107.json'
assert not out.exists()
out.write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8')
print(json.dumps(packet,indent=2))
