# R10 mutation run0001 tmpfs infrastructure review

Read-only independent reviewer `/root/venues_review`, same canonical claim,2026-10-19. **CLOSED: no blocker in the narrow loose-host mode repair, with root's actual bounded offline permission probe independently read. Ready for root to prepare new bundle0002.** No baseline or mutant acceptance is inferred. No runner/canonical/bundle file was edited by this reviewer, and no container, baseline, mutant, compile check or test was run by the reviewer.

## Actual failure and its scope

`mutation-executions/run-0001/container.log:5`–11 shows `r10_mutations_inner.py:67` failed at `target.parent.mkdir` with EACCES on `/work/.claude`. The source inventory has896 files. This is before report initialization, editable setup and any baseline/mutant subprocess; it is an infrastructure preparation failure, not a surviving mutant or a failing baseline. Host receipt reports exit1, no timeout, no inner report, `canonical_unchanged=true`, canonical_write_operations0 and mutation_acceptance_complete=false. Original receipts and bundle0001 remain the unfavorable evidence; never overwrite or relabel them.

The failed request used actual pinned image `sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba`, user1000:1000, networknone/pullnever, `/src` and `/harness` readonly binds, `/evidence` the only writable host bind, and plain anonymous tmpfs mounts at `/work`, `/scratch`, `/tmp`. Original run0001 had no root stat metadata. The later isolated probe establishes `/work` and `/scratch` actually mounted root:root0755 and denied this UID, while `/tmp` mounted1777 and worked. The documented default alone therefore did not establish this daemon's actual behavior; the measured receipt does.

## Exact compatibility read

`scripts/linux_gate.py:299` Mount is a frozen dataclass with target/source/kind/readonly; option() at307 emits `type=...,source=...,target=...,readonly` and has no option field. ContainerSpec at319 defaults to `CONTAINER_USER=1000:1000` (:117). create_args at332 passes each mount.option() as its own `--mount` argument, retaining init/rm, no pull, platform, networknone, memory4g and workdir/work. Therefore a local subclass overriding only option() can add the one tmpfs mode parameter without changing the shared frozen gate API or mutating its serializer.

The [official Docker tmpfs reference](https://docs.docker.com/engine/storage/tmpfs/) supports `tmpfs-mode` for `--mount type=tmpfs`. uid/gid are documented for the separate `--tmpfs` option syntax, so adding them directly to this serializer is not the narrow compatible fix.

## Reviewed root delta

Compared loose `run_r10_mutations.py` SHA256 `af9f4a3476a4ae276b369a600d24b522c13ca33d46cc30715ffde01334ba7001` against immutable bundle0001's original1854c7c7 host. The entire delta is one function-local `WritableTmpfs(gate.Mount)` class with `option() -> super().option() + ",tmpfs-mode=1777"`, then replacing exactly the three anonymous work/scratch/tmp Mount constructions with that subclass. No inner/common/pytest/classifier/catalogue or test-selector logic changes. The subclass inherits the existing frozen Mount initialization; its three call sites explicitly set kind=tmpfs and no source. The override is not applied to source/harness/evidence bind mounts. Every original bundle0001 harness file still matches its immutable manifest.

Expected emitted values are exactly:

```text
type=tmpfs,target=/work,tmpfs-mode=1777
type=tmpfs,target=/scratch,tmpfs-mode=1777
type=tmpfs,target=/tmp,tmpfs-mode=1777
```

1777 grants the unchanged unprivileged worker directory write/search access with sticky-bit deletion rules. It does not change the process UID, add capabilities, run a root/chown bootstrap, grant host-source writes or enable networking. The private copied children remain written by UID1000 with the existing file modes. No proposed noexec mount should break temporary native/test tooling; no new tmpfs capacity or resource threshold is selected by this repair. Existing memory4g remains.

## Actual root probe and immutable preparation

Read root's `tmpfs-permission-probe.json`, SHA256 `ce959c13cadcb7a6d68448c28b5f413c479b2fbf7dffcda63b8a1a96c7251409`. Both observed containers use the exact image, networknone/pullnever, read-only rootfs, user1000:1000, workdir/work; neither mounts project/harness/evidence. This is an isolated permission probe (memory1g), not the full runner (memory4g). Both exit0 and clean up successfully. The original mount options produce root:root0755/EACCES on work/scratch and1777/success on tmp. Adding exactly `tmpfs-mode=1777` makes all three root:root1777; the unchanged effective UID/GID1000 successfully mkdir/write/read/unlink/rmdir on each. This directly closes the permission mechanism and verifies more than stat alone. It does not test project/evidence binds or execute baselines/mutants; their unchanged flags are established by the reviewed host delta and run0001 request.

Now prepare **new immutable bundle0002** so its manifest includes the repaired host hash; execute that bundle's host, not a newer loose file or modified bundle0001. Keep bundle0001 manifest/harness/request/traceback/receipt bytes untouched. Same catalogue selection, baseline-first inventories, assertion-only classifier, process-tree timeout cleanup, source-only import proof and restore checks remain mandatory. A successful mount probe does not run or accept baselines/mutants and does not accept R10.

Structured companion JSON records exact readback hashes and unchanged bundle validation. The canonical gate was only read; tracked source remains frozen for gate2.
