"""Conservative location normalization for SEO JobPosting structured data."""
import re

STATE_NAMES = {
    "andhra pradesh": "Andhra Pradesh",
    "arunachal pradesh": "Arunachal Pradesh",
    "assam": "Assam",
    "bihar": "Bihar",
    "chhattisgarh": "Chhattisgarh",
    "goa": "Goa",
    "gujarat": "Gujarat",
    "haryana": "Haryana",
    "himachal pradesh": "Himachal Pradesh",
    "jharkhand": "Jharkhand",
    "karnataka": "Karnataka",
    "kerala": "Kerala",
    "madhya pradesh": "Madhya Pradesh",
    "maharashtra": "Maharashtra",
    "manipur": "Manipur",
    "meghalaya": "Meghalaya",
    "mizoram": "Mizoram",
    "nagaland": "Nagaland",
    "odisha": "Odisha",
    "orissa": "Odisha",
    "punjab": "Punjab",
    "rajasthan": "Rajasthan",
    "sikkim": "Sikkim",
    "tamil nadu": "Tamil Nadu",
    "telangana": "Telangana",
    "tripura": "Tripura",
    "uttar pradesh": "Uttar Pradesh",
    "uttarakhand": "Uttarakhand",
    "west bengal": "West Bengal",
    "jammu and kashmir": "Jammu and Kashmir",
    "ladakh": "Ladakh",
    "puducherry": "Puducherry",
    "andaman and nicobar islands": "Andaman and Nicobar Islands",
    "dadra and nagar haveli and daman and diu": "Dadra and Nagar Haveli and Daman and Diu",
}

STATE_ALIASES = {
    "rj": "Rajasthan",
    "karala": "Kerala",
    "kerela": "Kerala",
    "tn": "Tamil Nadu",
    "tamilnadu": "Tamil Nadu",
    "ts": "Telangana",
    "tg": "Telangana",
    "cg": "Chhattisgarh",
    "gj": "Gujarat",
    "hr": "Haryana",
    "mh": "Maharashtra",
    "ka": "Karnataka",
    "kl": "Kerala",
    "ap": "Andhra Pradesh",
    "od": "Odisha",
    "or": "Odisha",
    "up": "Uttar Pradesh",
    "mp": "Madhya Pradesh",
    "wb": "West Bengal",
    "br": "Bihar",
    "pb": "Punjab",
    "uk": "Uttarakhand",
    "ua": "Uttarakhand",
    "hp": "Himachal Pradesh",
}

CITY_TO_REGION = {
    "ahmedabad": "Gujarat",
    "surat": "Gujarat",
    "barmer": "Rajasthan",
    "chandigarh": "Chandigarh",
    "bhubaneswar": "Odisha",
    "gurgaon": "Haryana",
    "gurugram": "Haryana",
    "hyderabad": "Telangana",
    "jaipur": "Rajasthan",
    "ajmer": "Rajasthan",
    "jaisalmer": "Rajasthan",
    "jodhpur": "Rajasthan",
    "kochi": "Kerala",
    "new delhi": "Delhi",
    "delhi": "Delhi",
    "tiruppur": "Tamil Nadu",
    "tongi": "Gazipur",
}

GENERIC_LOCATIONS = {
    "", "india", "in", "bangladesh", "bd", "remote", "work from home",
    "work-from-home", "wfh", "pan india", "all india", "india wide",
    "anywhere", "multiple locations", "various locations", "nearby",
    "not specified", "not mentioned", "n/a", "na",
}

def _clean(value):
    return re.sub(r"\s+", " ", str(value or "")).strip(" ,.-")

def normalize_state(value):
    text = _clean(value)
    if not text:
        return ""
    low = text.casefold()
    if low in STATE_ALIASES:
        return STATE_ALIASES[low]
    return STATE_NAMES.get(low, text)

def is_specific_city(value):
    """True only for a single plausible locality, never a state or multi-city label."""
    text = _clean(value)
    low = text.casefold()
    if low in GENERIC_LOCATIONS or low in STATE_NAMES or low in STATE_ALIASES:
        return False
    if re.search(r"[,/;|&]", text):
        return False
    if re.search(r"\b(nearby|near|multiple|various|all india|pan india|anywhere|remote|work from home|wfh)\b", low):
        return False
    return bool(text)

def _state_in_text(value):
    text = _clean(value)
    matches = []
    for low, canonical in STATE_NAMES.items():
        if re.search(r"(?<![A-Za-z])" + re.escape(low) + r"(?![A-Za-z])", text, flags=re.IGNORECASE):
            matches.append(canonical)
    unique = sorted(set(matches))
    return unique[0] if len(unique) == 1 else ""

def _city_from_raw(value):
    text = _clean(value)
    if is_specific_city(text):
        return text
    # A single city plus a state (for example "Jaipur, Rajasthan") is usable.
    # More than one plausible city, or a nearby/multiple-location label, is not.
    if re.search(r"\b(nearby|near|multiple|various|all india|pan india|anywhere)\b", text, flags=re.IGNORECASE):
        return ""
    parts = [_clean(part) for part in re.split(r"[,/;|]", text)]
    candidates = [part for part in parts if is_specific_city(part)]
    return candidates[0] if len(candidates) == 1 else ""

def normalize_job_location(raw_location, city_value=None, state_value=None,
                           inferred_city="", inferred_region="", country_code="IN"):
    """Return a verified single city and normalized region without inventing a locality."""
    raw = _clean(raw_location)
    region = normalize_state(state_value) or normalize_state(inferred_region)
    raw_region = _state_in_text(raw)
    city_candidate = _clean(city_value) or _clean(inferred_city)
    if not city_candidate and not city_value:
        city_candidate = _city_from_raw(raw)
    city = city_candidate if is_specific_city(city_candidate) else ""
    if city:
        region = CITY_TO_REGION.get(city.casefold(), region)
    elif raw_region:
        # When the location itself names a state, do not let a conflicting city/state
        # field turn that state into a fake city.
        region = raw_region
    return city, region

def extract_known_cities(value):
    """Return only explicitly named cities known to the location map.

    This supports genuine multi-city vacancies without collapsing them into one
    guessed locality. Unrecognized text such as 'nearby' is ignored.
    """
    parts = [_clean(part).casefold() for part in re.split(r"[,/;|&]", _clean(value))]
    canonical = {"gurgaon": "Gurugram", "new delhi": "New Delhi"}
    result = []
    for part in parts:
        if part in CITY_TO_REGION:
            city = canonical.get(part, part.title())
            if city not in result:
                result.append(city)
    return result
