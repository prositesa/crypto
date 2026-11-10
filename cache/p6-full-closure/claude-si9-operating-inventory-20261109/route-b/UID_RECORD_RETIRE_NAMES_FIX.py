from pathlib import Path
p = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_b4e3c3ee-52a-1/docs/HANDOFF.md")
lines = p.read_text(encoding="utf-8").splitlines()
hits = [i for i, line in enumerate(lines) if line.startswith("ANSWER 2026-11-10 UID/uid_peer_causal_repair /win-naji: CLAIM BEFORE SOURCEEDIT Root actualDIAG")]
assert len(hits) == 1
lines[hits[0]] = "ANSWER 2026-11-10 UID/uid_peer_causal_repair /win-naji: Actual637delta61 remains60PASS1FAIL/CLEAN/result5f75457b; child6/file1PASS. NARROW SOURCE successor authored ONLY_retire foreignaggregate sorted(set(originalowned+O6+transfer)) +actualASTpinda70b272/135asserts. Everyguard/call/order/testpayload/assertion unchanged. Wholemodulebytes+AST inverse4751d1b4/static2GREEN and ONLY originalfailedHOSTFakeOs subject returned(no tests import/native/60replay). Finaltinyfreeze/push now; Root actualfailed1 +current61pathaffectedx86A/B next, notoldfb91qualification. Historical637packet93d30d18/driver2pass9DATA/reviewc9b9miss/actualRED retained. Source-heldafterfreeze; E11alone KIT U1-config-IDfix with637pre-fixKITzip964bc7b4 historical/nevertransported, finalrebind aftersuccessor. UID independentreadonlyKITreview resumesafterfreeze, noPG/native/router/useract/window/wholecontainerexit claim; fullP6/actualRootACK/cleanup OPEN."
row = [i for i, line in enumerate(lines) if line.startswith("| P6 SI9 authenticated initialization and recovery |")]
assert len(row) == 1
lines[row[0]] = "| P6 SI9 authenticated initialization and recovery | Root coordinator; UID/uid_peer_causal_repair RouteB source-driver /win-naji; E11 KIT /Recon review | Actual637delta61:60PASS1FAIL/CLEAN child6/file1PASS. Tiny sorteduniqueaggregate+ASTda70/135, inverse4751/static2GREEN/originalfailedHOST only. Freeze now; Rootfailed1/currentaffectedx86A/B, no60replay. E11KIT U1-IDfix separate; UIDreadonlyreview resumes. No fullREADY/window/RootACK. |"
summary = [i for i, line in enumerate(lines) if line.startswith("- سُلّمت حزمة مصدر RouteB الثابتة")]
assert len(summary) == 1
lines[summary[0]] = "- فحص RouteB الفعلي عند Root أعطى٦٠ نجاحًا وفشلًا واحدًا في تكرار أسماء الرفض، مع بقاء الرفض وحفظ الملفات صحيحين. أُصلح تجميع الأسماء فقط وحُفظت الحواجز والاختبار؛ إعادة الفشل وحده والفحص المتأثر عند Root، ومراجعة KIT باقية. لا قبول مرحلة أو إجراء للمؤلف على الراوتر."
p.write_text("\n".join(lines) + "\n", encoding="utf-8")
