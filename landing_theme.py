import streamlit as st


def inject_landing_theme(theme_mode: str = "Auto") -> None:
    """Inject styles for the public landing/login experience."""
    mode = (theme_mode or "Auto").strip().lower()
    if mode == "chiaro":
        token_override = """
        :root {
            --bg: #f3f6ff;
            --surface: rgba(255,255,255,.84);
            --surface-2: rgba(255,255,255,.64);
            --text: #0f172a;
            --muted: #475569;
            --border: rgba(148,163,184,.28);
            --accent: #0ea5e9;
            --accent-soft: rgba(14,165,233,.16);
        }
        """
    elif mode == "scuro":
        token_override = """
        :root {
            --bg: #0b1120;
            --surface: rgba(15,23,42,.72);
            --surface-2: rgba(30,41,59,.62);
            --text: #e2e8f0;
            --muted: #94a3b8;
            --border: rgba(148,163,184,.22);
            --accent: #22d3ee;
            --accent-soft: rgba(34,211,238,.18);
        }
        """
    else:
        token_override = ""

    st.markdown(
        f"""
        <style>
        :root {{
            --bg: #0b1120;
            --surface: rgba(15,23,42,.72);
            --surface-2: rgba(30,41,59,.62);
            --text: #e2e8f0;
            --muted: #94a3b8;
            --border: rgba(148,163,184,.22);
            --accent: #22d3ee;
            --accent-soft: rgba(34,211,238,.18);
            --space-1: 8px;
            --space-2: 16px;
            --space-3: 24px;
            --space-4: 32px;
            --radius: 16px;
        }}
        @media (prefers-color-scheme: light) {{
            :root {{
                --bg: #f3f6ff;
                --surface: rgba(255,255,255,.84);
                --surface-2: rgba(255,255,255,.64);
                --text: #0f172a;
                --muted: #475569;
                --border: rgba(148,163,184,.28);
                --accent: #0ea5e9;
                --accent-soft: rgba(14,165,233,.16);
            }}
        }}
        {token_override}

        .stApp {{
            background:
                radial-gradient(circle at 16% 10%, rgba(56,189,248,.24), transparent 32%),
                radial-gradient(circle at 85% 18%, rgba(45,212,191,.18), transparent 30%),
                linear-gradient(135deg,#0f172a,#1e293b,#0ea5e9);
            background-attachment: fixed;
        }}
        .landing-nav {{
            position: sticky; top: 0; z-index: 10;
            display:flex; align-items:center; justify-content:space-between;
            padding: 12px 18px; border:1px solid var(--border); border-radius: var(--radius);
            background: var(--surface); backdrop-filter: blur(10px);
            margin-bottom: var(--space-4);
        }}
        .landing-brand {{font-weight:700; color:var(--text); font-size:1.1rem;}}
        .landing-links {{color:var(--muted); font-size:.92rem; display:flex; gap:16px;}}
        .hero-title {{font-size: clamp(2rem,3.8vw,3.2rem); line-height:1.12; color:var(--text); font-weight:800; max-width:22ch;}}
        .hero-subtitle {{font-size:1rem; line-height:1.65; color:var(--muted); max-width:64ch; margin-top:12px;}}
        .hero-bullets {{margin-top:18px; color:var(--text); font-size:.95rem; line-height:1.8;}}
        .landing-card {{
            background: linear-gradient(160deg, var(--surface), var(--surface-2));
            border: 1px solid var(--border); border-radius: var(--radius);
            box-shadow: 0 12px 34px rgba(2,6,23,.25);
            padding: 18px;
        }}
        .section-heading {{font-size:1.45rem; font-weight:700; color:var(--text); margin: 8px 0 16px 0;}}
        .feature-card {{
            border:1px solid var(--border); border-radius:14px; padding:14px;
            background: linear-gradient(155deg, var(--surface-2), var(--surface));
            transition: all .25s ease; min-height: 150px;
        }}
        .feature-card:hover {{transform: translateY(-2px); border-color: color-mix(in srgb, var(--accent) 60%, var(--border)); box-shadow:0 10px 24px rgba(14,165,233,.18);}}
        .feature-title {{color:var(--text); font-weight:700; margin:8px 0 6px 0;}}
        .feature-copy {{color:var(--muted); font-size:.92rem;}}
        .feature-link {{color:var(--accent); font-size:.85rem; margin-top:10px;}}
        .step-card {{border-left:3px solid var(--accent); padding:10px 12px; border-radius:10px; background:var(--surface-2); margin-bottom:10px;}}
        .step-num {{font-size:.78rem; color:var(--accent); font-weight:700;}}
        .footer-links {{display:flex; gap:16px; flex-wrap:wrap; color:var(--muted); font-size:.9rem; padding: 8px 0 32px 0;}}
        .preview-box {{border:1px solid var(--border); border-radius:12px; padding:12px; min-height:170px; background:var(--surface-2);}}
        @media (max-width: 900px) {{
          .landing-links {{display:none;}}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )
