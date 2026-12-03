# Private portal browser assets

This is the Phase 17 React + TypeScript static browser bundle. It uses the
approved warm light Arabic-first design. There is no production Node server,
CDN, service worker, browser credential storage or direct exchange connection.

Build with Node `26.5.1` and npm `11.17.0`:

```text
npm ci --ignore-scripts --no-audit --no-fund
npm run typecheck
npm run build
```

The lockfile fixes direct and transitive versions and npm integrity values.
`dist/assets.manifest.json` fixes each emitted asset's bytes, SHA-256, cache
policy, source hashes and dependency licence disposition. The index references
external hashed CSS and module files. Complete dependency notices and the
TradingView attribution travel with the bundle. Previous generated files are
removed only when their saved manifest digest still matches; foreign files and
changed outputs are refused and preserved.

The production portal owner must adopt the complete `dist` tree and enforce
`header-contract.json` as real HTTP response headers. This file is a contract,
not header enforcement. Preserve its original Host/Origin/CSRF/pairing/security
checks and existing pages until accepted migration. Do not expose the bundle
with a standalone development server or weaken CSP to accommodate a library.

## Current source bindings

The browser read client calls only existing supplier-owned routes:

- P7: `GET /api/v1/decisions?limit=64`, exact `private-discussion/v1` envelope
  from `brain_portal_view.PortalDiscussionView` on PR204.
- P6: `GET /api/v1/market/symbols?limit=64`, continuing with the original
  `after` and `revision`; `GET /api/v1/market/snapshot?symbol=...`, exact
  `health_wire.TradeUniverseReply` and `TradeDetailReply` on PR217.

The HTTP client has one active bounded read, no unbounded queue, no automatic
retry, same-origin cookies, no-store and no redirected requests. Its initial
5,000 ms deadline is the supplier `PortalCoreClient._TIMEOUT_S=5.0` value,
not a new performance measurement. It must be measured on the actual HTTP
path under representative router load before acceptance.

The JSON boundary refuses duplicate keys, floats, integer overflow, unbounded
depth/size and malformed UTF-8. Original int64 nanosecond timestamps are retained
as BigInt instead of passing through binary64. Money remains Decimal text; only
the chart's canvas boundary converts prices into plotting numbers. Market ages
use source monotonic projection minus original receipt, rounded upward, plus the
complete browser request/body/decode interval as a conservative RTT bound, plus
browser monotonic time since that receipt. Verdicts retain their own source age
as well as prices. Publication samples the current browser clock; semantic expiry
is scheduled at the existing 3,000 ms candidate policy boundary, independently of
the one-second age-label tick. Unrelated clocks are never subtracted. A hidden
or offline browser makes current displays UNKNOWN; returning does not refresh
the source age.

The discussion view preserves journal order, source tip and known-empty versus
unavailable. Legacy PAPER/SIMULATION/hypothetical decisions never become money,
Risk Engine approval, current brain health or an execution acknowledgement.
Untrusted text uses escaped React text nodes. No raw answer is displayed.

The chart consumes only candles already returned for the selected symbol. It
does not subscribe to depth or fetch a separate candle/venue feed. The source
read currently supplies at most 120 closed one-minute candles and one forming
candle. Its original receipt age controls the forming/current display: when old
or unavailable, the forming candle is omitted from the plot and its retained
table values are grey with a stale/unknown label. Closed candles are separately
labelled historical records. Other timeframes, protective lines and fill markers require genuine
producer data and are not fabricated.

`stream.ts` implements the existing `portal_stream.py` v1 envelope, strict
epoch/sequence order, a fresh snapshot on every connection, resync handling,
bounded frames, one stream per tab, hidden-tab close, cancellation, supplied
deadlines and supplied bounded reconnect delays. It never publishes from an
obsolete connection: generation/controller/stopped/hidden/
offline checks occur after awaited reads, before each frame and after consumer
callbacks. A synchronous stop or restart inside `onFrame` prevents a following
connected state and all later frames buffered in the same chunk. Abort, bounded
reader cancellation and lock release run on every attempt; fixed data-free
failure facts remain readable in the last eight `failureHistory` entries.
The cleanup bound reuses the supplied client-dead policy rather than introducing
a guessed duration. It does not infer row identity
or merge generic deltas into financial state. Topic consumers must decode the
original producer's snapshot/delta contract before rendering. It is **not
activated** against `/api/v1/stream`: the actual P17 route and complete topic
producer binding remain an owner integration obligation. Policies are required
inputs; the module invents no reconnect-time defaults.

## Explicit open integration

This first bundle has working navigation, language/direction switching, bounded
market browsing, a selected-symbol chart and a real recorded discussion view.
Account balances, positions, Risk/OMS manual preview and submission, emergency
actions, GO LIVE safe-box links, live decision feed, learning/lab, notifications,
system/audit/settings and complete statement exports need their actual typed
producers and action bindings. Their pages show unavailable states; no zero,
healthy flag, invented trade or fake successful action is supplied. In
particular the disabled STOP display is not an implemented emergency path.

The two approved local font families are bundled from immutable official Google
Fonts distribution commits: IBM Plex Sans Arabic original TrueType weights
400/500/600/700 for body/UI, and Noto Naskh Arabic v2.021 original variable
TrueType 400–700 for Arabic headings. Their five unmodified files total
1,277,224 bytes, with full SHA-256 filenames, local CSS font faces, swap display
and system fallbacks. No font CDN, conversion or subsetting is used. Complete
OFL-1.1 texts travel with the release. `font-sources.json` records exact upstream
and distribution commits, Git blobs, byte hashes, original names/versions and
licence provenance. The build validates these already-acquired files offline
and records every public asset, header contract, npm configuration, font
provenance, TypeScript configuration and byte-preserving Git attribute file in
the source identity. Actual font rendering, layout parity and CSP are still
unrun browser acceptance, not established by the asset build.

Contract checks are built separately, then run on Linux under the phase's
authorized test allocation:

```text
npm run build:checks
npm test
```

These controls cover exact integer/JSON parsing, stream source ordering and
reset, PAPER/unknown discussion semantics, and independently supplied source,
HTTP/body/decode and browser-publication ages for prices, verdicts and forming
candles. Slow reads, fractional bounds, disconnects and clock regression cannot
restore freshness. Same-chunk consumer cancellation and a late old read across
a new connection have deterministic stream lifetime controls; their functional
wait bound is read from the existing `tests/support/journal_wait.py` constant.
Actual HTTP/stream lifetime,
malformed/stale market payloads, full consumer integration and browser checks
remain required. A successful TypeScript compile or static build proves no
visual parity, accessibility, native runtime, phase GREEN or production release.
Native router resource/deadline calibration, exact-CSP rendering (including
Lightweight Charts' internal DOM/CSSOM sizing), Arabic RTL/English LTR/mobile
keyboard/reduced motion, large-history performance and the integrated review
are explicitly unrun until the official capacity and source gates admit them.
