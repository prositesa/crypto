from pathlib import Path
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-live-runtime-inputs';GH='C:/Program Files/GitHub CLI/gh.exe'
branch='codex/p5-live-runtime-inputs';expected='d58fb5e26e4354897e99c60aeb771bc3b87f5742'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()==expected
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
existing=json.loads(subprocess.check_output([GH,'pr','list','--repo','prositesa/crypto','--state','all','--head',branch,'--json','number,url'],cwd=R))
assert not existing,existing
body=R/'.cache/integration/root-system-consumer-pr-body.md'
body.write_text('''Native startup could start reconciliation sources without resuming every sealed SYSTEM actor. It also constructed an Engine with a fresh journal facade instead of the same journal captured by its native OMS.

Bind SYSTEM to the original OMS journal and await each original actor recovery before starting any source or VenueStart. Retain the existing shielded startup task, reject replaced recovery methods, and recheck actor ownership and lifetime after awaits. The original recovery algorithm and its no-resend behavior are unchanged.

This continues the existing E17 consumer branch, with ordinary development dependencies on PR156 and PR157. It is a draft: complete default registry/account/scope/PAPER composition and phase acceptance remain open.

Validation:
- Ruff, formatting and strict mypy pass for both changed modules; original product module inverse and all existing test code AST are qualified.
- Two new native binding/order cases are prepared with real Engine/OMS/Writer owners and an explicitly refused venue startup. Current pre-gate and native execution are pending; no pass is claimed yet.
- Existing SYSTEM 1,332-case and E17 ten-case receipts are retained for their original scopes. Cancellation, replaced-call and held-debt controls, current integrated gates/review, ARM and release/deployment remain open.
''',encoding='utf-8')
subprocess.run([GH,'pr','create','--repo','prositesa/crypto','--base','main','--head',branch,'--draft','--title','P5: recover sealed native SYSTEM actors before sources start','--body-file',str(body)],cwd=W,check=True)
