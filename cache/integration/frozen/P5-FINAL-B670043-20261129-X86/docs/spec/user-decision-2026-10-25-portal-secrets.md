# User Decision 2026-10-25 — Portal secret entry (subscriptions + trading API keys)

**Confirmed by user (Arabic):**

The user explicitly chose the more convenient (weaker security) option:

1. Provider subscriptions (Claude, ChatGPT/Codex, later providers) can be entered and changed **directly from the project portal**.
2. Trading API keys and exchange platform credentials can also be entered and updated **from the project portal**.
3. The actual key rotation still happens on the exchange website; the portal is used to store/update the credentials the product uses.
4. Context given by user: home router (not a public server).

**Security acknowledgment:**
This weakens the existing rule "secrets are never typed into the browser" (DP-03). The user was informed and confirmed he wants this solution anyway.

**Constraints that remain:**
- Do not open LIVE or paid calls before the required phase gates.
- Implement with the best practical protection possible under this decision (local HTTPS, access control, avoid cleartext storage where feasible).

**Status:** Recorded 2026-10-25 at explicit user confirmation.
