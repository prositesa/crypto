# Production AUTOSTART replacement, 2026-11-24

User-only RouterOS procedure, after source qualification and release. Image:
`nvme1/trader-vps-0.1.2-autostart.1-arm64.tar`, 153006080 bytes, SHA256
`4b6e2420f1999f1cdecbeaed0dcf747f4de521d6f62776fddd28e3e279976e0d`.
Use the production image, never the TEST-ONLY derivative.

Actual user-provided configuration: trader-vps, interface veth-vps,
envlists/mountlists vps, DNS8.8.8.8, logging yes, stop-time15s,
restart-policy always/restart-interval30s, cpu2 through cpu15,
memory-high12GiB/max14GiB, start-on-boot no (existing RouterOS startup
script starts trader-vps after NVMe availability). Preserve that policy.

Actual shared mounts, confirmed independently in Linux mountinfo:
`/nvme1/vps/home` -> `/home/trader`, `/nvme1/vps/data` -> `/data`,
`/nvme1/vps/sshkeys` -> `/etc/ssh/keys`. Never delete those directories.
All six actual AI executables resolve into the retained home mount. Named
Python/Node/npm/SSH/curl/flock/gzip/setpriv executable bytes match the image.
This bounded measurement is not a claim that every writable root file is equal.
Retain the old root/layers and container definition for rollback.

Prepare the candidate while the old container continues running. Adding the
container extracts its image but does not start it. Both definitions may refer
to the same interface; never run them together. The official Container manual
documents both behaviors:
https://help.mikrotik.com/docs/spaces/ROS/pages/84901929/Container

```routeros
{
    :local vpsOld [/container find where name="trader-vps"]
    :if ([:len $vpsOld] != 1) do={ :error "Expected exactly one trader-vps" }
    :if ([:len [/container find where name="trader-vps-autostart-candidate"]] != 0) do={ :error "Candidate already exists" }
    :if ([:len [/container find where name="trader-vps-before-autostart"]] != 0) do={ :error "Rollback definition already exists" }
    :local vpsImage [/file find where name="nvme1/trader-vps-0.1.2-autostart.1-arm64.tar"]
    :if ([:len $vpsImage] != 1) do={ :error "Production image file missing" }
    :if ([/file get $vpsImage size] != 153006080) do={ :error "Production image size mismatch" }
    :if ([:len [/file find where name="nvme1/vps-autostart-20261124"]] != 0) do={ :error "New extraction directory already exists" }
    :local vpsIface [/container get $vpsOld interface]
    :local vpsEnvs [/container get $vpsOld envlists]
    :local vpsMounts [/container get $vpsOld mountlists]
    :local vpsHigh [/container get $vpsOld memory-high]
    :local vpsMaximum [/container get $vpsOld memory-max]
    :local vpsCpus [/container get $vpsOld cpu-list]
    :local vpsDns [/container get $vpsOld dns]
    :local vpsLogging [/container get $vpsOld logging]
    :local vpsStop [/container get $vpsOld stop-time]
    :local vpsSwap [/container get $vpsOld swap-max]
    /container add file="nvme1/trader-vps-0.1.2-autostart.1-arm64.tar" name="trader-vps-autostart-candidate" hostname="trader-vps" interface=$vpsIface envlists=$vpsEnvs mountlists=$vpsMounts root-dir="/nvme1/vps-autostart-20261124/root" layer-dir="/nvme1/vps-autostart-20261124/layers" dns=$vpsDns logging=$vpsLogging stop-time=$vpsStop cpu-list=$vpsCpus memory-high=$vpsHigh memory-max=$vpsMaximum swap-max=$vpsSwap restart-policy=no restart-interval=30s start-on-boot=no
}
/container print where name="trader-vps-autostart-candidate"
```

Wait for the candidate to display S (STOPPED), with no extraction flag. Then
stop the old container, disabling its automatic restart first:

```routeros
/container set [find where name="trader-vps"] restart-policy=no
/container stop [find where name="trader-vps"]
/container print where name="trader-vps"
```

Wait for the old trader-vps to display S. Do not use the unsupported `status`
getter or broad `print detail` (which emits environment values). The next
block requires that explicit stopped observation; do not run it while old
trader-vps is still running or stopping:

```routeros
{
    :local vpsOld [/container find where name="trader-vps"]
    :local vpsNew [/container find where name="trader-vps-autostart-candidate"]
    :if ([:len $vpsOld] != 1) do={ :error "Expected exactly one old trader-vps" }
    :if ([:len $vpsNew] != 1) do={ :error "Expected exactly one candidate" }
    :if ([:len [/container find where name="trader-vps-before-autostart"]] != 0) do={ :error "Rollback name already exists" }
    /container set $vpsOld name="trader-vps-before-autostart" start-on-boot=no restart-policy=no
    /container set $vpsNew name="trader-vps" start-on-boot=no restart-policy=always restart-interval=30s
    /container start $vpsNew
}
/container print
```

Codex observes SSH, actual entrypoint digest, private boot.log ownership, both
service startup results and real recorder/history locks/log progress. These
are read-only operational observations; no production pytest or fixtures.
Keep the old container/root/layers until those observations complete. Source
release does not assert production adoption before this actual outcome.

Rollback, if needed: disable restart on the new trader-vps, stop it and wait
for S. Rename it trader-vps-autostart-failed. Rename the retained
trader-vps-before-autostart to trader-vps, restore restart-policy=always,
restart-interval=30s and start-on-boot=no, then start it. Never run the two
definitions together or remove shared mounts.
