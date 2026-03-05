import streamlit as st


def section_header(title: str, description: str = "", right_actions: str = "") -> None:
    right_html = f"<div>{right_actions}</div>" if right_actions else ""
    st.markdown(
        f"""
        <div class='ui-section-header'>
          <div>
            <div class='ui-breadcrumb'>Home / {title}</div>
            <h1>{title}</h1>
            <p>{description}</p>
          </div>
          {right_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def card(title: str, body: str, subtitle: str = "", icon: str = "", clickable: bool = False) -> None:
    cls = "ui-card ui-card-clickable" if clickable else "ui-card"
    st.markdown(
        f"""
        <div class='{cls}'>
          <div class='ui-card-title'>{icon} {title}</div>
          {f"<div class='ui-card-subtitle'>{subtitle}</div>" if subtitle else ""}
          <div class='ui-card-body'>{body}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def badge(status: str) -> str:
    tone = {"PASS": "ok", "OK": "ok", "WARN": "warn", "FAIL": "error", "INFO": "info"}.get(status.upper(), "info")
    return f"<span class='ui-badge {tone}'>{status}</span>"


def empty_state(title: str, description: str) -> None:
    st.markdown(
        f"""
        <div class='ui-empty'>
          <h3>{title}</h3>
          <p>{description}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def alert(message: str, level: str = "info") -> None:
    st.markdown(f"<div class='ui-alert {level}'>{message}</div>", unsafe_allow_html=True)


def data_table(df):
    st.dataframe(df, use_container_width=True, hide_index=True)


def skeleton(lines: int = 3):
    st.markdown("<div class='ui-skeleton'>" + "".join(["<div></div>" for _ in range(lines)]) + "</div>", unsafe_allow_html=True)
