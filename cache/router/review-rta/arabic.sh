# runs inside the container as trader; prints PASS/FAIL lines for UTF-8 Arabic handling
W=$(python3 -c 'print("مرحبا بالعالم")')   # "marhaba bil-alam"
EXPECT_HEX="d985d8b1d8add8a8d8a720d8a8d8a7d984d8b9d8a7d984d985"
hex() { od -An -tx1 | tr -d ' \n'; }
chk() { if [ "$2" = "$3" ]; then echo "PASS $1"; else echo "FAIL $1 (got [$2] want [$3])"; fi; }
echo "env: LANG=$LANG LC_ALL=${LC_ALL-unset} LC_CTYPE=${LC_CTYPE-unset} PYTHONUTF8=$PYTHONUTF8 TZ=$TZ"
chk "python print, piped stdout"      "$(python3 -c 'print("مرحبا بالعالم")' | hex)" "${EXPECT_HEX}0a"
chk "python stdio/fs/locale encodings" "$(python3 -c 'import sys,locale;print(sys.stdout.encoding, sys.stdin.encoding, sys.getfilesystemencoding(), locale.getpreferredencoding(), sys.flags.utf8_mode)')" "utf-8 utf-8 utf-8 utf-8 1"
chk "python len() of 13-char text"    "$(printf '%s' "$W" | python3 -c 'import sys;print(len(sys.stdin.read()))')" "13"
chk "python open() default encoding"  "$(printf '%s' "$W" > /data/ar.txt; python3 -c 'print(open("/data/ar.txt").read()[::-1][:1].encode().hex())')" "d985"
chk "shell printf bytes"              "$(printf '%s' "$W" | hex)" "$EXPECT_HEX"
chk "wc -m counts characters"         "$(printf '%s' "$W" | wc -m)" "13"
chk "bash \${#var} counts characters"  "$(bash -c 'v=$1; echo ${#v}' _ "$W")" "13"
chk "dash/sh printf %s roundtrip"     "$(sh -c 'printf "%s" "$1"' _ "$W" | hex)" "$EXPECT_HEX"
chk "Arabic file name in /data"       "$(touch "/data/$W.txt" && ls /data | grep -c "^$W.txt$")" "1"
chk "ls shows the name unescaped (pipe)" "$(ls /data | grep "$W" | hex)" "${EXPECT_HEX}2e7478740a"
chk "grep -o . splits into 13 chars"  "$(printf '%s' "$W" | grep -o . | wc -l)" "13"
chk "sqlite3 stores and returns it"   "$(sqlite3 /data/ar.db "drop table if exists t; create table t(s); insert into t values('$W'); select length(s), hex(s) from t;")" "13|$(echo $EXPECT_HEX | tr a-f A-F)"
chk "node prints it"                  "$(node -e 'console.log("مرحبا بالعالم")' | hex)" "${EXPECT_HEX}0a"
chk "node string length"              "$(node -e 'console.log(process.argv[1].length)' "$W")" "13"
chk "login shell (bash -l) printf"    "$(bash -lc 'printf "%s" "$1"; echo " $LANG $PYTHONUTF8"' _ "$W" | hex)" "${EXPECT_HEX}20432e5554462d382031"
tmux kill-server 2>/dev/null
tmux new-session -d -s ar -x 120 -y 5 "printf '%s\n' '$W'; python3 -c 'print(\"مرحبا\")'; sleep 5"; sleep 2
chk "tmux pane shows it (capture-pane)" "$(tmux capture-pane -p -t ar | head -2 | tr '\n' '|' | hex)" "${EXPECT_HEX}7cd985d8b1d8add8a8d8a77c"
tmux kill-server 2>/dev/null
rm -f /data/ar.txt /data/ar.db "/data/$W.txt"
