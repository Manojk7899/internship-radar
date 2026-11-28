# Internship Radar

A free internship tracker for software roles in Bangalore / India, tuned for a
**Rust + backend** profile (Class of 2028).

Every morning it pulls openings from companies' own public job boards (Greenhouse, Lever,
Ashby), keeps **only internship-type roles** (intern, trainee, apprentice, co-op), scores
them against the skills on the resume, and shows them in a dashboard with an application
tracker. No API keys, no login, nothing stored about you.

| Piece | File | Runs on |
|---|---|---|
| The scan | `radar.py` -> writes `docs/jobs.json` | GitHub Actions, 07:00 IST daily (free) |
| The dashboard | `streamlit_app.py` | Streamlit Community Cloud (free) |
| Static fallback | `docs/index.html` | GitHub Pages (optional) |

## Setup

1. **Create a public GitHub repo** and push this folder to it. Keep it free of resume, phone
   number and email.
2. **Settings -> Actions -> General -> Workflow permissions -> Read and write** -> Save.
3. **Actions tab -> Internship Radar -> Run workflow** for the first scan.
4. **share.streamlit.io** -> sign in with GitHub -> *Create app* -> pick your repo, branch
   `main`, main file `streamlit_app.py`. It redeploys after every daily scan.
5. (Optional) **Settings -> Pages** -> branch `main`, folder `/docs`, then replace
   `YOUR-APP-NAME` in `docs/index.html` with your Streamlit URL.

Run locally: `pip install -r requirements.txt && python radar.py && streamlit run streamlit_app.py`

## What each run does

- Pulls every open posting from the boards in `companies.json`
- **Keeps only internships** (title must say intern / trainee / apprentice / co-op)
- Drops senior, staff, lead, manager, level 2+, or anything asking 3+ years
- Drops non-engineering roles (sales, HR, design, marketing, ...)
- **Location rule:** keeps Bangalore roles (onsite, hybrid or WFH). Anywhere else - another Indian city, state or country - is kept only if it is a remote internship. Remote roles tied to another country get a small score penalty and a red badge, since they may need local work authorisation; a sidebar checkbox hides them
- Scores the rest and marks anything never seen before as **NEW**

## How the score works (`scoring.json`)

| Signal | Examples | Points |
|---|---|---|
| Resume skills | rust 18, tokio 10, axum 10, sqlx 8, postgres 7, backend 7, tcp 6, docker 4 | summed |
| Internship perks | PPO / return offer 8-10, stipend 3 | summed |
| Batch eligibility | mentions 2028 batch +20, only other batches -25, "pre-final year" +15, "final year" -10 | summed |
| Location | Bangalore 20, India 10, remote / WFH 8, remote tied to another country -10 | summed |

Skills use whole-word matching, so `rust` never matches "trust". The score is a sorting aid:
a 30 you're excited about beats a 70 you aren't. Dashboard badges: **Rust**, **PPO**, **2028 batch**.

## Tuning

- **Add companies** (the biggest lever): `python tools/find_board.py razorpay swiggy` and paste
  hits into `companies.json`. Tokens in the second group of that file are unverified guesses;
  wrong ones are silently skipped.
- **Change skills / weights** in `scoring.json`. Change `batchYear` if it ever applies to someone else.
- Lower `minScore` to see more, raise it for less noise.

## What it does not do

It does not auto-apply (the boards sit behind reCAPTCHA, and the questions that decide an
application are ones a bot answers badly). It also only sees companies with public boards.
Internship postings are far rarer than full-time ones there, so expect a short list: also set
alerts on Internshala, LinkedIn, Wellfound and Unstop, and check career pages of Rust-heavy
companies by hand.

Tracker statuses live on Streamlit's temporary disk and reset on redeploy; use the CSV
download / restore in the **My applications** tab.
