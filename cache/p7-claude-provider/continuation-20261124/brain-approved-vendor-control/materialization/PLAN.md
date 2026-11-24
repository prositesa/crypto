# One approved Claude bundle materialization

Status: PREPARED, NOT EXECUTED. No vendor file content was opened, hashed,
downloaded or copied while preparing this packet. No product import/test, Docker,
SSH, provider, native job, source edit or commit was executed. The only content
reads were source, receipts and this CACHE tooling. File sizes were observed as
metadata. Sync returned LOCK_HELD; the lock was preserved.

The approved gzip is genuinely absent from the retained canonical input cache.
The original Linux run wrote its two outputs only under its anonymous
`/scratch/p7-two-build/` volume. Therefore one later materialization is required;
no original reproducibility test or gate is repeated.

## Exact existing evidence and reusable source

`SOURCE_AUDIT.json` binds the original sources, driver, raw log and receipt.
The source at4177 retains exactly the qualified0eb40 producer/verifier bytes:

| Item | SHA256 |
|---|---|
| `scripts/deploy/build_claude_bundle.py` | `bc758690a3ecc75e810e8436bd288501e59a83c6d6b0ec2ebd7d86a269d318ef` |
| `scripts/deploy/verify_claude_bundle.py` | `7df1eac3f6ffe53c398053ec51b0b9a34b5bc867dbaef2b442d4edb8a41a5a1a` |
| Original `two_build.py` | `6e3ba82e5e8499dccaec33b590499da993aac097e8a849efedc5a2c8d93f07c1` |
| Original raw log | `4164631675d1b3bf68fac09dfa0126c066390d26b6a6261867afb9aa36bd996d` |
| Original receipt | `a6329b4d6f379cfdc95556de4c443ddb83aadc10da80c88b6aac1cbd61eec190` |

Original source: `0eb40fd6b48ab87676304630aea007ffb550fb2f`, tree
`8c78a778a27485a843ea9178187d320748978b3f`, clean/unchanged receipt
`.cache/integration/receipts/P7-LINUX-TWO-BUILD-20261117.json`.
Original driver and result:
`.cache/p7-claude-provider/continuation-20261117/{two_build.py,two-build-result.json,two-build-raw.log}`.
It performed two original builds and two verifications on Linux x86_64/Python3.14.8,
reported equal bytes, and never installed/executed the vendor. Its134.9s run and
1223300KiB child maxRSS are historical resource context, not a current/native
performance promise. Snapshot39.5s and offline install4.2s were separate steps.

The runner Dockerfile is also unchanged (`23fd6428...2161edf`), but both current
requirements locks differ. Use the current exact source's existing qualified
`runner_tag("amd64", source)` and actual image ID; do not reuse an old image tag.
The wrapper refuses to build/pull an absent runner image. It makes no new gate-pass
claim and does not rerun the old reproducibility work.

## Fixed inputs and expected output

Readonly input mount is exactly:
`C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261108/artifact`
at `/p7-approved-input`.

| Fixed input | Bytes | Reusable GREEN SHA256 |
|---|---:|---|
| `manifest.json` |2093|`64f5abe05a43151810acf8c25169872e41293c96d3ae73d6508733a8b336e2b1`|
| `claude-linux-arm64` |250798072|`24caa9e6ff13bf227049a2626f1c816fc895023050f0ec3b12dbf14d897367e0`|

The original builder reads/validates these actual snapshots once when the parent
runs the job; the original verifier reads the one built bundle. No preliminary
full raw-artifact rehash is added. The fresh verifier proves the embedded original
manifest and ELF hashes. The original production `_APPROVED` table is never changed.

| Output identity | Expected value |
|---|---|
| gzip bytes |110318926|
| gzip SHA256 |`aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e785a3944f5a69568`|
| uncompressed USTAR bytes |250808320|
| USTAR SHA256 |`ba65b816a32aa7538de48768295524650b886cb50a55d8c74c52438d0285d576`|
| candidate installed-tree SHA256 |`4e07572b4c67375cb0821c15dd042fcc62e9f2102a02c0113c0e035830725238`|

The original verifier explicitly treats the USTAR identity as canonical because
deflate output can differ across zlib builds. The expected current gzip is still
the unchanged-source/pinned-base result above. If the real one-build result has
different compressed bytes, the helper preserves its report/output and refuses
canonical publication. Root inspects that measured discrepancy before any new
compressed-payload binding; there is no synthetic fallback, silent pin widening,
second automatic build or production approval-table change.

## One concrete command

Parent first supplies an exact clean detached source that owns the current
qualified runner image.4177 is a concrete eligible source for the unchanged
producer; the existing source owner may instead supply its newer exact clean
qualified head, after confirming these producer bytes remain the same.

Example exact4177 preparation, only if this new owned path is absent:

```powershell
git -C C:/Users/NSDAA/CRYPTO worktree add --detach C:/Users/NSDAA/CRYPTO/.claude/worktrees/p7-approved-materialize-4177-20261124 4177daafeb8bc5ec4c1b5c1b890641a857508b29
```

The single later materialization command is:

```powershell
C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/brain-approved-vendor-control/materialization/run_materialization.py --source C:/Users/NSDAA/CRYPTO/.claude/worktrees/p7-approved-materialize-4177-20261124 --head 4177daafeb8bc5ec4c1b5c1b890641a857508b29 --label MATERIALIZE-P7-CLAUDE-4177-20261124
```

Use a fresh unique label if that receipt already exists; preserve the earlier run.
Do not launch another job when the fixed canonical payload is already present:
reuse its byte-verified receipt. Parent holds its existing Docker resource lease;
the original gate's shared slot semaphore controls the one container. No phase's
native target is borrowed and the test2 disposition is unrelated to this Docker
materialization.

## Original execution/export contract

The host wrapper uses the established original API, as the existing offline P8
artifact wrapper does: source-specific `runner_tag`, `ContainerSpec`, `Mount`,
`inner_command("run")`, `_labels`, `_single`. It issues no handcrafted Docker run
or SSH command and exposes no arbitrary filename/command API. The only parameters
are the standard exact source/head and a unique label.

The spec is native linux/amd64, user1000, network=False, the original4g limit,
original anonymous scratch and original `BUILD_TIMEOUT_S`. Source, raw inputs,
the fixed driver file and fixed request JSON are readonly mounts. Only the fresh
owned `materialization/runs/<label>/export` directory is writable as
`/p7-approved-output`; no product data or credentials are mounted. The original
inner runner snapshots/installs the source offline before running the driver.

`build_once_linux.py` executes exactly these original commands from `/work`:

```text
/opt/venv/bin/python -I scripts/deploy/build_claude_bundle.py --manifest /p7-approved-input/manifest.json --artifact /p7-approved-input/claude-linux-arm64 --output /p7-approved-output/claude-cli-2.1.292-approved.tar.gz
/opt/venv/bin/python -I scripts/deploy/verify_claude_bundle.py --bundle /p7-approved-output/claude-cli-2.1.292-approved.tar.gz
```

Every nested command has its own session, shares one actual monotonic deadline,
and is killed/reaped on timeout/interruption. The outer original Docker timeout
still wins; no production/native budget is borrowed or extended. Original builder
exclusive creation/fsync and original offline verifier remain authoritative.

The bind export survives the original container's `--rm`, unlike the old anonymous
`/scratch` result. No late `docker cp`, generic archive extraction or vendor ELF
execution is needed. The host verifies the one known exported gzip through the
original platform-aware no-follow artifact reader, checks its exact size/hash,
and exclusively writes/fsyncs the fixed `.partial` then performs Windows'
no-overwrite rename to:

`C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/brain-approved-vendor-control/approved-payload/claude-cli-2.1.292-approved.tar.gz`

Only that known gzip is copied; no raw vendor file, input directory, unexpected
member or credential is copied. This one export-boundary byte verification is
distinct from the later native courier's one fresh boundary read. It is not a
repeat of the two-build proof. Existing canonical/partial files are never replaced.

## Required retained receipts and disposition

The fresh export contains exactly the fixed gzip, `build.stdout.json`,
`build.stderr.log`, `verify.stdout.json`, `verify.stderr.log`, `RESULT.json`.
The run root contains `REQUEST.json` and `HOST_RECEIPT.json`; the original gate
keeps its `run.log`/`summary.json` under the frozen source's
`.cache/linux-gate/<label>/run-NNNN/`. Preserve all of them and the source/image
before/after identity, exact label and scoped owned-container absence observation.
Any unknown source/image/cleanup observation prevents publication. Failed/partial
output is retained for inspection, never reported as completion.

After parent byte-verifies and archives those receipts/logs, only its verified
owned stopped container/worktree/temporary output may be removed through existing
workflow ownership rules. This helper deletes nothing. Keep the approved canonical
payload and metadata; the existing25MiB sync filter intentionally leaves the large
binary canonical-local. Do not override the filter or copy SSH keys.

The eventual closed `brain-cli-approved-installed` courier consumes only this
fixed canonical leaf and its approved exact pin. It performs its own original
live no-follow/source/hash boundary validation. This materialization changes no
courier, wheel or product limit. The separate vendor witness packet owns the
case-specific large intake/ELF exceptions.

Every result remains materialization-only: vendor_executed=False, installed=False,
installed_tree_measured=False, signature_verified=False, production-release and
phase acceptance=False. Actual Root install measurement, restart/idempotence,
decider pin, activation/SF1, provider sign-in and whole Phase7 acceptance remain
separate obligations.
