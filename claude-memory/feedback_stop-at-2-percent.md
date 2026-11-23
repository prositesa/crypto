---
name: feedback_stop-at-2-percent
description: "Weekly quota: since 2026-11-23 (CLAUDE-AT-99-TO-CODEX) Claude at 99% hands everything to Codex in one HANDOFF entry and stops; Codex keeps its own 98% handover to Claude"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 85437152-55c0-479b-ac80-6607b16cd72c
  modified: 2026-11-23T00:10:29.011Z
---

User 2026-10-31: «لما يبقى من رصيدك الأسبوعي ٢ بالميه فقط وقف كل شي وسو ورابين وتسليم واضح وضوح الشمس لكوديكس مع برومبت واضح لكوديكس عشان مايعيد الفحوصات».
User 2026-11-04: threshold 99%. User 2026-11-10: threshold 98% («بما تكون ٩٨٪ من الحد الأسبوعي وقف كل شغلك وسو وراب اب وعلم كوديكس...»).
User 2026-11-12 (latest, supersedes the threshold): asked whether to slow the agent lanes down, he answered «كمل نبهني على ٩٩٪» (readme-answers ALERT99-20261112).

**Why:** he wants the quota spent on agents at full speed («احرق ام الكريديت بالوكلاء»), but work must not stop mid-way without a precise handover; Codex continues ALL of Claude's open work alone and must reuse every passed check instead of re-running it.

**How to apply:** do not slow agents down to save quota. Check get_usage on every wake-up; there are two weekly windows (Fable and all models), and the alert fires when either reaches 99%: push notification plus a short Arabic message. Then stop launching agents, commit and push what is finished, write ONE wrap-up in docs/HANDOFF.md ('TO CODEX ... CLAUDE AT WEEKLY LIMIT, CODEX CONTINUES ALL': every open item, branch, PR head, frozen worktree, which checks PASSED on which exact tree, what failed and why, where running agents' outputs land, the exact next command), reassign the board rows, and wait for the user's word. The weekly quota resets each Thursday ~07:00 UTC. Related: [[feedback_lean-agent-use]], [[project_pr-workflow]].

User 2026-11-12 (later, after using a free quota reset; readme-answers FABLE99-TO-OPUS-20261112): «يوم يوصل فيبل ٩٩٪ غير كل الايجنتات إلى opus 5.5 ألترا كود». When the weekly FABLE window nears 99%: alert him, then move every agent lane to Opus 5.5 and keep working through workflows; do not stop. The stop-and-wrap-up applies only when the weekly ALL-MODELS window reaches 99%.
Mechanics measured that day: the workflow resume cache is a prefix and the model is part of its key, so a model switch must not use resume. Use the generator that embeds finished agents' results by label and runs only unfinished labels on the new model (session scratchpad gen_switch.py; keep a copy with the lane scripts). The coordinating session cannot change its own model (set_session_model refuses the calling session): the user picks the model in the app's model menu. Start the switch a little before 99% because the switch itself spends the same quota.

User 2026-11-12 (readme-answers NO-HANDOVER-NOW-20261112): «لاتسلم كوديكس شي الحين كمل واحفظ وسجل كل شغلك». Do not hand work to Codex unless he says so; keep every lane and lease, keep working, and save and record everything continuously (push each finished piece, refresh .cache/claude-85437152/lanes-20261112/LANES_STATE.json and the HANDOFF record entry, which is a record and not a handover).

User 2026-11-12 (readme-answers RESET-AT-99-20261112): «عندي ريسيت مجاني لاتخاف قلس استعمله على ٩٩٪». At 99% of the all-models window: alert him and refresh the HANDOFF record, but do NOT stop the agent lanes; he applies his free reset.

User 2026-11-12 (LATEST, readme-answers HANDOVER-AT-98-20261112, supersedes RESET-AT-99 and ends NO-HANDOVER-NOW at that point): «لما توصل ٩٨٪ سلم كل شي سويته لكوديكس ووقف كل شي وصلت له». At 98% of the weekly all-models window: write ONE handover entry in docs/HANDOFF.md (every lane and branch, the PRIMARY receiver branch and its leases, design rounds, measurements with receipts, open questions, exact next step of each item), push what is finished, then stop every workflow, Docker leg and background job, and stop. Check usage often as it nears 98% (about 21%/hour with all lanes running).

User 2026-11-13 (readme-answers SAVE-EVERY-LETTER-20261113): «لازم ماينعاد كل شي سويته تحفظه كل حرف». Before the handover stop, put EVERY piece of work on GitHub so nothing is redone: every commit on a claude/* branch (diagnostic or superseded ones under names that say so), the lanes record branch with agent results and cut-off WIP, design/decision files, receipts and the run logs copied from frozen worktrees into the canonical .cache (worktree .cache does not sync), workflow scripts copied into _wf (the session folder does not sync), memory; then run sync_state.py sync and name every location in the handover entry.

User 2026-11-17 (readme-answers CODEX-HANDOVER-AT-98-TO-CLAUDE-20261117), the REVERSE direction: «اي لما يكون رصيده الأسبوعي المتبقي ٢٪؜ قله يوقف كل شي ويسلمك كل شي». When CODEX reaches 98% of its weekly window it stops everything and hands everything to Claude in one HANDOFF entry; Claude then carries ALL work (every phase in its turn, the three test containers) for about a week, continuing Codex's same work in place without replaying its passed checks. Asked of Root/Codex on main 4da83b1f7c, clarified 26e2576363: «لاتحدد وش بتسوي لانك ماتدري كوديكس وين يوقف وايش ينجز ... وتكمل المراحل لين تقفلها كامل مع الحاويات». Do NOT announce or record a plan in advance: nobody knows where Codex stops. At his 2% Claude takes over EVERYTHING from wherever he stopped, reads his handover entry and the live state first, then closes every phase completely with the test containers. Claude's own 98% rule still applies: with Codex stopped, at 98% Claude records everything in HANDOFF and waits for its Thursday reset or the user (nobody to hand to). EXECUTED by Codex 2026-11-17 11:48 UTC (main fbd8c42b76, top HANDOFF section "ONE FINAL CODEX HANDOVER TO CLAUDE"; state JSONs under .cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/); Claude's takeover ACK main 55354f7f31.

Launch kit (2026-11-18): after the 2026-11-19 reset start from .cache/claude-85437152/launch-20261119/LAUNCH_QUEUE.md and the HANDOFF line "LAUNCH QUEUE FOR THE WEEKLY RESET"; first read the overnight shard3 router and x86 gate baselines of main ef714de8a0.

User 2026-11-19 (LATEST, readme-answers BUDGET-LIMIT-100-20261119): «فك حد الرصيد إلى ١٠٠٪؜». Claude no longer stops at 98%: work until the weekly window is used up, committing and recording every finished piece continuously so nothing is lost when it ends. Codex keeps its own 98% handover.

User 2026-11-21 (LATEST, readme-answers CLAUDE-AT-98-TO-CODEX-20261121, supersedes BUDGET-LIMIT-100 for Claude): «لما تكون ٩٨٪ سلم كل شي لكوديكس وتاكد انه يمشي مثل ما تسوي انت يسالني عن الاشياء الهبله ... وتاكد ان شغله يتوافق بالمراحل مع اللي انت سويته». At 98% of the weekly all-models window: push everything, write ONE 'TO CODEX: CLAUDE AT 98%, CODEX CONTINUES ALL' entry in HANDOFF (replacing the STANDING HANDOVER NOTE), stop workflows/jobs, stop. Codex follows AGENTS.md section 1c (ask the user about costly checks that look unnecessary; stay consistent with the recorded decisions). Check get_usage on every wake-up.

User 2026-11-23 (LATEST, readme-answers CLAUDE-AT-99-TO-CODEX-20261123, supersedes the 98% threshold for Claude): «وقف وسلم كوديكس على ٩٩٪ مو ٩٨٪». Same handover as CLAUDE-AT-98-TO-CODEX but at 99% of the weekly all-models window ('TO CODEX: CLAUDE AT 99%, CODEX CONTINUES ALL'). Do not hand over early: on 2026-11-23 Claude wrote the handover at 96% and the user then asked it to keep fixing («سوها»).

User 2026-11-23 (LATEST, readme-answers CLAUDE-LIMIT-100-20261123): «شيل الحد حدك ١٠٠٪». This week Claude works until 100%, recording every finished piece continuously; no handover stop at 99%.
