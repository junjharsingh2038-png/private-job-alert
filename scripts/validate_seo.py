#!/usr/bin/env python3
"""Validate every public HTML URL listed in sitemap.xml and its local links."""
import json
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, unquote

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://privatejobalert.in"
NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}

class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.titles = []
        self.canonicals = []
        self.descriptions = []
        self.robots = []
        self.h1_count = 0
        self.jsonld = []
        self.links = []
        self._title = False
        self._jsonld = False
        self._buffer = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "title":
            self._title = True
            self._buffer = []
        elif tag == "link" and "canonical" in attrs.get("rel", "").lower().split():
            self.canonicals.append(attrs.get("href", ""))
        elif tag == "meta":
            name = attrs.get("name", "").lower()
            if name == "description":
                self.descriptions.append(attrs.get("content", ""))
            elif name == "robots":
                self.robots.append(attrs.get("content", ""))
        elif tag == "h1":
            self.h1_count += 1
        elif tag == "a":
            href = attrs.get("href", "").strip()
            if href:
                self.links.append(href)
        elif tag == "script" and attrs.get("type", "").lower() == "application/ld+json":
            self._jsonld = True
            self._buffer = []

    def handle_data(self, data):
        if self._title or self._jsonld:
            self._buffer.append(data)

    def handle_endtag(self, tag):
        if tag == "title" and self._title:
            self.titles.append("".join(self._buffer).strip())
            self._title = False
            self._buffer = []
        elif tag == "script" and self._jsonld:
            self.jsonld.append("".join(self._buffer))
            self._jsonld = False
            self._buffer = []

def fail(message):
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)

def page_path(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != "privatejobalert.in":
        fail(f"URL is outside HTTPS site origin: {url}")
    relative = unquote(parsed.path).lstrip("/")
    if not relative or parsed.path.endswith("/"):
        relative = (relative.rstrip("/") + "/index.html").lstrip("/")
    target = (ROOT / relative).resolve()
    if ROOT.resolve() not in target.parents and target != ROOT.resolve():
        fail(f"URL resolves outside repository: {url}")
    return target

sitemap_path = ROOT / "sitemap.xml"
if not sitemap_path.is_file():
    fail("sitemap.xml is missing")
try:
    tree = ET.parse(sitemap_path)
except ET.ParseError as exc:
    fail(f"sitemap.xml is invalid XML: {exc}")

locations = [node.text or "" for node in tree.findall(".//sm:loc", NS)]
if not locations:
    fail("sitemap.xml contains no URLs")
if len(locations) != len(set(locations)):
    fail("sitemap.xml contains duplicate URLs")
if any("/hr/" in url for url in locations):
    fail("Private HR redirect route must not be listed in the public sitemap")

warnings = []
checked_links = 0
for url in locations:
    target = page_path(url)
    if not target.is_file():
        fail(f"sitemap URL has no matching published file: {url}")
    if target.suffix.lower() not in (".html", ".htm"):
        fail(f"sitemap URL is not an HTML page: {url}")

    html = target.read_text(encoding="utf-8")
    parser = PageParser()
    parser.feed(html)
    label = str(target.relative_to(ROOT))

    if len(parser.titles) != 1 or not parser.titles[0]:
        fail(f"{label} must contain exactly one non-empty title")
    if len(parser.canonicals) != 1 or parser.canonicals[0] != url:
        fail(f"{label} must have exactly one canonical matching sitemap URL")
    if len(parser.descriptions) != 1 or not parser.descriptions[0].strip():
        fail(f"{label} must contain exactly one non-empty meta description")
    description_length = len(parser.descriptions[0].strip())
    if not 70 <= description_length <= 160:
        warnings.append(f"{label}: meta description is {description_length} characters (recommended 70-160)")
    if parser.h1_count != 1:
        fail(f"{label} must contain exactly one H1 heading")
    robots = ",".join(parser.robots).lower().replace(" ", "")
    if "noindex" in robots:
        fail(f"{label} is in sitemap but marked noindex")

    parsed_schemas = []
    for raw in parser.jsonld:
        try:
            parsed_schemas.append(json.loads(raw))
        except json.JSONDecodeError as exc:
            fail(f"{label} has invalid JSON-LD: {exc}")

    if "/jobs/" in url and url.rstrip("/") != f"{BASE}/jobs":
        postings = [s for s in parsed_schemas if isinstance(s, dict) and s.get("@type") == "JobPosting"]
        if len(postings) != 1:
            fail(f"{label} must contain exactly one JobPosting schema")
        posting = postings[0]
        for field in ("title", "description", "datePosted", "hiringOrganization", "url"):
            if not posting.get(field):
                fail(f"{label} JobPosting is missing {field}")
        if posting["url"] != url:
            fail(f"{label} JobPosting URL does not match its sitemap/canonical URL")

    # Validate same-site links when they point to a local file/page.
    for href in parser.links:
        parsed = urlsplit(href)
        if parsed.scheme or parsed.netloc:
            if parsed.netloc not in ("", "privatejobalert.in"):
                continue
            if parsed.scheme and parsed.scheme not in ("http", "https"):
                continue
        elif href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        path = unquote(parsed.path)
        if not path:
            continue
        if parsed.netloc == "privatejobalert.in" or path.startswith("/"):
            local = (ROOT / path.lstrip("/"))
        else:
            local = target.parent / path
        local = local.resolve()
        if ROOT.resolve() not in local.parents and local != ROOT.resolve():
            fail(f"{label} contains a link outside repository: {href}")
        if local.is_dir():
            local = local / "index.html"
        if path.endswith("/") and not local.is_file():
            fail(f"{label} contains a broken local link: {href}")
        if local.suffix.lower() in (".html", ".htm") and not local.is_file():
            fail(f"{label} contains a broken local link: {href}")
        checked_links += 1

robots_path = ROOT / "robots.txt"
if not robots_path.is_file():
    fail("robots.txt is missing")
robots_text = robots_path.read_text(encoding="utf-8")
if "User-agent:" not in robots_text or "Sitemap:" not in robots_text:
    fail("robots.txt must declare User-agent and Sitemap")
if f"Sitemap: {BASE}/sitemap.xml" not in robots_text:
    fail("robots.txt does not point to the configured sitemap")

job_pages = sorted(p for p in (ROOT / "jobs").glob("*/index.html") if p.parent != ROOT / "jobs")
job_urls = {f"{BASE}/jobs/{page.parent.name}/" for page in job_pages}
if not job_pages:
    fail("No generated individual job pages were found")
if not job_urls.issubset(set(locations)):
    fail("One or more generated job pages are missing from sitemap.xml")

for directory in ("cities", "states"):
    root = ROOT / directory
    if root.exists():
        for landing in root.glob("*/index.html"):
            count = len(re.findall(r"<article\b", landing.read_text(encoding="utf-8"), flags=re.IGNORECASE))
            if count < 3:
                fail(f"{landing.relative_to(ROOT)} is a thin landing page ({count} vacancies; minimum 3)")
            landing_url = f"{BASE}/{directory}/{landing.parent.name}/"
            if landing_url not in locations:
                fail(f"{landing.relative_to(ROOT)} is missing from sitemap.xml")

if warnings:
    print("WARNINGS:")
    for warning in warnings:
        print(f"WARNING: {warning}")
print(f"SEO validation passed: {len(locations)} sitemap pages, {len(job_pages)} individual job pages, {checked_links} local links checked.")
