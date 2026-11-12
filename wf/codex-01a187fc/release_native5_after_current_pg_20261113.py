from datetime import datetime, timezone
from pathlib import Path
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO'); p=R/'docs/HANDOFF.md'; raw=p.read_bytes(); t=raw.decode('utf-8')
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note=(f'ANSWER {stamp} TO ROOT/CLAUDE: CONDITIONAL ROOT RELEASE to final_train_prepare for ONE FIRST native5 diagnostic on exact49adb1e5ba89aaffc9e6b2fc0dc9151a8952e3a9/tree8463ddcd05309b4cb6eb4d772a0ad21fae0f9f2c. '
      'Activate ONLY after the currently running default PG92342 produces actual exit0 with all2581 public/2582 metadata before-after held and original tool3da9 held; this line is NOT a GREEN claim. '
      'Known frozen service94dd/test85c616 and four literal selectors/five casesdf44/d204, reviewed dedicated outerb9adc with capturef344/after_sha256 binding and original845 are mandatory. '
      'Agent records actual PG receipt SHA and final argv before launch; no second Root permission required after all predicates pass. '
      'Fresh label DIAG-MARKET-RETIRE5-49A-ARM-A/worktree run-market-retire5-49a-arm-a, original router-pytest A --diagnostic through845. '
      'Temporary exclusive trader-test .3 reservation is ONLY these synthetic task controls, original native lock/source/packing/physical retirement/CLEAN required; restore RouteB hold at terminal. '
      'Any failed predicate/nonzero PG means NO NATIVE RUN. No maintenance/image/SI9 role/RouterOS/.2/.4/.5 effect, no H/39/20/full-scope replay or phase acceptance. '
      'Shared PRIMARY source leases remain Claude; reviewed S0b/history cache candidates wait actual H/explicit transfer.')
anchor='## Now (current entries only)\n'; assert t.count(anchor)==1
t=t.replace(anchor,anchor+'\n'+note+'\n',1)
prefix='| P5 native PAPER protection producer |'; rows=[s for s in t.splitlines() if s.startswith(prefix)]; assert len(rows)==1
t=t.replace(rows[0],rows[0].replace('Actual current PG result then Root bounded native5 release;', 'Actual current PG result; conditional Root one-native5 release recorded (activate only GREEN/identity/pins, otherwise HOLD);'),1)
assert p.read_bytes()==raw; p.write_bytes(t.encode('utf-8'))
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
for args in (['diff','--check'],['add','--','docs/HANDOFF.md'],['commit','-m','Authorize one bounded native retirement check after current preflight'],['push','origin','main']):
    subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,check=True)
print(stamp)
