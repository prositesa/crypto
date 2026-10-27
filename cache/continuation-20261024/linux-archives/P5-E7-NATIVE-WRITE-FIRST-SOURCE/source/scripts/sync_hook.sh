#!/bin/sh
# Claude Code hook (SessionStart and Stop): sync the project with scripts/sync_state.py.
#
# Usage: sh scripts/sync_hook.sh start|stop
#
# Runs "sync_state.py hook <phase>" for $CLAUDE_PROJECT_DIR (fallback: the repository this script
# lives in) with the first interpreter that starts: /c/Python314/python.exe (the laptop, Git Bash),
# then python3, then python. POSIX sh, so it also runs under Git Bash on Windows. It prints at most
# 25 lines and ALWAYS exits 0: a sync problem is reported, it never blocks a session.

phase=${1:-start}
case "$phase" in
    start | stop) ;;
    *) phase=start ;;
esac

dir=${CLAUDE_PROJECT_DIR:-}
if [ -z "$dir" ]; then
    dir=$(CDPATH='' cd -- "$(dirname -- "$0")/.." 2>/dev/null && pwd) || dir=
fi
script="$dir/scripts/sync_state.py"

python=
for candidate in /c/Python314/python.exe python3 python; do
    if "$candidate" -c '' >/dev/null 2>&1; then
        python=$candidate
        break
    fi
done

if [ -z "$python" ]; then
    echo "sync: no Python interpreter found, skipped"
elif [ ! -f "$script" ]; then
    echo "sync: $script not found, skipped"
else
    "$python" -I "$script" hook "$phase" --repo "$dir" 2>&1 | head -n 25
fi
exit 0
