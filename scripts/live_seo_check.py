#!/usr/bin/env python3
"""Live crawlability monitor for every URL in the production sitemap."""
import json
import re
import sys
import urllib.request
import urllib.error
import time
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from seo_location import is_specific_city, normalize_state

BASE = "https://privatejobalert.in"
SITEMAP = BASE + "/sitemap.xml"
NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}

class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonical = []
        self.robots = []
        self.title = []
        self.description = []
        self.jsonld = []
        self._title = False
        self._jsonld = False
        self._buf = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "link" and a.get("rel", "").lower() == "canonical":
            self.canonical.append(a.get("href", ""))
        if tag == "meta" and a.get("name", "").lower() == "robots":
            self.robots.append(a.get("content", ""))
        if tag == "meta" and a.get("name", "").lower() == "description":
            self.description.append(a.get("content", ""))
        if tag == "title":
            self._title, self._buf = True, []
        if tag == "script" and a.get("type", "").lower() == "application/ld+json":
            self._jsonld, self._buf = True, []
    def handle_data(self, data):
        if self._title or self._jsonld:
            self._buf.append(data)
    def handle_endtag(self, tag):
        if tag == "title" and self._title:
            self.title.append("".join(self._buf).strip())
            self._title, self._buf = False, []
        if tag == "script" and self._jsonld:
            self.jsonld.append("".join(self._buf))
            self._jsonld, self._buf = False, []

def get(url):
    """Retry transient CDN/origin failures before flagging a public URL as unavailable."""
    req = urllib.request.Request(url, headers={"User-Agent": "PrivateJobAlert-SEO-Monitor/1.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=35) as response:
                return response.status, response.headers, response.read()
        except urllib.error.HTTPError as exc:
            # 429 and 5xx responses may be short-lived edge/origin errors.
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
            retry_after = exc.headers.get("Retry-After")
            try:
                delay = min(max(float(retry_after), 0), 10) if retry_after else 2 ** (attempt + 1)
            except (TypeError, ValueError):
                delay = 2 ** (attempt + 1)
            time.sleep(delay)
        except (urllib.error.URLError, TimeoutError):
            if attempt == 2:
                raise
            time.sleep(2 ** (attempt + 1))
    raise RuntimeError(f"Could not fetch {url} after retries")

errors, checked = [], 0
try:
    status, headers, body = get(SITEMAP)
    if status != 200:
        raise RuntimeError(f"Sitemap returned HTTP {status}")
    root = ET.fromstring(body)
    urls = [n.text.strip() for n in root.findall(".//sm:loc", NS) if n.text]
    if not urls:
        raise RuntimeError("Sitemap contains no URLs")
    if len(urls) != len(set(urls)):
        raise RuntimeError("Sitemap contains duplicate URLs")
    for url in urls:
        if not url.startswith(BASE + "/"):
            errors.append(f"External or unexpected sitemap URL: {url}")
            continue
        try:
            code, response_headers, raw = get(url)
            checked += 1
            if code != 200:
                errors.append(f"HTTP {code}: {url}")
                continue
            html = raw.decode("utf-8", "replace")
            parser = PageParser()
            parser.feed(html)
            xrobots = response_headers.get("X-Robots-Tag", "").lower()
            robots = " ".join(parser.robots).lower()
            if "noindex" in xrobots or "none" in xrobots or "noindex" in robots or "none" in robots:
                errors.append(f"Indexing blocked by robots directive: {url}")
            if parser.canonical != [url]:
                errors.append(f"Canonical missing, duplicate, or mismatched: {url}")
            if len(parser.title) != 1 or not parser.title[0]:
                errors.append(f"Missing or duplicate title: {url}")
            if len(parser.description) != 1 or not 70 <= len(parser.description[0]) <= 160:
                errors.append(f"Missing/invalid meta description: {url}")
            parsed_schemas = []
            for raw_schema in parser.jsonld:
                try:
                    parsed = json.loads(raw_schema)
                    if isinstance(parsed, dict):
                        parsed_schemas.append(parsed)
                except json.JSONDecodeError:
                    errors.append(f"Invalid JSON-LD: {url}")
                    break
            if re.fullmatch(re.escape(BASE) + r"/jobs/[a-z0-9-]+/", url):
                postings = [schema for schema in parsed_schemas if schema.get("@type") == "JobPosting"]
                if len(postings) > 1:
                    errors.append(f"Duplicate JobPosting structured data: {url}")
                for posting in postings:
                    if posting.get("jobLocationType") == "TELECOMMUTE":
                        if not posting.get("applicantLocationRequirements"):
                            errors.append(f"Remote JobPosting is missing applicantLocationRequirements: {url}")
                    else:
                        raw_locations = posting.get("jobLocation") or []
                        job_locations = raw_locations if isinstance(raw_locations, list) else [raw_locations]
                        if not job_locations:
                            errors.append(f"JobPosting is missing jobLocation: {url}")
                        for job_location in job_locations:
                            address = (job_location or {}).get("address") or {}
                            locality = address.get("addressLocality")
                            if not is_specific_city(locality):
                                errors.append(f"JobPosting uses a state or ambiguous locality instead of one city: {url}")
                            if not address.get("addressCountry"):
                                errors.append(f"JobPosting is missing addressCountry: {url}")
                            region = address.get("addressRegion")
                            if region and normalize_state(region) != region:
                                errors.append(f"JobPosting addressRegion is not normalized ({region}): {url}")
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            errors.append(f"Fetch/parse failure for {url}: {exc}")
    print(json.dumps({"sitemap_urls": len(urls), "pages_checked": checked, "errors": errors}, indent=2))
except Exception as exc:
    errors.append(f"Monitor could not complete: {exc}")
    print(json.dumps({"pages_checked": checked, "errors": errors}, indent=2))
if errors:
    print(f"SEO LIVE CHECK FAILED: {len(errors)} issue(s)", file=sys.stderr)
    sys.exit(1)
print(f"SEO LIVE CHECK PASSED: {checked} sitemap pages returned HTTP 200 and passed metadata checks.")
