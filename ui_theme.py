import streamlit as st


def inject_global_theme() -> None:
    st.markdown(
        """
        <style>
        :root {
          --bg:#0b1220; --surface:#111a2b; --surface-2:#182235; --text:#e5e7eb; --muted:#94a3b8;
          --border:rgba(148,163,184,.22); --accent:#22d3ee; --accent-soft:rgba(34,211,238,.18);
          --space-1:8px; --space-2:16px; --space-3:24px; --space-4:32px; --radius:16px;
        }
        .stApp {background: radial-gradient(circle at 12% 12%, rgba(56,189,248,.20), transparent 28%), radial-gradient(circle at 85% 20%, rgba(34,197,94,.14), transparent 30%), linear-gradient(135deg,#0f172a,#1e293b,#0ea5e9);}
        .block-container{max-width:min(1800px,98vw)!important; padding-top:.8rem;}
        [data-testid="stHeader"], #MainMenu, footer,[data-testid="stToolbar"]{visibility:hidden;height:0;}

        .ui-shell-header{position:sticky; top:8px; z-index:30; border:1px solid var(--border); background:rgba(17,26,43,.75); backdrop-filter: blur(8px); border-radius:var(--radius); padding:12px 16px; margin-bottom:12px;}
        .ui-shell-grid{display:grid; grid-template-columns: 240px minmax(0,1fr) 320px; gap:16px;}
        .ui-rail,.ui-context,.ui-main-wrap{background:linear-gradient(150deg,var(--surface),var(--surface-2)); border:1px solid var(--border); border-radius:var(--radius);}
        .ui-rail,.ui-context{padding:12px; position:sticky; top:88px; height:fit-content;}
        .ui-main-wrap{padding:12px;}
        .ui-rail .stButton button{width:100%; text-align:left; border-radius:12px;}
        .ui-section-header h1{margin:0; font-size:1.55rem; color:var(--text);} .ui-section-header p{margin:4px 0 0; color:var(--muted); max-width:70ch;}
        .ui-breadcrumb{font-size:.78rem; color:var(--muted); margin-bottom:4px;}
        .ui-card{padding:14px; border:1px solid var(--border); border-radius:14px; background:linear-gradient(155deg,var(--surface-2),var(--surface)); box-shadow:0 10px 24px rgba(2,6,23,.16);}
        .ui-card-clickable:hover{transform:translateY(-2px); box-shadow:0 12px 26px rgba(34,211,238,.2);}
        .ui-card-title{font-weight:700;color:var(--text);} .ui-card-subtitle,.ui-card-body{color:var(--muted);}
        .ui-badge{padding:2px 8px; border-radius:999px; font-size:.75rem; font-weight:700;}
        .ui-badge.ok{background:#0f766e33;color:#5eead4;} .ui-badge.warn{background:#ca8a0433;color:#fde68a;} .ui-badge.error{background:#991b1b66;color:#fecaca;} .ui-badge.info{background:#1d4ed833;color:#bfdbfe;}
        .ui-empty{border:1px dashed var(--border); border-radius:14px; padding:16px; color:var(--muted);}
        .ui-alert{border:1px solid var(--border); border-radius:12px; padding:10px;} .ui-alert.warn{background:#ca8a0433;} .ui-alert.error{background:#991b1b66;} .ui-alert.info{background:#0ea5e933;}
        .ui-skeleton div{height:12px; margin:8px 0; border-radius:8px; background:linear-gradient(90deg,#23324a,#2b3d5a,#23324a);}

        @media (max-width: 1200px){.ui-shell-grid{grid-template-columns: 88px minmax(0,1fr);} .ui-context{display:none;} }
        @media (max-width: 760px){.ui-shell-grid{grid-template-columns: 1fr;} .ui-rail{position:relative; top:0;} }
        </style>
        """,
        unsafe_allow_html=True,
    )
