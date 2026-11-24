# Native fact-read clock domain correction — CACHE proposal, runtime UNRUN

Base `b9f4383aabb7d1e8dd11b2e149edb893a3632bf4`. The original fixed test2 run,
device27/inode36966953, Root ACK/census eight-field envelope, deadlines, actual
owner/pidfd/locks/fences/fsync/known-namespace/CLEAN behavior remain unchanged.

Measured boundary: exact b9 B2705/1 existing native-only skip was GREEN; the later
census attempt stopped before the handler at SSH255. Public comparison/debug
showed the same userSID and same accepted public key, but plain Python3.14.6 was
Medium integrity while every workspace venv was Low; Low could not access the
existing Windows agent pipe (error5). This proposal never raises integrity, changes
ACLs/credentials, reads/copies private keys, installs dependencies or alters global
environment. The original plain C:/Python314 stdlib host transport is retained.

The actual native OS probe already owns its timerfd/time domain. Original `capture`
is preserved as `capture_facts`; the small `capture` wrapper reads actual native
`time.time_ns()` immediately before and finally-after each fact read. Start-clock
failure propagates through the unchanged outer resource retirement. End-clock
failure cannot replace an already active fact exception. No budget is reset.

One separate canonical `CLI-INCIDENT-READ-CLOCK` record contains format/run/target/
phase/domain and1 census or2 retire read intervals. It is emitted only after all
existing scope/FD retirement attempts. Its output error cannot replace a pending
native or cleanup exception. A metadata-only failure without a prior real error
still fails rather than inventing successful observation. Existing final cleanup
failure handling is retained. The marker is never part of `state`, canonical census,
census SHA or Root ACK; fresh clock readings therefore cannot make recheck differ.

Host `parse_read_clock` checks one unique marker, canonical bounded4096-byte JSON,
closed keys/identity/phase/domain/count and integer-not-bool timestamps. The bound
is a wire-size bound, not a calendar/freshness policy. Every signed integer is kept.
Backward time and values outside calendar range are accepted. ISO rendering uses
only deterministic `datetime.fromtimestamp(seconds, UTC)` and supplied subsecond
data; unsupported host calendar range yields null ISO while raw ns remain intact.
There is no host clock read or product/Pydantic import. Timestamps never authorize
retirement or define a horizon. Reports name the native fact-read scope honestly.

For remote exit!=0, missing/bad metadata is recorded separately and the original
REMOTE_REFUSED result wins. Successful remote output must have the closed wire.
The gate's existing container Clock constructor and Stopwatch executable bodies
are held; only obsolete host-venv dependency docs change.

Existing47 causal controls and both official outer-Python assertions remain byte-
held. New controls cover malformed/duplicate/excess/type-invalid wire, real integer
preservation/UTC rendering, backward and unformattable clocks, partial failed reads,
and extracted reviewed native mechanics against declared DATA/actual owned Linux
FDs: end-clock error preserves the real fact exception; output failure cannot skip
FD retirement or mask actual cleanup/pending native failure. These are not native
Root/namespace acceptance. All tests and all runtime remain UNRUN here; Windows
performs AST/Ruff/strict Mypy/static patch proof only.

P6 must extend original path custody and contextually adopt the three-path patch,
then extend the same privileged review. Root must explicitly bind the finite
historical-consumer policy to the exact new helper SHA/program SHA in MANIFEST,
retaining historical80573/8bcc bytes and every stale-current guard; the tool update
also needs actual review/controls. Run full official affected B/tool-requiredA and
all importers before any SSH. Only actual reviewed GREEN permits the original plain
interpreter receipt/census→Root inspection/ACK→same-qualified-source retire sequence.
No native, census, ACK, cleanup, provider, deployment or phase acceptance is claimed.
Earlier frozen proposals/evidence are retained. Owned static caches are retained;
no rejected deletion is retried and no source/shared workflow is edited here.
