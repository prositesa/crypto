from pathlib import Path
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-paper-market-quantity';GH='C:/Program Files/GitHub CLI/gh.exe'
branch='codex/p5-paper-market-quantity';source='33665fa458f0ee1a6119cadfe46a7111cc35d04c'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()==source
existing=json.loads(subprocess.check_output([GH,'pr','list','--repo','prositesa/crypto','--head',branch,'--state','all','--json','number,url'],cwd=R));assert not existing
body=R/'.cache/integration/market-quantity-pr-body.md'
body.write_text('''VenueProfile could express only LOT_SIZE, so the matching core lost a separate MARKET_LOT_SIZE limit. A captured BTC profile has a general maximum of 1,000 and a market maximum of 120; clamping the shared maximum would also reject a valid LIMIT quantity of 121.

Add a complete optional set of explicit market quantity facts and apply them to MARKET requests alongside the unchanged general LOT checks. LIMIT behavior and existing legacy profile JSON bytes remain unchanged. No quantity is clipped and no financial default is introduced. The native profile producer must supply all three supported positive observations; unavailable or unsupported facts remain held.

Validation: whole-module inverse proofs and all original test bodies preserved; Ruff, formatting and strict mypy pass for four modules. Fifteen new pure model/matching tests pass in the Windows development environment (0.37s), including both legacy JSON fingerprints, separate MARKET/LIMIT bounds and rejection before order/money effects. These are host diagnostics; the current default pre-gate, Linux/ARM checks, producer consumption and integrated review remain pending. This draft is not phase acceptance.
''',encoding='utf-8')
subprocess.run([GH,'pr','create','--repo','prositesa/crypto','--base','main','--head',branch,'--draft','--title','Fix distinct MARKET quantity limits without clamping LIMIT orders','--body-file',str(body)],cwd=W,check=True)
