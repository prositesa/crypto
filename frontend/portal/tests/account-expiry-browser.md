# Account observation expiry: required real-browser control (UNRUN)

The pure Node stagger test verifies only source-age arithmetic. It cannot qualify
the `AccountPanel` React effect or detect removal of its `ageGeneration`
dependency. That effect still requires the official Linux Chromium case.

Use the original factory/lifetime pattern in `tests/browser/portal_claude.py`:
`tests.unit.dash.test_http_reads.http_data`, the real `resource_runtime`,
`app._framework`, HTTPS/CA material, and `tests.browser.cdp` Chromium/retirement.
The account-positive must additionally bind the actual `PortalAccountReadApi` /
original audited Store producer through the original CoreServer factory. That
factory/case admission is still open. Do not substitute an ASGI account route,
mock `PortalReadClient`, fake financial response, or replace React hooks.

The eventual case must render the installed production `/portal/` bundle, pair
through the existing flow, and request balances from that actual source. Prepare
two genuine test account observations for different native assets. Their Store
timestamps and original read time must produce source ages 2750 and 2500 ms at
receipt, with transport/local elapsed recorded separately. This is fixture DATA,
not a new production threshold: the existing display policy remains 3000 ms.

The browser owner must first establish a supported browser-monotonic control in
the official CDP profile, so request/decode receipt and the 1000 ms parent label
tick can be positioned independently. No ability to freeze that clock is assumed
from the current helper. At receipt position its next parent tick after both
expiries. Observe the **real DOM** (including the table row's `current-stale`
class), not a helper callback:

1. Both rows start ungreyed. First and second remaining lifetimes are respectively
   250 and 500 ms after including the measured transport bound/local elapsed.
2. At the first boundary the first row greys and the second remains ungreyed.
3. Without another user action or parent tick, the second row greys at its own
   boundary. Capture the two DOM transition times and actual clock samples.
4. A finite mutation removing `ageGeneration` from the effect dependencies must
   miss the second transition until the parent tick; the same case must fail it.
5. Hidden/offline status makes both current observations UNKNOWN/grey; restoring
   visibility must not restamp their original receipt or Store timestamps.

Use MutationObserver/CDP conditions and `FUNCTIONAL_JOURNAL_WAIT_MS` for functional
completion; no busy polling or guessed larger timeout. Close the original browser,
HTTP/Core/custody owners on success, cancellation and failure. Browser/profile
admission, exact-CSP rendering, this causal mutation, and native timing acceptance
are **UNRUN**; source inspection and pure Node arithmetic establish none of them.
