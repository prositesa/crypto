Control cancellation notes need a closed data format and a verifiable anchor chain before the native fallback can persist them. This goal adds only that codec and its tests; native file custody and the reducing-note lifecycle are separate goals.

Current source `8c6bb70d3732f03f01268e4e22d60119fc4fca6d` passed the selected current x86 and native router scopes: 767 tests on each platform, including the 12 new codec cases and the affected read/import checks. Source, archive, image and router packet/cleanup identity were retained.

This PR remains draft. Its authority/risk read dependencies must reach main, the final all-files CORE budget must be measured, and the required whole gate and independent integrated review must close before merge. The current dependent diff is not the final codec-only diff. This is not E17 or Phase 5 acceptance.
