"""Design-system CSS (pure string, no Streamlit import).

Kept separate from theme.py so the same styles can be reused in a static
preview page and checked in tests.

Visual language (Teal + Mist Gray + Charcoal + Soft Aqua): mist-gray canvas,
deep charcoal navigation with a teal active state, white cards with subtle
borders and shadows, teal primary actions and focus rings, calm tables with
soft alternating rows. Amber and coral appear only for real warnings / risks.
"""

from __future__ import annotations

from demandsense.config import PALETTE as P

RADIUS_CARD = "16px"
RADIUS_CTRL = "10px"
RADIUS_PILL = "999px"

# Darker text variants of the status colours: the bright tokens are used for fills,
# these for text on light tints so contrast stays ≥ 4.5:1 (WCAG AA).
TEXT_GOOD = "#0F766E"
TEXT_WARN = "#92400E"
TEXT_RISK = "#B42318"
TEXT_INFO = "#475569"

CSS = f"""
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

:root {{
  --ds-bg: {P.background}; --ds-card: {P.card}; --ds-surface: {P.surface};
  --ds-sidebar: {P.sidebar}; --ds-sidebar-text: {P.sidebar_text}; --ds-sidebar-muted: {P.sidebar_muted};
  --ds-border: {P.border}; --ds-grid: {P.grid};
  --ds-primary: {P.primary}; --ds-accent: {P.accent}; --ds-highlight: {P.highlight};
  --ds-text: {P.text}; --ds-muted: {P.muted}; --ds-slate: {P.slate};
  --ds-warning: {P.warning}; --ds-danger: {P.danger};
  --ds-radius: {RADIUS_CARD}; --ds-radius-ctrl: {RADIUS_CTRL};
  --ds-shadow: 0 1px 2px rgba(23,43,43,.04), 0 4px 14px rgba(23,43,43,.05);
  --ds-shadow-hover: 0 2px 4px rgba(23,43,43,.05), 0 10px 24px rgba(23,43,43,.08);
  --ds-focus: 0 0 0 3px rgba(20,184,166,.35);
  --ds-ease: 160ms cubic-bezier(.2,.7,.3,1);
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
.stApp {{ background: var(--ds-bg); color: var(--ds-text); }}
.block-container {{ padding-top: 4.5rem; max-width: 1320px; }}
/* The top bar holds the logo and the sidebar-expand button when the sidebar is collapsed.
   Give it the page colour and keep enough top padding so it never covers page content. */
[data-testid="stHeader"] {{ background: var(--ds-bg); }}
h1, h2, h3, h4 {{ color: var(--ds-text); letter-spacing: -0.015em; }}
h1 {{ font-weight: 700; }}
a {{ color: var(--ds-primary); }}
hr {{ border-color: var(--ds-border); }}

/* ---------- Sidebar: deep charcoal navigation ----------
   config.toml [theme.sidebar] sets this natively on Streamlit 1.46+; these rules are the fallback. */
[data-testid="stSidebar"] {{ background: var(--ds-sidebar); border-right: 1px solid #0E1F1F; }}
[data-testid="stSidebar"] > div {{ background: var(--ds-sidebar); }}
[data-testid="stSidebar"] p, [data-testid="stSidebar"] li, [data-testid="stSidebar"] label,
[data-testid="stSidebar"] span, [data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3, [data-testid="stSidebar"] summary {{ color: var(--ds-sidebar-text); }}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"],
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p,
[data-testid="stSidebar"] small {{ color: var(--ds-sidebar-muted) !important; }}
[data-testid="stSidebar"] hr {{ border-color: rgba(230,239,237,.12); }}
[data-testid="stSidebarNavSeparator"] {{ border-color: rgba(230,239,237,.12); }}
[data-testid="stNavSectionHeader"], [data-testid="stNavSectionHeader"] span {{
  color: var(--ds-sidebar-muted) !important; font-size: .7rem; font-weight: 600;
  text-transform: uppercase; letter-spacing: .09em;
}}
[data-testid="stSidebarNav"] a, [data-testid="stSidebarNavLink"] {{
  border-radius: var(--ds-radius-ctrl); margin: 1px 0; transition: background var(--ds-ease);
  border-left: 3px solid transparent;
}}
[data-testid="stSidebarNavLink"] span {{ color: var(--ds-sidebar-text) !important; }}
[data-testid="stSidebarNavLink"] [data-testid="stIconMaterial"] {{
  color: var(--ds-sidebar-muted) !important; }}
[data-testid="stSidebarNavLink"]:hover {{ background: rgba(153,246,228,.08); }}
[data-testid="stSidebarNavLink"][aria-current="page"],
[data-testid="stSidebarNav"] a[aria-current="page"] {{
  background: rgba(20,184,166,.16); border-left-color: var(--ds-accent); box-shadow: none;
}}
[data-testid="stSidebarNavLink"][aria-current="page"] span {{ color: #FFFFFF !important;
  font-weight: 600; }}
[data-testid="stSidebarNavLink"][aria-current="page"] [data-testid="stIconMaterial"] {{
  color: var(--ds-highlight) !important;
}}
[data-testid="stSidebarNavLink"]:focus-visible {{ outline: none; box-shadow: var(--ds-focus); }}
/* sidebar expander (global filters) */
[data-testid="stSidebar"] [data-testid="stExpander"] details {{
  background: rgba(255,255,255,.04); border: 1px solid rgba(230,239,237,.14);
  border-radius: var(--ds-radius-ctrl);
}}
[data-testid="stSidebar"] [data-testid="stExpander"] summary:hover {{ color: var(--ds-highlight); }}
.ds-status {{ font-size: .8rem; color: var(--ds-sidebar-muted); line-height: 1.5; }}
.ds-dot {{ display: inline-block; width: 8px; height: 8px; border-radius: 50%;
          margin-right: 6px; vertical-align: middle; }}

/* ---------- Cards ---------- */
/* Bordered containers become cards */
[data-testid="stVerticalBlockBorderWrapper"] {{
  background: var(--ds-card); border-radius: var(--ds-radius) !important;
  border-color: var(--ds-border) !important; box-shadow: var(--ds-shadow);
}}
[data-testid="stSidebar"] [data-testid="stVerticalBlockBorderWrapper"] {{
  background: rgba(255,255,255,.04); border-color: rgba(230,239,237,.14) !important; box-shadow: none;
}}
.ds-card {{ background: var(--ds-card); border: 1px solid var(--ds-border);
           border-radius: var(--ds-radius); padding: 1.15rem 1.3rem;
           box-shadow: var(--ds-shadow); height: 100%; box-sizing: border-box;
           transition: box-shadow var(--ds-ease), transform var(--ds-ease); }}
.ds-card:hover {{ box-shadow: var(--ds-shadow-hover); }}
.ds-card-title {{ font-weight: 600; color: var(--ds-text); font-size: .98rem; margin: 0; }}
.ds-card-body {{ color: var(--ds-muted); font-size: .88rem; line-height: 1.5; margin: .35rem 0 0; }}
.ds-card-head {{ display: flex; align-items: center; gap: .65rem; margin-bottom: .6rem; }}

/* ---------- Icon chip ---------- */
.ds-chip {{ width: 36px; height: 36px; border-radius: 10px; display: inline-flex;
           align-items: center; justify-content: center; flex: 0 0 36px; }}
.ds-chip svg {{ width: 18px; height: 18px; }}

/* ---------- KPI card (thin accent line in the metric's colour) ---------- */
.ds-kpi {{ display: flex; flex-direction: column; gap: .2rem; min-height: 152px;
          position: relative; overflow: hidden; }}
.ds-kpi::before {{ content: ""; position: absolute; left: 0; top: 0; right: 0; height: 3px;
                  background: var(--ds-accent); opacity: .9; }}
.ds-kpi .ds-kpi-foot {{ margin-top: auto; }}  /* footers line up across a row of cards */
.ds-kpi-label {{ color: var(--ds-muted); font-weight: 500; font-size: .86rem; }}
.ds-kpi-row {{ display: flex; align-items: flex-end; justify-content: space-between; gap: .75rem; }}
.ds-kpi-value {{ font-size: 1.9rem; font-weight: 700; color: var(--ds-text);
                letter-spacing: -.02em; line-height: 1.15; font-variant-numeric: tabular-nums; }}
.ds-kpi-foot {{ display: flex; align-items: center; gap: .5rem; margin-top: .35rem;
               color: var(--ds-muted); font-size: .8rem; }}
.ds-spark {{ width: 110px; height: 38px; flex: 0 0 110px; }}

/* Streamlit's own st.metric, styled to match */
[data-testid="stMetric"] {{ background: var(--ds-card); border: 1px solid var(--ds-border);
  border-radius: var(--ds-radius); padding: .9rem 1.1rem; box-shadow: var(--ds-shadow); }}
[data-testid="stMetricLabel"] p {{ color: var(--ds-muted); }}
[data-testid="stMetricValue"] {{ color: var(--ds-text); }}

/* ---------- Delta pill ---------- */
.ds-delta {{ display: inline-flex; align-items: center; gap: .2rem; padding: .14rem .5rem;
            border-radius: {RADIUS_PILL}; font-size: .76rem; font-weight: 600; }}
.ds-delta svg {{ width: 12px; height: 12px; }}
.ds-delta.up {{ background: rgba(20,184,166,.14); color: {TEXT_GOOD}; }}
.ds-delta.down {{ background: rgba(249,115,115,.16); color: {TEXT_RISK}; }}
.ds-delta.flat {{ background: rgba(100,116,139,.12); color: var(--ds-muted); }}

/* ---------- Status pill (tables) ---------- */
.ds-pill {{ display: inline-block; padding: .16rem .6rem; border-radius: {RADIUS_PILL};
           font-size: .75rem; font-weight: 600; white-space: nowrap; }}
.ds-pill.good {{ background: rgba(20,184,166,.14); color: {TEXT_GOOD}; }}
.ds-pill.warn {{ background: rgba(245,158,11,.16); color: {TEXT_WARN}; }}
.ds-pill.risk {{ background: rgba(249,115,115,.16); color: {TEXT_RISK}; }}
.ds-pill.info {{ background: rgba(71,85,105,.10); color: {TEXT_INFO}; }}
.ds-pill.neutral {{ background: rgba(100,116,139,.10); color: var(--ds-muted); }}

/* ---------- Ranked bars ---------- */
.ds-rank {{ display: grid; grid-template-columns: minmax(120px, 1.5fr) 2fr auto;
           align-items: center; gap: .55rem .9rem; font-size: .86rem; }}
.ds-rank-label {{ color: var(--ds-text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.ds-rank-track {{ height: 10px; border-radius: {RADIUS_PILL}; background: {P.grid}; overflow: hidden; }}
.ds-rank-fill {{ height: 100%; border-radius: {RADIUS_PILL}; }}
.ds-rank-value {{ color: var(--ds-text); font-weight: 600; text-align: right;
                 font-variant-numeric: tabular-nums; }}

/* ---------- Table ---------- */
.ds-table-wrap {{ overflow-x: auto; }}
.ds-table {{ width: 100%; border-collapse: collapse; font-size: .87rem; }}
.ds-table th {{ text-align: left; color: var(--ds-muted); font-weight: 600; font-size: .74rem;
               text-transform: uppercase; letter-spacing: .04em;
               padding: .6rem .7rem; background: var(--ds-surface);
               border-bottom: 1px solid var(--ds-border); }}
.ds-table td {{ padding: .68rem .7rem; color: var(--ds-text); border-bottom: 1px solid {P.grid}; }}
.ds-table tbody tr:nth-child(even) td {{ background: #FAFCFB; }}
.ds-table tr:last-child td {{ border-bottom: none; }}
.ds-table td.num, .ds-table th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
.ds-table tbody tr {{ transition: background var(--ds-ease); }}
.ds-table tbody tr:hover td {{ background: rgba(153,246,228,.18); }}
/* st.dataframe container */
[data-testid="stDataFrame"] {{ border: 1px solid var(--ds-border); border-radius: 12px; overflow: hidden; }}

/* ---------- Buttons ---------- */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button,
[data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-primary"] {{
  border-radius: var(--ds-radius-ctrl); font-weight: 500;
  transition: background var(--ds-ease), border-color var(--ds-ease), color var(--ds-ease),
  box-shadow var(--ds-ease);
}}
[data-testid="stBaseButton-primary"] {{ background: var(--ds-primary); border-color: var(--ds-primary);
  color: #FFFFFF; }}
[data-testid="stBaseButton-primary"] p {{ color: #FFFFFF; }}
/* white on #14B8A6 is only 2.5:1, so hover switches to deep-teal text (6:1) */
[data-testid="stBaseButton-primary"]:hover {{ background: var(--ds-accent);
  border-color: var(--ds-accent); color: #042F2C; }}
[data-testid="stBaseButton-primary"]:hover p {{ color: #042F2C; }}
[data-testid="stBaseButton-secondary"] {{ background: var(--ds-card);
  border: 1px solid var(--ds-border); color: var(--ds-text); }}
[data-testid="stBaseButton-secondary"]:hover {{ border-color: var(--ds-accent);
  color: var(--ds-primary); background: #F4FBFA; }}
.stButton > button:focus-visible, .stDownloadButton > button:focus-visible,
[data-testid^="stBaseButton"]:focus-visible {{ outline: none; box-shadow: var(--ds-focus); }}
.stButton > button:disabled, .stDownloadButton > button:disabled, [data-testid^="stBaseButton"]:disabled {{
  background: #EEF2F1 !important; color: #94A3B8 !important; border-color: var(--ds-border) !important;
  cursor: not-allowed;
}}

/* ---------- Inputs, selects, sliders, uploader ---------- */
[data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"] {{
  border-radius: var(--ds-radius-ctrl) !important; transition: border-color var(--ds-ease),
  box-shadow var(--ds-ease);
}}
[data-baseweb="input"]:focus-within, [data-baseweb="select"] > div:focus-within,
  [data-baseweb="textarea"]:focus-within {{
  border-color: var(--ds-accent) !important; box-shadow: var(--ds-focus);
}}
[data-baseweb="tag"] {{ background: rgba(20,184,166,.14) !important; color: {TEXT_GOOD} !important;
  border-radius: 8px !important; }}
[data-baseweb="tag"] span {{ color: {TEXT_GOOD} !important; }}
[data-testid="stFileUploaderDropzone"] {{
  border-radius: var(--ds-radius); background: var(--ds-card); border: 1.5px dashed #B8D8D3;
  transition: border-color var(--ds-ease), background var(--ds-ease);
}}
[data-testid="stFileUploaderDropzone"]:hover {{ border-color: var(--ds-accent); background: #F4FBFA; }}

/* ---------- Tabs ---------- */
[data-baseweb="tab-list"] {{ gap: .25rem; border-bottom: 1px solid var(--ds-border); }}
[data-baseweb="tab"] {{ border-radius: 8px 8px 0 0; padding: .45rem .9rem;
  transition: color var(--ds-ease), background var(--ds-ease); }}
[data-baseweb="tab"]:hover {{ background: rgba(153,246,228,.18); }}
[data-baseweb="tab"][aria-selected="true"] p {{ color: var(--ds-primary); font-weight: 600; }}
[data-baseweb="tab-highlight"] {{ background-color: var(--ds-primary) !important; }}

/* ---------- Expanders ---------- */
.main [data-testid="stExpander"] details, [data-testid="stMain"] [data-testid="stExpander"] details {{
  background: var(--ds-card); border: 1px solid var(--ds-border); border-radius: 12px;
}}

/* ---------- Alerts: the colour says what kind of message it is ---------- */
[data-testid="stAlertContainer"] {{
  border-radius: 12px; background: var(--ds-card); color: var(--ds-text);
  border: 1px solid var(--ds-border); border-left: 4px solid var(--ds-accent);
}}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentInfo"]) {{
  border-left-color: var(--ds-accent); background: #F4FBFA; }}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]) {{
  border-left-color: var(--ds-primary); background: #F0FAF8; }}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentWarning"]) {{
  border-left-color: var(--ds-warning); background: #FFFAEF; }}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]) {{
  border-left-color: var(--ds-danger); background: #FFF5F5; }}
[data-testid="stAlertContainer"] p {{ color: var(--ds-text); }}

/* ---------- Page header ---------- */
.ds-eyebrow {{ color: var(--ds-primary); font-size: .72rem; font-weight: 700;
              text-transform: uppercase; letter-spacing: .1em; }}
.ds-subtitle {{ color: var(--ds-slate);  /* slate: 7:1 on the mist canvas (muted is 4.3:1) */
   margin-top: -.6rem; margin-bottom: 1.3rem; }}

/* ---------- Notice (empty / attention states) ---------- */
.ds-notice {{ background: var(--ds-card); border: 1px solid var(--ds-border);
             border-left: 4px solid var(--ds-accent); border-radius: 12px;
             padding: 1rem 1.2rem; color: var(--ds-text); box-shadow: var(--ds-shadow); }}
.ds-notice small {{ color: var(--ds-muted); }}

/* ---------- Loading spinner and progress in teal ---------- */
[data-testid="stSpinner"] i {{ border-top-color: var(--ds-accent) !important; }}
[data-testid="stProgress"] [role="progressbar"] > div > div {{ background: var(--ds-accent); }}

/* ---------- Reduced motion ---------- */
@media (prefers-reduced-motion: reduce) {{
  * {{ transition: none !important; }}
}}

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
