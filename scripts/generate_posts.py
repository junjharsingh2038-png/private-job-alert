#!/usr/bin/env python3
"""Generate crawlable, per-post SEO pages for approved public community posts."""
import json
import re
import os
import subprocess
import shutil
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html import escape, unescape
from pathlib import Path

BASE = "https://privatejobalert.in"
SUPABASE_URL = "https://rlidcatrwonemshwzafp.supabase.co"
SUPABASE_KEY = "sb_publishable_ocJhWyfPg9rVhYROn_Vj0Q_DSSgxeuE"
ROOT = Path(__file__).resolve().parents[1]
POSTS_DIR = ROOT / "posts"
POSTS_DIR.mkdir(exist_ok=True)
SITEMAP = ROOT / "sitemap.xml"
FEED = ROOT / "public-community-feed-20261214.js"

def fetch(table, params, page_size=1000):
    """Fetch all matching rows using Supabase range pagination."""
    rows = []
    offset = 0
    while True:
        page_params = dict(params)
        page_params["limit"] = str(page_size)
        query = urllib.parse.urlencode(page_params)
        request = urllib.request.Request(
            f"{SUPABASE_URL}/rest/v1/{table}?{query}",
            headers={
                "apikey": SUPABASE_KEY,
                "Authorization": f"Bearer {SUPABASE_KEY}",
                "Range-Unit": "items",
                "Range": f"{offset}-{offset + page_size - 1}",
            },
        )
        with urllib.request.urlopen(request, timeout=45) as response:
            batch = json.loads(response.read().decode("utf-8"))
        if not isinstance(batch, list):
            raise RuntimeError(f"Supabase returned a non-list response for {table}; refusing an incomplete post sync.")
        rows.extend(batch)
        print(f"Supabase {table}: fetched {len(rows)} rows so far.")
        if len(batch) < page_size:
            break
        offset += page_size
    return rows

posts = fetch("social_posts", {
    "select": "id,author_id,content,image_url,created_at,moderation_status",
    "moderation_status": "eq.approved",
    "order": "created_at.desc,id.asc",
})
# Publish every non-empty approved public post. Empty/deleted records are not content pages.
posts = [p for p in posts if str(p.get("content") or "").strip()]
print(f"Approved public posts eligible for SEO pages: {len(posts)}")

def plain_text(value):
    value = re.sub(r"(?i)<br\s*/?>", " ", str(value or ""))
    value = re.sub(r"<[^>]+>", " ", value)
    value = unescape(value)
    return re.sub(r"\s+", " ", value).strip()

def make_title(content):
    lines = [re.sub(r"\s+", " ", x).strip() for x in str(content or "").splitlines() if x.strip()]
    first = re.sub(r"^[^\w]+", "", lines[0] if lines else "Public Career Update", flags=re.UNICODE).strip()
    # Prefer the actual role or vacancy phrase over promotional opening copy.
    for line in lines[:15]:
        candidate = re.sub(r"^[^\w]+", "", line, flags=re.UNICODE).strip()
        hiring_prefix = re.match(r"(?i)^we\s+are\s+hiring\s*[|:–-]+\s*(.+)$", candidate)
        if hiring_prefix and hiring_prefix.group(1).strip():
            first = hiring_prefix.group(1).strip()
            break
        if re.search(r"(?i)\bCFD\s+ENGINEER\b", candidate) and re.search(r"(?i)INTERNSHIP", candidate):
            first = candidate
            break
    generic = {"we are hiring", "we're hiring", "hiring", "job update", "public post"}
    if first.lower().rstrip("!:.") in generic and len(lines) > 1:
        first = re.sub(r"^[^\w]+", "", lines[1], flags=re.UNICODE).strip()
    first = re.sub(r"\s+", " ", first).strip(" |:-")
    lower = first.lower()
    if "cfd engineer" in lower and "internship" in lower:
        first = "CFD Engineer Internship"
    elif "jewellery industry" in lower and "chirawa" in lower:
        first = "Jewellery Hiring in Chirawa"
    elif "store manager" in lower:
        first = "Store Manager Hiring in Ahmedabad"
    elif "site engineer" in lower:
        first = "Site Engineer Jobs in Ahmedabad"
    if len(first) > 38:
        first = first[:35].rsplit(" ", 1)[0].rstrip(" -|,:;") + "..."
    return (first or "Public Career Update") + " | Private Job Alert"

def make_description(content):
    text = plain_text(content)
    text = re.sub(r"#\w+", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > 155:
        text = text[:152].rsplit(" ", 1)[0].rstrip(" ,.;:-") + "..."
    if len(text) < 70:
        text += " Read this public update on Private Job Alert."
    return text[:160]

def page(post):
    pid = str(post["id"])
    content = str(post.get("content") or "").strip()
    title = make_title(content)
    desc = make_description(content)
    url = f"{BASE}/posts/{pid}/"
    image = str(post.get("image_url") or "").strip()
    created = str(post.get("created_at") or datetime.now(timezone.utc).isoformat())
    try:
        published = datetime.fromisoformat(created.replace("Z", "+00:00")).astimezone(timezone.utc).isoformat()
        lastmod = published
        lastmod_date = published[:10]
    except ValueError:
        published = datetime.now(timezone.utc).isoformat()
        lastmod_date = published[:10]
    author = "Private Job Alert Community Member"
    schema = {
        "@context": "https://schema.org",
        "@type": "SocialMediaPosting",
        "headline": title,
        "articleBody": content,
        "datePublished": published,
        "dateModified": published,
        "author": {"@type": "Person", "name": author},
        "publisher": {"@type": "Organization", "name": "Private Job Alert", "url": BASE + "/"},
        "mainEntityOfPage": url,
    }
    if image:
        schema["image"] = image
    schema_json = json.dumps(schema, ensure_ascii=False).replace("</", "<\\/")
    safe_title, safe_desc, safe_url = (escape(x, quote=True) for x in (title, desc, url))
    safe_image = escape(image or (BASE + "/pja-social-preview-v3.png"), quote=True)
    body = escape(content)
    image_html = f'<img class="post-image" src="{escape(image, quote=True)}" alt="{escape(title, quote=True)}" loading="eager">' if image else ""
    summary_html = ""
    lowered_content = content.lower()
    if "store manager" in lowered_content and "ahmedabad airport" in lowered_content:
        summary_html = (
            '<section><h2>Store Manager hiring summary</h2>'
            '<p>Real Bites is seeking a Store Manager for its Ahmedabad Airport outlet. The public hiring post asks for at least three years of experience in quick-service restaurants, cafés, bakeries or restaurant operations. It highlights leadership, team management, customer service and day-to-day store operations. Interested candidates are asked to share an updated CV with the employer’s HR team.</p></section>'
        )
    return f'''<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{safe_title}</title><meta name="description" content="{safe_desc}">
<meta name="robots" content="index,follow,max-image-preview:large">
<link rel="canonical" href="{safe_url}">
<meta property="og:type" content="article"><meta property="og:site_name" content="Private Job Alert">
<meta property="og:title" content="{safe_title}"><meta property="og:description" content="{safe_desc}">
<meta property="og:url" content="{safe_url}"><meta property="og:image" content="{safe_image}">
<meta property="og:image:alt" content="{safe_title}">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{safe_title}">
<meta name="twitter:description" content="{safe_desc}"><meta name="twitter:image" content="{safe_image}">
<script type="application/ld+json">{schema_json}</script>
<link rel="icon" href="/pja-logo.svg">
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f3f6fb;color:#172b45;font:16px Arial,sans-serif}}
header{{background:#123c70;color:#fff;padding:16px max(18px,calc((100% - 900px)/2));display:flex;justify-content:space-between;gap:14px;flex-wrap:wrap}}
header a{{color:#fff;text-decoration:none;font-weight:700}}main{{max-width:900px;margin:28px auto;padding:0 16px}}
article{{background:#fff;border:1px solid #e1e8f0;border-radius:16px;padding:clamp(18px,4vw,30px);line-height:1.7;overflow-wrap:anywhere}}
h1{{font-size:clamp(23px,4vw,34px);line-height:1.25;color:#123c70;margin:0 0 18px}}
.post-content{{white-space:pre-wrap;overflow-wrap:anywhere}}.post-image{{display:block;width:100%;height:auto;object-fit:contain;border-radius:12px;margin:20px 0}}
.actions{{display:flex;gap:10px;flex-wrap:wrap;margin-top:22px}}.actions a{{background:#1255a0;color:#fff;padding:11px 16px;border-radius:9px;text-decoration:none;font-weight:700}}
footer{{text-align:center;color:#718198;padding:24px}}
</style></head><body>
<header><a href="/">PRIVATE JOB ALERT</a><nav><a href="/jobs/">Latest Jobs</a> &nbsp; <a href="/community.html">Community</a></nav></header>
<main><article><p><a href="/community.html">Community</a> › Public Post</p><h1>{escape(title.split(" | Private Job Alert")[0])}</h1>
<div class="post-content">{body}</div>{image_html}{summary_html}
<div class="actions"><a href="/community.html">Explore Community</a><a href="/post.html?id={escape(urllib.parse.quote(pid), quote=True)}">Like / Comment</a><a href="/">Visit Private Job Alert</a></div>
</article></main><footer>© {datetime.now(timezone.utc).year} Private Job Alert</footer><script defer src="/site-auth-header.js?v=global-auth-20261215b"></script></body></html>'''

active = set()
urls = []
for post in posts:
    pid = str(post["id"])
    active.add(pid)
    folder = POSTS_DIR / pid
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "index.html").write_text(page(post), encoding="utf-8")
    urls.append((f"{BASE}/posts/{pid}/", str(post.get("created_at") or "")[:10]))

# Remove pages for posts that are no longer publicly approved.
for folder in POSTS_DIR.iterdir():
    if folder.is_dir() and folder.name not in active:
        shutil.rmtree(folder)

# Keep the job generator's sitemap entries and append the current approved post URLs.
if not SITEMAP.is_file():
    raise SystemExit("sitemap.xml missing; run scripts/generate_jobs.py first")
tree = ET.parse(SITEMAP)
root = tree.getroot()
ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
existing = {}
for node in root.findall(f"{ns}url"):
    loc = node.find(f"{ns}loc")
    if loc is not None and loc.text:
        existing[loc.text] = node
for url, modified in urls:
    node = existing.get(url)
    if node is None:
        node = ET.SubElement(root, f"{ns}url")
        ET.SubElement(node, f"{ns}loc").text = url
        ET.SubElement(node, f"{ns}changefreq").text = "weekly"
        ET.SubElement(node, f"{ns}priority").text = "0.7"
    lastmod = node.find(f"{ns}lastmod")
    if lastmod is None:
        lastmod = ET.SubElement(node, f"{ns}lastmod")
    lastmod.text = modified if re.fullmatch(r"\d{4}-\d{2}-\d{2}", modified or "") else datetime.now(timezone.utc).date().isoformat()
ET.register_namespace("", "http://www.sitemaps.org/schemas/sitemap/0.9")
ET.indent(tree, space="  ")
tree.write(SITEMAP, encoding="utf-8", xml_declaration=True)

# Keep the homepage/community feed's static route allow-list synchronized.
if FEED.is_file():
    feed = FEED.read_text(encoding="utf-8")
    ids_json = json.dumps(sorted(active), separators=(",", ":"))
    updated, count = re.subn(r"const staticPostIds=new Set\(\[[^\]]*\]\);", f"const staticPostIds=new Set({ids_json});", feed, count=1)
    if count:
        FEED.write_text(updated, encoding="utf-8")
print(f"Generated {len(posts)} public post pages and synchronized sitemap.xml.")

# Stage generated post assets inside the scheduled GitHub Actions SEO commit.
if os.environ.get('GITHUB_ACTIONS') == 'true':
    subprocess.run(['git', 'add', '-A', 'posts/', 'public-community-feed-20261214.js'], cwd=ROOT, check=True)
