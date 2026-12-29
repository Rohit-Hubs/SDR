"""Clean, minimal AI SDR Web UI — Black, White & Orange.

Run with:
    python -m streamlit run app.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from sdr.crawler import crawl_website, normalize_url
from sdr.export import export_report
from sdr.icp import build_icp
from sdr.leads import find_leads
from sdr.models import SDRReport
from sdr.outreach import generate_outreach

load_dotenv()

st.set_page_config(
    page_title="AI SDR",
    layout="wide",
    initial_sidebar_state="collapsed",
)

CUSTOM_CSS = """
<style>
  /* Hide Streamlit chrome */
  #MainMenu, footer, header[data-testid="stHeader"] { visibility: hidden; height: 0; }
  .block-container { padding-top: 1.5rem; padding-bottom: 2.5rem; max-width: 1180px; }

  /* Core Black / White / Orange tokens */
  .stApp { background-color: #FFFFFF; color: #111111; }

  /* Header */
  .top-bar {
    background: #111111;
    color: #FFFFFF;
    padding: 1.15rem 1.5rem;
    border-radius: 10px;
    border-left: 5px solid #FF5A1F;
    margin-bottom: 1.25rem;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  .top-bar-title {
    font-size: 1.35rem;
    font-weight: 800;
    letter-spacing: -0.02em;
    margin: 0;
  }
  .top-bar-title span { color: #FF5A1F; }
  .top-bar-tag {
    background: #FF5A1F;
    color: #FFFFFF;
    font-size: 0.75rem;
    font-weight: 700;
    padding: 0.28rem 0.75rem;
    border-radius: 999px;
  }

  /* Primary Button */
  .stButton > button {
    background-color: #FF5A1F !important;
    color: #FFFFFF !important;
    border: none !important;
    font-weight: 700 !important;
    border-radius: 6px !important;
    height: 2.6rem !important;
  }
  .stButton > button:hover {
    background-color: #E04810 !important;
  }

  /* Secondary / Download Buttons */
  .stDownloadButton > button {
    background: #FFFFFF !important;
    color: #111111 !important;
    border: 1.5px solid #111111 !important;
    font-weight: 600 !important;
    border-radius: 6px !important;
    height: 2.4rem !important;
  }
  .stDownloadButton > button:hover {
    border-color: #FF5A1F !important;
    color: #FF5A1F !important;
  }

  /* Input */
  div[data-baseweb="input"] {
    border: 1.5px solid #111111 !important;
    border-radius: 6px !important;
    background: #FFFFFF !important;
  }

  /* Stats */
  .stat-box {
    border: 1px solid #E6E6E6;
    border-top: 3px solid #FF5A1F;
    border-radius: 8px;
    padding: 0.8rem 1rem;
    background: #FFFFFF;
  }
  .stat-label {
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: #666666;
    font-weight: 700;
  }
  .stat-val {
    font-size: 1.55rem;
    font-weight: 800;
    color: #111111;
    margin-top: 0.1rem;
  }

  /* Tabs */
  button[data-baseweb="tab"] { font-weight: 700 !important; color: #111111 !important; }
  button[data-baseweb="tab"][aria-selected="true"] {
    color: #FF5A1F !important;
    border-bottom-color: #FF5A1F !important;
  }

  /* Clean cards */
  .card {
    background: #FAFAFA;
    border: 1px solid #E6E6E6;
    border-left: 3px solid #111111;
    border-radius: 8px;
    padding: 0.95rem 1.15rem;
    margin-bottom: 0.85rem;
  }
  .card.orange { border-left-color: #FF5A1F; background: #FFF5F1; border-color: #FFD9CC; }
  .card-label {
    font-size: 0.72rem;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: #111111;
    margin-bottom: 0.35rem;
  }
  .email-head {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    border-bottom: 1.5px solid #111111;
    padding-bottom: 0.4rem;
    margin-top: 1.1rem;
    margin-bottom: 0.65rem;
  }
  .email-name { font-size: 1.02rem; font-weight: 800; color: #111111; }
  .email-name span { color: #FF5A1F; }
  .email-meta { font-size: 0.82rem; color: #666666; }
  .score {
    background: #111111;
    color: #FFFFFF;
    font-size: 0.75rem;
    font-weight: 700;
    padding: 0.2rem 0.6rem;
    border-radius: 999px;
  }
  a.src { color: #FF5A1F !important; font-weight: 700; text-decoration: none; }
  a.src:hover { text-decoration: underline; }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

ROOT = Path(__file__).parent
OUT_DIR = ROOT / "outputs"
DEFAULT_REPORT_PATH = OUT_DIR / "turbohire_report.json"


def _slugify(url: str) -> str:
    host = urlparse(normalize_url(url)).netloc.lower().removeprefix("www.")
    return re.sub(r"[^a-z0-9]+", "_", host.split(".")[0]).strip("_") or "company"


def _load_default() -> SDRReport | None:
    if DEFAULT_REPORT_PATH.exists():
        return SDRReport(**json.loads(DEFAULT_REPORT_PATH.read_text(encoding="utf-8")))
    return None


def _run_pipeline(url: str, max_leads: int = 10) -> SDRReport:
    site = crawl_website(url, max_pages=5)
    icp = build_icp(site)
    leads = find_leads(icp, max_leads=max_leads, verify_urls=False)
    outreach = generate_outreach(leads, icp)
    report = SDRReport(
        target_url=normalize_url(url),
        domain=site.domain,
        company_name=site.company_name,
        icp=icp,
        leads=leads,
        outreach=outreach,
        pages_crawled=len(site.key_pages),
    )
    export_report(report, OUT_DIR, prefix=_slugify(url))
    return report


if "report" not in st.session_state:
    st.session_state["report"] = _load_default()

# Clean Header
current_report: SDRReport | None = st.session_state.get("report")
badge_text = current_report.company_name if current_report else "Ready"
st.markdown(
    f"""
    <div class="top-bar">
      <div class="top-bar-title">AI <span>SDR</span></div>
      <div class="top-bar-tag">{badge_text}</div>
    </div>
    """,
    unsafe_allow_html=True,
)

# Clean single-row URL bar
c_url, c_run = st.columns([5, 1.3], vertical_alignment="bottom")
with c_url:
    target_url = st.text_input(
        "Company Website URL",
        value=current_report.target_url if current_report else "https://turbohire.co",
        placeholder="https://company.com",
        label_visibility="collapsed",
    )
with c_run:
    run_clicked = st.button("Analyze & Find Leads", use_container_width=True)

if run_clicked:
    if not target_url.strip():
        st.warning("Enter a valid company website URL.")
    else:
        try:
            with st.spinner(f"Reading {target_url}, identifying ICP, finding real leads & writing emails..."):
                result = _run_pipeline(target_url, max_leads=10)
            st.session_state["report"] = result
            current_report = result
            if result.leads:
                st.success(f"Found {len(result.leads)} real leads for {result.company_name}.")
            else:
                st.warning(f"Built ICP for {result.company_name}, but no named executive leads matched live search results.")
        except Exception as exc:
            st.error(f"Could not analyze URL: {exc}")

report = current_report
if not report:
    st.stop()

# Minimal KPI row
avg_score = round(sum(l.fit_score for l in report.leads) / len(report.leads)) if report.leads else 0
k1, k2, k3, k4 = st.columns(4)
with k1:
    st.markdown(f'<div class="stat-box"><div class="stat-label">Leads</div><div class="stat-val">{len(report.leads)}</div></div>', unsafe_allow_html=True)
with k2:
    st.markdown(f'<div class="stat-box"><div class="stat-label">Avg Fit</div><div class="stat-val">{avg_score}</div></div>', unsafe_allow_html=True)
with k3:
    st.markdown(f'<div class="stat-box"><div class="stat-label">Industries</div><div class="stat-val">{len(report.icp.target_industries)}</div></div>', unsafe_allow_html=True)
with k4:
    st.markdown(f'<div class="stat-box"><div class="stat-label">Emails</div><div class="stat-val">{len(report.outreach) * 2}</div></div>', unsafe_allow_html=True)

st.write("")

# Tabs
tab_icp, tab_leads, tab_emails = st.tabs(["ICP", "Leads", "Emails"])

with tab_icp:
    icp = report.icp
    st.markdown(
        f'<div class="card orange"><div class="card-label">What {report.company_name} Does</div>{icp.product_summary}</div>',
        unsafe_allow_html=True,
    )
    left, right = st.columns(2)
    with left:
        ind = "".join(f"<li>{x}</li>" for x in icp.target_industries)
        st.markdown(f'<div class="card"><div class="card-label">Target Industries</div><ul style="margin:0;padding-left:1.1rem;">{ind}</ul></div>', unsafe_allow_html=True)
        pains = "".join(f"<li>{x}</li>" for x in icp.pain_points)
        st.markdown(f'<div class="card"><div class="card-label">Pain Points</div><ul style="margin:0;padding-left:1.1rem;">{pains}</ul></div>', unsafe_allow_html=True)
    with right:
        personas = "".join(f"<li>{x}</li>" for x in icp.buyer_personas)
        st.markdown(f'<div class="card"><div class="card-label">Buyer Personas</div><ul style="margin:0;padding-left:1.1rem;">{personas}</ul></div>', unsafe_allow_html=True)
        trigs = "".join(f"<li>{x}</li>" for x in icp.buying_triggers)
        st.markdown(f'<div class="card"><div class="card-label">Buying Triggers</div><ul style="margin:0;padding-left:1.1rem;">{trigs}</ul></div>', unsafe_allow_html=True)

with tab_leads:
    if report.leads:
        df = pd.DataFrame(
            [
                {
                    "#": l.lead_id,
                    "Company": l.company,
                    "Person": l.person_name,
                    "Role": l.role,
                    "Industry": l.industry,
                    "Fit": l.fit_score,
                    "Source": l.source_url,
                }
                for l in report.leads
            ]
        )
        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Source": st.column_config.LinkColumn("Source", display_text="Open ↗"),
                "Fit": st.column_config.NumberColumn("Fit", format="%d"),
            },
        )
    else:
        st.info("No leads returned for this URL.")

with tab_emails:
    outreach_map = {o.lead_id: o for o in report.outreach}
    if not report.leads:
        st.info("No emails generated yet.")
    for lead in report.leads:
        seq = outreach_map.get(lead.lead_id)
        if not seq:
            continue
        st.markdown(
            f"""
            <div class="email-head">
              <div>
                <div class="email-name">{lead.lead_id}. {lead.person_name} — <span>{lead.company}</span></div>
                <div class="email-meta">{lead.role} · <a class="src" href="{lead.source_url}" target="_blank">Source ↗</a></div>
              </div>
              <div class="score">{lead.fit_score}/100</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        e1, e2 = st.columns(2)
        with e1:
            st.markdown(f"**Email 1:** {seq.email_1_subject}")
            st.code(seq.email_1_body, language=None)
        with e2:
            st.markdown(f"**Follow-up:** {seq.followup_subject}")
            st.code(seq.followup_body, language=None)

# Compact bottom export row
st.write("")
prefix = _slugify(report.target_url)
xlsx_path = OUT_DIR / f"{prefix}_sdr_output.xlsx"
csv_path = OUT_DIR / f"{prefix}_leads.csv"
if not xlsx_path.exists():
    export_report(report, OUT_DIR, prefix=prefix)

dl1, dl2, _ = st.columns([1.2, 1.2, 4])
with dl1:
    st.download_button("Download Excel", xlsx_path.read_bytes(), file_name=xlsx_path.name, use_container_width=True)
with dl2:
    st.download_button("Download CSV", csv_path.read_bytes(), file_name=csv_path.name, use_container_width=True)
