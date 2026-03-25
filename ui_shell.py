import streamlit as st

NAV_ITEMS = [
    ("dashboard", "Dashboard"),
    ("formula", "Formula editor"),
    ("accordi", "Accordi"),
    ("ingredienti", "Ingredienti"),
    ("piramide", "Piramide"),
    ("ifra", "IFRA"),
    ("report", "Report"),
    ("settings", "Settings"),
]


def render_shell_header(username: str):
    st.markdown("<div class='ui-shell-header'><b>Evanthè Studio</b></div>", unsafe_allow_html=True)
    h1, h2, h3 = st.columns([6, 2, 2])
    with h2:
        st.text_input("Cerca", placeholder="Cerca ingrediente, accordo, report…", key="global_search")
    with h3:
        st.caption(f"Utente: {username}")


def render_shell_layout(current_page: str):
    rail_col, main_col, context_col = st.columns([2, 7, 3], gap="small")
    new_page = current_page
    logout = False
    with rail_col:
        st.markdown("<div class='ui-rail'>", unsafe_allow_html=True)
        for key, label in NAV_ITEMS:
            if st.button(label, key=f"nav_{key}", use_container_width=True, type="primary" if key == current_page else "secondary"):
                new_page = key
        if st.button("Logout", key="rail_logout", use_container_width=True):
            logout = True
        st.markdown("</div>", unsafe_allow_html=True)
    return new_page, main_col, context_col, logout


def render_context_panel(active_stats: dict):
    st.markdown("<div class='ui-context'>", unsafe_allow_html=True)
    st.markdown("### Pannello rapido")
    st.markdown("- Crea formula\n- Nuovo accordo\n- Importa ingredienti")
    st.markdown("### Stato formula attiva")
    st.markdown(f"- Testa/Cuore/Fondo: **{active_stats.get('note_split', '0/0/0')}**")
    st.markdown(f"- Ingredienti formula: **{active_stats.get('items', 0)}**")
    st.markdown(f"- Avvisi: **{active_stats.get('warnings', 0)}**")
    st.markdown("### Suggerimenti")
    st.caption(active_stats.get("tip", "Apri IFRA per validare limiti e allergeni."))
    st.markdown("</div>", unsafe_allow_html=True)
