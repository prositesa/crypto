from pathlib import Path
import difflib
import hashlib
import json
import re
import sys
sys.stdout.reconfigure(encoding='utf-8')

root = Path('C:/Users/NSDAA/CRYPTO')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
base = root/'.cache/continuation-20261024/linux-runtime-reconciliation'
claim = json.loads((base/'reference-claims/receipt.json').read_text())
out = base/'reference-candidate-v2'
assert not out.exists()
out.mkdir()
originals = out/'originals'
candidates = out/'candidate'
records = []
patches = []
common = ('> **Current runtime placement (user amendment, 2026-10-15; reaffirmed 2026-10-25):** '
          'the complete product runs on Linux in the CCR2116 router containers; the laptop is '
          'for development, builds, Linux tests, synchronization and browser access only. '
          'Windows stores, process controls, logon and laptop uptime are not product requirements. '
          'See [rules precedence](spec/RULES-PRECEDENCE.md) and [current architecture](ARCHITECTURE.md). '
          'Original dated platform measurements and answers remain historical references; they '
          'do not establish Linux implementation or deployment. The actual legacy CLI vault '
          'dependency is tracked as OPEN in HANDOFF until the Linux replacement passes.\n\n')
history = ('> **Historical platform research:** Windows-specific findings and commands below '
           'describe the original 2026-10-08/09 investigation. They are not current runtime or '
           'deployment instructions, and their probe results are not Linux evidence. All product '
           'runtime belongs on Linux in the CCR2116 router containers; the laptop is a development, '
           'test, sync and browser client. [Rules precedence](../spec/RULES-PRECEDENCE.md) and '
           '[current architecture](../ARCHITECTURE.md) govern current platform work. This '
           'annotation makes no new claim about provider capabilities or completed deployment.\n\n')

maps = {
 'docs/README.md': [
  ("An autonomous trading, research, execution and learning desktop on the user's own Windows 11 laptop, no VPS (UD-04).", "An autonomous trading, research, execution and learning platform on Linux in the user's CCR2116 router containers. The Windows/no-VPS placement in the original UD-04 is superseded by the Linux/router amendment."),
  ('Install on Windows 11 and run the 10-step wizard', 'Deploy on the Linux router containers and run the 10-step wizard'),
  ("After RUN: autonomous, on the user's PC", "After RUN: autonomous, on the Linux router"),
  ('Windows recovery', 'Linux service and router recovery'),
  ('running on a laptop (power, lid, time, health checks)', 'running on the Linux router (service lifecycle, time, health checks)'),
  ('Load exchange keys from Credential Manager into `core` memory only', 'Load exchange keys through the encrypted Linux CORE vault into `core` memory only until the accepted SI9 custody migration (Q-SI3-1/A3)'),
  ('Windows Job Object kill of the provider process tree with a sleeping stub tool', 'Linux IMAGE/supervisor termination of the provider process tree with a sleeping stub tool; prove no surviving children before releasing the slot'),
 ],
 'docs/AI_AGENT.md': [
  ('overruns end in a Job Object kill (PRV-06)', 'overruns require termination through the Linux IMAGE/supervisor lifecycle (PRV-06), including confirmed process-tree closure'),
 ],
 'docs/AI_PROVIDERS.md': [
  ('(Job Object, wall-clock limit, tree kill)', '(Linux IMAGE/supervisor lifecycle, wall-clock limit, confirmed tree termination)'),
  ('no native-Windows sandbox, so tool removal is the boundary [V RT CLI-11]', 'the original native-Windows sandbox observation [V RT CLI-11] is historical; current Linux execution requires the reviewed IMAGE boundary as well as tool restrictions'),
  ('`-c` precedence and the Windows default store are R, SC-RV-16', '`-c` precedence remains R, SC-RV-16; the Windows-default-store question is historical and does not select a Linux credential backend'),
  ('a laptop asleep longer may drop to NEEDS_LOGIN', 'a runtime host or provider session unavailable longer may drop to NEEDS_LOGIN'),
  ('| Provider | Windows [V] | Readable by the app |', '| Provider | Historical quota windows [V] | Readable by the app |'),
  ('the slot is free when the Job Object exit is observed', 'the slot is free only when the Linux supervisor confirms that the owned process tree has exited'),
  ('The kill depends on Job Object semantics on native Windows [R PRB-06].', 'The kill requires native Linux process-tree and resource-limit evidence [R PRB-06]; old Job Object observations do not prove it.'),
  ('Job Object kill semantics (also for preemption, AP-38)', 'Linux supervisor process-tree termination semantics (also for preemption, AP-38)'),
  ('Personal use: one user, one PC, own accounts', 'Personal use: one user, the Linux router deployment, own accounts'),
 ],
 'docs/EXECUTION.md': [
  ('Task Scheduler restarts', 'Linux service-supervisor restarts'),
  ('Task Scheduler restart', 'Linux service-supervisor restart'),
  ('W1 with sleep, lid close, Windows restart or logoff | PC stops | until resume or the next logon; unbounded if nobody logs on (no auto-logon, GL 1.9)', 'W1 with router/container shutdown, reboot or service outage | product runtime stops | until the Linux runtime and required dependencies recover; no laptop logon is involved'),
  ('so a laptop that just woke is not swept while `core` runs its own resume protocol', 'so a recovering Linux runtime is not swept while `core` runs its own recovery protocol'),
  ('`ctl watch` can start `core --emergency STOP` from Task Scheduler under `InteractiveToken` with keys from Credential Manager', '`ctl watch` must be able to start `core --emergency STOP` through the Linux service supervisor with the authorized Linux vault/key intake'),
 ],
 'docs/RECONCILIATION.md': [
  ('where a private key lives in a DPAPI file, that file\'s path', 'where a private key lives in the encrypted Linux vault, that vault\'s configured path'),
  ('Task Scheduler restarts `core` (`runtime.restart.*`); mutex and lock file allow one instance', 'the Linux service supervisor restarts `core` (`runtime.restart.*`); the native single-writer lock allows one instance'),
  ('### 8.2 Reboot, Windows Update, logoff', '### 8.2 Linux router/container reboot and service interruption'),
  ('Nothing runs until logon (no auto-logon by default, RT-D12); only exchange-side protection acts. At logon 8.1 runs.', 'During the product-runtime outage only exchange-side protection acts. Linux service startup invokes 8.1 after a router/container restart without waiting for laptop logon; its current authorization and entry-gate rules still apply.'),
  ('8.1 at logon; gap classified', '8.1 at Linux service startup; gap classified'),
  ('the Windows Update restart; the PC wakes from sleep after the order was accepted', 'a router/container restart; the Linux runtime recovers after the order was accepted'),
  ('Killing the CLI process tree on native Windows leaves no orphan; emergency-boot task works under `InteractiveToken` with Credential Manager (RV-18)', 'Killing the CLI process tree through the native Linux IMAGE/supervisor leaves no orphan; the Linux emergency-service path works with its authorized vault/key intake (RV-18). Historical Windows observations do not discharge this Linux requirement'),
  ('the AdminApi secret sits in the Credential Manager store', 'the AdminApi secret sits in the encrypted Linux vault'),
 ],
 'docs/RISK_PORTFOLIO.md': [],
 'docs/MARKET_INTELLIGENCE.md': [
  ('under Python asyncio on this laptop are RV', 'under Python asyncio on the deployed Linux router runtime are RV'),
  ('for N_A + Held on this laptop.', 'for N_A + Held on the deployed Linux router runtime.'),
  ('25 monitored and 5 active symbols fit this laptop.', '25 monitored and 5 active symbols fit the original measured development laptop (historical, not a Linux-runtime capacity claim).'),
  ('its fit on this laptop is unmeasured', 'its fit on the deployed Linux router runtime is unmeasured'),
 ],
 'docs/TOOLS.md': [
  ('The context an 8 GiB laptop GPU can hold is small:', 'Historical development-hardware comparison only, not a runtime placement or capacity claim: the context an 8 GiB laptop GPU can hold is small:'),
  ('whether 8,000 to 12,000 tokens stay fully on the GPU of this laptop', 'whether 8,000 to 12,000 tokens stayed fully on the original development-laptop GPU (historical); Linux runtime capacity requires its own evidence'),
 ],
 'docs/research/binance.md': [],
 'docs/research/providers.md': [],
 'docs/research/runtime.md': [],
 'docs/spec/ai-native-spec.md': [
  ('The first deployment target is Windows / Linux desktop with Docker Desktop or native runtime.', 'The deployment target is Linux in the user\'s MikroTik CCR2116 router containers. All product runtime, including core, risk, execution, storage, portal and brain coordination, belongs there; the laptop is used only for development, builds, Linux tests, synchronization and browser access. Docker Desktop is development tooling and is not the product runtime. This target does not assert that the full deployment is already complete.'),
 ],
 'docs/spec/user-decisions.md': [
  ('| UD-01 | The user flow to support: install on Windows,', '| UD-01 | Current platform amendment: deploy on Linux in the CCR2116 router containers. The original 2026-10-08 Windows-install wording is superseded; the retained flow is to'),
  ('| UD-04 | Runs on the user\'s own Windows PC; no VPS (spec §2, §22). Docker Desktop is installed (29.8.1) and may be used; native runtime is also allowed |', '| UD-04 | SUPERSEDED for runtime placement by the user\'s 2026-10-15 amendment: all product runtime is Linux in the CCR2116 router containers (a private VPS); the laptop is development/test/sync/browser only. Original Windows/no-VPS choice and local Docker observation are historical, not current deployment permission |'),
 ]
}

for name in claim['root_paths']:
    p = tree/name
    raw = p.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == claim['preimages'][name]
    old = raw.decode('utf-8')
    new = old
    changes = []
    if name.endswith('contracts.py'):
        a = 'AR-B-01: only the admin package may reach the Credential Manager'
        b = 'AR-B-01: credential backends stay within the admin package'
        assert new.count(a) == 1
        new = new.replace(a, b)
        changes.append({'before': a, 'after': b, 'count': 1})
    else:
        for a, b in maps[name]:
            n = new.count(a)
            assert n, (name, a)
            new = new.replace(a, b)
            changes.append({'before': a, 'after': b, 'count': n})
        # Current platform-sensitive risk statements remain conditional on Linux custody
        # permissions; no isolation level or new authorization policy is introduced.
        if name not in ('docs/spec/user-decisions.md', 'docs/spec/ai-native-spec.md') and not name.startswith('docs/research/'):
            for a, b in [
                ("the user's Windows account", 'a Linux identity with CORE-vault/admin permissions'),
                ('your Windows account', 'a Linux identity with CORE-vault/admin permissions'),
                ('the same Windows account', 'the same authorized Linux runtime identity'),
                ('the PC is offline', 'the Linux product runtime is offline'),
                ('the PC is off', 'the Linux product runtime is down'),
                ('the PC runs', 'the Linux product runtime runs'),
                ('`core`, the PC and the network run', '`core`, the Linux router runtime and the network run'),
            ]:
                n = new.count(a)
                if n:
                    new = new.replace(a, b)
                    changes.append({'before': a, 'after': b, 'count': n})
        if name == 'docs/README.md':
            lines = new.splitlines()
            for i, line in enumerate(lines):
                if line.startswith('| RD-L-05 |'):
                    lines[i] = ('| RD-L-05 | Linux runtime continuity | Router power, container/service failure or network loss can stop product decisions and management; laptop sleep, logoff and shutdown must not stop the product. During a complete runtime outage only exchange-side protection and human exchange access remain; a resting entry may fill before a stop exists, and silence is never evidence of health. | Linux supervised restart and protect-first recovery: mark cached state STALE, resync clock, reconnect streams, full REST reconciliation, verify protection and provider readiness before reopening the entry gate. Current authorization follows RULES-PRECEDENCE and P5, not the old laptop-logon rule. Notification delivery follows the Linux deployment/required-email amendment; historical off-PC-alert wording is superseded. These are requirements, not completed-deployment evidence. | GL 1.9, DP, current Linux amendments |')
                    changes.append({'row': 'RD-L-05', 'before': line, 'after': lines[i]})
                elif line.startswith('| RD-L-11 |'):
                    lines[i] = line.replace('| This PC (machine facts 2026-10-08/09) |', '| Historical development PC (machine facts 2026-10-08/09; not the runtime host) |')
            new = '\n'.join(lines)+'\n'
        # Keep dated quoted answers, vendor research and financial decisions as records.
        # Their platform validity is expressly bounded at the point of entry.
        banner = history if name.startswith('docs/research/') else common
        if name.startswith('docs/spec/'):
            banner = banner.replace('(spec/RULES-PRECEDENCE.md)', '(RULES-PRECEDENCE.md)').replace('(ARCHITECTURE.md)', '(../ARCHITECTURE.md)')
        if name == 'docs/spec/user-decisions.md':
            banner += ('> UD-01/UD-04 now show the later platform amendment. The dated machine inventory '
                       'and original answer records below describe development hardware only. Current '
                       'product decisions always follow master-prompt and RULES-PRECEDENCE.\n\n')
        first = new.index('\n')+1
        new = new[:first]+'\n'+banner+new[first:]
    assert new != old
    for parent, body in ((originals, raw), (candidates, new.encode('utf-8'))):
        dest = parent/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
    patches.append(''.join(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True), fromfile='a/'+name, tofile='b/'+name)))
    records.append({'path': name, 'before_sha256': hashlib.sha256(raw).hexdigest(), 'after_sha256': hashlib.sha256(new.encode()).hexdigest(), 'changes': changes})

patch = ''.join(patches)
(out/'changes.patch').write_text(patch, encoding='utf-8', newline='\n')
receipt = {'status': 'CACHE_ONLY_CANDIDATE_ROOT_REVIEW_AND_SUCCESSFUL_CLAIM_SYNC_REQUIRED', 'records': records, 'patch_sha256': hashlib.sha256(patch.encode()).hexdigest(), 'source_imports_or_tests': 0, 'preserved': 'No financial defaults, risk limits, authorization decisions or actual import-contract semantics changed; original source bytes are saved. Whole-file diff must be reviewed before application.'}
(out/'proposal.json').write_text(json.dumps(receipt, indent=2, ensure_ascii=False), encoding='utf-8', newline='\n')
print(json.dumps({'paths': len(records), 'patch_lines': len(patch.splitlines()), 'proposal_sha256': hashlib.sha256((out/'proposal.json').read_bytes()).hexdigest(), 'patch_sha256': receipt['patch_sha256']}, indent=2))
