# KR-04: Whether the /data disk carries ext4 root-reserved blocks

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/kr-design/PLAN.md` lines :2627, :2866 (disk row); device naming also at :2413, :3087
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action)
- Verdict: **NOT WEB-VERIFIABLE (needs `tune2fs -l` on the router, LA-KR7)**

## Question

Does the router's /data ext4 filesystem carry root-reserved blocks?

## Answer

A router fact. Official references: mke2fs reserves 5 % of the blocks for the super-user by default, and statvfs f_bavail counts free blocks for unprivileged users only. COMPUTED from the plan's own measurement (2026-10-19, :2866): f_bfree - f_bavail = 50,027,020,288 bytes = 5.09 % of the 983,351,140,352-byte filesystem, which matches the default 5 % reserve on a 1 TB disk (counted on the raw block count). This strongly suggests a 5 % reserve but is not a tune2fs reading. Device names: 'nvme1' (:2413, :2627, :3087) is the RouterOS disk name of the router's internal M.2 NVMe, and /dev/nvme0n1 (:2866) is the Linux kernel name of the same disk inside the container; the project's linux-design PLAN :764 records the mount nvme1/vps/data -> /data on that disk. The names are consistent.

## Sources (accessed 2026-10-23)

1. https://man7.org/linux/man-pages/man8/mke2fs.8.html (option -m)
   > "Specify the percentage of the file system blocks reserved for the super-user. ... The default percentage is 5%."
2. https://man7.org/linux/man-pages/man3/statvfs.3.html (struct statvfs)
   > "Number of free blocks for unprivileged users"
   Comment of f_bavail.
3. https://help.mikrotik.com/docs/spaces/ROS/pages/343244823/Apps (re-checked 2026-10-23)
   > "The system automatically detects available formatted disks (nvme1, usb1, disk1, etc.)."
   RouterOS names disks by slot (nvme1); the kernel inside the container names the same NVMe /dev/nvme0n1.

## What it changes in the plan

None to the guard (it already uses f_bavail). No device-name text changes: nvme1 (RouterOS) and /dev/nvme0n1 (container kernel) are the same disk.

## Still open / settled by

LA-KR7: `tune2fs -l` on the router, recorded with the df reading.

## Review correction 2026-10-23

The pre-review version (pre-review/KR-04_U-KR-32_ext4-reserved-blocks.md) reported an 'nvme1 vs /dev/nvme0n1' inconsistency. The review (medium) showed it is not real; re-checked on the MikroTik Apps page and linux-design PLAN :764 on 2026-10-23: REAL. The inconsistency item is withdrawn. The verdict (NOT WEB-VERIFIABLE, tune2fs at LA-KR7) and the 5.09 % computation are unchanged.
