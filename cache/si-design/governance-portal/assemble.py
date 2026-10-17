import sys, re, pathlib
src = pathlib.Path(sys.argv[1])
here = pathlib.Path(sys.argv[2])
s = src.read_text(encoding="utf-8")
head = s[: s.index("  <main ")]
head = head.replace("<title>التعلم والمختبر - بوابة المتداول</title>", "<title>التطوير الذاتي - بوابة المتداول</title>")
active = 'aria-current="page" style="display: flex; align-items: center; gap: 12px; min-height: 44px; padding: 0 12px; border-radius: 10px; background: #E6E1D6; color: #1F1E1B; font-weight: 600; text-decoration: none;"'
plain = 'style="display: flex; align-items: center; gap: 12px; min-height: 44px; padding: 0 12px; border-radius: 10px; color: #33312C; text-decoration: none;"'
assert head.count(active) == 1, head.count(active)
head = head.replace(active, plain)
# insert SI item after the Learning link
anchor = "        التعلم والمختبر\n      </a>\n"
assert head.count(anchor) == 1
si_item = (
    anchor +
    '      <a href="SelfImprove.dc.html" ' + active + '>\n'
    '        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.6 2.6-2.4-.6-.6-2.4z"></path></svg>\n'
    '        <span style="flex: 1;">التطوير الذاتي</span>\n'
    '        <span aria-label="طلب واحد ينتظرك" style="min-width: 22px; height: 22px; padding: 0 6px; box-sizing: border-box; display: flex; align-items: center; justify-content: center; border-radius: 999px; background: #B7791F; color: #FFFFFF; font-size: 12px; font-weight: 700;">1</span>\n'
    '      </a>\n'
)
head = head.replace(anchor, si_item)
main = (here / "si_main.part.html").read_text(encoding="utf-8")
script = (here / "si_script.part.js").read_text(encoding="utf-8")
out = head + main + script
(here / "SelfImprove.dc.html").write_text(out, encoding="utf-8", newline="\n")
print(len(out.splitlines()), "lines")
