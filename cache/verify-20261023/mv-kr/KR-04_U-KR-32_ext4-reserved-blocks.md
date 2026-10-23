# KR-04: Whether the /data disk carries ext4 root-reserved blocks

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/kr-design/PLAN.md` lines :2627, :2866 (disk row); device naming also at :2413, :3087
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action)
- Verdict: **NOT WEB-VERIFIABLE (needs `tune2fs -l` on the router, LA-KR7)**

## Question

Does the router's /data ext4 filesystem carry root-reserved blocks?

## Answer

A router fact. Official references: mke2fs reserves 5 % of the blocks for the super-user by default, and statvfs f_bavail counts free blocks for unprivileged users only. COMPUTED from the plan's own measurement (2026-10-19, :2866): f_bfree - f_bavail = 50,027,020,288 bytes = 5.09 % of the 983,351,140,352-byte filesystem, which matches the default 5 % reserve on a 1 TB disk (counted on the raw block count). This strongly suggests a 5 % reserve but is not a tune2fs reading. Plan-internal inconsistency: :2413, :2627 and :3087 call the disk 'nvme1', while the measurement at :2866 shows /data on /dev/nvme0n1.

## Sources (accessed 2026-10-23)

1. https://man7.org/linux/man-pages/man8/mke2fs.8.html (option -m)
   > "Specify the percentage of the file system blocks reserved for the super-user. ... The default percentage is 5%."
2. https://man7.org/linux/man-pages/man3/statvfs.3.html (struct statvfs)
   > "Number of free blocks for unprivileged users"
   Comment of f_bavail.

## What it changes in the plan

None to the guard (it already uses f_bavail). Text: the device name 'nvme1' should be checked against the router inventory (the measurement says /dev/nvme0n1 for /data).

## Still open / settled by

LA-KR7: `tune2fs -l` on the router, recorded with the df reading.
