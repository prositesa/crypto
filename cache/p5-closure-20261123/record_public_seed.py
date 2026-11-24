"""Join the already measured plan to deployment without re-listing its provider inputs."""
from pathlib import Path
import subprocess

root=Path(__file__).resolve().parents[2]
repo=root/'.cache/market-data-recorder-20261124'
path=repo/'deploy/router/PUBLIC-HISTORY.md'
before=path.read_bytes()
text=before.decode()
marker='`list` measures the complete official S3 monthly'
assert text.count(marker)==1
note='''The official startup passes `--initial-plan /data/recorder/aggTrades-seed-plan.json`.
This immutable deployment seed is the already validated saved50 plan,632517 bytes,
SHA256 `112ec8c62d2436410a4711fe983d6c9ae66fcbd7a488473cb2f226265009f2c5`.
Only when the working plan is absent does the worker validate/reclassify the seed
offline and durably adopt it. An existing working plan always wins; a missing or
invalid explicitly configured seed refuses instead of silently re-listing50 symbols.
The seed stays unchanged. The evolving working plan under `manifests/public-history`
is never a source-managed deploy file, so a later deployment cannot roll it back.

The deploy self-check is metadata-only and works outside the heavy window:

```sh
python -I /data/recorder/public_market_history.py check-plan \\
  --inventory /data/recorder/market-symbols.json \\
  --initial-plan /data/recorder/aggTrades-seed-plan.json
```

It validates the existing plan schema/pinned inventory, makes no provider request,
and creates no archive state or lock. Normal history resumes the working plan and
performs a fresh listing only under the existing completed-plan/24-hour policy.

'''
assert path.read_bytes()==before
path.write_text(text.replace(marker,note+marker),encoding='utf-8',newline='')
path=repo/'docs/HANDOFF.md'
before=path.read_bytes()
text=before.decode()
marker='## Open work board'
note='- **PUBLIC-PLAN-SEED-NO-RELIST-20261124 (Root design):** actual validated50plan alreadyexists canonically (632517bytes/SHA112ec8c6,3408ZIPs306048977828bytes). Newrouter has no workingpublic-historyplan, so the default firststart would repeat the providerlisting. Wire an immutable deployseed to OPTIONAL --initial-plan; validate/adopt onlyifworkingplanmissing, neveroverwriteruntimeplan, explicitbad/missingseedrefuses. check-plan is readonly metadata/noHTTP/noheavywindow. Launcherarchiveflagand4causal controls added; officialpayloadnow8files inclseed. Root1581 changed-caseDIAG2GREEN preserved; sharedprocesshelper6080 cheapPGGREEN/strict5 andcoherentDIAGpending thisseedsource. Finalcoherentqualification/review remainsOPEN.\n\n'
assert note not in text and path.read_bytes()==before
text=text.replace(marker,note+marker)
path.write_text(text,encoding='utf-8',newline='')
path=repo/'docs/spec/mistakes-ledger.md'
text=path.read_text(encoding='utf-8')
text+='\n\n### A validated local archive plan still needs an explicit first-start seed (Root,2026-11-24)\n\nBefore deployment, actual CLI inspection found that an empty router workingstate would invoke build_plan again even though the complete measured50 listing and offline reclassification were already retained. No repeat listing was performed. The saved632517-byte plan is now a separate immutable source-managed seed. An optional --initial-plan validates and adopts it only on FileNotFound of the working plan; an existing working plan ignores the seed, and a bad/missing explicitly configured seed fails before publication rather than generating new HTTP requests. The mutable runtime plan is not a deployentry. A readonly check-plan command validates schema/inventory without providerI/O, nightwork, statecreation or locks. Causal controls require zero HTTP on bootstrap/restart, preserved rawseedbytes, refusal-beforepublish on invalidseed, and daytime readonlycheck. Startup passes the exactseedpath, and its existing realprocess fixture remains independently leased to the processhelperauthor. Current4-legwholequalification remainsOPEN. The changed static-boundary cases1581 separatelypassed2/2 and are archived; no syntheticwholeGREEN.\n'
path.write_text(text,encoding='utf-8',newline='')
def git(*args):
    return subprocess.run(['git','-C',str(repo),*args],capture_output=True,text=True,check=True).stdout.strip()
git('add','scripts/public_market_history.py','tests/unit/scaffold/test_public_market_history.py','deploy/router/start-public-market.sh','deploy/router/PUBLIC-HISTORY.md','docs/HANDOFF.md','docs/spec/mistakes-ledger.md')
git('diff','--cached','--check')
git('commit','-m','feat(data): seed measured archive plan without duplicate listing')
git('push','origin','codex/market-data-recorder-20261124')
print(git('rev-parse','HEAD'))
