import streamlit as st


def render_landing_header() -> None:
    st.markdown(
        """
        <div class='landing-nav'>
            <div class='landing-brand'>✦ Evanthè · Perfumer Studio</div>
            <div class='landing-links'>
                <span>Features</span>
                <span>Docs</span>
                <span>Pricing</span>
            </div>
            <div class='landing-links'>
                <span>Theme</span>
                <span>Login</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_hero_left() -> None:
    st.markdown(
        """
        <div class='hero-title'>Design perfumes like a professional perfumer</div>
        <div class='hero-subtitle'>
            Create accords, build formulas and generate professional fragrance reports
            with an elegant, secure and production-ready workflow.
        </div>
        <div class='hero-bullets'>
            ✔ Private formulas<br/>
            ✔ IFRA compliant checks<br/>
            ✔ Professional PDF reports
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_feature_section() -> None:
    st.markdown("<div class='section-heading'>Core features</div>", unsafe_allow_html=True)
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
                    <div class='feature-link'>Learn more →</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def render_preview_section() -> None:
    st.markdown("<div class='section-heading'>Product preview</div>", unsafe_allow_html=True)
    tab_formula, tab_pyramid, tab_report = st.tabs(["Formula editor", "Olfactory pyramid", "Report generator"])
    with tab_formula:
        st.markdown("<div class='preview-box'><b>Formula table</b><br/>Bergamotto · 12.0 ml<br/>Jasmine · 8.5 ml<br/>Vetiver · 4.0 ml<br/><br/>Total: 24.5 ml</div>", unsafe_allow_html=True)
    with tab_pyramid:
        st.markdown("<div class='preview-box'><b>Pyramid balance</b><br/>Top: 30%<br/>Heart: 45%<br/>Base: 25%<br/><br/>Graph preview area</div>", unsafe_allow_html=True)
    with tab_report:
        st.markdown("<div class='preview-box'><b>Report layout</b><br/>IFRA summary<br/>Allergen table<br/>Cost analysis<br/><br/>Export ready PDF card</div>", unsafe_allow_html=True)


def render_how_it_works() -> None:
    st.markdown("<div class='section-heading'>How it works</div>", unsafe_allow_html=True)
    for step, title, desc in [
        ("01", "Create accords", "Build reusable aromatic bases with flexible quantities."),
        ("02", "Build fragrance formulas", "Combine accords and ingredients with live balancing."),
        ("03", "Export professional reports", "Generate clean PDF documentation for production."),
    ]:
        st.markdown(
            f"""
            <div class='step-card'>
                <div class='step-num'>STEP {step}</div>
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
            <span>About</span><span>Documentation</span><span>Privacy</span>
            <span>Terms</span><span>Contact</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
