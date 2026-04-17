import re
from collections import Counter
import streamlit as st
from core.db import init_db, get_conn

init_db()
conn = get_conn()

st.title("🧪 Fit Score (Auto-extract keywords)")

# ---------- Helpers ----------
STOPWORDS = {
    "the","and","or","to","of","a","an","in","on","for","with","at","by","from","as","is","are","was","were",
    "be","been","being","this","that","these","those","it","its","we","you","your","our","they","them","their",
    "will","can","may","must","should","able","ability","required","requirements","preferred","plus",
    "year","years","experience","including","include","etc","other","work","working","role","position","team",
    "day","days","week","weeks","month","months","job","skills","skill","strong","excellent","good","great"
}

def normalize(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s\-\+/#]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text

def extract_terms(text: str, terms: list[str]) -> dict:
    t = " " + normalize(text) + " "
    hits, misses = [], []
    hit_counts = {}
    for term in terms:
        pat = " " + normalize(term) + " "
        count = t.count(pat)
        if count > 0:
            hits.append(term)
            hit_counts[term] = count
        else:
            misses.append(term)
    return {"hits": hits, "misses": misses, "hit_counts": hit_counts}

def score_from_hits(num_hits: int, total: int) -> int:
    if total == 0:
        return 0
    return int(round((num_hits / total) * 100))

def auto_keywords(job_text: str, top_n: int = 25) -> list[str]:
    """
    Simple keyword extractor:
    - tokenizes
    - removes stopwords
    - keeps words len>=3
    - adds frequent 2-word phrases
    """
    t = normalize(job_text)
    words = [w for w in t.split(" ") if len(w) >= 3 and w not in STOPWORDS and not w.isdigit()]

    # single words
    uni = Counter(words)

    # bigrams (two-word phrases)
    bigrams = []
    for i in range(len(words) - 1):
        w1, w2 = words[i], words[i + 1]
        if w1 in STOPWORDS or w2 in STOPWORDS:
            continue
        bigrams.append(f"{w1} {w2}")
    bi = Counter(bigrams)

    # mix: prefer phrases with freq>=2, then fill with unigrams
    result = []
    for phrase, c in bi.most_common():
        if c >= 2:
            result.append(phrase)
        if len(result) >= max(5, top_n // 2):
            break

    for w, _ in uni.most_common():
        if w not in result:
            result.append(w)
        if len(result) >= top_n:
            break

    return result[:top_n]

# ---------- Load jobs ----------
jobs = conn.execute("SELECT id, company, title FROM jobs ORDER BY id DESC").fetchall()
if not jobs:
    st.info("Add at least one job in Job Tracker first.")
    st.stop()

options = [f"#{j['id']} — {j['company']} — {j['title']}" for j in jobs]
sel = st.selectbox("Select a saved job to score", options)
job_id = int(sel.split("—")[0].strip().lstrip("#"))

row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
job_label = f"{row['company']} — {row['title']}"
job_text = (row["job_description"] or "") + "\n" + (row["notes"] or "")

st.caption("Uses job_description + notes for scoring. (Paste key requirements into Notes for best results.)")

# ---------- Keyword source ----------
st.divider()
st.subheader("Keyword source")

TRACKS = {
    "Healthcare Admin / Patient Financial": [
        "patient", "registration", "insurance", "eligibility", "benefits verification",
        "prior authorization", "pre-certification", "billing", "claims", "self-pay",
        "payment arrangements", "charity", "CICP", "confidentiality", "HIPAA",
        "case manager", "medical records", "EMR", "customer service", "documentation",
    ],
    "Government Admin / Office Support": [
        "records management", "documentation", "data entry", "scheduling", "calendar",
        "coordination", "stakeholder", "public", "policy", "compliance", "procurement",
        "minutes", "correspondence", "filing", "reporting", "confidentiality",
    ],
    "Operations / Logistics": [
        "inventory", "shipping", "receiving", "warehouse", "fulfillment", "logistics",
        "SOP", "quality", "audit", "metrics", "KPI", "process improvement",
        "safety", "cross-functional", "tracking", "route", "staging",
    ],
    "Agile / Project Support": [
        "scrum", "agile", "backlog", "sprint", "kanban", "jira", "standup",
        "retrospective", "stakeholder", "requirements", "roadmap",
        "status updates", "blockers", "coordination", "deliverables",
    ],
}

source = st.radio("Use:", ["Track keywords", "Auto-extract from posting"], horizontal=True)

default_terms = []
if source == "Track keywords":
    track = st.selectbox("Track", list(TRACKS.keys()))
    default_terms = TRACKS[track]
else:
    n = st.slider("How many keywords to extract", min_value=10, max_value=60, value=30, step=5)
    if job_text.strip():
        default_terms = auto_keywords(job_text, top_n=n)
    else:
        default_terms = []

terms_text = st.text_area("Keywords (comma-separated) — edit anytime", value=", ".join(default_terms), height=120)
terms = [t.strip() for t in terms_text.split(",") if t.strip()]

c1, c2 = st.columns(2)
run = c1.button("Calculate", type="primary")
save = c2.button("Save score to this job")

if "last_fit" not in st.session_state:
    st.session_state.last_fit = None

def render_results(fit: dict):
    hits = fit["hits"]
    misses = fit["misses"]
    score = fit["score"]

    st.subheader(f"Results for: {job_label}")
    a, b, c = st.columns(3)
    a.metric("Fit Score", f"{score}/100")
    b.metric("Keywords found", f"{len(hits)} / {len(fit['terms'])}")
    c.metric("Missing keywords", f"{len(misses)}")

    if score >= 70:
        st.success("Strong match (keyword-based).")
    elif score >= 45:
        st.warning("Medium match — tailor your resume.")
    else:
        st.info("Lower match — consider skipping or tailor heavily.")

    with st.expander("Hits / Missing"):
        st.write("✅ Hits:", hits if hits else "(none)")
        st.write("⚠️ Missing:", misses if misses else "(none)")

if run:
    if not job_text.strip():
        st.error("This job has no description/notes. Add a job description in Job Tracker.")
        st.stop()
    if not terms:
        st.error("Keyword list is empty.")
        st.stop()

    res = extract_terms(job_text, terms)
    score = score_from_hits(len(res["hits"]), len(terms))

    st.session_state.last_fit = {
        "score": score,
        "hits": res["hits"],
        "misses": res["misses"],
        "terms": terms,
    }
    render_results(st.session_state.last_fit)

if save:
    if not st.session_state.last_fit:
        st.error("Click Calculate first.")
        st.stop()

    fit = st.session_state.last_fit
    conn.execute(
        "UPDATE jobs SET fit_score = ?, fit_hits = ?, fit_misses = ? WHERE id = ?",
        (int(fit["score"]), ", ".join(fit["hits"]), ", ".join(fit["misses"]), job_id),
    )
    conn.commit()
    st.success("Saved fit score + hits/misses to this job.")
