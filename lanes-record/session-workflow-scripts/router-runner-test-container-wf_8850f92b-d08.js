export const meta = {
  name: 'router-runner-test-container',
  description: 'Point the router test runner at the new trader-test container (no jail), guard against trader-vps, run the spot list and scaffold there',
  phases: [{ title: 'Retarget', detail: 'runner targets trader-test, real runs on the router' }],
}
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const r = await agent(`You work for Claude session 85437152 (machine win-naji). Spend the quota carefully.
CONTEXT: PR #50 (branch claude/router-test-runner, head e4986e094 or newer) adds 'scripts/linux_gate.py router-pytest' and 'router-gate' that run
test legs natively on the router. Its first runs ran inside the product container trader-vps (trader@172.31.0.2) with a protective user-namespace
jail; that jail made root-owned paths appear as uid 65534, so ~370 vault tests failed (VaultPermissionError). The user has now created a SEPARATE
throwaway test container on the router: trader-test, SSH trader@172.31.0.3 (same image as trader-vps, same key in the Windows ssh-agent; host key
already in known_hosts), aarch64, 16 cores, Python 3.14.8 at /usr/local/bin/python3.14, uid 1000 trader, its own empty /data (NVMe, owned by trader),
memory-max 6 GiB, NO product data. SSH only with C:/Windows/System32/OpenSSH/ssh.exe and scp.exe.
TASK, in your own isolated worktree on branch claude/router-test-runner (fetch; 'git checkout -B work origin/claude/router-test-runner'; ordinary
merges; push with 'git push origin HEAD:claude/router-test-runner'; never rebase/force-push):
1. Make the runner target the test container: host trader@172.31.0.3 by default (a separate 'test_host' setting, override in
   .cache/sync-router/manifest.json if you add it there, else a constant); NEVER the product container: refuse any target whose hostname is not
   trader-test or where /data/tape, /data/archive or /data/recorder exist (check over SSH before every run).
2. Drop the user-namespace jail for this target (the container holds no product data); keep nice, the lock, the cached venv, the snapshot rules and the
   always-cleanup. Keep the strict judging. Update the unit tests (fake runner) for the new target and the refusal.
3. Run the touched tests on Linux Docker leg A and B ('C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A|B -- tests/unit/scaffold/test_linux_gate.py tests/unit/scaffold/test_linux_gate_router.py'), ruff/format/mypy (Windows ${MAIN}/.venv/Scripts/python.exe). Push.
4. REAL RUNS on trader-test: 'router-pytest --leg B --label spot-tc -- <the ARM64_SPOT_TESTS files>' and then 'router-pytest --leg B --label scaffold-tc -- tests/unit/scaffold'.
   Report counts and every failure with its cause. If a failure is caused by the environment (missing git, the UID peer broker needing root, network),
   describe it exactly and, if it is fixable in the runner without weakening any test, fix it and rerun once.
Never create any file/dir named .git or a repo copy under ${MAIN}/.cache. Do not edit docs/HANDOFF.md. No secret in any file or log. Commit messages end
with: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. Report briefly: head, what changed, test counts per run, remaining failures and causes.`,
  { label: 'runner:retarget', phase: 'Retarget', schema: { type: 'object', properties: { status: { type: 'string' }, head_sha: { type: 'string' }, changes: { type: 'array', items: { type: 'string' } }, runs: { type: 'array', items: { type: 'string' } }, failures: { type: 'array', items: { type: 'string' } } }, required: ['status', 'head_sha', 'runs'] }, isolation: 'worktree' })
return r
