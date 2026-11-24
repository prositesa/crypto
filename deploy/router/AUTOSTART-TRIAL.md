# AUTOSTART: prepared TEST3 cold-boot trial

Executed2026-11-24: actual native firstboot and user stop/start both passed
through the official test3 runner (5e5ba79902). Boot log is regular uid/gid1000,
mode0600, and the actual entrypoint SHA matches6a3bc564e2. User subsequently
enabled currenttest3 start-on-boot and removed the stopped old definition;
the shared /nvme1/test3/{home,data,sshkeys} mounts were preserved. The commands
below are the executed trial recipe, not a pending request. trader-vps production
replacement is still a separate step. Canonical archives contain the two exact
native observations; this is not whole Phase5 acceptance.

This step is the user's RouterOS action (AGENTS rule12). Production trader-vps
is untouched. First trial on trader-test3 only; trader-test/test2 stay available.

The existing qualified test-image builder derived this TEST-ONLY archive from
the actual verified production AUTOSTART candidate, adding its normal test
root/SSH/scratch overlay. All nine parent layers are byte-verified and the
entrypoint is byte-identical to the production candidate. No ARM code ran while
building. Source d5152cc8e2 already passed x86B1443/A35 and nativeB1443/A35.

Local file to upload in WinBox Files:
`C:/Users/NSDAA/CRYPTO/.cache/router/trader-test-autostart-0.1.3-arm64.tar`

Upload destination: `nvme1/trader-test-autostart-0.1.3-arm64.tar`.
Size153006080bytes; SHA256
`bd45de8ef26c94aa18c7ab685bcf4187323a955d4b14b58479bfb1d0937f5f6b`.
OCI manifest `sha256:20fcffdcc436c608c3c51b35a33627a9ded8b7c6b5fcc798ba5725b788269d30`.

Before using the kit, Codex reserves test3 and confirms no native job owns it.
Read-only measurement2026-11-24: hostname trader-test3, /data uid/gid1000:1000,
mode0750; no protected product directory and no boot.log; original entrypoint
c1815f73b6. The production candidate's entrypoint is6a3bc564e2. Detailed artifact
and target proofs stay under canonical .cache/integration/autostart-recorder-20261123.

After uploading, stop test3 and inspect its state:

```routeros
/container stop [find where name="trader-test3"]
/container print detail where name="trader-test3"
```

Wait for `status=stopped`. Then paste this block into the RouterOS terminal. It copies the
existing test3 interface/envlist/mountlist/memory settings without printing any
key, preserves the stopped old container/root/layers for rollback, and extracts
the candidate into new dedicated test directories. No file/container is deleted.

```routeros
{
    :local old [/container find where name="trader-test3"]
    :if ([:len $old] != 1) do={ :error "Expected exactly one trader-test3" }
    :if ([/container get $old status] != "stopped") do={ :error "Wait for old test3 status=stopped" }
    :if ([:len [/container find where name="trader-test3-before-autostart"]] != 0) do={ :error "Rollback name already exists; stop here" }
    :if ([:len [/file find where name="nvme1/test3-autostart-20261124"]] != 0) do={ :error "Trial directory already exists; stop here" }
    :local iface [/container get $old interface]
    :local envs [/container get $old envlists]
    :local mounts [/container get $old mountlists]
    :local high [/container get $old memory-high]
    :local maximum [/container get $old memory-max]
    /container set $old name="trader-test3-before-autostart" start-on-boot=no
    /container add file="nvme1/trader-test-autostart-0.1.3-arm64.tar" interface=$iface envlists=$envs mountlists=$mounts root-dir="/nvme1/test3-autostart-20261124/root" layer-dir="/nvme1/test3-autostart-20261124/layers" hostname="trader-test3" name="trader-test3" logging=no start-on-boot=no memory-high=$high memory-max=$maximum
}
```

Inspect `/container print detail where name="trader-test3"`. Wait for extraction
to finish and status to be stopped, then start it:

```routeros
/container start [find where name="trader-test3"]
```

Tell Codex it is running. The official native runner verifies the actual image
entrypoint and that its root-started hook opened the private log as uid/gid1000,
with both missing-service outcomes and SSH alive. The runner's protected-directory
checks stay unchanged; no fake /data/recorder or /data/archive is installed.
The already-passed native shell tests cover independently blocked/failed starts.

After that first observation passes, the user stops and starts **test3** once:

```routeros
/container stop [find where name="trader-test3"]
```

Wait for `status=stopped` in `/container print`, then:

```routeros
/container start [find where name="trader-test3"]
```

Codex then checks the second boot through the official runner. Production image
replacement is a later separate user step, after the trial and source release.
Old test3 remains stopped for verified rollback; cleanup and start-on-boot
restoration follow the actual trial outcome.

If the trial does not start, stop the candidate and wait for `status=stopped`.
Rename it to `trader-test3-autostart-candidate`, rename the preserved
`trader-test3-before-autostart` back to `trader-test3`, restore its
`start-on-boot=yes`, and start it. Preserve both sets of root/layers until Codex
has recorded the outcome and identified exact owned cleanup paths.

Reference: [MikroTik Container manual](https://help.mikrotik.com/docs/spaces/ROS/pages/84901929/Container),
plus the project's actually executed2026-11-09 test3 kit. Extraction and stop
are asynchronous; a stopped status precedes the next start or interface reuse.
