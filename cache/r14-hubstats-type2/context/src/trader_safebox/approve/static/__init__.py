"""The frozen static assets of the safe-box page (index.html, pair.html, app.css, app.js): data.

Owner document: .cache/si-design/PLAN.md 4.8 (frozen static assets: plain Arabic HTML, CSS and
    JS, no framework, RTL, phone first) and task SI8. ``approve/web.py`` reads each asset by name
    when its ``Page`` is built, and pyproject's package-data ships each one by name; this module
    holds no code, so the directory is a regular package and never an implicit namespace.
"""
