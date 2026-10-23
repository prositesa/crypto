# LX-04 The scp path form for RouterOS

- Plan line(s): .cache/linux-design/PLAN.md :658
- Plan text: :658 "The scp path form for RouterOS is UNVERIFIED."
- Question: How does scp name a file on a RouterOS disk?
- Answer: By the disk's slot name with no leading slash: the manual's example is scp admin@192.168.88.1:usb1/supout.rif . and "The slot name is the start of the file path". The upload is the mirror form scp <file> <admin>@<router>:nvme1/ (not printed in the manual). The router's SSH service must be enabled.
- Sources (official; accessed 2026-10-23):
  - https://manual.mikrotik.com/docs/getting-started/supout-rif/
    Quote: "scp admin@192.168.88.1:usb1/supout.rif ."
  - https://manual.mikrotik.com/docs/storage/tmpfs/
    Quote: "The slot name is the start of the file path, for example tmp1/capture.pcap"
- Date: 2026-10-23
- Verdict: VERIFIED (path form; the upload direction is the mirror form)
- What it changes in the plan: None required; :658 may give scp trader-vps-<ver>-arm64.tar <admin>@<router>:nvme1/ as the alternative to WinBox (nvme1 per AMENDMENT 3).
