# LX-12 RouterOS stop-time with a caught SIGTERM

- Plan line(s): .cache/linux-design/PLAN.md :733 (stop-time), R3 :680
- Plan text: :733 "RouterOS semantics: stop-time with a caught SIGTERM;"
- Question: When the container is stopped, which signal arrives first, when does stop-signal follow, and is there a final SIGKILL?
- Answer: The 7.24 manual defines stop-time as the time allowed to stop gracefully BEFORE stop-signal is sent, and stop-signal (default 15) as the signal sent if the container still runs after 10 seconds. So stop-signal reads as the escalation signal; which signal starts the graceful stop, and whether SIGKILL follows, is not documented.
- Sources (official; accessed 2026-10-23):
  - https://manual.mikrotik.com/docs/7.24/containers/
    Quote: "Time limit for the container to stop gracefully before the stop-signal is sent."
- Date: 2026-10-23
- Verdict: NOT WEB-VERIFIABLE (needs a signal-logging canary container on 7.24.5)
- What it changes in the plan: R3's stop-signal=15 stop-time=45s rests on a reading the manual does not support word for word: before relying on a 45 s graceful window, the canary logs which signals arrive and when; stop-signal is chosen from that result.
