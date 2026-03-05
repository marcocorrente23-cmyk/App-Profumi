import pandas as pd
import streamlit as st

from ui_components import badge, section_header, empty_state
from ifra_dataset import load_allergens, load_ifra_limits
from ifra_engine import check_allergens, check_ifra_limits, compute_formula_percentages, summarize_compliance


def render_ifra_page(formula_df: pd.DataFrame, product_category_key: str = "ifra_product_category") -> dict:
    section_header("IFRA / Sicurezza", "Controllo automatico limiti IFRA, allergeni e riepilogo compliance")
    categories = ["fine fragrance spray", "leave-on", "rinse-off"]
    product_category = st.selectbox("Categoria prodotto", categories, key=product_category_key)

    limits_df = load_ifra_limits()
    allergens_df = load_allergens()
    formula_pct = compute_formula_percentages(formula_df)
    violations = check_ifra_limits(formula_pct, limits_df, product_category)
    flags = check_allergens(formula_df, allergens_df)
    summary = summarize_compliance(violations, flags)

    t1, t2, t3 = st.tabs(["Limiti", "Allergeni", "Riepilogo"])
    with t1:
        if violations:
            st.dataframe(pd.DataFrame(violations), use_container_width=True, hide_index=True)
        else:
            empty_state("Nessuna violazione IFRA", "La formula non supera i limiti presenti nel dataset selezionato.")
    with t2:
        if flags:
            st.dataframe(pd.DataFrame(flags), use_container_width=True, hide_index=True)
        else:
            empty_state("Nessun allergene tracciato", "Nessun match con la lista allergeni UE di esempio.")
    with t3:
        st.markdown(f"Stato globale: {badge(summary['status'])}", unsafe_allow_html=True)
        st.metric("Compliance score", f"{summary['score']}/100")
        st.write("Azioni consigliate:")
        for rec in summary["recommended_actions"]:
            st.markdown(f"- {rec}")
        st.button("Mostra suggerimenti", key="ifra_show_suggestions")

    return {"category": product_category, "violations": violations, "flags": flags, "summary": summary}
