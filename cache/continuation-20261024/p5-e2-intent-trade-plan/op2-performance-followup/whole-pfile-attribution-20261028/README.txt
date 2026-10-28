Whole original P-file 7 attribution helper, diagnostic only
=========================================================

Source: 3c7fb04ccae5dd52af65c49499d0d6b6bac0a7d6, 1570 source pins,
ZIP f2b0b782848ce184fa8db730aef8a33f048629d7383079ec6f77cd171faf6785.
All seven exact original test_oms_properties functions run once under the
original dev profile (100 generated valid cases per property). Explicit @example
cases are included; their extra inner-function calls are disclosed separately.

Preparation is complete, but no native/Docker measurement is authorized by these
files. ROOT must independently review the exact bundle and release it. Execution
also refuses while any Docker container is running, and reserves native-once/
before launching. There is no warmup, automatic wait, retry, threshold change,
product-source instrumentation, seed/database change, verification removal,
new dependency or download. The child uses a cold exact private source snapshot
on the existing official uid1000/4g/offline Linux runner with its normal slots.

Static preparation:
  C:/Python314/python.exe -I -B -X utf8 run_whole_pfile.py preflight --report <new local report path>
  C:/Python314/python.exe -I -B -X utf8 static_checks.py
The existing v1 reports are retained; static_checks reserves its fixture/report
and will refuse accidental reuse. These commands import no project, pytest or
Hypothesis module, and perform no Docker request or product measurement.

Review receipt (local file): status=CLOSED, findings_count=0, bundle_sha256 and
payload_sha256 equal the exact reviewed bundle/payload.
ROOT release receipt (local file): status=RELEASED_AFTER_INDEPENDENT_REVIEW,
diagnostic_only=true, acceptance=false, bundle_sha256, payload_sha256, source_head,
independent_review={path,sha256}. No release receipt has been supplied here.

After review and ROOT release, the one authorized invocation is:
  C:/Python314/python.exe -I -B -X utf8 run_whole_pfile.py execute --root-release <local receipt> --root-release-sha256 <exact SHA>

Attribution includes cold pytest import, startup/conftest configuration,
collection, and each property's call phase. cProfile starts before pytest import.
Project function rows use full code-object filename/line/qualname/hash identity.
The actual Hypothesis inner_test.__code__ is captured during collection and is
matched with profile.getstats entry.code by object identity, held after the run.
No flat function-name count is used. The version-pinned Hypothesis pytest
plugin's real per-node report statistics supply generate100/zero-failing proof.

attribution.json is the small machine-readable result; whole-pfile.prof preserves
full raw profile data. child-result.json retains actual IDs, report statistics,
code identity, versions, origins, generated cache changes and qualification.
Cumulative function times are nonadditive and all durations include profiler
overhead. They are not unprofiled dev timing, a speedup claim or acceptance.

The historical current-source-attribution-v1/op2/native-once/child-result.json
DIAGNOSTIC_REFUSED remains untouched; this helper does not rewrite that result.
Whole E2/P5 gates, mutations, ARM, review, merge/release and the timing RED remain
open until separately qualified.
