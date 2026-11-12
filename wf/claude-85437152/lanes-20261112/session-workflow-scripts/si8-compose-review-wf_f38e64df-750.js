export const meta = {
  name: 'si8-compose-review',
  description: 'Independent read-only review of the SI8 production composition commit 43b176d13',
  phases: [{ title: 'Review', detail: 'one skeptical reviewer, read-only' }],
}
const SCHEMA = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['PASS', 'BLOCKING'] },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          severity: { type: 'string', enum: ['blocking', 'non-blocking', 'note'] },
          file: { type: 'string' },
          claim: { type: 'string' },
          evidence: { type: 'string' },
        },
        required: ['severity', 'file', 'claim', 'evidence'],
      },
    },
  },
  required: ['verdict', 'findings'],
}
phase('Review')
return await agent(`You are an independent skeptical code reviewer. READ ONLY: never edit, commit, checkout, stash or write in C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f (a receipt run is active and the tree must stay frozen). Use only "GIT_OPTIONAL_LOCKS=0 git -C <worktree> show/diff/grep" and cat. Do not run Docker, pytest or the router.

Review commit 43b176d13 (branch claude/p5-si8-compose, parent 3a377af5f): "git show 43b176d13" and read the whole message. It composes the merged SI8 pieces into the production safe-box process src/trader_safebox/sbx.py: _web_stores/_WebStores (Devices + Pairing over sbox.db, only when web.sock is served), _web_handler (serve_web with no_device=pairing.web_handlers(), device table = WebActs + ConsentActs + pairing.device_handlers(), WebActs sections header/numbers/approvals/approval/devices), _root_table (seams root handlers + RootActs + pairing root handlers wrapped so a None answer becomes {"refused": "ARGS"}), _unique (refuses a verb composed twice), _listeners (moved listener construction out of _run), _stop_run (shell, io, then web stores close). New test tests/safebox/approve/test_sbx_si8.py; MANIFEST rows.

Read the real sources it composes: src/trader_safebox/approve/pairing.py, approve/views.py, gate/web.py (serve_web, WebActs, Devices, NO_DEVICE_VERBS, VIEW_SECTIONS), gate/rootsock.py (serve_root, root_handlers, root_verbs), consent/acts.py (ConsentActs, RootActs), consent/live.py (Consent.phrase), data/peers.toml (web.sock and root.sock rows), and the test rig tests/safebox/approve/support.py sbox_chain, plus the design .cache/si-design/PLAN.md sections 4.4 and 4.8 (C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md) for pairing, devices and root.sock.

Find concrete defects: (1) behaviour change of the existing _run start/stop order or error paths (listen after protect; what happens if Pairing/Devices open fails, if shell.stop raises, whether stores close after listeners stop and never while a handler may still use them; a listener thread still running when web.close() runs?); (2) the ARGS adapter: does any Pairing root handler legitimately return None for a non-malformed case, or raise PairingError that would kill the root connection or sbox; is {"refused": "ARGS"} consistent with how the root wrapper side expects refusals; (3) whether composing pair.* on root.sock, device.add/remove and the sections now exposes anything the design forbids (phrase before device check, a verb outside peers.toml, a GET-like state change, sections reachable without a device); (4) concurrency: Devices/Pairing/Ledger share sbox.db with separate sqlite connections; check WAL/synchronous/locking and the ledger's own writer assumptions (Ledger opened with create=False?) for a deadlock or SQLITE_BUSY that the old code did not have (old code already opened Devices on the same file); (5) the test's strength: would it catch a regression (e.g. pairing root verbs not composed, no_device not passed, a section missing, stores never closed)? Name any weak oracle precisely; (6) MANIFEST rows equal the committed bytes' sha256 (git show 43b176d13:<path> | sha256sum).

Return BLOCKING only for a concrete defect with file:line evidence; otherwise PASS with notes.`, { label: 'review:si8-43b1', phase: 'Review', schema: SCHEMA })