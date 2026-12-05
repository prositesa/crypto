---
name: router-usb-file-walk
description: "On the user's router, RouterOS /file commands and a container mount of /usb1/history walk the huge USB disk and hang"
metadata:
  node_type: memory
  type: reference
  originSessionId: 3e576a17-98d5-4fd5-b94e-ceea59dd4ff0
  modified: 2026-12-04T00:57:22.546Z
---

Observed 2026-12-04 on the router (192.168.0.1, user botops): usb1 holds about 1.5M inodes. A `/file find`/`/file print` starts a long USB read walk and does not return; `/container add` then fails to find the image file; a container mounting /usb1/history stayed in STARTING for 30+ min, while an empty USB folder mounted in seconds. After a reboot usb1 was idle (0 reads) until a /file command.

**Why:** cost an evening of a stopped bot.

**How to apply:** never run /file commands there (use sftp `ls` of one folder instead). RouterOS script `start-trader-vps` (old project, boot scheduler) enables every mount with dst="/history". Walk as the cause of the mount hang is inferred, not proven. Related: [[mybot-restart]].
