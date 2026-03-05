import pandas as pd
import streamlit as st

from ifra_dataset import load_allergens, load_ifra_limits
from ifra_engine import check_allergens, check_ifra_limits, compute_formula_percentages, summarize_compliance
from ui_components import badge, section_header


def render_formula_page(recipe_df: pd.DataFrame, ingredient_names: list[str]):
    section_header("Formula editor", "Costruisci formula e monitora conformità")
    with st.form("quick_formula_add", clear_on_submit=True):
        c1, c2 = st.columns(2)
        with c1:
            ing = st.selectbox("Ingrediente", ingredient_names)
        with c2:
            ml = st.number_input("ml", min_value=0.1, step=0.1)
        add = st.form_submit_button("Aggiungi")
    if add:
        st.session_state.setdefault("recipe_items", []).append({"nome": ing, "ml": ml, "parti_per_mille": ml * 10})

    local_df = pd.DataFrame(st.session_state.get("recipe_items", []))
    if local_df.empty:
        st.info("Nessun ingrediente in formula")
        return {"status": "INFO", "violations": [], "flags": [], "category": "fine fragrance spray"}

    st.dataframe(local_df, use_container_width=True, hide_index=True)

    limits_df = load_ifra_limits()
    allergens_df = load_allergens()
    pct = compute_formula_percentages(local_df)
    violations = check_ifra_limits(pct, limits_df, "fine fragrance spray")
    flags = check_allergens(local_df, allergens_df)
    summary = summarize_compliance(violations, flags)

    st.markdown(f"Compliance status: {badge(summary['status'])}", unsafe_allow_html=True)
    if violations:
        st.markdown("**Top 3 problemi**")
        for v in violations[:3]:
            st.markdown(f"- {v['materiale']} supera di {v['delta']}%")
    st.caption("Apri dettagli nella pagina IFRA / Sicurezza")
    return {"status": summary["status"], "violations": violations, "flags": flags, "category": "fine fragrance spray", "summary": summary}
