# P17-26 Container env values in /export, the binary backup and /system/history

- Plan line(s): .cache/p17-design/PLAN.md :1870
- Plan text: :1870 "Whether env values appear in /export, the binary backup or /system/history"
- Question: Are /container/envs values hidden like sensitive properties, or exported in clear?
- Answer: Not documented. The 7.24 CLI reference shows value as a plain mandatory string; the manual marks other secrets (the e-mail password) as sensitive but says nothing of env values. Until the canaries prove otherwise, treat them as exported in clear.
- Sources (official; accessed 2026-10-23):
  - https://manual.mikrotik.com/docs/7.24/cli-reference/container/envs/
    Quote: "list ( mandatory ) enum key ( mandatory ) string value ( mandatory ) string"
- Date: 2026-10-23
- Verdict: NOT WEB-VERIFIABLE (needs the canary probes V1, V2, V6 of FN22)
- What it changes in the plan: None; the plan already assumes exposure (encrypted backups, never onto nvme1).
