---
name: feedback_arabic-only
description: "Every reply to the user must be in Arabic, plain and short; he was angry when replies came in English"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-11-20T21:26:47.423Z
---

Every message to the user is in Arabic (plain Gulf-friendly Arabic, short), including technical explanations and questions. On 2026-10-30 replies slipped into English twice and he objected: «كلمني عربي», «لاعاد تكلمني اجنبي».

**Why:** he reads and decides in Arabic; English answers cost him time and trust.

On 2026-11-08 short progress lines were written as Arabic in LATIN letters (transliteration, e.g. "Ar-router kashaf...") and he said again «عربي كلمني»: transliteration is not Arabic.

On 2026-11-19 to 11-21 many closing messages, the short progress notes ("say in a few words what you're doing") and the wrap_up recap/ask/button labels were written in English; he objected again and again («عربي», «كم مره تكلمني انجليزي واقولك عربي»). The wrap_up recap is user-facing (it is the status line he sees), so it is Arabic too.

**How to apply:** write every user-facing text in Arabic SCRIPT: closing messages, mid-turn progress notes, AND every wrap_up recap, ask and button label, never Latin transliteration, including the one-line progress notes between tool calls; code, commands, file names and identifiers stay as they are inside code blocks. Check the language before sending. Related: AGENTS.md section 4 ("Talk to the user in Arabic"), [[feedback_lean-agent-use]].
