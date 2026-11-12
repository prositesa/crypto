export const meta = {
  name: 'router-test-runner',
  description: 'Build the native arm64 test runner on the router (linux_gate.py), review it, fix, then a real smoke run',
  phases: [
    { title: 'Build', detail: 'router runner in scripts/linux_gate.py with tests' },
    { title: 'Review', detail: 'one combined review (safety + mutants)' },
    { title: 'Smoke', detail: 'fixes and a real run on the router' },
  ],
}
const MAIN = 'C:/Users/NSDAA/CRYPTO'
const RULES = `
You work for Claude session 85437152 (machine win-naji). The user decided on 2026-10-29 (docs/spec/readme-answers.md, section "Tests on the router
itself, never emulated"): no emulated arm64 tests on the laptop ever; target-hardware test runs for every phase run directly on the router. Read that
section first. Spend the quota carefully: read only what you need.
Router facts (read 2026-10-29): SSH trader@172.31.0.2 from this laptop ONLY with the Windows OpenSSH build C:/Windows/System32/OpenSSH/ssh.exe and scp.exe
(the key is in the Windows ssh-agent; Git Bash's ssh cannot use it; never copy, print or move the key; see scripts/sync_state.py openssh_tool and
AGENTS.md section 3). Container trader-vps: aarch64, 14 cores, 16 GiB, Debian 13, /usr/local/bin/python3.14 = Python 3.14.8 with pip 26.2.1, internet
to PyPI works, uid 1000 trader, /data on NVMe (687 GB free) owned by trader. Product data dirs that must NEVER be touched: /data/tape, /data/archive,
/data/recorder, /data/ollama, /data/selftest.
Rules: work only in your own isolated worktree; ordinary merges; never rebase/force-push. Never create any file/dir named .git or a repo copy under
${MAIN}/.cache. docs/HANDOFF.md and readme-answers: do not edit. No secret in any file, log, commit or command line. Commit messages end with:
Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. Linux Docker legs: 'C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg A|B -- <paths>'.
Windows: ${MAIN}/.venv/Scripts/python.exe for ruff/format/mypy --strict. Report briefly.
`
const IMPL = { type: 'object', properties: { status: { type: 'string' }, branch: { type: 'string' }, head_sha: { type: 'string' }, pr: { type: 'string' }, built: { type: 'array', items: { type: 'string' } }, checks: { type: 'string' }, left: { type: 'array', items: { type: 'string' } } }, required: ['status', 'branch', 'head_sha', 'checks'] }
const REVIEW = { type: 'object', properties: { verdict: { type: 'string' }, killed: { type: 'number' }, survived: { type: 'number' }, findings: { type: 'array', items: { type: 'object', properties: { severity: { type: 'string' }, file: { type: 'string' }, problem: { type: 'string' }, evidence: { type: 'string' }, fix: { type: 'string' } }, required: ['severity', 'problem', 'fix'] } } }, required: ['verdict', 'findings'] }

phase('Build')
const impl = await agent(`${RULES}
TASK: create branch claude/router-test-runner from origin/main, push, open a DRAFT PR into main with 'C:/Program Files/GitHub CLI/gh.exe pr create --repo
prositesa/crypto --draft ...' (body ends with: 🤖 Generated with [Claude Code](https://claude.com/claude-code)). In scripts/linux_gate.py add the router target:
1. 'linux_gate.py router-pytest --leg A|B [--label L] -- <pytest args>': build the SAME source snapshot the Docker legs use (reuse the existing snapshot
   code: tracked files only, nothing git-ignored, no .env or secret-named file), pack it, copy it with Windows scp to /data/test-runs/<safe-label>-<utc>/,
   run the leg there with the SAME pytest arguments, environment, report plugin and strict judging the Docker leg uses (A and B must differ exactly the way
   the Docker legs differ), as uid 1000 trader, with nice -n 10, then copy the JSON report back, judge it with the existing strict rules (any failure,
   error or unapproved skip is RED; PASSED_FLOOR), print the same LINUX-GATE-RESULT style line, and remove the run directory on success AND failure.
2. A cached venv per lock: /data/test-venv/<sha256 of requirements.lock + requirements-dev.lock>/ made with /usr/local/bin/python3.14 -m venv and
   'pip install --require-hashes' from those locks (check their format; if the arm64 lock differs, use what scripts/lock.py resolves for arm64); reuse it
   when it exists and its marker file matches; build it atomically (temp dir + rename) so a cut run never leaves a half venv in use.
3. One run at a time on the router: a lock file under /data/test-runs with stale-lock detection; refuse a second run clearly.
4. Replace the emulated arm64 spot step in 'gate': the arm64 part of the gate now runs ARM64_SPOT_TESTS (and anything else that step did) natively through
   the router runner; nothing in linux_gate.py may start an emulated arm64 container any more (remove or refuse that path; keep the amd64 Docker legs as
   they are). Also add 'router-gate' that runs both full legs on the router (the full test selection of the Docker legs).
5. Every remote command is built from validated parts only (labels match ^[A-Za-z0-9._-]{1,64}$, paths are fixed constants), never from free text.
   Router host/user from .cache/sync-router/manifest.json if it has them, else trader@172.31.0.2; the ssh/scp program from the same System32 lookup as
   sync_state.openssh_tool (do not import across scripts if the repo forbids it; copy the small lookup with a test).
6. Unit tests in tests/unit/scaffold/test_linux_gate.py (or a new test file next to it) with a fake runner: argv shapes, label refusal, cleanup on failure,
   lock refusal and stale-lock break, venv reuse vs rebuild, report judging, and that no emulated arm64 path remains.
Run the touched tests on Linux leg A and B, ruff/format/mypy. Push. Do NOT run anything on the router in this step.`, { label: 'runner:impl', phase: 'Build', schema: IMPL, isolation: 'worktree' })
if (!impl) return { impl: null }

phase('Review')
const rv = await agent(`${RULES}
INDEPENDENT REVIEW (one agent, both parts), do not commit or push, do not touch the router. Branch origin/claude/router-test-runner at ${impl.head_sha}.
Part 1 safety and correctness: can any input reach a remote shell unquoted? Can it touch any path outside /data/test-runs and /data/test-venv, or any of the
product data dirs? Is the snapshot free of secrets and git-ignored files? Is cleanup guaranteed on failure and on Ctrl-C? Is the lock safe? Do legs A/B
match the Docker legs exactly? Is every emulated arm64 path gone? Does the strict judging equal the Docker legs'? Findings blocker/major/minor with file:line.
Part 2: 12-20 mutants of the new runner code on scratch copies in your worktree, run its tests (Windows is fine for these), restore byte-exact; survivors
are findings. Report killed/survived.`, { label: 'runner:review', phase: 'Review', schema: REVIEW, isolation: 'worktree' })
const f = ((rv && rv.findings) || []).filter(x => /blocker|major/i.test(x.severity || ''))

phase('Smoke')
const smoke = await agent(`${RULES}
On branch claude/router-test-runner (head ${impl.head_sha} or newer): ${f.length ? 'first FIX these review findings (tests for survivors, fixes for wrong code), run the touched tests on Linux A and B and push:\n' + JSON.stringify(f, null, 1) + '\nThen:' : ''}
do the FIRST REAL RUN on the router from your worktree: 'C:/Python314/python.exe -I scripts/linux_gate.py router-pytest --leg B --label smoke-scaffold -- tests/unit/scaffold'
(this builds the cached venv the first time; allow a long timeout), then the ARM64_SPOT_TESTS list on leg B. Afterwards check over SSH (read-only) that the run
directories are gone, the venv marker exists, and no product data dir changed (ls -ld of each before and after). Report timings, results and anything that
failed. If something fails because of the router environment (not the code), describe it exactly; do not change anything on the router by hand.`, { label: 'runner:smoke', phase: 'Smoke', schema: IMPL, isolation: 'worktree' })
return { impl, review: rv && { verdict: rv.verdict, killed: rv.killed, survived: rv.survived, serious: f.length }, smoke }
