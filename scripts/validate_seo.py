#!/usr/bin/env python3
"""Validate generated SEO pages and sitemap without external dependencies."""
import json
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from seo_location import is_specific_city, normalize_state

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://privatejobalert.in"
NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}

class HeadParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonicals = []
        self.descriptions = []
        self.titles = []
        self._title = False
        self._title_buffer = []
        self.h1_count = 0
        self.jsonld = []
        self._jsonld = False
        self._buffer = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "link" and attrs.get("rel", "").lower() == "canonical":
            self.canonicals.append(attrs.get("href", ""))
        if tag == "meta" and attrs.get("name", "").lower() == "description":
            self.descriptions.append(attrs.get("content", ""))
        if tag == "meta" and attrs.get("name", "").lower() == "robots":
            self.robots = getattr(self, "robots", [])
            self.robots.append(attrs.get("content", ""))
        if tag == "title":
            self._title = True
            self._title_buffer = []
        if tag == "h1":
            self.h1_count += 1
        if tag == "script" and attrs.get("type", "").lower() == "application/ld+json":
            self._jsonld = True
            self._buffer = []

    def handle_data(self, data):
        if self._title:
            self._title_buffer.append(data)
        if self._jsonld:
            self._buffer.append(data)

    def handle_endtag(self, tag):
        if tag == "title" and self._title:
            self.titles.append("".join(self._title_buffer).strip())
            self._title = False
            self._title_buffer = []
        if tag == "script" and self._jsonld:
            self.jsonld.append("".join(self._buffer))
            self._jsonld = False
            self._buffer = []

def fail(message):
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)

sitemap_path = ROOT / "sitemap.xml"
if not sitemap_path.is_file():
    fail("sitemap.xml is missing")
try:
    tree = ET.parse(sitemap_path)
except ET.ParseError as exc:
    fail(f"sitemap.xml is invalid XML: {exc}")

locations = [node.text or "" for node in tree.findall(".//sm:loc", NS)]

# Validate the dedicated JobPosting sitemap independently from the full-site sitemap.
# It is generated from live Supabase data after merge, so PR validation also checks
# that the canonical generator contains the generation logic when no artifact exists yet.
job_sitemap_path = ROOT / "job-sitemap.xml"
if job_sitemap_path.is_file():
    try:
        job_tree = ET.parse(job_sitemap_path)
    except ET.ParseError as exc:
        fail(f"job-sitemap.xml is invalid XML: {exc}")
    job_locations = [node.text or "" for node in job_tree.findall(".//sm:loc", NS)]
    if len(job_locations) != len(set(job_locations)):
        fail("job-sitemap.xml contains duplicate URLs")
    for job_url in job_locations:
        if job_url not in locations:
            fail(f"JobPosting URL is missing from sitemap.xml: {job_url}")
        job_path = ROOT / job_url[len(BASE):].lstrip("/") / "index.html"
        if not job_path.is_file():
            fail(f"job-sitemap.xml URL has no matching page: {job_url}")
        if '"@type": "JobPosting"' not in job_path.read_text(encoding="utf-8"):
            fail(f"job-sitemap.xml URL does not contain JobPosting JSON-LD: {job_url}")
else:
    generator_source = (ROOT / "scripts" / "generate_jobs.py").read_text(encoding="utf-8")
    if "job-sitemap.xml" not in generator_source or "job_sitemap_urls" not in generator_source:
        fail("job-sitemap.xml is missing and the generator has no dedicated sitemap logic")
if not locations:
    fail("sitemap.xml contains no URLs")
if len(locations) != len(set(locations)):
    fail("sitemap.xml contains duplicate URLs")
if any("/hr/" in url for url in locations):
    fail("Private HR redirect route must not be listed in the public sitemap")

for url in locations:
    if not url.startswith(BASE + "/") and url != BASE + "/":
        fail(f"URL is outside the configured site: {url}")
    path = url[len(BASE):].lstrip("/")
    target = ROOT / path / "index.html" if path.endswith("/") or not path else ROOT / path
    if url == BASE + "/":
        target = ROOT / "index.html"
    if not target.is_file():
        fail(f"sitemap URL has no matching published file: {url}")
    # Every sitemap URL must have crawlable metadata and a self-consistent canonical.
    parser = HeadParser()
    parser.feed(target.read_text(encoding="utf-8"))
    if len(parser.canonicals) != 1 or parser.canonicals[0] != url:
        fail(f"{target.relative_to(ROOT)} must have exactly one canonical matching sitemap URL")
    robots = getattr(parser, "robots", [])
    if len(robots) != 1 or any(token in robots[0].lower() for token in ("noindex", "none")):
        fail(f"{target.relative_to(ROOT)} must have exactly one indexable robots meta directive")
    if len(parser.titles) != 1 or not parser.titles[0]:
        fail(f"{target.relative_to(ROOT)} must have exactly one non-empty title")
    if len(parser.descriptions) != 1 or not 70 <= len(parser.descriptions[0]) <= 160:
        fail(f"{target.relative_to(ROOT)} must have one meta description between 70 and 160 characters")
    for raw in parser.jsonld:
        try:
            json.loads(raw)
        except json.JSONDecodeError as exc:
            fail(f"{target.relative_to(ROOT)} has invalid JSON-LD: {exc}")
    if not url.startswith(BASE + "/") and url != BASE + "/":
        fail(f"URL is outside the configured site: {url}")
    path = url[len(BASE):].lstrip("/")
    target = ROOT / path / "index.html" if path.endswith("/") or not path else ROOT / path
    if url == BASE + "/":
        target = ROOT / "index.html"
    if not target.is_file():
        fail(f"sitemap URL has no matching published file: {url}")

home_parser = HeadParser()
home_parser.feed((ROOT / "index.html").read_text(encoding="utf-8"))
jobs_index_parser = HeadParser()
jobs_index_parser.feed((ROOT / "jobs" / "index.html").read_text(encoding="utf-8"))
if len(home_parser.titles) != 1 or len(jobs_index_parser.titles) != 1:
    fail("Homepage and jobs index must each have exactly one title")
if home_parser.titles[0] == jobs_index_parser.titles[0]:
    fail("Homepage and jobs index must have unique title tags")
if len(jobs_index_parser.descriptions) != 1 or not 70 <= len(jobs_index_parser.descriptions[0]) <= 160:
    fail("jobs/index.html must have one meta description between 70 and 160 characters")

# Poster/share utility pages are not the canonical vacancy pages. Keep them
# out of search results; each active vacancy has its own generated, indexable URL.
poster_share_page = ROOT / "jobs" / "share.html"
if poster_share_page.is_file():
    poster_html = poster_share_page.read_text(encoding="utf-8")
    poster_parser = HeadParser()
    poster_parser.feed(poster_html)
    poster_robots = getattr(poster_parser, "robots", [])
    if len(poster_robots) != 1 or "noindex" not in poster_robots[0].lower():
        fail("jobs/share.html must remain noindex; individual vacancy pages are the indexable canonical URLs")

dashboard_page = ROOT / "unified-dashboard.html"
if dashboard_page.is_file():
    dashboard_parser = HeadParser()
    dashboard_parser.feed(dashboard_page.read_text(encoding="utf-8"))
    if dashboard_parser.h1_count != 1:
        fail("unified-dashboard.html must contain one semantic H1 heading")

# The dynamic share endpoint must not start with noindex: Google may inspect
# its initial HTML before the job data request and client-side metadata update.
share_page = ROOT / "jobs" / "view.html"
if share_page.is_file():
    share_html = share_page.read_text(encoding="utf-8")
    share_parser = HeadParser()
    share_parser.feed(share_html)
    robots = getattr(share_parser, "robots", [])
    if not robots or any("noindex" in value.lower() for value in robots):
        fail("jobs/view.html must not ship an initial noindex directive; valid active jobs set noindex only after data validation")

job_pages = sorted(p for p in (ROOT / "jobs").glob("*/index.html") if p.parent != ROOT / "jobs")
if not job_pages:
    fail("No generated individual job pages were found")

job_urls = {f"{BASE}/jobs/{page.parent.name}/" for page in job_pages}
if not job_urls.issubset(set(locations)):
    fail("One or more generated job pages are missing from sitemap.xml")

city_root = ROOT / "cities"
if city_root.exists():
    for city_page in city_root.glob("*/index.html"):
        city_html = city_page.read_text(encoding="utf-8")
        if len(re.findall(r"<article\b", city_html, flags=re.IGNORECASE)) < 3:
            fail(f"{city_page.relative_to(ROOT)} is a thin city page (minimum 3 active vacancies)")

# State landing pages must contain real listings and enough useful, state-specific guidance.
state_root = ROOT / "states"
if state_root.exists():
    for state_page in state_root.glob("*/index.html"):
        state_html = state_page.read_text(encoding="utf-8")
        state_parser = HeadParser()
        state_parser.feed(state_html)
        state_text = re.sub(r"<[^>]+>", " ", state_html)
        state_words = re.findall(r"[A-Za-z0-9]+", state_text)
        if len(re.findall(r"<article\b", state_html, flags=re.IGNORECASE)) < 3:
            fail(f"{state_page.relative_to(ROOT)} is a thin state page (minimum 3 active vacancies)")
        if len(state_words) < 150:
            fail(f"{state_page.relative_to(ROOT)} needs at least 150 words of useful state-specific content")
        if state_parser.h1_count != 1:
            fail(f"{state_page.relative_to(ROOT)} must contain exactly one H1 heading")
        if len(state_parser.canonicals) != 1 or not state_parser.canonicals[0].startswith(f"{BASE}/states/"):
            fail(f"{state_page.relative_to(ROOT)} must have one canonical on the primary domain")
        if len(state_parser.descriptions) != 1 or not 70 <= len(state_parser.descriptions[0]) <= 160:
            fail(f"{state_page.relative_to(ROOT)} must contain one meta description between 70 and 160 characters")

for page in job_pages:
    html = page.read_text(encoding="utf-8")
    parser = HeadParser()
    parser.feed(html)
    expected = f"{BASE}/jobs/{page.parent.name}/"
    if expected not in parser.canonicals:
        fail(f"{page.relative_to(ROOT)} has missing or incorrect canonical URL")
    if any("github.io" in canonical for canonical in parser.canonicals):
        fail(f"{page.relative_to(ROOT)} contains an obsolete GitHub Pages canonical URL")
    if parser.h1_count != 1:
        fail(f"{page.relative_to(ROOT)} must contain exactly one H1 heading")
    if len(parser.descriptions) != 1 or not 70 <= len(parser.descriptions[0]) <= 160:
        fail(f"{page.relative_to(ROOT)} must contain one meta description between 70 and 160 characters")
    schemas = []
    for raw in parser.jsonld:
        try:
            schemas.append(json.loads(raw))
        except json.JSONDecodeError as exc:
            fail(f"{page.relative_to(ROOT)} has invalid JSON-LD: {exc}")
    postings = [s for s in schemas if s.get("@type") == "JobPosting"]
    visible_text = re.sub(r"<[^>]+>", " ", html)
    description_words = re.findall(r"[A-Za-z0-9]+", visible_text)
    if len(postings) > 1:
        fail(f"{page.relative_to(ROOT)} must not contain duplicate JobPosting schemas")
    if postings:
        posting = postings[0]
        for field in ("title", "description", "datePosted", "hiringOrganization", "url"):
            if not posting.get(field):
                fail(f"{page.relative_to(ROOT)} JobPosting is missing {field}")
        if posting["url"] != expected:
            fail(f"{page.relative_to(ROOT)} JobPosting URL does not match its canonical URL")
        if len(re.findall(r"[A-Za-z0-9]+", str(posting.get("description") or ""))) < 30:
            fail(f"{page.relative_to(ROOT)} JobPosting description is too short")
        experience_requirements = posting.get("experienceRequirements") or {}
        if experience_requirements.get("monthsOfExperience") == 0:
            # A zero-month schema is valid only for a genuinely fresher/zero-experience role.
            # Catch the previous substring bug where "10 years" was misread as "0 year".
            visible_experience = re.sub(r"<[^>]+>", " ", html).lower()
            has_positive_experience = re.search(r"\\b[1-9]\\d*(?:\\.\\d+)?\\s*(?:-|to)?\\s*(?:[1-9]\\d*\\s*)?(?:year|yr|month|mo)\\b", visible_experience)
            is_fresher = re.search(r"\\b(fresher|no experience|entry[- ]level|0\\s*(?:-|to)?\\s*[12]?\\s*(?:year|yr|month|mo))\\b", visible_experience)
            if has_positive_experience and not is_fresher:
                fail(f"{page.relative_to(ROOT)} incorrectly marks a positive experience requirement as zero months")
        if posting.get("jobLocationType") == "TELECOMMUTE":
            if not posting.get("applicantLocationRequirements"):
                fail(f"{page.relative_to(ROOT)} remote JobPosting is missing applicantLocationRequirements")
        else:
            raw_locations = posting.get("jobLocation") or []
            job_locations = raw_locations if isinstance(raw_locations, list) else [raw_locations]
            if not job_locations:
                fail(f"{page.relative_to(ROOT)} JobPosting is missing jobLocation")
            for job_location in job_locations:
                address = (job_location or {}).get("address") or {}
                locality = address.get("addressLocality")
                if not is_specific_city(locality):
                    fail(f"{page.relative_to(ROOT)} JobPosting must use specific city names, not a state or ambiguous locality")
                if not address.get("addressCountry"):
                    fail(f"{page.relative_to(ROOT)} JobPosting is missing addressCountry")
                region = address.get("addressRegion")
                if region and normalize_state(region) != region:
                    fail(f"{page.relative_to(ROOT)} JobPosting addressRegion must be normalized: {region}")

# Legacy category aliases must never advertise the obsolete github.io host.
legacy_category_slugs = (
    "10th-pass-jobs-rajasthan", "12th-pass-jobs-rajasthan",
    "barmer-private-jobs", "bikaner-private-jobs",
    "fresher-jobs-rajasthan", "graduate-jobs-rajasthan",
    "jaipur-private-jobs", "jaisalmer-private-jobs",
    "jodhpur-private-jobs", "work-from-home-jobs-rajasthan",
    "private-jobs-india",
)
for slug in legacy_category_slugs:
    page = ROOT / "categories" / slug / "index.html"
    if not page.is_file():
        continue
    parser = HeadParser()
    parser.feed(page.read_text(encoding="utf-8"))
    expected = f"{BASE}/categories/{slug}/"
    if parser.canonicals != [expected]:
        fail(f"{page.relative_to(ROOT)} must have exactly one self-canonical on the primary domain")
    robots = getattr(parser, "robots", [])
    if len(robots) != 1 or "noindex" not in robots[0].lower():
        fail(f"{page.relative_to(ROOT)} must remain noindex until replaced by a substantive live category page")
    if any("github.io" in canonical for canonical in parser.canonicals):
        fail(f"{page.relative_to(ROOT)} contains an obsolete GitHub Pages canonical URL")

hub = HeadParser()
hub.feed((ROOT / "categories" / "index.html").read_text(encoding="utf-8"))
if hub.canonicals != [f"{BASE}/categories/"]:
    fail("categories/index.html must have one canonical pointing to the primary domain")
if len(getattr(hub, "robots", [])) != 1 or "noindex" in hub.robots[0].lower():
    fail("categories/index.html must remain indexable")
hub_html = (ROOT / "categories" / "index.html").read_text(encoding="utf-8")
hub_text = re.sub(r"<[^>]+>", " ", hub_html)
if len(re.findall(r"[A-Za-z0-9]+", hub_text)) < 150:
    fail("categories/index.html must provide at least 150 words of useful category guidance")

editorial_policy_page = ROOT / "editorial-policy" / "index.html"
if editorial_policy_page.is_file() and f"{BASE}/editorial-policy/" not in locations:
    fail("editorial-policy/index.html must be included in sitemap.xml")

post_pages = sorted((ROOT / "posts").glob("*/index.html")) if (ROOT / "posts").exists() else []
post_urls = {f"{BASE}/posts/{page.parent.name}/" for page in post_pages}
if not post_urls.issubset(set(locations)):
    fail("One or more generated public post pages are missing from sitemap.xml")

for page in post_pages:
    html = page.read_text(encoding="utf-8")
    parser = HeadParser()
    parser.feed(html)
    expected = f"{BASE}/posts/{page.parent.name}/"
    if expected not in parser.canonicals:
        fail(f"{page.relative_to(ROOT)} has missing or incorrect canonical URL")
    if parser.h1_count != 1:
        fail(f"{page.relative_to(ROOT)} must contain exactly one H1 heading")
    if len(parser.descriptions) != 1 or not 70 <= len(parser.descriptions[0]) <= 160:
        fail(f"{page.relative_to(ROOT)} must contain one meta description between 70 and 160 characters")
    schemas = []
    for raw in parser.jsonld:
        try:
            schemas.append(json.loads(raw))
        except json.JSONDecodeError as exc:
            fail(f"{page.relative_to(ROOT)} has invalid JSON-LD: {exc}")
    social = [s for s in schemas if s.get("@type") == "SocialMediaPosting"]
    if len(social) != 1:
        fail(f"{page.relative_to(ROOT)} must contain exactly one SocialMediaPosting schema")
    for field in ("headline", "articleBody", "datePublished", "publisher", "mainEntityOfPage"):
        if not social[0].get(field):
            fail(f"{page.relative_to(ROOT)} SocialMediaPosting is missing {field}")
    if social[0]["mainEntityOfPage"] != expected:
        fail(f"{page.relative_to(ROOT)} SocialMediaPosting URL does not match its canonical URL")

print(f"SEO validation passed: {len(job_pages)} job pages, {len(post_pages)} public post pages, {len(locations)} unique sitemap URLs.")
