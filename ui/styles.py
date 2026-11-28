"""Design-system CSS (pure string, no Streamlit import).

Kept separate from theme.py so the same styles can be reused in a static
preview page and checked in tests.

Visual language: warm ivory canvas, white rounded cards with soft shadows,
tinted icon chips, rounded up/down delta pills, smooth sparkline curves,
pill-shaped ranked bars and calm tables with status pills.
"""

from __future__ import annotations

from demandsense.config import PALETTE as P

RADIUS_CARD = "18px"
RADIUS_PILL = "999px"

CSS = f"""
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

:root {{
  --ds-bg: {P.background}; --ds-card: {P.card}; --ds-sidebar: {P.sidebar};
  --ds-border: {P.border}; --ds-sage: {P.sage}; --ds-terracotta: {P.terracotta};
  --ds-lavender: {P.lavender}; --ds-amber: {P.amber}; --ds-teal: {P.teal};
  --ds-text: {P.text}; --ds-muted: {P.muted};
  --ds-radius: {RADIUS_CARD};
  --ds-shadow: 0 1px 2px rgba(52,51,47,.04), 0 6px 18px rgba(52,51,47,.05);
}}

/* Text font only. Never target every Streamlit class: icons are drawn with the
   "Material Symbols" font, and overriding it turns icons into words. */
.stApp, .stApp p, .stApp li, .stApp label, .stApp td, .stApp th, .stApp input, .stApp textarea,
.stApp button, .stApp h1, .stApp h2, .stApp h3, .stApp h4, .ds-root,
[data-testid="stSidebarNavLink"] span:not([data-testid="stIconMaterial"]) {{
  font-family: 'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif;
}}
[data-testid="stIconMaterial"], .material-symbols-rounded, [class*="material-symbols"] {{
  font-family: 'Material Symbols Rounded' !important;
}}

/* ---------- App shell ---------- */
.block-container {{ padding-top: 4.5rem; max-width: 1320px; }}
/* The top bar holds the logo and the sidebar-expand button when the sidebar is collapsed.
   Give it the page colour and keep enough top padding so it never covers page content. */
[data-testid="stHeader"] {{ background: var(--ds-bg); }}
[data-testid="stSidebar"] {{ background: var(--ds-sidebar); border-right: 1px solid var(--ds-border); }}
[data-testid="stSidebarNav"] a, [data-testid="stSidebarNavLink"] {{ border-radius: 12px; }}
[data-testid="stSidebarNavLink"][aria-current="page"],
[data-testid="stSidebarNav"] a[aria-current="page"] {{
  background: var(--ds-card); box-shadow: var(--ds-shadow);
}}
h1, h2, h3 {{ color: var(--ds-text); letter-spacing: -0.015em; }}

/* Bordered containers become cards */
[data-testid="stVerticalBlockBorderWrapper"] {{
  background: var(--ds-card); border-radius: var(--ds-radius) !important;
  border-color: var(--ds-border) !important; box-shadow: var(--ds-shadow);
}}

/* Alerts in the ivory palette instead of default blue */
[data-testid="stAlert"] > div, [data-testid="stAlertContainer"] {{
  border-radius: 14px; background: var(--ds-card); color: var(--ds-text);
  border: 1px solid var(--ds-border); border-left: 4px solid var(--ds-amber);
}}

/* Buttons and inputs */
.stButton > button, .stDownloadButton > button {{ border-radius: 12px; font-weight: 500; }}
[data-testid="stFileUploaderDropzone"] {{ border-radius: var(--ds-radius); background: var(--ds-card); }}

/* ---------- Page header ---------- */
.ds-eyebrow {{ color: var(--ds-sage); font-size: .72rem; font-weight: 600;
              text-transform: uppercase; letter-spacing: .09em; }}
.ds-subtitle {{ color: var(--ds-muted); margin-top: -.6rem; margin-bottom: 1.3rem; }}

/* ---------- Card ---------- */
.ds-card {{ background: var(--ds-card); border: 1px solid var(--ds-border);
           border-radius: var(--ds-radius); padding: 1.15rem 1.3rem;
           box-shadow: var(--ds-shadow); height: 100%; box-sizing: border-box; }}
.ds-card-title {{ font-weight: 600; color: var(--ds-text); font-size: .98rem; margin: 0; }}
.ds-card-body {{ color: var(--ds-muted); font-size: .88rem; line-height: 1.5; margin: .35rem 0 0; }}
.ds-card-head {{ display: flex; align-items: center; gap: .65rem; margin-bottom: .6rem; }}

/* ---------- Icon chip ---------- */
.ds-chip {{ width: 36px; height: 36px; border-radius: 50%; display: inline-flex;
           align-items: center; justify-content: center; flex: 0 0 36px; }}
.ds-chip svg {{ width: 18px; height: 18px; }}

/* ---------- KPI card ---------- */
.ds-kpi {{ display: flex; flex-direction: column; gap: .2rem; min-height: 152px; }}
.ds-kpi .ds-kpi-foot {{ margin-top: auto; }}  /* footers line up across a row of cards */
.ds-kpi-label {{ color: var(--ds-text); font-weight: 500; font-size: .92rem; }}
.ds-kpi-row {{ display: flex; align-items: flex-end; justify-content: space-between; gap: .75rem; }}
.ds-kpi-value {{ font-size: 1.9rem; font-weight: 700; color: var(--ds-text);
                letter-spacing: -.02em; line-height: 1.15; }}
.ds-kpi-foot {{ display: flex; align-items: center; gap: .5rem; margin-top: .35rem;
               color: var(--ds-muted); font-size: .8rem; }}
.ds-spark {{ width: 110px; height: 38px; flex: 0 0 110px; }}

/* ---------- Delta pill ---------- */
.ds-delta {{ display: inline-flex; align-items: center; gap: .2rem; padding: .14rem .5rem;
            border-radius: {RADIUS_PILL}; font-size: .76rem; font-weight: 600; }}
.ds-delta svg {{ width: 12px; height: 12px; }}
.ds-delta.up {{ background: rgba(102,134,111,.14); color: #4E6D57; }}
.ds-delta.down {{ background: rgba(217,130,102,.16); color: #B5603F; }}
.ds-delta.flat {{ background: rgba(121,118,110,.12); color: var(--ds-muted); }}

/* ---------- Status pill (tables) ---------- */
.ds-pill {{ display: inline-block; padding: .16rem .6rem; border-radius: {RADIUS_PILL};
           font-size: .75rem; font-weight: 600; white-space: nowrap; }}
.ds-pill.good {{ background: rgba(102,134,111,.14); color: #4E6D57; }}
.ds-pill.warn {{ background: rgba(231,184,102,.22); color: #96701F; }}
.ds-pill.risk {{ background: rgba(217,130,102,.16); color: #B5603F; }}
.ds-pill.info {{ background: rgba(169,151,200,.18); color: #6E5A96; }}
.ds-pill.neutral {{ background: rgba(121,118,110,.12); color: var(--ds-muted); }}

/* ---------- Ranked bars ---------- */
.ds-rank {{ display: grid; grid-template-columns: minmax(120px, 1.5fr) 2fr auto;
           align-items: center; gap: .55rem .9rem; font-size: .86rem; }}
.ds-rank-label {{ color: var(--ds-text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.ds-rank-track {{ height: 10px; border-radius: {RADIUS_PILL}; background: #F1EDE5; overflow: hidden; }}
.ds-rank-fill {{ height: 100%; border-radius: {RADIUS_PILL}; }}
.ds-rank-value {{ color: var(--ds-text); font-weight: 600; text-align: right;
                 font-variant-numeric: tabular-nums; }}

/* ---------- Table ---------- */
.ds-table-wrap {{ overflow-x: auto; }}
.ds-table {{ width: 100%; border-collapse: collapse; font-size: .87rem; }}
.ds-table th {{ text-align: left; color: var(--ds-muted); font-weight: 500; font-size: .78rem;
               padding: .55rem .7rem; border-bottom: 1px solid var(--ds-border); }}
.ds-table td {{ padding: .7rem .7rem; color: var(--ds-text); border-bottom: 1px solid #F1EDE5; }}
.ds-table tr:last-child td {{ border-bottom: none; }}
.ds-table td.num, .ds-table th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
.ds-table tbody tr:hover td {{ background: #FBF9F5; }}

/* ---------- Notice / sidebar status ---------- */
.ds-notice {{ background: var(--ds-card); border: 1px solid var(--ds-border);
             border-left: 4px solid var(--ds-amber); border-radius: 14px;
             padding: 1rem 1.2rem; color: var(--ds-text); box-shadow: var(--ds-shadow); }}
.ds-notice small {{ color: var(--ds-muted); }}
.ds-status {{ font-size: .8rem; color: var(--ds-muted); }}
.ds-dot {{ display: inline-block; width: 8px; height: 8px; border-radius: 50%;
          margin-right: 6px; vertical-align: middle; }}

/* ---------- Narrow screens (split windows, tablets, phones) ---------- */
@media (max-width: 768px) {{
  .block-container {{ padding-left: 1rem; padding-right: 1rem; padding-top: 4rem; }}
  h1 {{ font-size: 2rem !important; }}
  .ds-kpi {{ min-height: 0; }}
  .ds-kpi-value {{ font-size: 1.5rem; }}
  .ds-spark {{ width: 84px; flex-basis: 84px; }}
  .ds-table {{ font-size: .8rem; }}
  /* keep rows on one line; the table scrolls sideways */
  .ds-table td, .ds-table th {{ white-space: nowrap; }}
  .ds-table td, .ds-table th {{ padding: .5rem .45rem; }}
  .ds-rank {{ grid-template-columns: minmax(90px, 1fr) 1.3fr auto; gap: .45rem .6rem; }}
}}
"""
