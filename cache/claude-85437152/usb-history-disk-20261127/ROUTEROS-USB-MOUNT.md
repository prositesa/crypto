# External USB history disk on trader-vps: RouterOS 7.25 facts (research 2026-11-27)

Decision: HISTORY-ON-USB-20261127 + HISTORY-FULL-ON-USB-20261127. Disk: Seagate Expansion Portable 5 TB (STKM5000400).

## Documented (manual.mikrotik.com 7.25 unless noted)
- 7.21 converted container mounts to mount lists: /container/mounts rows have list (mandatory), src, dst, mode
  (rw, ro, rw,noexec, ro,noexec); /container has mountlists (multi) and an inline mount.
  Example: /container/mounts/add list=MOUNT_X src=disk1/volumes/x dst=/x (no leading slash in src).
- If src does not exist at first use it is created and populated from the container's dst.
- "Avoid placing Container volumes on the built-in storage." CCR2116 internal flash = 128 MB NAND.
- Drives mount automatically at boot or when plugged; /disk/eject before removing; /disk/scan re-detects.
- mount-point-template (default [slot]; variables include [serial], [fs-label]) gives stable mount names.
- /disk set usb1 mount-filesystem=no then =yes re-mounts (7.20 cleans the mountpoint on =no).
- Not documented: restart needed after a mount change (assume stop/set/start), running bind mount on unplug,
  'Resource busy' after format, CCR2116 USB max current, HDD spin-down (no setting exists in 7.25).

## Forum (not official)
- With the USB disk missing, RouterOS created a usb1 folder on the main (flash) filesystem and the container wrote
  into it. Fix used: remove that folder; start containers from a script that first waits for the disk.
- Boot scripts wait with :while ([/disk get [find slot=usb1] mounted] != true) do={:delay 5} (add a bound).
- 7.21.3 report: /container/set ... mountlists= answered "failure: cannot change root-dir" (unanswered thread).

## Design consequences for the history tools (Claude)
1. History is written ONLY under the container path /history; the tools refuse (no write, no delete) unless
   (a) /history/.trader-history-disk exists and matches the identity recorded at set-up,
   (b) statvfs(/history) total size is above 1 TB (the 128 MB flash folder can never pass), and
   (c) /history is a different device than / and /data.
2. start-trader-vps waits a bounded time for usb1, then starts the container anyway (live recording must not
   depend on the USB disk); the history tools refuse until the disk is back.
3. Before the first start with the mount: check no stray usb1 folder exists on internal storage.
4. mountlists= replaces the whole value: read /container/print detail where name=trader-vps first, or add the new
   row to a list the container already uses.

## User commands when the disk arrives (user's acts)
  /disk print detail
  /disk format usb1 file-system=ext4 label=history mbr-partition-table=no
  /disk set usb1 mount-filesystem=no      (only if 'mount failed: Resource busy')
  /disk set usb1 mount-filesystem=yes
  /container/mounts/print
  /container/print detail where name=trader-vps
then, with the exact lists from those prints:
  /container/mounts/add list=HISTORY src=usb1/history dst=/history mode=rw
  /container/stop trader-vps
  /container/set trader-vps mountlists=<existing lists>,HISTORY
  /container/start trader-vps
