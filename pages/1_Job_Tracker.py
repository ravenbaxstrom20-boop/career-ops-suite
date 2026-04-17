import streamlit as st
from core.db import init_db, get_conn

init_db()
conn = get_conn()

st.title("📌 Job Tracker")

STATUSES = ["Saved", "Applied", "Interview", "Offer", "Rejected", "Closed"]

# -------- Add Job --------
with st.expander("➕ Add a job", expanded=True):
    c1, c2 = st.columns(2)
    company = c1.text_input("Company *")
    title = c2.text_input("Title *")

    c3, c4 = st.columns(2)
    status = c3.selectbox("Status", STATUSES, index=0)
    salary_range = c4.text_input("Salary range (optional)")

    c5, c6 = st.columns(2)
    date_applied = c5.text_input("Date applied (YYYY-MM-DD)", value="")
    next_followup = c6.text_input("Next follow-up (YYYY-MM-DD)", value="")

    link = st.text_input("Job link (optional)")
    notes = st.text_area("Notes")
    job_description = st.text_area("Job description (paste here)", height=180)

    if st.button("Add Job", type="primary"):
        if not company.strip() or not title.strip():
            st.error("Company and Title are required.")
        else:
            conn.execute(
                """
                INSERT INTO jobs (company, title, status, salary_range, date_applied, next_followup, link, notes, job_description)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    company.strip(), title.strip(), status,
                    salary_range.strip(), date_applied.strip(), next_followup.strip(),
                    link.strip(), notes.strip(), job_description.strip()
                ),
            )
            conn.commit()
            st.success("Saved.")
            st.rerun()

st.divider()

# -------- Browse / Filters --------
st.subheader("🔎 Saved jobs")

f1, f2 = st.columns([1, 2])
status_filter = f1.selectbox("Filter status", ["All"] + STATUSES, index=0)
search = f2.text_input("Search (company/title/notes)")

params = []
where = []

if status_filter != "All":
    where.append("status = ?")
    params.append(status_filter)

if search.strip():
    like = f"%{search.strip()}%"
    where.append("(company LIKE ? OR title LIKE ? OR notes LIKE ?)")
    params.extend([like, like, like])

sql = """
SELECT
  id, company, title, status, salary_range, date_applied, next_followup, link,
  notes, job_description,
  fit_score, fit_hits, fit_misses,
  tailored_bullets
FROM jobs
"""
if where:
    sql += " WHERE " + " AND ".join(where)
sql += " ORDER BY id DESC"

rows = conn.execute(sql, params).fetchall()
st.caption(f"{len(rows)} jobs found")

if not rows:
    st.info("No jobs found. Add one above.")
    st.stop()

# -------- List --------
for r in rows:
    with st.container(border=True):
        top = st.columns([4, 2, 2, 1])
        top[0].markdown(f"**#{r['id']} — {r['company']}** • {r['title']}")
        top[1].markdown(f"**Status:** {r['status']}")
        top[2].markdown(f"**Follow-up:** {r['next_followup'] or '—'}")

        if top[3].button("Delete", key=f"del_{r['id']}"):
            conn.execute("DELETE FROM jobs WHERE id = ?", (r["id"],))
            conn.commit()
            st.warning("Deleted.")
            st.rerun()

        meta = st.columns(3)
        meta[0].write(f"Applied: {r.get('date_applied') or '—'}")
        meta[1].write(f"Salary:", r["salary_range"] or "—")
        meta[2].write(f"Link:", r["link"] or "—")

        if r["notes"]:
            st.write(r["notes"])

        # Fit score badge
        if r["fit_score"] is not None:
            score = int(r["fit_score"])
            if score >= 70:
                st.success(f"Fit Score: {score}/100 (Strong match)")
            elif score >= 45:
                st.warning(f"Fit Score: {score}/100 (Medium match)")
            else:
                st.info(f"Fit Score: {score}/100 (Lower match)")
        else:
            st.caption("Fit Score: (not calculated yet)")

        with st.expander("Fit Score details (hits / missing)"):
            st.write("✅ Hits:", r["fit_hits"] or "(none saved)")
            st.write("⚠️ Missing:", r["fit_misses"] or "(none saved)")

        with st.expander("View job description"):
            st.write(r["job_description"] or "(none)")

        with st.expander("Tailored bullets (saved)"):
            if r["tailored_bullets"]:
                st.text_area(
                    "Copy/paste bullets:",
                    value=r["tailored_bullets"],
                    height=200,
                    key=f"bullets_{r['id']}",
                )
            else:
                st.info("No tailored bullets saved yet. Go to Resume Tailor → Generate → Save.")
