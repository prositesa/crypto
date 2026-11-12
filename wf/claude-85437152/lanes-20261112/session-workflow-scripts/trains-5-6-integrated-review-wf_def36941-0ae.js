export const meta = {
  name: 'trains-5-6-integrated-review',
  description: 'One independent integrated review per Codex train (5 and 6), focused on how the merged PRs interact',
  phases: [{ title: 'Review', detail: 'train 5 and train 6 in parallel' }],
}

const COMMON = `Read-only, independent integrated review (no edits, commits or pushes; do not check out anything in C:/Users/NSDAA/CRYPTO itself; read with git show/diff on remote refs after git fetch origin; you may create ONE detached worktree under C:/Users/NSDAA/CRYPTO/.claude/worktrees/ for reading and remove it afterwards). Do not run Docker or the router (the main session runs the gates).
Context: Codex (the Phase 5 owner) delivered these PRs; each was already reviewed on its own by Codex's reviewers, so do NOT re-review each PR from scratch. Your job is the INTEGRATION: the train branch merges the exact PR heads in order on top of claude/train-20261106d (train 4: main + the DB_WRITE_FAILED test repair PR139 + H5 + B2/B3). The only merge conflicts were in docs/HANDOFF.md (kept from main). Look for problems that appear only when these PRs are combined with each other and with current main:
- two PRs defining or registering the same name/key/route/verb/table/migration twice, or in incompatible ways; migration numbering collisions in src/trader/store/migrations;
- a later PR silently reverting or bypassing an earlier one's behaviour (an auto-merged hunk that changes meaning), or code that one PR changed and another PR still calls with the old signature/contract;
- tests of one PR that encode assumptions another PR changes;
- imports that break architecture contracts (tests/architecture rules) only in combination;
- anything in the combined diff that weakens an assertion, a budget, a refusal or a safety check.
Method: list the PR heads contained (git log --merges on the train), compute the combined source diff against train 4 (git diff origin/claude/train-20261106d <train> -- src tests), and inspect the files touched by more than one PR first (git log --format=%H --merges ... and per-PR git diff <merge-base> <head> --name-only).
Return: verdict ACCEPT / ACCEPT_WITH_FIXES / REJECT and findings (severity HIGH/MEDIUM/LOW, file:line, problem, which PRs interact, required fix and who owns it). Plain, short.`

const SCHEMA = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['ACCEPT', 'ACCEPT_WITH_FIXES', 'REJECT'] },
    findings: { type: 'array', items: { type: 'object', properties: {
      severity: { type: 'string' }, where: { type: 'string' }, problem: { type: 'string' }, prs: { type: 'string' }, fix: { type: 'string' } },
      required: ['severity', 'where', 'problem', 'fix'] } },
    summary: { type: 'string' },
  },
  required: ['verdict', 'findings', 'summary'],
}

phase('Review')
const [t5, t6] = await parallel([
  () => agent(`${COMMON}\nTRAIN 5: origin/claude/train-20261106e (head 98dcccc50) = train 4 + Codex PR92 86e9487688, PR94 d9fc8891bd, PR101 4e774f1f09, PR95 f858211e1c, PR127 7b1620f4a8, PR130 c20b0053de, PR100 a097d0b190, PR103 c7684779f9 (in that order). Codex's stated dependencies: 101 after 94; 127 after 92+95; 130 after 127+94+101; 103 after Bybit B2/B3 (in train 4). PR130 and PR127 share 19 files, PR95 shares 15 with them.`, { label: 'review:train5', phase: 'Review', schema: SCHEMA }),
  () => agent(`${COMMON}\nTRAIN 6: origin/claude/train-20261106f (head abe19cb0c) = train 4 + Codex PR104 26af966081, PR105 0de330b930, PR107 ee7fc9b949, PR108 4c201973bb (PR108's head contains 104/105/107). Codex notes PR105 needs its upstream package deltas qualified and PR108 has an independent socketTimeout failure (test actual_kernel_uid_pid_and_admission_reads_zero_bytes) still unexplained; check whether the combination explains or changes that.`, { label: 'review:train6', phase: 'Review', schema: SCHEMA }),
])
return { t5, t6 }
