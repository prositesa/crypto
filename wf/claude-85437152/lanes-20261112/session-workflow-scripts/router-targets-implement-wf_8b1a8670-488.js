export const meta = {
  name: 'router-targets-implement',
  description: 'Implement the closed router test-target selector (test/test2/test3) in linux_gate and review it independently',
  phases: [
    { title: 'Implement', detail: 'one implementer in the session worktree, local commit only' },
    { title: 'Review', detail: 'one independent skeptical reviewer, read-only' },
  ],
}
const W = 'C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f'
const IMPL_SCHEMA = {
  type: 'object',
  properties: {
    commit: { type: 'string' },
    files_changed: { type: 'array', items: { type: 'string' } },
    nodes_changed: { type: 'array', items: { type: 'string' } },
    cli: { type: 'string' },
    local_checks: { type: 'string' },
    pregate: { type: 'string' },
    deviations: { type: 'array', items: { type: 'string' } },
    open_items: { type: 'array', items: { type: 'string' } },
  },
  required: ['commit', 'files_changed', 'nodes_changed', 'cli', 'local_checks', 'pregate', 'deviations', 'open_items'],
}
const REVIEW_SCHEMA = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['PASS', 'BLOCKING'] },
    findings: { type: 'array', items: { type: 'object', properties: {
      severity: { type: 'string', enum: ['blocking', 'non-blocking', 'note'] }, file: { type: 'string' }, claim: { type: 'string' }, evidence: { type: 'string' } },
      required: ['severity', 'file', 'claim', 'evidence'] } },
  },
  required: ['verdict', 'findings'],
}
phase('Implement')
const impl = await agent(`You implement one bounded task released by its owner. Work ONLY in the git worktree ${W}, on branch claude/p6-router-targets (created from d85690a4d, clean). Commit locally (message ending with "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"); do NOT push, switch branches, run Docker, the router, ssh, or any linux_gate gate/pytest leg (the coordinator runs those). Local tools: C:/Users/NSDAA/CRYPTO/.venv/Scripts/{ruff,mypy,lint-imports,python}.exe; host pytest from ${W} with python -I -c "import sys; sys.path[:0]=['src','.']; import pytest; raise SystemExit(pytest.main([...]))" (Linux-only tests skip/fail on Windows identically to the base; compare against the base).

TASK (Root's release, quoted in substance): the router test runner scripts/linux_gate.py today targets ONE throwaway test container, trader-test at root@172.31.0.3 (ROUTER_TEST_HOST, ROUTER_TEST_HOSTNAME 'trader-test', router_target(), RouterTarget, router_paths, on_router_target, RouterLink, RouterSide, RouterJob, RouterLock, the runner and its inner safety checks, the CLI). The user will create two more identical TEST-ONLY containers from the same image trader-test 0.1.3: trader-test2 at 172.31.0.4 and trader-test3 at 172.31.0.5 (they do not exist yet). Add a CLOSED target selector with exactly three values test, test2, test3, each mapped to a FIXED literal host and expected hostname (root@172.31.0.3/trader-test, root@172.31.0.4/trader-test2, root@172.31.0.5/trader-test3); no arbitrary host, port or environment-variable target. Change only the RouterTarget/router_target/router_paths/on_router_target and RouterLink/RouterSide/RouterJob/RouterLock/runner + inner-safety/CLI plumbing needed for these three. Keep the old CLI default = test (.3) so every existing command means exactly what it means today. Keep all refusals: the product container trader-vps (172.31.0.2) is never a target, non-root and wrong-hostname refusals, path refusals; each target checks its OWN expected hostname (a run aimed at test2 must refuse a container that answers 'trader-test' and vice versa). Each container keeps its own independent /data lock and /data/test-venv (the runner already lives inside the container's /data; make sure nothing shared on the laptop side lets two different targets' runs collide, while two runs on the SAME target still serialize). Exact source/archive/tool/target receipts and owned cleanup stay as they are, and the target must appear in the run's result/receipt so evidence names which container ran it. Do not change the root-control cases (sbox-installed-role, sbox-installed-metadata, sbox-installed-adv12, si9-fd3) other than letting them carry the chosen target if the plumbing requires it; the 8 adv12 nodes from d85690a4d must keep their behaviour. The deploy manifest's optional test_host/test_port override (router_target reads .cache/sync-router/manifest.json) must not become a way to point at an arbitrary host for test2/test3; keep its current meaning for the default target only, or refuse it when a non-default target is chosen (state which and why). Tests: extend tests/unit/scaffold/test_linux_gate_router.py (and test_linux_gate.py / test_linux_gate_serial.py where affected) with closed-selector tests: each value maps to its literal host/hostname, unknown values refused, trader-vps never reachable, hostname mismatch refused per target, default unchanged, distinct targets do not share a laptop-side lock name while the same target does, result/receipt names the target. Read AGENTS.md's PARALLEL WORK LAW (shared infrastructure) and lessons 17, 41, 46, 69 in your CLAUDE.md context.

BEFORE FINISHING: ruff check + ruff format --check + mypy on changed files; lint-imports; GIT_OPTIONAL_LOCKS=0 C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py ${W} --base d85690a4d must be GREEN; host-runnable tests of the changed files compared with the base. Report the commit, files, exact nodes changed, the CLI form (e.g. router-pytest --target test2 ...), local results, the pregate line, deviations and open items. Never claim a native result (the containers do not exist yet).`, { label: 'implement:router-targets', phase: 'Implement', schema: IMPL_SCHEMA })
if (!impl) return { impl: null }
phase('Review')
const review = await agent(`You are an independent skeptical reviewer. READ ONLY: never edit, commit, checkout or stash in ${W}; use only "GIT_OPTIONAL_LOCKS=0 git -C ${W} show/diff/log" and cat. No Docker, pytest legs, ssh or router.

Review git diff d85690a4d..${impl.commit} on branch claude/p6-router-targets in ${W}: a closed router test-target selector (test -> root@172.31.0.3/trader-test, test2 -> root@172.31.0.4/trader-test2, test3 -> root@172.31.0.5/trader-test3) in scripts/linux_gate.py plus tests. Requirements from the owner: no arbitrary host/port/env target; default unchanged (test); the product container trader-vps 172.31.0.2 can never be targeted by any path (CLI, manifest test_host override, env); each target verifies its own expected hostname; per-container independent /data lock and venv; two different targets never collide on any laptop-side lock/state/run name while the same target still serializes; receipts/results name the target; the root-control cases and the 8 adv12 nodes from d85690a4d keep their behaviour; source/archive/tool receipts and cleanup unchanged. Find concrete defects with file:line evidence (e.g. a code path still using ROUTER_TEST_HOST or ROUTER_TEST_HOSTNAME directly for a non-default target, a lock or run-directory name shared across targets, a manifest override that reaches .2 or an arbitrary host, a missing refusal, tests that would pass vacuously). BLOCKING only for concrete defects; otherwise PASS with notes.`, { label: 'review:router-targets', phase: 'Review', schema: REVIEW_SCHEMA })
return { impl, review }