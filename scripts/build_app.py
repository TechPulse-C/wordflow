#!/usr/bin/env python3
"""Inject the final CET-4 dataset into the single-file HTML app."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
template = (ROOT / "scripts" / "app_template.html").read_text(encoding="utf-8")
data = (ROOT / "data" / "wordflow_data.json").read_text(encoding="utf-8")
# Safely embed JSON inside <script>: escape characters that could end the tag or break JS parsing.
data = data.replace("&", "\\u0026").replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
marker = "/*__CET4_DATA__*/null"
assert template.count(marker) == 1, "data marker count mismatch"
html = template.replace(marker, data)
out = ROOT / "cet4-wordflow.html"
out.write_text(html, encoding="utf-8")
print(f"Wrote {out} ({out.stat().st_size / 1024:.1f} KB)")