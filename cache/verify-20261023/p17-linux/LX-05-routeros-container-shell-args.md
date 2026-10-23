# LX-05 The /container/shell argument form

- Plan line(s): .cache/linux-design/PLAN.md :691
- Plan text: :691 "The /container/shell argument form is UNVERIFIED."
- Question: How is /container/shell given its container and options?
- Answer: By number or by name, with optional timeout=, user=, cmd= and no-sh; only for a running container. Manual examples: /container/shell 0, /container/shell 0 timeout=120, /container/shell nextcloud user=www-data cmd=... no-sh.
- Sources (official; accessed 2026-10-23):
  - https://manual.mikrotik.com/docs/7.24/containers/
    Quote: "/container/shell nextcloud user=www-data cmd="php /var/www/html/cron.php" no-sh"
- Date: 2026-10-23
- Verdict: VERIFIED
- What it changes in the plan: R4 may use the documented form /container/shell trader-vps (the [find ...] form is not shown in the manual). V3 (root TTY) stays a router check.
