# SF1 final integrated source review

Reviewed complete READ+WRITE producer/tests and exact2 MANIFEST rows at `c9a6bace3a24b5243291c603a1d7c334580398a4`: producer81337d67, testse3afd164, manifest91582273. One integrated batch; reviewer authored no source.

**HOLD: one P2 publication-metadata finding, plus the known actual SCOPE failure.**

**SF1-WRITE-HARDLINK-NOOP-TEMP-TRUTH (fsio.py355-361):** a hostile writer can hardlink final to temp after the precheck. Linux rename of two names for the same inode returns success without removing the temp. Current code then reports `temporary_may_remain=False`; the subsequent nlink check refuses, but its cleanup metadata is false. Keep the flag conservative through post-rename validation and add one real hardlink/no-op regression; preserve returned-rename publication truth and avoid unsafe unlink. Native semantics: [Linux rename(2)](https://man7.org/linux/man-pages/man2/rename.2.html).

Other critical composition is coherent within the primitive contract: exact verified immutable READ copy; NOFOLLOW/NONBLOCK/regular/nlink1/caps; complete exclusive atomic WRITE/fsync/rename; truthful uncertain publication and cleanup grouping except the finding. Orphan maintenance, actual signature/trust pins, trusted consumers, UID/GID composition and production RootPolicy remain explicit debt.600/640/644 are documented privileged policy choices, not a universal access claim.

Independent AST checks preserve all12 READ definitions and23 original tests/62asserts. MANIFEST preserves50 old rows and other metadata exactly, adding producerFILE and frozen testINVARIANT only.

Original native result is107PASS+1FAIL/0skip on immutablec9a/all1393, rawfa219387. The sole actual failure is whole-source SCOPE naming `_close_all`; ROOT proposes a private alpha rename with no waiver. Existing107 are retained/qualified, not replayed or called fresh on repair. Known wholeP6 REDaa41/GrokS09 remains open; no merge/fullphase acceptance. Reviewer ran no native/tests/imports or source/Git/docs writes.
