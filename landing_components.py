import streamlit as st


def render_landing_header() -> None:
    st.markdown(
        """
        <div class='landing-nav'>
            <div class='landing-brand'>✦ Evanthè · Perfumer Studio</div>
            <div class='landing-links'>
                <span>Funzionalità</span>
                <span>Documentazione</span>
                <span>Prezzi</span>
            </div>
            <div class='landing-links'>
                <span>Tema</span>
                <span>Accesso</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_hero_left() -> None:
    st.markdown(
        """
        <div class='hero-title'>Crea profumi come un professionista</div>
        <div class='hero-subtitle'>
            Crea accordi, sviluppa formule e genera report professionali
            con un flusso elegante, sicuro e pronto alla produzione.
        </div>
        <div class='hero-bullets'>
            ✔ Formule private<br/>
            ✔ Controlli conformità IFRA<br/>
            ✔ Report PDF professionali
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_feature_section() -> None:
    st.markdown("<div class='section-heading'>Funzionalità principali</div>", unsafe_allow_html=True)
    features = [
        ("🧪", "Olfactory Pyramid", "Manage top, heart and base notes with live balance."),
        ("🧩", "Accord Builder", "Create reusable accords and refine each component quickly."),
        ("📚", "Ingredient Library", "Browse essential oils and aroma molecules in one place."),
        ("⚖️", "Formula Balancing", "Keep percentages and structure aligned while you compose."),
        ("🛡️", "IFRA Compliance", "Check formula safety and limits before producing batches."),
        ("📄", "Professional Reports", "Export clean PDF sheets for production and archive."),
    ]
    row1 = st.columns(3)
    row2 = st.columns(3)
    for col, (icon, title, desc) in zip(row1 + row2, features):
        with col:
            st.markdown(
                f"""
                <div class='feature-card'>
                    <div>{icon}</div>
                    <div class='feature-title'>{title}</div>
                    <div class='feature-copy'>{desc}</div>
                    <div class='feature-link'>Scopri di più →</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def render_preview_section() -> None:
    st.markdown("<div class='section-heading'>Anteprima prodotto</div>", unsafe_allow_html=True)
    tab_formula, tab_pyramid, tab_report = st.tabs(["Editor formula", "Piramide olfattiva", "Generatore report"])
    with tab_formula:
        st.markdown("<div class='preview-box'><b>Tabella formula</b><br/>Bergamotto · 12.0 ml<br/>Gelsomino · 8.5 ml<br/>Vetiver · 4.0 ml<br/><br/>Totale: 24.5 ml</div>", unsafe_allow_html=True)
    with tab_pyramid:
        st.markdown("<div class='preview-box'><b>Bilanciamento piramide</b><br/>Testa: 30%<br/>Cuore: 45%<br/>Fondo: 25%<br/><br/>Area anteprima grafico</div>", unsafe_allow_html=True)
    with tab_report:
        st.markdown("<div class='preview-box'><b>Layout report</b><br/>Riepilogo IFRA<br/>Tabella allergeni<br/>Analisi costi<br/><br/>Scheda PDF pronta all'esportazione</div>", unsafe_allow_html=True)


def render_how_it_works() -> None:
    st.markdown("<div class='section-heading'>Come funziona</div>", unsafe_allow_html=True)
    for step, title, desc in [
        ("01", "Crea accordi", "Costruisci basi aromatiche riutilizzabili con quantità flessibili."),
        ("02", "Crea formule", "Combina accordi e ingredienti con bilanciamento in tempo reale."),
        ("03", "Esporta report professionali", "Genera documentazione PDF pronta per la produzione."),
    ]:
        st.markdown(
            f"""
            <div class='step-card'>
                <div class='step-num'>PASSO {step}</div>
                <div class='feature-title'>{title}</div>
                <div class='feature-copy'>{desc}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_landing_footer() -> None:
    st.markdown(
        """
        <div class='footer-links'>
            <span>Chi siamo</span><span>Documentazione</span><span>Privacy</span>
            <span>Termini</span><span>Contatti</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
