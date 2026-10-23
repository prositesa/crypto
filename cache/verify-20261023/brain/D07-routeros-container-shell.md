# D07 RouterOS 7.24.5: /container/shell argument form

- Plan: C:/Users/NSDAA/CRYPTO/.cache/brain-design/PLAN.md, line(s) 291, 302, 307, 1486
- Checked: 2026-10-23 (lane D, web verification; official sources only; access date 2026-10-23)
- Verdict: **VERIFIED**

## Question

What argument form does `/container/shell` take?

## Answer

The 7.24 Containers guide documents `/container/shell 0` (by number), `/container/shell 0 timeout=120`, and by name with `user=`, `cmd=` and `no-sh` (`/container/shell nextcloud user=www-data cmd="php /var/www/html/cron.php" no-sh`).

## Sources (accessed 2026-10-23)

- https://manual.mikrotik.com/docs/7.24/containers/
  - quote: "/container/shell 0 timeout=120 ... /container/shell nextcloud user=www-data cmd="php /var/www/html/cron.php" no-sh"

## Plan impact

Line 291 is settled. P0 (lines 302, 307) may use `/container/shell p0a` and `/container/shell p0b` by name; add `user=<name>` only if the default user is not root.
