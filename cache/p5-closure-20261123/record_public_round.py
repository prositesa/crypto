"""Record the terminal three-fix Deribit result before the next integration."""
import json
from pathlib import Path
import subprocess

repo=Path(__file__).resolve().parents[2]/'.cache/market-data-recorder-20261124'
area=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/public-market-20261124')
result=json.loads((area/'DIAG-DATA-DERIBIT-REVIEW-B.summary.json').read_bytes())
assert result['head']=='694906c2922d86698eccf2f2708560635941b388' and result['verdict']=='GREEN'
assert result['steps']['pytest-B']['report']['outcomes']=={'passed':37}
path=repo/'docs/HANDOFF.md'
before=path.read_bytes()
text=before.decode()
old='Changed-sourceDIAG/reviewclosure/fullqualification pending; no new collector deployed.'
assert text.count(old)==1
text=text.replace(old,'Exact694906c292 changed-source Linux37/37GREEN (12.8s), clean/unchanged and bytearchive verified; source reviewclosure/finalcoherentqualification pending. No new collector deployed.')
old='Carrier'
assert path.read_bytes()==before
path.write_text(text,encoding='utf-8',newline='')
path=repo/'docs/spec/mistakes-ledger.md'
text=path.read_text(encoding='utf-8')
text+='\n\nDeribit review-fix terminal result: exact694906c292 DIAG-DATA-DERIBIT-REVIEW-B Linux37/37GREEN,12.8s/RSS73368KiB, no skips, sourceclean/unchanged; original independentOPEN3 retained. The actual run-stop lostACK/newrow, realWS missingdata/followingvalid and nested installedCLI parent-fsync controls all passed. The six-mode startup13GREEN and nativehistory78GREEN remain separate bounded evidence until final integrated gates/review/deploy.\n'
path.write_text(text,encoding='utf-8',newline='')
def git(*args):
    return subprocess.run(['git','-C',str(repo),*args],capture_output=True,text=True,check=True).stdout.strip()
assert git('rev-parse','HEAD')==result['head'] and set(git('diff','--name-only').splitlines())=={'docs/HANDOFF.md','docs/spec/mistakes-ledger.md'}
git('add','docs/HANDOFF.md','docs/spec/mistakes-ledger.md')
git('diff','--cached','--check')
git('commit','-m','docs: retain green causal controls for integrated options repairs')
git('push','origin','codex/market-data-recorder-20261124')
print(git('rev-parse','HEAD'))
