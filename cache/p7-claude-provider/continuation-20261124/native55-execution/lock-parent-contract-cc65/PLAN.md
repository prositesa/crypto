# Fixed legitimate runs-parent and lockfile owner contract — CACHE only

Base `cc65b761f283a0f2f3a05a7db52199abe2ef1ab7`. Actual census reached native5053
then refused LOCK before opening `.runner.lock`. Archive:
`9a9acded3eae8f05e6db2c576c74e769d1bb172a9df3c4b7f5a659cd5db7c869`.
**Actual parent and lockfile UID/GID/mode remain UNKNOWN.** No current stat was
measured here. This proposal comes from original producer contracts; it is not a
claim that UID1000 caused the refusal or that the proposed source passes native.

Exact archived Gate80573 at81dd defines ROUTER_UID1000, AS_TESTER with both
reuid/regid1000 and cleared groups, and mkrun's `umask077; mkdir -p /data/test-runs`.
Thus a newly created parent can legitimately be1000:1000/0700. Existing Root-created
parent0:0 without group/other write is also legitimate. Original RouterLock.acquire
opens the lock using O_RDWR|O_CREAT|O_CLOEXEC and0600, without chown or a parent0
requirement; it can safely reuse a preexisting fixed-test-owned lock after its
original flock/uncertain/live-owner tests. A Root caller does not change the inode
owner merely by reopening it. ORIGINAL_CONTRACT.txt is an exact source extract,
not a replacement implementation or runtime observation.

One consistent bounded choice changes only two native predicates:

* runs parent: allow paired UID/GID(0,0) or(1000,1000); retain S_ISDIR, no0022,
  original no-follow held directory, named inode/FD identity and fresh rechecks.
* lockfile: the same two pairs; retain S_ISREG, nlink1, exact0600, no-follow held
  FD, exclusive flock, record==original owner, dead-owner/pidfd/group checks,
  named inode/state/hash/fresh rechecks and every original cleanup guard.

Mixed pairs, UID1001 and every other owner remain refused. `/data` ownership,
Root namespace/boot/marker/source file ownership, known prefixes, scope/fence,
2s native timer/20s host timeout, fsync-before-marker, original CLEAN and clocks
are unchanged. The change is not a generic ownership waiver or new authority.

Eight new DATA controls/25 parameter cases evaluate the two actually consumed
predicate expressions over declared os.stat_result data: admit Root/test pairs,
reject foreign/mixed owners, parent022 write, wrong kinds, lock nlink0/2 and
non0600. They supply no FD, native custody or Root approval. All original47
controls and both interpreter assertions are byte-held. Windows performs only
AST/Ruff/Mypy/private-index/archive proof; all tests/runtime/SSH are UNRUN.

If actual metadata is required before adoption, use a separately reviewed
diagnostic through the original closed census purpose to report only the existing
held `runs_meta` and then `lock_before` uid/gid/type/mode/nlink/dev/ino before their
unchanged guards, retaining the original refusal. Do not infer these fields from
LOCK or widen mode/type/owner policy to force progress. No diagnostic source or
SSH operation is executed/authorized by this packet. A mode0022, bad inode, lock
record, live owner or any other real failure must remain a refusal.

P6 owns actual helper/test paths and must claim/adopt the actual two-predicate
source, extend the same privileged review, and bind Root's finite consumer policy
to the exact new reviewed helper SHA. The tool policy/controls/review and official
affected B/tool-requiredA (all importers) remain required before SSH. Fresh census,
Root inspection/ACK and same-source guarded retirement remain separate. No source
lease, native acceptance, ACK/retire or whole-phase completion is claimed here.
Prior clock proposals and prepared5053 retirement are untouched; no cleanup or
global dependency/environment/credential operation occurs.
