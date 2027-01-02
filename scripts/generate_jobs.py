import json
import re
import shutil
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html import escape, unescape
from pathlib import Path
from seo_location import CITY_TO_REGION, extract_known_cities, is_specific_city, normalize_job_location, normalize_state

BASE = 'https://privatejobalert.in'
# SEO sync: rebuild after correcting employer deadline metadata.
# This generator runs automatically on the 15-minute schedule and on relevant pushes.
SUPABASE_URL = 'https://rlidcatrwonemshwzafp.supabase.co'
SUPABASE_KEY = 'sb_publishable_ocJhWyfPg9rVhYROn_Vj0Q_DSSgxeuE'
ROOT = Path(__file__).resolve().parents[1]
JOBS_DIR = ROOT / 'jobs'
JOBS_DIR.mkdir(exist_ok=True)

def fetch_all_rows(table, params, page_size=1000):
    """Read every matching Supabase row in stable, bounded pages (never silently stop at 1,000)."""
    rows = []
    offset = 0
    while True:
        page_params = dict(params)
        page_params['limit'] = str(page_size)
        query = urllib.parse.urlencode(page_params)
        request = urllib.request.Request(
            f'{SUPABASE_URL}/rest/v1/{table}?{query}',
            headers={
                'apikey': SUPABASE_KEY,
                'Authorization': f'Bearer {SUPABASE_KEY}',
                'Range-Unit': 'items',
                'Range': f'{offset}-{offset + page_size - 1}',
            },
        )
        with urllib.request.urlopen(request, timeout=45) as response:
            batch = json.loads(response.read().decode('utf-8'))
        if not isinstance(batch, list):
            raise RuntimeError(f'Supabase returned a non-list response for {table}; refusing an incomplete SEO build.')
        rows.extend(batch)
        print(f'Supabase {table}: fetched {len(rows)} rows so far.')
        if len(batch) < page_size:
            break
        offset += page_size
    return rows

jobs = fetch_all_rows('jobs', {
    'select': 'id,title,company,company_name,company_logo,location,city,state,qualification,salary,lastdate,job_type,type,description,hr_email,created_at,experience',
    'is_active': 'eq.true',
    'order': 'created_at.desc,id.asc',
})

# Do not publish expired vacancies as active JobPosting pages.
today = datetime.now(timezone.utc).date()
all_jobs = jobs
jobs = []
expired_jobs = []
for job in all_jobs:
    deadline = str(job.get('lastdate') or '').strip()[:10]
    try:
        expired = bool(deadline) and datetime.strptime(deadline, '%Y-%m-%d').date() < today
    except ValueError:
        expired = False
    (expired_jobs if expired else jobs).append(job)
print(f'Active SEO jobs: {len(jobs)}; expired jobs excluded: {len(expired_jobs)}.')

def slug(value):
    return re.sub(r'[^a-zA-Z0-9]+', '-', str(value or '').strip().lower()).strip('-') or 'job'

def job_slug(job):
    return f"{slug(job.get('title'))}-{slug(job.get('company'))}-{str(job.get('id'))[:8]}"

def clean_text(value, fallback=''):
    text = re.sub(r'<[^>]+>', ' ', str(value or ''))
    text = re.sub(r'\s+', ' ', text).strip()
    return text or fallback

def company_domain(company):
    c = str(company or '').strip().lower()
    if 'genus power infrastructure' in c:
        return 'genuspower.com'
    n = re.sub(r'\b(pvt|private|limited|ltd|llp|inc|india|company|corporation|corp|industries|industry)\b', ' ', c)
    n = re.sub(r'[^a-z0-9]+', ' ', n).strip().split()
    return ''.join(n) + '.com' if n else ''

def company_logo_url(company):
    d = company_domain(company)
    return f'https://www.google.com/s2/favicons?domain={urllib.parse.quote(d)}&sz=256' if d else ''

def employment_type(value):
    v = str(value or '').strip().lower()
    if 'intern' in v: return 'INTERN'
    if 'contract' in v: return 'CONTRACTOR'
    if 'part' in v: return 'PART_TIME'
    if 'temporary' in v or 'temp' in v: return 'TEMPORARY'
    if 'volunteer' in v: return 'VOLUNTEER'
    if 'per diem' in v: return 'PER_DIEM'
    if 'full' in v: return 'FULL_TIME'
    return None

def salary_schema(value):
    """Return conservative INR salary markup only when amount and pay period are explicit."""
    raw = str(value or '').strip()
    low = raw.lower()
    unit = None
    for terms, unit_name in [
        (('per month', '/month', 'monthly', 'month'), 'MONTH'),
        (('per year', '/year', 'annum', 'annual', 'yearly'), 'YEAR'),
        (('per hour', '/hour', 'hourly'), 'HOUR'),
        (('per week', '/week', 'weekly'), 'WEEK'),
        (('per day', '/day', 'daily'), 'DAY'),
    ]:
        if any(term in low for term in terms):
            unit = unit_name
            break
    if not unit or ('₹' not in raw and 'inr' not in low and 'rs.' not in low and 'rs ' not in low):
        return None
    amounts = re.findall(r'(?<![A-Za-z])(?:₹\s*)?(\d[\d,]*(?:\.\d+)?)', raw)
    values = []
    for item in amounts:
        try:
            number = float(item.replace(',', ''))
            if number > 0:
                values.append(number)
        except ValueError:
            pass
    if not values:
        return None
    qv = {'@type': 'QuantitativeValue', 'unitText': unit}
    if len(values) >= 2:
        qv['minValue'], qv['maxValue'] = min(values), max(values)
    else:
        qv['value'] = values[0]
    return {'@type': 'MonetaryAmount', 'currency': 'INR', 'value': qv}


def experience_schema(value):
    """Return structured experience only when the employer supplied a clear value."""
    raw = str(value or '').strip().lower().replace('–', '-').replace('—', '-')
    if not raw:
        return None
    # Match zero-experience phrases as complete numeric expressions. A substring
    # check for "0 year" incorrectly treats "10 years" as zero experience.
    if any(term in raw for term in ('fresher', 'no experience', 'entry level')) or re.search(r'\\b0\\s*(?:-|to)?\\s*[12]?\\s*(?:year|yr|month|mo)\\b', raw):
        return {'@type': 'OccupationalExperienceRequirements', 'monthsOfExperience': 0}
    match = re.search(r'(\d+(?:\.\d+)?)\s*(?:-|to)\s*(\d+(?:\.\d+)?)\s*(year|yr|month|mo)', raw)
    if match:
        low, high, unit = float(match.group(1)), float(match.group(2)), match.group(3)
        factor = 12 if unit.startswith('y') else 1
        # Google expects monthsOfExperience as the minimum required number of months (a number), not a QuantitativeValue range.
        return {'@type': 'OccupationalExperienceRequirements', 'monthsOfExperience': int(low * factor)}
    match = re.search(r'(\d+(?:\.\d+)?)\s*\+?\s*(year|yr|month|mo)', raw)
    if match:
        amount, unit = float(match.group(1)), match.group(2)
        factor = 12 if unit.startswith('y') else 1
        months = int(amount * factor)
        return {'@type': 'OccupationalExperienceRequirements', 'monthsOfExperience': months}
    return None

def education_schema(value):
    """Map only clear qualifications to Google's supported education credential categories."""
    raw = re.sub(r"\s+", " ", str(value or "").strip().lower())
    if not raw or raw in {"any", "any qualification", "not specified", "as per company", "na", "n/a"}:
        return None
    if any(term in raw for term in ("post graduate", "postgraduate", "master", "m.tech", "mba", "ph.d", "doctorate")):
        category = "postgraduate degree"
    elif any(term in raw for term in ("graduate", "bachelor", "b.tech", "b.e.", "b.com", "b.sc", "b.a.", "degree")):
        category = "bachelor degree"
    elif any(term in raw for term in ("10th", "12th", "high school", "secondary", "senior secondary")):
        category = "high school"
    elif "certificate" in raw:
        category = "professional certificate"
    else:
        return None
    return {"@type": "EducationalOccupationalCredential", "credentialCategory": category}

def clean_description(value):
    # Preserve paragraph and list boundaries from employer-entered HTML or plain text.
    text = str(value or '')
    text = re.sub(r'(?i)<br\s*/?>', '\n', text)
    text = re.sub(r'(?i)</(p|div|li|h[1-6])\s*>', '\n', text)
    text = re.sub(r'(?i)<li[^>]*>', '• ', text)
    text = re.sub(r'<[^>]+>', ' ', text)
    text = unescape(text).replace('\r', '')
    lines = [re.sub(r'[ \t]+', ' ', line).strip() for line in text.split('\n')]
    return '\n'.join(line for line in lines if line)

def seo_exclusion_reason(job):
    """Keep incomplete listings and candidate CVs out of public JobPosting SEO pages."""
    description = clean_description(job.get('description'))
    lowered = description.lower()
    candidate_signals = (
        'looking for a job opportunity',
        'looking for job opportunity',
        'currently looking for a job',
        'seeking a job opportunity',
        'open to work',
        '#opentowork',
        'preferred role',
        'notice period',
        'current organisation',
        'current organization',
        'currently working at',
    )
    if any(signal in lowered for signal in candidate_signals):
        return 'candidate profile or job-seeker CV, not a vacancy'
    if not clean_text(job.get('title')) or not clean_text(job.get('company')):
        return 'missing job title or employer'
    return None

seo_excluded = []
seo_eligible = []
for job in jobs:
    reason = seo_exclusion_reason(job)
    if reason:
        seo_excluded.append((job, reason))
    else:
        seo_eligible.append(job)
jobs = seo_eligible
print(f'SEO eligibility: {len(jobs)} publishable vacancies; {len(seo_excluded)} excluded from Google JobPosting pages.')
for excluded_job, reason in seo_excluded:
    print(f"SEO EXCLUDED: {clean_text(excluded_job.get('title'), 'Untitled')} at {clean_text(excluded_job.get('company'), 'Unknown employer')}: {reason}")

def html_description(text):
    parts = [p.strip() for p in text.split('\n') if p.strip()]
    return ''.join('<p>' + escape(p) + '</p>' for p in parts) or '<p>Job details available from the employer.</p>'

def is_fresher_job(job):
    """Only label vacancies as fresher jobs when the employer's details support it."""
    context = ' '.join(str(job.get(k) or '') for k in ('title', 'qualification', 'experience', 'description')).lower()
    return any(term in context for term in ('fresher', 'freshers', 'no experience', '0 year', '0-1 year', '0-2 year', 'entry level', 'entry-level'))


def location_details(job):
    raw = clean_text(job.get('location'), 'India')
    low = raw.lower().replace('.', '').strip()
    known = {
        'tiruppur tamil nadu': ('Tiruppur, Tamil Nadu', 'Tiruppur', 'Tamil Nadu', 'IN'),
        'ahmedabad': ('Ahmedabad, Gujarat', 'Ahmedabad', 'Gujarat', 'IN'),
        'gurgaon': ('Gurugram, Haryana', 'Gurugram', 'Haryana', 'IN'),
        'hyderbad': ('Hyderabad, Telangana', 'Hyderabad', 'Telangana', 'IN'),
        'hyderabad': ('Hyderabad, Telangana', 'Hyderabad', 'Telangana', 'IN'),
        'barmer': ('Barmer, Rajasthan', 'Barmer', 'Rajasthan', 'IN'),
        'bhubaneswar, patia': ('Bhubaneswar, Patia, Odisha', 'Bhubaneswar', 'Odisha', 'IN'),
        'gazipura27,tongi gazipur': ('Tongi, Gazipur, Bangladesh', 'Tongi', 'Gazipur', 'BD'),
    }
    display, inferred_city, inferred_region, country = known.get(low, (raw, '', '', 'IN'))
    city, region = normalize_job_location(
        raw, job.get('city'), job.get('state'),
        inferred_city=inferred_city, inferred_region=inferred_region,
        country_code=country,
    )
    return display, city, region, country


def page(job, related_links):
    raw_title = clean_text(job.get('title'), 'Private Job')
    raw_company = clean_text(job.get('company'), 'Employer')
    raw_location, inferred_city, inferred_region, country_code = location_details(job)
    raw_qualification = clean_text(job.get('qualification'), 'Graduate')
    raw_experience = clean_text(job.get('experience'), 'Not specified')
    raw_salary = clean_text(job.get('salary'), 'As per company')
    raw_type = clean_text(job.get('job_type'), 'Full Time')
    raw_description = clean_description(job.get('description')) or f'Apply for {raw_title} at {raw_company} in {raw_location}.'
    jid = str(job.get('id'))
    url = f'{BASE}/jobs/{job_slug(job)}/'
    # Use an employer logo in JobPosting only when the employer supplied a real logo URL.
    # A generic domain favicon is not a reliable company logo for Google Jobs.
    logo_url = str(job.get('company_logo') or '').strip()
    # WhatsApp/Facebook previews need a directly fetchable image. Prefer the employer-supplied logo;
    # otherwise use the employer's domain favicon (256px) rather than the old site JPG,
    # which rendered as a broken/grey thumbnail in messaging previews.
    social_image_url = logo_url or f'{BASE}/pja-social-preview-v3.png'
    date_posted = str(job.get('created_at') or datetime.now(timezone.utc).date().isoformat())[:10]
    last_date = str(job.get('lastdate') or '').strip()[:10]
    city = inferred_city
    region = inferred_region
    address = {'@type': 'PostalAddress', 'addressLocality': city or raw_location, 'addressCountry': country_code}
    if region:
        address['addressRegion'] = region
    valid_through = ''
    if last_date:
        try:
            parsed_deadline = datetime.strptime(last_date, '%Y-%m-%d')
            valid_through = parsed_deadline.strftime('%Y-%m-%dT23:59:59+05:30')
        except ValueError:
            valid_through = ''
    title = escape(raw_title); company = escape(raw_company); location = escape(raw_location); qualification = escape(raw_qualification); experience = escape(raw_experience); salary = escape(raw_salary); job_type = escape(raw_type); description = escape(raw_description)
    # Keep each vacancy title unique while consistently naming our own brand.
    seo_title = f'{raw_title} at {raw_company} | Private Job Alert'
    if len(seo_title) > 60:
        compact_title = f'{raw_title} | Private Job Alert'
        seo_title = compact_title if len(compact_title) <= 60 else compact_title[:57].rsplit(' ', 1)[0].rstrip(' -|') + '...'
    seo_title = escape(seo_title, quote=True)
    schema_description = html_description(raw_description)
    fresher_role = is_fresher_job(job)
    # Describe the actual vacancy; do not insert another job site's brand name.
    meta_text = f'{raw_title} at {raw_company} in {raw_location}. Qualification: {raw_qualification}. Experience: {raw_experience}. View details and apply on Private Job Alert.'
    if len(meta_text) > 155:
        meta_text = meta_text[:152].rsplit(' ', 1)[0].rstrip(' ,.;:-') + '...'
    if len(meta_text) < 70:
        meta_text += ' Check current vacancy details and apply online.'
    meta_description = escape(meta_text, quote=True)
    safe_url = escape(url, quote=True)
    safe_logo = escape(social_image_url, quote=True)
    logo_words = [word for word in re.findall(r'[A-Za-z0-9]+', raw_company) if word.lower() not in {'pvt','private','limited','ltd','llp','inc','india','company','corporation','corp','industries','industry','group'}]
    logo_initials = ''.join(word[0] for word in logo_words[:2]).upper() or raw_company[:2].upper()
    company_logo_markup = (f'<span class="company-logo"><img src="{escape(logo_url, quote=True)}" alt="{escape(raw_company, quote=True)} logo" loading="lazy" onerror="this.remove()"><span class="company-logo-fallback">{escape(logo_initials)}</span></span>' if logo_url else f'<span class="company-logo"><span class="company-logo-fallback">{escape(logo_initials)}</span></span>')
    location_context = ' '.join(str(job.get(k) or '') for k in ('job_type', 'type', 'location', 'city', 'state')).lower()
    description_context = clean_description(job.get('description')).lower()
    remote_terms = ('work from home', 'work-from-home', 'remote job', 'remote position', 'work remotely', 'telecommute', 'wfh')
    is_remote = any(term in location_context or term in description_context for term in remote_terms)
    known_cities = extract_known_cities(raw_location)
    if not known_cities and is_specific_city(city):
        known_cities = [city]
    job_locations = []
    for known_city in known_cities:
        city_region = CITY_TO_REGION.get(known_city.casefold(), region)
        city_address = {
            '@type': 'PostalAddress',
            'addressLocality': known_city,
            'addressCountry': country_code,
        }
        if city_region:
            city_address['addressRegion'] = city_region
        job_locations.append({'@type': 'Place', 'address': city_address})
    if len(job_locations) == 1:
        job_location_value = job_locations[0]
    else:
        job_location_value = job_locations
    job_schema = {'@context': 'https://schema.org','@type': 'JobPosting','title': raw_title,'description': schema_description,'identifier': {'@type': 'PropertyValue','name': raw_company,'value': jid},'datePosted': date_posted,'hiringOrganization': {'@type': 'Organization','name': raw_company, **({'logo': logo_url} if logo_url else {})},**({'jobLocationType': 'TELECOMMUTE','applicantLocationRequirements': {'@type': 'Country','name': 'India'}} if is_remote else {'jobLocation': job_location_value if job_locations else {'@type': 'Place','address': address}}),**({'employmentType': employment_type(raw_type)} if employment_type(raw_type) else {}),'directApply': True,'url': url}
    if valid_through:
        job_schema['validThrough'] = valid_through
    experience_data = experience_schema(raw_experience)
    if experience_data:
        job_schema['experienceRequirements'] = experience_data
    education_data = education_schema(job.get('qualification'))
    if education_data:
        job_schema['educationRequirements'] = education_data
    # Keep experience requirements in visible job text. The optional beta
    # schema field has generated a Google Rich Results warning on indexed pages.
    salary_data = salary_schema(raw_salary)
    if salary_data:
        job_schema['baseSalary'] = salary_data
    description_word_count = len(re.findall(r"[A-Za-z0-9]+", clean_description(job.get('description'))))
    # Keep every active vacancy discoverable as a normal page. Add JobPosting
    # structured data only when the employer-supplied or recruiter-reviewed description
    # contains at least 30 meaningful words; do not invent salary, experience or address data.
    has_specific_location = bool(job_locations) or is_specific_city(city)
    schema_script = (
        '<script type="application/ld+json">' +
        json.dumps(job_schema, ensure_ascii=False).replace('</', '<\\/') +
        '</script>'
        if description_word_count >= 30 and (is_remote or has_specific_location) else ''
    )
    breadcrumb = json.dumps({'@context': 'https://schema.org','@type': 'BreadcrumbList','itemListElement': [{'@type': 'ListItem','position': 1,'name': 'Home','item': f'{BASE}/'},{'@type': 'ListItem','position': 2,'name': 'Latest Jobs','item': f'{BASE}/jobs/'},{'@type': 'ListItem','position': 3,'name': raw_title,'item': url}]}, ensure_ascii=False).replace('</', '<\\/')
    related_html = ''.join(f'<li><a href="{escape(rurl)}">{escape(rtitle)} – {escape(rcompany)}</a></li>' for rurl,rtitle,rcompany,_,_ in related_links if rurl != url)
    related_section = f'<section><h3>More Private Jobs in India</h3><ul>{related_html}</ul><p><a href="../../jobs/">View all latest private jobs in India →</a></p></section>' if related_html else '<p><a href="../../jobs/">View all latest private jobs in India →</a></p>'
    html = '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>__SEO_TITLE__</title><meta name="description" content="__META_DESCRIPTION__"><meta name="robots" content="index,follow,max-image-preview:large"><link rel="canonical" href="__URL__"><meta property="og:type" content="website"><meta property="og:title" content="__TITLE__ | __COMPANY__ | Private Jobs India"><meta property="og:description" content="__META_DESCRIPTION__"><meta property="og:url" content="__URL__"><meta property="og:image" content="__LOGO__"><meta property="og:image:alt" content="__COMPANY__ logo"><meta name="twitter:card" content="summary"><meta name="twitter:title" content="__TITLE__ | __COMPANY__"><meta name="twitter:description" content="__META_DESCRIPTION__"><meta name="twitter:image" content="__LOGO__"><link rel="icon" href="__LOGO__"><link rel="apple-touch-icon" href="__LOGO__"><link rel="stylesheet" href="../../style.css"><link rel="stylesheet" href="../../company-logo.css"><script defer src="../../analytics.js"></script>__SCHEMA_SCRIPT__<script type="application/ld+json">__BREADCRUMB__</script></head><body><header><div class="brand">💼 PRIVATE JOB ALERT INDIA</div><nav><a href="../../">Home</a><a href="../../#jobs">Latest Jobs</a><a href="../../categories/">Job Categories</a><a href="../../about/">About</a><a href="../../contact/">Contact</a><a href="../../job-verification/">Job Verification</a><a href="../../privacy/">Privacy</a><a href="../../terms/">Terms</a></nav></header><main><article class="job" style="max-width:900px;margin:30px auto"><p class="muted"><a href="../../">Home</a> › <a href="../../#jobs">Latest Jobs</a> › __TITLE__</p><h1>__TITLE__</h1><div class="pja-company-heading" style="display:flex;align-items:center;gap:12px;margin:12px 0"><span>__COMPANY_LOGO__</span><h2 style="margin:0">__COMPANY__</h2></div><p class="muted">📍 __LOCATION__ &nbsp; 🎓 __QUALIFICATION__ &nbsp; 💰 __SALARY__ &nbsp; 🧑‍💼 __EXPERIENCE__ &nbsp; 🕒 __JOB_TYPE__</p><p>__SEO_INTRO__</p><hr><h3>Job Description</h3>__DESCRIPTION__<h3>How to Apply</h3><p>Click Apply Now and submit your candidate details and resume. Your application will be sent to the HR email configured for this vacancy.</p><button class="apply" id="applyButton">Apply Now →</button><a class="apply" style="margin-left:10px;background:#ff6b1a" href="__POSTER_URL__">Share Job Poster ↗</a>__RELATED_SECTION__<section style="max-width:900px;margin:20px auto;padding:18px;line-height:1.8"><h3>About this listing</h3><p>Job details may be supplied by the employer or recruiter. A listing on Private Job Alert is not, by itself, a guarantee of employer verification or selection. Please confirm the vacancy through the employer's official channels before sharing sensitive information or making payments. <a href="../../job-verification/">Read our Job Verification Policy</a>.</p><p><a href="../../about/">About</a> · <a href="../../contact/">Contact</a> · <a href="../../privacy/">Privacy Policy</a> · <a href="../../terms/">Terms of Use</a> · <a href="mailto:info@privatejobalert.in">info@privatejobalert.in</a></p></section></article></main><div id="modal" class="modal hidden"><div class="box"><button class="close" onclick="closeModal()">×</button><div id="modalContent"></div></div></div><script src="https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2"></script><script src="../../app.js"></script><script>document.getElementById("applyButton").addEventListener("click", async function () {const r = await sb.from("jobs").select("id,title,company,location,qualification,salary,job_type,description,hr_email,created_at").eq("id", __JOB_ID__).eq("is_active", true).single();if (r.error || !r.data) { alert("This job is no longer available."); return; }openApply(r.data);});</script><script defer src="../../site-auth-header.js?v=global-auth-20261215b"></script></body></html>'''
    return html.replace('__TITLE__', title).replace('__SEO_TITLE__', seo_title).replace('__COMPANY_LOGO__', company_logo_markup).replace('__COMPANY__', company).replace('__LOCATION__', location).replace('__QUALIFICATION__', qualification).replace('__EXPERIENCE__', experience).replace('__SALARY__', salary).replace('__JOB_TYPE__', job_type).replace('__SEO_INTRO__', escape(('Fresher Job Alert: ' if fresher_role else 'Job Alert: ') + 'Find this ' + raw_title + ' vacancy on Private Job Alert. Explore eligibility, company details and application information before applying. Free job alerts help candidates discover new private-sector opportunities.')).replace('__DESCRIPTION__', schema_description).replace('__META_DESCRIPTION__', meta_description).replace('__URL__', safe_url).replace('__LOGO__', safe_logo).replace('__SCHEMA_SCRIPT__', schema_script).replace('__BREADCRUMB__', breadcrumb).replace('__JOB_ID__', json.dumps(jid)).replace('__POSTER_URL__', escape(f'{BASE}/jobs/share.html?id={urllib.parse.quote(jid)}', quote=True)).replace('__RELATED_SECTION__', related_section)

urls = [f'{BASE}/', f'{BASE}/categories/', f'{BASE}/jobs/']
# Public trust, contact and policy pages are permanent site resources.
urls.extend(f'{BASE}/{path}/' for path in ('about', 'contact', 'editorial-policy', 'job-verification', 'privacy', 'terms'))
active = set(); job_links = []
for job in jobs:
    name = job_slug(job); active.add(name); url = f'{BASE}/jobs/{name}/'; job_links.append((url, clean_text(job.get('title'), 'Private Job'), clean_text(job.get('company'), 'Employer'), location_details(job)[0], clean_text(job.get('qualification'), 'Any qualification')))
job_sitemap_urls = []
for job in jobs:
    name = job_slug(job); url = f'{BASE}/jobs/{name}/'; folder = JOBS_DIR / name; folder.mkdir(parents=True, exist_ok=True)
    generated_page = page(job, job_links[:6])
    (folder / 'index.html').write_text(generated_page, encoding='utf-8')
    urls.append(url)
    # Only advertise genuine single-vacancy pages with JobPosting JSON-LD in the dedicated job sitemap.
    if '"@type": "JobPosting"' in generated_page:
        job_sitemap_urls.append(url)
for folder in JOBS_DIR.iterdir():
    if folder.is_dir() and folder.name not in active: shutil.rmtree(folder)

# Build a Rajasthan landing page only from real, currently active Rajasthan vacancies.
rajasthan_terms = ('rajasthan', 'jaipur', 'jodhpur', 'barmer', 'balotra', 'jaisalmer', 'jalore', 'bikaner', 'ajmer', 'udaipur', 'kota', 'sikar', 'alwar', 'pali', 'bhilwara', 'nagaur', 'churu', 'sri ganganagar')
rajasthan_jobs = []
for job, link in zip(jobs, job_links):
    display_location, city_value, region_value, _ = location_details(job)
    location_text = ' '.join((display_location, city_value, region_value)).lower()
    if 'rajasthan' in location_text or any(term in location_text for term in rajasthan_terms if term != 'rajasthan'):
        rajasthan_jobs.append(link)
if len(rajasthan_jobs) >= 3:
    rajasthan_items = ''.join(
        f'<article><h2><a href="{escape(url)}">{escape(title)}</a></h2><p><strong>{escape(company)}</strong> · {escape(location)} · {escape(qualification)}</p><p><a href="{escape(url)}">View job details and apply →</a></p></article>'
        for url, title, company, location, qualification in rajasthan_jobs
    )
    rajasthan_html = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Rajasthan Private Jobs 2026 | Private Job Alert</title><meta name="description" content="Find active private jobs in Rajasthan. Check company, city, qualification and application details for current vacancies on Private Job Alert."><meta name="robots" content="index,follow,max-image-preview:large"><link rel="canonical" href="{BASE}/categories/rajasthan-private-jobs/"><link rel="stylesheet" href="../../style.css"><script defer src="../../analytics.js"></script></head><body><header><a href="../../">Private Job Alert</a><nav><a href="../../">Home</a> <a href="../../jobs/">Latest Jobs</a> <a href="../">Categories</a></nav></header><main><section><h1>Latest Private Jobs in Rajasthan 2026</h1><p>Explore currently listed private-sector vacancies in Rajasthan. Review the employer, job location, qualification and application details on each vacancy page before applying. Listings are included here only when their location information identifies Rajasthan or a Rajasthan city.</p></section><section><h2>Current Rajasthan Vacancies</h2>{rajasthan_items}</section><section><h2>Job Search Tips</h2><p>Check the job location and eligibility carefully. Apply through the vacancy details page and verify the employer and application contact before sharing personal information.</p><p><a href="../../jobs/">Browse all latest private jobs in India →</a></p></section></main><footer>© 2026 Private Job Alert India</footer></body></html>'''
    folder = ROOT / 'categories' / 'rajasthan-private-jobs'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'index.html').write_text(rajasthan_html, encoding='utf-8')
    urls.append(f'{BASE}/categories/rajasthan-private-jobs/')
else:
    stale_rajasthan = ROOT / 'categories' / 'rajasthan-private-jobs'
    if stale_rajasthan.exists():
        shutil.rmtree(stale_rajasthan)


# Generate one SEO landing page for every city with active vacancies.
CITIES_DIR = ROOT / 'cities'
CITIES_DIR.mkdir(exist_ok=True)
city_groups = {}
generic_locations = {'india', 'rajasthan', 'remote', 'work from home', 'pan india', 'anywhere', 'all india', 'not specified'}
for job, link in zip(jobs, job_links):
    # Use only a single plausible locality; never turn a state or multi-city field into a city page.
    _, city_value, _, _ = location_details(job)
    city_value = re.sub(r'\s+', ' ', city_value).strip(' ,.-')
    if not is_specific_city(city_value) or city_value.lower() in generic_locations:
        continue
    city_groups.setdefault(city_value, []).append(link)

# Avoid thin city landing pages: publish only when at least three active vacancies exist.
MIN_CITY_JOBS = 3
city_groups = {name: listings for name, listings in city_groups.items() if len(listings) >= MIN_CITY_JOBS}

active_city_slugs = set()
city_nav = []
for city_name, listings in sorted(city_groups.items(), key=lambda item: item[0].lower()):
    city_slug = slug(city_name) + '-jobs'
    active_city_slugs.add(city_slug)
    city_url = f'{BASE}/cities/{city_slug}/'
    city_nav.append((city_name, city_url))
    city_items = ''.join(
        f'<article><h2><a href="{escape(url)}">{escape(title)}</a></h2><p><strong>{escape(company)}</strong> · {escape(location)} · {escape(qualification)}</p><p><a href="{escape(url)}">View job details and apply →</a></p></article>'
        for url, title, company, location, qualification in listings
    )
    city_breadcrumb = json.dumps({'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [{'@type': 'ListItem', 'position': 1, 'name': 'Home', 'item': f'{BASE}/'}, {'@type': 'ListItem', 'position': 2, 'name': 'Latest Jobs', 'item': f'{BASE}/jobs/'}, {'@type': 'ListItem', 'position': 3, 'name': f'Jobs in {city_name}', 'item': city_url}]}, ensure_ascii=False).replace('</', '<\\/')
    city_schema = json.dumps({
        '@context': 'https://schema.org',
        '@type': 'ItemList',
        'name': f'Latest Jobs in {city_name}',
        'numberOfItems': len(listings),
        'itemListElement': [
            {'@type': 'ListItem', 'position': i, 'url': url, 'name': title}
            for i, (url, title, company, location, qualification) in enumerate(listings, 1)
        ]
    }, ensure_ascii=False).replace('</', '<\\/')
    city_title = escape(city_name, quote=True)
    city_desc = escape(f'Find current private jobs in {city_name}. Browse active vacancies by company and qualification, and review job details before applying.', quote=True)
    city_html = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Latest Private Jobs in {city_title} | Private Job Alert</title><meta name="description" content="{city_desc}"><meta name="robots" content="index,follow,max-image-preview:large"><link rel="canonical" href="{city_url}"><meta property="og:type" content="website"><meta property="og:title" content="Latest Private Jobs in {city_title}"><meta property="og:description" content="{city_desc}"><meta property="og:url" content="{city_url}"><script type="application/ld+json">{city_schema}</script><script type="application/ld+json">{city_breadcrumb}</script><link rel="stylesheet" href="../../style.css"><script defer src="../../analytics.js"></script></head><body><header><a class="brand" href="../../">💼 PRIVATE JOB ALERT INDIA</a><nav><a href="../../">Home</a><a href="../../jobs/">Latest Jobs</a><a href="../../categories/">Categories</a></nav></header><main><section class="hero"><span>✓ CITY-WISE VACANCIES</span><h1>Latest Private Jobs in {city_title}</h1><p>Browse currently active private-sector vacancies listed for {city_title}. Check each employer, job location, qualification and application details before applying. This page updates automatically when new active jobs are listed for this city.</p></section><section><h2>Current Jobs in {city_title} ({len(listings)})</h2>{city_items}</section><section><p><a href="../../jobs/">Browse all latest private jobs in India →</a></p></section></main><footer>© 2026 Private Job Alert India</footer></body></html>'''
    folder = CITIES_DIR / city_slug
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'index.html').write_text(city_html, encoding='utf-8')
    urls.append(city_url)

for folder in CITIES_DIR.iterdir():
    if folder.is_dir() and folder.name not in active_city_slugs:
        shutil.rmtree(folder)


# Generate qualification and work-mode landing pages only when enough real active jobs exist.
# This prevents empty/thin SEO pages from being submitted to Google.
category_rules = [
    ('10th-pass-private-jobs', 'Private Jobs for 10th Pass Candidates', lambda j: '10th' in str(j.get('qualification') or '').lower() or 'matric' in str(j.get('qualification') or '').lower()),
    ('12th-pass-private-jobs', 'Private Jobs for 12th Pass Candidates', lambda j: '12th' in str(j.get('qualification') or '').lower() or 'senior secondary' in str(j.get('qualification') or '').lower()),
    ('graduate-private-jobs', 'Graduate Private Jobs in India', lambda j: any(x in str(j.get('qualification') or '').lower() for x in ('graduate', 'bachelor', 'degree', 'any stream'))),
    ('iti-private-jobs', 'ITI Private Jobs in India', lambda j: 'iti' in str(j.get('qualification') or '').lower()),
    ('fresher-private-jobs', 'Fresher Private Jobs in India', lambda j: any(x in (' '.join(str(j.get(k) or '') for k in ('title','qualification','description','experience'))).lower() for x in ('fresher', 'no experience', '0-1 year', '0-2 year', 'entry level'))),
    ('work-from-home-jobs', 'Work From Home Private Jobs in India', lambda j: any(x in (' '.join(str(j.get(k) or '') for k in ('job_type','type','location','city','state','description'))).lower() for x in ('work from home','work-from-home','remote job','remote position','work remotely','telecommute','wfh'))),
    # Role categories reflect 2026 hiring/search demand, but are published only
    # when at least three real, active vacancies match employer-provided fields.
    ('sales-jobs', 'Sales and Business Development Jobs in India', lambda j: any(x in (' '.join(str(j.get(k) or '') for k in ('title','description','job_type','type'))).lower() for x in ('sales executive','sales officer','business development','bde','b2b sales','b2c sales','field sales'))),
    ('delivery-logistics-jobs', 'Delivery and Logistics Jobs in India', lambda j: any(x in (' '.join(str(j.get(k) or '') for k in ('title','description','job_type','type'))).lower() for x in ('delivery','logistics','warehouse','supply chain','fleet','dispatch','last mile'))),
    ('manufacturing-jobs', 'Manufacturing and Production Jobs in India', lambda j: any(x in (' '.join(str(j.get(k) or '') for k in ('title','description','job_type','type'))).lower() for x in ('manufacturing','production','plant operator','assembly','factory','quality control','quality inspector'))),
    ('operations-jobs', 'Operations and Admin Jobs in India', lambda j: any(x in (' '.join(str(j.get(k) or '') for k in ('title','description','job_type','type'))).lower() for x in ('operations executive','operations','admin executive','administration','office coordinator','process associate'))),
    ('back-office-jobs', 'Back Office and Data Entry Jobs in India', lambda j: any(x in (' '.join(str(j.get(k) or '') for k in ('title','description','job_type','type'))).lower() for x in ('back office','data entry','computer operator','office assistant','documentation executive'))),
    ('telecaller-jobs', 'Telecaller and Customer Support Jobs in India', lambda j: any(x in (' '.join(str(j.get(k) or '') for k in ('title','description','job_type','type'))).lower() for x in ('telecaller','tele-caller','tele calling','customer support','customer care','call center','call centre'))),
    ('accounts-jobs', 'Accounts and Finance Jobs in India', lambda j: any(x in (' '.join(str(j.get(k) or '') for k in ('title','description','job_type','type'))).lower() for x in ('accounts executive','accountant','accounts assistant','gst','tally','finance executive','taxation'))),
    ('excel-jobs', 'MIS and Advanced Excel Jobs in India', lambda j: any(x in (' '.join(str(j.get(k) or '') for k in ('title','description','job_type','type'))).lower() for x in ('mis executive','mis analyst','advanced excel','power bi','reporting analyst','data analyst'))),
]
category_nav = []
MIN_CATEGORY_JOBS = 3
for category_slug, category_name, predicate in category_rules:
    matches = [(job, link) for job, link in zip(jobs, job_links) if predicate(job)]
    if len(matches) < MIN_CATEGORY_JOBS:
        # Remove stale landing pages when their live vacancy count falls below
        # the publication threshold, so old links cannot point to closed jobs.
        stale_folder = ROOT / 'categories' / category_slug
        if stale_folder.exists():
            shutil.rmtree(stale_folder)
        continue
    category_url = f'{BASE}/categories/{category_slug}/'
    category_nav.append((category_name, category_url))
    listing_html = ''.join(
        f'<article><h2><a href="{escape(link[0])}">{escape(link[1])}</a></h2><p><strong>{escape(link[2])}</strong> · {escape(link[3])} · {escape(link[4])}</p><p><a href="{escape(link[0])}">View job details and apply →</a></p></article>'
        for job, link in matches
    )
    category_desc_text = f'Browse {len(matches)} active vacancies for {category_name.lower()}. Review employer, eligibility, location and application details on Private Job Alert.'
    if len(category_desc_text) > 155:
        category_desc_text = category_desc_text[:152].rsplit(' ', 1)[0].rstrip(' ,.;:-') + '...'
    category_desc = escape(category_desc_text, quote=True)
    category_title_text = f'{category_name} | Private Job Alert'
    if len(category_title_text) > 60:
        category_title_text = category_title_text[:57].rsplit(' ', 1)[0].rstrip(' -|') + '...'
    category_title = escape(category_title_text, quote=True)
    category_schema = json.dumps({'@context':'https://schema.org','@type':'ItemList','name':category_name,'numberOfItems':len(matches),'itemListElement':[{'@type':'ListItem','position':i,'url':link[0],'name':link[1]} for i, (job, link) in enumerate(matches, 1)]}, ensure_ascii=False).replace('</','<\\/')
    category_html = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{category_title}</title><meta name="description" content="{category_desc}"><meta name="robots" content="index,follow,max-image-preview:large"><link rel="canonical" href="{category_url}"><script type="application/ld+json">{category_schema}</script><link rel="stylesheet" href="../../style.css"><script defer src="../../analytics.js"></script></head><body><header><a href="../../">Private Job Alert India</a><nav><a href="../../">Home</a><a href="../../jobs/">Latest Jobs</a><a href="../">Categories</a></nav></header><main><section><h1>{category_title}</h1><p>Explore {len(matches)} active vacancies selected from employer-posted listings on Private Job Alert. This page is updated automatically when active job records change. Each listing links to its own job page, where candidates can review the full description, employer, location, qualification and application details.</p><p>Use the matching category as a starting point, not as a guarantee of eligibility. Read every employer's requirements carefully because experience, education, shift timings and location can differ between vacancies.</p></section><section><h2>Current matching vacancies ({len(matches)})</h2>{listing_html}</section><section><h2>Employers currently listed</h2><p>{', '.join(sorted({link[2] for job, link in matches}))}</p><h2>How to apply safely</h2><ol><li>Open the individual vacancy and read the complete job description.</li><li>Confirm the company name, work location, qualification and salary details.</li><li>Use the Apply Now option on the job page and provide only the information needed for the application.</li><li>Do not pay registration, interview or placement fees to unverified contacts.</li></ol><p>Vacancies may close or change. Check the latest job page before submitting an application.</p><p><a href="../../jobs/">Browse all current private jobs in India →</a></p></section></main><footer>© 2026 Private Job Alert India</footer></body></html>'''
    folder = ROOT / 'categories' / category_slug
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'index.html').write_text(category_html, encoding='utf-8')
    urls.append(category_url)

# Rebuild the public category hub from live categories only. Do not leave links to
# retired, thin or empty category pages in the public navigation.
category_links = list(category_nav)
if len(rajasthan_jobs) >= 3:
    category_links.append(('Private Jobs in Rajasthan', f'{BASE}/categories/rajasthan-private-jobs/'))
category_cards = ''.join(
    f'<a class="category-card" href="{escape(url)}"><strong>{escape(name)}</strong><span>View current matching vacancies and application details →</span></a>'
    for name, url in category_links
)
category_description = 'Find current private jobs by qualification, experience and location. Categories update automatically from active employer-posted vacancies.'
category_schema = json.dumps({
    '@context': 'https://schema.org',
    '@type': 'CollectionPage',
    'name': 'Private Job Categories in India',
    'url': f'{BASE}/categories/',
    'mainEntity': {
        '@type': 'ItemList',
        'itemListElement': [
            {'@type': 'ListItem', 'position': i, 'name': name, 'url': url}
            for i, (name, url) in enumerate(category_links, 1)
        ]
    }
}, ensure_ascii=False).replace('</', '<\\/')
hub_html = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Private Job Categories in India | Private Job Alert</title><meta name="description" content="{escape(category_description, quote=True)}"><meta name="robots" content="index,follow,max-image-preview:large"><link rel="canonical" href="{BASE}/categories/"><script type="application/ld+json">{category_schema}</script><link rel="stylesheet" href="../style.css?v=home-master-20270102"><link rel="stylesheet" href="../homepage-overrides.css?v=home-master-20270102"><style>.seo-landing main{{max-width:1240px;margin:0 auto;padding:26px 18px 44px}}.seo-landing .seo-intro{{background:linear-gradient(105deg,#edf6fc 0%,#f8fbfd 58%,#d9e9f2 100%);border:1px solid #e2ebf3;border-radius:18px;padding:30px;margin-bottom:24px;color:#082b55}}.seo-landing .seo-intro p{{color:#52647b;max-width:920px}}.seo-landing .seo-intro h1{{font-size:clamp(30px,4vw,44px);margin:0 0 12px;color:#082b55}}.seo-landing .seo-job-grid{{display:grid;grid-template-columns:1fr;gap:16px}}.seo-landing .seo-job-card{{margin:0!important;min-height:0!important;width:100%!important}}.seo-landing .seo-job-card h3 a{{color:#1264b9;text-decoration:none}}.seo-landing .seo-job-card h3 a:hover{{text-decoration:underline}}.seo-landing .seo-info{{background:#fff;border:1px solid #e1e8f1;border-radius:18px;padding:26px;margin-top:28px}}.seo-landing .seo-info h2{{font-size:24px}}.seo-landing header.site-header{{min-height:112px;padding:16px 28px;gap:22px;align-items:center}}.seo-landing header.site-header .brand-mark{{width:92px;height:92px;flex:0 0 92px;object-fit:contain}}.seo-landing header.site-header .brand-copy strong{{font-size:34px;line-height:1.1}}.seo-landing header.site-header .brand-copy strong span{{color:#ff6500}}.seo-landing header.site-header .brand-copy small{{font-size:10px;letter-spacing:.3px}}.seo-landing header.site-header .main-nav a{{font-size:15px}}.seo-landing header.site-header .header-actions a{{font-size:14px;padding:13px 18px}}@media(max-width:900px){{.seo-landing header.site-header{{min-height:82px;padding:10px 14px;flex-wrap:wrap}}.seo-landing header.site-header .brand-mark{{width:64px;height:64px;flex-basis:64px}}.seo-landing header.site-header .brand-copy strong{{font-size:23px}}.seo-landing header.site-header .brand-copy small{{font-size:7px}}.seo-landing header.site-header .main-nav{{order:3;display:flex;width:100%;justify-content:flex-start;overflow-x:auto}}.seo-landing .seo-intro{{padding:22px 18px}}}}@media(max-width:650px){{.seo-landing main{{padding:18px 12px 34px}}.seo-landing .seo-job-grid{{grid-template-columns:1fr}}.seo-landing header.site-header .main-nav{{display:none}}.seo-landing header.site-header .brand-mark{{width:54px;height:54px;flex-basis:54px}}.seo-landing header.site-header .brand-copy strong{{font-size:20px}}.seo-landing header.site-header .brand-copy small{{font-size:6px}}.seo-landing header.site-header .header-actions a{{font-size:11px;padding:8px 10px}}}}</style><script defer src="../analytics.js"></script></head><body><header><a href="../">Private Job Alert India</a><nav><a href="../">Home</a><a href="../jobs/">Latest Jobs</a></nav></header><main><section class="hero"><h1>Browse Private Job Categories in India</h1><p>{escape(category_description)}</p><p><a href="../jobs/">Browse all current private jobs in India →</a></p></section><section><h2>Current categories with active vacancies</h2>{category_cards or '<p>New category pages will appear automatically when enough matching active vacancies are available. Browse all current jobs in the meantime.</p>'}</section><section><h2>How to use job categories</h2><p>Choose a category to narrow vacancies by qualification, work preference or location. Open an individual job page to read the complete employer description, required experience, salary information, application deadline and instructions. Category pages are generated from current active vacancies, so the available categories can change as employers publish or close roles.</p><p>If a category has no matching active vacancies yet, use the latest jobs page to browse all currently published opportunities.</p></section><section><h2>Check a vacancy before applying</h2><ul><li>Confirm that the job title, employer and work location match the vacancy you are interested in.</li><li>Review qualification, experience, salary and the last date before submitting an application.</li><li>Use the Apply Now option on the individual job page and never pay a recruiter for a job offer.</li></ul><p>Read our <a href="../job-verification/">Job Verification Policy</a> and <a href="../editorial-policy/">Editorial Policy</a> for how listings are handled.</p></section><section><h2>Explore current opportunities</h2><p>Private Job Alert publishes private-sector opportunities across India for freshers and experienced candidates. Job seekers can browse without treating a listing as a guarantee of selection. Employers and recruiters should provide accurate job details so candidates can make informed decisions.</p><p><a href="../jobs/">Browse latest private jobs</a> · <a href="../contact/">Contact Private Job Alert</a></p></section></main><footer>© 2026 Private Job Alert India</footer></body></html>'''
hub_path = ROOT / 'categories' / 'index.html'
hub_path.parent.mkdir(parents=True, exist_ok=True)
hub_path.write_text(hub_html, encoding='utf-8')

# Older category URLs were created by a previous site version. Keep them
# crawlable as explicit noindex legacy pages, but give each a self-canonical
# on the current domain. They are intentionally excluded from the sitemap.
legacy_category_slugs = (
    '10th-pass-jobs-rajasthan', '12th-pass-jobs-rajasthan',
    'barmer-private-jobs', 'bikaner-private-jobs',
    'fresher-jobs-rajasthan', 'graduate-jobs-rajasthan',
    'jaipur-private-jobs', 'jaisalmer-private-jobs',
    'jodhpur-private-jobs', 'work-from-home-jobs-rajasthan',
    'private-jobs-india',
)
for legacy_slug in legacy_category_slugs:
    legacy_file = ROOT / 'categories' / legacy_slug / 'index.html'
    if not legacy_file.is_file():
        continue
    legacy_url = f'{BASE}/categories/{legacy_slug}/'
    legacy_html = legacy_file.read_text(encoding='utf-8')
    canonical_tag = f'<link rel="canonical" href="{legacy_url}">'
    canonical_pattern = r"<link\s+[^>]*rel=[\"\']canonical[\"\'][^>]*>"
    if re.search(canonical_pattern, legacy_html, flags=re.IGNORECASE):
        legacy_html = re.sub(canonical_pattern, canonical_tag, legacy_html, count=1, flags=re.IGNORECASE)
    else:
        legacy_html = legacy_html.replace('</head>', canonical_tag + '</head>', 1)
    robots_tag = '<meta name="robots" content="noindex,follow">'
    robots_pattern = r"<meta\s+[^>]*name=[\"\']robots[\"\'][^>]*>"
    if re.search(robots_pattern, legacy_html, flags=re.IGNORECASE):
        legacy_html = re.sub(robots_pattern, robots_tag, legacy_html, count=1, flags=re.IGNORECASE)
    else:
        legacy_html = legacy_html.replace('</head>', robots_tag + '</head>', 1)
    legacy_html = legacy_html.replace('src="/private-job-alert/analytics.js"', 'src="../../analytics.js"')
    legacy_file.write_text(legacy_html, encoding='utf-8')

# Add active-state landing pages only where at least three distinct current vacancies exist.
state_groups = {}
for job, link in zip(jobs, job_links):
    _, _, state_name, _ = location_details(job)
    state_name = normalize_state(state_name)
    if state_name and state_name.lower() not in generic_locations:
        state_groups.setdefault(state_name, []).append(link)
state_nav = []
for state_name, listings in sorted(state_groups.items(), key=lambda item: item[0].lower()):
    if len(listings) < 3:
        continue
    state_slug = slug(state_name) + '-private-jobs'
    state_url = f'{BASE}/states/{state_slug}/'
    state_nav.append((state_name, state_url))
    state_items = ''.join(f'<article><h2><a href="{escape(u)}">{escape(t)}</a></h2><p><strong>{escape(co)}</strong> · {escape(loc)} · {escape(q)}</p><p><a href="{escape(u)}">View job details and apply →</a></p></article>' for u,t,co,loc,q in listings)
    state_roles = ', '.join(dict.fromkeys(item[1] for item in listings[:8]))
    state_employers = ', '.join(dict.fromkeys(item[2] for item in listings[:8]))
    state_desc = escape(f'Find {len(listings)} active private job vacancies in {state_name}. Review company, qualification, job location and application details.', quote=True)
    state_title = escape(state_name, quote=True)
    state_html = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Private Jobs in {state_title} | Latest Vacancies</title><meta name="description" content="{state_desc}"><meta name="robots" content="index,follow,max-image-preview:large"><link rel="canonical" href="{state_url}"><link rel="stylesheet" href="../../style.css"><script defer src="../../analytics.js"></script></head><body><header><a href="../../">Private Job Alert India</a><nav><a href="../../">Home</a><a href="../../jobs/">Latest Jobs</a><a href="../../categories/">Job Categories</a></nav></header><main><h1>Latest Private Jobs in {state_title}</h1><p>Explore {len(listings)} currently active private-sector vacancies listed for {state_title}. This page is built from live employer and recruiter job records, rather than a generic list of search terms. Available roles currently include {escape(state_roles)}. Employers represented in these listings include {escape(state_employers)}. Open each vacancy to check the actual work location, qualification, experience, salary information and application deadline because these requirements vary by employer.</p><h2>Current private job vacancies in {state_title} ({len(listings)})</h2>{state_items}<section><h2>How to find and apply for jobs in {state_title}</h2><p>Start with the job title that matches your skills and experience. Read the full description on the individual vacancy page and confirm that the company, city and employment type are suitable before applying. Use the Apply Now option on that page and provide only the details required by the employer. If a listing does not include a salary, deadline or other important condition, confirm it with the employer before making a decision.</p><h2>Job search and candidate safety</h2><p>New vacancies can be added or closed as employers update their requirements, so check the latest listing details before submitting an application. Private Job Alert publishes job information to help candidates discover opportunities; a listing is not a guarantee of employer verification, an interview or selection. Never pay an unknown person for an interview, registration or a job offer. Read the <a href="../../job-verification/">Job Verification Policy</a> and report inaccurate information through our <a href="../../contact/">contact page</a>.</p><p><a href="../../jobs/">Browse all latest private jobs in India →</a> · <a href="../../categories/">Explore job categories →</a></p></section></main><footer>© 2027 Private Job Alert India</footer></body></html>'''


items = ''.join(
    f'<article class="listing-job-card"><div class="listing-job-top"><span class="listing-job-tag">LATEST OPENING</span><span class="listing-job-number">#{i:02d}</span></div><h3><a href="{escape(url)}">{escape(title)}</a></h3><p class="listing-company">{escape(company)}</p><div class="listing-job-meta">📍 {escape(location)} · 🎓 {escape(qualification)}</div><div class="listing-job-footer"><span>Private Job Alert</span><a class="listing-view-link" href="{escape(url)}">View details &amp; Apply →</a></div></article>'
    for i, (url, title, company, location, qualification) in enumerate(job_links, 1)
)
item_schema = json.dumps({'@context':'https://schema.org','@type':'ItemList','name':'Latest Private Jobs in India','itemListElement':[{'@type':'ListItem','position':i,'url':url,'name':title} for i,(url,title,company,location,qualification) in enumerate(job_links,1)]}, ensure_ascii=False).replace('</', '<\\/')
city_links_html = ''.join(f'<li><a href="{escape(url)}">Jobs in {escape(city_name)}</a></li>' for city_name, url in city_nav)
city_links_section = f'<section><h2>Jobs by City</h2><ul>{city_links_html}</ul></section>' if city_links_html else ''
category_links_html = ''.join(f'<li><a href="{escape(url)}">{escape(name)}</a></li>' for name, url in category_nav)
state_links_html = ''.join(f'<li><a href="{escape(url)}">Private Jobs in {escape(name)}</a></li>' for name, url in state_nav)
extra_nav_sections = (f'<section><h2>Jobs by Qualification and Work Preference</h2><ul>{category_links_html}</ul></section>' if category_links_html else '') + (f'<section><h2>Jobs by State</h2><ul>{state_links_html}</ul></section>' if state_links_html else '')
# Evergreen search-intent landing pages. These pages target distinct job-search
# intents while showing only real active vacancies from the same live job feed.
# They are not doorway pages: each includes unique guidance, live listings,
# self-canonical metadata, and links to the actual vacancy details.
keyword_landing_pages = [
    {
        "slug": "private-jobs",
        "title": "Latest Private Jobs in India",
        "seo_title": "Latest Private Jobs in India | Private Job Alert",
        "description": "Find the latest private jobs in India. Browse real vacancies by employer, role, location, qualification and experience on Private Job Alert.",
        "intro": "Private Job Alert helps candidates discover private-sector job openings across India. Browse current employer and recruiter listings, compare the job role and work location, and read the complete vacancy details before applying. New listings are added when employers publish active openings.",
        "heading": "Find private-sector jobs across India",
        "guidance": "Use this page to explore private company jobs, office roles, technical vacancies, sales positions, operations work and other employer-posted opportunities. Job availability changes as employers add or close vacancies, so check the individual job page for the latest status.",
        "tips": ["Check the employer name and actual work location.", "Review qualification, experience, salary and application deadline.", "Apply through the individual vacancy page and verify unclear details with the employer."],
    },
    {
        "slug": "naukri",
        "title": "Latest Naukri and Job Openings in India",
        "seo_title": "Latest Naukri and Job Openings in India | PJA",
        "description": "Search latest naukri and job openings in India. Review current private-sector vacancies, employer details and application steps.",
        "intro": "Looking for a naukri in a private company? Private Job Alert brings together active job openings shared by employers and recruiters. Browse available roles, check where the work is based, and compare the stated eligibility before you apply.",
        "heading": "Search current naukri opportunities",
        "guidance": "A suitable job depends on your skills, education, experience and preferred location. Read the complete vacancy description rather than relying on a short job title. The employer's own requirements take priority over general category labels.",
        "tips": ["Search for a role that matches your actual skills.", "Confirm whether the job is on-site, remote or location-specific.", "Never pay an unknown person for an interview, registration or job offer."],
    },
    {
        "slug": "free-job-alert",
        "title": "Free Job Alert – Latest Private Vacancies",
        "seo_title": "Free Job Alert – Latest Private Vacancies | PJA",
        "description": "Get a free job alert by browsing the latest private vacancies in India. Check active openings and apply through job details.",
        "intro": "Use Private Job Alert to browse job vacancy information without paying to view listings on this website. Explore current private-sector openings and open each vacancy to review the employer's description, eligibility and application instructions.",
        "heading": "Browse free job alerts and vacancies",
        "guidance": "A free listing does not mean that a recruiter, training provider or third party will never charge separately. Be cautious of anyone asking for money in exchange for an interview, selection or guaranteed employment. Confirm all terms directly with the employer.",
        "tips": ["Read the complete job description before applying.", "Check the deadline and contact details supplied for the vacancy.", "Do not pay fees to unknown recruiters or share financial credentials."],
    },
    {
        "slug": "latest-vacancies",
        "title": "Latest Job Vacancies in India",
        "seo_title": "Latest Job Vacancies in India | Private Job Alert",
        "description": "Explore the latest job vacancies in India across private employers. Check role, company, location and eligibility before applying.",
        "intro": "Find current job vacancies published by employers and recruiters on Private Job Alert. This page links to individual openings so candidates can review the role, employer, location and qualification information before sending an application.",
        "heading": "Explore current job vacancies",
        "guidance": "Vacancy details can change or close when an employer completes recruitment. Always use the individual vacancy page as the source for the latest available information and confirm missing details with the employer.",
        "tips": ["Compare the job title with the responsibilities in the description.", "Check the location and employment type.", "Submit your application only through the stated application route."],
    },
    {
        "slug": "fresher-jobs",
        "title": "Fresher Jobs and Entry-Level Vacancies in India",
        "seo_title": "Fresher Jobs in India | Private Job Alert",
        "description": "Explore fresher jobs and entry-level private vacancies in India. Check each employer's qualification and experience requirements.",
        "intro": "Private Job Alert helps fresh graduates and entry-level candidates explore private-sector vacancies. Not every listing is suitable for a fresher, so check the employer's stated experience and qualification requirements on each job page before applying.",
        "heading": "Find fresher and entry-level job opportunities",
        "guidance": "Only vacancies whose employer-provided details indicate fresher or entry-level eligibility should be treated as fresher jobs. If a listing asks for prior experience, do not assume that it is open to candidates without experience.",
        "tips": ["Read the experience requirement carefully.", "Prepare an accurate resume with education and relevant skills.", "Verify the employer and avoid anyone promising guaranteed selection for a fee."],
    },
    {
        "slug": "private-naukri",
        "title": "Private Naukri and Company Jobs in India",
        "seo_title": "Private Naukri and Company Jobs in India | PJA",
        "description": "Find private naukri and company job openings in India. Browse current vacancies and check employer requirements before applying.",
        "intro": "Explore private naukri opportunities shared by companies and recruiters on Private Job Alert. Browse active vacancies, check the company and work location, and review the eligibility and application process for each role.",
        "heading": "Explore private company jobs",
        "guidance": "Private-sector openings may include technical, administration, accounts, operations, sales, engineering and other roles depending on current employer demand. Use the vacancy details to confirm the actual responsibilities and requirements.",
        "tips": ["Check the company name and job location.", "Review salary and experience details when supplied.", "Use the job page's application option and confirm unclear terms with the employer."],
    },
]

# Use real live vacancies as the listing source. The pages remain useful even
# when a particular search-intent category has no matching role today.
for item in keyword_landing_pages:
    page_url = f'{BASE}/{item["slug"]}/'
    cards = ''.join(
        f'<article class="job nk-job-card seo-job-card"><div class="nk-job-main"><div class="nk-job-top"><div class="nk-job-title-wrap"><h3><a href="{escape(url)}">{escape(title)}</a></h3><p class="company">{escape(company)}</p></div></div><div class="nk-meta"><span>📍 {escape(location)}</span><span>🎓 {escape(qualification)}</span></div><div class="nk-job-bottom"><span class="muted">Active vacancy · Check details</span><div class="nk-actions"><a class="button nk-apply" href="{escape(url)}">View Job &amp; Apply</a></div></div></div></article>'
        for url, title, company, location, qualification in job_links
    )
    if not cards:
        cards = '<p>There are no active vacancies to display in this category right now. Browse the <a href="/jobs/">latest jobs page</a> and check again as employers publish new openings.</p>'
    tips_html = ''.join(f'<li>{escape(tip)}</li>' for tip in item["tips"])
    html = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(item["seo_title"])}</title><meta name="description" content="{escape(item["description"], quote=True)}"><meta name="robots" content="index,follow,max-image-preview:large"><link rel="canonical" href="{page_url}"><meta property="og:type" content="website"><meta property="og:title" content="{escape(item["title"], quote=True)}"><meta property="og:description" content="{escape(item["description"], quote=True)}"><meta property="og:url" content="{page_url}"><link rel="stylesheet" href="../style.css"><script defer src="../analytics.js"></script><script type="application/ld+json">{json.dumps({"@context":"https://schema.org","@type":"CollectionPage","name":item["title"],"url":page_url,"isPartOf":{"@type":"WebSite","name":"Private Job Alert","url":BASE+"/"}})}</script></head><body class="seo-landing"><header class="site-header"><a class="brand" href="/"><img class="brand-mark" src="/pja-logo.svg" alt="Private Job Alert logo"><span class="brand-copy"><strong>Private<span>Job</span>Alert</strong><small>LATEST JOBS <i>•</i> RIGHT OPPORTUNITIES <i>•</i> BRIGHT FUTURE</small></span></a><nav class="main-nav"><a href="/">⌂ <span>Home</span></a><a href="/jobs/">▤ <span>Latest Jobs</span></a><a href="/categories/">▦ <span>Job Categories</span></a><a href="/about/">● <span>About Us</span></a><a href="/contact/">☎ <span>Contact</span></a></nav><div class="header-actions"><a class="login-link" href="/account.html?role=employee">♙ Login</a><a class="register-link" href="/account.html?role=employee&mode=register">♟ Register</a><a class="register-link" href="/hr.html">＋ Post a Job</a></div></header><main><section class="seo-intro"><h1>{escape(item["title"])}</h1><p>{escape(item["intro"])}</p><h2>{escape(item["heading"])}</h2><p>{escape(item["guidance"])}</p></section><section><div class="section-head"><div><span class="section-kicker">FRESH OPPORTUNITIES</span><h2>Current job listings</h2></div><a class="text-link" href="/jobs/">View all jobs →</a></div><div class="seo-job-grid">{cards}</div></section><section class="seo-info"><h2>How to search and apply safely</h2><ul>{tips_html}</ul><p>Private Job Alert shares vacancy information to help candidates discover opportunities. A listing is not a guarantee of employer verification, interview or selection. Check the employer's details before sharing personal information or making decisions.</p><p><a href="/jobs/">Browse all latest private jobs in India →</a> · <a href="/job-verification/">Read our Job Verification Policy</a> · <a href="/contact/">Contact us</a></p></section></main><footer><div><b>Private Job Alert India</b><p>Find your next opportunity.</p></div><div><a href="/jobs/">Latest Jobs</a><a href="/categories/">Job Categories</a><a href="/contact/">Contact</a></div><span>© 2027 Private Job Alert India</span></footer><script defer src="/site-auth-header.js?v=global-auth-20261215b"></script></body></html>'''
    folder = ROOT / item["slug"]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "index.html").write_text(html, encoding="utf-8")



popular_searches = list(category_nav)
# Include evergreen search-intent pages in the jobs index navigation.
popular_searches.extend(
    (item["title"], f'{BASE}/{item["slug"]}/')
    for item in keyword_landing_pages
)
if rajasthan_jobs:
    popular_searches.append(('Private Jobs in Rajasthan', f'{BASE}/categories/rajasthan-private-jobs/'))
popular_searches.extend((f'Jobs in {city_name}', city_url) for city_name, city_url in city_nav)
popular_search_html = ' · '.join(f'<a href="{escape(url)}">{escape(name)}</a>' for name, url in popular_searches)
popular_search_section = f'<section><h2>Popular Job Searches</h2><p>{popular_search_html}</p></section>' if popular_search_html else ''
jobs_html = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Browse Private Job Vacancies in India | Private Job Alert</title><meta name="description" content="Explore current private-sector jobs in India. Compare employers, locations, qualifications and experience, then open each vacancy for application details."><meta name="robots" content="index,follow,max-image-preview:large"><link rel="canonical" href="{BASE}/jobs/"><script type="application/ld+json">{item_schema}</script><link rel="stylesheet" href="../style.css"><link rel="stylesheet" href="../homepage-overrides.css?v=home-master-20261118"><link rel="stylesheet" href="jobs-listing.css?v=jobs-cards-20261225"><script defer src="../analytics.js"></script></head><body><header class="site-header"><a class="brand" href="../"><img class="brand-mark" src="../pja-logo.svg" alt="Private Job Alert logo"><span class="brand-copy"><strong>Private<span>Job</span>Alert</strong><small>LATEST JOBS <i>•</i> RIGHT OPPORTUNITIES <i>•</i> BRIGHT FUTURE</small></span></a><nav class="main-nav"><a href="../">⌂ <span>Home</span></a><a href="../seeker.html">▣ <span>Job Seekers</span></a><a href="../hr.html">♟ <span>HR Portal</span></a><a href="./">▤ <span>Latest Jobs</span></a><a href="../#about">● <span>About Us</span></a><a href="../#contact">☎ <span>Contact</span></a></nav><div class="header-actions"><a class="login-link" href="../seeker.html">♙ Login</a><a class="register-link" href="../seeker.html">♟ Register</a></div></header><main><section class="hero-modern"><div class="hero-inner"><div class="hero-copy"><img class="hero-mark" src="../pja-logo.svg" alt="Private Job Alert"><span class="hero-eyebrow">LATEST PRIVATE JOBS</span><h1>Find Your Next Career Opportunity</h1><p class="hero-tagline">Explore current private job vacancies across India and find opportunities that match your career goals.</p></div></div></section><section class="jobs-listing-section"><div class="jobs-listing-heading"><div><span class="jobs-listing-kicker">EXPLORE OPPORTUNITIES</span><h2>Current Vacancies Across India</h2><p>Find the right opportunity and apply directly.</p></div><span class="jobs-count">{len(job_links)} Open Jobs</span></div><div class="jobs-listing-grid">{items or '<p>No active vacancies are currently available. Please check again soon.</p>'}</div></section>{city_links_section}{extra_nav_sections}{popular_search_section}<section><h2>Private Jobs Across India</h2><p>Private Job Alert helps job seekers find private-sector vacancies across India, including opportunities for freshers and experienced candidates. Check this page regularly for newly published jobs and use the job details pages to review eligibility, location, salary and application information.</p></section></main><footer>© 2026 Private Job Alert India</footer><script defer src="../site-auth-header.js?v=global-auth-20261215b"></script></body></html>'''
(JOBS_DIR / 'index.html').write_text(jobs_html, encoding='utf-8')

# Add evergreen landing pages before writing the main sitemap.
urls.extend(f'{BASE}/{item["slug"]}/' for item in keyword_landing_pages)
lastmod = datetime.now(timezone.utc).date().isoformat()
lines = ['<?xml version="1.0" encoding="UTF-8"?>','<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
job_lastmods = {f'{BASE}/jobs/{job_slug(job)}/': str(job.get('created_at') or lastmod)[:10] for job in jobs}
for url in urls:
    priority = '1.0' if url == BASE + '/' else ('0.9' if any(x in url for x in ['/categories/','/hr/','/jobs/']) else '0.8')
    accurate_lastmod = job_lastmods.get(url, lastmod)
    lines.append(f'<url><loc>{escape(url)}</loc><lastmod>{accurate_lastmod}</lastmod><changefreq>daily</changefreq><priority>{priority}</priority></url>')
lines.append('</urlset>')
(ROOT / 'sitemap.xml').write_text('\n'.join(lines) + '\n', encoding='utf-8')

# A dedicated sitemap keeps Google focused on active URLs that actually contain JobPosting markup.
job_lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
for job_url in job_sitemap_urls:
    job_lines.append(f'<url><loc>{escape(job_url)}</loc><lastmod>{job_lastmods.get(job_url, lastmod)}</lastmod></url>')
job_lines.append('</urlset>')
(ROOT / 'job-sitemap.xml').write_text('\n'.join(job_lines) + '\n', encoding='utf-8')
print(f'Generated {len(jobs)} job pages ({len(job_sitemap_urls)} JobPosting pages), latest-jobs index and {len(urls)} sitemap URLs.')


# Also generate crawlable SEO pages for every approved public community post.
import runpy
runpy.run_path(str(ROOT / 'scripts' / 'generate_posts.py'), run_name='__main__')
