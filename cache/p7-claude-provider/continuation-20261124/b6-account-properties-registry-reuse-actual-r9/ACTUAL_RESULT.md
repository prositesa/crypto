R9: original two properties passed in 34.14s on exact clean source 95c6dbe3db70eb8e52b890087bfcf638ed308f40.

Account sequence: 26.99s call; runner sequence: 0.19s call; account setup: 0.11s. Official pytest step: 36.5s; snapshot: 81.0s; install: 2.2s; receipted wall: 128.62983469991013s; max RSS: 216224KiB.

Original unprofiled baseline 54.10s is retained. Hypothesis traces and concurrent load were not isolated, so this is not a controlled causal speed measurement. The PLAN target about 3s for all four dev property files remains NOT_MET. No example/profile/health/deadline/durability changes. No profiling plugin, control or mutant executed.

Actual native Registry schema is reused locally. Settings, state, files, original runtime/admin/journal and real fsync remain fresh; original property assertions, strategies and examples are preserved. Private Registry tables are immutable by narrow serial test use, not deep frozen. The temporary admin binding is restored after original owner close.

Original receipt is terminal exit0 and source/index unchanged. Runtime archive has 8 CRC/byte-verified members. Official owned freeze and labeled container were removed. Final follow-up changes docs only. Source custody RETURN Root P7 ONLY; no phase qualification or further runtime grant.
