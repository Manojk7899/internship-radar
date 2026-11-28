#!/usr/bin/env python3
"""
Internship radar: pulls software INTERNSHIPS from public company job boards,
scores them against a Rust / backend profile (Class of 2028), and writes docs/jobs.json.

No API keys, no login, no personal data.
Run directly (python radar.py) or import scan() from the Streamlit app.
"""

from __future__ import annotations

import json
import re
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).parent
UA = {"User-Agent": "Mozilla/5.0 (compatible; internship-radar/1.0)"}
TODAY = datetime.now(timezone.utc).strftime("%Y-%m-%d")

TAG_RE = re.compile(r"<[^>]*>")
ENT_RE = re.compile(r"&[a-z]+;", re.I)
WS_RE = re.compile(r"\s+")

# --- hard filters -----------------------------------------------------------
SENIOR_RE = re.compile(
    r"\b(senior|sr|staff|principal|lead|leader|director|head|vp|chief|architect|"
    r"manager|mgr|iii|iv|ii|3|4|5)\b",
    re.I,
)
LEVEL_RE = re.compile(
    r"(?:sde|sse|swe|lvl|level|grade|band)[ _-]*[2-9]"
    r"|\bl[ _-]?[2-9]\b"
    # "Security Engineer 2", "Data Scientist - 3", "Developer II" etc.
    r"|\b(?:engineer|developer|analyst|scientist|programmer|architect)\s*[-_]?\s*[2-9]\b",
    re.I,
)

INDIA_RE = re.compile(
    r"\b(india|bangalore|bengaluru|hyderabad|pune|chennai|mumbai|delhi|gurgaon|"
    r"gurugram|noida|kolkata|ahmedabad|jaipur|kochi|coimbatore|indore|"
    r"thiruvananthapuram|trivandrum|bhubaneswar|chandigarh|nagpur|mysore|mysuru)\b",
    re.I,
)

# Used to flag remote roles tied to another country (visa / timezone risk).
NON_INDIA_RE = re.compile(
    r"\b(usa|u\.s\.|united states|america|canada|toronto|vancouver|mexico|brazil|"
    r"argentina|colombia|latam|poland|warsaw|germany|berlin|munich|france|paris|"
    r"spain|madrid|portugal|lisbon|netherlands|amsterdam|ireland|dublin|uk|"
    r"united kingdom|london|sweden|norway|denmark|switzerland|zurich|israel|"
    r"tel aviv|australia|sydney|melbourne|new zealand|singapore|japan|tokyo|korea|"
    r"china|shanghai|beijing|hong kong|taiwan|vietnam|thailand|philippines|manila|"
    r"indonesia|jakarta|malaysia|dubai|uae|emea|nyc|new york|san francisco|seattle|"
    r"austin|boston|chicago|denver|atlanta|los angeles|portland|dallas|miami|"
    r"washington|california|texas|florida|ontario|quebec)\b",
    re.I,
)
REMOTE_RE = re.compile(r"\b(remote|work from home|wfh|anywhere|distributed)\b", re.I)
REMOTE_BODY_RE = re.compile(
    r"(fully remote|100% remote|remote[- ]first|remote internship|remote intern\b|remote role|"
    r"remote position|this is a remote|work from home|\bwfh\b|work remotely|remote \(india\)|remote - india)",
    re.I,
)
BLR_RE = re.compile(r"\b(bangalore|bengaluru)\b", re.I)
JUNIOR_OK_RE = re.compile(
    r"\b(sde\s*-?\s*(1|i)|software engineer\s*-?\s*(1|i)|engineer\s*-?\s*(1|i))\b", re.I
)
TECH_ROLE_RE = re.compile(
    r"\b(engineer|engineering|developer|sde|programmer|software|rust|python|golang|web|api|systems|platform|infrastructure|"
    r"security|cloud|sre|data scien|machine learning|ml|ai|"
    r"full.?stack|backend|back.?end|frontend|front.?end|android|mobile|qa|sdet|test|"
    r"devops|analyst|research)\b",
    re.I,
)
NON_TECH_RE = re.compile(
    r"\b(sales|marketing|recruit|talent|hr|people|finance|account|legal|writer|content|"
    r"design|ux|ui designer|product manage|program manage|project manage|customer success|"
    r"business development|operations|supply|logistics|partner|enablement|product research|"
    r"specialist)\b",
    re.I,
)
# Must be an internship-type role. Word boundaries so "Internal Tools" or "International" never match.
INTERN_TITLE_RE = re.compile(r"\b(intern|interns|internship|trainee|apprentice|apprenticeship|co-?op)\b", re.I)
BATCH_KW_RE = re.compile(r"(batch|graduat\w*|pass(?:ing|ed)?[ -]?out|class of)", re.I)
PREFINAL_RE = re.compile(r"pre[- ]?final[- ]?year", re.I)
FINALYEAR_RE = re.compile(r"\bfinal[- ]?year\b", re.I)
YEARS_RE = re.compile(r"(\d{1,2})\s*(?:\+|-|–|to)?\s*(\d{1,2})?\s*(?:\+)?\s*year", re.I)


def strip_html(h):
    return WS_RE.sub(" ", ENT_RE.sub(" ", TAG_RE.sub(" ", h or ""))).strip()


def get_json(url, retries=3):
    for _ in range(retries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
        except Exception:
            pass
    return None


# --- sources ----------------------------------------------------------------

def greenhouse(token):
    j = get_json("https://boards-api.greenhouse.io/v1/boards/%s/jobs?content=true" % token)
    if not j or "jobs" not in j:
        return []
    out = []
    for x in j["jobs"]:
        out.append({
            "id": "gh-%s-%s" % (token, x.get("id")),
            "company": token,
            "title": x.get("title") or "",
            "location": (x.get("location") or {}).get("name") or "",
            "url": x.get("absolute_url") or "",
            "posted": (x.get("updated_at") or "")[:10],
            "text": strip_html(x.get("content") or "")[:4000],
        })
    return out


def lever(token):
    j = get_json("https://api.lever.co/v0/postings/%s?mode=json" % token)
    if not isinstance(j, list):
        return []
    out = []
    for x in j:
        created = x.get("createdAt")
        posted = ""
        if created:
            posted = datetime.fromtimestamp(created / 1000, timezone.utc).strftime("%Y-%m-%d")
        lists = " ".join(l.get("content", "") for l in (x.get("lists") or []))
        out.append({
            "id": "lv-%s-%s" % (token, x.get("id")),
            "company": token,
            "title": x.get("text") or "",
            "location": (x.get("categories") or {}).get("location") or "",
            "url": x.get("hostedUrl") or "",
            "posted": posted,
            "text": strip_html((x.get("descriptionPlain") or "") + " " + lists)[:4000],
        })
    return out


def ashby(token):
    j = get_json("https://api.ashbyhq.com/posting-api/job-board/%s" % token)
    if not j or "jobs" not in j:
        return []
    out = []
    for x in j["jobs"]:
        out.append({
            "id": "ab-%s-%s" % (token, x.get("id")),
            "company": token,
            "title": x.get("title") or "",
            "location": x.get("location") or "",
            "url": x.get("jobUrl") or x.get("applyUrl") or "",
            "posted": (x.get("publishedAt") or "")[:10],
            "text": strip_html(x.get("descriptionHtml") or "")[:4000],
        })
    return out


# --- scoring ----------------------------------------------------------------

def min_years(text):
    best = 0
    for m in YEARS_RE.finditer(text):
        lo = int(m.group(1))
        if 0 < lo < 25:
            best = max(best, lo)
    return best


_PHRASE_CACHE = {}


def has_phrase(phrase, text):
    """Whole-word phrase match, so 'rust' does not match 'trust' and 'git' not 'digital'."""
    rx = _PHRASE_CACHE.get(phrase)
    if rx is None:
        rx = re.compile(r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])", re.I)
        _PHRASE_CACHE[phrase] = rx
    return rx.search(text) is not None


def batch_years(text):
    """Graduation years mentioned next to words like 'batch' / 'graduating' / 'class of'."""
    ys = set()
    for m in BATCH_KW_RE.finditer(text):
        window = text[max(0, m.start() - 60): m.end() + 60]
        ys.update(int(y) for y in re.findall(r"\b(20[2-3]\d)\b", window))
    return ys


def score(job, cfg):
    title = (job.get("title") or "").lower()
    body = (job.get("text") or "").lower()
    loc_raw = job.get("location") or ""
    hay = title + " " + loc_raw.lower() + " " + body

    # Internships only.
    if not INTERN_TITLE_RE.search(title):
        return None
    if NON_TECH_RE.search(title):
        return None
    if not TECH_ROLE_RE.search(title):
        return None
    if SENIOR_RE.search(title) and not JUNIOR_OK_RE.search(title):
        return None
    if LEVEL_RE.search(title):
        return None
    for bad in cfg["disqualify"]:
        if bad in title:
            return None

    years = min_years(title + " " + body[:2500])
    if years >= 3:
        return None

    # Skills from the resume profile.
    s = 0
    matched = []
    for k, v in cfg["skills"].items():
        if has_phrase(k, hay):
            s += v
            matched.append(k)
    rust = any(k in matched for k in ("rust", "tokio", "axum", "actix", "sqlx", "rustacean"))

    # Internship quality: PPO / return offer / stipend.
    perks = False
    for k, v in cfg["internshipSignals"].items():
        if has_phrase(k, body[:2500]) or has_phrase(k, title):
            s += v
            perks = True

    # Eligibility for the Class-of-2028 batch.
    el = cfg["eligibility"]
    batch_match = None
    ys = batch_years(title + " " + body[:3000])
    if ys:
        if el["batchYear"] in ys:
            s += el["batchMatchBonus"]
            batch_match = True
        else:
            s += el["batchMismatchPenalty"]
            batch_match = False
    head = body[:3000]
    for k, v in el["goodPhrases"].items():
        if has_phrase(k, head):
            s += v
    if FINALYEAR_RE.search(PREFINAL_RE.sub(" ", head)):
        s += el["finalYearPenalty"]

    loc = ((job.get("title") or "") + " " + loc_raw).lower()
    for k, v in cfg["locationBoost"].items():
        if has_phrase(k, loc):
            s += v

    # Location tagging. Nothing is dropped here any more: every internship is kept and
    # tagged, and the dashboard's Location filter decides what to show.
    #   bangalore -> Bangalore, any mode (onsite / hybrid / WFH)
    #   remote    -> remote (from the location, or the description says so)
    #   india     -> another Indian city, onsite
    #   abroad    -> another country, onsite
    in_blr = bool(BLR_RE.search(loc))
    remote = bool(REMOTE_RE.search(loc))
    if not in_blr and not remote and REMOTE_BODY_RE.search(body[:1500]):
        remote = True
    india_loc = bool(INDIA_RE.search(loc))
    abroad = bool(NON_INDIA_RE.search(loc)) and not in_blr and not india_loc
    if in_blr:
        region = "bangalore"
    elif remote:
        region = "remote"
    elif india_loc:
        region = "india"
    elif abroad:
        region = "abroad"
    else:
        region = "unknown"
    if remote and abroad:
        s += cfg.get("remoteAbroadPenalty", 0)
    fit = in_blr or remote

    out = dict((k, v) for k, v in job.items() if k != "text")
    out.update({
        "score": s,
        "intern": True,
        "rust": rust,
        "ppo": perks,
        "batchMatch": batch_match,
        "years": years,
        "bangalore": in_blr,
        "remote": remote,
        "abroad": abroad,
        "region": region,
        "fit": fit,
        "skills": matched[:8],
    })
    return out


# --- main -------------------------------------------------------------------

def scan(seen=None):
    """Fetch, filter and score every configured board. Returns (jobs, seen)."""
    cfg = json.loads((ROOT / "scoring.json").read_text(encoding="utf-8"))
    companies = json.loads((ROOT / "companies.json").read_text(encoding="utf-8"))
    seen = dict(seen or {})

    tasks = []
    for c in companies.get("greenhouse", []):
        tasks.append((greenhouse, c))
    for c in companies.get("lever", []):
        tasks.append((lever, c))
    for c in companies.get("ashby", []):
        tasks.append((ashby, c))

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(lambda t: t[0](t[1]), tasks))

    raw = [j for batch in results for j in batch]
    print("fetched %d raw postings from %d boards" % (len(raw), len(tasks)))

    scored = []
    for j in raw:
        r = score(j, cfg)
        if r and r["score"] >= cfg["minScore"]:
            scored.append(r)

    by_key = {}
    for j in scored:
        k = j["company"] + "::" + j["title"].lower() + "::" + (j.get("location") or "").lower()
        if k not in by_key or by_key[k]["score"] < j["score"]:
            by_key[k] = j

    jobs = []
    for j in by_key.values():
        j["firstSeen"] = seen.get(j["id"], TODAY)
        j["isNew"] = j["firstSeen"] == TODAY
        jobs.append(j)

    jobs.sort(key=lambda j: (not j["fit"], not j["isNew"], not j["rust"], not j["bangalore"], -j["score"]))
    for j in jobs:
        seen[j["id"]] = j["firstSeen"]
    return jobs, seen


def main():
    docs = ROOT / "docs"
    docs.mkdir(exist_ok=True)
    seen_path = docs / "seen.json"
    seen = {}
    if seen_path.exists():
        seen = json.loads(seen_path.read_text(encoding="utf-8"))

    jobs, seen = scan(seen)

    payload = {
        "updated": datetime.now(timezone.utc).isoformat(),
        "count": len(jobs),
        "jobs": jobs,
    }
    (docs / "jobs.json").write_text(json.dumps(payload, indent=1), encoding="utf-8")
    seen_path.write_text(json.dumps(seen), encoding="utf-8")

    fresh = sum(1 for j in jobs if j["isNew"])
    blr = sum(1 for j in jobs if j["bangalore"])
    rst = sum(1 for j in jobs if j["rust"])
    print("kept %d internships (%d new today, %d Bangalore, %d remote, %d other India, %d abroad, %d Rust-related)"
          % (len(jobs), fresh, blr, sum(1 for j in jobs if j["region"] == "remote"),
             sum(1 for j in jobs if j["region"] == "india"),
             sum(1 for j in jobs if j["region"] == "abroad"), rst))


if __name__ == "__main__":
    main()