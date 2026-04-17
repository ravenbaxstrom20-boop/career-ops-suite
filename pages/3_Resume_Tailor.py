import re
from collections import Counter
import streamlit as st
from core.db import init_db, get_conn

init_db()
conn = get_conn()

st.title("🧷 Resume Tailor (Auto-extract keywords + Save per job)")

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

def tokenize(text: str) -> set[str]:
    t = normalize(text)
    return set([w for w in t.split(" ") if len(w) >= 3])

def split_bullets(raw: str) -> list[str]:
    lines = [l.strip("•- \t") for l in raw.splitlines()]
    return [l.strip() for l in lines if l.strip()]

def rank_bullets(bullets: list[str], job_text: str) -> list[tuple[int, str]]:
    job_words = tokenize(job_text)
    scored = []
    for b in bullets:
        overlap = len(job_words.intersection(tokenize(b)))
        scored.append((overlap, b))
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored

def auto_keywords(job_text: str, top_n: int = 25) -> list[str]:
    t = normalize(job_text)
    words = [w for w in t.split(" ") if len(w) >= 3 and w not in STOPWORDS and not w.isdigit()]
    uni = Counter(words)

    bigrams = []
    for i in range(len(words) - 1):
        w1, w2 = words[i], words[i + 1]
        if w1 in STOPWORDS or w2 in STOPWORDS:
            continue
        bigrams.append(f"{w1} {w2}")
    bi = Counter(bigrams)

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

def find_hits(job_text: str, keywords: list[str]) -> list[str]:
    t = " " + normalize(job_text) + " "
    hits = []
    for k in keywords:
        if (" " + normalize(k) + " ") in t:
            hits.append(k)
    return hits

def stronger_rewrite(bullet: str, weave: list[str]) -> str:
    """
    Simple, honest rewrite:
    - keep your bullet
    - prepend an action verb if missing
    - weave 1–2 keywords as a short clause
    """
    b = bullet.strip()
    if not b:
        return b

    # If bullet doesn't start with a verb-like word, lightly normalize
    if not re.match(r"^[a-zA-Z]+", b):
        b = "Delivered " + b

    if weave:
        k = ", ".join(weave[:2])
        if " (" in b:
            return b
        return f"{b} — aligned with {k}"
    return b

# ---------- Job selection ----------
jobs = conn.execute("SELECT id, company, title FROM jobs ORDER BY id DESC").fetchall()
if not jobs:
    st.info("Add at least one job in Job Tracker first.")
    st.stop()

options = [f"#{j['id']} — {j['company']} — {j['title']}" for j in jobs]
sel = st.selectbox("Select a saved job", options)
job_id = int(sel.split("—")[0].strip().lstrip("#"))

row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
job_label = f"{row['company']} — {row['title']}"
job_text = (row["job_description"] or "") + "\n" + (row["notes"] or "")

st.caption("Uses job_description + notes. Paste the posting into Job Description for best results.")

st.divider()
st.subheader("Base bullet bank (paste your best bullets)")
base_raw = st.text_area("One bullet per line", height=220)

# ---------- Keyword source ----------
st.subheader("Keyword source for tailoring")

TRACK_KEYWORDS = {
    "Healthcare Admin / Patient Financial": [
        "patient", "registration", "insurance", "eligibility", "benefits verification",
        "prior authorization", "pre-certification", "billing", "claims", "self-pay",
        "payment arrangements", "charity", "confidentiality", "documentation",
    ],
    "Government Admin / Office Support": [
        "records management", "documentation", "data entry", "scheduling",
        "coordination", "compliance", "reporting", "correspondence",
    ],
    "Operations / Logistics": [
        "inventory", "shipping", "receiving", "warehouse", "fulfillment",
        "audit", "metrics", "KPI", "process improvement", "tracking",
    ],
    "Agile / Project Support": [
        "scrum", "agile", "backlog", "sprint", "kanban", "jira",
        "standup", "retrospective", "requirements", "stakeholder",
    ],
}

source = st.radio("Use:", ["Track keywords", "Auto-extract from posting"], horizontal=True)

default_terms = []
if source == "Track keywords":
    track = st.selectbox("Track", list(TRACK_KEYWORDS.keys()))
    default_terms = TRACK_KEYWORDS[track]
else:
    n = st.slider("How many keywords to extract", min_value=10, max_value=60, value=30, step=5)
    default_terms = auto_keywords(job_text, top_n=n) if job_text.strip() else []

extra = st.text_input("Optional extra keywords (comma-separated)", value="")
default_terms = default_terms + [k.strip() for k in extra.split(",") if k.strip()]

terms_text = st.text_area("Keywords (comma-separated) — edit anytime", value=", ".join(default_terms), height=110)
keywords = [t.strip() for t in terms_text.split(",") if t.strip()]

c1, c2, c3 = st.columns(3)
calc = c1.button("Generate", type="primary")
save = c2.button("Save bullets to this job")
load_saved = c3.button("Load saved bullets")

if "last_bullets" not in st.session_state:
    st.session_state.last_bullets = None

if load_saved:
    if row["tailored_bullets"]:
        st.session_state.last_bullets = row["tailored_bullets"]
        st.success("Loaded saved bullets from this job.")
    else:
        st.info("No saved bullets on this job yet.")

if calc:
    if not job_text.strip():
        st.error("This job has no description/notes. Add a job description in Job Tracker.")
        st.stop()

    bullets = split_bullets(base_raw)
    if len(bullets) < 3:
        st.error("Paste at least 3 bullets (one per line).")
        st.stop()

    ranked = rank_bullets(bullets, job_text)
    hits = find_hits(job_text, keywords)
    weave = hits[:8]  # weave targets

    tailored_list = []
    for _, b in ranked[:6]:
        tailored_list.append(stronger_rewrite(b, weave))

    bullets_text = "\n".join([f"• {b}" for b in tailored_list])
    st.session_state.last_bullets = bullets_text

    st.subheader(f"Tailored bullets for: {job_label}")
    st.text_area("Copy/paste these (edit to match your real experience):", value=bullets_text, height=240)

if save:
    if not st.session_state.last_bullets:
        st.error("Click Generate first.")
        st.stop()

    conn.execute(
        "UPDATE jobs SET tailored_bullets = ? WHERE id = ?",
        (st.session_state.last_bullets, job_id),
    )
    conn.commit()
    st.success("Saved tailored bullets to this job.")
