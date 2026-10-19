# One actual LOCAL supervised2x120 result

**PASS_LOCAL_SCOPED_AB**, supervisor exit0. The actual receipt remains unchanged: `paced-pipeline-20261019T170927-ee43ca257d9c.json`, SHA `047afc59659c8350f2abff4514b8003cb066776b13a729adb88d4ce127421517`. One explicit run only,17:09:27–17:13:37UTC; no test/preparation rerun, SSH/native/deploy or source/manifest/auto-deploy edit.

| Arm | Raw/decoded/handled | Elapsed | Outer CPU cores | Loop p99 |
|---|---:|---:|---:|---:|
| Baseline11f |360000each|120.001196s|0.176665|1.562786ms|
| Observed187 |360000each|120.000376s|0.171249|1.559535ms|

Both retain original120s/3000raws/360000frames, elapsed<=120.05s, CPU<=0.7core, p99<=20ms. Each has1connection,13literal expected symbols,11productionlagrows,13independentloopwindows includingterminaltail, and zero decode/handler/semantic/task/unexpectedgap/resubscription errors. Logical top counts and semantic digest749400ad… matchexactly. Observed11persisted diagnosticwindows plusvalidterminal sum to360000tops andmatchtheindependent audit; allwindowsdiagerrors/unexpectedsymbols/callbackcalls0. Real-timeconflatedDayFile rows13610/13625 are expectedtodiffer, notthelogicalcomparison.

Actual identity: finalCPython3.14.8/GCC14.2.0, /usr/local/bin/python, Linuxx86_64; imageID `sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170` linux/amd64; actualvendorwebsockets17.2 withcheckedmoduleorigins/3sourcehashes. Dockerendpoint npipe:////./pipe/dockerDesktopLinuxEngine. Identity,baseline,observed containers allconfirmedabsent. EveryCLIaction exited0; completevalidUTF8 output, nooverflow/timeout/drainerror. All13canonicalpublicfile+manifest hashes, inputpins and52vendor modules matchbefore/after/current; manifest autoTRUE unchanged.

This is LOCAL-only evidence, not nativeARM/NVMe/history/TLS/framing/networkcallback or live24h/60day acceptance. Outputfilesystem was64MiBtmpfs andtheactualguard observedRO9phostbind unpaused. Both armsinclude semantic-audit overhead and conservativeouterruntime cleanup/readback CPU; setup/identity/resultserialization excluded. TwoABsamples do notprovestatistical overhead or improvement, despiteobservedlowerCPU. PriorliveRED remains. Root owns anyfuturestaging; no automaticretry ordeploymentauthorization follows.
