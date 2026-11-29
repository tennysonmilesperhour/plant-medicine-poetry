#!/usr/bin/env python3
"""Check that the static site's HTML, sitemap and robots.txt are well formed."""
import json
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ORIGIN = "https://plantmedicinepoetry.com"
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
errors = []


class Checker(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.meta = {}
        self.title = False
        self.ld = False
        self.ld_text = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            self.meta[a.get("property") or a.get("name")] = a.get("content")
        if tag == "script" and a.get("type") == "application/ld+json":
            self.ld = True
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if not self.stack or self.stack[-1] != tag:
            errors.append(f"unbalanced </{tag}>, open: {self.stack[-3:]}")
            if tag in self.stack:
                while self.stack and self.stack.pop() != tag:
                    pass
            return
        self.stack.pop()
        if tag == "script" and self.ld:
            self.ld = False

    def handle_data(self, data):
        if self.ld:
            self.ld_text += data


pages = sorted(ROOT.glob("*.html"))
if not pages:
    errors.append("no HTML files found")
for page in pages:
    c = Checker()
    c.feed(page.read_text(encoding="utf-8"))
    if c.stack:
        errors.append(f"{page.name}: unclosed tags {c.stack}")
    if c.ld_text:
        try:
            json.loads(c.ld_text)
        except ValueError as e:
            errors.append(f"{page.name}: invalid JSON-LD ({e})")
    if page.name == "index.html":
        for key in ("og:title", "og:description", "og:image", "twitter:card"):
            if not c.meta.get(key):
                errors.append(f"index.html: missing {key}")
        image = c.meta.get("og:image") or ""
        if image.startswith(ORIGIN + "/") and not (ROOT / image[len(ORIGIN) + 1:]).is_file():
            errors.append(f"index.html: og:image file not in repo: {image}")

try:
    tree = ET.parse(ROOT / "sitemap.xml")
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [e.text.strip() for e in tree.getroot().findall("s:url/s:loc", ns)]
    if not locs:
        errors.append("sitemap.xml has no <loc> entries")
    for loc in locs:
        if not loc.startswith(ORIGIN + "/"):
            errors.append(f"sitemap.xml: unexpected origin {loc}")
            continue
        path = loc[len(ORIGIN) + 1:]
        if path and not (ROOT / path).exists() and not (ROOT / (path.rstrip("/") + ".html")).exists():
            errors.append(f"sitemap.xml: no file for {loc}")
except (ET.ParseError, OSError) as e:
    errors.append(f"sitemap.xml: {e}")

robots = (ROOT / "robots.txt").read_text(encoding="utf-8")
if not re.search(r"^Sitemap:\s*" + re.escape(ORIGIN) + r"/sitemap\.xml\s*$", robots, re.M):
    errors.append("robots.txt: missing Sitemap line")

for f in ROOT.rglob("*"):
    if f.suffix in {".html", ".xml", ".txt", ".md", ".yml", ".py", ".js", ".css"} and ".git" not in f.parts:
        if re.search("[" + chr(0x2013) + chr(0x2014) + "]", f.read_text(encoding="utf-8")):
            errors.append(f"{f.relative_to(ROOT)}: contains an em or en dash")

if errors:
    print("\n".join(errors))
    sys.exit(1)
print(f"ok: {len(pages)} page(s), sitemap and robots.txt look good")
