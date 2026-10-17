---
name: secret-output-isolation
description: "The user pastes whole terminal sessions into chat, including secret output; isolate any secret-producing command in its own window/step"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 4dacd28e-6ae5-461e-8ef4-26ff2367b9c7
  modified: 2026-10-15T11:00:22.988Z
---

On 2026-10-15 the user pasted the RouterOS WireGuard `show-client-config` output (phone PrivateKey + PresharedKey) into chat despite a written "do not send" warning, because he copies the whole terminal session for me. The peer had to be removed and re-added to rotate the keys.

**Why:** he habitually selects everything in the WinBox terminal and pastes it; warnings inside a long message are not enough.

**How to apply:** any command that prints a secret (QR/client config, show-sensitive, vault keys, tokens) goes in its OWN step with "open a separate New Terminal, run only this, scan/use it, close the window, copy nothing", and the commands whose output I need come in a different window. Never ask for output from the same window that showed a secret. If a secret is pasted anyway, say so plainly, never repeat it, and give the rotation commands immediately. See [[ai-trader-desktop]].
