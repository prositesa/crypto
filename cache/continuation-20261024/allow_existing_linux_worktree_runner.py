from pathlib import Path
root=Path("C:/Users/NSDAA/CRYPTO");a=root/".cache/continuation-20261024/run_pinned_focused_leg.py";b=a.with_name("run_pinned_focused_leg_v2.py");assert not b.exists();s=a.read_text()
old='assert a.is_relative_to(root/".cache/continuation-20261024") and tree.is_relative_to(root)'
new='assert a.is_relative_to(root/".cache/continuation-20261024") and (tree.is_relative_to(root) or tree==Path("C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO").resolve())'
assert s.count(old)==1;b.write_text(s.replace(old,new,1),encoding="utf-8",newline="\n");print("AddedonlytheexistingapprovedLinuxworktree; originalearlyassertionran0tests/no productfailure.",flush=True)